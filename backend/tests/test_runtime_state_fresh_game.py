import json
from datetime import datetime, timedelta, timezone

from backend.services.runtime_state import (
    RUNTIME_STATE_GAME_FRESHNESS_SECONDS,
    get_fresh_runtime_game,
)


def _write_runtime_state(drive_root, payload):
    path = drive_root / ".aa" / "state" / "runtime_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_fresh_runtime_game_returns_contract_title_and_platform(tmp_path):
    now = datetime(2026, 6, 12, 16, 0, tzinfo=timezone.utc)
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "F-Zero GX",
            "system_id": "Nintendo GameCube",
            "last_updated": (now - timedelta(minutes=5)).isoformat(),
        },
    )

    assert get_fresh_runtime_game(tmp_path, now=now) == {
        "title": "F-Zero GX",
        "platform": "Nintendo GameCube",
    }


def test_runtime_game_requires_in_game_mode(tmp_path):
    now = datetime(2026, 6, 12, 16, 0, tzinfo=timezone.utc)
    _write_runtime_state(
        tmp_path,
        {
            "mode": "browse",
            "game_title": "F-Zero GX",
            "system_id": "Nintendo GameCube",
            "last_updated": now.isoformat(),
        },
    )

    assert get_fresh_runtime_game(tmp_path, now=now) is None


def test_runtime_game_requires_contract_title(tmp_path):
    now = datetime(2026, 6, 12, 16, 0, tzinfo=timezone.utc)
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "",
            "system_id": "Nintendo GameCube",
            "last_updated": now.isoformat(),
        },
    )

    assert get_fresh_runtime_game(tmp_path, now=now) is None


def test_runtime_game_requires_fresh_last_updated(tmp_path):
    now = datetime(2026, 6, 12, 16, 0, tzinfo=timezone.utc)
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "F-Zero GX",
            "system_id": "Nintendo GameCube",
            "last_updated": (now - timedelta(hours=25)).isoformat(),
        },
    )

    assert get_fresh_runtime_game(tmp_path, now=now) is None


def test_runtime_game_returns_none_without_explicit_drive_root():
    assert get_fresh_runtime_game(None) is None


def test_runtime_game_ignores_stale_legacy_fields(tmp_path):
    now = datetime(2026, 6, 12, 16, 0, tzinfo=timezone.utc)
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Galaga",
            "system_id": "Arcade MAME",
            "last_updated": (now - timedelta(minutes=1)).isoformat(),
            "launched_at": "2026-06-10T10:00:00+00:00",
            "game_rom": "Spider-Man",
            "platform": "Legacy Platform",
        },
    )

    assert get_fresh_runtime_game(tmp_path, now=now) == {
        "title": "Galaga",
        "platform": "Arcade MAME",
    }


def test_runtime_game_freshness_constant_is_24_hours():
    assert RUNTIME_STATE_GAME_FRESHNESS_SECONDS == 24 * 60 * 60
