import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "preflight_appliance.py"

SPEC = importlib.util.spec_from_file_location("preflight_appliance", SCRIPT_PATH)
preflight = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = preflight
SPEC.loader.exec_module(preflight)


def test_forbidden_tracked_files_detects_temp_backups_and_local_state():
    blockers = preflight.detect_forbidden_tracked_files(
        [
            "backend/routers/launchbox.py.bak-0f",
            "backend/supabase/.temp/project-ref",
            ".aa/state/scorekeeper/active_session.json",
            ".aa/state/wiz/canonical_configs/snes.cfg",
        ]
    )

    assert any("launchbox.py.bak-0f" in item for item in blockers)
    assert any("backend/supabase/.temp/project-ref" in item for item in blockers)
    assert any("active_session.json" in item for item in blockers)
    assert not any("canonical_configs/snes.cfg" in item for item in blockers)


def test_clone_hostile_paths_scan_only_config_state(tmp_path):
    tracked = [
        ".aa/state/wiz/canonical_configs/snes.cfg",
        "docs/example.md",
    ]
    cfg = tmp_path / ".aa" / "state" / "wiz" / "canonical_configs" / "snes.cfg"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("overlay = W:/Arcade Assistant Master Build/overlays/snes.png\n", encoding="utf-8")
    docs = tmp_path / "docs" / "example.md"
    docs.parent.mkdir()
    docs.write_text("Historical note: A:/LaunchBox existed here.\n", encoding="utf-8")

    blockers = preflight.detect_clone_hostile_paths(tmp_path, tracked)

    assert len(blockers) == 1
    assert blockers[0].startswith(".aa/state/wiz/canonical_configs/snes.cfg")


def test_secret_scanner_blocks_service_role_jwt_and_allows_anon_warning():
    service_role = (
        "eyJhbGciOiJIUzI1NiJ9."
        "eyJyb2xlIjoic2VydmljZV9yb2xlIiwiaXNzIjoic3VwYWJhc2UifQ."
        "signaturevalue"
    )
    anon = (
        "eyJhbGciOiJIUzI1NiJ9."
        "eyJyb2xlIjoiYW5vbiIsImlzcyI6InN1cGFiYXNlIn0."
        "signaturevalue"
    )

    blockers, warnings = preflight.scan_text_for_secret_findings(
        ".env.production",
        f"SUPABASE_SERVICE_KEY={service_role}\nSUPABASE_SERVICE_KEY_READONLY={anon}\n",
    )

    assert any("service_role" in item for item in blockers)
    assert any("public/read-only" in item for item in warnings)


def test_secret_scanner_ignores_placeholder_keys():
    blockers, warnings = preflight.scan_text_for_secret_findings(
        ".env.example",
        "OPENAI_API_KEY=sk-...\nANTHROPIC_API_KEY=sk-ant-...\nGOOGLE_API_KEY=...\n",
    )

    assert blockers == []
    assert warnings == []


def test_secret_scanner_blocks_tracked_supabase_opaque_keys():
    publishable_key = "sb_" + "publishable_" + "thisShouldNeverLiveInTrackedSource123"
    blockers, warnings = preflight.scan_text_for_secret_findings(
        "register_cabinet.py",
        f'API_KEY = "{publishable_key}"',
    )

    assert warnings == []
    assert any("Supabase opaque API key" in item for item in blockers)


def test_env_production_is_scanned_despite_custom_suffix():
    assert preflight.should_scan_text_file(".env.production") is True


def test_verdict_mapping_blocks_failures_and_warns_on_attention():
    assert preflight.determine_verdict(["bad"], [], []) == preflight.VERDICT_BLOCKED
    failed = preflight.CommandResult(
        name="failing check",
        command=("false",),
        status=preflight.STATUS_FAIL,
        returncode=1,
        duration_seconds=0.1,
        output="no",
        summary="exit 1",
    )
    assert preflight.determine_verdict([], [], [failed]) == preflight.VERDICT_BLOCKED
    assert preflight.determine_verdict([], ["review"], []) == preflight.VERDICT_NEEDS_ATTENTION
    assert preflight.determine_verdict([], [], []) == preflight.VERDICT_READY


