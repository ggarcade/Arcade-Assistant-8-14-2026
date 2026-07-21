from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts import migrate_legacy_vault as migration


DEVICE_ID = "2de61219-ce22-43a8-b2a9-3e8a2c54aa96"
TOKEN = "scoped-device-token-value"
PUBLIC_KEY = "sb_publishable_public-value"
SUPABASE_URL = "https://example.supabase.co"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _fixture(tmp_path: Path) -> tuple[Path, Path, Path, bytes]:
    root = tmp_path / "cabinet"
    repo = root / "Arcade Assistant Local"
    repo.mkdir(parents=True)
    _write(repo / "secrets_loader.py", "# fixture\n")
    _write(repo / ".env", f"AA_DEVICE_ID={DEVICE_ID}\nSUPABASE_URL={SUPABASE_URL}\n")
    _write(root / ".aa" / "device_id.txt", DEVICE_ID + "\n")
    _write(root / ".aa" / "cabinet_manifest.json", json.dumps({"device_id": DEVICE_ID}))
    original = (
        json.dumps(
            {
                "version": 1,
                "machine_bound": True,
                "secrets": {
                    "AA_SERVICE_TOKEN": TOKEN.encode().hex(),
                    "SUPABASE_PUBLISHABLE_KEY": PUBLIC_KEY.encode().hex(),
                },
            },
            indent=2,
        )
        + "\n"
    ).encode()
    vault = root / ".aa" / "credentials.dat"
    vault.write_bytes(original)
    return root, repo, vault, original


def _decrypt(value: bytes) -> str:
    return value.decode()


def _encrypt(value: str) -> bytes:
    return value.encode()


def _loader(path: Path) -> bool:
    payload = json.loads(path.read_text(encoding="utf-8"))
    for key, value in payload["secrets"].items():
        os.environ[key] = bytes.fromhex(value).decode()
    return True


def _status(action: str, timeout: int) -> dict:
    assert action == "status"
    assert timeout == 20
    assert os.environ["AA_DEVICE_ID"] == DEVICE_ID
    assert os.environ["AA_DEVICE_TOKEN"] == TOKEN
    assert os.environ["SUPABASE_PUBLISHABLE_KEY"] == PUBLIC_KEY
    return {"cabinet": {"id": DEVICE_ID, "status": "online"}}


def _migrate(root: Path, repo: Path, tmp_path: Path, **kwargs):
    return migration.migrate_legacy_vault(
        repo_root=repo,
        drive_root=root,
        backup_root=tmp_path / "off-drive-backups",
        encryptor=_encrypt,
        decryptor=_decrypt,
        loader=_loader,
        loader_probe=lambda _repo, _drive: True,
        status_client=_status,
        **kwargs,
    )


def test_migration_moves_ciphertext_verbatim_and_verifies(tmp_path):
    root, repo, vault, original = _fixture(tmp_path)

    receipt = _migrate(root, repo, tmp_path)

    payload = json.loads(vault.read_text(encoding="utf-8"))
    original_payload = json.loads(original)
    assert receipt["status"] == "migrated"
    assert receipt["topology"] == "drive-root-only"
    assert payload["version"] == 2
    assert payload["credential_model"] == "scoped-device-token"
    assert set(payload["secrets"]) == migration.SCOPED_KEYS
    assert payload["secrets"]["AA_DEVICE_TOKEN"] == original_payload["secrets"]["AA_SERVICE_TOKEN"]
    assert payload["secrets"]["SUPABASE_PUBLISHABLE_KEY"] == original_payload["secrets"]["SUPABASE_PUBLISHABLE_KEY"]
    backup = Path(receipt["backup_path"])
    assert backup.read_bytes() == original
    assert json.loads((root / ".aa" / "vault_migration_receipt.json").read_text())["registration_verified"] is True
    assert not vault.with_name("credentials.dat.migration.tmp").exists()


def test_migration_rolls_back_when_loader_rejects_new_vault(tmp_path):
    root, repo, vault, original = _fixture(tmp_path)

    with pytest.raises(migration.VaultMigrationError, match="original vault restored"):
        migration.migrate_legacy_vault(
            repo_root=repo,
            drive_root=root,
            backup_root=tmp_path / "off-drive-backups",
            encryptor=_encrypt,
            decryptor=_decrypt,
            loader=lambda _path: False,
            loader_probe=lambda _repo, _drive: True,
            status_client=_status,
        )

    assert vault.read_bytes() == original
    assert not (root / ".aa" / "vault_migration_receipt.json").exists()


def test_migration_rolls_back_when_clean_process_probe_fails(tmp_path):
    root, repo, vault, original = _fixture(tmp_path)

    with pytest.raises(migration.VaultMigrationError, match="original vault restored"):
        migration.migrate_legacy_vault(
            repo_root=repo,
            drive_root=root,
            backup_root=tmp_path / "off-drive-backups",
            encryptor=_encrypt,
            decryptor=_decrypt,
            loader=_loader,
            loader_probe=lambda _repo, _drive: False,
            status_client=_status,
        )

    assert vault.read_bytes() == original


