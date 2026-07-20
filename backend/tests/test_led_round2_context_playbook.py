import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import led
from backend.services.blinky_service import BlinkyProcessManager


def test_manager_exposes_current_pending_and_last_selection(monkeypatch):
    manager = BlinkyProcessManager.get_instance()
    manager._pending_game = None
    manager._current_game = None
    manager._pending_selection = None
    manager._current_selection = None
    manager._last_selection = None
    manager._next_selection = None
    manager.DEBOUNCE_MS = 1

    async def ready():
        return None

    async def command(*_args, **_kwargs):
        return True, "OK"

    monkeypatch.setattr(manager, "_ensure_frontend_session", ready)
    monkeypatch.setattr(manager, "_run_cli", command)

    async def exercise():
        manager.note_selection(
            {
                "game_id": "galaga-id",
                "title": "Galaga",
                "platform": "Arcade MAME",
                "source": "launchbox_game_id",
            }
        )
        await manager.game_selected("galaga", "MAME")
        pending = manager.get_status()["pending_selection_record"]
        assert pending["rom"] == "galaga"
        assert pending["title"] == "Galaga"
        await asyncio.sleep(0.02)

    asyncio.run(exercise())
    status = manager.get_status()
    assert status["current_selection"]["game_id"] == "galaga-id"
    assert status["last_selection"]["platform"] == "Arcade MAME"
    assert status["current_selection"]["timestamp"]


def test_technician_playbook_maps_faults_without_running_roll_call(monkeypatch, tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["configs", ".aa"]}
    app.include_router(led.router, prefix="/api/local/led")

    async def readiness(_request):
        return {
            "status": "calibration_required",
            "game_lighting_ready": False,
            "device_doctor": {
                "commercial_ledblinky": {"exists": True},
                "repair_available": True,
            },
            "ledblinky_export": {"validation": {"valid": False}},
            "engine": {"last_error": None},
        }

    class Channels:
        @staticmethod
        def load_channels():
            return {}

    monkeypatch.setattr(led, "_led_appliance_readiness_payload", readiness)
    monkeypatch.setattr(led, "_channel_mapping_service_from_request", lambda _request: Channels())

    response = TestClient(app).get(
        "/api/local/led/diagnostics/playbook",
        headers={"x-scope": "state"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "faults_found"
    assert body["checks"]["roll_call"] == {"executed": False, "mode": "operator_guidance_only"}
    capabilities = {item["capability_id"] for item in body["recommended_actions"]}
    assert {"led.device_doctor.repair", "led.channel.apply", "led.blinky_export.sync", "led.roll_call"} <= capabilities


def test_round2_routes_are_present_in_openapi(tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["configs", ".aa"]}
    app.include_router(led.router, prefix="/api/local/led")
    paths = app.openapi()["paths"]
    assert "/api/local/led/diagnostics/playbook" in paths
    assert "/api/local/led/platform-schemes" in paths
    assert "/api/local/led/platform-scheme/preview" in paths
    assert "/api/local/led/platform-scheme/apply" in paths
