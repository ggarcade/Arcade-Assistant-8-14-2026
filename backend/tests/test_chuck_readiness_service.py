import json

from backend.services import chuck_readiness_service as service


def write_controls(path, board_vid="0xD209", board_pid="0x0501", omit_key=None):
    required = {
        "p1.coin",
        "p1.start",
        "p1.up",
        "p1.down",
        "p1.left",
        "p1.right",
        "p1.button1",
        "p1.button2",
        "p2.coin",
        "p2.start",
        "p2.up",
        "p2.down",
        "p2.left",
        "p2.right",
        "p2.button1",
        "p2.button2",
    }
    if omit_key:
        required.remove(omit_key)
    controls_path = path / "config" / "mappings" / "controls.json"
    controls_path.parent.mkdir(parents=True, exist_ok=True)
    controls_path.write_text(
        json.dumps({
            "board": {
                "vid": board_vid,
                "pid": board_pid,
                "name": "Ultimarc I-PAC2",
            },
            "mappings": {
                key: {"pin": index + 1, "type": "button", "label": key}
                for index, key in enumerate(sorted(required))
            },
        }),
        encoding="utf-8",
    )


def patch_ready_dependencies(monkeypatch):
    catalog = {
        "status": "ready",
        "count": 1,
        "errors": [],
        "warnings": [],
        "entries": [{
            "vid_pid": "d209:0501",
            "registry_id": "ultimarc_ipac2_test",
            "recommended_for_chuck": True,
            "requires_operator_declaration": False,
        }],
    }
    monkeypatch.setattr(service, "load_encoder_catalog", lambda: catalog)
    monkeypatch.setattr(service, "detect_arcade_boards", lambda: [{
        "name": "Ultimarc I-PAC2",
        "vid": "D209",
        "pid": "0501",
        "vid_pid": "d209:0501",
        "detected": True,
        "board_type": "keyboard_encoder",
    }])
    monkeypatch.setattr(service, "get_scanner_capabilities", lambda: {
        "platform": "Windows",
        "hid_import_ok": True,
        "hid_import_error": None,
        "hid_enumeration_ok": True,
        "hid_enumeration_error": None,
        "pyusb_import_ok": True,
        "pyusb_backend_ok": True,
        "pyusb_backend_error": None,
        "pygame_ok": True,
        "pygame_error": None,
        "windows_pnp_available": True,
        "windows_pnp_error": None,
        "inventory_available": True,
        "warnings": [],
    })
    monkeypatch.setattr(service, "read_chuck_encoder_declarations", lambda drive_root: {
        "status": "ok",
        "declarations": [],
    })
    monkeypatch.setattr(service, "resolve_active_actor", lambda drive_root: {
        "active_actor": {"profile_id": "dad", "display_name": "Dad"},
        "source": "active_actor",
        "stale": False,
        "fallback_used": False,
    })
    monkeypatch.setattr(service, "resolve_game_context", lambda drive_root: {
        "source": "runtime_state",
        "fresh": True,
        "game": {"title": "Robotron", "platform": "Arcade"},
        "warning": None,
    })
    monkeypatch.setattr(service, "get_chuck_config_preview", lambda drive_root, lane: {
        "status": "ready",
        "display_name": lane,
        "path": f"{lane}.cfg",
        "entry_count": 2,
        "write_support": True,
    })
    monkeypatch.setattr(service, "preview_configure_all", lambda drive_root: {
        "summary": {"all_ready": True, "ready": 4, "changed": 0, "targets": 4},
        "preview_id": "preview-1",
        "game": {"title": "Robotron"},
        "mapping_source": "controls_json",
    })
    monkeypatch.setattr(service, "build_chuck_cabinet_snapshot", lambda drive_root, **kwargs: {
        "ready": True,
        "board": {"fingerprint": "fixture-board"},
        "mapping": {"status": "ready", "sha256": "fixture-mapping"},
        "input_proof": {"status": "ready"},
        "topology": {"player_mode": "2p", "player_capacity": 2},
        "blockers": [],
    })


def test_chuck_readiness_ready_with_board_mapping_lanes_and_input_proof(tmp_path, monkeypatch):
    write_controls(tmp_path)
    patch_ready_dependencies(monkeypatch)

    result = service.build_chuck_readiness(
        tmp_path,
        latest_input_event={"control": "p1.button1", "timestamp": "2026-06-04T12:00:00Z"},
    )

    assert result["status"] == "ready"
    assert result["evidence"]["control_proof"]["verdict"] == "Controls Ready"
    assert result["evidence"]["last_input_test_result"]["status"] == "ready"


def test_chuck_readiness_needs_setup_when_no_board_or_declaration(tmp_path, monkeypatch):
    write_controls(tmp_path)
    patch_ready_dependencies(monkeypatch)
    monkeypatch.setattr(service, "detect_arcade_boards", lambda: [])
    monkeypatch.setattr(service, "build_chuck_cabinet_snapshot", lambda drive_root, **kwargs: {
        "ready": False,
        "board": None,
        "mapping": {"status": "ready"},
        "input_proof": {"status": "missing"},
        "topology": {"player_mode": "2p", "player_capacity": 0},
        "blockers": [{"code": "board_not_detected", "detail": "No authoritative cabinet encoder is live."}],
    })

    result = service.build_chuck_readiness(tmp_path)

    assert result["status"] == "needs_setup"
    assert result["evidence"]["control_proof"]["verdict"] == "Board Not Detected"
    assert any(item["code"] == "board_not_detected" for item in result["warnings"])


