import json
from pathlib import Path
from threading import Barrier, Thread
from types import SimpleNamespace

import pytest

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
    record_events = []
    remote_sync_flags = []
    rating_calls = []
    announcements = []
    monkeypatch.setattr(
        watcher,
        "_broadcast_score_updated",
        lambda *_args, **_kwargs: pytest.fail(
            "the lifecycle owns the game-exit score_updated event"
        ),
    )
    monkeypatch.setattr(
        watcher,
        "_broadcast_record_events",
        lambda events, *, sync_remote=True: (
            record_events.extend(events),
            remote_sync_flags.append(sync_remote),
        ),
    )
    monkeypatch.setattr(
        watcher,
        "_announce_record_events",
        lambda events: announcements.extend(events),
    )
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
    assert record_events[0]["player"] == "COD"
    assert remote_sync_flags == [False]
    assert announcements == []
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


def test_extract_for_rom_empty_parse_does_not_mutate_scores(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    hi_dir = tmp_path / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    (hi_dir / "1942.hi").write_bytes(b"fake-hi")
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({"pacman": [{"score": 10000, "name": "PAC"}]})
    original_bytes = watcher.output_path.read_bytes()
    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda _path: {"entries": [], "parsed_at": "2026-06-06T12:00:00"},
    )

    assert watcher.extract_for_rom("1942") is None
    assert watcher.output_path.read_bytes() == original_bytes


def test_extract_for_rom_persists_when_optional_notifications_fail(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    hi_dir = tmp_path / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    (hi_dir / "1942.hi").write_bytes(b"fake-hi")
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({"1942": [{"score": 40000, "name": "OLD"}]})
    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda _path: {
            "entries": [{"rank": 1, "score": 50000, "name": "COD"}],
            "parsed_at": "2026-06-06T12:00:00",
        },
    )

    def fail_notification(*_args, **_kwargs):
        raise RuntimeError("optional bridge unavailable")

    monkeypatch.setattr(watcher, "_broadcast_score_updated", fail_notification)
    monkeypatch.setattr(watcher, "_broadcast_record_events", fail_notification)
    monkeypatch.setattr(watcher, "_apply_rating_updates", fail_notification)
    monkeypatch.setattr(watcher, "_announce_record_events", fail_notification)

    result = watcher.extract_for_rom(" 1942 ")

    assert result["entries"][0]["score"] == 50000
    assert watcher.get_game_scores("1942")[0]["name"] == "COD"


def test_extract_for_rom_refuses_corrupt_cache_without_mutation(tmp_path, monkeypatch):
    hi_dir = tmp_path / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    (hi_dir / "1942.hi").write_bytes(b"fake-hi")
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    cache_file = scores_dir / "mame_scores.json"
    cache_file.write_text('{"pacman":', encoding="utf-8")
    scores_file = scores_dir / "scores.jsonl"
    scores_file.write_text('{"source":"manual","score":99}\n', encoding="utf-8")
    cache_before = cache_file.read_bytes()
    scores_before = scores_file.read_bytes()
    watcher = HiscoreWatcher(str(tmp_path))
    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda _path: {"entries": [{"score": 50000, "name": "COD"}]},
    )

    with pytest.raises(ValueError, match="Could not read"):
        watcher.extract_for_rom("1942")

    assert cache_file.read_bytes() == cache_before
    assert scores_file.read_bytes() == scores_before


def test_full_sync_missing_or_partial_sources_preserves_prior_games(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({
        "pacman": [{"score": 10000, "name": "PAC"}],
        "galaga": [{"score": 9000, "name": "GAL"}],
    })
    cache_before = watcher.output_path.read_bytes()
    scores_before = (watcher.output_path.parent / "scores.jsonl").read_bytes()

    assert watcher.sync_all()["pacman"][0]["score"] == 10000
    assert watcher.output_path.read_bytes() == cache_before
    assert (watcher.output_path.parent / "scores.jsonl").read_bytes() == scores_before

    hi_dir = tmp_path / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    (hi_dir / "pacman.hi").write_bytes(b"new")
    (hi_dir / "galaga.hi").write_bytes(b"unreadable")
    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda path: (
            {"entries": [{"score": 20000, "name": "NEW"}]}
            if path.stem == "pacman"
            else None
        ),
    )

    synced = watcher.sync_all()

    assert synced["pacman"][0]["score"] == 20000
    assert synced["galaga"][0]["score"] == 9000


