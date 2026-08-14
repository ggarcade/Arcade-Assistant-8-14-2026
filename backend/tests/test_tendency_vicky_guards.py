import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import tendencies
from backend.services import tendency_service
from backend.services.player_tendencies import PlayerTendencyService
from backend.services.tendency_service import TendencyService


def test_tendency_service_migrates_legacy_vicky_profile_path(tmp_path):
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "dad" / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy_bytes = json.dumps({
            "favorite_game": "Robotron",
            "total_sessions": 3,
        }).encode("utf-8")
    legacy.write_bytes(legacy_bytes)

    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    data = service.load("dad")
    canonical = tmp_path / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"
    first_canonical_bytes = canonical.read_bytes()

    assert data["preferences"]["favorite_games"] == ["Robotron"]
    assert data["stats"]["total_sessions"] == 3
    assert data["meta"]["migrated_from"] == str(legacy)
    assert canonical.exists()
    assert legacy.read_bytes() == legacy_bytes

    assert service.load("dad") == data
    assert canonical.read_bytes() == first_canonical_bytes
    assert legacy.read_bytes() == legacy_bytes


def test_canonical_tendency_profile_wins_over_legacy(tmp_path):
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    canonical_data = service.load("dad")
    canonical_data["preferences"]["favorite_games"] = ["Galaga"]
    service.save("dad", canonical_data)
    canonical = tmp_path / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"
    canonical_bytes = canonical.read_bytes()

    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "dad" / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(json.dumps({"favorite_game": "Robotron"}), encoding="utf-8")

    loaded = service.load("dad")

    assert loaded["preferences"]["favorite_games"] == ["Galaga"]
    assert "migrated_from" not in loaded["meta"]
    assert canonical.read_bytes() == canonical_bytes


def test_scorekeeper_preserves_canonical_preferences_and_adds_only_duration_delta(tmp_path):
    canonical_service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    canonical = canonical_service._create_default("Sarah")
    canonical["preferences"]["favorite_genres"] = ["Owner Genre"]
    canonical["preferences"]["favorite_platforms"] = ["Owner Platform"]
    canonical["preferences"]["favorite_games"] = ["Owner Curated Favorite"]
    canonical["stats"]["total_sessions"] = 4
    canonical["stats"]["total_play_time_minutes"] = 999
    canonical["recent"]["last_10_games"] = [{
        "game_id": "old",
        "title": "Old",
        "platform": "MAME",
        "genre": "Shooter",
        "played_at": "2026-08-01T12:00:00",
        "duration_mins": 3,
        "play_count": 1,
    }]
    canonical_service.save("Sarah", canonical)
    player_service = PlayerTendencyService(tmp_path)

    player_service.track_launch("Sarah", "new", "New", "MAME", "Maze")
    after_launch = canonical_service.load("Sarah")

    assert after_launch["preferences"]["favorite_genres"] == ["Owner Genre"]
    assert after_launch["preferences"]["favorite_platforms"] == ["Owner Platform"]
    assert after_launch["preferences"]["favorite_games"] == ["Owner Curated Favorite"]
    assert after_launch["stats"]["total_play_time_minutes"] == 999

    player_service.track_completion("Sarah", "new", 120)
    after_completion = canonical_service.load("Sarah")

    assert after_completion["preferences"]["favorite_genres"] == ["Owner Genre"]
    assert after_completion["preferences"]["favorite_platforms"] == ["Owner Platform"]
    assert after_completion["preferences"]["favorite_games"] == ["Owner Curated Favorite"]
    assert after_completion["stats"]["total_play_time_minutes"] == 1001


@pytest.mark.parametrize("unsafe_name", ["!!!", "guest!", "***"])
def test_scorekeeper_rejects_names_that_alias_guest(tmp_path, unsafe_name):
    service = PlayerTendencyService(tmp_path)

    with pytest.raises(ValueError, match="cannot alias the Guest profile"):
        service.track_launch(unsafe_name, "galaga", "Galaga", "MAME", "Shooter")

    assert not (tmp_path / "Arcade Assistant" / "profiles" / "guest").exists()


def test_scorekeeper_accepts_explicit_guest_identity(tmp_path):
    service = PlayerTendencyService(tmp_path)

    service.track_launch("Guest", "galaga", "Galaga", "MAME", "Shooter")

    assert service.get_tendency_file("Guest").exists()


