import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "preflight_appliance.py"

# These are acknowledged security debts, not safe exceptions. Equality keeps the
# debt from expanding and deliberately fails when an entry is fixed until the
# corresponding allowlist entry is removed.
KNOWN_LEGACY_WILDCARD_CORS_DEBT_ALLOWLIST = frozenset(
    {
        "supabase/functions/anthropic-proxy/index.ts",
        "supabase/functions/gemini-proxy/index.ts",
        "supabase/functions/register_device/index.ts",
        "supabase/functions/send_command/index.ts",
        "supabase/functions/sign_url/index.ts",
    }
)
KNOWN_LEGACY_UNSCOPED_AI_AUTH_DEBT_ALLOWLIST = frozenset(
    {
        "supabase/functions/anthropic-proxy/index.ts",
        "supabase/functions/gemini-proxy/index.ts",
    }
)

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


def test_repo_venv_python_is_platform_specific_and_required(tmp_path):
    assert preflight.repo_python_relative_path("nt") == Path(".venv/Scripts/python.exe")
    assert preflight.repo_python_relative_path("posix") == Path(".venv/bin/python")

    blockers, _ = preflight.collect_static_findings(tmp_path, "codex/test", [])
    assert any("virtual environment Python is missing" in item for item in blockers)

    repo_python = tmp_path / preflight.repo_python_relative_path()
    repo_python.parent.mkdir(parents=True)
    repo_python.write_text("", encoding="utf-8")
    blockers, _ = preflight.collect_static_findings(tmp_path, "codex/test", [])
    assert not any("virtual environment Python is missing" in item for item in blockers)


def test_preflight_commands_use_repo_python_and_temporary_frontend_output(tmp_path):
    frontend_out = tmp_path / "frontend-dist"
    commands = {spec.name: spec.command for spec in preflight.get_preflight_commands(frontend_out)}

    assert commands["Backend appliance safety tests"][0] == str(preflight.repo_python_relative_path())
    assert commands["Frontend production build (temporary output)"] == (
        "npm",
        "--prefix",
        "frontend",
        "run",
        "build",
        "--",
        "--outDir",
        str(frontend_out),
        "--emptyOutDir",
    )
    assert frontend_out != REPO_ROOT / "frontend" / "dist"


def test_run_preflight_cleans_temporary_build_and_preserves_served_dist(tmp_path, monkeypatch):
    repo_python = tmp_path / preflight.repo_python_relative_path()
    repo_python.parent.mkdir(parents=True)
    repo_python.write_text("", encoding="utf-8")
    served_dist = tmp_path / "frontend" / "dist"
    served_dist.mkdir(parents=True)
    served_anchor = served_dist / "anchor.txt"
    served_anchor.write_text("verified-build", encoding="utf-8")
    observed_build_dirs = []

    def fake_git_output(_repo_root, *args):
        if args == ("branch", "--show-current"):
            return "codex/test"
        if args == ("rev-parse", "--short", "HEAD"):
            return "abc1234"
        if args and args[0] == "status":
            return "## codex/test"
        return ""

    def fake_runner(command, _repo_root, _timeout_seconds):
        output = ""
        if "--outDir" in command:
            build_dir = Path(command[command.index("--outDir") + 1])
            observed_build_dirs.append(build_dir)
            assert served_dist not in (build_dir, *build_dir.parents)
            build_dir.mkdir(parents=True)
            (build_dir / "index.html").write_text("temporary", encoding="utf-8")
            output = f"native={build_dir}\nposix={build_dir.as_posix()}\nroot={build_dir.parent}"
        return preflight.CommandResult(
            name="fake",
            command=tuple(command),
            status=preflight.STATUS_PASS,
            returncode=0,
            duration_seconds=0.0,
            output=output,
            summary="completed",
        )

    monkeypatch.setattr(preflight, "get_git_output", fake_git_output)
    monkeypatch.setattr(preflight, "get_tracked_files", lambda _repo_root: [])

    report = preflight.run_preflight(
        repo_root=tmp_path,
        now=datetime(2026, 8, 2, 16, 0, 0),
        command_runner=fake_runner,
    )

    assert report.verdict == preflight.VERDICT_READY
    assert served_anchor.read_text(encoding="utf-8") == "verified-build"
    assert len(observed_build_dirs) == 1
    assert not observed_build_dirs[0].exists()
    dist_check = next(check for check in report.checks if check.name == "Served frontend dist unchanged")
    assert dist_check.status == preflight.STATUS_PASS
    build_check = next(
        check for check in report.checks if check.name == "Frontend production build (temporary output)"
    )
    assert "<temporary-build-root>/frontend-dist" in build_check.command
    assert "<temporary-build-root>" in build_check.output
    assert str(observed_build_dirs[0]) not in " ".join(build_check.command)
    assert report.generated_artifacts == ["docs/preflight/2026-08-02/appliance-preflight-160000.md"]
    rendered = preflight.render_report(report)
    assert "frontend build used temporary output that was removed" in rendered
    assert "refreshed frontend dist" not in rendered
    for sensitive_path in {
        str(observed_build_dirs[0]),
        observed_build_dirs[0].as_posix(),
        str(observed_build_dirs[0].parent),
        observed_build_dirs[0].parent.as_posix(),
    }:
        assert sensitive_path not in rendered


