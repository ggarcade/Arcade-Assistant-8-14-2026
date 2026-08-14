import ast
import hashlib
import inspect
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


ROUTE = "/api/local/console_wizard/cemu/controller-profile/preview"

PUBLIC_PREVIEW_KEYS = {"status", "parsed", "warnings"}
FORBIDDEN_PREVIEW_KEYS = {
    "chosen_candidate",
    "discovery",
    "environmental_proof",
    "parsed_combined",
    "operator_rules",
    "safety",
    "provenance",
}

PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
  </mappings>
</controllerProfile>
"""

SETTINGS_XML = """<?xml version="1.0" encoding="utf-8"?>
<CemuConfig>
  <input>
    <controller id="0" profile="controllerProfiles/controller0.xml" />
  </input>
</CemuConfig>
"""


def _client(drive_root: Path) -> TestClient:
    os.environ["AA_DRIVE_ROOT"] = str(drive_root)
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["backups", "state"]}
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _read_headers() -> dict[str, str]:
    return {
        "x-scope": "state",
        "x-panel": "console-wizard",
        "x-diagnostic-mode": "false",
        "x-corr-id": "preview-corr-1",
    }


def _post_preview(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload=None,
):
    return client.post(
        ROUTE,
        headers=headers or _read_headers(),
        json=payload if payload is not None else {},
    )


def test_preview_requires_aa_drive_root_even_when_app_state_has_drive_root(
    tmp_path,
    monkeypatch,
):
    monkeypatch.delenv("AA_DRIVE_ROOT", raising=False)
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["backups", "state"]}
    app.include_router(console_wizard.router, prefix="/api")
    client = TestClient(app)

    response = _post_preview(client)

    assert response.status_code == 500
    assert "AA_DRIVE_ROOT environment variable is not set" in response.json()["detail"]


def _profile_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )


def _settings_path(root: Path) -> Path:
    return root / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"


def _write_profile_xml(root: Path) -> Path:
    profile_path = _profile_path(root)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(PROFILE_XML, encoding="utf-8")
    return profile_path


def _write_settings_xml(root: Path) -> Path:
    settings_path = _settings_path(root)
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(SETTINGS_XML, encoding="utf-8")
    return settings_path


def _expected_safety() -> dict[str, object]:
    return {
        "route_gate": "console_wizard_cemu_controller_profile",
        "route_read_only": True,
        "reads_live_config": True,
        "writes_live_config": False,
        "creates_backup": False,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "expands_live_write_domain_ids": False,
    }


def _string_looks_like_absolute_path(value: object) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text:
        return False
    if text.startswith("/") or text.startswith("\\"):
        return True
    return len(text) >= 3 and text[1] == ":" and text[2] in {"\\", "/"}


def _public_string_values(value: object):
    if isinstance(value, str):
        yield value
        return

    if isinstance(value, dict):
        for nested_value in value.values():
            yield from _public_string_values(nested_value)
        return

    if isinstance(value, list):
        for nested_value in value:
            yield from _public_string_values(nested_value)


def test_happy_path_profile_xml_present_returns_preview_ready_and_exact_safety(tmp_path):
    _write_profile_xml(tmp_path)
    client = _client(tmp_path)

    response = _post_preview(client)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["route_status"] == "ok"
    assert body["service_status"] == "preview_ready"
    assert body["correlation_id"] == "preview-corr-1"
    assert body["chosen_candidate_relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    assert body["config_kind"] == "controller_profile_xml"
    assert body["preview"]["status"] == "preview_ready"
    assert body["safety"] == _expected_safety()


def test_happy_path_settings_xml_only_returns_cemu_settings_config_kind(tmp_path):
    _write_settings_xml(tmp_path)
    client = _client(tmp_path)

    response = _post_preview(client)

    assert response.status_code == 200
    body = response.json()
    assert body["service_status"] == "preview_ready"
    assert body["chosen_candidate_relative_path"] == "LaunchBox/Emulators/Cemu/settings.xml"
    assert body["config_kind"] == "cemu_settings"


def test_missing_or_wrong_x_scope_returns_403_before_preview_service(tmp_path):
    missing_scope_headers = _read_headers()
    missing_scope_headers.pop("x-scope")
    wrong_scope_headers = _read_headers()
    wrong_scope_headers["x-scope"] = "backup"

    missing_response = _post_preview(_client(tmp_path), headers=missing_scope_headers)
    wrong_response = _post_preview(_client(tmp_path), headers=wrong_scope_headers)

    assert missing_response.status_code == 403
    assert wrong_response.status_code == 403


def test_x_scope_config_returns_403_because_preview_is_state_read_only(tmp_path):
    headers = _read_headers()
    headers["x-scope"] = "config"

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_missing_or_wrong_x_panel_returns_403_before_preview_service(tmp_path):
    missing_panel_headers = _read_headers()
    missing_panel_headers.pop("x-panel")
    wrong_panel_headers = _read_headers()
    wrong_panel_headers["x-panel"] = "not-the-wizard"

    missing_response = _post_preview(_client(tmp_path), headers=missing_panel_headers)
    wrong_response = _post_preview(_client(tmp_path), headers=wrong_panel_headers)

    assert missing_response.status_code == 403
    assert wrong_response.status_code == 403


def test_both_console_wizard_panel_spellings_are_accepted(tmp_path):
    hyphen_headers = _read_headers()
    hyphen_headers["x-panel"] = "console-wizard"
    underscore_headers = _read_headers()
    underscore_headers["x-panel"] = "console_wizard"

    hyphen_response = _post_preview(_client(tmp_path), headers=hyphen_headers)
    underscore_response = _post_preview(_client(tmp_path), headers=underscore_headers)

    assert hyphen_response.status_code == 200
    assert underscore_response.status_code == 200


def test_missing_x_diagnostic_mode_is_treated_as_regular_chat(tmp_path):
    headers = _read_headers()
    headers.pop("x-diagnostic-mode")

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 200


def test_x_diagnostic_mode_false_is_accepted(tmp_path):
    headers = _read_headers()
    headers["x-diagnostic-mode"] = "false"

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 200


def test_x_diagnostic_mode_true_with_whitespace_is_rejected_before_preview_service(tmp_path):
    headers = _read_headers()
    headers["x-diagnostic-mode"] = " TRUE "

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_missing_x_corr_id_and_no_body_correlation_id_returns_403(tmp_path):
    headers = _read_headers()
    headers.pop("x-corr-id")

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_body_correlation_id_propagates_when_header_is_absent(tmp_path):
    headers = _read_headers()
    headers.pop("x-corr-id")

    response = _post_preview(
        _client(tmp_path),
        headers=headers,
        payload={"correlation_id": "body-preview-corr"},
    )

    assert response.status_code == 200
    assert response.json()["correlation_id"] == "body-preview-corr"


def test_body_additional_candidates_is_rejected_for_preview_route(tmp_path):
    response = _post_preview(
        _client(tmp_path),
        payload={"additional_candidates": ["LaunchBox/Emulators/Cemu/settings.xml"]},
    )

    assert response.status_code == 400


def test_body_running_process_names_is_rejected_for_preview_route(tmp_path):
    response = _post_preview(
        _client(tmp_path),
        payload={"running_process_names": ["Cemu.exe"]},
    )

    assert response.status_code == 400


def test_body_desired_bindings_by_section_is_rejected_for_preview_route(tmp_path):
    response = _post_preview(
        _client(tmp_path),
        payload={"desired_bindings_by_section": {"GCPad1": {}}},
    )

    assert response.status_code == 400


def test_confirmation_apply_restore_and_backup_fields_are_rejected(tmp_path):
    client = _client(tmp_path)

    confirmation_response = _post_preview(client, payload={"confirmation": "apply"})
    apply_response = _post_preview(client, payload={"apply": True})
    restore_response = _post_preview(client, payload={"restore": True})
    backup_response = _post_preview(client, payload={"backup": True})

    assert confirmation_response.status_code == 400
    assert apply_response.status_code == 400
    assert restore_response.status_code == 400
    assert backup_response.status_code == 400


def test_absolute_path_strings_are_rejected_top_level_and_nested(tmp_path):
    client = _client(tmp_path)

    top_level_response = _post_preview(
        client,
        payload={"target_path": "C:\\Arcade\\Cemu\\settings.xml"},
    )
    nested_response = _post_preview(
        client,
        payload={"nested": {"target_path": "/arcade/cemu/settings.xml"}},
    )

    assert top_level_response.status_code == 400
    assert nested_response.status_code == 400


def test_body_correlation_id_non_string_returns_400(tmp_path):
    response = _post_preview(_client(tmp_path), payload={"correlation_id": 123})

    assert response.status_code == 400


def test_body_that_is_not_json_object_returns_400(tmp_path):
    response = _post_preview(_client(tmp_path), payload=["not", "an", "object"])

    assert response.status_code == 400


def test_response_includes_top_level_chosen_candidate_relative_path_and_config_kind(tmp_path):
    _write_profile_xml(tmp_path)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    body = response.json()
    assert body["chosen_candidate_relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    assert body["config_kind"] == "controller_profile_xml"


def test_preview_fingerprint_is_deterministic_across_two_calls_with_same_root(tmp_path):
    _write_profile_xml(tmp_path)
    client = _client(tmp_path)

    first = _post_preview(client).json()
    second = _post_preview(client).json()

    assert first["fingerprints"]["preview_fingerprint"] == (
        second["fingerprints"]["preview_fingerprint"]
    )


def test_current_hash_matches_sha256_of_on_disk_chosen_candidate(tmp_path):
    profile_path = _write_profile_xml(tmp_path)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    expected_hash = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    assert response.json()["fingerprints"]["current_hash"] == expected_hash


def test_proposed_hash_and_diff_hash_are_none_because_preview_has_no_proposal(tmp_path):
    _write_profile_xml(tmp_path)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    fingerprints = response.json()["fingerprints"]
    assert fingerprints["proposed_hash"] is None
    assert fingerprints["diff_hash"] is None


def test_environmental_proof_hash_is_exposed_in_fingerprints(tmp_path):
    _write_profile_xml(tmp_path)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    proof_hash = response.json()["fingerprints"]["environmental_proof_hash"]
    assert isinstance(proof_hash, str)
    assert len(proof_hash) == 64
    int(proof_hash, 16)


def test_response_safety_equals_exact_expected_dict_literal(tmp_path):
    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    assert response.json()["safety"] == _expected_safety()


def test_next_recommended_action_points_to_apply_plan_review(tmp_path):
    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    assert response.json()["next_recommended_action"] == (
        "operator_reviews_preview_before_apply_plan"
    )


def test_runtime_mutation_guard_preview_route_does_not_write_delete_or_create_paths(
    tmp_path,
    monkeypatch,
):
    _write_profile_xml(tmp_path)
    client = _client(tmp_path)

    def forbidden_mutation(*args, **kwargs):
        raise AssertionError("Cemu preview route must remain read-only")

    monkeypatch.setattr(Path, "write_text", forbidden_mutation)
    monkeypatch.setattr(Path, "write_bytes", forbidden_mutation)
    monkeypatch.setattr(Path, "mkdir", forbidden_mutation)
    monkeypatch.setattr(Path, "unlink", forbidden_mutation)
    monkeypatch.setattr(Path, "rmdir", forbidden_mutation)

    response = _post_preview(client)

    assert response.status_code == 200
    assert response.json()["service_status"] == "preview_ready"


def test_ast_source_guard_preview_route_has_no_cemu_write_shell_or_backup_creation_coupling():
    module_source = inspect.getsource(console_wizard)
    tree = ast.parse(module_source)
    imported_modules = set()
    imported_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.add(alias.name)
                imported_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_modules.add(node.module)
            for alias in node.names:
                imported_names.add(alias.asname or alias.name)

    route_source = inspect.getsource(console_wizard.cemu_controller_profile_preview)
    normalized_route_source = route_source.replace(" ", "")

    assert "apply_cemu_controller_profile" not in route_source
    assert "restore_cemu_controller_profile" not in route_source
    assert "create_cemu_controller_config_backup" not in imported_names
    assert "backup_cemu_controller_config" not in imported_names
    assert "subprocess" not in imported_modules
    assert "Popen" not in imported_names
    assert "shell=True" not in normalized_route_source
    assert "_require_cemu_controller_profile_write_route_gate" not in route_source
    assert "list_cemu_controller_config_backups" not in route_source


def test_live_write_domain_ids_remain_retroarch_only_after_preview_route_import():
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_preview_route_public_response_does_not_expose_service_path_carriers(tmp_path):
    _write_profile_xml(tmp_path)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    body = response.json()
    assert body["preview"]["status"] == "preview_ready"
    assert not FORBIDDEN_PREVIEW_KEYS.intersection(body["preview"])
    for public_value in _public_string_values(body):
        assert not _string_looks_like_absolute_path(public_value)


def test_preview_route_public_preview_envelope_is_allowlisted(tmp_path, monkeypatch):
    parsed = {
        "mappings": [
            {
                "name": "ButtonA",
                "value": "button_0",
                "path": "controllerProfile/mappings/button[0]",
            }
        ],
        "path": "controllerProfile",
    }

    def fake_preview(*args, **kwargs):
        return {
            "status": "preview_ready",
            "chosen_candidate": {
                "path": "C:\\Arcade\\Cemu\\controllerProfiles\\controller0.xml",
                "relative_path": "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml",
                "config_kind": "controller_profile_xml",
            },
            "discovery": {
                "candidates": [
                    {
                        "path": "\\\\arcade-share\\Cemu\\controllerProfiles\\controller0.xml",
                        "relative_path": "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml",
                    }
                ]
            },
            "environmental_proof": {
                "proof_hash": "a" * 64,
                "discovery_summary": {
                    "settings_path": "/mnt/arcade/LaunchBox/Emulators/Cemu/settings.xml",
                },
            },
            "parsed_combined": {
                "source_path": "W:\\Arcade\\Cemu\\combined-controller0.xml",
            },
            "operator_rules": {"path": "C:\\Arcade\\rules.json"},
            "safety": {"proof_path": "\\\\arcade-share\\proof.json"},
            "provenance": {"path": "/mnt/arcade/provenance.json"},
            "parsed": parsed,
            "warnings": [],
        }

    monkeypatch.setattr(console_wizard, "preview_cemu_controller_config", fake_preview)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    body = response.json()
    assert set(body["preview"]) == PUBLIC_PREVIEW_KEYS
    assert body["preview"]["status"] == "preview_ready"
    assert body["preview"]["parsed"]["mappings"] == parsed["mappings"]
    assert not FORBIDDEN_PREVIEW_KEYS.intersection(body["preview"])
    for public_value in _public_string_values(body):
        assert not _string_looks_like_absolute_path(public_value)


def test_service_exception_returns_500_with_service_error_envelope_and_same_safety(
    tmp_path,
    monkeypatch,
):
    def raising_preview(*args, **kwargs):
        raise RuntimeError("forced preview failure")

    monkeypatch.setattr(console_wizard, "preview_cemu_controller_config", raising_preview)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["route_status"] == "service_error"
    assert body["service_status"] == "service_error"
    assert body["preview"] == {}
    assert body["fingerprints"] == {
        "preview_fingerprint": None,
        "current_hash": None,
        "target_identity_hash": None,
        "environmental_proof_hash": None,
        "proposed_hash": None,
        "diff_hash": None,
    }
    assert body["safety"] == _expected_safety()
    assert any("RuntimeError" in warning["reason"] for warning in body["warnings"])


def test_empty_drive_root_returns_no_candidate_with_current_hash_none_and_stable_fingerprints(
    tmp_path,
):
    client = _client(tmp_path)

    first_response = _post_preview(client)
    second_response = _post_preview(client)

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    first = first_response.json()
    second = second_response.json()
    assert first["service_status"] == "no_candidate"
    assert first["chosen_candidate_relative_path"] is None
    assert first["config_kind"] is None
    assert first["fingerprints"]["current_hash"] is None
    assert first["fingerprints"]["preview_fingerprint"] == (
        second["fingerprints"]["preview_fingerprint"]
    )


def test_preview_forwards_active_profile_and_returns_verified_binding_contract(
    tmp_path,
    monkeypatch,
):
    _write_profile_xml(tmp_path)
    observed = {}

    def binding(_manager, *, user_profile_id, device_id=None):
        observed["user_profile_id"] = user_profile_id
        observed["device_id"] = device_id
        return {
            "safe_to_apply": True,
            "user_profile_id": user_profile_id,
            "controller_profile_id": "8bitdo_ultimate",
            "controller_profile_name": "8BitDo Ultimate",
            "controller_binding": {
                "connected": True,
                "device_id": "live-controller-1",
                "product": "Xbox 360 Controller",
                "api": "XInput",
                "slot": 1,
            },
            "controller_binding_fingerprint": "binding-fingerprint",
            "mapping_coverage": {
                "complete": True,
                "mapped_count": 24,
                "required_count": 24,
            },
            "game_profile_overrides": [],
            "blockers": [],
        }

    monkeypatch.setattr(console_wizard.ConsoleWizardManager, "cemu_profile_binding", binding)

    response = _post_preview(
        _client(tmp_path),
        payload={
            "user_profile_id": "fergdaddy",
            "device_id": "live-controller-1",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert observed == {
        "user_profile_id": "fergdaddy",
        "device_id": "live-controller-1",
    }
    assert body["safe_to_apply"] is True
    assert body["device_id"] == "live-controller-1"
    assert body["controller_binding"]["slot"] == 1
    assert body["controller_binding_fingerprint"] == "binding-fingerprint"
    assert body["mapping_coverage"] == {
        "complete": True,
        "mapped_count": 24,
        "required_count": 24,
    }


def test_preview_without_explicit_device_remains_read_only_and_not_safe_to_apply(
    tmp_path,
    monkeypatch,
):
    _write_profile_xml(tmp_path)

    def binding(_manager, *, user_profile_id, device_id=None):
        assert user_profile_id == "fergdaddy"
        assert device_id is None
        return {
            "safe_to_apply": True,
            "user_profile_id": user_profile_id,
            "controller_binding": {
                "connected": True,
                "device_id": "implicit-device-must-not-be-trusted",
            },
            "blockers": [],
        }

    monkeypatch.setattr(console_wizard.ConsoleWizardManager, "cemu_profile_binding", binding)

    response = _post_preview(
        _client(tmp_path),
        payload={"user_profile_id": "fergdaddy"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["safe_to_apply"] is False
    assert body["device_id"] is None
    assert any(
        blocker["code"] == "device_selection_required"
        for blocker in body["blockers"]
    )


def test_preview_rejects_invalid_device_id_before_binding_resolution(
    tmp_path,
    monkeypatch,
):
    def forbidden_binding(*args, **kwargs):
        raise AssertionError("Invalid device_id must not reach binding resolution")

    monkeypatch.setattr(
        console_wizard.ConsoleWizardManager,
        "cemu_profile_binding",
        forbidden_binding,
    )

    client = _client(tmp_path)
    for invalid_device_id in ("", "   ", 17, []):
        response = _post_preview(
            client,
            payload={
                "user_profile_id": "fergdaddy",
                "device_id": invalid_device_id,
            },
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "device_id must be a non-empty string."


def test_cemu_running_or_apply_not_ready_warning_is_added_but_preview_still_allowed(
    tmp_path,
    monkeypatch,
):
    def preview_with_apply_not_ready(*args, **kwargs):
        return {
            "status": "preview_ready",
            "chosen_candidate": None,
            "environmental_proof": {
                "proof_hash": "proof-hash",
                "preflight": {"ready_for_future_apply": False},
            },
            "warnings": [],
        }

    monkeypatch.setattr(
        console_wizard,
        "preview_cemu_controller_config",
        preview_with_apply_not_ready,
    )

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    assert any(
        warning["code"] == "cemu_running_warning_preview_still_allowed"
        for warning in response.json()["warnings"]
    )
