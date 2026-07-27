from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import blinky_chat, dewey, led, led_blinky


def _http_routes(router):
    contracts = set()
    for route in router.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None) or set()
        for method in methods:
            contracts.add((method.upper(), path))
    return contracts


def test_every_led_blinky_panel_api_contract_is_mounted():
    custom = _http_routes(led.router) | _http_routes(led_blinky.router)
    expected_custom = {
        ("POST", "/test"),
        ("POST", "/test/all"),
        ("POST", "/profile/preview"),
        ("POST", "/profile/apply"),
        ("GET", "/profiles"),
        ("GET", "/profiles/{profile_name}"),
        ("GET", "/status"),
        ("POST", "/refresh"),
        ("GET", "/devices"),
        ("POST", "/pattern/run"),
        ("POST", "/brightness"),
        ("GET", "/game-profile"),
        ("GET", "/game-profiles"),
        ("POST", "/game-profile/preview"),
        ("POST", "/game-profile/apply"),
        ("DELETE", "/game-profile"),
        ("POST", "/design/remember-game"),
        ("GET", "/channels"),
        ("POST", "/channels/preview"),
        ("POST", "/channels/apply"),
        ("DELETE", "/channels/{logical_button}"),
        ("POST", "/calibrate/start"),
        ("POST", "/calibrate/assign"),
        ("POST", "/calibrate/flash"),
        ("POST", "/calibrate/stop"),
        ("POST", "/calibrate/escape"),
        ("GET", "/engine-health"),
        ("GET", "/ownership-status"),
        ("GET", "/device-doctor/status"),
        ("POST", "/device-doctor/repair"),
        ("GET", "/appliance-readiness"),
        ("POST", "/diagnostics/channel-test"),
        ("POST", "/diagnostics/roll-call"),
        ("POST", "/diagnostics/proof/pulse"),
        ("POST", "/diagnostics/proof/result"),
        ("GET", "/diagnostics/proof/history"),
        ("GET", "/blinky/status"),
        ("POST", "/blinky/system-start"),
        ("POST", "/blinky/game-selected"),
        ("POST", "/blinky/game-launch"),
        ("POST", "/blinky/game-stop"),
        ("POST", "/blinky/effects/stop"),
        ("GET", "/blinky/effects/catalog"),
        ("GET", "/blinky/design/preferences"),
        ("POST", "/blinky/design/publication/preview"),
        ("POST", "/blinky/design/publication/apply"),
        ("GET", "/blinky/runtime/game-start"),
        ("GET", "/blinky/runtime/game-quit"),
        ("GET", "/blinky/translator-status"),
        ("GET", "/blinky/native-integration"),
        ("POST", "/blinky/native-integration/configure"),
        ("POST", "/blinky/tools/controls-editor"),
        ("GET", "/calibration-proof"),
        ("POST", "/calibration-proof/confirm"),
        ("GET", "/blinky/validate-xml"),
        ("POST", "/blinky/translate"),
        ("POST", "/blinky/tools/input-map"),
    }

    assert expected_custom <= custom
    assert ("POST", "/chat") in _http_routes(blinky_chat.router)


def test_led_websocket_contract_is_unique():
    websocket_paths = [
        route.path
        for route in led.router.routes
        if route.__class__.__name__ == "APIWebSocketRoute"
    ]

    assert websocket_paths.count("/ws") == 1


def test_led_blinky_dewey_handoff_round_trip_preserves_summary_and_context(tmp_path):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.include_router(dewey.router)
    client = TestClient(app)
    summary = "Diagnose the player-one button lighting without changing controls."
    context = {
        "target": "led-blinky",
        "profile": "arcade-blue",
        "logical_button": "p1.button1",
    }

    written = client.post(
        "/api/local/dewey/handoff",
        headers={"x-scope": "state"},
        json={
            "target": "led-blinky",
            "summary": summary,
            "timestamp": "2026-07-19T12:00:00Z",
            "topic": "LED diagnosis",
            "active_subject": {"title": "Robotron: 2084"},
            "handoff": context,
        },
    )
    fetched = client.get("/api/local/dewey/handoff/led-blinky")

    assert written.status_code == 200
    assert fetched.status_code == 200
    payload = fetched.json()["handoff"]
    assert payload["summary"] == summary
    assert payload["handoff"] == context
