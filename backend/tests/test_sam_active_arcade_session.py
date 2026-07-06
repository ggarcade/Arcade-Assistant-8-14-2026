import json
from pathlib import Path
from datetime import datetime, timedelta, timezone

from backend.services.sam_active_arcade_session import ActiveArcadeSessionService


class FakeWatcher:
    def __init__(self, baseline, final):
        self._baseline = baseline
        self._final = final
        self._synced = False

    def get_game_scores(self, rom_name):
        return self._final if self._synced else self._baseline

    def sync_all(self):
        self._synced = True
        return {"sf2": self._final}


def _write_tournament(drive_root: Path) -> Path:
    tournament_dir = drive_root / ".aa" / "state" / "scorekeeper" / "tournaments"
    tournament_dir.mkdir(parents=True, exist_ok=True)
    path = tournament_dir / "sf2-night.json"
    path.write_text(
        json.dumps(
            {
                "id": "sf2-night",
                "name": "Street Fighter II Night",
                "game": "Street Fighter II",
                "player_count": 4,
                "players": ["Mom", "Dad", "Ava", "Mike"],
                "created_at": "2026-06-04T20:00:00",
                "status": "active",
                "current_round": 1,
                "current_match": 0,
                "matches": [
                    {"match_index": 0, "round": 1, "player1": "Mom", "player2": "Dad", "winner": None, "status": "pending"},
                    {"match_index": 1, "round": 1, "player1": "Ava", "player2": "Mike", "winner": None, "status": "pending"},
                    {"match_index": 2, "round": 2, "player1": "TBD", "player2": "TBD", "winner": None, "status": "locked"},
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


def test_active_arcade_session_auto_applies_high_confidence_score_delta(tmp_path, monkeypatch):
    watcher = FakeWatcher(
        baseline=[
            {"name": "MOM", "score": 1000, "rank": 1},
            {"name": "DAD", "score": 900, "rank": 2},
        ],
        final=[
            {"name": "DAD", "score": 2200, "rank": 1},
            {"name": "MOM", "score": 1000, "rank": 2},
        ],
    )
    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda _root: watcher)
    tournament_path = _write_tournament(tmp_path)

    service = ActiveArcadeSessionService(tmp_path)
    start = service.start_launch(
        game_id="game-sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        emulator="MAME",
        rom_name="sf2",
        source="launchbox_router",
    )
    assert start["tournament_binding"]["status"] == "bound"

    finish = service.finish_launch(game_id="game-sf2", duration_seconds=180, auto_apply=True)
    assert finish["auto_reported"] is True
    assert finish["winner_candidate"]["winner_player"] == "Dad"

    tournament = json.loads(tournament_path.read_text(encoding="utf-8"))
    assert tournament["matches"][0]["winner"] == "Dad"
    assert tournament["matches"][2]["player1"] == "Dad"

    events = [
        json.loads(line)
        for line in (tmp_path / ".aa" / "state" / "scorekeeper" / "tournament_events.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    assert any(event["event_type"] == "match_auto_reported" for event in events)


def test_active_arcade_session_default_queues_high_confidence_score_delta(tmp_path, monkeypatch):
    watcher = FakeWatcher(
        baseline=[
            {"name": "MOM", "score": 1000, "rank": 1},
            {"name": "DAD", "score": 900, "rank": 2},
        ],
        final=[
            {"name": "DAD", "score": 2200, "rank": 1},
            {"name": "MOM", "score": 1000, "rank": 2},
        ],
    )
    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda _root: watcher)
    tournament_path = _write_tournament(tmp_path)

    service = ActiveArcadeSessionService(tmp_path)
    service.start_launch(
        game_id="game-sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        emulator="MAME",
        rom_name="sf2",
        source="launchbox_router",
    )

    finish = service.finish_launch(game_id="game-sf2", duration_seconds=180)

    assert finish["auto_reported"] is False
    assert finish["winner_candidate"]["status"] == "pending"
    assert finish["winner_candidate"]["winner_player"] == "Dad"
    assert service.list_pending_candidates()["count"] == 1
    tournament = json.loads(tournament_path.read_text(encoding="utf-8"))
    assert tournament["matches"][0]["winner"] is None


def test_active_arcade_session_queues_ambiguous_bound_match(tmp_path, monkeypatch):
    watcher = FakeWatcher(
        baseline=[{"name": "MOM", "score": 1000}, {"name": "DAD", "score": 900}],
        final=[{"name": "MOM", "score": 1100}, {"name": "DAD", "score": 1000}],
    )
    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda _root: watcher)
    _write_tournament(tmp_path)

    service = ActiveArcadeSessionService(tmp_path)
    service.start_launch(
        game_id="game-sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        emulator="MAME",
        rom_name="sf2",
        source="launchbox_router",
    )
    finish = service.finish_launch(game_id="game-sf2", duration_seconds=180, auto_apply=True)

    assert finish["auto_reported"] is False
    assert finish["winner_candidate"]["status"] == "pending"
    assert service.list_pending_candidates()["count"] == 1


def test_mame_match_state_file_queues_pending_candidate_for_supported_rom(tmp_path, monkeypatch):
    watcher = FakeWatcher(baseline=[], final=[])
    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda _root: watcher)
    _write_tournament(tmp_path)
    service = ActiveArcadeSessionService(tmp_path)

    service.start_launch(
        game_id="game-sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        emulator="MAME",
        rom_name="sf2",
        source="launchbox_router",
    )
    service.match_state_file.parent.mkdir(parents=True, exist_ok=True)
    service.match_state_file.write_text(
        json.dumps({
            "rom": "sf2",
            "winner_side": "p1",
            "confidence": "high",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "memory_map_version": "sf2-v1",
            "evidence": {"rounds": {"p1": 2, "p2": 0}},
        }),
        encoding="utf-8",
    )

    finish = service.finish_launch(game_id="game-sf2", duration_seconds=90)

    assert finish["auto_reported"] is False
    assert finish["winner_candidate"]["status"] == "pending"
    assert finish["winner_candidate"]["reason"] == "mame_match_state_candidate"
    assert finish["winner_candidate"]["winner_player"] == "Mom"
    assert finish["winner_candidate"]["memory_map_version"] == "sf2-v1"
    assert service.list_pending_candidates()["count"] == 1


def test_mame_match_state_file_ignores_unknown_and_stale_roms(tmp_path, monkeypatch):
    watcher = FakeWatcher(baseline=[], final=[])
    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda _root: watcher)
    _write_tournament(tmp_path)
    service = ActiveArcadeSessionService(tmp_path)

    service.start_launch(
        game_id="game-sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        emulator="MAME",
        rom_name="sf2",
        source="launchbox_router",
    )
    service.match_state_file.parent.mkdir(parents=True, exist_ok=True)
    service.match_state_file.write_text(
        json.dumps({
            "rom": "umk3",
            "winner_side": "p2",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "memory_map_version": "unproven",
        }),
        encoding="utf-8",
    )

    unknown_finish = service.finish_launch(game_id="game-sf2", duration_seconds=90)
    assert unknown_finish["winner_candidate"]["reason"] == "no_unambiguous_winner_evidence"

    service.start_launch(
        game_id="game-sf2",
        game_title="Street Fighter II",
        platform="Arcade",
        emulator="MAME",
        rom_name="sf2",
        source="launchbox_router",
    )
    service.match_state_file.write_text(
        json.dumps({
            "rom": "sf2",
            "winner_side": "p2",
            "timestamp": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "memory_map_version": "sf2-v1",
        }),
        encoding="utf-8",
    )

    stale_finish = service.finish_launch(game_id="game-sf2", duration_seconds=90)
    assert stale_finish["winner_candidate"]["reason"] == "no_unambiguous_winner_evidence"


def test_active_arcade_session_does_not_bind_generic_arcade_tournament(tmp_path, monkeypatch):
    watcher = FakeWatcher(baseline=[], final=[])
    monkeypatch.setattr("backend.services.hiscore_watcher.get_watcher", lambda _root: watcher)
    path = _write_tournament(tmp_path)
    tournament = json.loads(path.read_text(encoding="utf-8"))
    tournament["game"] = "Arcade"
    path.write_text(json.dumps(tournament), encoding="utf-8")

    result = ActiveArcadeSessionService(tmp_path).start_launch(
        game_id="game-pacman",
        game_title="Pac-Man",
        platform="Arcade",
        emulator="MAME",
        rom_name="pacman",
        source="launchbox_router",
    )

    assert result["tournament_binding"]["status"] == "not_bound"
