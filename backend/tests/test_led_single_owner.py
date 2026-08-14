from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import voice
from backend.services.voice.service import VoiceService


REPO_ROOT = Path(__file__).resolve().parents[2]
APP_SOURCE = (REPO_ROOT / "backend" / "app.py").read_text(encoding="utf-8")
GAME_LIFECYCLE_ROUTER_SOURCE = (
    REPO_ROOT / "backend" / "routers" / "game_lifecycle.py"
).read_text(encoding="utf-8")
GAME_LIFECYCLE_SERVICE_SOURCE = (
    REPO_ROOT / "backend" / "services" / "game_lifecycle.py"
).read_text(encoding="utf-8")
VOICE_SERVICE_SOURCE = (
    REPO_ROOT / "backend" / "services" / "voice" / "service.py"
).read_text(encoding="utf-8")
VOICE_COMMAND_BUFFER_SOURCE = (
    REPO_ROOT / "backend" / "services" / "voice" / "command_buffer.py"
).read_text(encoding="utf-8")


def test_application_wiring_exposes_only_commercial_led_routes():
    assert "from backend.services.led_hardware import write_port as led_write_port" not in APP_SOURCE
    assert "set_fire_callback(led_write_port)" not in APP_SOURCE
    assert "from backend.routers import blinky as blinky_patterns" not in APP_SOURCE
    assert "app.include_router(blinky_patterns.router" not in APP_SOURCE

    assert 'app.include_router(led_blinky.router, prefix="/api/local/led"' in APP_SOURCE
    assert 'app.include_router(led.router, prefix="/api/local/led"' in APP_SOURCE
    assert "app.include_router(game_lifecycle.router)" in APP_SOURCE


def test_game_lifecycle_has_no_native_hid_command_sink():
    for source in (GAME_LIFECYCLE_ROUTER_SOURCE, GAME_LIFECYCLE_SERVICE_SOURCE):
        assert "backend.services.led_hardware" not in source
        assert "LEDHardwareService" not in source
        assert ".write_port(" not in source

    assert "BlinkyProcessManager" in GAME_LIFECYCLE_ROUTER_SOURCE
    assert "manager.game_launch(" in GAME_LIFECYCLE_ROUTER_SOURCE
    assert "manager.game_stop(reason=\"game_exit\")" in GAME_LIFECYCLE_SERVICE_SOURCE


def test_voice_services_have_no_physical_led_command_sink():
    forbidden_physical_sinks = (
        "backend.services.led_hardware",
        "LEDHardwareService",
        ".write_port(",
        "get_led_arbiter",
        "LEDPriority",
        "BlinkyProcessManager",
        ".play_animation(",
    )

    for source in (VOICE_SERVICE_SOURCE, VOICE_COMMAND_BUFFER_SOURCE):
        for forbidden_sink in forbidden_physical_sinks:
            assert forbidden_sink not in source

    assert "get_parser()" in VOICE_SERVICE_SOURCE
    assert "await self.parser.parse(transcript)" in VOICE_SERVICE_SOURCE
    assert "await self._apply_intent(final_intent)" in VOICE_COMMAND_BUFFER_SOURCE


def test_basic_voice_lighting_fails_closed_before_resolving_service(monkeypatch):
    def fail_if_resolved():
        raise AssertionError("voice lighting must not resolve a hardware-capable service")

    monkeypatch.setattr(voice, "get_voice_service", fail_if_resolved)
    app = FastAPI()
    app.include_router(voice.router, prefix="/api")

    response = TestClient(app).post(
        "/api/voice/lighting-command",
        headers={"x-scope": "state"},
        json={"transcript": "make player one red"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == {
        "code": "COMMERCIAL_LEDBLINKY_OWNS_OUTPUT",
        "message": (
            "Voice lighting commands cannot change cabinet lights because "
            "commercial LEDBlinky owns physical output."
        ),
    }


def test_basic_voice_lighting_still_requires_state_scope():
    app = FastAPI()
    app.include_router(voice.router, prefix="/api")

    response = TestClient(app).post(
        "/api/voice/lighting-command",
        json={"transcript": "make player one red"},
    )

    assert response.status_code == 400
    assert "x-scope" in response.json()["detail"]


def test_nonmutating_voice_service_has_no_native_led_dependency():
    service = voice.get_voice_service()

    assert service.led_service is None


@pytest.mark.asyncio
async def test_voice_proposal_ignores_injected_physical_service():
    class ForbiddenPhysicalService:
        def __getattr__(self, name):
            raise AssertionError(f"voice attempted physical access through {name}")

    service = VoiceService(led_service=ForbiddenPhysicalService())
    updates = [
        update
        async for update in service.process_lighting_command("light p1 red")
    ]

    preview = next(update for update in updates if update["status"] == "preview_ready")
    complete = next(update for update in updates if update["status"] == "complete")

    assert preview["requires_confirmation"] is True
    assert complete["success"] is True
    assert complete["applied"] is False
    assert complete["requires_confirmation"] is True
    assert service.led_service is None
