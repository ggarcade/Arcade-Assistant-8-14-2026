"""Cabinet-side enrollment: redeem a one-time code and install the scoped vault.

This is the *cabinet half* of the enrollment flow. The cloud side
(``POST /functions/v1/enrollment-redeem``, publishable apikey only,
``verify_jwt=false``) is already live and is NOT touched here.

Flow
----
1. Resolve ``SUPABASE_URL`` + a client-safe publishable/anon key (env or flags).
2. ``POST {"code": ...}`` to the redeem endpoint with the publishable apikey only.
   * ``201`` -> ``{device_id, device_token}`` (plaintext token returned once).
   * ``409`` -> code already redeemed; raised as a clear error, nothing written.
   * any other status -> clear error, nothing written.
3. Hand ``device_id`` + token to the existing atomic installer
   (:func:`scripts.factory_provision.install_scoped_identity`), which writes
   ``device_id.txt``, ``cabinet_manifest.json``, ``.env AA_DEVICE_ID`` and the
   DPAPI vault (``AA_DEVICE_TOKEN`` + ``SUPABASE_URL`` + publishable key),
   verifies the new credential through a live ``cabinet-api`` status call, and
   rolls the whole set back on any failure.

No service-role key is required or accepted. The plaintext token is never
printed and never written to ``.env``. Because the redeem call happens before
the installer runs, and the installer is itself atomic-with-rollback, there is
no code path that leaves a partially written vault behind.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Importing the drive-root helper loads .env (SUPABASE_URL / SUPABASE_ANON_KEY),
# matching how the running stack resolves the same values.
from backend.constants.drive_root import get_drive_root_or_none  # noqa: E402
from backend.services.supabase_proxy_auth import (  # noqa: E402
    get_supabase_proxy_key,
    has_configured_value,
)

REDEEM_PATH = "/functions/v1/enrollment-redeem"
# The redeem endpoint returns a device id and a plaintext token once. Field
# names are owned by the cloud function; accept the reasonable spellings rather
# than hard-coupling to one.
_DEVICE_ID_KEYS = ("device_id", "cabinet_id", "id")
_TOKEN_KEYS = ("device_token", "token", "plaintext_token", "aa_device_token")


class EnrollmentError(RuntimeError):
    """Raised for any recoverable enrollment failure (bad code, config, etc.)."""


def _resolve_repo_root(repo_root: Optional[Path]) -> Path:
    return Path(repo_root).resolve() if repo_root else PROJECT_ROOT


def _resolve_drive_root(drive_root: Optional[Path]) -> Path:
    if drive_root:
        return Path(drive_root).resolve()
    resolved = get_drive_root_or_none()
    if resolved is None:
        raise EnrollmentError(
            "AA_DRIVE_ROOT is not set; cannot resolve the cabinet credential vault"
        )
    return resolved.resolve()


def _resolve_cloud_credentials(
    supabase_url: Optional[str],
    publishable_key: Optional[str],
) -> tuple[str, str]:
    """Resolve the redeem endpoint URL + client-safe key.

    Precedence: explicit flag -> committed public config -> env. This lets a
    clean / vault-less cabinet redeem without a per-clone ``.env`` (which can
    carry a stale key). ``get_supabase_proxy_key`` applies the same layering for
    the publishable key.
    """
    import os

    from backend.constants.cloud_public import get_public_supabase_url

    url = (
        supabase_url or os.getenv("SUPABASE_URL") or get_public_supabase_url() or ""
    ).strip().rstrip("/")
    key = (publishable_key or get_supabase_proxy_key()).strip()
    if not url.startswith("https://"):
        raise EnrollmentError(
            "a HTTPS SUPABASE_URL is required (set it in .env or pass --supabase-url)"
        )
    if not has_configured_value(key):
        raise EnrollmentError(
            "a Supabase publishable/anon key is required "
            "(set SUPABASE_PUBLISHABLE_KEY/SUPABASE_ANON_KEY or pass --publishable-key)"
        )
    return url, key


def _extract(payload: Dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def redeem_enrollment_code(
    *,
    supabase_url: str,
    publishable_key: str,
    code: str,
    http_post: Callable[..., Any] | None = None,
    timeout: float = 20.0,
) -> Dict[str, str]:
    """Redeem a one-time code. Returns ``{device_id, device_token}`` on success.

    Uses the publishable apikey only (the endpoint runs with ``verify_jwt=false``).
    Raises :class:`EnrollmentError` with a clear message on 409/4xx/5xx; no local
    state is touched by this function.
    """
    normalized_code = (code or "").strip()
    if not normalized_code:
        raise EnrollmentError("an enrollment code is required")

    if http_post is None:
        import requests

        http_post = requests.post

    endpoint = supabase_url.strip().rstrip("/") + REDEEM_PATH
    response = http_post(
        endpoint,
        headers={"apikey": publishable_key, "Content-Type": "application/json"},
        json={"code": normalized_code},
        timeout=timeout,
    )

    status = getattr(response, "status_code", None)
    if status == 409:
        raise EnrollmentError(
            "enrollment code has already been redeemed (HTTP 409); "
            "request a fresh code"
        )
    if not getattr(response, "ok", False):
        detail = ""
        try:
            body = response.json()
            if isinstance(body, dict):
                detail = str(body.get("error") or body.get("message") or "")
        except Exception:  # noqa: BLE001 - fall back to raw text
            detail = (getattr(response, "text", "") or "")[:300]
        raise EnrollmentError(
            f"enrollment-redeem failed (HTTP {status}): {detail or 'no detail returned'}"
        )

    try:
        payload = response.json()
    except Exception as exc:  # noqa: BLE001
        raise EnrollmentError("enrollment-redeem returned a non-JSON response") from exc
    if not isinstance(payload, dict):
        raise EnrollmentError("enrollment-redeem returned an unexpected response shape")

    device_id = _extract(payload, _DEVICE_ID_KEYS)
    device_token = _extract(payload, _TOKEN_KEYS)
    if not device_id or not device_token:
        missing = "device_id" if not device_id else "device_token"
        raise EnrollmentError(
            f"enrollment-redeem response did not include a {missing}"
        )
    try:
        parsed = uuid.UUID(device_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise EnrollmentError("enrollment-redeem returned a non-UUID device_id") from exc
    if parsed.version != 4 or str(parsed) != device_id.lower():
        raise EnrollmentError("enrollment-redeem returned a non-canonical UUIDv4 device_id")
    if len(device_token) < 32:
        raise EnrollmentError("enrollment-redeem returned a token that is too short")

    return {"device_id": str(parsed), "device_token": device_token}


def enrollment_status(
    *,
    repo_root: Optional[Path] = None,
    drive_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Report whether this cabinet is enrolled, without touching cloud state.

    Best-effort loads the vault so ``AA_DEVICE_TOKEN`` presence reflects reality.
    Never returns or prints any secret value.
    """
    import os

    from backend.services.cabinet_identity import is_placeholder_device_id, load_cabinet_identity

    root = _resolve_drive_root(drive_root)
    vault_path = root / ".aa" / "credentials.dat"

    # Best effort: a token-less vault still injects SUPABASE_URL / key, and a
    # fully populated one injects the device token too. Failures are expected
    # pre-enrollment and are ignored.
    try:
        from secrets_loader import load_secrets

        load_secrets(vault_path)
    except Exception:  # noqa: BLE001
        pass

    identity = load_cabinet_identity(root)
    token_present = has_configured_value(os.getenv("AA_DEVICE_TOKEN"))
    url_present = has_configured_value(os.getenv("SUPABASE_URL"))
    key_present = has_configured_value(get_supabase_proxy_key())
    device_provisioned = not is_placeholder_device_id(identity.device_id)

    return {
        "enrolled": bool(token_present and device_provisioned),
        "vault_present": vault_path.is_file(),
        "device_token_present": token_present,
        "device_provisioned": device_provisioned,
        "device_id": identity.device_id,
        "device_name": identity.device_name,
        "supabase_url_present": url_present,
        "publishable_key_present": key_present,
        "vault_path": str(vault_path),
    }


