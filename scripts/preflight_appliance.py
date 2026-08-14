#!/usr/bin/env python3
"""
Arcade Assistant appliance preflight.

This is the offline, session-closeout preflight. It checks whether the current
repository state is safe to commit for the golden-drive appliance build. It does
not start backend or gateway services and it does not repair the repository.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

VERDICT_READY = "READY TO COMMIT"
VERDICT_NEEDS_ATTENTION = "NEEDS ATTENTION"
VERDICT_BLOCKED = "BLOCKED"

STATUS_PASS = "PASS"
STATUS_WARN = "WARN"
STATUS_FAIL = "FAIL"
STATUS_SKIP = "SKIP"

PROTECTED_BRANCHES = {"main", "master", "production", "release"}

TEXT_SCAN_EXTENSIONS = {
    "",
    ".cfg",
    ".conf",
    ".css",
    ".env",
    ".example",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".jsx",
    ".md",
    ".mjs",
    ".py",
    ".ps1",
    ".sh",
    ".spec",
    ".template",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".yaml",
    ".yml",
}

BLOCKED_ENV_FILENAMES = {".env", ".env.local"}
BLOCKED_KEY_EXTENSIONS = {".pem", ".p12", ".pfx", ".key"}

PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"
)
OPENAI_STYLE_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9][A-Za-z0-9_-]{31,}\b")
ANTHROPIC_STYLE_KEY_RE = re.compile(r"\bsk-ant-[A-Za-z0-9_-]{24,}\b")
GOOGLE_STYLE_KEY_RE = re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")
SUPABASE_OPAQUE_KEY_RE = re.compile(r"\bsb_(?:publishable|secret)_[A-Za-z0-9_-]{16,}\b")

# Scope the clone-hostile path scan to files that actually configure cabinet
# state. Docs intentionally contain historical A:/ examples and should not block.
CLONE_PATH_SCAN_PREFIXES = (
    ".aa/",
    "config/",
    "configs/",
    "backend/config/",
    "frontend/public/profiles/",
)
CLONE_PATH_SCAN_EXTENSIONS = {".cfg", ".conf", ".env", ".ini", ".json", ".yaml", ".yml"}
CLONE_HOSTILE_PATH_RE = re.compile(
    r"\b(?:A|B|C|D|E|F|G|H|I|J|K|L|M|N|O|P|Q|R|S|T|U|V|W|X|Y|Z):[\\/]"
    r"(?:Arcade Assistant Master Build|Arcade Assistant|LaunchBox|Emulators|ROMs|Users)"
)


@dataclass(frozen=True)
class CommandSpec:
    name: str
    command: tuple[str, ...]
    timeout_seconds: int = 180
    required: bool = True


@dataclass
class CommandResult:
    name: str
    command: tuple[str, ...]
    status: str
    returncode: int | None
    duration_seconds: float
    output: str
    summary: str


@dataclass
class PreflightReport:
    verdict: str
    timestamp: str
    branch: str
    commit: str
    initial_status: str
    final_status: str
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[CommandResult] = field(default_factory=list)
    report_path: Path | None = None
    generated_artifacts: list[str] = field(default_factory=list)


def normalize_repo_path(path: str | Path) -> str:
    repo_path = str(path).replace("\\", "/")
    while repo_path.startswith("./"):
        repo_path = repo_path[2:]
    return repo_path


def is_placeholder_secret(value: str) -> bool:
    normalized = value.strip().strip('"').strip("'").lower()
    if not normalized:
        return True
    placeholder_tokens = (
        "...",
        "your-",
        "<required",
        "<optional",
        "changeme",
        "placeholder",
        "example",
        "required:",
    )
    return any(token in normalized for token in placeholder_tokens)


def decode_jwt_payload(token: str) -> dict:
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    payload = parts[1]
    payload += "=" * (-len(payload) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload.encode("ascii"))
        data = json.loads(decoded.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def tracked_file_is_forbidden(path: str) -> str | None:
    repo_path = normalize_repo_path(path)
    name = Path(repo_path).name

    if ".bak-" in name:
        return "tracked stale backup file"

    if repo_path.startswith("supabase/.temp/") or "/supabase/.temp/" in repo_path:
        return "tracked Supabase CLI temp metadata"

    if repo_path.startswith(".aa/state/") and not is_allowed_tracked_aa_state(repo_path):
        return "tracked local .aa state outside canonical config allowlist"

    if name in BLOCKED_ENV_FILENAMES:
        return "tracked filled environment file"

    if Path(repo_path).suffix.lower() in BLOCKED_KEY_EXTENSIONS:
        return "tracked private key or certificate container"

    lower_name = name.lower()
    if lower_name.endswith(".json") and (
        "credential" in lower_name
        or "service-account" in lower_name
        or "service_account" in lower_name
    ):
        return "tracked credential JSON file"

    return None


def is_allowed_tracked_aa_state(repo_path: str) -> bool:
    parts = normalize_repo_path(repo_path).split("/")
    return (
        len(parts) == 5
        and parts[0] == ".aa"
        and parts[1] == "state"
        and parts[3] == "canonical_configs"
        and parts[4].endswith(".cfg")
        and parts[2] in {"chuck", "gunner", "wiz"}
    )


def detect_forbidden_tracked_files(tracked_files: Iterable[str]) -> list[str]:
    blockers: list[str] = []
    for path in sorted(normalize_repo_path(p) for p in tracked_files):
        reason = tracked_file_is_forbidden(path)
        if reason:
            blockers.append(f"{path}: {reason}")
    return blockers


def should_scan_text_file(repo_path: str) -> bool:
    suffix = Path(repo_path).suffix.lower()
    if repo_path.startswith("frontend/dist/assets/"):
        return False
    return Path(repo_path).name.startswith(".env") or suffix in TEXT_SCAN_EXTENSIONS


def should_scan_clone_hostile_paths(repo_path: str) -> bool:
    suffix = Path(repo_path).suffix.lower()
    return suffix in CLONE_PATH_SCAN_EXTENSIONS and (
        repo_path.startswith(CLONE_PATH_SCAN_PREFIXES)
        or Path(repo_path).name.startswith(".env")
    )


def read_tracked_text(repo_root: Path, repo_path: str) -> str | None:
    path = repo_root / repo_path
    try:
        if not path.exists() or path.stat().st_size > 2_000_000:
            return None
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None


def scan_text_for_secret_findings(repo_path: str, text: str) -> tuple[list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []

    if PRIVATE_KEY_RE.search(text):
        blockers.append(f"{repo_path}: contains a private key block")

    for label, regex in (
        ("OpenAI-style API key", OPENAI_STYLE_KEY_RE),
        ("Anthropic-style API key", ANTHROPIC_STYLE_KEY_RE),
        ("Google API key", GOOGLE_STYLE_KEY_RE),
        ("Supabase opaque API key", SUPABASE_OPAQUE_KEY_RE),
    ):
        for match in regex.finditer(text):
            token = match.group(0)
            if not is_placeholder_secret(token):
                blockers.append(f"{repo_path}: contains a high-confidence {label}")
                break

    jwt_candidates = re.findall(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b", text)
    for token in jwt_candidates:
        payload = decode_jwt_payload(token)
        if payload.get("role") == "service_role":
            blockers.append(f"{repo_path}: contains a Supabase service_role JWT")
            break
        if repo_path.startswith(".env") and payload.get("role") in {"anon", "authenticated"}:
            warnings.append(
                f"{repo_path}: contains a public/read-only Supabase-style JWT; review before cloning"
            )
            break

    if repo_path == ".env.production":
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            if key.endswith(("KEY", "TOKEN", "SECRET")) and not is_placeholder_secret(value):
                warnings.append(
                    ".env.production: contains credential-like production config; verify it is public/read-only"
                )
                break

    return blockers, warnings


def detect_secret_findings(repo_root: Path, tracked_files: Iterable[str]) -> tuple[list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []
    for repo_path in sorted(normalize_repo_path(p) for p in tracked_files):
        if not should_scan_text_file(repo_path):
            continue
        text = read_tracked_text(repo_root, repo_path)
        if text is None:
            continue
        file_blockers, file_warnings = scan_text_for_secret_findings(repo_path, text)
        blockers.extend(file_blockers)
        warnings.extend(file_warnings)
    return blockers, dedupe_preserve_order(warnings)


def detect_clone_hostile_paths(repo_root: Path, tracked_files: Iterable[str]) -> list[str]:
    blockers: list[str] = []
    for repo_path in sorted(normalize_repo_path(p) for p in tracked_files):
        if not should_scan_clone_hostile_paths(repo_path):
            continue
        text = read_tracked_text(repo_root, repo_path)
        if text is None:
            continue
        match = CLONE_HOSTILE_PATH_RE.search(text)
        if match:
            blockers.append(
                f"{repo_path}: contains clone-hostile absolute cabinet path '{match.group(0)}'"
            )
    return blockers


def dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            result.append(item)
            seen.add(item)
    return result


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout_seconds: int,
) -> CommandResult:
    start = time.monotonic()
    executable_command = resolve_platform_command(command)
    try:
        completed = subprocess.run(
            executable_command,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
        output = (completed.stdout or "") + (completed.stderr or "")
        status = STATUS_PASS if completed.returncode == 0 else STATUS_FAIL
        summary = "completed" if completed.returncode == 0 else f"exit {completed.returncode}"
        return CommandResult(
            name=" ".join(command),
            command=tuple(command),
            status=status,
            returncode=completed.returncode,
            duration_seconds=time.monotonic() - start,
            output=output,
            summary=summary,
        )
    except subprocess.TimeoutExpired as exc:
        output = ((exc.stdout or "") + (exc.stderr or "")) if isinstance(exc.stdout, str) else ""
        return CommandResult(
            name=" ".join(command),
            command=tuple(command),
            status=STATUS_FAIL,
            returncode=None,
            duration_seconds=time.monotonic() - start,
            output=output + f"\nTimed out after {timeout_seconds} seconds.",
            summary=f"timed out after {timeout_seconds}s",
        )
    except FileNotFoundError as exc:
        return CommandResult(
            name=" ".join(command),
            command=tuple(command),
            status=STATUS_FAIL,
            returncode=None,
            duration_seconds=time.monotonic() - start,
            output=str(exc),
            summary="command not found",
        )


def resolve_platform_command(command: Sequence[str]) -> list[str]:
    resolved = list(command)
    if os.name == "nt" and resolved and resolved[0].lower() == "npm":
        # Windows exposes npm through npm.cmd. subprocess does not always
        # resolve PATHEXT the same way PowerShell does, so call it directly.
        resolved[0] = "npm.cmd"
    return resolved


def run_named_command(
    spec: CommandSpec,
    *,
    repo_root: Path,
    command_runner: Callable[[Sequence[str], Path, int], CommandResult],
) -> CommandResult:
    result = command_runner(spec.command, repo_root, spec.timeout_seconds)
    result.name = spec.name
    return result


def default_command_runner(
    command: Sequence[str],
    repo_root: Path,
    timeout_seconds: int,
) -> CommandResult:
    return run_command(command, cwd=repo_root, timeout_seconds=timeout_seconds)


def get_git_output(repo_root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.stdout.strip()


def get_tracked_files(repo_root: Path) -> list[str]:
    output = get_git_output(repo_root, "ls-files")
    return [normalize_repo_path(line) for line in output.splitlines() if line.strip()]


def repo_python_relative_path(platform_name: str | None = None) -> Path:
    return Path(".venv") / ("Scripts/python.exe" if (platform_name or os.name) == "nt" else "bin/python")


def directory_manifest(root: Path) -> tuple[bool, tuple[tuple[str, int, str], ...]]:
    if not root.is_dir():
        return False, ()
    files = tuple(
        (
            path.relative_to(root).as_posix(),
            path.stat().st_size,
            hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in sorted(item for item in root.rglob("*") if item.is_file())
    )
    return True, files


def get_preflight_commands(frontend_out_dir: Path) -> list[CommandSpec]:
    backend_tests = (
        "backend/tests/test_cabinet_security_static.py",
        "backend/tests/test_no_pipe_agent_routing.py",
        "backend/tests/test_doc_constitution.py",
        "backend/tests/test_doc_readiness_service.py",
        "backend/tests/test_doc_health_routes.py",
        "backend/tests/test_cabinet_overview_service.py",
        "backend/tests/test_profile_active_actor_routes.py",
        "backend/tests/test_profile_state_service.py",
        "backend/tests/test_tendency_vicky_guards.py",
        "backend/tests/test_vicky_constitution.py",
        "backend/tests/test_vicky_readiness_routes.py",
        "backend/tests/test_sam_constitution.py",
        "backend/tests/test_sam_plugin_write_guards.py",
        "backend/tests/test_sam_active_arcade_session.py",
        "backend/tests/test_sam_player_context.py",
        "backend/tests/test_gunner_constitution.py",
        "backend/tests/test_gunner_routes_appliance.py",
        "backend/tests/test_gunner_readiness_service.py",
        "backend/tests/test_chuck_constitution.py",
        "backend/tests/test_chuck_encoder_catalog.py",
        "backend/tests/test_chuck_readiness_service.py",
        "backend/tests/test_chuck_readiness_routes.py",
        "backend/tests/test_wiz_constitution.py",
        "backend/tests/test_blinky_constitution.py",
        "backend/tests/test_lora_constitution.py",
        "tests/test_preflight_appliance.py",
        "tests/test_release_candidate_check.py",
    )
    gateway_tests = (
        "gateway/tests/cors.not_configured.spec.js",
        "gateway/tests/healthProxy.spec.js",
        "gateway/tests/turn_mode_proxy.spec.js",
        "gateway/tests/platformResolver.spec.js",
        "gateway/tests/dewey_media_resolver.spec.js",
        "gateway/tests/sttAdapter.spec.js",
        "gateway/tests/tts.dewey_profile.spec.js",
    )
    frontend_contract_tests = (
        "tests/frontend/cabinetOverviewContracts.test.js",
        "tests/frontend/vickyActiveActorContracts.test.js",
        "tests/frontend/gunnerApplianceContracts.test.js",
        "tests/frontend/deweyMediaUtils.test.js",
        "tests/frontend/deweyPanelA1Contracts.test.js",
        "tests/frontend/scorekeeperClient.spec.js",
        "frontend/src/services/__tests__/systemHealthApi.test.js",
        "frontend/src/services/__tests__/ttsClient.test.js",
        "frontend/src/services/__tests__/newsClient.test.js",
    )
    node_tap_tests = (
        "frontend/src/components/led-blinky/__tests__/blinkyApplianceV1.test.js",
        "frontend/src/panels/controller/__tests__/chuckConfigPreviewLanes.test.js",
    )

    return [
        CommandSpec(
            name="Git whitespace check",
            command=("git", "diff", "--check"),
            timeout_seconds=30,
        ),
        CommandSpec(
            name="Git staged whitespace check",
            command=("git", "diff", "--cached", "--check"),
            timeout_seconds=30,
        ),
        CommandSpec(
            name="Backend appliance safety tests",
            command=(str(repo_python_relative_path()), "-m", "pytest", *backend_tests, "-q"),
            timeout_seconds=240,
        ),
        CommandSpec(
            name="Gateway appliance safety tests",
            command=("npm", "test", "--", *gateway_tests, "--runInBand"),
            timeout_seconds=240,
        ),
        CommandSpec(
            name="Frontend appliance contract tests",
            command=("npm", "test", "--", *frontend_contract_tests, "--runInBand"),
            timeout_seconds=240,
        ),
        CommandSpec(
            name="Node TAP source contract tests",
            command=("node", "--test", *node_tap_tests),
            timeout_seconds=120,
        ),
        CommandSpec(
            name="Frontend production build (temporary output)",
            command=(
                "npm",
                "--prefix",
                "frontend",
                "run",
                "build",
                "--",
                "--outDir",
                str(frontend_out_dir),
                "--emptyOutDir",
            ),
            timeout_seconds=240,
        ),
    ]


def determine_verdict(blockers: Sequence[str], warnings: Sequence[str], checks: Sequence[CommandResult]) -> str:
    if blockers or any(check.status == STATUS_FAIL for check in checks):
        return VERDICT_BLOCKED
    if warnings or any(check.status == STATUS_WARN for check in checks):
        return VERDICT_NEEDS_ATTENTION
    return VERDICT_READY


def collect_static_findings(repo_root: Path, branch: str, tracked_files: Sequence[str]) -> tuple[list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []

    if branch in PROTECTED_BRANCHES:
        blockers.append(f"Current branch '{branch}' is protected; use a codex/* work branch.")
    elif not branch.startswith("codex/"):
        warnings.append(f"Current branch '{branch}' does not use the preferred codex/* prefix.")

    repo_python = repo_root / repo_python_relative_path()
    if not repo_python.is_file():
        blockers.append(
            f"Repository virtual environment Python is missing: {normalize_repo_path(repo_python_relative_path())}"
        )

    git_dir = repo_root / ".git"
    for marker in ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD"):
        if (git_dir / marker).exists():
            blockers.append(f"Repository has an in-progress {marker.replace('_HEAD', '').lower()} operation.")

    blockers.extend(detect_forbidden_tracked_files(tracked_files))
    blockers.extend(detect_clone_hostile_paths(repo_root, tracked_files))

    secret_blockers, secret_warnings = detect_secret_findings(repo_root, tracked_files)
    blockers.extend(secret_blockers)
    warnings.extend(secret_warnings)

    return dedupe_preserve_order(blockers), dedupe_preserve_order(warnings)


def create_report_path(repo_root: Path, now: datetime) -> Path:
    day_dir = repo_root / "docs" / "preflight" / now.strftime("%Y-%m-%d")
    filename = f"appliance-preflight-{now.strftime('%H%M%S')}.md"
    return day_dir / filename


def output_excerpt(output: str, max_chars: int = 4000) -> str:
    text = output.strip()
    if len(text) <= max_chars:
        return text
    head = text[: max_chars // 2].rstrip()
    tail = text[-max_chars // 2 :].lstrip()
    return f"{head}\n\n... output trimmed ...\n\n{tail}"


def render_report(report: PreflightReport) -> str:
    report_target = display_path(report.report_path)
    lines: list[str] = [
        f"# Arcade Assistant Appliance Preflight - {report.timestamp}",
        "",
        f"**Verdict:** {report.verdict}",
        f"**Branch:** `{report.branch}`",
        f"**Commit:** `{report.commit}`",
        f"**Report:** `{report_target}`",
        "",
        "## Summary",
        "",
        f"- Blockers: {len(report.blockers)}",
        f"- Warnings: {len(report.warnings)}",
        f"- Checks: {sum(1 for c in report.checks if c.status == STATUS_PASS)} passed / "
        f"{sum(1 for c in report.checks if c.status == STATUS_FAIL)} failed / "
        f"{sum(1 for c in report.checks if c.status == STATUS_SKIP)} skipped",
        "- The report is the only generated repository artifact; the frontend build used temporary output that was removed.",
        "",
        "## Next Action",
        "",
        render_next_action(report.verdict),
        "",
        "## Blockers",
        "",
    ]

    lines.extend(render_list(report.blockers, empty="None."))
    lines.extend(["", "## Warnings", ""])
    lines.extend(render_list(report.warnings, empty="None."))

    lines.extend(["", "## Checks", ""])
    for check in report.checks:
        command_text = " ".join(check.command)
        lines.extend(
            [
                f"### {check.name}",
                "",
                f"- Status: `{check.status}`",
                f"- Duration: {check.duration_seconds:.1f}s",
                f"- Command: `{command_text}`",
                f"- Summary: {check.summary}",
                "",
            ]
        )
        if check.status == STATUS_FAIL or check.output.strip():
            lines.extend(["```text", output_excerpt(check.output), "```", ""])

    lines.extend(
        [
            "## Git Status",
            "",
            "### Initial",
            "",
            "```text",
            report.initial_status.strip() or "(clean)",
            "```",
            "",
            "### Final",
            "",
            "```text",
            report.final_status.strip() or "(clean)",
            "```",
            "",
            "## Generated Artifacts",
            "",
        ]
    )
    lines.extend(render_list(report.generated_artifacts, empty="None recorded."))
    lines.append("")
    return "\n".join(lines)


def render_list(items: Sequence[str], *, empty: str) -> list[str]:
    if not items:
        return [empty]
    return [f"- {item}" for item in items]


def render_next_action(verdict: str) -> str:
    if verdict == VERDICT_READY:
        return "Review and commit the pending source and diagnostic report by subsystem."
    if verdict == VERDICT_NEEDS_ATTENTION:
        return "Review warnings, then commit if the warnings are understood and acceptable."
    return "Fix blockers or failing checks, then rerun `npm run preflight:appliance`."


def display_path(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return normalize_repo_path(path.relative_to(REPO_ROOT))
    except ValueError:
        return normalize_repo_path(path)


def write_report(report_path: Path, content: str) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(content, encoding="utf-8", newline="\n")


def run_preflight(
    *,
    repo_root: Path = REPO_ROOT,
    now: datetime | None = None,
    command_runner: Callable[[Sequence[str], Path, int], CommandResult] = default_command_runner,
) -> PreflightReport:
    now = now or datetime.now()
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    branch = get_git_output(repo_root, "branch", "--show-current") or "(detached)"
    commit = get_git_output(repo_root, "rev-parse", "--short", "HEAD") or "(unknown)"
    initial_status = get_git_output(repo_root, "status", "--short", "--branch")
    tracked_files = get_tracked_files(repo_root)

    blockers, warnings = collect_static_findings(repo_root, branch, tracked_files)
    checks: list[CommandResult] = []
    served_dist = repo_root / "frontend" / "dist"
    served_dist_before = directory_manifest(served_dist)

    with tempfile.TemporaryDirectory(prefix="aa-appliance-preflight-") as build_root:
        frontend_out_dir = Path(build_root) / "frontend-dist"
        command_specs = get_preflight_commands(frontend_out_dir)
        if blockers:
            checks.extend(
                CommandResult(
                    name=spec.name,
                    command=spec.command,
                    status=STATUS_SKIP,
                    returncode=None,
                    duration_seconds=0.0,
                    output="Skipped because static preflight blockers were found.",
                    summary="skipped due to static blockers",
                )
                for spec in command_specs
            )
        else:
            for spec in command_specs:
                checks.append(run_named_command(spec, repo_root=repo_root, command_runner=command_runner))

        temporary_replacements = {
            str(frontend_out_dir): "<temporary-build-root>/frontend-dist",
            frontend_out_dir.as_posix(): "<temporary-build-root>/frontend-dist",
            str(Path(build_root)): "<temporary-build-root>",
            Path(build_root).as_posix(): "<temporary-build-root>",
        }
        for check in checks:
            if check.name != "Frontend production build (temporary output)":
                continue
            for temporary_path, marker in sorted(
                temporary_replacements.items(), key=lambda item: len(item[0]), reverse=True
            ):
                check.command = tuple(argument.replace(temporary_path, marker) for argument in check.command)
                check.output = check.output.replace(temporary_path, marker)

    served_dist_after = directory_manifest(served_dist)
    dist_unchanged = served_dist_after == served_dist_before
    checks.append(
        CommandResult(
            name="Served frontend dist unchanged",
            command=("internal:frontend-dist-manifest",),
            status=STATUS_PASS if dist_unchanged else STATUS_FAIL,
            returncode=0 if dist_unchanged else 1,
            duration_seconds=0.0,
            output="" if dist_unchanged else "frontend/dist changed during appliance preflight.",
            summary=(
                f"{len(served_dist_after[1])} files unchanged"
                if dist_unchanged
                else "served build integrity is uncertain"
            ),
        )
    )

    report_path = create_report_path(repo_root, now)
    final_status = get_git_output(repo_root, "status", "--short", "--branch")
    generated_artifacts = [
        normalize_repo_path(report_path.relative_to(repo_root)),
    ]
    verdict = determine_verdict(blockers, warnings, checks)

    report = PreflightReport(
        verdict=verdict,
        timestamp=timestamp,
        branch=branch,
        commit=commit,
        initial_status=initial_status,
        final_status=final_status,
        blockers=blockers,
        warnings=warnings,
        checks=checks,
        report_path=report_path,
        generated_artifacts=generated_artifacts,
    )
    write_report(report_path, render_report(report))

    # Capture the report path in the final status after the file exists.
    report.final_status = get_git_output(repo_root, "status", "--short", "--branch")
    write_report(report_path, render_report(report))
    return report


def print_terminal_summary(report: PreflightReport) -> None:
    print(f"Arcade Assistant Appliance Preflight: {report.verdict}")
    print(f"Branch: {report.branch}")
    print(f"Commit: {report.commit}")
    print(f"Report: {display_path(report.report_path)}")
    print(f"Blockers: {len(report.blockers)} | Warnings: {len(report.warnings)}")
    for check in report.checks:
        print(f"- {check.status:4} {check.name} ({check.duration_seconds:.1f}s)")
    if report.blockers:
        print("\nBlockers:")
        for blocker in report.blockers:
            print(f"- {blocker}")
    if report.warnings:
        print("\nWarnings:")
        for warning in report.warnings:
            print(f"- {warning}")
    print(f"\nNext action: {render_next_action(report.verdict)}")


def main() -> int:
    os.chdir(REPO_ROOT)
    report = run_preflight(repo_root=REPO_ROOT)
    print_terminal_summary(report)
    return 1 if report.verdict == VERDICT_BLOCKED else 0


if __name__ == "__main__":
    sys.exit(main())