def test_scorekeeper_rejects_distinct_names_that_share_a_canonical_path(tmp_path):
    service = PlayerTendencyService(tmp_path)
    service.track_launch("A B", "galaga", "Galaga", "MAME", "Shooter")
    canonical = service.get_tendency_file("A B")
    before = canonical.read_bytes()

    assert service.load_tendencies("a b")["player_name"] == "A B"
    with pytest.raises(ValueError, match="identity collision"):
        service.load_tendencies("AB")
    with pytest.raises(ValueError, match="identity collision"):
        service.track_launch("AB", "robotron", "Robotron 2084", "MAME", "Shooter")

    assert canonical.read_bytes() == before


def test_generic_stale_writer_cannot_erase_scorekeeper_update(tmp_path):
    canonical_service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    player_service = PlayerTendencyService(tmp_path)
    stale = canonical_service.load("Sarah")

    player_service.track_launch("Sarah", "galaga", "Galaga", "MAME", "Shooter")
    canonical_path = player_service.get_tendency_file("Sarah")
    after_launch = canonical_path.read_bytes()
    stale["core"]["display_name"] = "Stale Writer"

    with pytest.raises(RuntimeError, match="changed after it was read"):
        canonical_service.save("Sarah", stale)

    assert canonical_path.read_bytes() == after_launch
    assert player_service.load_tendencies("Sarah")["total_sessions"] == 1


def test_scorekeeper_recent_rollover_never_reduces_lifetime_duration(tmp_path):
    service = PlayerTendencyService(tmp_path)
    recent_games = [
        {
            "game_id": f"game-{index}",
            "title": f"Game {index}",
            "platform": "MAME",
            "genre": "Arcade",
            "last_played": f"2026-08-01T12:{index:02d}:00",
            "play_count": 1,
            "total_duration_minutes": 1,
        }
        for index in range(50)
    ]
    service.save_tendencies("Bobby", {
        "player_name": "Bobby",
        "created_at": "2026-08-01T12:00:00",
        "total_sessions": 50,
        "favorite_genres": ["Arcade"],
        "favorite_platforms": ["MAME"],
        "recent_games": recent_games,
        "play_patterns": {
            "preferred_time": "afternoon",
            "avg_session_duration": 1,
            "most_active_day": "Saturday",
        },
    })
    canonical_service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    assert canonical_service.load("Bobby")["stats"]["total_play_time_minutes"] == 50

    service.track_launch("Bobby", "game-50", "Game 50", "MAME", "Arcade")
    after_rollover = canonical_service.load("Bobby")

    assert len(service.load_tendencies("Bobby")["recent_games"]) == 50
    assert after_rollover["stats"]["total_play_time_minutes"] == 50


def test_corrupt_legacy_tendency_fails_closed(tmp_path):
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "dad" / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy_bytes = b"{not valid json"
    legacy.write_bytes(legacy_bytes)
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    canonical = tmp_path / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"

    with pytest.raises(ValueError, match="canonical state was not changed"):
        service.load("dad")

    assert not canonical.exists()
    assert not canonical.parent.exists()
    assert legacy.read_bytes() == legacy_bytes


def test_legacy_profile_escape_fails_closed_without_fallback(tmp_path, monkeypatch):
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "dad" / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("{}", encoding="utf-8")
    escaped = tmp_path / "outside" / "dad" / "tendencies.json"
    escaped.parent.mkdir(parents=True, exist_ok=True)
    escaped.write_text("{}", encoding="utf-8")
    original_resolve = Path.resolve

    def escaped_candidate(path, *args, **kwargs):
        if path == legacy:
            return escaped
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", escaped_candidate)
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")

    with pytest.raises(ValueError, match="escapes the legacy profiles root"):
        service.load("dad")

    assert not service._canonical_tendency_path("dad").exists()


def test_interrupted_legacy_migration_is_atomic_and_retryable(tmp_path, monkeypatch):
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "dad" / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy_bytes = json.dumps({"favorite_game": "Robotron", "total_sessions": 3}).encode("utf-8")
    legacy.write_bytes(legacy_bytes)
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    canonical = tmp_path / "Arcade Assistant" / "profiles" / "dad" / "tendencies.json"
    original_dump = tendency_service.json.dump

    def interrupted_dump(_data, stream, **_kwargs):
        stream.write('{"partial":')
        stream.flush()
        raise OSError("simulated interrupted migration")

    monkeypatch.setattr(tendency_service.json, "dump", interrupted_dump)
    with pytest.raises(OSError, match="simulated interrupted migration"):
        service.load("dad")

    assert not canonical.exists()
    assert not list(canonical.parent.glob(".tendencies.json.*.tmp"))
    assert legacy.read_bytes() == legacy_bytes

    monkeypatch.setattr(tendency_service.json, "dump", original_dump)
    recovered = service.load("dad")

    assert recovered["preferences"]["favorite_games"] == ["Robotron"]
    assert recovered["stats"]["total_sessions"] == 3
    assert recovered["meta"]["migrated_from"] == str(legacy)
    assert legacy.read_bytes() == legacy_bytes


