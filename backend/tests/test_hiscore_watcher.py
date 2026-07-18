import json
from pathlib import Path
from types import SimpleNamespace

from backend.services.hiscore_watcher import HiscoreWatcher
from backend.services.scorekeeper.score_write_contract import restore_scorekeeper_snapshot
from backend.scripts.regenerate_scores_jsonl import CONFIRM_PHRASE, main as regenerate_scores_main


def _read_scores_jsonl(drive_root):
    scores_file = drive_root / ".aa" / "state" / "scorekeeper" / "scores.jsonl"
    return [
        json.loads(line)
        for line in scores_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_mame_watcher_preserves_launchbox_guid_and_rom_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.services.launchbox_cache.get_games",
        lambda: [{
            "id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
            "title": "1942",
            "application_path": r"..\Roms\MAME\1942.zip",
        }],
    )
    watcher = HiscoreWatcher(str(tmp_path))

    watcher.save_scores({
        "1942": [{
            "rank": 1,
            "score": 50000,
            "name": "COD",
            "timestamp": "2026-05-12T00:00:00",
            "source": "hi2txt",
        }]
    })

    rows = _read_scores_jsonl(tmp_path)
    assert len(rows) == 1
    assert rows[0]["game"] == "1942"
    assert rows[0]["game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
    assert rows[0]["game_id"] != "mame_1942"
    assert rows[0]["game_rom"] == "1942"
    assert rows[0]["rom_name"] == "1942"
    assert rows[0]["frontend_source"] == "mame"
    assert rows[0]["source"] == "hi2txt"


def test_mame_watcher_omits_authoritative_game_id_when_rom_unresolved(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))

    watcher.save_scores({
        "unknownrom": [{
            "rank": 1,
            "score": 12345,
            "name": "AAA",
            "timestamp": "2026-05-12T00:00:00",
            "source": "hi2txt",
        }]
    })

    rows = _read_scores_jsonl(tmp_path)
    assert len(rows) == 1
    assert "game_id" not in rows[0]
    assert rows[0].get("game_id") != "mame_unknownrom"
    assert rows[0]["game_rom"] == "unknownrom"
    assert rows[0]["rom_name"] == "unknownrom"
    assert rows[0]["frontend_source"] == "mame"
    assert rows[0]["source"] == "hi2txt"


def test_mame_watcher_flags_suspect_parser_player_names(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    suspect_names = ["Â© CAPCOM", "Ã‚Â© CAPCOM", "ALL", "RIGHT", "RESERVED", "???", "...."]

    watcher.save_scores({
        "1942": [
            {
                "rank": index + 1,
                "score": 50000 - index,
                "name": name,
                "timestamp": "2026-05-12T00:00:00",
                "source": "hi2txt",
            }
            for index, name in enumerate(suspect_names)
        ]
    })

    rows = _read_scores_jsonl(tmp_path)
    assert len(rows) == len(suspect_names)
    assert [row["raw_player_name"] for row in rows] == suspect_names
    for row in rows:
        assert row["player"] == "Unknown"
        assert row["player_name_review"] == "pending_review"
        assert row["player_name_review_reason"]
        assert row["player_source"] == "suspect_parser_artifact"
        assert "game_initials" not in row


def test_mame_watcher_keeps_valid_three_letter_initials(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))

    watcher.save_scores({
        "1942": [{
            "rank": 1,
            "score": 50000,
            "name": "GFG",
            "timestamp": "2026-05-12T00:00:00",
            "source": "hi2txt",
        }]
    })

    rows = _read_scores_jsonl(tmp_path)
    assert rows[0]["player"] == "GFG"
    assert rows[0]["game_initials"] == "GFG"
    assert "player_name_review" not in rows[0]
    assert "raw_player_name" not in rows[0]