def test_run_preflight_cleans_failed_build_and_blocks_served_dist_mutation(tmp_path, monkeypatch):
    repo_python = tmp_path / preflight.repo_python_relative_path()
    repo_python.parent.mkdir(parents=True)
    repo_python.write_text("", encoding="utf-8")
    served_anchor = tmp_path / "frontend" / "dist" / "anchor.txt"
    served_anchor.parent.mkdir(parents=True)
    served_anchor.write_text("verified-build", encoding="utf-8")
    observed_build_dirs = []

    def fake_git_output(_repo_root, *args):
        if args == ("branch", "--show-current"):
            return "codex/test"
        if args == ("rev-parse", "--short", "HEAD"):
            return "abc1234"
        if args and args[0] == "status":
            return "## codex/test"
        return ""

    def fake_runner(command, _repo_root, _timeout_seconds):
        failed = "--outDir" in command
        output = ""
        if failed:
            build_dir = Path(command[command.index("--outDir") + 1])
            observed_build_dirs.append(build_dir)
            build_dir.mkdir(parents=True)
            (build_dir / "partial.txt").write_text("temporary", encoding="utf-8")
            served_anchor.write_text("unexpected-change", encoding="utf-8")
            output = f"build failed at {build_dir} ({build_dir.as_posix()})"
        return preflight.CommandResult(
            name="fake",
            command=tuple(command),
            status=preflight.STATUS_FAIL if failed else preflight.STATUS_PASS,
            returncode=1 if failed else 0,
            duration_seconds=0.0,
            output=output,
            summary="exit 1" if failed else "completed",
        )

    monkeypatch.setattr(preflight, "get_git_output", fake_git_output)
    monkeypatch.setattr(preflight, "get_tracked_files", lambda _repo_root: [])

    report = preflight.run_preflight(
        repo_root=tmp_path,
        now=datetime(2026, 8, 2, 16, 1, 0),
        command_runner=fake_runner,
    )

    assert report.verdict == preflight.VERDICT_BLOCKED
    assert len(observed_build_dirs) == 1
    assert not observed_build_dirs[0].exists()
    dist_check = next(check for check in report.checks if check.name == "Served frontend dist unchanged")
    assert dist_check.status == preflight.STATUS_FAIL
    assert "integrity is uncertain" in dist_check.summary
    rendered = preflight.render_report(report)
    assert "<temporary-build-root>" in rendered
    for sensitive_path in {
        str(observed_build_dirs[0]),
        observed_build_dirs[0].as_posix(),
        str(observed_build_dirs[0].parent),
        observed_build_dirs[0].parent.as_posix(),
    }:
        assert sensitive_path not in rendered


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


