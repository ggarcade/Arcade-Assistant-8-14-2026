from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "factory_seal.py"
SPEC = importlib.util.spec_from_file_location("factory_seal", SCRIPT_PATH)
factory_seal = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = factory_seal
SPEC.loader.exec_module(factory_seal)

PREFLIGHT_PATH = REPO_ROOT / "scripts" / "preflight_clone.py"
PREFLIGHT_SPEC = importlib.util.spec_from_file_location("factory_seal_preflight", PREFLIGHT_PATH)
preflight = importlib.util.module_from_spec(PREFLIGHT_SPEC)
assert PREFLIGHT_SPEC.loader is not None
sys.modules[PREFLIGHT_SPEC.name] = preflight
PREFLIGHT_SPEC.loader.exec_module(preflight)


def _write(path: Path, value: str | bytes = "fixture\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        path.write_bytes(value)
    else:
        path.write_text(value, encoding="utf-8")


def make_target(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "Arcade Assistant Target"
    repo = root / factory_seal.REPO_DIR_NAME

    _write(repo / "start-aa.bat", "@echo off\n")
    _write(repo / "backend" / "app.py", "fixture\n")
    _write(repo / "gateway" / "server.js", "fixture\n")
    _write(
        repo / ".env",
        "\n".join(
            [
                "AA_DEVICE_ID=donor-device",
                "AA_DEVICE_TOKEN=donor-token",
                "AA_SERVICE_TOKEN=legacy-token",
                "DEVICE_NAME=Greg Cabinet",
                "DEVICE_SERIAL=DONOR-001",
                "AA_DRIVE_ROOT=W:\\\\",
                "AA_IDENTITY_ROOT=W:\\\\.aa",
                "GEMINI_MODEL=gemini-3.5-flash",
                "SUPABASE_URL=https://example.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY=sb_publishable_fixture",
                "SUPABASE_SERVICE_ROLE_KEY=",
                "",
            ]
        ),
    )
    _write(repo / "frontend" / "dist" / "index.html")
    _write(repo / "frontend" / "node_modules" / "electron" / "dist" / "electron.exe", b"electron")
    _write(repo / "node_modules" / "gateway-dependency" / "index.js")
    _write(repo / "backend" / "data" / "known_encoders.json", "[]\n")
    _write(repo / "backend" / "configs" / "encoder_boards.json", '{"profiles": []}\n')
    _write(repo / "gateway" / "data" / "dewey_art_index.json", "{}\n")
    _write(repo / "backend" / "data" / "dewey_library_index_v1.json", "{}\n")
    _write(repo / "backend" / "data" / "dewey_library_index_nes_v1.json", "{}\n")
    _write(repo / "prompts" / "dewey.prompt")
    _write(repo / "backend" / "cache" / "launchbox_parser_cache.json", "{}\n")
    _write(repo / "runtime" / "python" / "wheels" / "fixture.whl", b"wheel")
    _write(repo / "backend" / "requirements.txt", "fixture==1\n")
    runtime_manifest = factory_seal._wheel_manifest(
        repo / "runtime" / "python" / "wheels",
        repo / "backend" / "requirements.txt",
    )
    _write(repo / "runtime" / "python" / "manifest.json", json.dumps(runtime_manifest))
    _write(repo / "docs" / "config" / "operational_sequence_manifest.yaml", "version: 1\n")

    _write(root / "LaunchBox" / "Data" / "Emulators.xml", "<Emulators />\n")
    _write(root / "LaunchBox" / "LaunchBox.exe", b"launchbox")
    _write(root / "Gun Build" / "Emulators" / "RetroArch" / "retroarch.exe", b"retroarch")
    _write(root / "LaunchBox" / "License.xml", "donor-launchbox-license\n")
    _write(root / "LEDBlinky" / "Greg_Ferguson-greg@example.com_4.dat", b"donor-led-license")
    _write(root / "LEDBlinky" / "reg.dat", b"donor-registration")
    _write(root / "LEDBlinky" / "License.txt", "vendor eula\n")
    _write(root / ".aa" / "manifest.json", '{"schema_version": 1}\n')
    _write(root / ".aa" / "device_id.txt", "donor-device\n")
    _write(root / ".aa" / "cabinet_manifest.json", '{"device_id":"donor-device"}\n')
    _write(
        root / ".aa" / "credentials.dat",
        json.dumps(
            {
                "version": 2,
                "machine_bound": True,
                "secrets": {
                    "AA_DEVICE_TOKEN": "00",
                    "SUPABASE_PUBLISHABLE_KEY": "0a",
                    "SUPABASE_URL": "0b",
                },
            }
        ),
    )
    _write(root / ".aa" / "proofs" / "input-proof.json", "{}\n")
    _write(root / ".aa" / "state" / "profile" / "active_actor.json", "{}\n")
    _write(root / "state" / "scorekeeper" / "scores.jsonl", '{"score":1}\n')
    _write(root / "state" / "console_wizard" / "controls_signature.json", "donor-hash\n")
    _write(repo / "state" / "scorekeeper" / "scores.jsonl", '{"score":1}\n')
    _write(repo / "ROLLING_LOG.md", "internal\n")
    _write(repo / "docs" / "private-plan.md", "internal\n")
    _write(repo / ".git" / "HEAD", "ref: refs/heads/v2-clean\n")
    _write(root / "Emulators" / "MAME" / "cfg" / "galaga.cfg", "donor session\n")
    _write(root / "Emulators" / "MAME" / "cfg" / "default.cfg", "old default\n")
    _write(root / "Emulators" / "MAME Gamepad" / "cfg" / "pacman.cfg", "donor session\n")
    _write(root / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg", "old default\n")
    factory_controls = {"mappings": {"p1.button1": {"keycode": "A"}}}
    _write(root / "config" / "mappings" / "factory-default.json", json.dumps(factory_controls))
    _write(root / "config" / "mappings" / "controls.json", '{"donor":true}\n')
    _write(root / "config" / "mappings" / "controls.json.bak-donor", '{"donor":true}\n')
    _write(root / "config" / "mappings" / "cabinet_bindings.json", '{"cabinet_id":"donor-device"}\n')
    portable_intent = {
        "schema_version": "cabinet_layout_intents.v1",
        "intents": {"neo-geo": {"controls": ["P1_BUTTON1", "P1_BUTTON2"]}},
    }
    _write(
        root / "config" / "mappings" / "cabinet_layout_intents.json",
        json.dumps(portable_intent),
    )
    natural_group = (
        '<controlGroup groupName="mslug" voice="Metal Slug" numPlayers="2" alternating="1">\n'
        '  <player number="1">\n'
        '    <control name="P1_BUTTON1" voice="Fire" color="Red"/>\n'
        "  </player>\n"
        "</controlGroup>"
    )
    coordinated_group = (
        '<controlGroup groupName="tmnt" voice="Teenage Mutant Ninja Turtles" '
        'numPlayers="4" alternating="1">\n'
        '  <player number="4">\n'
        '    <control name="P4_BUTTON1" voice="Attack" color="Blue"/>\n'
        "  </player>\n"
        "</controlGroup>"
    )
    operator_group = '<controlGroup groupName="pacman" voice="Operator owned"/>'
    _write(
        root / "LEDBlinky" / "LEDBlinkyControls.xml",
        (
            '<dat>\n  <emulator emuname="MAME">\n'
            f"    {natural_group}\n"
            f"    {coordinated_group}\n"
            f"    {operator_group}\n"
            "  </emulator>\n</dat>\n"
        ),
    )
    _write(
        root / "config" / "mappings" / "natural_fit.json",
        json.dumps({"applied": {"mslug": {"led_group": natural_group}}}),
    )
    _write(
        root / ".aa" / "state" / "cabinet-coordination" / "state.json",
        json.dumps({"active": {"tmnt": {"led_group": coordinated_group}}}),
    )
    _write(
        root / "configs" / "ledblinky" / "led_channels.json",
        '{"channels":{"p1.button1.red":{"device_id":"donor","channel":1}}}\n',
    )

    # Drive-root residue the seal must own (mirrors the live-drive inventory).
    _write(root / "logs" / "changes.jsonl", '{"change":1}\n')
    _write(root / ".aa" / "logs" / "audit" / "changes.jsonl", '{"audit":1}\n')
    _write(root / ".aa" / "backups" / "led" / "controls.bak", "donor\n")
    _write(root / "handoff" / "controller_chuck" / "handoff.json", "{}\n")
    _write(root / "handoff" / "DUPLICATION_READINESS_PLAN.md", "internal\n")
    _write(repo / "handoff" / "SEAL-01_chuck_lane.md", "internal\n")
    _write(root / "AA-Recovery-Backups" / "chuck-factory-reset-20260702" / "controls.json", "{}\n")
    _write(root / "basement-overlays-backup" / "overlay.cfg", "donor\n")
    _write(root / ".aa.legacy-20260716-144326" / "device_id.txt", "second-donor-identity\n")
    _write(root / ".claude" / "settings.json", "{}\n")
    _write(root / "codex-tasks" / "task.md", "internal\n")
    _write(repo / ".claude" / "settings.local.json", "{}\n")
    _write(repo / "cloud_code" / "notes.md", "internal\n")
    _write(root / "tmp" / ".aa" / "device_id.txt", "stray-donor-store\n")
    _write(repo / "backend" / "uvicorn.err.log", "stray uvicorn log\n")
    _write(repo / "frontend-vite-chuck.out.log", "stray vite log\n")
    _write(repo / "gateway" / "codex-gateway.err.log", "stray codex log\n")
    _write(root / "pt" / "test_auto_configure_all_rolls_0" / "x.txt", "pytest tmp\n")
    _write(repo / "tmp" / "chuck_fix_backend_stderr.log", "boom\n")
    _write(repo / "scratch" / "fix_hosts.ps1", "# scratch\n")
    _write(repo / "patent" / "Provisional_Draft.docx", "filing\n")
    _write(repo / "bench" / "2026-07-02_smoke_status.md", "bench note\n")
    _write(repo / "AA_DRIVE_ROOT_NOT_SET" / ".aa" / "marker", "env-bug artifact\n")
    return root, repo


def mark(root: Path) -> Path:
    return factory_seal.mark_target(
        source_root=REPO_ROOT.parent,
        target_root=root,
        verified=True,
    )


def seal(root: Path, report_dir: Path, **kwargs) -> Path:
    return factory_seal.seal_target(
        source_root=REPO_ROOT.parent,
        target_root=root,
        report_dir=report_dir,
        scorekeeper_confirmation=factory_seal.SCOREKEEPER_CONFIRMATION,
        **kwargs,
    )


def make_shared_source_topology(root: Path, repo: Path) -> None:
    drive_aa = root / ".aa"
    repo_aa = repo / ".aa"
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


def test_refuses_live_source_root(tmp_path):
    with pytest.raises(factory_seal.SealBlocked, match="equal or nested"):
        factory_seal.seal_target(
            source_root=REPO_ROOT.parent,
            target_root=REPO_ROOT.parent,
            report_dir=tmp_path,
            scorekeeper_confirmation=factory_seal.SCOREKEEPER_CONFIRMATION,
        )


def test_requires_verified_marker_and_exact_scorekeeper_confirmation(tmp_path):
    root, _repo = make_target(tmp_path)
    with pytest.raises(factory_seal.SealBlocked, match="marker"):
        seal(root, tmp_path / "reports")

    mark(root)
    with pytest.raises(factory_seal.SealBlocked, match="DELETE SCOREKEEPER"):
        factory_seal.seal_target(
            source_root=REPO_ROOT.parent,
            target_root=root,
            report_dir=tmp_path / "reports",
            scorekeeper_confirmation="Y",
        )
    assert (root / ".aa" / "device_id.txt").exists()


def test_successful_seal_removes_donor_state_and_preserves_runtime(tmp_path):
    root, repo = make_target(tmp_path)
    mark(root)
    preserved_before = factory_seal.snapshot_preserved(root)

    report_path = seal(root, tmp_path / "reports")
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["status"] == "sealed"
    assert report["preserved"] == preserved_before
    assert not (root / ".aa" / "device_id.txt").exists()
    assert not (root / ".aa" / "credentials.dat").exists()
    assert not (root / "state" / "scorekeeper" / "scores.jsonl").exists()
    assert not (repo / "state" / "scorekeeper" / "scores.jsonl").exists()
    assert not (repo / ".git").exists()
    assert not (root / "LaunchBox" / "License.xml").exists()
    assert not (root / "LEDBlinky" / "Greg_Ferguson-greg@example.com_4.dat").exists()
    assert not (root / "LEDBlinky" / "reg.dat").exists()
    assert (root / "LEDBlinky" / "License.txt").exists()
    assert not (root / factory_seal.TARGET_MARKER).exists()
    assert not (root / factory_seal.QUARANTINE_NAME).exists()
    assert not (repo / "docs" / "private-plan.md").exists()
    assert (repo / "docs" / "config" / "operational_sequence_manifest.yaml").exists()
    assert not (root / "Emulators" / "MAME" / "cfg" / "galaga.cfg").exists()
    assert not (root / "Emulators" / "MAME Gamepad" / "cfg" / "pacman.cfg").exists()
    assert (root / "config" / "mappings" / "controls.json").read_bytes() == (
        root / "config" / "mappings" / "factory-default.json"
    ).read_bytes()
    assert not (root / "config" / "mappings" / "controls.json.bak-donor").exists()
    assert not (root / "config" / "mappings" / "cabinet_bindings.json").exists()
    assert not (root / "config" / "mappings" / "natural_fit.json").exists()
    assert not (root / "configs" / "ledblinky" / "led_channels.json").exists()
    assert (root / "config" / "mappings" / "cabinet_layout_intents.json").exists()
    vendor_controls = (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_text(
        encoding="utf-8"
    )
    assert 'groupName="mslug"' not in vendor_controls
    assert 'groupName="tmnt"' not in vendor_controls
    assert 'groupName="pacman"' in vendor_controls
    assert report["managed_led_groups_removed"] == 2

    env = (repo / ".env").read_text(encoding="utf-8")
    assert f"AA_DEVICE_ID={factory_seal.UNPROVISIONED_DEVICE_ID}" in env
    assert "AA_DEVICE_TOKEN=\n" in env
    assert "AA_SERVICE_TOKEN=\n" in env
    assert "GEMINI_MODEL=gemini-3.5-flash" in env
    assert "SUPABASE_PUBLISHABLE_KEY=sb_publishable_fixture" in env
    assert report["removed_license_sha256"]


def test_shared_golden_topology_is_normalized_to_one_real_root_store(tmp_path):
    root, repo = make_target(tmp_path)
    make_shared_source_topology(root, repo)
    mark(root)

    report = json.loads(seal(root, tmp_path / "reports").read_text(encoding="utf-8"))

    assert report["aa_topology"] == {"input": "shared-drive-alias", "sealed": "canonical-root"}
    assert (root / ".aa" / "manifest.json").is_file()
    assert not (repo / ".aa").exists()
    assert not os.path.islink(root / ".aa")


def test_independent_aa_stores_block_seal_before_mutation(tmp_path):
    root, repo = make_target(tmp_path)
    _write(repo / ".aa" / "manifest.json", '{"schema_version":2}\n')
    mark(root)
    before = (repo / ".env").read_bytes()

    with pytest.raises(factory_seal.SealBlocked, match="independent"):
        seal(root, tmp_path / "reports")

    assert (repo / ".env").read_bytes() == before
    assert (root / ".aa" / "device_id.txt").exists()
    assert (repo / ".git").exists()


def test_failure_after_shared_topology_normalization_restores_alias_and_files(tmp_path, monkeypatch):
    root, repo = make_target(tmp_path)
    make_shared_source_topology(root, repo)
    mark(root)
    original_env = (repo / ".env").read_bytes()
    original_vendor_controls = (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_bytes()
    original_snapshot = factory_seal.snapshot_preserved
    calls = 0

    def fail_on_post_mutation_snapshot(target):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("injected post-normalization failure")
        return original_snapshot(target)

    monkeypatch.setattr(factory_seal, "snapshot_preserved", fail_on_post_mutation_snapshot)
    with pytest.raises(RuntimeError, match="post-normalization"):
        seal(root, tmp_path / "reports")

    assert os.path.samefile(root / ".aa", repo / ".aa")
    assert (repo / ".env").read_bytes() == original_env
    assert (root / "LEDBlinky" / "LEDBlinkyControls.xml").read_bytes() == original_vendor_controls
    assert (repo / ".git").exists()
    assert not (root / factory_seal.QUARANTINE_NAME).exists()


def test_service_role_and_credential_backup_block_before_mutation(tmp_path):
    root, repo = make_target(tmp_path)
    mark(root)
    _write(repo / ".env.credentials.bak", "SUPABASE_SERVICE_ROLE_KEY=sb_secret_fixture\n")

    with pytest.raises(factory_seal.SealBlocked, match="pre-seal security blockers"):
        seal(root, tmp_path / "reports")

    assert (root / ".aa" / "device_id.txt").exists()
    assert (repo / ".git").exists()


def test_unreadable_vault_blocks_before_mutation(tmp_path):
    root, repo = make_target(tmp_path)
    mark(root)
    _write(root / ".aa" / "credentials.dat", "not-json\n")

    with pytest.raises(factory_seal.SealBlocked, match="unreadable credential vault"):
        seal(root, tmp_path / "reports")

    assert (repo / ".git").exists()


def test_legacy_v1_vault_still_accepted_and_wiped(tmp_path):
    root, repo = make_target(tmp_path)
    _write(
        root / ".aa" / "credentials.dat",
        json.dumps({"version": 1, "machine_bound": True, "secrets": {"AA_DEVICE_TOKEN": "00"}}),
    )
    mark(root)

    seal(root, tmp_path / "reports")

    assert not (root / ".aa" / "credentials.dat").exists()
    assert not (repo / ".aa" / "credentials.dat").exists()


def test_injected_failure_rolls_everything_back(tmp_path):
    root, repo = make_target(tmp_path)
    mark(root)
    original_env = (repo / ".env").read_bytes()
    original_score = (root / "state" / "scorekeeper" / "scores.jsonl").read_bytes()

    with pytest.raises(RuntimeError, match="injected"):
        seal(root, tmp_path / "reports", fail_after_mutations=3)

    assert (repo / ".env").read_bytes() == original_env
    assert (root / "state" / "scorekeeper" / "scores.jsonl").read_bytes() == original_score
    assert (repo / ".git").exists()
    assert not (root / factory_seal.QUARANTINE_NAME).exists()


def test_verify_runtime_detects_hash_drift(tmp_path):
    repo = tmp_path / "repo"
    requirements = repo / "backend" / "requirements.txt"
    wheel = repo / "runtime" / "python" / "wheels" / "fixture.whl"
    _write(requirements, "fixture==1\n")
    _write(wheel, b"wheel")
    manifest = factory_seal._wheel_manifest(wheel.parent, requirements)
    _write(repo / "runtime" / "python" / "manifest.json", json.dumps(manifest))

    assert factory_seal.verify_runtime(repo) == manifest
    requirements.write_bytes(b"fixture==1\r\n")
    assert factory_seal.verify_runtime(repo) == manifest
    _write(wheel, b"changed")
    with pytest.raises(factory_seal.SealBlocked, match="does not match"):
        factory_seal.verify_runtime(repo)


def test_license_hash_is_non_secret_evidence(tmp_path):
    root, _repo = make_target(tmp_path)
    donor = root / "LaunchBox" / "License.xml"
    expected = hashlib.sha256(donor.read_bytes()).hexdigest()
    mark(root)
    report = json.loads(seal(root, tmp_path / "reports").read_text(encoding="utf-8"))
    assert report["removed_license_sha256"]["LaunchBox/License.xml"] == expected
    assert "donor-launchbox-license" not in json.dumps(report)


def test_seal_owns_drive_residue_scratch_dirs_and_reports_markdown(tmp_path):
    root, repo = make_target(tmp_path)
    mark(root)

    report_path = seal(root, tmp_path / "reports")
    report = json.loads(report_path.read_text(encoding="utf-8"))

    for residue in [
        root / "logs",
        root / "handoff",
        root / "AA-Recovery-Backups",
        root / "basement-overlays-backup",
        root / ".aa.legacy-20260716-144326",
        root / ".claude",
        root / "codex-tasks",
        root / "tmp",
        root / "pt",
        repo / "handoff",
        repo / ".claude",
        repo / "cloud_code",
        repo / "tmp",
        repo / "scratch",
        repo / "patent",
        repo / "bench",
        repo / "AA_DRIVE_ROOT_NOT_SET",
        repo / "backend" / "uvicorn.err.log",
        repo / "frontend-vite-chuck.out.log",
        repo / "gateway" / "codex-gateway.err.log",
    ]:
        assert not residue.exists(), residue
    assert (repo / "backend").is_dir(), "stray-log removal must not take the product dir with it"
    assert not (root / ".aa" / "logs").exists()
    assert not (root / ".aa" / "backups").exists()

    markdown_path = Path(report["markdown_report"])
    assert markdown_path == tmp_path / "reports" / "SEAL_REPORT.md"
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "## Wiped" in markdown
    assert "AA-Recovery-Backups" in markdown
    assert "## Residual" in markdown
    assert report["bytes_reclaimed"] > 0
    assert report["removed_bytes"]["handoff"] >= 1
    assert report["residual"]["log_files"] == 0
    assert report["residual"]["prompt_trail_notes"] == 0
    assert report["residual"]["named_residue_dirs"] == 0


def test_seal_strips_prompt_trail_notes_and_dated_overrides(tmp_path):
    root, repo = make_target(tmp_path)
    _write(repo / "prompts" / "handoffs" / "phase1-codex-quick-wins.md", "trail note\n")
    _write(
        repo / "prompts" / "wiz_knowledge.md",
        "\n".join(
            [
                "# Console Wizard (Wiz) - Deep Knowledge Base",
                "# Last updated: 2026-03-05",
                "",
                "## 0. CURRENT BACKEND TRUTH OVERRIDE (2026-05-27)",
                "",
                "This section supersedes older examples below when there is a conflict.",
                "```json",
                '{"timestamp": "2026-03-15T14:30:00Z"}',
                "```",
                "",
            ]
        ),
    )
    mark(root)

    report = json.loads(seal(root, tmp_path / "reports").read_text(encoding="utf-8"))

    assert not (repo / "prompts" / "handoffs").exists()
    knowledge = (repo / "prompts" / "wiz_knowledge.md").read_text(encoding="utf-8")
    assert "2026-03-05" not in knowledge
    assert "## 0. CURRENT BACKEND TRUTH OVERRIDE\n" in knowledge
    assert "(2026-05-27)" not in knowledge
    assert '{"timestamp": "2026-03-15T14:30:00Z"}' in knowledge
    assert (repo / "prompts" / "dewey.prompt").exists()
    assert "Arcade Assistant Local/prompts/wiz_knowledge.md" in report["prompt_sanitization"]
    assert any(entry.endswith("prompts/handoffs") for entry in report["removed"])


def test_sealed_tree_first_boot_mints_offline_identity(tmp_path):
    root, repo = make_target(tmp_path)
    mark(root)
    seal(root, tmp_path / "reports")

    env = dict(os.environ)
    env["AA_ENV_FILE"] = str(repo / ".env")
    env.pop("AA_DEVICE_ID", None)
    completed = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "bootstrap_local_cabinet.py"), "--drive-root", str(root)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
    )

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "BOOTSTRAP_AUTO_GENERATED=true" in completed.stdout
    minted = (root / ".aa" / "device_id.txt").read_text(encoding="utf-8").strip()
    assert uuid.UUID(minted).version == 4
    sealed_env = (repo / ".env").read_text(encoding="utf-8")
    assert f"AA_DEVICE_ID={minted}" in sealed_env


def test_sealed_fixture_passes_read_only_preflight(tmp_path):
    root, _repo = make_target(tmp_path)
    mark(root)
    seal(root, tmp_path / "reports")
    report = preflight.run_preflight(
        root,
        stage="sealed",
        write_markdown=False,
        check_host_runtime=False,
    )
    assert report.verdict == preflight.VERDICT_READY, report.blockers
