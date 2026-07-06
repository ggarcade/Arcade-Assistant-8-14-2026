import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.routers import score_router


@pytest.mark.asyncio
async def test_live_score_reports_waiting_when_plugin_file_missing(tmp_path, monkeypatch):
    live_file = tmp_path / "mame_live_score.json"
    monkeypatch.setattr(score_router, "get_live_score_file", lambda: live_file)

    result = await score_router.get_live_score()

    assert result["status"] == "no_live_data"
    assert result["score"] is None


@pytest.mark.asyncio
async def test_live_score_reads_local_mame_live_file(tmp_path, monkeypatch):
    live_file = tmp_path / "mame_live_score.json"
    live_file.write_text(
        json.dumps({
            "rom": "galaga",
            "score": 12345,
            "player": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "lua",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(score_router, "get_live_score_file", lambda: live_file)

    result = await score_router.get_live_score()

    assert result["status"] == "live"
    assert result["rom"] == "galaga"
    assert result["score"] == 12345
    assert result["source"] == "lua"


@pytest.mark.asyncio
async def test_live_score_requires_timestamp_for_positive_score(tmp_path, monkeypatch):
    live_file = tmp_path / "mame_live_score.json"
    live_file.write_text(
        json.dumps({
            "rom": "galaga",
            "score": 12345,
            "player": 1,
            "source": "lua",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(score_router, "get_live_score_file", lambda: live_file)

    result = await score_router.get_live_score()

    assert result["status"] == "stale"
    assert result["score"] == 12345
    assert result["timestamp"] is None


@pytest.mark.asyncio
async def test_live_score_rejects_bad_timestamp_for_positive_score(tmp_path, monkeypatch):
    live_file = tmp_path / "mame_live_score.json"
    live_file.write_text(
        json.dumps({
            "rom": "galaga",
            "score": 12345,
            "player": 1,
            "timestamp": "not-a-timestamp",
            "source": "lua",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(score_router, "get_live_score_file", lambda: live_file)

    result = await score_router.get_live_score()

    assert result["status"] == "stale"
    assert result["score"] == 12345
    assert result["timestamp"] == "not-a-timestamp"


@pytest.mark.asyncio
async def test_live_score_reports_old_timestamp_as_stale(tmp_path, monkeypatch):
    live_file = tmp_path / "mame_live_score.json"
    live_file.write_text(
        json.dumps({
            "rom": "galaga",
            "score": 12345,
            "player": 1,
            "timestamp": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "source": "lua",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(score_router, "get_live_score_file", lambda: live_file)

    result = await score_router.get_live_score()

    assert result["status"] == "stale"
    assert result["score"] == 12345
    assert result["age_seconds"] >= 10


@pytest.mark.asyncio
async def test_live_score_does_not_report_zero_placeholder_as_live(tmp_path, monkeypatch):
    live_file = tmp_path / "mame_live_score.json"
    live_file.write_text(
        json.dumps({
            "rom": "1942",
            "score": 0,
            "player": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "arcade_assistant_scores",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(score_router, "get_live_score_file", lambda: live_file)

    result = await score_router.get_live_score()

    assert result["status"] == "waiting_for_score"
    assert result["score"] is None
    assert result["rom"] == "1942"