def enroll_cabinet(
    *,
    code: str,
    repo_root: Optional[Path] = None,
    drive_root: Optional[Path] = None,
    supabase_url: Optional[str] = None,
    publishable_key: Optional[str] = None,
    force: bool = False,
    http_post: Callable[..., Any] | None = None,
) -> Dict[str, Any]:
    """Redeem ``code`` and install the scoped vault atomically. Returns a receipt."""
    from backend.services.cabinet_identity import load_cabinet_identity
    from scripts.factory_provision import install_scoped_identity

    repo = _resolve_repo_root(repo_root)
    root = _resolve_drive_root(drive_root)

    if not force and enrollment_status(repo_root=repo, drive_root=root)["enrolled"]:
        raise EnrollmentError(
            "cabinet is already enrolled; re-run with force=True to re-enroll"
        )

    url, key = _resolve_cloud_credentials(supabase_url, publishable_key)
    redeemed = redeem_enrollment_code(
        supabase_url=url,
        publishable_key=key,
        code=code,
        http_post=http_post,
    )
    device_token = redeemed["device_token"]
    try:
        # Preserve the locally resolved identity (Gap #2: live hostname), only
        # loading it so the manifest keeps the correct device_name/serial.
        identity = load_cabinet_identity(root)
        receipt = install_scoped_identity(
            repo_root=repo,
            drive_root=root,
            device_id=redeemed["device_id"],
            device_token=device_token,
            supabase_url=url,
            publishable_key=key,
            device_name=identity.device_name,
            device_serial=identity.device_serial,
        )
    finally:
        device_token = ""  # do not retain the plaintext token in memory
    return receipt