def test_chuck_readiness_degrades_when_scanner_unavailable(tmp_path, monkeypatch):
    write_controls(tmp_path)
    patch_ready_dependencies(monkeypatch)
    monkeypatch.setattr(service, "detect_arcade_boards", lambda: [])
    monkeypatch.setattr(service, "build_chuck_cabinet_snapshot", lambda drive_root, **kwargs: {
        "ready": False,
        "board": None,
        "mapping": {"status": "ready"},
        "input_proof": {"status": "missing"},
        "topology": {"player_mode": "2p", "player_capacity": 0},
        "blockers": [{"code": "board_not_detected", "detail": "No authoritative cabinet encoder is live."}],
    })
    monkeypatch.setattr(service, "get_scanner_capabilities", lambda: {
        "platform": "Windows",
        "hid_import_ok": False,
        "hid_import_error": "hidapi DLL missing",
        "hid_enumeration_ok": False,
        "hid_enumeration_error": "hidapi DLL missing",
        "pyusb_import_ok": True,
        "pyusb_backend_ok": False,
        "pyusb_backend_error": "No libusb backend found",
        "pygame_ok": False,
        "pygame_error": "pygame unavailable",
        "windows_pnp_available": False,
        "windows_pnp_error": "Get-PnpDevice unavailable",
        "inventory_available": False,
        "warnings": [
            {
                "code": "hid_import_unavailable",
                "summary": "Python HID import failed.",
                "detail": "hidapi DLL missing",
            }
        ],
    })

    result = service.build_chuck_readiness(tmp_path)

    assert result["status"] == "degraded"
    assert result["evidence"]["live_board_detection"]["status"] == "blocked"
    assert result["evidence"]["control_proof"]["verdict"] == "Scanner Unavailable"
    assert any(item["code"] == "board_scan_unavailable" for item in result["warnings"])


def test_chuck_readiness_blocks_missing_controls_json(tmp_path, monkeypatch):
    patch_ready_dependencies(monkeypatch)

    result = service.build_chuck_readiness(tmp_path)

    assert result["status"] == "blocked"
    assert result["blockers"][0]["code"] == "controls_json_not_ready"
    assert result["evidence"]["control_proof"]["verdict"] == "Needs Mapping"


def test_chuck_readiness_degrades_when_core_mapping_is_incomplete(tmp_path, monkeypatch):
    write_controls(tmp_path, omit_key="p2.button2")
    patch_ready_dependencies(monkeypatch)
    monkeypatch.setattr(service, "build_chuck_cabinet_snapshot", lambda drive_root, **kwargs: {
        "ready": False,
        "board": {"fingerprint": "fixture-board"},
        "mapping": {"status": "incomplete"},
        "input_proof": {"status": "ready"},
        "topology": {"player_mode": "2p", "player_capacity": 2},
        "blockers": [{"code": "mapping_incomplete", "detail": "One required control is missing."}],
    })

    result = service.build_chuck_readiness(tmp_path)

    assert result["status"] == "blocked"
    assert any(item["code"] == "sacred_button_law_incomplete" for item in result["warnings"])


def test_chuck_diagnosis_returns_one_safe_next_action(tmp_path, monkeypatch):
    write_controls(tmp_path)
    patch_ready_dependencies(monkeypatch)
    monkeypatch.setattr(service, "detect_arcade_boards", lambda: [])
    monkeypatch.setattr(service, "build_chuck_cabinet_snapshot", lambda drive_root, **kwargs: {
        "ready": False,
        "board": None,
        "mapping": {"status": "ready"},
        "input_proof": {"status": "missing"},
        "topology": {"player_mode": "2p", "player_capacity": 0},
        "blockers": [{"code": "board_not_detected", "detail": "No authoritative cabinet encoder is live."}],
    })

    readiness = service.build_chuck_readiness(tmp_path)
    diagnosis = service.diagnose_chuck_readiness(readiness)

    assert diagnosis["issue"]["code"] == "board_not_detected"
    assert diagnosis["owner_panel"] == "Chuck"
    assert diagnosis["next_action"]


def test_missing_marry_evidence_is_visible_but_does_not_demote_readiness(tmp_path, monkeypatch):
    write_controls(tmp_path)
    patch_ready_dependencies(monkeypatch)

    result = service.build_chuck_readiness(tmp_path)

    assert result["status"] == "ready"
    binding = result["evidence"]["cabinet_binding"]
    assert binding["state"] == "missing"
    assert binding["exists"] is False
    assert not any(
        item["code"] in {"cabinet_binding_missing", "input_attestation_drift"}
        for item in result["warnings"]
    )


def test_marry_evidence_drift_surfaces_as_readiness_warning(tmp_path, monkeypatch):
    write_controls(tmp_path)
    patch_ready_dependencies(monkeypatch)

    class DriftedBindingStore:
        def __init__(self, drive_root):
            self.drive_root = drive_root

        def status(self):
            return {
                "exists": True,
                "ready": False,
                "repair_scope": "targeted",
                "changed_controls": ["p1.button3"],
                "blockers": [
                    "Controller Chuck mapping no longer matches the married physical controls"
                ],
                "blocker_codes": ["input_attestation_drift"],
            }

    monkeypatch.setattr(service, "CabinetBindingStore", DriftedBindingStore)

    result = service.build_chuck_readiness(tmp_path)

    assert result["status"] == "degraded"
    assert result["evidence"]["cabinet_binding"]["state"] == "drifted"
    drift = next(
        item for item in result["warnings"]
        if item["code"] == "input_attestation_drift"
    )
    assert "marry" in drift["summary"]
    assert drift["next_action"]
