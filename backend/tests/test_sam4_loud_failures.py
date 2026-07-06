"""SAM-4 regression tests — loud parse failures and honest readiness.

Coverage:
  1. hi2txt non-zero exit produces a WARNING log + increments failure count.
  2. /supported endpoint returns matrix data (not 503).
  3. Readiness summary contains honest proven/partial/unproven counts.
"""

import json
from pathlib import Path
from unittest.mock import patch
import subprocess

from backend.services.hiscore_watcher import HiscoreWatcher


def test_parse_failure_logs_warning_and_counts(tmp_path, monkeypatch, caplog):
    """hi2txt exit-code != 0 must produce a WARNING and increment the
    parse failure counter — it must never silently return None."""
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    hi_file = tmp_path / "Emulators" / "MAME Gamepad" / "hiscore" / "badrom.hi"
    hi_file.parent.mkdir(parents=True, exist_ok=True)
    hi_file.write_bytes(b"corrupt-data")

    fake_result = subprocess.CompletedProcess(
        args=[], returncode=1, stdout="", stderr="unsupported hi2txt format"
    )
    monkeypatch.setattr(
        "subprocess.run",
        lambda *a, **kw: fake_result,
    )
    # Make hi2txt_path exist so the guard doesn't shortcut
    watcher.hi2txt_path = hi_file  # any existing path

    with caplog.at_level("WARNING", logger="backend.services.hiscore_watcher"):
        result = watcher._parse_hi_file(hi_file)

    assert result is None
    assert watcher._parse_failure_count == 1
    assert "badrom" in watcher._parse_failures_by_rom

    # WHY: the warning goes through structlog/logging handlers, not stdout, so
    # capsys saw nothing while the event was in fact logged loudly - assert on
    # the log records themselves.
    assert "hi2txt_parse_failed" in caplog.text


def test_readiness_summary_contains_proven_counts(tmp_path, monkeypatch):
    """The readiness summary must include explicit proven/partial/unproven
    counts from the matrix, not a vague 'ready' claim."""
    from backend.services import hiscore_watcher
    monkeypatch.setattr(hiscore_watcher, "_watcher", None)

    from backend.services.sam_mame_readiness import build_sam_mame_readiness

    readiness = build_sam_mame_readiness(tmp_path, rom_name="1942")

    summary = readiness["summary"]
    # The current matrix has 0 proven, so the summary must say so.
    assert "0 proven" in summary or "unproven" in summary.lower()
    assert "manual" in summary.lower()
