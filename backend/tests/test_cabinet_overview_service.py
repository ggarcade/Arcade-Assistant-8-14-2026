import json
from datetime import datetime, timedelta
from pathlib import Path

from backend.services.cabinet_overview_service import CabinetOverviewService, PANEL_ORDER


def _ready_payload(name):
    return {
        "status": "ready",
        "summary": f"{name} is ready.",
        "blockers": [],
        "warnings": [],
        "evidence": [],
        "next_action": f"Continue with {name}.",
        "owner_panel": name,
    }


def _write_active_actor(root: Path, *, profile_id="guest", source="vicky_profile", expired=False):
    actor_path = root / ".aa" / "state" / "profile" / "active_actor.json"
    actor_path.parent.mkdir(parents=True, exist_ok=True)
    expires_at = datetime.utcnow() + timedelta(hours=2)
    if expired:
        expires_at = datetime.utcnow() - timedelta(hours=1)
    actor_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profile_id": profile_id,
                "display_name": "Guest" if profile_id == "guest" else "Dad",
                "initials": "GST" if profile_id == "guest" else "DAD",
                "seat": "P1",
                "source": source,
                "consent": profile_id != "guest",
                "expires_at": expires_at.isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
            }
        ),
        encoding="utf-8",
    )


async def test_cabinet_overview_returns_all_nine_panels_when_ready(tmp_path, monkeypatch):
    _write_active_actor(tmp_path)
    service = CabinetOverviewService(panel_timeout_seconds=0.1)
    adapters = {
        panel["id"]: (lambda panel=panel: _ready_payload(panel["owner_panel"]))
        for panel in PANEL_ORDER
    }
    monkeypatch.setattr(service, "_adapters", lambda drive_root, doc_readiness: adapters)

    overview = await service.build(tmp_path, doc_readiness=_ready_payload("Doc"))

    assert overview["status"] == "ready"
    assert len(overview["panels"]) == 9
    assert {panel["id"] for panel in overview["panels"]} == {panel["id"] for panel in PANEL_ORDER}
    assert overview["validation_summary"]["counts"]["software_verified"] == 9
    assert "physical_validation_unknown" in overview["validation_summary"]["counts"]
    assert "Chuck" in overview["validation_summary"]["physical_validation_unknown_panels"]
    assert overview["next_action"].startswith("Continue normal operation")


async def test_cabinet_overview_degrades_one_failing_panel_without_failing_request(tmp_path, monkeypatch):
    _write_active_actor(tmp_path)
    service = CabinetOverviewService(panel_timeout_seconds=0.1)
    adapters = {
        panel["id"]: (lambda panel=panel: _ready_payload(panel["owner_panel"]))
        for panel in PANEL_ORDER
    }

    def broken_adapter():
        raise RuntimeError("panel offline")

    adapters["gunner"] = broken_adapter
    monkeypatch.setattr(service, "_adapters", lambda drive_root, doc_readiness: adapters)

    overview = await service.build(tmp_path, doc_readiness=_ready_payload("Doc"))
    gunner = next(panel for panel in overview["panels"] if panel["id"] == "gunner")

    assert overview["status"] == "degraded"
    assert gunner["status"] == "degraded"
    assert gunner["source"] == "adapter_error"
    assert "failed" in gunner["summary"].lower()


async def test_cabinet_overview_reports_missing_adapter_as_blocked(tmp_path, monkeypatch):
    _write_active_actor(tmp_path)
    service = CabinetOverviewService(panel_timeout_seconds=0.1)
    adapters = {
        panel["id"]: (lambda panel=panel: _ready_payload(panel["owner_panel"]))
        for panel in PANEL_ORDER
        if panel["id"] != "dewey"
    }
    monkeypatch.setattr(service, "_adapters", lambda drive_root, doc_readiness: adapters)

    overview = await service.build(tmp_path, doc_readiness=_ready_payload("Doc"))
    dewey = next(panel for panel in overview["panels"] if panel["id"] == "dewey")

    assert overview["status"] == "blocked"
    assert dewey["status"] == "blocked"
    assert dewey["source"] == "adapter_missing"
    assert any(warning["kind"] == "readiness_adapter_missing" for warning in overview["cross_panel_warnings"])
    assert {panel["status"] for panel in overview["panels"]}.issubset({"ready", "degraded", "blocked"})


async def test_cabinet_overview_wires_lora_dewey_and_wiz_adapters(tmp_path, monkeypatch):
    _write_active_actor(tmp_path)
    identity_root = tmp_path / "Arcade Assistant Local"
    monkeypatch.setenv("AA_IDENTITY_ROOT", str(identity_root))

    (tmp_path / "LaunchBox" / "Data" / "Platforms").mkdir(parents=True)
    (tmp_path / "LaunchBox" / "LaunchBox.exe").write_text("", encoding="utf-8")
    (tmp_path / "LaunchBox" / "Images").mkdir(parents=True)
    (tmp_path / "LaunchBox" / "Videos").mkdir(parents=True)
    (tmp_path / "LaunchBox" / "Emulators").mkdir(parents=True)
    (identity_root / "frontend" / "src" / "panels" / "dewey").mkdir(parents=True)
    (identity_root / "frontend" / "src" / "panels" / "dewey" / "DeweyPanel.jsx").write_text(
        "// Dewey panel\n",
        encoding="utf-8",
    )
    (identity_root / ".aa" / "state" / "wiz" / "canonical_configs").mkdir(parents=True)
    (identity_root / ".aa" / "state" / "console_wizard").mkdir(parents=True)

    service = CabinetOverviewService(panel_timeout_seconds=0.1)
    overview = await service.build(tmp_path, doc_readiness=_ready_payload("Doc"))
    by_id = {panel["id"]: panel for panel in overview["panels"]}

    assert by_id["lora"]["source"] == "readiness"
    assert by_id["dewey"]["source"] == "readiness"
    assert by_id["wiz"]["source"] == "readiness"
    assert by_id["lora"]["status"] in {"ready", "degraded"}
    assert by_id["dewey"]["status"] in {"ready", "degraded"}
    assert by_id["wiz"]["status"] in {"ready", "degraded"}
    assert not any(warning["kind"] == "readiness_adapter_missing" for warning in overview["cross_panel_warnings"])


async def test_cabinet_overview_reports_golden_drive_local_state_warnings(tmp_path, monkeypatch):
    _write_active_actor(tmp_path, profile_id="dad")
    (tmp_path / ".aa" / "device.json").parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / ".aa" / "device.json").write_text('{"device_id":"cabinet-1"}', encoding="utf-8")
    service = CabinetOverviewService(panel_timeout_seconds=0.1)
    adapters = {
        panel["id"]: (lambda panel=panel: _ready_payload(panel["owner_panel"]))
        for panel in PANEL_ORDER
    }
    monkeypatch.setattr(service, "_adapters", lambda drive_root, doc_readiness: adapters)

    overview = await service.build(tmp_path, doc_readiness=_ready_payload("Doc"))

    assert overview["status"] == "ready"
    kinds = {warning["kind"] for warning in overview["golden_drive_warnings"]}
    assert "local_active_actor" in kinds
    assert "local_cabinet_identity" in kinds
