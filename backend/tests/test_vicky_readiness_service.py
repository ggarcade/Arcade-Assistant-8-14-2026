import json
from pathlib import Path

from backend.services.profile_state_service import (
    active_actor_file,
    consent_file,
    primary_profile_file,
    profile_file,
)
from backend.services.vicky_readiness_service import VickyReadinessService


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_ready_profile(root: Path) -> None:
    actor = {
        "schema_version": 1,
        "profile_id": "dad",
        "display_name": "Dad",
        "initials": "DAD",
        "seat": "P1",
        "source": "vicky_profile",
        "consent": True,
        "consent_scopes": ["profile_personalization"],
        "session_started_at": "2026-06-04T10:00:00",
        "expires_at": None,
        "updated_at": "2026-06-04T10:00:00",
        "device_id": "cabinet-1",
        "panel": "voice",
        "roster": [],
    }
    _write_json(active_actor_file(root), actor)
    _write_json(consent_file(root), {"accepted": True, "scopes": ["profile_personalization"]})
    _write_json(primary_profile_file(root), {"user_id": "dad", "display_name": "Dad", "consent": True})
    _write_json(profile_file(root), {"userId": "dad", "displayName": "Dad", "consent": True})


def test_vicky_readiness_reports_ready_when_voice_and_profile_truth_are_available(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-1")
    _write_ready_profile(tmp_path)

    readiness = VickyReadinessService().build(
        tmp_path,
        runtime_context={"speech": {"websocketConnected": True}, "microphone": {"permission": "granted"}},
    )

    assert readiness["status"] == "ready"
    assert readiness["owner_panel"] == "Vicky"
    assert readiness["blockers"] == []
    assert readiness["warnings"] == []


def test_vicky_readiness_blocks_when_speech_socket_is_down(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-1")
    _write_ready_profile(tmp_path)

    readiness = VickyReadinessService().build(
        tmp_path,
        runtime_context={"speech": {"websocketConnected": False}, "microphone": {"permission": "granted"}},
    )

    assert readiness["status"] == "blocked"
    assert readiness["blockers"] == ["Speech transcription socket is not connected."]
    assert readiness["next_action"] == "Refresh the Vicky voice connection or restart the gateway speech socket."


def test_vicky_readiness_degrades_for_missing_consent_and_guest_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-1")

    readiness = VickyReadinessService().build(
        tmp_path,
        runtime_context={"speech": {"websocketConnected": True}, "microphone": {"permission": "granted"}},
    )

    assert readiness["status"] == "degraded"
    assert any("fallback or guest active actor" in warning for warning in readiness["warnings"])
    assert any("consent is not accepted" in warning.lower() for warning in readiness["warnings"])


def test_vicky_diagnosis_returns_one_highest_impact_issue(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-1")
    _write_ready_profile(tmp_path)

    diagnosis = VickyReadinessService().diagnose(
        tmp_path,
        runtime_context={"speech": {"websocketConnected": False}, "microphone": {"permission": "granted"}},
    )

    assert diagnosis["status"] == "blocked"
    assert diagnosis["issue"]["id"] == "voice.stt"
    assert diagnosis["issue_count"] == 1
    assert diagnosis["readiness"]["status"] == "blocked"


def test_vicky_readiness_degrades_when_browser_voice_state_is_unreported(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-1")
    _write_ready_profile(tmp_path)

    readiness = VickyReadinessService().build(tmp_path)

    assert readiness["status"] == "degraded"
    assert any("microphone permission has not been reported" in warning.lower() for warning in readiness["warnings"])
    assert any("socket state has not been reported" in warning.lower() for warning in readiness["warnings"])
