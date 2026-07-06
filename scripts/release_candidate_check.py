#!/usr/bin/env python3
"""Arcade Assistant release-candidate checklist.

This report is intentionally different from the appliance preflight. Preflight
answers "is this code safe to commit?" This script answers "is this build ready
to become a release candidate while physical cloned-cabinet validation is still
unknown?" It never claims hardware proof that has not happened.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from preflight_appliance import (  # noqa: E402
    VERDICT_BLOCKED as PREFLIGHT_BLOCKED,
    VERDICT_NEEDS_ATTENTION as PREFLIGHT_NEEDS_ATTENTION,
    VERDICT_READY as PREFLIGHT_READY,
    collect_static_findings,
    display_path,
    get_git_output,
    get_tracked_files,
    normalize_repo_path,
)

RC_READY = "RC READY"
RC_NEEDS_ATTENTION = "NEEDS ATTENTION"
RC_BLOCKED = "BLOCKED"

VALIDATION_SOFTWARE = "software_verified"
VALIDATION_DRY_RUN = "dry_run_verified"
VALIDATION_PHYSICAL_UNKNOWN = "physical_validation_unknown"
VALIDATION_PHYSICAL_VERIFIED = "physical_verified"

PANEL_MATRIX = (
    {
        "panel": "Doc",
        "owner": "Doc",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Cabinet overview and preflight are software-verifiable; cloned-cabinet behavior is still deferred.",
    },
    {
        "panel": "Vicky",
        "owner": "Vicky",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Active actor, consent, and voice transcript flows can be dry-run; real mic/room behavior waits for cabinet proof.",
    },
    {
        "panel": "LoRa",
        "owner": "LoRa",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Launch context and SAM handoff can be tested locally; cloned-cabinet launch reliability is unknown.",
    },
    {
        "panel": "Dewey",
        "owner": "Dewey",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Local LaunchBox media lookup can be dry-run; cabinet display/voice timing remains physical proof.",
    },
    {
        "panel": "SAM",
        "owner": "SAM",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "MAME score/tournament evidence can be dry-run in the office; cabinet tournament flow remains unknown.",
    },
    {
        "panel": "Chuck",
        "owner": "Chuck",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Readiness, catalog, and config safety are testable; live encoder proof waits for cloned hardware.",
    },
    {
        "panel": "Wiz",
        "owner": "Wiz",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Controller Wizard config previews can be dry-run; voice casting is explicitly deferred.",
    },
    {
        "panel": "Blinky",
        "owner": "Blinky",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "LED contracts can be checked; actual device output remains not measured until cabinet testing.",
    },
    {
        "panel": "Gunner",
        "owner": "Gunner",
        "software": VALIDATION_SOFTWARE,
        "dry_run": VALIDATION_DRY_RUN,
        "physical": VALIDATION_PHYSICAL_UNKNOWN,
        "note": "Retro Shooter readiness logic is testable; physical HID/calibration proof is deferred.",
    },
)

DRY_RUN_SCENARIOS = (
    "SAM/LoRa: office MAME launch, score baseline, tournament binding, pending winner review.",
    "Chuck/Wiz: controller config previews, mapping file validation, and voice-write rejection.",
    "Dewey: LaunchBox title/media/video snap lookup with inline response behavior.",
    "Vicky: active actor, consent, visible transcript, and TTS/STT readiness context.",
    "Gunner/Blinky: report not measured unless real hardware evidence exists.",
)

DEFERRED_PHYSICAL_WORKFLOWS = (
    "Vicky microphone and room timing on the cloned cabinet.",
    "LoRa launch reliability from cloned drive paths.",
    "Dewey media playback on the cabinet display/audio stack.",
    "SAM MAME score observation during real cabinet play.",
    "Chuck live encoder input proof.",
    "Wiz handheld/gamepad physical capture.",
    "Blinky live LED output.",
    "Gunner Retro Shooter HID detection and calibration.",
)


@dataclass
class PreflightSnapshot:
    path: Path | None
    verdict: str
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ReleaseCandidateReport:
    verdict: str
    timestamp: str
    branch: str
    commit: str
    preflight: PreflightSnapshot
    git_status: str
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    report_path: Path | None = None


def find_latest_preflight_report(repo_root: Path) -> Path | None:
    reports = sorted(
        (repo_root / "docs" / "preflight").glob("*/appliance-preflight-*.md"),
        key=lambda path: (path.stat().st_mtime, str(path)),
    )
    return reports[-1] if reports else None


def parse_preflight_report(path: Path | None) -> PreflightSnapshot:
    if path is None or not path.exists():
        return PreflightSnapshot(
            path=path,
            verdict="missing",
            blockers=["No appliance preflight report was found."],
        )

    text = path.read_text(encoding="utf-8", errors="replace")
    verdict_match = re.search(r"\*\*Verdict:\*\*\s+(.+)", text)
    verdict = verdict_match.group(1).strip() if verdict_match else "unknown"
    blockers = _section_items(text, "Blockers")
    warnings = _section_items(text, "Warnings")
    return PreflightSnapshot(
        path=path,
        verdict=verdict,
        blockers=[] if blockers == ["None."] else blockers,
        warnings=[] if warnings == ["None."] else warnings,
    )


def _section_items(text: str, heading: str) -> list[str]:
    match = re.search(rf"## {re.escape(heading)}\n\n(.*?)(?:\n\n## |\Z)", text, re.S)
    if not match:
        return []
    lines = []
    for raw in match.group(1).strip().splitlines():
        line = raw.strip()
        if line.startswith("- "):
            lines.append(line[2:].strip())
        elif line and line != "```text":
            lines.append(line)
    return lines


def determine_release_verdict(
    *,
    preflight_verdict: str,
    blockers: Sequence[str],
    warnings: Sequence[str],
) -> str:
    if blockers or preflight_verdict in {PREFLIGHT_BLOCKED, "missing", "unknown"}:
        return RC_BLOCKED
    if warnings or preflight_verdict == PREFLIGHT_NEEDS_ATTENTION:
        return RC_NEEDS_ATTENTION
    return RC_READY


def create_report_path(repo_root: Path, now: datetime) -> Path:
    day_dir = repo_root / "docs" / "release-candidate" / now.strftime("%Y-%m-%d")
    filename = f"arcade-assistant-rc-{now.strftime('%H%M%S')}.md"
    return day_dir / filename


def collect_release_findings(
    repo_root: Path,
    *,
    branch: str,
    git_status: str,
    tracked_files: Iterable[str],
    preflight: PreflightSnapshot,
) -> tuple[list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []

    static_blockers, static_warnings = collect_static_findings(repo_root, branch, list(tracked_files))
    blockers.extend(static_blockers)
    warnings.extend(static_warnings)

    if preflight.verdict in {PREFLIGHT_BLOCKED, "missing", "unknown"}:
        blockers.extend(preflight.blockers or [f"Latest appliance preflight verdict is {preflight.verdict}."])
    elif preflight.verdict == PREFLIGHT_NEEDS_ATTENTION:
        warnings.append("Latest appliance preflight needs attention; review its warnings before RC use.")

    if git_status.strip():
        warnings.append("Working tree has uncommitted changes; review before treating this as an RC snapshot.")

    return _dedupe(blockers), _dedupe(warnings)


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def build_release_report(
    *,
    repo_root: Path = REPO_ROOT,
    now: datetime | None = None,
) -> ReleaseCandidateReport:
    now = now or datetime.now()
    branch = get_git_output(repo_root, "branch", "--show-current") or "(detached)"
    commit = get_git_output(repo_root, "rev-parse", "--short", "HEAD") or "(unknown)"
    git_status = get_git_output(repo_root, "status", "--short", "--branch")
    preflight = parse_preflight_report(find_latest_preflight_report(repo_root))
    blockers, warnings = collect_release_findings(
        repo_root,
        branch=branch,
        git_status=git_status,
        tracked_files=get_tracked_files(repo_root),
        preflight=preflight,
    )
    verdict = determine_release_verdict(
        preflight_verdict=preflight.verdict,
        blockers=blockers,
        warnings=warnings,
    )
    report_path = create_report_path(repo_root, now)
    return ReleaseCandidateReport(
        verdict=verdict,
        timestamp=now.strftime("%Y-%m-%d %H:%M:%S"),
        branch=branch,
        commit=commit,
        preflight=preflight,
        git_status=git_status,
        blockers=blockers,
        warnings=warnings,
        report_path=report_path,
    )


def render_release_report(report: ReleaseCandidateReport) -> str:
    preflight_path = display_path(report.preflight.path) if report.preflight.path else "(missing)"
    lines = [
        f"# Arcade Assistant Release Candidate Checklist - {report.timestamp}",
        "",
        f"**Verdict:** {report.verdict}",
        f"**Branch:** `{report.branch}`",
        f"**Commit:** `{report.commit}`",
        f"**Report:** `{display_path(report.report_path)}`",
        f"**Latest Appliance Preflight:** `{preflight_path}`",
        f"**Preflight Verdict:** `{report.preflight.verdict}`",
        "",
        "## Summary",
        "",
        "- Physical cloned-cabinet validation is intentionally deferred and recorded as `physical_validation_unknown`.",
        "- This report is suitable for release-candidate planning, not final customer ship approval.",
        "- Controller Wizard voice casting is deferred; current `voice_profile: \"wiz\"` remains unchanged.",
        "",
        "## Blockers",
        "",
        *_render_list(report.blockers, empty="None."),
        "",
        "## Warnings",
        "",
        *_render_list(report.warnings, empty="None."),
        "",
        "## Panel Validation Matrix",
        "",
        "| Panel | Software | Dry Run | Physical Clone | Note |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in PANEL_MATRIX:
        lines.append(
            f"| {row['panel']} | `{row['software']}` | `{row['dry_run']}` | "
            f"`{row['physical']}` | {row['note']} |"
        )

    lines.extend(
        [
            "",
            "## Dry-Run Acceptance",
            "",
            *_render_list(DRY_RUN_SCENARIOS, empty="None."),
            "",
            "## Deferred Physical Validation",
            "",
            *_render_list(
                [f"`{VALIDATION_PHYSICAL_UNKNOWN}`: {item}" for item in DEFERRED_PHYSICAL_WORKFLOWS],
                empty="None.",
            ),
            "",
            "## Git Status",
            "",
            "```text",
            report.git_status.strip() or "(clean)",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def _render_list(items: Sequence[str], *, empty: str) -> list[str]:
    if not items:
        return [empty]
    return [f"- {item}" for item in items]


def write_release_report(report: ReleaseCandidateReport) -> None:
    if report.report_path is None:
        raise ValueError("report_path is required")
    report.report_path.parent.mkdir(parents=True, exist_ok=True)
    report.report_path.write_text(render_release_report(report), encoding="utf-8", newline="\n")


def print_terminal_summary(report: ReleaseCandidateReport) -> None:
    print(f"Arcade Assistant Release Candidate: {report.verdict}")
    print(f"Branch: {report.branch}")
    print(f"Commit: {report.commit}")
    print(f"Report: {display_path(report.report_path)}")
    print(f"Preflight: {report.preflight.verdict} ({display_path(report.preflight.path) if report.preflight.path else 'missing'})")
    print(f"Blockers: {len(report.blockers)} | Warnings: {len(report.warnings)}")
    print(f"Physical validation: {VALIDATION_PHYSICAL_UNKNOWN}")
    if report.blockers:
        print("\nBlockers:")
        for blocker in report.blockers:
            print(f"- {blocker}")
    if report.warnings:
        print("\nWarnings:")
        for warning in report.warnings:
            print(f"- {warning}")


def main() -> int:
    os.chdir(REPO_ROOT)
    report = build_release_report(repo_root=REPO_ROOT)
    write_release_report(report)
    print_terminal_summary(report)
    return 1 if report.verdict == RC_BLOCKED else 0


if __name__ == "__main__":
    sys.exit(main())
