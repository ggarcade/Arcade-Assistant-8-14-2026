import json
from datetime import datetime, timedelta

from backend.services.profile_state_service import (
    active_actor_file,
    consent_file,
    primary_profile_file,
    profile_file,
    resolve_active_actor,
    save_profile_bundle,
)


def test_save_profile_bundle_writes_compatibility_files_and_active_actor(tmp_path):
    result = save_profile_bundle(
        drive_root=tmp_path,
        payload={
            "user_id": "Dad",
            "display_name": "Dad",
            "initials": "DAD",
            "voice_prefs": {"dewey": "classic"},
            "vocabulary": ["cabinet means machine"],
            "player_position": "P2",
            "players": [
                {"user": "Mom", "controller": "Joystick 1"},
                {"user": "Dad", "controller": "Joystick 2"},
            ],
            "consent": {
                "accepted": True,
                "consentVersion": "2.0",
                "scopes": ["activity_tracking"],
            },
        },
        headers={"x-device-id": "cabinet-1", "x-panel": "voice", "x-turn-mode": "chat"},
        sanctioned_paths=[".aa/state/profile"],
        backup_on_write=False,
    )

    assert result["active_actor"]["profile_id"] == "dad"
    assert result["active_actor"]["seat"] == "P2"
    assert result["active_actor"]["consent"] is True
    assert consent_file(tmp_path).exists()
    assert primary_profile_file(tmp_path).exists()
    assert profile_file(tmp_path).exists()
    assert active_actor_file(tmp_path).exists()

    primary = json.loads(primary_profile_file(tmp_path).read_text(encoding="utf-8"))
    legacy = json.loads(profile_file(tmp_path).read_text(encoding="utf-8"))
    assert primary["display_name"] == "Dad"
    assert legacy["displayName"] == "Dad"
    assert legacy["preferences"]["playerPosition"] == "P2"


def test_active_actor_prefers_fresh_actor_file(tmp_path):
    active_actor_file(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    active_actor_file(tmp_path).write_text(
        json.dumps({
            "profile_id": "ava",
            "display_name": "Ava",
            "initials": "AVA",
            "seat": "P3",
            "source": "vicky_profile",
            "expires_at": None,
        }),
        encoding="utf-8",
    )

    result = resolve_active_actor(tmp_path)
    assert result["fallback_used"] is False
    assert result["active_actor"]["display_name"] == "Ava"


def test_stale_active_actor_falls_back_to_scorekeeper_session(tmp_path):
    active_actor_file(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    active_actor_file(tmp_path).write_text(
        json.dumps({
            "profile_id": "old",
            "display_name": "Old",
            "source": "guest_session",
            "expires_at": (datetime.now() - timedelta(minutes=1)).isoformat(),
        }),
        encoding="utf-8",
    )
    session_file = tmp_path / ".aa" / "state" / "scorekeeper" / "active_session.json"
    session_file.parent.mkdir(parents=True, exist_ok=True)
    session_file.write_text(
        json.dumps({
            "player_name": "Mike",
            "player_id": "mike",
            "expires_at": (datetime.now() + timedelta(minutes=30)).isoformat(),
            "players": [{"name": "Mike", "id": "mike", "position": 1}],
        }),
        encoding="utf-8",
    )

    result = resolve_active_actor(tmp_path)
    assert result["stale"] is True
    assert result["fallback_used"] is True
    assert result["source"] == "scorekeeper_session"
    assert result["active_actor"]["display_name"] == "Mike"


def test_active_actor_falls_back_to_primary_then_guest(tmp_path):
    primary_profile_file(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    primary_profile_file(tmp_path).write_text(
        json.dumps({
            "user_id": "sarah",
            "display_name": "Sarah",
            "initials": "SAR",
            "player_position": "P4",
            "consent": True,
        }),
        encoding="utf-8",
    )

    primary = resolve_active_actor(tmp_path)
    assert primary["source"] == "fallback_primary"
    assert primary["active_actor"]["seat"] == "P4"

    primary_profile_file(tmp_path).unlink()
    guest = resolve_active_actor(tmp_path)
    assert guest["source"] == "guest_session"
    assert guest["active_actor"]["profile_id"] == "guest"
