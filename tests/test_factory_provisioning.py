from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts import factory_provision
from backend.services.cabinet_identity import require_local_identity
import secrets_loader


DEVICE_ID = "2de61219-ce22-43a8-b2a9-3e8a2c54aa96"


class Response:
    ok = True
    status_code = 200
    text = ""

    def __init__(self, row):
        self.row = row

    def json(self):
        return [self.row]


def test_factory_issuance_sends_hash_only_and_exact_scopes():
    captured = {}

    def rpc(**kwargs):
        captured.update(kwargs)
        payload = kwargs["json"]
        return Response(
            {
                "cabinet_id": payload["p_cabinet_id"],
                "credential_id": "73d8f6d4-c7fd-4f42-a1bc-2f25dce9e278",
                "scopes": payload["p_scopes"],
            }
        )

    result = factory_provision.issue_scoped_credential(
        supabase_url="https://example.supabase.co",
        service_role_key="factory-role-key",
        cabinet_name="Cabinet One",
        cabinet_serial="SERIAL-1",
        version="2.0",
        rpc_caller=rpc,
    )

    body = captured["json"]
    assert set(body) == {"p_cabinet_id", "p_name", "p_serial", "p_version", "p_token_hash", "p_scopes"}
    assert len(body["p_token_hash"]) == 64
    assert body["p_token_hash"] == factory_provision.token_sha256(result["device_token"])
    assert result["device_token"] not in json.dumps(body)
    assert body["p_scopes"] == ["ai", "heartbeat", "telemetry", "scores"]


def _target(tmp_path: Path):
    root = tmp_path / "cabinet"
    repo = root / "Arcade Assistant Local"
    repo.mkdir(parents=True)
    (root / ".aa").mkdir()
    (root / ".aa" / "manifest.json").write_text('{"schema_version":1}\n', encoding="utf-8")
    (repo / ".env").write_text(
        "AA_DEVICE_ID=generate-a-uuid-on-first-boot\nAA_DEVICE_TOKEN=old\nAA_SERVICE_TOKEN=old\nAA_DRIVE_ROOT=X:\\\n",
        encoding="utf-8",
    )
    return root, repo


def test_target_install_rejects_independent_aa_stores_before_mutation(tmp_path, monkeypatch):
    root, repo = _target(tmp_path)
    (repo / ".aa").mkdir()
    (repo / ".aa" / "credentials.dat").write_text("{}\n", encoding="utf-8")
    before = (repo / ".env").read_bytes()
    for key in factory_provision.PRIVILEGED_KEYS:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(RuntimeError, match="independent"):
        factory_provision.install_scoped_identity(
            repo_root=repo,
            drive_root=root,
            device_id=DEVICE_ID,
            device_token="t" * 48,
            supabase_url="https://example.supabase.co",
            publishable_key="public",
            device_name="Cabinet",
            device_serial="Serial",
        )

    assert (repo / ".env").read_bytes() == before
    assert not (root / ".aa" / "device_id.txt").exists()


def _fake_vault_writer(secrets, credentials_path):
    credentials_path.parent.mkdir(parents=True, exist_ok=True)
    credentials_path.write_text(
        json.dumps({"version": 2, "machine_bound": True, "secrets": {key: "encrypted" for key in secrets}}),
        encoding="utf-8",
    )
    return credentials_path


def test_target_install_writes_one_identity_and_scoped_vault(tmp_path, monkeypatch):
    root, repo = _target(tmp_path)
    for key in factory_provision.PRIVILEGED_KEYS:
        monkeypatch.delenv(key, raising=False)

    receipt = factory_provision.install_scoped_identity(
        repo_root=repo,
        drive_root=root,
        device_id=DEVICE_ID,
        device_token="t" * 48,
        supabase_url="https://example.supabase.co",
        publishable_key="sb_publishable_public",
        device_name="Cabinet One",
        device_serial="SERIAL-1",
        vault_writer=_fake_vault_writer,
        status_client=lambda action, timeout: {"cabinet": {"id": DEVICE_ID, "status": "online"}},
    )

    env_text = (repo / ".env").read_text(encoding="utf-8")
    assert f"AA_DEVICE_ID={DEVICE_ID}" in env_text
    assert "AA_DEVICE_TOKEN=" not in env_text
    assert "AA_SERVICE_TOKEN=" not in env_text
    assert (root / ".aa" / "device_id.txt").read_text(encoding="utf-8").strip() == DEVICE_ID
    assert json.loads((root / ".aa" / "cabinet_manifest.json").read_text())["device_id"] == DEVICE_ID
    assert receipt["registration_verified"] is True
    assert "device_token" not in json.dumps(receipt).lower()
    assert set(json.loads((root / ".aa" / "credentials.dat").read_text())["secrets"]) == {
        "AA_DEVICE_TOKEN",
        "SUPABASE_URL",
        "SUPABASE_PUBLISHABLE_KEY",
    }