def test_migration_rolls_back_when_receipt_write_fails(tmp_path, monkeypatch):
    root, repo, vault, original = _fixture(tmp_path)
    atomic_write = migration._atomic_write

    def fail_receipt(path: Path, data: bytes) -> None:
        if path.name == "vault_migration_receipt.json":
            raise OSError("injected receipt failure")
        atomic_write(path, data)

    monkeypatch.setattr(migration, "_atomic_write", fail_receipt)
    with pytest.raises(migration.VaultMigrationError, match="original vault restored"):
        _migrate(root, repo, tmp_path)

    assert vault.read_bytes() == original
    assert not (root / ".aa" / "vault_migration_receipt.json").exists()


def test_migration_refuses_independent_drive_and_repo_stores(tmp_path):
    root, repo, vault, original = _fixture(tmp_path)
    (repo / ".aa").mkdir()

    with pytest.raises(migration.VaultMigrationError, match="independent credential stores"):
        _migrate(root, repo, tmp_path)

    assert vault.read_bytes() == original


def test_topology_accepts_two_paths_that_resolve_to_one_store(tmp_path, monkeypatch):
    root, repo, _vault, _original = _fixture(tmp_path)
    (repo / ".aa").mkdir()
    monkeypatch.setattr(migration.os.path, "samefile", lambda _left, _right: True)

    assert migration.classify_aa_topology(root, repo) == "shared-store"


def test_migration_refuses_identity_mismatch_before_backup(tmp_path):
    root, repo, vault, original = _fixture(tmp_path)
    _write(root / ".aa" / "device_id.txt", "7090ba15-dd77-47df-8b0e-e4731c7bc033\n")

    with pytest.raises(migration.VaultMigrationError, match="identity differs"):
        _migrate(root, repo, tmp_path)

    assert vault.read_bytes() == original
    assert not (tmp_path / "off-drive-backups").exists()


@pytest.mark.parametrize(
    "payload",
    [
        {"version": 1, "machine_bound": True, "secrets": {"AA_SERVICE_TOKEN": "00"}},
        {"version": 2, "machine_bound": True, "secrets": {"AA_SERVICE_TOKEN": "00", "SUPABASE_PUBLISHABLE_KEY": "00"}},
        {"version": 1, "machine_bound": False, "secrets": {"AA_SERVICE_TOKEN": "00", "SUPABASE_PUBLISHABLE_KEY": "00"}},
    ],
)
def test_migration_refuses_unexpected_vault_contract_before_backup(tmp_path, payload):
    root, repo, vault, original = _fixture(tmp_path)
    vault.write_text(json.dumps(payload), encoding="utf-8")
    changed = vault.read_bytes()

    with pytest.raises(migration.VaultMigrationError, match="exact supported migration contract"):
        _migrate(root, repo, tmp_path)

    assert vault.read_bytes() == changed
    assert changed != original
    assert not (tmp_path / "off-drive-backups").exists()


def test_migration_refuses_remote_identity_mismatch_without_mutation(tmp_path):
    root, repo, vault, original = _fixture(tmp_path)

    with pytest.raises(migration.VaultMigrationError, match="pre-migration verification"):
        migration.migrate_legacy_vault(
            repo_root=repo,
            drive_root=root,
            backup_root=tmp_path / "off-drive-backups",
            encryptor=_encrypt,
            decryptor=_decrypt,
            loader=_loader,
            loader_probe=lambda _repo, _drive: True,
            status_client=lambda *_args, **_kwargs: {"cabinet": {"id": "7090ba15-dd77-47df-8b0e-e4731c7bc033"}},
        )

    assert vault.read_bytes() == original
    assert not (tmp_path / "off-drive-backups").exists()


def test_already_scoped_vault_is_idempotent(tmp_path):
    root, repo, vault, _original = _fixture(tmp_path)
    payload = {
        "version": 2,
        "machine_bound": True,
        "credential_model": "scoped-device-token",
        "secrets": {
            "AA_DEVICE_TOKEN": TOKEN.encode().hex(),
            "SUPABASE_URL": SUPABASE_URL.encode().hex(),
            "SUPABASE_PUBLISHABLE_KEY": PUBLIC_KEY.encode().hex(),
        },
    }
    vault.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    before = vault.read_bytes()

    result = _migrate(root, repo, tmp_path)

    assert result["status"] == "already_scoped"
    assert vault.read_bytes() == before
    assert not (tmp_path / "off-drive-backups").exists()


def test_launcher_contract_uses_exit_markers_and_opens_only_8787():
    repo = Path(__file__).resolve().parents[1]
    launcher = (repo / "start-aa.bat").read_text(encoding="utf-8")
    backend = (repo / "scripts" / "run-backend.bat").read_text(encoding="utf-8")
    gateway = (repo / "scripts" / "run-gateway.bat").read_text(encoding="utf-8")

    assert "BACKEND_EXIT_MARKER" in launcher
    assert "GATEWAY_EXIT_MARKER" in launcher
    assert "Internal backend exited before becoming ready" in launcher
    assert "User-facing gateway exited before becoming ready" in launcher
    assert "Probable cause ^(last error lines in backend.log^)" in launcher
    assert "Probable cause ^(last error lines in gateway.log^)" in launcher
    assert 'start "" "http://127.0.0.1:8787/assistants"' in launcher
    assert 'start "" "http://127.0.0.1:8000' not in launcher
    assert "backend.exit" in backend
    assert "gateway.exit" in gateway