def test_scorekeeper_legacy_profile_converges_without_rewriting_legacy(tmp_path):
    player_name = "Codex Runtime Proof"
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / player_name / "tendencies.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy_payload = {
        "player_name": player_name,
        "created_at": "2026-07-01T12:00:00",
        "total_sessions": 3,
        "favorite_genres": ["Shooter", "Maze"],
        "favorite_platforms": ["MAME"],
        "recent_games": [
            {
                "game_id": "galaga",
                "title": "Galaga",
                "platform": "MAME",
                "genre": "Shooter",
                "last_played": "2026-07-02T12:00:00",
                "play_count": 3,
                "total_duration_minutes": 12.5,
            }
        ],
        "play_patterns": {
            "preferred_time": "evening",
            "avg_session_duration": 4,
            "most_active_day": "Thursday",
        },
    }
    legacy_bytes = json.dumps(legacy_payload, indent=2).encode("utf-8")
    legacy.write_bytes(legacy_bytes)
    service = PlayerTendencyService(tmp_path)

    loaded = service.load_tendencies(player_name)
    canonical_path = service.get_tendency_file(player_name)
    canonical = json.loads(canonical_path.read_text(encoding="utf-8"))

    assert loaded == legacy_payload
    assert canonical["panels"]["scorekeeper_sam"]["player_tendencies"] == legacy_payload
    assert canonical["preferences"]["favorite_genres"] == ["Shooter", "Maze"]
    assert canonical["preferences"]["favorite_platforms"] == ["MAME"]
    assert canonical["preferences"]["favorite_games"] == ["Galaga"]
    assert canonical["stats"]["total_sessions"] == 3
    assert canonical["stats"]["total_play_time_minutes"] == 12.5
    assert canonical["recent"]["last_10_games"][0]["play_count"] == 3
    assert canonical["meta"]["migrated_from"] == str(legacy)
    assert legacy.read_bytes() == legacy_bytes

    service.track_launch(player_name, "galaga", "Galaga", "MAME", "Shooter")
    service.track_completion(player_name, "galaga", 150, score=99999)
    updated = service.load_tendencies(player_name)
    updated_canonical = json.loads(canonical_path.read_text(encoding="utf-8"))

    assert updated["total_sessions"] == 4
    assert updated["recent_games"][0]["play_count"] == 4
    assert updated["recent_games"][0]["total_duration_minutes"] == 15.0
    assert updated["play_patterns"]["avg_session_duration"] == 15
    assert "score" not in updated["recent_games"][0]
    assert updated_canonical["stats"]["total_sessions"] == 4
    assert updated_canonical["stats"]["total_play_time_minutes"] == 15.0
    assert "99999" not in canonical_path.read_text(encoding="utf-8")
    assert legacy.read_bytes() == legacy_bytes

    before_unknown_completion = canonical_path.read_bytes()
    service.track_completion(player_name, "unknown-game", 600, score=77777)
    assert canonical_path.read_bytes() == before_unknown_completion
    assert legacy.read_bytes() == legacy_bytes


def test_scorekeeper_new_profile_writes_only_the_canonical_store(tmp_path):
    service = PlayerTendencyService(tmp_path)
    player_name = "Bobby"
    legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / player_name / "tendencies.json"

    service.track_launch(player_name, "robotron", "Robotron 2084", "MAME", "Shooter")
    service.track_completion(player_name, "robotron", 120, score=12345)

    canonical = service.get_tendency_file(player_name)
    loaded = service.load_tendencies(player_name)
    assert canonical.exists()
    assert not legacy.exists()
    assert not legacy.parent.exists()
    assert loaded["total_sessions"] == 1
    assert loaded["recent_games"][0]["total_duration_minutes"] == 2.0
    assert "score" not in loaded["recent_games"][0]


