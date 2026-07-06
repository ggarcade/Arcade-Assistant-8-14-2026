from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import health


def _client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": [str(tmp_path)]}
    app.state.policies = {}
    app.state.backup_on_write = True
    app.state.dry_run_default = False
    app.state.writes_allowed = True
    app.state.write_block_reason = None
    app.state.startup_errors = []
    app.include_router(health.router, prefix="/health")
    return TestClient(app)


def _readiness_payload():
    return {
        "status": "degraded",
        "summary": "Cabinet readiness is degraded. Main issue: CPU utilization is high.",
        "blockers": [],
        "warnings": ["CPU utilization is high."],
        "evidence": [{"id": "system.performance", "status": "warning"}],
        "issues": [
            {
                "id": "system.performance",
                "panel": "Doc",
                "owner_panel": "Doc",
                "severity": "warning",
                "problem": "CPU utilization is high.",
                "fix": "Review the Processes tab.",
            }
        ],
        "next_action": "Review the Processes tab.",
        "owner_panel": "Doc",
        "timestamp": "2026-06-03T16:00:00+00:00",
    }


def test_appliance_readiness_route_returns_doc_verdict(monkeypatch, tmp_path):
    async def fake_readiness(request):
        return _readiness_payload()

    monkeypatch.setattr(health, "build_doc_readiness_payload", fake_readiness)
    response = _client(tmp_path).get("/health/appliance-readiness")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["owner_panel"] == "Doc"
    assert payload["next_action"] == "Review the Processes tab."


def test_diagnose_route_uses_readiness_service_shape(monkeypatch, tmp_path):
    async def fake_readiness(request):
        return _readiness_payload()

    monkeypatch.setattr(health, "build_doc_readiness_payload", fake_readiness)
    response = _client(tmp_path).get("/health/diagnose")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["issue_count"] == 1
    assert payload["issues"][0]["owner_panel"] == "Doc"
    assert payload["readiness"]["status"] == "degraded"


def test_cabinet_overview_route_returns_doc_owned_payload(monkeypatch, tmp_path):
    async def fake_readiness(request):
        return _readiness_payload()

    class FakeCabinetOverviewService:
        async def build(self, drive_root, *, doc_readiness=None, app_state=None):
            assert drive_root == tmp_path
            assert doc_readiness["owner_panel"] == "Doc"
            assert app_state is not None
            return {
                "status": "needs_setup",
                "summary": "Cabinet overview needs setup.",
                "panels": [{"id": "doc", "name": "Doc", "status": "degraded"}],
                "cross_panel_warnings": [],
                "security_warnings": [],
                "golden_drive_warnings": [],
                "next_action": "Open Doc.",
                "owner_panel": "Doc",
                "timestamp": "2026-06-03T16:00:00+00:00",
            }

    monkeypatch.setattr(health, "build_doc_readiness_payload", fake_readiness)
    monkeypatch.setattr(health, "CabinetOverviewService", FakeCabinetOverviewService)

    response = _client(tmp_path).get("/health/cabinet-overview")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "needs_setup"
    assert payload["owner_panel"] == "Doc"


def test_doc_write_routes_reject_voice_mode(tmp_path):
    client = _client(tmp_path)
    headers = {
        "x-scope": "state",
        "x-device-id": "cabinet-1",
        "x-panel": "doc",
        "x-turn-mode": "voice",
    }

    dismiss_response = client.post("/health/alerts/cpu-high/dismiss", headers=headers, json={})
    optimize_response = client.post("/health/actions/optimize", headers=headers, json={})

    assert dismiss_response.status_code == 403
    assert optimize_response.status_code == 403


def test_health_route_includes_startup_warnings_when_warming() -> None:
    """Startup warnings must be visible while the readiness gate is waiting."""
    app = FastAPI()
    app.state.ready = False
    app.state.startup_status = "warming_up"
    app.state.startup_error = None
    app.state.startup_started_at = None
    app.state.startup_warnings = [
        {
            "component": "cabinet_registration",
            "message": "Cabinet registration timed out. The cabinet will retry on the next heartbeat.",
            "severity": "warning",
        }
    ]
    app.include_router(health.router, prefix="/health")

    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json()["startup_warnings"] == app.state.startup_warnings


def test_health_route_includes_startup_warnings_when_ready(monkeypatch: object) -> None:
    """Ready health responses still expose non-blocking startup warnings."""
    app = FastAPI()
    app.state.ready = True
    app.state.startup_status = "ready"
    app.state.startup_error = None
    app.state.startup_warnings = [
        {
            "component": "cabinet_registration",
            "message": "Cabinet registration did not complete. The cabinet will retry on the next heartbeat.",
            "severity": "warning",
        }
    ]

    def fake_performance_snapshot(_state: object) -> dict[str, str]:
        """Return the timestamp shape required by the health route."""
        return {"timestamp": "2026-06-14T00:00:00"}

    def fake_hardware() -> dict[str, object]:
        """Return a minimal hardware payload for the health route."""
        return {}

    def fake_summary(_request: object, _hardware: object, timestamp: str) -> dict[str, str]:
        """Avoid unrelated cabinet dependency checks in this focused test."""
        return {"status": "ok", "timestamp": timestamp}

    monkeypatch.setattr(health.health_service, "collect_performance_snapshot", fake_performance_snapshot)
    monkeypatch.setattr(health.health_service, "collect_hardware", fake_hardware)
    monkeypatch.setattr(health, "_build_summary_payload", fake_summary)
    app.include_router(health.router, prefix="/health")

    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json()["ready"] is True
    assert response.json()["startup_warnings"] == app.state.startup_warnings
