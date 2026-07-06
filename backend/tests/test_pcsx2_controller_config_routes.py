from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard
from backend.services import pcsx2_controller_config as pcsx2


FIXTURE_INI = """[InputSources]
Keyboard = false
Mouse = true
SDL = true
DInput = false
XInput = false

[Pad1]
Type = DualShock2
Cross = Keyboard/Z
Circle = Keyboard/X
Start = Keyboard/Space
"""


def _write_fixture(root: Path) -> Path:
    target = root / pcsx2.PCSX2_TARGET_RELATIVE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(FIXTURE_INI, encoding="utf-8")
    return target


def _client(root: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = root
    app.state.manifest = {
        "sanctioned_paths": [
            "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
            ".aa",
        ]
    }
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _state_headers(**overrides) -> dict:
    headers = {
        "x-scope": "state",
        "x-panel": "console-wizard",
        "x-corr-id": "pcsx2-route",
    }
    headers.update(overrides)
    return headers


def _config_headers(**overrides) -> dict:
    headers = _state_headers(**{"x-scope": "config", "x-device-id": "cabinet-1"})
    headers.update(overrides)
    return headers


def _preview(client: TestClient):
    return client.post(
        "/api/local/console_wizard/pcsx2/keyboard/preview",
        headers=_state_headers(),
        json={},
    )


def _apply_payload(client: TestClient, **overrides):
    preview_response = _preview(client)
    assert preview_response.status_code == 200
    preview = preview_response.json()
    payload = {
        "confirmation": pcsx2.PCSX2_APPLY_CONFIRMATION,
        "preview_hash": preview["preview_hash"],
        "expected_target_hash": preview["target_hash"],
        "expected_proposed_hash": preview["proposed_hash"],
        "expected_diff_hash": preview["diff_hash"],
    }
    payload.update(overrides)
    return payload


def test_pcsx2_preview_route_returns_safe_relative_target(tmp_path):
    _write_fixture(tmp_path)
    client = _client(tmp_path)

    response = _preview(client)

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["service_status"] == "proposed"
    assert data["target_relative_path"] == pcsx2.PCSX2_TARGET_RELATIVE_TEXT
    assert ":" not in data["target_relative_path"]
    assert data["confirmation_phrase_for_apply"] == pcsx2.PCSX2_APPLY_CONFIRMATION
    assert data["safety"]["uses_generic_writer"] is False
    assert data["preview"]["provenance"]["mapping_source"] == "pcsx2_generic_keyboard_plus_sdl0"


def test_pcsx2_apply_route_requires_confirmation(tmp_path):
    _write_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client, confirmation="APPLY PCSX2")

    response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/apply",
        headers=_config_headers(),
        json=payload,
    )

    assert response.status_code == 403
    assert "APPLY PCSX2 KEYBOARD" in response.json()["detail"]


def test_pcsx2_apply_route_rejects_voice_mode_write(tmp_path):
    _write_fixture(tmp_path)
    client = _client(tmp_path)
    headers = _config_headers()
    headers.update({
        "x-wiz-mode": "voice",
        "x-wiz-session-audience": "customer",
    })

    response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/apply",
        headers=headers,
        json=_apply_payload(client),
    )

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "voice_mode_write_rejected"
    assert detail["template_key"] == "backend_rejected_voice_write"
    assert "Switch to chat" in detail["message"]


def test_pcsx2_preview_route_rejects_voice_mode_action(tmp_path):
    _write_fixture(tmp_path)
    client = _client(tmp_path)

    response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/preview",
        headers=_state_headers(**{
            "x-wiz-mode": "voice",
            "x-wiz-session-audience": "customer",
        }),
        json={},
    )

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "voice_mode_write_rejected"
    assert detail["template_key"] == "backend_rejected_voice_write"
    assert "Switch to chat" in detail["message"]


def test_pcsx2_apply_route_rejects_fingerprint_mismatch(tmp_path):
    _write_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client, preview_hash="bad")

    response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/apply",
        headers=_config_headers(),
        json=payload,
    )

    assert response.status_code == 409
    assert response.json()["service_status"] == "fingerprint_mismatch"


def test_pcsx2_apply_and_restore_routes_round_trip_fixture(tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()
    client = _client(tmp_path)

    apply_response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/apply",
        headers=_config_headers(),
        json=_apply_payload(client),
    )
    assert apply_response.status_code == 200
    apply_data = apply_response.json()
    assert apply_data["service_status"] == "applied"
    assert target.read_bytes() != original

    restore_response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/restore",
        headers=_config_headers(),
        json={
            "confirmation": pcsx2.PCSX2_RESTORE_CONFIRMATION,
            "target_path": pcsx2.PCSX2_TARGET_RELATIVE_TEXT,
            "backup_path": apply_data["backup"]["backup_path"],
            "backup_metadata_path": apply_data["backup"]["backup_metadata_path"],
        },
    )

    assert restore_response.status_code == 200
    restore_data = restore_response.json()
    assert restore_data["service_status"] == "restored"
    assert target.read_bytes() == original


def test_pcsx2_preview_reports_process_lock_and_apply_refuses(monkeypatch, tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()
    client = _client(tmp_path)

    monkeypatch.setattr(pcsx2, "is_pcsx2_running", lambda process_names=None: True)

    preview_response = _preview(client)
    assert preview_response.status_code == 200
    assert preview_response.json()["preview"]["process"]["pcsx2_running"] is True

    apply_response = client.post(
        "/api/local/console_wizard/pcsx2/keyboard/apply",
        headers=_config_headers(),
        json=_apply_payload(client),
    )

    assert apply_response.status_code == 423
    assert apply_response.json()["service_status"] == "blocked_process_running"
    assert target.read_bytes() == original