def test_score_transaction_restores_both_files_after_projection_failure(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({"pacman": [{"score": 10000, "name": "PAC"}]})
    scores_file = watcher.output_path.parent / "scores.jsonl"
    cache_before = watcher.output_path.read_bytes()
    scores_before = scores_file.read_bytes()

    from backend.services import hiscore_watcher as watcher_module

    real_rewrite = watcher_module.rewrite_scores_jsonl

    def fail_after_projection(*args, **kwargs):
        real_rewrite(*args, **kwargs)
        raise RuntimeError("injected post-projection failure")

    monkeypatch.setattr(watcher_module, "rewrite_scores_jsonl", fail_after_projection)

    with pytest.raises(RuntimeError, match="injected post-projection failure"):
        watcher.save_scores({"1942": [{"score": 50000, "name": "COD"}]})

    assert watcher.output_path.read_bytes() == cache_before
    assert scores_file.read_bytes() == scores_before
    changes = [
        json.loads(line)
        for line in (
            tmp_path / ".aa" / "logs" / "scorekeeper_changes.jsonl"
        ).read_text(encoding="utf-8").splitlines()
    ]
    assert changes[-1]["action"] == "mame_score_merge_rolled_back"
    assert changes[-1]["details"]["exact_restore"] is True


def test_concurrent_targeted_extracts_preserve_both_rom_updates(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    hi_dir = tmp_path / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    for rom in ("1942", "galaga"):
        (hi_dir / f"{rom}.hi").write_bytes(b"fake-hi")
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({"pacman": [{"score": 10000, "name": "PAC"}]})
    parse_gate = Barrier(2)

    def parse(path):
        parse_gate.wait(timeout=5)
        return {"entries": [{"score": 50000, "name": path.stem.upper()}]}

    monkeypatch.setattr(watcher, "_parse_hi_file", parse)
    monkeypatch.setattr(watcher, "_broadcast_record_events", lambda *_a, **_k: None)
    monkeypatch.setattr(watcher, "_apply_rating_updates", lambda *_a, **_k: None)
    failures = []

    def extract(rom):
        try:
            watcher.extract_for_rom(rom)
        except Exception as exc:
            failures.append(exc)

    threads = [Thread(target=extract, args=(rom,)) for rom in ("1942", "galaga")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert failures == []
    assert all(not thread.is_alive() for thread in threads)
    assert set(json.loads(watcher.output_path.read_text(encoding="utf-8"))) == {
        "pacman",
        "1942",
        "galaga",
    }


def test_startup_reconciles_staged_and_committed_score_transactions(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({"pacman": [{"score": 10000, "name": "PAC"}]})
    scores_file = watcher.output_path.parent / "scores.jsonl"
    prior_cache = watcher.output_path.read_bytes()
    prior_scores = scores_file.read_bytes()
    staged = {
        "version": 1,
        "phase": "staged",
        "files": {
            "scores_jsonl": watcher._file_state(scores_file),
            "mame_scores": watcher._file_state(watcher.output_path),
        },
    }
    watcher._write_transaction_journal(staged)
    watcher.output_path.write_text('{"1942": []}', encoding="utf-8")
    scores_file.write_text('{"game_rom":"1942"}\n', encoding="utf-8")

    recovered = HiscoreWatcher(str(tmp_path))

    assert recovered.output_path.read_bytes() == prior_cache
    assert scores_file.read_bytes() == prior_scores
    assert not recovered._transaction_journal_path.exists()

    committed_cache = b'{"galaga": [{"score": 12345, "rank": 1}]}'
    committed_scores = b'{"game_rom":"galaga","score":12345}\n'
    committed = {
        "version": 1,
        "phase": "staged",
        "files": {
            "scores_jsonl": recovered._file_state(scores_file),
            "mame_scores": recovered._file_state(recovered.output_path),
        },
    }
    recovered.output_path.write_bytes(committed_cache)
    scores_file.write_bytes(committed_scores)
    committed["phase"] = "committed"
    committed["expected"] = {
        "scores_jsonl": recovered._content_hash(scores_file),
        "mame_scores": recovered._content_hash(recovered.output_path),
    }
    recovered._write_transaction_journal(committed)

    verified = HiscoreWatcher(str(tmp_path))

    assert verified.output_path.read_bytes() == committed_cache
    assert scores_file.read_bytes() == committed_scores
    assert not verified._transaction_journal_path.exists()


def test_regeneration_preview_and_refused_apply_never_recover_pending_state(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({"pacman": [{"score": 10000, "name": "PAC"}]})
    scores_file = watcher.output_path.parent / "scores.jsonl"
    staged = {
        "version": 1,
        "phase": "staged",
        "files": {
            "scores_jsonl": watcher._file_state(scores_file),
            "mame_scores": watcher._file_state(watcher.output_path),
        },
    }
    watcher._write_transaction_journal(staged)
    watcher.output_path.write_text(
        json.dumps({"1942": [{"score": 50000, "name": "COD"}]}),
        encoding="utf-8",
    )
    scores_file.write_text('{"game_rom":"1942","score":50000}\n', encoding="utf-8")
    cache_before = watcher.output_path.read_bytes()
    scores_before = scores_file.read_bytes()
    journal_before = watcher._transaction_journal_path.read_bytes()

    assert regenerate_scores_main(["--drive-root", str(tmp_path)]) == 0
    assert watcher.output_path.read_bytes() == cache_before
    assert scores_file.read_bytes() == scores_before
    assert watcher._transaction_journal_path.read_bytes() == journal_before

    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
        "--apply",
        "--confirm",
        "WRONG",
    ]) == 2
    assert watcher.output_path.read_bytes() == cache_before
    assert scores_file.read_bytes() == scores_before
    assert watcher._transaction_journal_path.read_bytes() == journal_before


def test_score_values_are_normalized_or_rejected_before_mutation(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({
        "1942": [{"score": "50,000", "rank": "1", "name": "COD"}],
    })
    scores_file = watcher.output_path.parent / "scores.jsonl"

    assert json.loads(watcher.output_path.read_text(encoding="utf-8"))["1942"][0]["score"] == 50000
    assert _read_scores_jsonl(tmp_path)[0]["rank"] == 1
    cache_before = watcher.output_path.read_bytes()
    rows_before = scores_file.read_bytes()

    with pytest.raises(ValueError, match="Invalid score"):
        watcher.save_scores({"1942": [{"score": "not-a-score", "name": "COD"}]})

    assert watcher.output_path.read_bytes() == cache_before
    assert scores_file.read_bytes() == rows_before


def test_registered_initials_keep_profile_identity_in_projection(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    monkeypatch.setattr(
        "backend.services.scorekeeper.sam_enhanced.InitialsMappingService.resolve_initials",
        lambda *_args, **_kwargs: SimpleNamespace(
            profile_name="Bobby",
            profile_id="profile-bobby",
        ),
    )
    watcher = HiscoreWatcher(str(tmp_path))

    watcher.save_scores({"1942": [{"score": 50000, "name": "BOB"}]})

    row = _read_scores_jsonl(tmp_path)[0]
    assert row["game_initials"] == "BOB"
    assert row["player"] == "Bobby"
    assert row["player_userId"] == "profile-bobby"
    assert row["player_source"] == "profile"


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


def test_regenerate_scores_jsonl_is_preview_only_until_shared_lock_exists(tmp_path):
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True, exist_ok=True)
    (scores_dir / "mame_scores.json").write_text(
        json.dumps({"1942": [{"rank": 1, "score": 50000, "name": "COD", "source": "hi2txt"}]}),
        encoding="utf-8",
    )
    scores_file = scores_dir / "scores.jsonl"
    manual_row = {
        "timestamp": "2026-05-12T00:00:00",
        "game": "Manual Game",
        "player": "Dad",
        "score": 1234,
        "source": "manual",
    }
    scores_file.write_text(json.dumps(manual_row) + "\n", encoding="utf-8")
    original_bytes = scores_file.read_bytes()

    assert regenerate_scores_main(["--drive-root", str(tmp_path)]) == 0
    assert scores_file.read_bytes() == original_bytes

    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
        "--confirm",
        CONFIRM_PHRASE,
    ]) == 0
    assert scores_file.read_bytes() == original_bytes

    assert regenerate_scores_main(["--drive-root", str(tmp_path), "--apply"]) == 2
    assert scores_file.read_bytes() == original_bytes

    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
        "--apply",
        "--confirm",
        CONFIRM_PHRASE,
    ]) == 1
    assert scores_file.read_bytes() == original_bytes
    assert not (tmp_path / ".aa" / "logs").exists()


