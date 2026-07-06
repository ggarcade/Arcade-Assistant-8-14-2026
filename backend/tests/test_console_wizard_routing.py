from typing import Any, Dict, List

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _state_headers() -> Dict[str, str]:
    return {"x-scope": "state", "x-panel": "console-wizard"}


def _gamepad() -> Dict[str, Any]:
    return {
        "vid": "0x045e",
        "pid": "0x028e",
        "vid_pid": "045e:028e",
        "name": "Xbox 360 Controller",
        "manufacturer": "Microsoft",
        "has_profile": True,
        "button_count": 11,
    }


def _encoder() -> Dict[str, Any]:
    return {
        "device_id": "encoder-1",
        "vid": "0x0c12",
        "pid": "0x0ef8",
        "vid_pid": "0c12:0ef8",
        "product": "Brook Universal Fighting Board",
        "manufacturer": "Brook",
        "num_buttons": 14,
    }


def _led_wiz() -> Dict[str, Any]:
    return {
        "device_id": "ledwiz-1",
        "vid": "0xfafa",
        "pid": "0x00f0",
        "vid_pid": "fafa:00f0",
        "product": "LED-Wiz",
        "manufacturer": "GroovyGameGear",
        "suggested_role": "led_controller",
        "controller_domain": "led_blinky",
        "num_buttons": 32,
    }


def _fake_enrich(device: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(device)
    if enriched.get("vid") == "0x0c12" and enriched.get("pid") == "0x0ef8":
        enriched["hint"] = {
            "family": "brook_ufb",
            "vendor": "Brook",
            "product_name": "Brook Universal Fighting Board",
        }
    return enriched


def test_controllers_all_returns_gamepads(monkeypatch) -> None:
    monkeypatch.setattr(console_wizard, "detect_controllers", lambda use_cache=True: [_gamepad()])
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [])
    monkeypatch.setattr(console_wizard, "enrich_with_hints", _fake_enrich)

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["controllers"][0]["device_class"] == "console_gamepad"
    assert payload["controllers"][0]["name"] == "Xbox 360 Controller"


def test_controllers_all_returns_encoders(monkeypatch) -> None:
    monkeypatch.setattr(console_wizard, "detect_controllers", lambda use_cache=True: [])
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [_encoder()])
    monkeypatch.setattr(console_wizard, "enrich_with_hints", _fake_enrich)

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["controllers"][0]["device_class"] == "arcade_encoder"
    assert payload["controllers"][0]["name"] == "Brook Universal Fighting Board"


def test_controllers_all_keeps_led_wiz_lighting_only(monkeypatch) -> None:
    monkeypatch.setattr(console_wizard, "detect_controllers", lambda use_cache=True: [])
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [_led_wiz()])
    monkeypatch.setattr(console_wizard, "enrich_with_hints", lambda device: dict(device))

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    led_wiz = payload["controllers"][0]
    assert led_wiz["name"] == "LED-Wiz"
    assert led_wiz["device_class"] == "led_controller"
    assert led_wiz["suggested_role"] == "led_controller"
    assert led_wiz["controller_domain"] == "led_blinky"
    assert led_wiz["selectable_by_wizard"] is False


def test_controllers_all_deduplicates(monkeypatch) -> None:
    same_device = {
        "vid": "0x045e",
        "pid": "0x028e",
        "vid_pid": "045e:028e",
        "product": "Xbox 360 Controller Duplicate",
        "manufacturer": "Microsoft",
    }
    monkeypatch.setattr(console_wizard, "detect_controllers", lambda use_cache=True: [_gamepad()])
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [same_device])
    monkeypatch.setattr(console_wizard, "enrich_with_hints", lambda device: dict(device))

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["controllers"][0]["device_class"] == "console_gamepad"


def test_controllers_all_graceful_on_gamepad_failure(monkeypatch) -> None:
    def fail_gamepads(use_cache: bool = True) -> List[Dict[str, Any]]:
        raise console_wizard.GamepadDetectionError("gamepad scan failed")

    monkeypatch.setattr(console_wizard, "detect_controllers", fail_gamepads)
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [_encoder()])
    monkeypatch.setattr(console_wizard, "enrich_with_hints", _fake_enrich)

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["controllers"][0]["device_class"] == "arcade_encoder"
    assert payload["errors"] == [
        {"source": "gamepad_detector", "error": "gamepad scan failed"}
    ]


def test_controllers_all_graceful_on_scanner_failure(monkeypatch) -> None:
    def fail_scan() -> List[Dict[str, Any]]:
        raise RuntimeError("scanner failed")

    monkeypatch.setattr(console_wizard, "detect_controllers", lambda use_cache=True: [_gamepad()])
    monkeypatch.setattr(console_wizard, "scan_devices", fail_scan)
    monkeypatch.setattr(console_wizard, "enrich_with_hints", _fake_enrich)

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["controllers"][0]["device_class"] == "console_gamepad"
    assert payload["errors"] == [
        {"source": "device_scanner", "error": "scanner failed"}
    ]


def test_controllers_all_empty(monkeypatch) -> None:
    monkeypatch.setattr(console_wizard, "detect_controllers", lambda use_cache=True: [])
    monkeypatch.setattr(console_wizard, "scan_devices", lambda: [])
    monkeypatch.setattr(console_wizard, "enrich_with_hints", _fake_enrich)

    response = _client().get("/api/local/console_wizard/controllers/all", headers=_state_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["controllers"] == []
    assert payload["count"] == 0
    assert any("No controllers" in hint for hint in payload["hints"])