def test_prior_canonical_legacy_archive_is_adopted_once(tmp_path):
    canonical_service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    canonical = canonical_service._create_default("fergdaddy")
    canonical["core"]["preferred_language"] = "es"
    canonical["panels"]["vicky_voice"]["greeting_style"] = "playful"
    canonical["stats"]["total_sessions"] = 7
    archived = {
        "player_name": "FergDaddy",
        "created_at": "2026-07-01T12:00:00",
        "favorite_genres": ["Fighting"],
        "favorite_platforms": ["MAME"],
        "recent_games": [{
            "game_id": "sf2",
            "title": "Street Fighter II",
            "platform": "MAME",
            "genre": "Fighting",
            "last_played": "2026-07-02T12:00:00",
            "play_count": 7,
            "total_duration_minutes": 21,
        }],
        "play_patterns": {
            "preferred_time": "night",
            "avg_session_duration": 3,
            "most_active_day": "Friday",
        },
    }
    canonical["legacy"] = {"legacy": archived, "dewey": {"sentinel": "unchanged"}}
    canonical_service.save("fergdaddy", canonical)
    canonical_path = canonical_service._canonical_tendency_path("fergdaddy")
    external_legacy = tmp_path / ".aa" / "state" / "voice" / "profiles" / "fergdaddy" / "tendencies.json"
    external_legacy.parent.mkdir(parents=True, exist_ok=True)
    external_payload = {**archived, "total_sessions": 99, "recent_games": []}
    external_bytes = json.dumps(external_payload).encode("utf-8")
    external_legacy.write_bytes(external_bytes)
    player_service = PlayerTendencyService(tmp_path)

    adopted = player_service.load_tendencies("fergdaddy")
    first_bytes = canonical_path.read_bytes()
    first_data = json.loads(first_bytes)

    assert adopted["total_sessions"] == 7
    assert adopted["recent_games"] == archived["recent_games"]
    assert first_data["legacy"] == {"legacy": archived, "dewey": {"sentinel": "unchanged"}}
    assert first_data["core"]["preferred_language"] == "es"
    assert first_data["panels"]["vicky_voice"]["greeting_style"] == "playful"
    assert first_data["meta"]["player_analytics_adopted_from"] == "legacy.legacy"
    assert external_legacy.read_bytes() == external_bytes

    assert player_service.load_tendencies("fergdaddy") == adopted
    assert canonical_path.read_bytes() == first_bytes
    assert external_legacy.read_bytes() == external_bytes


def test_ambiguous_normalized_legacy_profiles_fail_closed(tmp_path):
    payload = {
        "player_name": "AB",
        "created_at": "2026-07-01T12:00:00",
        "total_sessions": 1,
        "favorite_genres": [],
        "favorite_platforms": [],
        "recent_games": [],
        "play_patterns": {},
    }
    for name in ("A B", "AB"):
        path = tmp_path / ".aa" / "state" / "voice" / "profiles" / name / "tendencies.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")

    service = PlayerTendencyService(tmp_path)
    canonical = service.get_tendency_file("AB")
    with pytest.raises(ValueError, match="Ambiguous legacy tendency profiles"):
        service.load_tendencies("AB")
    assert not canonical.exists()

    with pytest.raises(ValueError, match="one non-empty path segment"):
        service.load_tendencies("../Sarah")
    assert not service.get_tendency_file("Sarah").exists()


def test_scorekeeper_canonical_mutation_retry_is_exactly_once(tmp_path, monkeypatch):
    service = PlayerTendencyService(tmp_path)
    service.track_launch("Bobby", "galaga", "Galaga", "MAME", "Shooter")
    canonical = service.get_tendency_file("Bobby")
    before = canonical.read_bytes()
    original_replace = tendency_service.os.replace

    def interrupted_replace(_source, _target):
        raise OSError("simulated canonical replace failure")

    monkeypatch.setattr(tendency_service.os, "replace", interrupted_replace)
    with pytest.raises(OSError, match="simulated canonical replace failure"):
        service.track_launch("Bobby", "robotron", "Robotron 2084", "MAME", "Shooter")

    assert canonical.read_bytes() == before
    assert not list(canonical.parent.glob(".tendencies.json.*.tmp"))

    monkeypatch.setattr(tendency_service.os, "replace", original_replace)
    service.track_launch("Bobby", "robotron", "Robotron 2084", "MAME", "Shooter")
    loaded = service.load_tendencies("Bobby")
    assert loaded["total_sessions"] == 2
    assert [game["game_id"] for game in loaded["recent_games"]].count("robotron") == 1