def _print_status(status: Dict[str, Any]) -> None:
    state = "ENROLLED" if status["enrolled"] else "NOT ENROLLED"
    print(f"Enrollment state: {state}")
    print(f"  device_id           : {status['device_id'] or '<unresolved>'}")
    print(f"  device_name         : {status['device_name']}")
    print(f"  device provisioned  : {status['device_provisioned']}")
    print(f"  vault present        : {status['vault_present']}")
    print(f"  device token present : {status['device_token_present']}")
    print(f"  SUPABASE_URL present : {status['supabase_url_present']}")
    print(f"  publishable key set  : {status['publishable_key_present']}")
    print(f"  vault path           : {status['vault_path']}")


def _status_command(args: argparse.Namespace) -> int:
    _print_status(enrollment_status(repo_root=args.repo_root, drive_root=args.drive_root))
    return 0


def _redeem_command(args: argparse.Namespace) -> int:
    code = (args.code or "").strip()
    if not code:
        code = sys.stdin.readline().strip()
    if not code:
        raise EnrollmentError("an enrollment code is required (positional arg or stdin)")

    receipt = enroll_cabinet(
        code=code,
        repo_root=args.repo_root,
        drive_root=args.drive_root,
        supabase_url=args.supabase_url,
        publishable_key=args.publishable_key,
        force=args.force,
    )
    code = ""
    print(f"Cabinet enrolled and verified for {receipt['device_id']}.")
    print("The scoped vault is written; the next backend start will heartbeat automatically.")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    status = commands.add_parser("status", help="Report enrollment state (offline)")
    status.add_argument("--repo-root", type=Path)
    status.add_argument("--drive-root", type=Path)
    status.set_defaults(handler=_status_command)

    redeem = commands.add_parser("redeem", help="Redeem a one-time code and install the vault")
    redeem.add_argument("code", nargs="?", help="One-time enrollment code (or pipe on stdin)")
    redeem.add_argument("--supabase-url", help="Override SUPABASE_URL")
    redeem.add_argument("--publishable-key", help="Override the publishable/anon key")
    redeem.add_argument("--repo-root", type=Path)
    redeem.add_argument("--drive-root", type=Path)
    redeem.add_argument(
        "--force",
        action="store_true",
        help="Re-enroll even if this cabinet already has a working token",
    )
    redeem.set_defaults(handler=_redeem_command)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return args.handler(args)
    except EnrollmentError as exc:
        print(f"[ENROLL] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
