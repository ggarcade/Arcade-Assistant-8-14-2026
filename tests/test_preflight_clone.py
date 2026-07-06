import importlib.util
import sys
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "preflight_clone.py"

SPEC = importlib.util.spec_from_file_location("preflight_clone", SCRIPT_PATH)
preflight = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = preflight
SPEC.loader.exec_module(preflight)


def make_master_build(tmp_path):
    root = tmp_path / "Arcade Assistant Master Build"
    repo = root / "Arcade Assistant Local"
    (repo / "frontend" / "dist").mkdir(parents=True)
    (repo / "gateway" / "node_modules").mkdir(parents=True)
    (repo / "gateway").mkdir(exist_ok=True)
    (repo / "backend").mkdir(exist_ok=True)
    (root / "LaunchBox" / "Data").mkdir(parents=True)
    (root / "Emulators").mkdir()
    (root / "Gun Build" / "Emulators" / "RetroArch").mkdir(parents=True)

    (repo / "start-aa.bat").write_text("@echo off\n", encoding="utf-8")
    (repo / "frontend" / "dist" / "index.html").write_text("<html></html>\n", encoding="utf-8")
    (repo / "gateway" / "server.js").write_text("console.log('gateway')\n", encoding="utf-8")
    (repo / ".env").write_text("SUPABASE_SERVICE_KEY=VAULT_MANAGED\n", encoding="utf-8")
    (repo / "backend" / "app.py").write_text("print('backend')\n", encoding="utf-8")
    (root / "LaunchBox" / "LaunchBox.exe").write_text("stub\n", encoding="utf-8")
    (root / "LaunchBox" / "Data" / "Emulators.xml").write_text("<Emulators />\n", encoding="utf-8")
    (root / "Gun Build" / "Emulators" / "RetroArch" / "retroarch.exe").write_text(
        "stub\n", encoding="utf-8"
    )
    return root


def run(root):
    return preflight.run_preflight(
        root,
        now=datetime(2026, 6, 9, 12, 0, 0),
        write_markdown=False,
    )


def test_ready_fixture_passes(tmp_path):
    report = run(make_master_build(tmp_path))

    assert report.verdict == preflight.VERDICT_READY
    assert report.blockers == []


def test_fake_jwt_blocks_without_exposing_value(tmp_path):
    root = make_master_build(tmp_path)
    token = "eyJ" + "A" * 24
    (root / "Arcade Assistant Local" / "unsafe.txt").write_text(
        f"TOKEN={token}\n",
        encoding="utf-8",
    )

    report = run(root)

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any("JWT-shaped content" in item for item in report.blockers)
    assert all(token not in item for item in report.blockers)


def test_env_backup_blocks(tmp_path):
    root = make_master_build(tmp_path)
    (root / "Arcade Assistant Local" / ".env.bak-20260609").write_text(
        "SUPABASE_SERVICE_KEY=VAULT_MANAGED\n",
        encoding="utf-8",
    )

    report = run(root)

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any(".env.bak-20260609" in item for item in report.blockers)


def test_drive_level_identity_blocks(tmp_path):
    root = make_master_build(tmp_path)
    (root / ".aa").mkdir()
    (root / ".aa" / "device_id.txt").write_text("cabinet-id\n", encoding="utf-8")

    report = run(root)

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any(".aa/device_id.txt" in item for item in report.blockers)


def test_missing_frontend_dist_blocks(tmp_path):
    root = make_master_build(tmp_path)
    (root / "Arcade Assistant Local" / "frontend" / "dist" / "index.html").unlink()

    report = run(root)

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert any("frontend/dist/index.html" in item for item in report.blockers)


def test_package_script_points_to_clone_runner():
    import json

    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))

    assert package["scripts"]["preflight:clone"] == "python scripts/preflight_clone.py"
