"""Machine-bound credential storage for a provisioned Arcade Assistant cabinet."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger("aa.secrets")

ALLOWED_VAULT_KEYS = {
    "AA_DEVICE_TOKEN",
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "SUPABASE_ANON_KEY",  # supported while older public-key deployments migrate
}
FORBIDDEN_VAULT_KEYS = {
    "AA_SERVICE_TOKEN",
    "SUPABASE_SERVICE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
}


def _get_credentials_path() -> Path:
    """Resolve the vault from the active cabinet root; never guess a drive."""
    raw_root = os.environ.get("AA_DRIVE_ROOT", "").strip()
    if not raw_root:
        raise RuntimeError("AA_DRIVE_ROOT is required to resolve the cabinet credential vault")
    return Path(raw_root) / ".aa" / "credentials.dat"


def _dpapi_encrypt(plaintext: str) -> bytes:
    try:
        import win32crypt  # type: ignore[import]
    except ImportError as exc:
        raise RuntimeError("pywin32 is required for DPAPI encryption") from exc
    return win32crypt.CryptProtectData(
        plaintext.encode("utf-8"),
        "AA_SCOPED_CABINET_CREDENTIALS",
        None,
        None,
        None,
        0,
    )


def _dpapi_decrypt(ciphertext: bytes) -> str:
    try:
        import win32crypt  # type: ignore[import]
    except ImportError as exc:
        raise RuntimeError("pywin32 is required for DPAPI decryption") from exc
    _description, plaintext = win32crypt.CryptUnprotectData(ciphertext, None, None, None, 0)
    return plaintext.decode("utf-8")


def _atomic_write_payload(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _validate_secret_keys(keys: set[str]) -> None:
    forbidden = keys & FORBIDDEN_VAULT_KEYS
    if forbidden:
        raise ValueError("privileged or legacy credentials are forbidden in the cabinet vault: " + ", ".join(sorted(forbidden)))
    unsupported = keys - ALLOWED_VAULT_KEYS
    if unsupported:
        raise ValueError("unsupported cabinet vault keys: " + ", ".join(sorted(unsupported)))


def save_secrets(secrets: dict[str, str], credentials_path: Optional[Path] = None) -> Path:
    """DPAPI-encrypt scoped cabinet credentials and replace the vault atomically."""
    _validate_secret_keys(set(secrets))
    path = credentials_path or _get_credentials_path()
    encrypted: dict[str, str] = {}
    for key, raw_value in secrets.items():
        value = str(raw_value or "").strip()
        if not value:
            raise ValueError(f"cabinet vault value is empty: {key}")
        encrypted[key] = _dpapi_encrypt(value).hex()
    _atomic_write_payload(
        path,
        {"version": 2, "machine_bound": True, "credential_model": "scoped-device-token", "secrets": encrypted},
    )
    logger.info("Scoped cabinet credentials written to %s", path)
    return path


def load_secrets(credentials_path: Optional[Path] = None) -> bool:
    """Decrypt the cabinet vault and populate absent or blank environment values."""
    path = credentials_path or _get_credentials_path()
    if not path.is_file():
        logger.error("Scoped cabinet credential vault is missing: %s", path)
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.error("Failed to read cabinet credential vault: %s", exc)
        return False
    if payload.get("version") not in {1, 2} or payload.get("machine_bound") is not True:
        logger.error("Unsupported or unbound cabinet credential vault")
        return False
    secrets = payload.get("secrets")
    if not isinstance(secrets, dict):
        logger.error("Cabinet credential vault has no secrets object")
        return False
    try:
        _validate_secret_keys(set(secrets))
    except ValueError as exc:
        logger.error("Cabinet credential vault rejected: %s", exc)
        return False
    loaded = 0
    for key, encoded in secrets.items():
        if os.environ.get(key, "").strip():
            continue
        try:
            os.environ[key] = _dpapi_decrypt(bytes.fromhex(encoded))
            loaded += 1
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to decrypt %s: %s", key, exc)
            return False
    required = ("AA_DEVICE_TOKEN", "SUPABASE_URL")
    public_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip() or os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if any(not os.environ.get(key, "").strip() for key in required) or not public_key:
        logger.error("Cabinet credential vault did not provide the required scoped credential set")
        return False
    logger.info("Cabinet credential vault loaded (%d values injected)", loaded)
    return True


def update_secret(key: str, value: str, credentials_path: Optional[Path] = None) -> None:
    """Update one supported scoped value without weakening atomic vault writes."""
    _validate_secret_keys({key})
    path = credentials_path or _get_credentials_path()
    payload = {"version": 2, "machine_bound": True, "credential_model": "scoped-device-token", "secrets": {}}
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
    secrets = payload.setdefault("secrets", {})
    _validate_secret_keys(set(secrets) | {key})
    secrets[key] = _dpapi_encrypt(value.strip()).hex()
    payload.update({"version": 2, "machine_bound": True, "credential_model": "scoped-device-token"})
    _atomic_write_payload(path, payload)


def clear_secret(key: str, credentials_path: Optional[Path] = None) -> bool:
    path = credentials_path or _get_credentials_path()
    if not path.exists():
        return False
    payload = json.loads(path.read_text(encoding="utf-8"))
    secrets = payload.get("secrets", {})
    if key not in secrets:
        return False
    del secrets[key]
    _atomic_write_payload(path, payload)
    return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        ok = load_secrets()
    except Exception as exc:  # noqa: BLE001
        print(f"[VAULT] Verification failed: {exc}")
        raise SystemExit(1) from exc
    print("[VAULT] Scoped cabinet credentials verified." if ok else "[VAULT] Scoped cabinet credentials unavailable.")
    raise SystemExit(0 if ok else 1)
