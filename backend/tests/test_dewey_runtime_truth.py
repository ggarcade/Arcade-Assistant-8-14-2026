"""RUNTIME-2 contracts: runtime-state claim strength and honest prompt phrasing.

The launch route writes mode="in_game" once and nothing writes the exit, so a
write-once record must only earn present tense briefly; afterwards Dewey may
cite the launch log but must not claim the game is on screen (the live
"yesterday's Street Fighter II fired up" greeting, 2026-07-03).
"""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.routers import dewey_chat
from backend.services.runtime_state import (
    RUNTIME_STATE_LIVE_WINDOW_SECONDS,
    get_runtime_game_record,
)


def _write_runtime_state(drive_root, payload):
    path = drive_root / ".aa" / "state" / "runtime_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _sf2_record(now, age):
    return {
        "mode": "in_game",
        "game_title": "Street Fighter II: The World Warrior",
        "system_id": "Arcade MAME",
        "launched_at": (now - age).isoformat(),
        "last_updated": (now - age).isoformat(),
    }


def _fake_request(tmp_path):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(drive_root=str(tmp_path))))


# --- record accessor: claim strength ----------------------------------------


def test_recent_launch_is_live(tmp_path):
    now = datetime(2026, 7, 3, 22, 0, tzinfo=timezone.utc)
    _write_runtime_state(tmp_path, _sf2_record(now, timedelta(minutes=5)))

    record = get_runtime_game_record(tmp_path, now=now)

    assert record["status"] == "live"
    assert record["title"] == "Street Fighter II: The World Warrior"
    assert record["platform"] == "Arcade MAME"


def test_write_once_record_loses_present_tense_after_live_window(tmp_path):
    now = datetime(2026, 7, 3, 22, 0, tzinfo=timezone.utc)
    _write_runtime_state(tmp_path, _sf2_record(now, timedelta(hours=2)))

    record = get_runtime_game_record(tmp_path, now=now)

    assert record["status"] == "unverified"


def test_yesterdays_session_is_unverified_not_live(tmp_path):
    # The exact live repro: launched ~22h ago, never updated since.
    now = datetime(2026, 7, 3, 23, 20, tzinfo=timezone.utc)
    _write_runtime_state(tmp_path, _sf2_record(now, timedelta(hours=22)))

    record = get_runtime_game_record(tmp_path, now=now)

    assert record is not None
    assert record["status"] == "unverified"


def test_record_older_than_relevance_window_is_gone(tmp_path):
    now = datetime(2026, 7, 3, 22, 0, tzinfo=timezone.utc)
    _write_runtime_state(tmp_path, _sf2_record(now, timedelta(hours=25)))

    assert get_runtime_game_record(tmp_path, now=now) is None


def test_heartbeat_refresh_extends_liveness(tmp_path):
    # A future heartbeat writer refreshing last_updated keeps marathon
    # sessions live under the same single rule.
    now = datetime(2026, 7, 3, 22, 0, tzinfo=timezone.utc)
    state = _sf2_record(now, timedelta(hours=6))
    state["last_updated"] = (now - timedelta(minutes=1)).isoformat()
    _write_runtime_state(tmp_path, state)

    assert get_runtime_game_record(tmp_path, now=now)["status"] == "live"


def test_live_window_is_thirty_minutes():
    assert RUNTIME_STATE_LIVE_WINDOW_SECONDS == 30 * 60


# --- prompt builder: honest phrasing -----------------------------------------


def test_live_record_speaks_present_tense_but_never_claims_sight(tmp_path):
    now = datetime.now(timezone.utc)
    _write_runtime_state(tmp_path, _sf2_record(now, timedelta(minutes=5)))

    block = dewey_chat._build_runtime_truth_context_for_prompt(_fake_request(tmp_path))

    assert "CABINET RUNTIME TRUTH" in block
    assert "currently in-game" in block
    assert "never say you SEE the game" in block


def test_stale_record_becomes_launch_log_not_live_truth(tmp_path):
    now = datetime.now(timezone.utc)
    _write_runtime_state(tmp_path, _sf2_record(now, timedelta(hours=22)))

    block = dewey_chat._build_runtime_truth_context_for_prompt(_fake_request(tmp_path))

    assert "NOT VERIFIED LIVE" in block
    assert "currently in-game" not in block
    assert "about 22 hours ago" in block
    assert "do not greet the player as if they are playing it right now" in block


def test_browse_mode_yields_no_runtime_block(tmp_path):
    now = datetime.now(timezone.utc)
    state = _sf2_record(now, timedelta(minutes=5))
    state["mode"] = "browse"
    _write_runtime_state(tmp_path, state)

    assert dewey_chat._build_runtime_truth_context_for_prompt(_fake_request(tmp_path)) == ""


def test_age_phrases_read_naturally():
    assert dewey_chat._runtime_age_phrase(30) == "moments ago"
    assert dewey_chat._runtime_age_phrase(20 * 60) == "about 20 minutes ago"
    assert dewey_chat._runtime_age_phrase(22 * 3600) == "about 22 hours ago"
