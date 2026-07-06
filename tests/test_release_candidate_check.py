import importlib.util
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "release_candidate_check.py"

SPEC = importlib.util.spec_from_file_location("release_candidate_check", SCRIPT_PATH)
release_candidate = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = release_candidate
SPEC.loader.exec_module(release_candidate)


def test_release_verdict_allows_deferred_physical_validation():
    verdict = release_candidate.determine_release_verdict(
        preflight_verdict=release_candidate.PREFLIGHT_READY,
        blockers=[],
        warnings=[],
    )

    assert verdict == release_candidate.RC_READY


def test_release_verdict_blocks_failed_or_missing_preflight():
    assert (
        release_candidate.determine_release_verdict(
            preflight_verdict=release_candidate.PREFLIGHT_BLOCKED,
            blockers=[],
            warnings=[],
        )
        == release_candidate.RC_BLOCKED
    )
    assert (
        release_candidate.determine_release_verdict(
            preflight_verdict="missing",
            blockers=[],
            warnings=[],
        )
        == release_candidate.RC_BLOCKED
    )


def test_release_verdict_warns_when_preflight_needs_attention():
    verdict = release_candidate.determine_release_verdict(
        preflight_verdict=release_candidate.PREFLIGHT_NEEDS_ATTENTION,
        blockers=[],
        warnings=[],
    )

    assert verdict == release_candidate.RC_NEEDS_ATTENTION


def test_render_report_keeps_physical_unknown_out_of_blockers(tmp_path):
    report = release_candidate.ReleaseCandidateReport(
        verdict=release_candidate.RC_READY,
        timestamp="2026-06-04 12:00:00",
        branch="codex/example",
        commit="abc1234",
        preflight=release_candidate.PreflightSnapshot(
            path=tmp_path / "docs" / "preflight" / "appliance-preflight.md",
            verdict=release_candidate.PREFLIGHT_READY,
        ),
        git_status="",
        report_path=tmp_path / "docs" / "release-candidate" / "rc.md",
    )

    rendered = release_candidate.render_release_report(report)

    assert "**Verdict:** RC READY" in rendered
    assert "## Blockers\n\nNone." in rendered
    assert "## Deferred Physical Validation" in rendered
    assert release_candidate.VALIDATION_PHYSICAL_UNKNOWN in rendered
    assert "Controller Wizard voice casting is deferred" in rendered


def test_panel_matrix_lists_all_nine_panels_with_validation_statuses():
    panels = {row["panel"] for row in release_candidate.PANEL_MATRIX}

    assert panels == {"Doc", "Vicky", "LoRa", "Dewey", "SAM", "Chuck", "Wiz", "Blinky", "Gunner"}
    for row in release_candidate.PANEL_MATRIX:
        assert row["software"] == release_candidate.VALIDATION_SOFTWARE
        assert row["physical"] == release_candidate.VALIDATION_PHYSICAL_UNKNOWN


def test_preflight_report_parser_extracts_verdict_warnings_and_blockers(tmp_path):
    report_path = tmp_path / "appliance-preflight-120000.md"
    report_path.write_text(
        "\n".join(
            [
                "# Test Preflight",
                "",
                "**Verdict:** NEEDS ATTENTION",
                "",
                "## Blockers",
                "",
                "None.",
                "",
                "## Warnings",
                "",
                "- Review public Supabase config.",
                "",
                "## Checks",
                "",
            ]
        ),
        encoding="utf-8",
    )

    snapshot = release_candidate.parse_preflight_report(report_path)

    assert snapshot.verdict == release_candidate.PREFLIGHT_NEEDS_ATTENTION
    assert snapshot.blockers == []
    assert snapshot.warnings == ["Review public Supabase config."]


def test_package_script_points_to_release_candidate_runner():
    package = json.loads((REPO_ROOT / "package.json").read_text(encoding="utf-8"))

    assert package["scripts"]["release:rc"] == "python scripts/release_candidate_check.py"
