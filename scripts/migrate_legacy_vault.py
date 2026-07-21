"""Transactionally migrate a validated cabinet vault to the scoped key names."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator


LEGACY_KEYS = {"AA_SERVICE_TOKEN", "SUPABASE_PUBLISHABLE_KEY"}
SCOPED_KEYS = {"AA_DEVICE_TOKEN", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY"}
MANAGED_ENV_KEYS = {
    "AA_DEVICE_ID",
    "AA_DEVICE_TOKEN",
    "AA_SERVICE_TOKEN",
    "SUPABASE_URL",
    "SUPABASE_PUBLISHABLE_KEY",
    "SUPABASE_ANON_KEY",
    "AA_DRIVE_ROOT",
}


class VaultMigrationError(RuntimeError):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VaultMigrationError(f"credential vault is unreadable: {path}") from exc
    if not isinstance(payload, dict):
        raise VaultMigrationError("credential vault root must be an object")
    return payload


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".migration.tmp")
    try:
        with temporary.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _env_values(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise VaultMigrationError(f"cabinet environment file is unreadable: {path}") from exc
    result: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip()
    return result


def _canonical_uuid(value: str, label: str) -> str:
    try:
        parsed = uuid.UUID(value.strip())
    except (ValueError, AttributeError) as exc:
        raise VaultMigrationError(f"{label} is not a UUID") from exc
    canonical = str(parsed)
    if parsed.version != 4 or canonical != value.strip().lower():
        raise VaultMigrationError(f"{label} must be a canonical UUIDv4")
    return canonical


def classify_aa_topology(drive_root: Path, repo_root: Path) -> str:
    drive_aa = drive_root / ".aa"
    repo_aa = repo_root / ".aa"
    if not drive_aa.is_dir():
        raise VaultMigrationError(f"drive-root .aa directory is missing: {drive_aa}")
    if not repo_aa.exists():
        return "drive-root-only"
    try:
        if os.path.samefile(drive_aa, repo_aa):
            return "shared-store"
    except OSError as exc:
        raise VaultMigrationError("could not resolve drive-root and repo .aa topology") from exc
    raise VaultMigrationError("drive-root and repo .aa directories are independent credential stores")


def _identity(drive_root: Path, env_values: dict[str, str]) -> str:
    device_path = drive_root / ".aa" / "device_id.txt"
    manifest_path = drive_root / ".aa" / "cabinet_manifest.json"
    try:
        device_id = device_path.read_text(encoding="utf-8-sig").strip()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VaultMigrationError("cabinet identity files are missing or unreadable") from exc
    if not isinstance(manifest, dict):
        raise VaultMigrationError("cabinet manifest must be an object")
    identities = {
        ".env": _canonical_uuid(env_values.get("AA_DEVICE_ID", ""), ".env AA_DEVICE_ID"),
        "device_id.txt": _canonical_uuid(device_id, "device_id.txt"),
        "cabinet_manifest.json": _canonical_uuid(
            str(manifest.get("device_id") or manifest.get("id") or ""),
            "cabinet_manifest.json device_id",
        ),
    }
    if len(set(identities.values())) != 1:
        raise VaultMigrationError("cabinet identity differs across .env, device_id.txt, and cabinet manifest")
    return identities["device_id.txt"]


def _cabinet_id(response: dict[str, Any]) -> str:
    cabinet = response.get("cabinet")
    if isinstance(cabinet, dict):
        return str(cabinet.get("id") or cabinet.get("cabinet_id") or "").strip().lower()
    return str(response.get("device_id") or response.get("cabinet_id") or "").strip().lower()


@contextmanager
def _temporary_environment(values: dict[str, str | None]) -> Iterator[None]:
    previous = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _verify_remote(
    *,
    device_id: str,
    token: str,
    supabase_url: str,
    publishable_key: str,
    status_client: Callable[..., dict[str, Any]],
) -> None:
    values = {key: None for key in MANAGED_ENV_KEYS}
    values.update(
        {
            "AA_DEVICE_ID": device_id,
            "AA_DEVICE_TOKEN": token,
            "SUPABASE_URL": supabase_url,
            "SUPABASE_PUBLISHABLE_KEY": publishable_key,
        }
    )
    with _temporary_environment(values):
        response = status_client("status", timeout=20)
    if not isinstance(response, dict) or _cabinet_id(response) != device_id:
        raise VaultMigrationError("cabinet-api status did not confirm the local cabinet identity")


def _verify_installed_vault(
    *,
    repo_root: Path,
    vault_path: Path,
    drive_root: Path,
    device_id: str,
    loader: Callable[..., bool],
    loader_probe: Callable[[Path, Path], bool],
    status_client: Callable[..., dict[str, Any]],
) -> None:
    if not loader_probe(repo_root, drive_root):
        raise VaultMigrationError("clean-process scoped vault loader probe failed")
    values = {key: None for key in MANAGED_ENV_KEYS}
    values.update({"AA_DRIVE_ROOT": str(drive_root), "AA_DEVICE_ID": device_id})
    with _temporary_environment(values):
        if not loader(vault_path):
            raise VaultMigrationError("the real scoped vault loader rejected the migrated vault")
        response = status_client("status", timeout=20)
    if not isinstance(response, dict) or _cabinet_id(response) != device_id:
        raise VaultMigrationError("cabinet-api rejected the migrated vault or returned another cabinet")


def _subprocess_loader_probe(repo_root: Path, drive_root: Path) -> bool:
    probe_environment = {
        "AA_DRIVE_ROOT": str(drive_root),
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
    }
    result = subprocess.run(
        [sys.executable, str(repo_root / "secrets_loader.py")],
        cwd=str(repo_root),
        env=probe_environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return result.returncode == 0


def _default_backup_root() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if not local_app_data:
        raise VaultMigrationError("LOCALAPPDATA is required for an off-drive migration backup")
    return Path(local_app_data) / "ArcadeAssistant" / "vault-migration"


def migrate_legacy_vault(
    *,
    repo_root: Path,
    drive_root: Path,
    backup_root: Path | None = None,
    encryptor: Callable[[str], bytes] | None = None,
    decryptor: Callable[[bytes], str] | None = None,
    loader: Callable[..., bool] | None = None,
    loader_probe: Callable[[Path, Path], bool] | None = None,
    status_client: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    repo = Path(repo_root).expanduser().resolve()
    drive = Path(drive_root).expanduser().resolve()
    if not (repo / "secrets_loader.py").is_file():
        raise VaultMigrationError(f"Arcade Assistant checkout is invalid: {repo}")
    topology = classify_aa_topology(drive, repo)
    vault_path = drive / ".aa" / "credentials.dat"
    if not vault_path.is_file():
        raise VaultMigrationError(f"credential vault is missing: {vault_path}")

    sys.path.insert(0, str(repo))
    if encryptor is None or decryptor is None or loader is None:
        from secrets_loader import _dpapi_decrypt, _dpapi_encrypt, load_secrets

        encryptor = encryptor or _dpapi_encrypt
        decryptor = decryptor or _dpapi_decrypt
        loader = loader or load_secrets
    loader_probe = loader_probe or _subprocess_loader_probe
    if status_client is None:
        from backend.services.cabinet_api_client import post_cabinet_action

        status_client = post_cabinet_action

    env_path = repo / ".env"
    env_values = _env_values(env_path)
    device_id = _identity(drive, env_values)
    supabase_url = env_values.get("SUPABASE_URL", "").strip().rstrip("/")
    if not supabase_url.startswith("https://"):
        raise VaultMigrationError("SUPABASE_URL must be a configured HTTPS URL")

    original_bytes = vault_path.read_bytes()
    payload = _read_json(vault_path)
    secrets = payload.get("secrets")
    if not isinstance(secrets, dict):
        raise VaultMigrationError("credential vault has no secrets object")
    keys = set(secrets)

    if payload.get("version") == 2 and payload.get("machine_bound") is True and keys == SCOPED_KEYS:
        try:
            _verify_installed_vault(
                repo_root=repo,
                vault_path=vault_path,
                drive_root=drive,
                device_id=device_id,
                loader=loader,
                loader_probe=loader_probe,
                status_client=status_client,
            )
        except Exception as exc:
            raise VaultMigrationError(f"existing scoped vault verification failed: {exc}") from exc
        return {"status": "already_scoped", "topology": topology, "vault_sha256": _sha256(original_bytes)}

    if payload.get("version") != 1 or payload.get("machine_bound") is not True or keys != LEGACY_KEYS:
        raise VaultMigrationError("legacy vault does not match the exact supported migration contract")

    try:
        token = decryptor(bytes.fromhex(str(secrets["AA_SERVICE_TOKEN"])))
        publishable_key = decryptor(bytes.fromhex(str(secrets["SUPABASE_PUBLISHABLE_KEY"])))
    except Exception as exc:
        raise VaultMigrationError("legacy vault cannot be decrypted on this Windows account") from exc
    if not token.strip() or not publishable_key.strip():
        raise VaultMigrationError("legacy vault decrypted to an empty credential")

    try:
        _verify_remote(
            device_id=device_id,
            token=token,
            supabase_url=supabase_url,
            publishable_key=publishable_key,
            status_client=status_client,
        )
    except Exception as exc:
        raise VaultMigrationError(f"legacy credential failed pre-migration verification: {exc}") from exc

    backup_base = Path(backup_root or _default_backup_root()).expanduser().resolve()
    try:
        backup_base.relative_to(drive)
    except ValueError:
        pass
    else:
        raise VaultMigrationError("credential backup directory must be outside AA_DRIVE_ROOT")
    backup_dir = backup_base / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_path = backup_dir / "credentials.dat.pre-scoped.bak"
    backup_dir.mkdir(parents=True, exist_ok=False)
    backup_path.write_bytes(original_bytes)
    if backup_path.read_bytes() != original_bytes:
        raise VaultMigrationError("off-drive credential backup readback failed")

    migrated = {
        "version": 2,
        "machine_bound": True,
        "credential_model": "scoped-device-token",
        "secrets": {
            "AA_DEVICE_TOKEN": str(secrets["AA_SERVICE_TOKEN"]),
            "SUPABASE_URL": encryptor(supabase_url).hex(),
            "SUPABASE_PUBLISHABLE_KEY": str(secrets["SUPABASE_PUBLISHABLE_KEY"]),
        },
    }
    migrated_bytes = (json.dumps(migrated, indent=2) + "\n").encode("utf-8")
    receipt_path = drive / ".aa" / "vault_migration_receipt.json"
    prior_receipt = receipt_path.read_bytes() if receipt_path.is_file() else None
    receipt = {
        "schema_version": 1,
        "status": "migrated",
        "migrated_at": datetime.now(timezone.utc).isoformat(),
        "topology": topology,
        "device_id": device_id,
        "vault_sha256_before": _sha256(original_bytes),
        "vault_sha256_after": _sha256(migrated_bytes),
        "backup_path": str(backup_path),
        "credential_keys": sorted(SCOPED_KEYS),
        "registration_verified": True,
    }
    receipt_bytes = (json.dumps(receipt, indent=2) + "\n").encode("utf-8")

    try:
        _atomic_write(vault_path, migrated_bytes)
        reread = _read_json(vault_path)
        if set(reread.get("secrets") or {}) != SCOPED_KEYS:
            raise VaultMigrationError("migrated vault readback has the wrong key set")
        if reread["secrets"]["AA_DEVICE_TOKEN"] != secrets["AA_SERVICE_TOKEN"]:
            raise VaultMigrationError("device-token ciphertext changed during migration")
        _verify_installed_vault(
            repo_root=repo,
            vault_path=vault_path,
            drive_root=drive,
            device_id=device_id,
            loader=loader,
            loader_probe=loader_probe,
            status_client=status_client,
        )
        _atomic_write(receipt_path, receipt_bytes)
        if receipt_path.read_bytes() != receipt_bytes:
            raise VaultMigrationError("migration receipt readback failed")
    except Exception as exc:
        _atomic_write(vault_path, original_bytes)
        if prior_receipt is None:
            receipt_path.unlink(missing_ok=True)
        else:
            _atomic_write(receipt_path, prior_receipt)
        if vault_path.read_bytes() != original_bytes:
            raise VaultMigrationError("migration failed and automatic vault rollback also failed") from exc
        raise VaultMigrationError(f"migration failed; original vault restored: {exc}") from exc
    finally:
        token = ""
        publishable_key = ""

    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--drive-root", type=Path, required=True)
    parser.add_argument("--backup-root", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = migrate_legacy_vault(
            repo_root=args.repo_root,
            drive_root=args.drive_root,
            backup_root=args.backup_root,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] Scoped vault migration refused: {exc}", file=sys.stderr)
        return 1
    if result["status"] == "already_scoped":
        print("[PASS] Cabinet vault is already scoped and verified.")
    else:
        print("[PASS] Cabinet vault migrated transactionally and verified.")
        print(f"[INFO] Encrypted rollback backup: {result['backup_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
