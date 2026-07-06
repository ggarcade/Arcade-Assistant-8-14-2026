#!/usr/bin/env python3
"""
Arcade Assistant clone preflight.

This gate checks a cloned Arcade Assistant Master Build tree before it is
accepted as a cabinet data drive. It scans the whole deterministic drive root,
not just the repo, and it never repairs or scrubs the drive.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence


SCRIPT_PATH = Path(__file__).resolve()
DEFAULT_MASTER_ROOT = SCRIPT_PATH.parents[2]
REPO_DIR_NAME = "Arcade Assistant Local"

VERDICT_READY = "READY TO CLONE"
VERDICT_BLOCKED = "BLOCKED"

TEXT_SCAN_EXTENSIONS = {
    "",
    ".bat",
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
    ".ps1",
    ".py",
    ".sh",
    ".template",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".yaml",
    ".yml",
}

TOP_LEVEL_SKIP_PATTERNS = (
    "LaunchBox",
    "Emulators",
    "Roms",
    "Console ROMs",
    "Bios",
    "Gun Build",
    "Playnite",
    "RocketBlinky",
    "ThirdScreen*",
    "Tools",
    "_INSTALL",
    "Dewey Images*",
    "$RECYCLE.BIN",
)
SKIP_DIR_NAMES_ANYWHERE = {"node_modules", ".venv", "dist", "__pycache__"}
DEV_LEFTOVER_DIR_NAMES = {".venv", ".pytest_cache", ".hypothesis"}

JWT_SHAPE_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\b")
OPENAI_STYLE_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9][A-Za-z0-9_-]{20,}\b")
SERVICE_KEY_LINE_RE = re.compile(
    r"^\s*(SUPABASE_SERVICE_ROLE_KEY|SUPABASE_SERVICE_KEY)\s*=\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

PLACEHOLDER_VALUES = {
    "",
    "changeme",
    "example",
    "placeholder",
    "required",
    "required_value",
    "required-placeholder",
    "todo",
    "vault_managed",
    "your-key-here",
    "your-service-key",
    "your-service-role-key",
}

REPO_MUST_SHIP = (
    ("start-aa.bat", "file"),
    ("frontend/dist/index.html", "file"),
    ("gateway/server.js", "file"),
    ("gateway/node_modules", "dir"),
    (".env", "file"),
    ("backend/app.py", "file"),
)

DRIVE_MUST_SHIP = (
    ("LaunchBox/LaunchBox.exe", "file"),
    ("LaunchBox/Data/Emulators.xml", "file"),
    ("Emulators", "dir"),
    ("Gun Build/Emulators/RetroArch/retroarch.exe", "file"),
)

REPO_DOC_WARNING_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "GROK.md",
    "OPENAI.md",
    "ROLLING_LOG.md",
)
REPO_DOC_WARNING_PATTERNS = ("CODEX_*.md", "HANDOFF_*.md")
DRIVE_LEGACY_WARNING_DIRS = (
    "backend",
    "frontend",
    "config",
    "configs",
    "prompts",
    "templates",
    "state",
    "logs",
    "Arcade Assistant",
    "golden-drive",
    "fleet-console",
)


@dataclass
class ClonePreflightReport:
    root: Path
    repo_root: Path
    timestamp: str
    verdict: str
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped_by_design: list[str] = field(default_factory=list)
    scanned_files: int = 0
    report_path: Path | None = None


def normalize_path(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def display_path(path: Path, *, root: Path) -> str:
    try:
        return normalize_path(path.relative_to(root))
    except ValueError:
        return normalize_path(path)


def is_placeholder_value(value: str) -> bool:
    normalized = value.strip().strip('"').strip("'").strip()
    lowered = normalized.lower()
    if lowered in PLACEHOLDER_VALUES:
        return True
    return lowered.startswith(("your-", "<", "${")) or "placeholder" in lowered


def is_text_scan_candidate(path: Path) -> bool:
    return path.name.startswith(".env") or path.suffix.lower() in TEXT_SCAN_EXTENSIONS


def is_top_level_skipped(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in TOP_LEVEL_SKIP_PATTERNS)


def dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            result.append(item)
            seen.add(item)
    return result


def iter_scannable_files(root: Path) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    skipped: list[str] = []
    for current_root, dirs, filenames in os.walk(root, topdown=True):
        current = Path(current_root)
        relative = current.relative_to(root)
        kept_dirs: list[str] = []
        for dirname in dirs:
            is_root_child = relative == Path(".")
            if is_root_child and is_top_level_skipped(dirname):
                skipped.append(dirname)
                continue
            if dirname in SKIP_DIR_NAMES_ANYWHERE:
                skipped.append(display_path(current / dirname, root=root))
                continue
            if dirname == ".git":
                # .git is checked as a blocker separately; do not scan internals.
                continue
            kept_dirs.append(dirname)
        dirs[:] = kept_dirs

        for filename in filenames:
            path = current / filename
            if is_text_scan_candidate(path):
                files.append(path)
    return files, dedupe_preserve_order(skipped)


def scan_text_file(path: Path, *, root: Path) -> list[str]:
    findings: list[str] = []
    try:
        if path.stat().st_size > 2_000_000:
            return findings
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        findings.append(f"{display_path(path, root=root)}: unreadable text file ({exc.__class__.__name__})")
        return findings

    shown_path = display_path(path, root=root)
    if JWT_SHAPE_RE.search(text):
        findings.append(f"{shown_path}: contains JWT-shaped content")
    if OPENAI_STYLE_KEY_RE.search(text):
        findings.append(f"{shown_path}: contains sk-style API key content")
    for match in SERVICE_KEY_LINE_RE.finditer(text):
        key_name = match.group(1).upper()
        value = match.group(2)
        if not is_placeholder_value(value):
            findings.append(f"{shown_path}: contains non-placeholder {key_name}")
    return findings


def collect_secret_and_backup_blockers(root: Path) -> tuple[list[str], list[str], int]:
    blockers: list[str] = []
    files, skipped = iter_scannable_files(root)
    for path in files:
        name = path.name
        if fnmatch.fnmatchcase(name, "*.bak*") or fnmatch.fnmatchcase(name, ".env.bak*"):
            blockers.append(f"{display_path(path, root=root)}: backup file must not ship")
        blockers.extend(scan_text_file(path, root=root))
    return dedupe_preserve_order(blockers), skipped, len(files)


def collect_identity_blockers(root: Path) -> list[str]:
    repo_root = root / REPO_DIR_NAME
    identity_files = (
        root / ".aa" / "device_id.txt",
        root / ".aa" / "cabinet_manifest.json",
        repo_root / ".aa" / "device_id.txt",
        repo_root / ".aa" / "cabinet_manifest.json",
    )
    return [
        f"{display_path(path, root=root)}: cabinet identity leftover"
        for path in identity_files
        if path.exists()
    ]


def collect_dev_leftover_blockers(root: Path) -> list[str]:
    blockers: list[str] = []
    repo_root = root / REPO_DIR_NAME
    for git_dir in (root / ".git", repo_root / ".git"):
        if git_dir.is_dir():
            blockers.append(f"{display_path(git_dir, root=root)}: .git directory must not ship")

    for current_root, dirs, _filenames in os.walk(root, topdown=True):
        current = Path(current_root)
        kept_dirs: list[str] = []
        for dirname in dirs:
            path = current / dirname
            if current == root and is_top_level_skipped(dirname):
                continue
            if dirname == ".git":
                continue
            if dirname in DEV_LEFTOVER_DIR_NAMES:
                blockers.append(f"{display_path(path, root=root)}: dev leftover directory must not ship")
                continue
            if dirname in SKIP_DIR_NAMES_ANYWHERE:
                continue
            kept_dirs.append(dirname)
        dirs[:] = kept_dirs
    return dedupe_preserve_order(blockers)


def collect_missing_item_blockers(root: Path) -> list[str]:
    blockers: list[str] = []
    repo_root = root / REPO_DIR_NAME
    for relative, kind in REPO_MUST_SHIP:
        path = repo_root / Path(relative)
        if kind == "file" and not path.is_file():
            blockers.append(f"{REPO_DIR_NAME}/{relative}: required repo file missing")
        if kind == "dir" and not path.is_dir():
            blockers.append(f"{REPO_DIR_NAME}/{relative}: required repo directory missing")

    for relative, kind in DRIVE_MUST_SHIP:
        path = root / Path(relative)
        if kind == "file" and not path.is_file():
            blockers.append(f"{relative}: required drive file missing")
        if kind == "dir" and not path.is_dir():
            blockers.append(f"{relative}: required drive directory missing")
    return blockers


def collect_warnings(root: Path) -> list[str]:
    warnings: list[str] = []
    repo_root = root / REPO_DIR_NAME

    for filename in REPO_DOC_WARNING_FILES:
        if (repo_root / filename).exists():
            warnings.append(f"{REPO_DIR_NAME}/{filename}: agent/dev doc ships unless scrubbed")

    for pattern in REPO_DOC_WARNING_PATTERNS:
        for path in sorted(repo_root.glob(pattern)):
            if path.is_file():
                warnings.append(f"{display_path(path, root=root)}: agent/dev doc ships unless scrubbed")

    if (repo_root / ".codex").is_dir():
        warnings.append(f"{REPO_DIR_NAME}/.codex: dev tool directory ships unless scrubbed")

    for log_path in sorted(repo_root.glob("*.log")):
        if log_path.is_file():
            warnings.append(f"{display_path(log_path, root=root)}: repo-root log file ships unless scrubbed")

    for dirname in DRIVE_LEGACY_WARNING_DIRS:
        if (root / dirname).exists():
            warnings.append(f"{dirname}: drive-level legacy directory pending D5 decision")

    return dedupe_preserve_order(warnings)


def create_report_path(repo_root: Path, now: datetime) -> Path:
    day_dir = repo_root / "docs" / "preflight" / now.strftime("%Y-%m-%d")
    return day_dir / f"clone-preflight-{now.strftime('%H%M%S')}.md"


def render_list(items: Sequence[str], *, empty: str) -> list[str]:
    if not items:
        return [empty]
    return [f"- {item}" for item in items]


def render_report(report: ClonePreflightReport) -> str:
    verdict_line = (
        "VERDICT: READY TO CLONE"
        if report.verdict == VERDICT_READY
        else f"VERDICT: BLOCKED ({len(report.blockers)} blockers)"
    )
    lines: list[str] = [
        f"# Arcade Assistant Clone Preflight - {report.timestamp}",
        "",
        f"**Verdict:** {report.verdict}",
        f"**Root:** `{normalize_path(report.root)}`",
        f"**Repo:** `{normalize_path(report.repo_root)}`",
        f"**Scanned text files:** {report.scanned_files}",
        "",
        "## Summary",
        "",
        f"- Blockers: {len(report.blockers)}",
        f"- Warnings: {len(report.warnings)}",
        f"- Skipped by design: {len(report.skipped_by_design)}",
        "",
        "## Blockers",
        "",
        *render_list(report.blockers, empty="None."),
        "",
        "## Warnings",
        "",
        *render_list(report.warnings, empty="None."),
        "",
        "## Skipped By Design",
        "",
        *render_list(report.skipped_by_design, empty="None."),
        "",
        verdict_line,
        "",
    ]
    return "\n".join(lines)


def run_preflight(root: Path, *, now: datetime | None = None, write_markdown: bool = True) -> ClonePreflightReport:
    root = root.resolve()
    repo_root = root / REPO_DIR_NAME
    now = now or datetime.now()
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")

    blockers, skipped, scanned_files = collect_secret_and_backup_blockers(root)
    blockers.extend(collect_identity_blockers(root))
    blockers.extend(collect_dev_leftover_blockers(root))
    blockers.extend(collect_missing_item_blockers(root))
    blockers = dedupe_preserve_order(blockers)

    warnings = collect_warnings(root)
    verdict = VERDICT_BLOCKED if blockers else VERDICT_READY
    report = ClonePreflightReport(
        root=root,
        repo_root=repo_root,
        timestamp=timestamp,
        verdict=verdict,
        blockers=blockers,
        warnings=warnings,
        skipped_by_design=skipped,
        scanned_files=scanned_files,
    )
    if write_markdown:
        report_path = create_report_path(repo_root, now)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report.report_path = report_path
        report_path.write_text(render_report(report), encoding="utf-8", newline="\n")
    return report


def print_terminal_summary(report: ClonePreflightReport) -> None:
    print(f"Arcade Assistant Clone Preflight: {report.verdict}")
    print(f"Root: {normalize_path(report.root)}")
    print(f"Repo: {normalize_path(report.repo_root)}")
    if report.report_path:
        print(f"Report: {normalize_path(report.report_path)}")
    print(f"Scanned text files: {report.scanned_files}")
    print(f"Blockers: {len(report.blockers)} | Warnings: {len(report.warnings)}")
    print(f"Skipped by design: {', '.join(report.skipped_by_design) if report.skipped_by_design else 'None'}")
    if report.blockers:
        print("\nBlockers:")
        for blocker in report.blockers[:30]:
            print(f"- {blocker}")
        if len(report.blockers) > 30:
            print(f"- ... {len(report.blockers) - 30} more blockers in markdown report")
    if report.warnings:
        print("\nWarnings:")
        for warning in report.warnings[:30]:
            print(f"- {warning}")
        if len(report.warnings) > 30:
            print(f"- ... {len(report.warnings) - 30} more warnings in markdown report")

    verdict_line = (
        "VERDICT: READY TO CLONE"
        if report.verdict == VERDICT_READY
        else f"VERDICT: BLOCKED ({len(report.blockers)} blockers)"
    )
    print(f"\n{verdict_line}")


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Arcade Assistant clone preflight gate.")
    parser.add_argument(
        "--root",
        default=str(DEFAULT_MASTER_ROOT),
        help="Master Build root to scan; defaults to two levels above this script.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    report = run_preflight(Path(args.root))
    print_terminal_summary(report)
    return 0 if report.verdict == VERDICT_READY else 1


if __name__ == "__main__":
    sys.exit(main())