def test_regenerate_scores_jsonl_rejects_malformed_source_without_writing(tmp_path):
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    scores_file = scores_dir / "scores.jsonl"
    scores_file.write_text('{"source":"manual","score":99}\n', encoding="utf-8")
    original_bytes = scores_file.read_bytes()
    (scores_dir / "mame_scores.json").write_text(
        '{"1942":"not-a-score-list"}',
        encoding="utf-8",
    )

    result = regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
    ])

    assert result == 1
    assert scores_file.read_bytes() == original_bytes
    assert not (tmp_path / ".aa" / "logs").exists()


def test_regenerate_scores_jsonl_rejects_empty_source_and_malformed_destination(
    tmp_path,
):
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    scores_file = scores_dir / "scores.jsonl"
    scores_file.write_text('{"source":"manual"}\nnot-json\n', encoding="utf-8")
    original_bytes = scores_file.read_bytes()
    source_file = scores_dir / "mame_scores.json"

    source_file.write_text("{}", encoding="utf-8")
    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
    ]) == 1
    assert scores_file.read_bytes() == original_bytes

    source_file.write_text(
        json.dumps({"galaga": [{"score": 0, "source": "mame_lua"}]}),
        encoding="utf-8",
    )
    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
    ]) == 1
    assert scores_file.read_bytes() == original_bytes

    source_file.write_text(
        json.dumps({"1942": [{"score": 50000, "name": "COD"}]}),
        encoding="utf-8",
    )
    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
    ]) == 1
    assert scores_file.read_bytes() == original_bytes


