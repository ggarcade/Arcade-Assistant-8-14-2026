import json
from datetime import datetime, timedelta

from backend.services.sam_player_context import SamPlayerContextService, initials_from_name


def test_initials_from_name_is_stable_and_arcade_sized():
    assert initials_from_name("Dad") == "DAD"
    assert initials_from_name("Player One") == "PON"
    assert initials_from_name("") == "GST"


def test_player_context_prefers_active_vicky_session(tmp_path):
    session_file = tmp_path / ".aa" / "state" / "scorekeeper" / "active_session.json"
    session_file.parent.mkdir(parents=True, exist_ok=True)
    session_file.write_text(
        json.dumps({
            "player_name": "Dad",
            "player_id": "user-dad",
            "expires_at": (datetime.now() + timedelta(minutes=30)).isoformat(),
            "players": [
                {"name": "Dad", "id": "user-dad", "position": 1},
                {"name": "Mike", "id": "user-mike", "position": 2},
            ],
        }),
        encoding="utf-8",
    )
    consent_file = tmp_path / ".aa" / "state" / "profile" / "consent.json"
    consent_file.parent.mkdir(parents=True, exist_ok=True)
    consent_file.write_text(
        json.dumps({"accepted": True, "scopes": ["activity_tracking"]}),
        encoding="utf-8",
    )

    service = SamPlayerContextService(tmp_path)
    active = service.get_active_context()
    roster = service.get_roster_records(["Dad", "Mike", "Guest Player", "Ava"])

    assert active["displayName"] == "Dad"
    assert active["userId"] == "user-dad"
    assert active["seat"] == "P1"
    assert active["consent"]["accepted"] is True
    assert roster[0]["source"] == "session_roster"
    assert roster[1]["userId"] == "user-mike"
    assert roster[2]["source"] == "manual"


def test_player_context_prefers_vicky_active_actor(tmp_path):
    actor_file = tmp_path / ".aa" / "state" / "profile" / "active_actor.json"
    actor_file.parent.mkdir(parents=True, exist_ok=True)
    actor_file.write_text(
        json.dumps({
            "profile_id": "ava",
            "display_name": "Ava",
            "initials": "AVA",
            "seat": "P2",
            "source": "vicky_profile",
            "consent": True,
            "consent_scopes": ["activity_tracking"],
            "expires_at": None,
        }),
        encoding="utf-8",
    )

    active = SamPlayerContextService(tmp_path).get_active_context()
    assert active["displayName"] == "Ava"
    assert active["userId"] == "ava"
    assert active["seat"] == "P2"
    assert active["source"] == "vicky_profile"
    assert active["consent"]["accepted"] is True


def test_player_context_uses_primary_profile_then_guest(tmp_path):
    profile_file = tmp_path / ".aa" / "state" / "profile" / "primary_user.json"
    profile_file.parent.mkdir(parents=True, exist_ok=True)
    profile_file.write_text(
        json.dumps({
            "display_name": "Ava",
            "user_id": "user-ava",
            "initials": "AVA",
            "player_position": 3,
        }),
        encoding="utf-8",
    )

    profile_context = SamPlayerContextService(tmp_path).get_active_context()
    assert profile_context["displayName"] == "Ava"
    assert profile_context["userId"] == "user-ava"
    assert profile_context["seat"] == "P3"

    profile_file.unlink()
    guest_context = SamPlayerContextService(tmp_path).get_active_context()
    assert guest_context["displayName"] == "Guest"
    assert guest_context["source"] == "guest"