def test_elevenlabs_proxy_uses_shared_restricted_cors_and_scoped_auth():
    text = (
        REPO_ROOT / "supabase" / "functions" / "elevenlabs-proxy" / "index.ts"
    ).read_text(encoding="utf-8")

    assert "Access-Control-Allow-Origin': '*'" not in text
    assert '"Access-Control-Allow-Origin": "*"' not in text
    assert 'import { authenticateRequest, corsHeaders } from "../_shared/auth.ts"' in text
    assert "status: 204" in text
    assert "await authenticateRequest(req, 'ai')" in text
    assert "if (authError) {" in text
    assert 'authError.status === 401' in text
    assert '"TTS_EDGE_AUTH_FAILED"' in text
    assert '"TTS_EDGE_SCOPE_DENIED"' in text
    assert '"TTS_EDGE_RATE_LIMITED"' in text
    assert "return withTtsErrorCode(authError, errorCode);" in text
    assert "isRateLimited" not in text
    assert "unauthorizedResponse" not in text
    assert "rateLimitResponse" not in text
    assert "AUTH REJECTED" not in text
    assert "RATE LIMITED" not in text
    assert "Authenticated caller" not in text


def test_known_legacy_edge_cors_and_auth_debt_does_not_expand():
    edge_sources = {
        path.relative_to(REPO_ROOT).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((REPO_ROOT / "supabase" / "functions").glob("*/index.ts"))
    }
    assert edge_sources

    wildcard_pattern = re.compile(
        r'''["']Access-Control-Allow-Origin["']\s*:\s*["']\*["']'''
    )
    wildcard_paths = frozenset(
        path for path, text in edge_sources.items() if wildcard_pattern.search(text)
    )
    assert wildcard_paths == KNOWN_LEGACY_WILDCARD_CORS_DEBT_ALLOWLIST

    explicit_ai_pattern = re.compile(
        r'''authenticateRequest\s*\(\s*req\s*,\s*["']ai["']\s*\)'''
    )
    validator_pattern = re.compile(r"validateAndResolveRequest\s*\(\s*req\s*,")
    ai_proxy_paths = {
        path
        for path in edge_sources
        if Path(path).parent.name.endswith("-proxy")
    }
    unscoped_ai_paths = frozenset(
        path
        for path in ai_proxy_paths
        if not explicit_ai_pattern.search(edge_sources[path])
        and not validator_pattern.search(edge_sources[path])
    )
    assert unscoped_ai_paths == KNOWN_LEGACY_UNSCOPED_AI_AUTH_DEBT_ALLOWLIST

    sign_url_text = edge_sources["supabase/functions/sign_url/index.ts"]
    assert "await authenticateRequest(req)" in sign_url_text

    for function_dir in ["grok-proxy", "openai-proxy"]:
        text = edge_sources[f"supabase/functions/{function_dir}/index.ts"]
        assert "validateAndResolveRequest(req," in text

    panel_config_text = (
        REPO_ROOT / "supabase" / "functions" / "_shared" / "panel_config.ts"
    ).read_text(encoding="utf-8")
    assert "authenticateDevice(req)" in panel_config_text
    assert 'auth.scopes.includes("ai")' in panel_config_text


def test_gemini_proxy_uses_the_global_vertex_model_endpoint():
    text = (
        REPO_ROOT / "supabase" / "functions" / "gemini-proxy" / "index.ts"
    ).read_text(encoding="utf-8")

    assert 'const model = body.model || "gemini-3.6-flash"' in text
    assert 'const location = "global"' in text
    assert "https://aiplatform.googleapis.com/v1/projects/${projectId}" in text
    assert "/locations/${location}/publishers/google/models/${model}:generateContent" in text
    assert "us-central1" not in text
    assert "https://${location}-aiplatform.googleapis.com" not in text