def test_regeneration_uses_the_watcher_projection_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "backend.services.launchbox_cache.get_games",
        lambda: [{
            "Id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
            "Title": "1942",
            "ApplicationPath": r"..\Roms\MAME\1942.zip",
        }],
    )
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    source = {
        "1942": [
            {
                "score": 50000,
                "name": "COD",
                "source": "hi2txt",
                "timestamp": "2026-08-01T10:00:00",
            },
            {
                "score": 40000,
                "name": "ALL",
                "source": "hi2txt",
                "timestamp": "2026-08-01T10:00:01",
            },
        ]
    }
    (scores_dir / "mame_scores.json").write_text(
        json.dumps(source),
        encoding="utf-8",
    )
    expected = HiscoreWatcher(str(tmp_path)).compile_mame_score_rows(source)

    compiled = []
    original_compile = HiscoreWatcher.compile_mame_score_rows

    def capture_projection(watcher, data, **kwargs):
        rows = original_compile(watcher, data, **kwargs)
        compiled.extend(rows)
        return rows

    monkeypatch.setattr(HiscoreWatcher, "compile_mame_score_rows", capture_projection)

    assert regenerate_scores_main(["--drive-root", str(tmp_path)]) == 0
    assert compiled == expected
    assert not (scores_dir / "scores.jsonl").exists()


def test_regeneration_preview_never_reads_live_player_authority(
    tmp_path,
    monkeypatch,
):
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    (scores_dir / "mame_scores.json").write_text(
        json.dumps({"1942": [{"score": 50000, "name": "Unknown"}]}),
        encoding="utf-8",
    )
    session_file = scores_dir / "active_session.json"
    session_file.write_text(
        json.dumps({
            "player_name": "Expired Player",
            "expires_at": "2000-01-01T00:00:00",
        }),
        encoding="utf-8",
    )
    session_before = session_file.read_bytes()
    monkeypatch.setenv("AA_DEVICE_ID", "preview-test-device")
    monkeypatch.setenv("SUPABASE_URL", "https://preview-must-not-connect.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "preview-test-key")
    monkeypatch.setattr(
        "backend.services.player_tendencies._get_supabase_active_player",
        lambda *_args, **_kwargs: pytest.fail(
            "maintenance preview consulted live Supabase player state"
        ),
    )
    monkeypatch.setattr(
        HiscoreWatcher,
        "_load_primary_profile",
        lambda *_args, **_kwargs: pytest.fail(
            "maintenance preview consulted live profile state"
        ),
    )

    assert regenerate_scores_main(["--drive-root", str(tmp_path)]) == 0
    assert session_file.read_bytes() == session_before
    assert not (scores_dir / "scores.jsonl").exists()


def test_regeneration_rejects_invalid_numeric_scores_without_writing(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    scores_file = scores_dir / "scores.jsonl"
    scores_file.write_text('{"source":"manual","score":99}\n', encoding="utf-8")
    original_bytes = scores_file.read_bytes()
    (scores_dir / "mame_scores.json").write_text(
        json.dumps({"1942": [{"score": "not-a-score", "name": "COD"}]}),
        encoding="utf-8",
    )

    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
    ]) == 1
    assert scores_file.read_bytes() == original_bytes