def test_mame_record_event_uses_guid_only_when_mapping_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.services.launchbox_cache.get_games",
        lambda: [{
            "Id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
            "Title": "1942",
            "ApplicationPath": r"..\Roms\MAME\1942.zip",
        }],
    )
    watcher = HiscoreWatcher(str(tmp_path))

    event = watcher._build_record_event(
        "1942",
        [{"score": 40000, "name": "OLD"}],
        [{"score": 50000, "name": "COD"}],
    )

    assert event["game"] == "1942"
    assert event["game_title"] == "1942"
    assert event["game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
    assert event["game_id"] != "mame_1942"
    assert event["game_rom"] == "1942"
    assert event["rom_name"] == "1942"
    assert event["old_score"] == 40000
    assert event["new_score"] == 50000
    assert event["score_source"] == "hi2txt"
    assert event["proof_status"] == "pending_cabinet_proof"
    assert event["parser_review_status"] == "trusted"

    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    unmapped = HiscoreWatcher(str(tmp_path / "other"))._build_record_event(
        "notmapped",
        [{"score": 100}],
        [{"score": 200, "name": "AAA"}],
    )
    assert "game_id" not in unmapped
    assert unmapped["game_rom"] == "notmapped"


def test_mame_record_event_marks_suspect_player_pending_review(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))

    event = watcher._build_record_event(
        "1942",
        [{"score": 40000, "name": "OLD"}],
        [{
            "score": 50000,
            "name": "© CAPCOM",
            "source": "hi2txt",
            "source_file": str(tmp_path / "Emulators" / "MAME" / "hi" / "1942.hi"),
        }],
    )

    assert event["player"] == "Unknown"
    assert event["raw_player_name"] == "© CAPCOM"
    assert event["parser_review_status"] == "pending_review"
    assert event["parser_review_reason"] == "copyright_or_mojibake_player_name"
    assert event["source_file"].endswith("1942.hi")


def test_mame_watcher_reports_missing_hiscore_dirs(tmp_path):
    watcher = HiscoreWatcher(str(tmp_path))

    status = watcher.get_status()

    assert len(status["dirs_configured"]) == 4
    assert status["dirs_watched"] == []
    assert len(status["dirs_missing"]) == 4


def test_mame_watcher_honors_hi2txt_header_column_order(tmp_path, monkeypatch):
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.hi2txt_path.parent.mkdir(parents=True, exist_ok=True)
    watcher.hi2txt_path.write_bytes(b"")
    hi_file = tmp_path / "tempest.hi"
    hi_file.write_bytes(b"fake-hi")

    outputs = [
        ("RANK|NAME|SCORE\n1|EJD|10101\n2||9462", "EJD", 10101),
        ("RANK|SCORE|NAME\n1|5555|AAA", "AAA", 5555),
    ]
    for output, expected_name, expected_score in outputs:
        monkeypatch.setattr(
            "backend.services.hiscore_watcher.subprocess.run",
            lambda *args, _output=output, **kwargs: SimpleNamespace(
                returncode=0,
                stdout=_output,
                stderr="",
            ),
        )

        parsed = watcher._parse_hi_file(hi_file)

        assert parsed["entries"][0]["name"] == expected_name
        assert parsed["entries"][0]["score"] == expected_score


def test_extract_for_rom_updates_one_game_and_triggers_rating_bridge(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    hi_dir = tmp_path / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    hi_file = hi_dir / "1942.hi"
    hi_file.write_bytes(b"fake-hi")

    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({
        "1942": [{"rank": 1, "score": 40000, "name": "OLD", "source": "hi2txt"}],
        "pacman": [{"rank": 1, "score": 10000, "name": "PAC", "source": "hi2txt"}],
    })

    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda path: {
            "entries": [{"rank": 1, "score": 50000, "name": "COD", "source": "hi2txt"}],
            "parsed_at": "2026-06-06T12:00:00",
        },
    )
    score_updates = []
    record_events = []
    rating_calls = []
    monkeypatch.setattr(watcher, "_broadcast_score_updated", lambda games, source="watcher": score_updates.append((games, source)))
    monkeypatch.setattr(watcher, "_broadcast_record_events", lambda events: record_events.extend(events))
    monkeypatch.setattr(watcher, "_announce_record_events", lambda events: None)
    monkeypatch.setattr(
        "backend.services.scorekeeper.rating_bridge.process_score_event",
        lambda **kwargs: rating_calls.append(kwargs) or {"updated": True},
    )

    result = watcher.extract_for_rom("1942")

    assert result["rom"] == "1942"
    assert result["entries"][0]["score"] == 50000
    scores = json.loads(watcher.output_path.read_text(encoding="utf-8"))
    assert scores["1942"][0]["name"] == "COD"
    assert scores["pacman"][0]["name"] == "PAC"
    assert score_updates == [(["1942"], "game_exit")]
    assert record_events[0]["player"] == "COD"
    assert rating_calls[0]["rom"] == "1942"
    assert rating_calls[0]["player_id"] == "COD"
    assert rating_calls[0]["historical_scores"] == [{"rank": 1, "score": 40000, "name": "OLD", "source": "hi2txt"}]