def test_shared_edge_auth_requires_scoped_opaque_device_credentials():
    text = (REPO_ROOT / "supabase" / "functions" / "_shared" / "auth.ts").read_text(
        encoding="utf-8"
    )

    assert 'req.headers.get("apikey")' in text
    assert 'req.headers.get("x-device-id")' in text
    assert 'req.headers.get("x-device-token")' in text
    assert "if (!deviceId || !deviceToken)" in text
    assert "publishableKeyAccepted(apiKey)" in text
    assert "sha256(deviceToken)" in text
    assert '.from("cabinet_credentials")' in text
    assert '.eq("cabinet_id", deviceId)' in text
    assert '.eq("token_hash", tokenHash)' in text
    assert "data.revoked_at" in text
    assert "data.expires_at" in text

    scoped_guard = text[
        text.index("if (requiredScope !== undefined)") : text.index(
            'const supabaseUrl = Deno.env.get("SUPABASE_URL")'
        )
    ]
    assert "authenticateDevice(req)" in scoped_guard
    assert "scoped.scopes.includes(requiredScope)" in scoped_guard
    assert "service_role" not in scoped_guard
    assert "auth.getUser" not in scoped_guard
    assert "Credential scope denied" in text
    cors_contract = text[
        text.index("const DEFAULT_EDGE_ALLOWED_ORIGIN") : text.index(
            "export async function authenticateDevice"
        )
    ]
    assert 'raw === "*"' in cors_contract
    assert 'raw.includes(",")' in cors_contract
    assert "const parsed = new URL(raw)" in cors_contract
    assert '!["http:", "https:"].includes(parsed.protocol)' in cors_contract
    assert "parsed.username" in cors_contract
    assert "parsed.password" in cors_contract
    assert 'parsed.pathname !== "/"' in cors_contract
    assert "parsed.search" in cors_contract
    assert "parsed.hash" in cors_contract
    assert "raw !== parsed.origin" in cors_contract
    assert "return parsed.origin" in cors_contract
    assert '"Access-Control-Allow-Origin": configuredAllowedOrigin()' in cors_contract
    assert "x-device-token" in cors_contract
    assert 'req.headers.get("origin")' not in text
    assert "http://127.0.0.1:8787" in text

    publishable_guard = text[
        text.index("function publishableKeyAccepted") : text.index(
            "export function getServiceClient"
        )
    ]
    assert 'value.startsWith("sb_publishable_")' not in publishable_guard
    assert 'Deno.env.get("SUPABASE_ANON_KEY")' in publishable_guard
    assert 'Deno.env.get("SUPABASE_PUBLISHABLE_KEYS")' in publishable_guard
    assert "configuredKeys.filter(configured).includes(value)" in publishable_guard
    assert "SUPABASE_PUBLISHABLE_KEYS is invalid JSON" in publishable_guard
    assert "return false" in publishable_guard
    assert "atob(" not in text
    assert 'payload.role === "service_role"' not in text
    assert "auth.getUser(token)" in text


def test_shared_edge_auth_uses_bounded_configurable_rate_limit():
    text = (REPO_ROOT / "supabase" / "functions" / "_shared" / "auth.ts").read_text(
        encoding="utf-8"
    )

    assert 'Deno.env.get("AA_EDGE_RATE_LIMIT_PER_MINUTE")' in text
    assert "DEFAULT_RATE_LIMIT_PER_MINUTE = 100" in text
    assert "MIN_RATE_LIMIT_PER_MINUTE = 1" in text
    assert "MAX_RATE_LIMIT_PER_MINUTE = 1_000" in text
    assert "Number.isSafeInteger(parsed)" in text
    assert "Math.min(MAX_RATE_LIMIT_PER_MINUTE" in text
    assert "Math.max(MIN_RATE_LIMIT_PER_MINUTE" in text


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
    assert 'taskkill /FI "WINDOWTITLE eq AA-DeweyOverlay" /T /F' in text
    assert "taskkill /IM electron.exe" not in text
