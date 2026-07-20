from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard


def _client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _headers() -> Dict[str, str]:
    return {"x-scope": "state", "x-panel": "console-wizard"}


def _no_exclusions(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
    return {"source": "none", "warning": None, "exclusions": []}


def _no_preferences(*_args: Any, **_kwargs: Any) -> Dict[str, Any]:
    return {"source": "none", "user_profile_id": "guest", "preferences": None}


def test_devices_route_restores_live_wizard_contract(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_wizard_cabinet_exclusions", _no_exclusions)
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_gamepad_preferences", _no_preferences)
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [{
        "device_id": "pad-1",
        "product": "8BitDo Ultimate Controller",
        "xinput": True,
        "suggested_role": "gamepad",
    }])

    response = _client(tmp_path).get(
        "/api/local/console_wizard/devices?user_profile_id=ferg",
        headers=_headers(),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["devices"][0]["device_class"] == "console_gamepad"
    assert payload["devices"][0]["selectable_by_wizard"] is True


def test_devices_route_preserves_hardware_ownership(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_wizard_cabinet_exclusions", _no_exclusions)
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_gamepad_preferences", _no_preferences)
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [
        {
            "device_id": "led-1",
            "product": "LED-Wiz",
            "suggested_role": "led_controller",
            "controller_domain": "led_blinky",
        },
        {
            "device_id": "pacto-1",
            "product": "PactoTech 2000T",
            "suggested_role": "arcade_encoder",
            "controller_domain": "controller_chuck",
        },
    ])

    response = _client(tmp_path).get(
        "/api/local/console_wizard/devices",
        headers=_headers(),
    )

    assert response.status_code == 200
    devices = response.json()["devices"]
    assert devices[0]["device_class"] == "led_controller"
    assert devices[0]["selectable_by_wizard"] is False
    assert devices[1]["device_class"] == "arcade_encoder"
    assert devices[1]["selectable_by_wizard"] is False


def test_devices_route_moves_profile_exclusion_to_ignored(tmp_path, monkeypatch) -> None:
    exclusion = {"label": "Ignored by Wizard: cabinet encoder board"}
    monkeypatch.setattr(
        console_wizard.gamepad_prefs,
        "read_wizard_cabinet_exclusions",
        lambda *_args, **_kwargs: {
            "source": "user_tendency",
            "warning": None,
            "exclusions": [exclusion],
        },
    )
    monkeypatch.setattr(console_wizard.gamepad_prefs, "wizard_device_is_excluded", lambda *_args: exclusion)
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_gamepad_preferences", _no_preferences)
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [{
        "device_id": "pacto-1",
        "product": "PactoTech 2000T",
        "suggested_role": "arcade_encoder",
    }])

    response = _client(tmp_path).get(
        "/api/local/console_wizard/devices?user_profile_id=ferg",
        headers=_headers(),
    )

    payload = response.json()
    assert payload["devices"] == []
    assert payload["ignored_devices"][0]["wizard_ignored"] is True
    assert payload["wizard_exclusion_source"] == "user_tendency"


def test_devices_route_uses_saved_mapping_as_disconnected_fallback(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_wizard_cabinet_exclusions", _no_exclusions)
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [])
    monkeypatch.setattr(
        console_wizard.gamepad_prefs,
        "read_gamepad_preferences",
        lambda *_args, **_kwargs: {
            "source": "user_tendency",
            "user_profile_id": "ferg",
            "warning": None,
            "preferences": {
                "profile_id": "xbox360",
                "gamepad_identity": {"transport_name": "Saved Xbox pad"},
                "mappings": {"a": 0},
            },
        },
    )

    response = _client(tmp_path).get(
        "/api/local/console_wizard/devices?user_profile_id=ferg",
        headers=_headers(),
    )

    device = response.json()["devices"][0]
    assert device["product"] == "Saved Xbox pad"
    assert device["connected"] is False
    assert device["scan_fallback"] == "saved_gamepad_preferences"


def test_devices_route_fails_loud_without_becoming_a_404(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(console_wizard.gamepad_prefs, "read_wizard_cabinet_exclusions", _no_exclusions)
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: (_ for _ in ()).throw(RuntimeError("scan failed")))

    response = _client(tmp_path).get(
        "/api/local/console_wizard/devices",
        headers=_headers(),
    )

    assert response.status_code == 200
    assert response.json()["error"] == "Device scan unavailable: scan failed"
    assert response.json()["count"] == 0
