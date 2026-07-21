import importlib.util
import hashlib
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "preflight_clone.py"
SPEC = importlib.util.spec_from_file_location("preflight_clone", SCRIPT_PATH)
preflight = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = preflight
SPEC.loader.exec_module(preflight)


def _write(path: Path, value: str | bytes = "fixture\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        path.write_bytes(value)
    else:
        path.write_text(value, encoding="utf-8")


def make_master_build(tmp_path: Path) -> Path:
    root = tmp_path / "Arcade Assistant Target"
    repo = root / preflight.REPO_DIR_NAME
    _write(repo / "start-aa.bat", "@echo off\n")
    _write(repo / "frontend" / "dist" / "index.html", "<html></html>\n")
    _write(repo / "frontend" / "node_modules" / "electron" / "dist" / "electron.exe", b"electron")
    _write(repo / "node_modules" / "gateway" / "index.js")
    _write(repo / "gateway" / "server.js", "console.log('gateway')\n")
    _write(
        repo / ".env",
        "\n".join(
            [
                f"AA_DEVICE_ID={preflight.UNPROVISIONED_DEVICE_ID}",
                "AA_DEVICE_TOKEN=",
                "AA_SERVICE_TOKEN=",
                "AA_PROVISIONING_TOKEN=",
                "SUPABASE_SERVICE_KEY=",
                "SUPABASE_SERVICE_ROLE_KEY=",
                "SUPABASE_ANON_KEY=eyJ" + "A" * 24,
                "",
            ]
        ),
    )
    _write(repo / "backend" / "app.py", "print('backend')\n")
    _write(repo / "backend" / "data" / "known_encoders.json", "[]\n")
    _write(repo / "backend" / "configs" / "encoder_boards.json", '{"profiles":[]}\n')
    _write(repo / "gateway" / "data" / "dewey_art_index.json", "{}\n")
    _write(repo / "backend" / "data" / "dewey_library_index_v1.json", "{}\n")
    _write(repo / "backend" / "data" / "dewey_library_index_nes_v1.json", "{}\n")
    _write(repo / "backend" / "cache" / "launchbox_parser_cache.json", "{}\n")
    _write(repo / "prompts" / "dewey.prompt")
    _write(repo / "docs" / "config" / "operational_sequence_manifest.yaml", "version: 1\n")
    wheel = repo / "runtime" / "python" / "wheels" / "fixture.whl"
    requirements = repo / "backend" / "requirements.txt"
    _write(wheel, b"wheel")
    _write(requirements, "fixture==1\n")
    _write(
        repo / "runtime" / "python" / "manifest.json",
        json.dumps(
            {
                "schema_version": 1,
                "python": "3.11",
                "requirements_sha256": hashlib.sha256(
                    requirements.read_bytes().replace(b"\r\n", b"\n")
                ).hexdigest(),
                "wheels": {"fixture.whl": hashlib.sha256(wheel.read_bytes()).hexdigest()},
            }
        ),
    )
    _write(root / "LaunchBox" / "LaunchBox.exe")
    _write(root / "LaunchBox" / "Data" / "Emulators.xml", "<Emulators />\n")
    (root / "Emulators").mkdir(parents=True)
    _write(root / "Gun Build" / "Emulators" / "RetroArch" / "retroarch.exe")
    _write(root / ".aa" / "manifest.json", '{"schema_version":1}\n')
    return root


def run(root: Path, *, stage: str = "sealed", **kwargs):
    return preflight.run_preflight(
        root,
        stage=stage,
        now=datetime(2026, 7, 20, 12, 0, 0),
        write_markdown=False,
        check_host_runtime=False,
        **kwargs,
    )


def test_sealed_fixture_passes(tmp_path):
    report = run(make_master_build(tmp_path))
    assert report.verdict == preflight.VERDICT_READY, report.blockers
    assert report.blockers == []


def test_preflight_rejects_independent_aa_stores(tmp_path):
    root = make_master_build(tmp_path)
    repo_aa = root / preflight.REPO_DIR_NAME / ".aa"
    _write(repo_aa / "manifest.json", '{"schema_version":2}\n')

    report = run(root)

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any("independent" in item and ".aa topology" in item for item in report.blockers)


def test_preflight_rejects_shared_source_alias_until_seal_normalizes_it(tmp_path):
    root = make_master_build(tmp_path)
    repo_aa = root / preflight.REPO_DIR_NAME / ".aa"
    drive_aa = root / ".aa"
    drive_aa.rename(repo_aa)
    if os.name == "nt":
        completed = subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "mklink", "/J", str(drive_aa), str(repo_aa)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr or completed.stdout
    else:
        drive_aa.symlink_to(repo_aa, target_is_directory=True)

    report = run(root)

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any("shared-drive-alias" in item and ".aa topology" in item for item in report.blockers)


def test_public_anon_jwt_is_not_treated_as_private_secret(tmp_path):
    report = run(make_master_build(tmp_path))
    assert not any("JWT-shaped" in item for item in report.blockers)


def test_private_jwt_blocks_without_exposing_value(tmp_path):
    root = make_master_build(tmp_path)
    token = "eyJ" + "B" * 24
    _write(root / preflight.REPO_DIR_NAME / "unsafe.txt", f"TOKEN={token}\n")
    report = run(root)
    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any("JWT-shaped private content" in item for item in report.blockers)
    assert all(token not in item for item in report.blockers)


def test_credential_backup_and_service_key_block(tmp_path):
    root = make_master_build(tmp_path)
    _write(root / preflight.REPO_DIR_NAME / ".env.credentials.bak", "SUPABASE_SERVICE_KEY=sb_secret_" + "A" * 24)
    report = run(root)
    assert any("credential backup" in item for item in report.blockers)
    assert any("secret-key content" in item or "SUPABASE_SERVICE_KEY" in item for item in report.blockers)


def test_sealed_stage_rejects_all_identity_locations_and_licenses(tmp_path):
    root = make_master_build(tmp_path)
    repo = root / preflight.REPO_DIR_NAME
    _write(root / ".aa" / "device_id.txt", str(uuid.uuid4()))
    _write(root / ".aa" / "credentials.dat", "{}")
    _write(repo / ".aa" / "device_id.txt", str(uuid.uuid4()))
    _write(root / "LaunchBox" / "License.xml", "donor")
    _write(root / "LEDBlinky" / "Greg-greg@example.com_1.dat", "donor")
    report = run(root)
    assert sum("identity/vault leftover" in item for item in report.blockers) == 3
    assert any("donor license" in item for item in report.blockers)
    assert any("donor LEDBlinky" in item for item in report.blockers)


def test_internal_docs_and_missing_preserved_asset_block(tmp_path):
    root = make_master_build(tmp_path)
    repo = root / preflight.REPO_DIR_NAME
    _write(repo / "ROLLING_LOG.md", "internal")
    (repo / "gateway" / "data" / "dewey_art_index.json").unlink()
    report = run(root)
    assert any("ROLLING_LOG.md" in item for item in report.blockers)
    assert any("dewey_art_index.json" in item for item in report.blockers)


def test_provisioned_stage_requires_consistent_identity_vault_receipt_and_new_licenses(tmp_path):
    root = make_master_build(tmp_path)
    repo = root / preflight.REPO_DIR_NAME
    device_id = str(uuid.uuid4())
    env_path = repo / ".env"
    env_path.write_text(env_path.read_text(encoding="utf-8").replace(preflight.UNPROVISIONED_DEVICE_ID, device_id), encoding="utf-8")
    _write(root / ".aa" / "device_id.txt", device_id + "\n")
    _write(root / ".aa" / "cabinet_manifest.json", json.dumps({"device_id": device_id}))
    _write(
        root / ".aa" / "credentials.dat",
        json.dumps({"version": 2, "machine_bound": True, "credential_model": "scoped-device-token", "secrets": {"AA_DEVICE_TOKEN": "00"}}),
    )
    _write(root / ".aa" / "provisioning_receipt.json", json.dumps({"device_id": device_id, "registration_verified": True}))
    _write(root / "LaunchBox" / "License.xml", "new-launchbox")
    _write(root / "LEDBlinky" / "Customer-customer@example.com_1.dat", "new-led")
    report_path = tmp_path / "seal-report.json"
    _write(report_path, json.dumps({"removed_license_sha256": {"old": "0" * 64}}))

    report = run(
        root,
        stage="provisioned",
        seal_report=report_path,
        vault_decryptor=lambda _repo, _path, _payload: True,
    )
    assert report.verdict == preflight.VERDICT_READY, report.blockers


def test_provisioned_stage_rejects_donor_license_hash(tmp_path):
    root = make_master_build(tmp_path)
    repo = root / preflight.REPO_DIR_NAME
    device_id = str(uuid.uuid4())
    env_path = repo / ".env"
    env_path.write_text(env_path.read_text(encoding="utf-8").replace(preflight.UNPROVISIONED_DEVICE_ID, device_id), encoding="utf-8")
    _write(root / ".aa" / "device_id.txt", device_id)
    _write(root / ".aa" / "cabinet_manifest.json", json.dumps({"device_id": device_id}))
    _write(root / ".aa" / "credentials.dat", json.dumps({"version": 2, "machine_bound": True, "credential_model": "scoped-device-token", "secrets": {"AA_DEVICE_TOKEN": "00"}}))
    _write(root / ".aa" / "provisioning_receipt.json", json.dumps({"device_id": device_id, "registration_verified": True}))
    license_path = root / "LaunchBox" / "License.xml"
    _write(license_path, "copied-donor")
    _write(root / "LEDBlinky" / "Customer-customer@example.com_1.dat", "new-led")
    report_path = tmp_path / "seal-report.json"
    _write(report_path, json.dumps({"removed_license_sha256": {"LaunchBox/License.xml": hashlib.sha256(b"copied-donor").hexdigest()}}))
    report = run(root, stage="provisioned", seal_report=report_path, vault_decryptor=lambda *_args: True)
    assert any("matches the removed donor" in item for item in report.blockers)


def test_report_directory_must_be_outside_target(tmp_path):
    root = make_master_build(tmp_path)
    with pytest.raises(ValueError, match="outside"):
        preflight.run_preflight(root, report_dir=root / "reports")


def test_preflight_cli_exposes_factory_stages():
    args = preflight.parse_args(["--root", "X:\\\\", "--stage", "provisioned", "--seal-report", "report.json"])
    assert args.stage == "provisioned"
    assert args.seal_report == "report.json"