def test_target_install_rolls_back_every_file_when_status_rejects(tmp_path, monkeypatch):
    root, repo = _target(tmp_path)
    manifest = root / ".aa" / "cabinet_manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text('{"device_id":"old"}\n', encoding="utf-8")
    before = {path: path.read_bytes() for path in (repo / ".env", manifest)}
    for key in factory_provision.PRIVILEGED_KEYS:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(RuntimeError, match="status did not confirm"):
        factory_provision.install_scoped_identity(
            repo_root=repo,
            drive_root=root,
            device_id=DEVICE_ID,
            device_token="t" * 48,
            supabase_url="https://example.supabase.co",
            publishable_key="sb_publishable_public",
            device_name="Cabinet One",
            device_serial="SERIAL-1",
            vault_writer=_fake_vault_writer,
            status_client=lambda *_args, **_kwargs: {"cabinet": {"id": "55a9cb7a-b67a-4bf1-ae0b-0ef19e303cb4"}},
        )

    assert (repo / ".env").read_bytes() == before[repo / ".env"]
    assert manifest.read_bytes() == before[manifest]
    assert not (root / ".aa" / "credentials.dat").exists()
    assert not (root / ".aa" / "device_id.txt").exists()


def test_target_install_rejects_service_role_process_before_mutation(tmp_path, monkeypatch):
    root, repo = _target(tmp_path)
    before = (repo / ".env").read_bytes()
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "factory-role-key")
    with pytest.raises(RuntimeError, match="refuses"):
        factory_provision.install_scoped_identity(
            repo_root=repo,
            drive_root=root,
            device_id=DEVICE_ID,
            device_token="t" * 48,
            supabase_url="https://example.supabase.co",
            publishable_key="public",
            device_name="Cabinet",
            device_serial="Serial",
        )
    assert (repo / ".env").read_bytes() == before


def test_require_local_identity_rejects_mismatch_without_repair(tmp_path):
    root, repo = _target(tmp_path)
    (repo / ".env").write_text(f"AA_DEVICE_ID={DEVICE_ID}\n", encoding="utf-8")
    (root / ".aa").mkdir(parents=True, exist_ok=True)
    (root / ".aa" / "device_id.txt").write_text(DEVICE_ID + "\n", encoding="utf-8")
    (root / ".aa" / "cabinet_manifest.json").write_text(
        json.dumps({"device_id": "55a9cb7a-b67a-4bf1-ae0b-0ef19e303cb4"}), encoding="utf-8"
    )
    before = (root / ".aa" / "cabinet_manifest.json").read_bytes()
    with pytest.raises(RuntimeError, match="identity mismatch"):
        require_local_identity(root, env={"AA_ENV_FILE": str(repo / ".env")})
    assert (root / ".aa" / "cabinet_manifest.json").read_bytes() == before


def test_vault_uses_actual_drive_root_and_blank_env_is_replaced(tmp_path, monkeypatch):
    root = tmp_path / "cabinet"
    monkeypatch.setenv("AA_DRIVE_ROOT", str(root))
    monkeypatch.setenv("AA_DEVICE_TOKEN", "")
    monkeypatch.setattr(secrets_loader, "_dpapi_encrypt", lambda value: value.encode())
    monkeypatch.setattr(secrets_loader, "_dpapi_decrypt", lambda value: value.decode())
    path = secrets_loader.save_secrets(
        {
            "AA_DEVICE_TOKEN": "scoped-token",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "public",
        }
    )
    assert path == root / ".aa" / "credentials.dat"
    assert secrets_loader.load_secrets() is True
    assert os.environ["AA_DEVICE_TOKEN"] == "scoped-token"


def test_factory_migration_is_invoker_only_and_service_role_only():
    migration = (Path(__file__).parents[1] / "supabase" / "migrations" / "20260720210904_factory_issue_cabinet_credential.sql").read_text().lower()
    assert "security invoker" in migration
    assert "security definer" not in migration
    assert "from public, anon, authenticated" in migration
    assert "to service_role" in migration
    assert "p_token_hash" in migration
    assert "p_device_token" not in migration


def test_shared_edge_auth_exports_scoped_contract_and_blocks_bad_token_fallback():
    auth = (Path(__file__).parents[1] / "supabase" / "functions" / "_shared" / "auth.ts").read_text(encoding="utf-8")
    assert "export async function authenticateDevice" in auth
    assert 'from("cabinet_credentials")' in auth
    assert '.eq("token_hash", tokenHash)' in auth
    assert "Cabinet credential is inactive" in auth
    assert "Never fall back to device-id-only authentication" in auth
    assert 'scoped.scopes.includes("ai")' in auth
    assert "requiredScope: string" in auth
    assert "Promise<Response | null>" in auth
    assert '.from("cabinet_config")' not in auth


def test_legacy_vault_initializer_cannot_create_privileged_credentials():
    legacy = (Path(__file__).parents[1] / "encrypt_secrets.py").read_text(encoding="utf-8")
    assert "save_secrets" not in legacy
    assert "legacy vault initializer is retired" in legacy
    assert "provision_and_verify.ps1" in legacy