def test_extract_for_rom_missing_hi_file_is_noop(tmp_path, monkeypatch):
    watcher = HiscoreWatcher(str(tmp_path))
    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda _path: (_ for _ in ()).throw(AssertionError("parse should not run")),
    )

    assert watcher.extract_for_rom("missing") is None


def test_mame_watcher_merge_uses_scorekeeper_contract_and_restores_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True, exist_ok=True)
    scores_file = scores_dir / "scores.jsonl"
    manual_row = {
        "timestamp": "2026-05-12T00:00:00",
        "game": "Manual Game",
        "player": "Dad",
        "score": 1234,
        "source": "manual",
    }
    scores_file.write_text(json.dumps(manual_row) + "\n", encoding="utf-8")

    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({
        "1942": [{
            "rank": 1,
            "score": 50000,
            "name": "COD",
            "timestamp": "2026-05-12T01:00:00",
            "source": "hi2txt",
        }]
    })

    rows = _read_scores_jsonl(tmp_path)
    assert rows[0] == manual_row
    assert rows[1]["game_rom"] == "1942"
    assert rows[1]["source"] == "hi2txt"

    log_file = tmp_path / ".aa" / "logs" / "scorekeeper_changes.jsonl"
    changes = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
    assert changes[-1]["action"] == "mame_score_merge"
    assert changes[-1]["backup_path"]
    assert changes[-1]["details"]["preserved_rows"] == 1
    assert changes[-1]["details"]["mame_rows"] == 1
    assert changes[-1]["details"]["file_backup_path"]

    snapshot_path = Path(changes[-1]["backup_path"])
    restore_scorekeeper_snapshot(
        tmp_path,
        snapshot_path,
        {"sanctioned_paths": [".aa/state"]},
        dry_run=False,
    )
    restored_rows = _read_scores_jsonl(tmp_path)
    assert restored_rows == [manual_row]


def test_regenerate_scores_jsonl_is_guarded_by_dry_run_and_confirmation(tmp_path):
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True, exist_ok=True)
    (scores_dir / "mame_scores.json").write_text(
        json.dumps({"1942": [{"rank": 1, "score": 50000, "name": "COD", "source": "hi2txt"}]}),
        encoding="utf-8",
    )
    scores_file = scores_dir / "scores.jsonl"

    assert regenerate_scores_main(["--drive-root", str(tmp_path)]) == 0
    assert not scores_file.exists()

    assert regenerate_scores_main(["--drive-root", str(tmp_path), "--apply"]) == 2
    assert not scores_file.exists()

    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
        "--apply",
        "--confirm",
        CONFIRM_PHRASE,
    ]) == 0
    rows = _read_scores_jsonl(tmp_path)
    assert rows[0]["source"] == "hi2txt"


def test_lua_watcher_handles_single_game_live_shape(tmp_path, monkeypatch):
    """The Lua plugin writes a single-game object to mame_live_score.json:
        {"rom": "galaga", "score": 12340, "name": "LIVE", ...}
    _sync_lua_scores must normalize this into {"galaga": [{...}]} so
    downstream processing works."""
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))

    # Write a live-format single-game object.
    live_file = tmp_path / "mame_live_score.json"
    live_data = {
        "rom": "galaga",
        "score": 12340,
        "name": "LIVE",
        "timestamp": "2026-06-10T12:00:00",
        "source": "arcade_assistant_scores",
    }
    live_file.write_text(json.dumps(live_data), encoding="utf-8")

    # Wire the lua watcher to this file.
    watcher._lua_scores_path = live_file
    watcher._lua_initialized = False

    # First sync initializes; second sync would broadcast.
    watcher._sync_lua_scores(broadcast=False)

    # After sync, _lua_last_scores should be the normalized multi-game dict.
    assert watcher._lua_last_scores == {
        "galaga": [{"score": 12340, "name": "LIVE",
                    "timestamp": "2026-06-10T12:00:00",
                    "source": "arcade_assistant_scores"}],
    }
    assert watcher._lua_initialized is True