def test_run_command_reports_timeout(tmp_path):
    result = preflight.run_command(
        [sys.executable, "-c", "import time; time.sleep(2)"],
        cwd=tmp_path,
        timeout_seconds=1,
    )

    assert result.status == preflight.STATUS_FAIL
    assert result.returncode is None
    assert "Timed out" in result.output


def test_windows_npm_command_normalizes_to_cmd(monkeypatch):
    monkeypatch.setattr(preflight.os, "name", "nt")

    assert preflight.resolve_platform_command(["npm", "run", "build:frontend"])[0] == "npm.cmd"


def test_render_report_contains_verdict_checks_and_status(tmp_path):
    report_path = tmp_path / "docs" / "preflight" / "2026-06-04" / "appliance-preflight-120000.md"
    report = preflight.PreflightReport(
        verdict=preflight.VERDICT_NEEDS_ATTENTION,
        timestamp="2026-06-04 12:00:00",
        branch="feature/test",
        commit="abc1234",
        initial_status="## feature/test\n M package.json",
        final_status="## feature/test\n?? docs/preflight/2026-06-04/appliance-preflight-120000.md",
        warnings=["branch prefix"],
        checks=[
            preflight.CommandResult(
                name="Example",
                command=("python", "--version"),
                status=preflight.STATUS_PASS,
                returncode=0,
                duration_seconds=0.2,
                output="Python 3.12",
                summary="completed",
            )
        ],
        report_path=report_path,
        generated_artifacts=["docs/preflight/2026-06-04/appliance-preflight-120000.md"],
    )

    rendered = preflight.render_report(report)

    assert "NEEDS ATTENTION" in rendered
    assert "branch prefix" in rendered
    assert "python --version" in rendered
    assert "## Git Status" in rendered


def test_package_script_points_to_appliance_runner():
    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))

    assert package["scripts"]["preflight:appliance"] == "python scripts/preflight_appliance.py"


def test_display_path_prefers_repo_relative_paths():
    path = REPO_ROOT / "docs" / "preflight" / "2026-06-04" / "appliance-preflight-120000.md"

    assert preflight.display_path(path) == "docs/preflight/2026-06-04/appliance-preflight-120000.md"


def test_register_cabinet_is_env_driven_and_credential_free():
    text = (REPO_ROOT / "register_cabinet.py").read_text(encoding="utf-8")

    forbidden_literals = [
        "https://" + "zlkhsxacfyxsct" + "qpvbsh.supabase.co",
        "sb_" + "publishable_",
        "6d64c3d9-" + "5797-46bd-a5d9-b68ab887a0a4",
        "50-ED-" + "3C-36-DD-45",
        "Street " + "Fighter Cab",
        "â",
    ]
    for literal in forbidden_literals:
        assert literal not in text

    assert 'require_env("SUPABASE_URL")' in text
    assert "SUPABASE_ANON_KEY" in text
    assert "AA_DEVICE_ID" in text


def test_supabase_proxy_functions_restrict_cors_and_call_auth_guard():
    edge_function_files = [
        path
        for path in (REPO_ROOT / "supabase" / "functions").glob("*/index.ts")
        if path.is_file()
    ]
    assert edge_function_files

    for path in edge_function_files:
        text = path.read_text(encoding="utf-8")
        assert "Access-Control-Allow-Origin': '*'" not in text
        assert '"Access-Control-Allow-Origin": "*"' not in text

    scoped_function_dirs = [
        "anthropic-proxy",
        "elevenlabs-proxy",
        "gemini-proxy",
        "whisper-proxy",
    ]

    for function_dir in scoped_function_dirs:
        text = (REPO_ROOT / "supabase" / "functions" / function_dir / "index.ts").read_text(
            encoding="utf-8"
        )
        assert "authenticateRequest" in text
        assert "authenticateRequest(req," in text
        assert '"ai"' in text or "'ai'" in text

    sign_url_text = (
        REPO_ROOT / "supabase" / "functions" / "sign_url" / "index.ts"
    ).read_text(encoding="utf-8")
    assert "await authenticateRequest(req)" in sign_url_text

    for function_dir in ["grok-proxy", "openai-proxy"]:
        text = (REPO_ROOT / "supabase" / "functions" / function_dir / "index.ts").read_text(
            encoding="utf-8"
        )
        assert "validateAndResolveRequest(req," in text

    panel_config_text = (
        REPO_ROOT / "supabase" / "functions" / "_shared" / "panel_config.ts"
    ).read_text(encoding="utf-8")
    assert "authenticateDevice(req)" in panel_config_text
    assert 'auth.scopes.includes("ai")' in panel_config_text


