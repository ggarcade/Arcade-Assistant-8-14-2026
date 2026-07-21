"""Factory-station issuance and final-cabinet scoped credential installation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

try:
    from scripts.aa_topology import inspect_aa_topology
except ModuleNotFoundError:  # Direct ``python scripts/factory_provision.py`` execution.
    from aa_topology import inspect_aa_topology

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SCOPES = ["ai", "heartbeat", "telemetry", "scores"]
PRIVILEGED_KEYS = ("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_KEY")


def token_sha256(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_scoped_credential(
    *,
    supabase_url: str,
    service_role_key: str,
    cabinet_name: str,
    cabinet_serial: str,
    version: str,
    rpc_caller: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Issue a credential at a secured factory station; plaintext is returned once."""
    endpoint = supabase_url.strip().rstrip("/")
    privileged = service_role_key.strip()
    if not endpoint.startswith("https://") or not privileged:
        raise ValueError("a HTTPS Supabase URL and secured service-role key are required")
    device_id = str(uuid.uuid4())
    token = secrets.token_urlsafe(32)
    token_hash = token_sha256(token)
    payload = {
        "p_cabinet_id": device_id,
        "p_name": cabinet_name.strip() or "Arcade Cabinet",
        "p_serial": cabinet_serial.strip() or "UNASSIGNED",
        "p_version": version.strip() or "unknown",
        "p_token_hash": token_hash,
        "p_scopes": SCOPES,
    }
    if rpc_caller is None:
        import requests

        def rpc_caller(**kwargs):
            return requests.post(**kwargs)

    response = rpc_caller(
        url=f"{endpoint}/rest/v1/rpc/factory_issue_cabinet_credential",
        headers={
            "apikey": privileged,
            "Authorization": f"Bearer {privileged}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=20,
    )
    if not getattr(response, "ok", False):
        body = getattr(response, "text", "")
        raise RuntimeError(f"factory credential RPC failed: HTTP {getattr(response, 'status_code', '?')} {body[:300]}")
    result = response.json()
    row = result[0] if isinstance(result, list) and result else result
    if not isinstance(row, dict):
        raise RuntimeError("factory credential RPC returned an invalid response")
    returned_id = str(row.get("cabinet_id") or "").lower()
    returned_scopes = list(row.get("scopes") or [])
    if returned_id != device_id or set(returned_scopes) != set(SCOPES):
        raise RuntimeError("factory credential RPC did not confirm the requested identity and scopes")
    return {
        "device_id": device_id,
        "device_token": token,
        "token_hash": token_hash,
        "credential_id": row.get("credential_id"),
        "scopes": returned_scopes,
    }


def _rewrite_env(path: Path, values: dict[str, str], removals: set[str]) -> bytes:
    original = path.read_bytes() if path.exists() else b""
    text = original.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in text else "\n"
    remaining = dict(values)
    output: list[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in removals:
                continue
            if key in remaining:
                output.append(f"{key}={remaining.pop(key)}")
                continue
        output.append(raw_line)
    output.extend(f"{key}={value}" for key, value in remaining.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".provisioning.tmp")
    temporary.write_text(newline.join(output).rstrip() + newline, encoding="utf-8")
    os.replace(temporary, path)
    return original


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".provisioning.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def _cabinet_id_from_status(response: dict[str, Any]) -> str:
    row = response.get("cabinet") or {}
    return str(row.get("id") or row.get("cabinet_id") or "").strip().lower()


def install_scoped_identity(
    *,
    repo_root: Path,
    drive_root: Path,
    device_id: str,
    device_token: str,
    supabase_url: str,
    publishable_key: str,
    device_name: str,
    device_serial: str,
    vault_writer: Callable[..., Path] | None = None,
    status_client: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Atomically install and verify a scoped identity on its final cabinet."""
    if any(os.environ.get(key, "").strip() for key in PRIVILEGED_KEYS):
        raise RuntimeError("target provisioning refuses a process containing a Supabase service-role key")
    repo = repo_root.resolve()
    root = drive_root.resolve()
    if not repo.is_dir() or not root.is_dir() or repo.parent != root:
        raise ValueError("repo_root must be the Arcade Assistant repository directly under drive_root")
    aa_topology = inspect_aa_topology(root, repo)
    if not aa_topology.is_canonical:
        raise RuntimeError(
            f"target provisioning requires one real drive-root .aa store ({aa_topology.kind}): {aa_topology.detail}"
        )
    try:
        canonical_id = str(uuid.UUID(device_id.strip()))
    except ValueError as exc:
        raise ValueError("device_id must be a canonical UUID") from exc
    if canonical_id != device_id.strip().lower() or uuid.UUID(canonical_id).version != 4:
        raise ValueError("device_id must be a canonical UUIDv4")
    token = device_token.strip()
    if len(token) < 32:
        raise ValueError("device token is too short")
    url = supabase_url.strip().rstrip("/")
    public_key = publishable_key.strip()
    if not url.startswith("https://") or not public_key:
        raise ValueError("Supabase URL and publishable key are required")

    from secrets_loader import _dpapi_decrypt, save_secrets
    from backend.services.cabinet_api_client import post_cabinet_action

    vault_writer = vault_writer or save_secrets
    status_client = status_client or post_cabinet_action
    env_path = repo / ".env"
    device_path = root / ".aa" / "device_id.txt"
    manifest_path = root / ".aa" / "cabinet_manifest.json"
    vault_path = root / ".aa" / "credentials.dat"
    receipt_path = root / ".aa" / "provisioning_receipt.json"
    paths = [env_path, device_path, manifest_path, vault_path, receipt_path]
    snapshots = {path: (path.read_bytes() if path.exists() else None) for path in paths}
    previous_env = {key: os.environ.get(key) for key in ("AA_DEVICE_ID", "AA_DEVICE_TOKEN", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "AA_DRIVE_ROOT")}

    try:
        _rewrite_env(
            env_path,
            {"AA_DEVICE_ID": canonical_id},
            {"AA_DEVICE_TOKEN", "AA_SERVICE_TOKEN", "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"},
        )
        _write_atomic(device_path, (canonical_id + "\n").encode("utf-8"))
        manifest: dict[str, Any] = {}
        if snapshots[manifest_path]:
            manifest = json.loads(snapshots[manifest_path].decode("utf-8-sig"))
        manifest.update(
            {
                "device_id": canonical_id,
                "device_name": device_name.strip() or "Arcade Cabinet",
                "device_serial": device_serial.strip() or "UNASSIGNED",
                "identity_source": "factory_bench",
                "provisioned_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        _write_atomic(manifest_path, (json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
        vault_writer(
            {
                "AA_DEVICE_TOKEN": token,
                "SUPABASE_URL": url,
                "SUPABASE_PUBLISHABLE_KEY": public_key,
            },
            credentials_path=vault_path,
        )
        vault_payload = json.loads(vault_path.read_text(encoding="utf-8"))
        vault_keys = set(vault_payload.get("secrets") or {})
        if vault_keys != {"AA_DEVICE_TOKEN", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY"}:
            raise RuntimeError("cabinet vault readback did not contain the exact scoped credential set")
        if token in vault_path.read_text(encoding="utf-8"):
            raise RuntimeError("plaintext device token appeared in the cabinet vault")

        if vault_writer is save_secrets:
            decrypted = {
                key: _dpapi_decrypt(bytes.fromhex(encoded))
                for key, encoded in vault_payload["secrets"].items()
            }
            expected = {
                "AA_DEVICE_TOKEN": token,
                "SUPABASE_URL": url,
                "SUPABASE_PUBLISHABLE_KEY": public_key,
            }
            if decrypted != expected:
                raise RuntimeError("machine-bound cabinet vault decrypt readback failed")

        os.environ.update(
            {
                "AA_DEVICE_ID": canonical_id,
                "AA_DEVICE_TOKEN": token,
                "SUPABASE_URL": url,
                "SUPABASE_PUBLISHABLE_KEY": public_key,
                "AA_DRIVE_ROOT": str(root),
            }
        )
        response = status_client("status", timeout=20)
        if _cabinet_id_from_status(response) != canonical_id:
            raise RuntimeError("cabinet-api status did not confirm the installed device identity")

        if device_path.read_text(encoding="utf-8-sig").strip().lower() != canonical_id:
            raise RuntimeError("device_id.txt readback failed")
        if json.loads(manifest_path.read_text(encoding="utf-8-sig")).get("device_id", "").lower() != canonical_id:
            raise RuntimeError("cabinet manifest readback failed")
        receipt = {
            "device_id": canonical_id,
            "registration_verified": True,
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "scopes": SCOPES,
            "credential_model": "scoped-device-token",
        }
        _write_atomic(receipt_path, (json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
        return receipt
    except Exception:
        for path, original in snapshots.items():
            if original is None:
                path.unlink(missing_ok=True)
            else:
                _write_atomic(path, original)
            path.with_name(path.name + ".tmp").unlink(missing_ok=True)
            path.with_name(path.name + ".provisioning.tmp").unlink(missing_ok=True)
        raise
    finally:
        for key, value in previous_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _issue_command(args: argparse.Namespace) -> int:
    service_key = next((os.environ.get(key, "").strip() for key in PRIVILEGED_KEYS if os.environ.get(key, "").strip()), "")
    if not service_key:
        raise RuntimeError("factory station requires SUPABASE_SERVICE_ROLE_KEY in its secured process environment")
    result = issue_scoped_credential(
        supabase_url=args.supabase_url,
        service_role_key=service_key,
        cabinet_name=args.name,
        cabinet_serial=args.serial,
        version=args.version,
    )
    print("Factory credential issued. Transfer these values directly to the final cabinet:")
    print(f"DEVICE_ID={result['device_id']}")
    print(f"DEVICE_TOKEN={result['device_token']}")
    print("The plaintext token will not be shown or stored again.")
    result["device_token"] = ""
    service_key = ""
    return 0


def _install_command(args: argparse.Namespace) -> int:
    token = sys.stdin.readline().strip()
    if not token:
        raise RuntimeError("device token must be supplied on standard input")
    receipt = install_scoped_identity(
        repo_root=Path(args.repo_root),
        drive_root=Path(args.drive_root),
        device_id=args.device_id,
        device_token=token,
        supabase_url=args.supabase_url,
        publishable_key=args.publishable_key,
        device_name=args.name,
        device_serial=args.serial,
    )
    token = ""
    print(f"Cabinet provisioning verified for {receipt['device_id']}.")
    print("Activate this cabinet's LaunchBox and LEDBlinky seats, then run provisioned preflight.")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    issue = commands.add_parser("issue", help="Issue at a secured factory station")
    issue.add_argument("--supabase-url", required=True)
    issue.add_argument("--name", required=True)
    issue.add_argument("--serial", required=True)
    issue.add_argument("--version", default="unknown")
    issue.set_defaults(handler=_issue_command)
    install = commands.add_parser("install", help="Install on the final cabinet; reads token from stdin")
    install.add_argument("--repo-root", required=True)
    install.add_argument("--drive-root", required=True)
    install.add_argument("--device-id", required=True)
    install.add_argument("--supabase-url", required=True)
    install.add_argument("--publishable-key", required=True)
    install.add_argument("--name", required=True)
    install.add_argument("--serial", required=True)
    install.set_defaults(handler=_install_command)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
