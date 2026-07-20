import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import led
from backend.services.led_blinky_translator import LEDBlinkyTranslator


def _app(tmp_path):
    drive_root = tmp_path / "drive"
    (drive_root / "config" / "mappings").mkdir(parents=True)
    (drive_root / "configs" / "ledblinky" / "profiles").mkdir(parents=True)
    (drive_root / "config" / "mappings" / "controls.json").write_text(
        json.dumps({"mappings": {"p1.button1": {"pin": 1}}}),
        encoding="utf-8",
    )
    (drive_root / "configs" / "ledblinky" / "led_channels.json").write_text(
        json.dumps(
            {"channels": {"p1.button1": {"device_id": "fixture", "channel": 1}}}
        ),
        encoding="utf-8",
    )
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {
        "sanctioned_paths": ["config", "configs", "backups", "logs", ".aa"]
    }
    app.state.backup_on_write = True
    app.state.dry_run_default = True
    app.include_router(led.router, prefix="/api/local/led")
    return app


def _headers(*, confirmed=False):
    headers = {
        "x-scope": "config",
        "x-device-id": "cabinet-test",
        "x-panel": "led-blinky",
        "x-turn-mode": "voice",
    }
    if confirmed:
        headers["x-aa-voice-confirmed"] = "true"
    return headers


def test_voice_profile_write_fails_closed_until_confirmed(tmp_path):
    client = TestClient(_app(tmp_path))
    payload = {
        "profile_name": "voice-test",
        "scope": "default",
        "buttons": {"p1.button1": {"color": "#00E5FF"}},
        "dry_run": True,
    }

    rejected = client.post(
        "/api/local/led/profile/apply", json=payload, headers=_headers()
    )
    assert rejected.status_code == 403
    assert "confirmed" in rejected.json()["detail"].lower()

    accepted = client.post(
        "/api/local/led/profile/apply", json=payload, headers=_headers(confirmed=True)
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "dry_run"


def test_voice_export_write_fails_closed_until_confirmed(monkeypatch, tmp_path):
    client = TestClient(_app(tmp_path))
    monkeypatch.setattr(
        LEDBlinkyTranslator,
        "translate",
        classmethod(lambda cls, drive_root=None: {"success": True, "mappings_count": 1}),
    )

    rejected = client.post(
        "/api/local/led/blinky/translate", json={}, headers=_headers()
    )
    assert rejected.status_code == 403

    accepted = client.post(
        "/api/local/led/blinky/translate",
        json={},
        headers=_headers(confirmed=True),
    )
    assert accepted.status_code == 200
    assert accepted.json()["success"] is True


def test_voice_cabinet_marry_write_fails_closed(tmp_path):
    client = TestClient(_app(tmp_path))

    rejected = client.post(
        "/api/local/led/marry/start",
        json={"cabinet_id": "cabinet-test"},
        headers=_headers(),
    )

    assert rejected.status_code == 403
    assert "confirmed" in rejected.json()["detail"].lower()


def test_voice_platform_scheme_write_fails_closed_before_preview_lookup(tmp_path):
    client = TestClient(_app(tmp_path))
    payload = {
        "platform": "Super Nintendo",
        "profile_name": "sunset",
        "user_profile_id": "bobby",
        "operation": "apply",
        "preview_id": "not-a-real-preview",
        "confirmed": True,
    }
    rejected = client.post(
        "/api/local/led/platform-scheme/apply",
        json=payload,
        headers=_headers(),
    )
    assert rejected.status_code == 403

    confirmed = client.post(
        "/api/local/led/platform-scheme/apply",
        json=payload,
        headers=_headers(confirmed=True),
    )
    assert confirmed.status_code == 409
    assert "expired" in confirmed.json()["detail"].lower()