def test_shared_edge_auth_requires_scoped_device_credentials():
    text = (REPO_ROOT / "supabase" / "functions" / "_shared" / "auth.ts").read_text(
        encoding="utf-8"
    )

    assert 'req.headers.get("apikey")' in text
    assert 'req.headers.get("x-device-id")' in text
    assert 'req.headers.get("x-device-token")' in text
    assert "publishableKeyAccepted(apiKey)" in text
    assert '.from("cabinet_credentials")' in text
    assert '.eq("token_hash", tokenHash)' in text
    assert "Credential scope denied" in text
    assert "AA_EDGE_RATE_LIMIT_PER_MINUTE" in text
    assert "http://127.0.0.1:8787" in text


def test_env_example_documents_appliance_flags_and_persona_voice_ids():
    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    required_keys = [
        "AA_IDENTITY_ROOT",
        "AA_DEVICE_ID",
        "AA_MARQUEE_ENABLED",
        "AA_UPDATES_ENABLED",
        "AA_EDGE_ALLOWED_ORIGIN",
        "FASTAPI_URL=http://127.0.0.1:8000",
        "CHUCK_VOICE_ID",
        "LORA_VOICE_ID",
        "SAM_VOICE_ID",
        "DEWEY_VOICE_ID",
        "VICKY_VOICE_ID",
        "BLINKY_VOICE_ID",
        "GUNNER_VOICE_ID",
        "WIZ_VOICE_ID",
        "DOC_VOICE_ID",
    ]
    for key in required_keys:
        assert key in text


def test_start_script_verifies_launcher_agent_protocol():
    text = (REPO_ROOT / "start-aa.bat").read_text(encoding="utf-8", errors="ignore")

    assert "check_launcher_agent.py" in text
    assert ":wait_for_launcher_agent" in text
    assert "did not expose the expected TCP protocol" in text


def test_start_script_launches_dewey_overlay_sidecar():
    text = (REPO_ROOT / "start-aa.bat").read_text(encoding="utf-8", errors="ignore")

    assert "run-dewey-overlay.bat\" --check" in text
    assert "AA-DeweyOverlay" in text
    assert ":ensure_dewey_overlay" in text
    assert "frontend\\electron\\main.cjs" in text
    assert "dewey-overlay.log" in text
    assert "Dewey Electron overlay !DEWEY_OVERLAY_STATUS!" in text
    assert "Dewey Electron overlay is launched separately" not in text


def test_start_script_waits_for_library_and_warms_dewey_artwork():
    text = (REPO_ROOT / "start-aa.bat").read_text(encoding="utf-8", errors="ignore")

    assert "call :wait_for_backend_ready 900" in text
    assert "if ($health.ready -eq $true)" in text
    assert "call :warm_dewey_resolver 120" in text
    assert "http://127.0.0.1:8787/api/dewey/resolve" in text
    assert "$result.found -eq $true" in text


def test_dewey_overlay_wrapper_fails_loud_and_logs_console_proof():
    text = (REPO_ROOT / "scripts" / "run-dewey-overlay.bat").read_text(
        encoding="utf-8", errors="ignore"
    )

    assert "--check" in text
    assert "FRONTEND_ROOT" in text
    assert "electron\\main.cjs" in text
    assert "node_modules\\.bin\\electron.cmd" in text
    assert "dewey-overlay.log" in text
    assert "Dewey overlay dependency check passed" in text
    assert "Electron runtime missing" in text
    assert "Dewey overlay entrypoint missing" in text
    assert "Dewey overlay process exited with code" in text


def test_stop_script_stops_dewey_overlay_sidecar():
    text = (REPO_ROOT / "stop-aa.bat").read_text(encoding="utf-8", errors="ignore")

    assert "AA-DeweyOverlay" in text
    assert "frontend\\electron\\main.cjs" in text
    assert "Dewey Electron overlay" in text