def test_independent_scorekeeper_services_serialize_profile_mutations(tmp_path):
    first = PlayerTendencyService(tmp_path)
    second = PlayerTendencyService(tmp_path)

    def launch(index):
        service = first if index % 2 else second
        service.track_launch("Bobby", f"game-{index}", f"Game {index}", "MAME", "Arcade")

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(launch, range(20)))

    loaded = first.load_tendencies("Bobby")
    assert loaded["total_sessions"] == 20
    assert len(loaded["recent_games"]) == 20
    assert {game["game_id"] for game in loaded["recent_games"]} == {f"game-{index}" for index in range(20)}
    assert not (tmp_path / ".aa" / "state" / "voice" / "profiles" / "Bobby").exists()


def _client_for(service, monkeypatch):
    monkeypatch.setattr(tendencies, "get_tendency_service", lambda: service)
    app = FastAPI()
    app.include_router(tendencies.router)
    return TestClient(app)


def _tree_snapshot(root):
    return [
        (str(path.relative_to(root)), None if path.is_dir() else path.read_bytes())
        for path in sorted(root.rglob("*"))
    ]


MUTATION_CASES = [
    ("put", "/api/local/tendencies/profile/dad/panel", {"panel": "vicky_voice", "data": {"tone": "warm"}}),
    ("put", "/api/local/tendencies/profile/dad/preferences", {"favorite_genres": ["Fighting"]}),
    ("put", "/api/local/tendencies/profile/dad/core", {"display_name": "Dad"}),
    ("post", "/api/local/tendencies/profile/dad/track/launch", {"game_id": "galaga", "title": "Galaga", "platform": "MAME"}),
    ("post", "/api/local/tendencies/profile/dad/track/end", {"game_id": "galaga", "duration_minutes": 5}),
    ("delete", "/api/local/tendencies/profile/dad", None),
]


@pytest.mark.parametrize(("method", "url", "payload"), MUTATION_CASES)
def test_tendency_write_routes_require_scope_and_reject_voice(
    tmp_path,
    monkeypatch,
    method,
    url,
    payload,
):
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    service.load("dad")
    client = _client_for(service, monkeypatch)
    before = _tree_snapshot(tmp_path)

    request = getattr(client, method)
    request_kwargs = {} if payload is None else {"json": payload}
    missing_scope = request(url, **request_kwargs)
    assert missing_scope.status_code == 400
    assert _tree_snapshot(tmp_path) == before

    wrong_scope = request(url, headers={"x-scope": "config"}, **request_kwargs)
    assert wrong_scope.status_code == 400
    assert _tree_snapshot(tmp_path) == before

    voice = request(
        url,
        headers={"x-scope": "state", "x-turn-mode": "voice"},
        **request_kwargs,
    )
    assert voice.status_code == 403
    assert _tree_snapshot(tmp_path) == before

    chat = request(
        url,
        headers={"x-scope": "state", "x-turn-mode": "chat"},
        **request_kwargs,
    )
    assert chat.status_code == 200


@pytest.mark.parametrize(("method", "url", "payload"), MUTATION_CASES)
def test_tendency_write_routes_reject_unsafe_profile_before_io(
    tmp_path,
    monkeypatch,
    method,
    url,
    payload,
):
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    client = _client_for(service, monkeypatch)
    before = _tree_snapshot(tmp_path)
    unsafe_url = url.replace("/dad", "/dad..")

    request = getattr(client, method)
    request_kwargs = {} if payload is None else {"json": payload}
    response = request(
        unsafe_url,
        headers={"x-scope": "state", "x-turn-mode": "chat"},
        **request_kwargs,
    )

    assert response.status_code == 400
    assert _tree_snapshot(tmp_path) == before


def test_tendency_get_routes_remain_available_without_write_scope(tmp_path, monkeypatch):
    service = TendencyService(tmp_path / "Arcade Assistant" / "profiles")
    service.load("dad")
    client = _client_for(service, monkeypatch)

    assert client.get("/api/local/tendencies/profiles").status_code == 200
    assert client.get("/api/local/tendencies/profile/dad").status_code == 200
    assert client.get("/api/local/tendencies/profile/dad/summary").status_code == 200
    assert client.get("/api/local/tendencies/profile/dad/panel/vicky_voice").status_code == 200
    assert client.get("/api/local/tendencies/profile/dad/recommendations").status_code == 200
