from backend.services.doc_readiness_service import DocReadinessService


def _summary_with_dependencies(**overrides):
    dependencies = {
        "configured_root": {"status": "ok", "summary": "Configured cabinet root is reachable."},
        "manifest": {"status": "ok", "summary": "Manifest loaded with sanctioned paths."},
        "launchbox": {"status": "ok", "summary": "LaunchBox installation looks healthy."},
        "plugin": {"status": "ok", "summary": "LaunchBox plugin bridge is responding."},
        "emulators": {"status": "ok", "summary": "Configured emulator paths validated."},
        "roms": {"status": "ok", "summary": "ROM folder structure looks healthy."},
        "bios": {"status": "ok", "summary": "BIOS folder is present."},
    }
    dependencies.update(overrides)
    return {
        "timestamp": "2026-06-03T16:00:00+00:00",
        "dependencies": dependencies,
        "dependency_overview": {"status": "ok"},
    }


def _performance(**overrides):
    payload = {
        "timestamp": "2026-06-03T16:00:00+00:00",
        "cpu": {"percent": 12.0},
        "memory": {"percent": 40.0},
        "disk": {"percent": 50.0},
    }
    payload.update(overrides)
    return payload


def _hardware(**overrides):
    payload = {
        "timestamp": "2026-06-03T16:00:00+00:00",
        "status": "healthy",
        "usb_backend": "available",
        "categories": [],
        "error": None,
    }
    payload.update(overrides)
    return payload


def test_readiness_reports_ready_when_no_blockers_or_warnings():
    readiness = DocReadinessService().build(
        summary=_summary_with_dependencies(),
        performance=_performance(),
        hardware=_hardware(),
        alerts=[],
    )

    assert readiness["status"] == "ready"
    assert readiness["owner_panel"] == "Doc"
    assert readiness["blockers"] == []
    assert readiness["warnings"] == []
    assert "ready" in readiness["summary"].lower()


def test_readiness_reports_degraded_for_warning_dependency_and_routes_owner():
    readiness = DocReadinessService().build(
        summary=_summary_with_dependencies(
            emulators={"status": "warning", "summary": "2/5 configured emulator paths validated."}
        ),
        performance=_performance(),
        hardware=_hardware(),
        alerts=[],
    )

    assert readiness["status"] == "degraded"
    assert readiness["owner_panel"] == "Wiz"
    assert readiness["warnings"] == ["2/5 configured emulator paths validated."]
    assert readiness["next_action"] == "Review the LaunchBox emulator inventory (Emulators.xml) and ensure each configured executable path points at an installed emulator."


def test_readiness_reports_blocked_for_error_dependency():
    readiness = DocReadinessService().build(
        summary=_summary_with_dependencies(
            launchbox={"status": "error", "summary": "LaunchBox folder is missing."}
        ),
        performance=_performance(),
        hardware=_hardware(),
        alerts=[],
    )

    assert readiness["status"] == "blocked"
    assert readiness["owner_panel"] == "LoRa"
    assert readiness["blockers"] == ["LaunchBox folder is missing."]
    assert readiness["next_action"] == "Open LoRa to validate LaunchBox library and launch routing."


def test_readiness_reports_degraded_for_active_warning_alert():
    readiness = DocReadinessService().build(
        summary=_summary_with_dependencies(),
        performance=_performance(),
        hardware=_hardware(),
        alerts=[
            {
                "id": "memory-high",
                "title": "High Memory Usage",
                "message": "Memory usage at 91.0%",
                "severity": "warning",
                "source": "performance",
            }
        ],
    )

    assert readiness["status"] == "degraded"
    assert readiness["owner_panel"] == "Doc"
    assert "Memory usage at 91.0%" in readiness["warnings"]


def test_readiness_routes_hardware_degradation_to_chuck():
    readiness = DocReadinessService().build(
        summary=_summary_with_dependencies(),
        performance=_performance(),
        hardware=_hardware(status="degraded", error="USB backend unavailable"),
        alerts=[],
    )

    assert readiness["status"] == "degraded"
    assert readiness["owner_panel"] == "Chuck"
    assert readiness["warnings"] == ["USB backend unavailable"]


def test_diagnosis_from_readiness_keeps_legacy_shape():
    service = DocReadinessService()
    readiness = service.build(
        summary=_summary_with_dependencies(
            bios={"status": "error", "summary": "BIOS folder is missing."}
        ),
        performance=_performance(),
        hardware=_hardware(),
        alerts=[],
    )
    diagnosis = service.diagnosis_from_readiness(readiness)

    assert diagnosis["status"] == "critical"
    assert diagnosis["issue_count"] == 1
    assert diagnosis["issues"][0]["owner_panel"] == "Wiz"
    assert diagnosis["panels"]["Wiz"]["status"] == "critical"
    assert (
        readiness["next_action"]
        == "Open Wiz to verify required BIOS files under LaunchBox\\Emulators\\bios before launching affected systems."
    )
    assert diagnosis["readiness"] is readiness
