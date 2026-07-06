import json

from backend.services.scorekeeper.rating_bridge import (
    DEFAULT_RATING,
    DEFAULT_DEVIATION,
    DEFAULT_VOLATILITY,
    default_rating_record,
    load_rating_records,
    process_score_event,
    rating_state_path,
    score_to_virtual_matches,
)


def test_score_to_virtual_matches_tokenizes_valid_opponents_and_skips_self():
    matches = score_to_virtual_matches(
        "Dad",
        1000,
        [
            {"name": "Mom", "score": 900},
            {"name": "Dad", "score": 800},
            {"name": "Ava", "score": 1000},
            {"name": "Bad", "score": "nope"},
        ],
    )

    assert [(match.player_b, match.score_a) for match in matches] == [
        ("Mom", 1.0),
        ("Ava", 0.5),
    ]


def test_process_score_event_updates_and_persists_local_ratings(tmp_path):
    result = process_score_event(
        rom="1942",
        player_id="Dad",
        score=50000,
        historical_scores=[
            {"name": "Mom", "score": 40000},
            {"name": "Ava", "score": 60000},
        ],
        drive_root=tmp_path,
    )

    assert result["updated"] is True
    assert result["matches"] == 2

    path = rating_state_path(tmp_path)
    assert path.exists()
    records = load_rating_records(tmp_path)
    assert sorted(records) == ["Ava", "Dad", "Mom"]
    assert records["Dad"]["games"] == 2
    assert records["Mom"]["games"] == 1
    assert records["Ava"]["games"] == 1
    assert records["Dad"]["rating"] != DEFAULT_RATING


def test_process_score_event_with_invalid_score_does_not_write(tmp_path):
    result = process_score_event(
        rom="1942",
        player_id="Dad",
        score="not-a-score",
        historical_scores=[{"name": "Mom", "score": 40000}],
        drive_root=tmp_path,
    )

    assert result == {
        "updated": False,
        "reason": "no_virtual_matches",
        "rom": "1942",
        "player_id": "Dad",
        "matches": 0,
    }
    assert not rating_state_path(tmp_path).exists()


def test_load_rating_records_accepts_legacy_tuple_cache(tmp_path):
    path = rating_state_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"Dad": [1510.0, 300.0, 0.07]}), encoding="utf-8")

    records = load_rating_records(tmp_path)

    assert records["Dad"]["rating"] == 1510.0
    assert records["Dad"]["deviation"] == 300.0
    assert records["Dad"]["volatility"] == 0.07


def test_default_rating_record_marks_unknown_players_as_not_existing():
    record = default_rating_record("New Player", exists=False)

    assert record["player_id"] == "New Player"
    assert record["rating"] == DEFAULT_RATING
    assert record["deviation"] == DEFAULT_DEVIATION
    assert record["volatility"] == DEFAULT_VOLATILITY
    assert record["exists"] is False