def test_regeneration_refuses_apply_before_reading_or_recovering_state(tmp_path):
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True)
    scores_file = scores_dir / "scores.jsonl"
    scores_file.write_text('{"source":"manual","score":99}\n', encoding="utf-8")
    original_bytes = scores_file.read_bytes()
    (scores_dir / "mame_scores.json").write_text(
        json.dumps({"1942": [{"score": 50000, "name": "COD"}]}),
        encoding="utf-8",
    )

    assert regenerate_scores_main([
        "--drive-root",
        str(tmp_path),
        "--apply",
        "--confirm",
        CONFIRM_PHRASE,
    ]) == 1
    assert scores_file.read_bytes() == original_bytes
    assert not (tmp_path / ".aa" / "logs").exists()


def test_lua_watcher_handles_single_game_live_shape(tmp_path, monkeypatch):
    """The Lua plugin writes a single-game object to mame_live_score.json:
        {"rom": "galaga", "score": 12340, "name": "LIVE", ...}
    _sync_lua_scores must normalize this into {"galaga": [{...}]} so
    downstream processing works."""
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    watcher = HiscoreWatcher(str(tmp_path))
    watcher.save_scores({
        "pacman": [{"score": 10000, "name": "PAC", "source": "hi2txt"}],
    })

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
        "pacman": [{
            "score": 10000,
            "rank": 0,
            "name": "PAC",
            "source": "hi2txt",
        }],
        "galaga": [{"score": 12340, "name": "LIVE",
                    "rank": 0,
                    "timestamp": "2026-06-10T12:00:00",
                    "source": "arcade_assistant_scores"}],
    }
    assert watcher._lua_initialized is True
    assert json.loads(watcher.output_path.read_text(encoding="utf-8"))["pacman"][0]["score"] == 10000
    assert {row["game_rom"] for row in _read_scores_jsonl(tmp_path)} == {"pacman", "galaga"}


@pytest.mark.parametrize("first_owner", ["background", "game_exit"])
def test_record_rating_is_order_independent(tmp_path, monkeypatch, first_owner):
    root = tmp_path / first_owner
    monkeypatch.setattr("backend.services.launchbox_cache.get_games", lambda: [])
    hi_dir = root / "Emulators" / "MAME" / "hiscore"
    hi_dir.mkdir(parents=True)
    (hi_dir / "1942.hi").write_bytes(b"fake-hi")
    watcher = HiscoreWatcher(str(root))
    watcher.save_scores({"1942": [{"score": 40000, "name": "OLD"}]})
    monkeypatch.setattr(
        watcher,
        "_parse_hi_file",
        lambda _path: {"entries": [{"score": 50000, "name": "COD"}]},
    )
    monkeypatch.setattr(watcher, "_broadcast_score_updated", lambda *_a, **_k: None)
    monkeypatch.setattr(watcher, "_broadcast_record_events", lambda *_a, **_k: None)
    monkeypatch.setattr(watcher, "_announce_record_events", lambda *_a, **_k: None)
    rating_calls = []
    monkeypatch.setattr(
        "backend.services.scorekeeper.rating_bridge.process_score_event",
        lambda **kwargs: rating_calls.append(kwargs),
    )

    if first_owner == "background":
        watcher._update_changed_games({"1942"})
        watcher.extract_for_rom("1942")
    else:
        watcher.extract_for_rom("1942")
        watcher._update_changed_games({"1942"})

    assert len(rating_calls) == 1
    assert rating_calls[0]["rom"] == "1942"
    assert rating_calls[0]["score"] == 50000
