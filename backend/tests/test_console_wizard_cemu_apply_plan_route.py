import ast
import hashlib
import inspect
import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.services.cemu_controller_config_apply_plan as cemu_apply_plan
from backend.routers import console_wizard
from backend.services.cemu_controller_config_apply import REQUIRED_CONFIRMATION_PHRASE
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PREVIEW_ROUTE = "/api/local/console_wizard/cemu/controller-profile/preview"
APPLY_PLAN_ROUTE = "/api/local/console_wizard/cemu/controller-profile/apply-plan"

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

PROPOSED_XML = PROFILE_XML.replace("button_0", "button_1")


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
        "x-corr-id": "apply-plan-corr-1",
    }


def _profile_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )


def _metadata_path(root: Path) -> Path:
    return (
        root
        / ".aa"
        / "backups"
        / "cemu"
        / "controller_profile_xml"
        / "20260519"
        / "controller0.xml.bak.metadata.json"
    )


def _write_profile(root: Path, text: str = PROFILE_XML) -> Path:
    profile_path = _profile_path(root)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(text, encoding="utf-8")
    return profile_path


def _write_metadata(
    root: Path,
    *,
    profile_path: Path,
    proof_hash: str = "plan-proof-hash",
    sha256_before: str | None = None,
) -> Path:
    if sha256_before is None:
        sha256_before = hashlib.sha256(profile_path.read_bytes()).hexdigest()

    metadata_path = _metadata_path(root)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(
        json.dumps(
            {
                "backup_schema": "cemu_controller_config_backup_v1",
                "emulator": "cemu",
                "config_kind": "controller_profile_xml",
                "original_path": str(profile_path.resolve()),
                "original_relative_path": profile_path.resolve().relative_to(root).as_posix(),
                "sha256_before": sha256_before,
                "environmental_proof_hash": proof_hash,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return metadata_path


def _proof_with_running_state(
    running_state,
    *,
    proof_hash: str = "plan-proof-hash",
) -> dict:
    return {
        "proof_schema_version": "cemu_environmental_proof.v1",
        "proof_hash_algorithm": "sha256",
        "proof_hash": proof_hash,
        "discovery_summary": {
            "cemu_process": {
                "running": running_state,
                "detection_source": "test",
            },
            "conflict_vectors": [],
        },
        "preflight": {
            "ready_for_future_preview": running_state is False,
            "ready_for_future_apply": running_state is False,
            "blockers": [],
            "warnings": [],
            "notes": [],
        },
        "operator_rules": {
            "future_apply_requires_cemu_exe_dead": True,
            "future_restore_requires_cemu_exe_dead": True,
            "launchbox_or_bigbox_may_remain_open_if_idle": True,
            "no_visible_game_session_is_not_sufficient": True,
        },
    }


def _force_apply_plan_proof(
    monkeypatch,
    *,
    running_state=False,
    proof_hash: str = "plan-proof-hash",
) -> None:
    monkeypatch.setattr(
        cemu_apply_plan,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: _proof_with_running_state(
            running_state,
            proof_hash=proof_hash,
        ),
    )


def _preview_fingerprint(client: TestClient) -> str:
    response = client.post(PREVIEW_ROUTE, headers=_read_headers(), json={})
    assert response.status_code == 200
    return response.json()["fingerprints"]["preview_fingerprint"]


def _apply_plan_payload(root: Path, preview_fingerprint: str) -> dict:
    metadata_relative_path = _metadata_path(root).resolve().relative_to(root).as_posix()
    return {
        "preview_fingerprint": preview_fingerprint,
        "backup_metadata_relative_path": metadata_relative_path,
        "proposed_xml_text": PROPOSED_XML,
    }


def _structured_apply_plan_payload(root: Path, preview_fingerprint: str) -> dict:
    metadata_relative_path = _metadata_path(root).resolve().relative_to(root).as_posix()
    return {
        "preview_fingerprint": preview_fingerprint,
        "backup_metadata_relative_path": metadata_relative_path,
        "intent": {
            "selected_profile_id": "controller0",
            "cemu_controls": {"ButtonA": "button_1"},
        },
    }


def _structured_expected_proposed_hash() -> str:
    rendered = console_wizard.render_canonical_to_cemu_profile_preview(
        PROFILE_XML,
        {"cemu_controls": {"ButtonA": "button_1"}},
        selected_profile_id="controller0",
    )
    return str(rendered["proposed_hash"])


def _write_happy_path_fixture(root: Path) -> tuple[Path, Path]:
    profile_path = _write_profile(root)
    metadata_path = _write_metadata(root, profile_path=profile_path)
    return profile_path, metadata_path


def _expected_safety() -> dict[str, object]:
    return {
        "route_gate": "console_wizard_cemu_controller_profile",
        "route_read_only": True,
        "reads_live_config": True,
        "proposes_changes": True,
        "writes_live_config": False,
        "creates_backup": False,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "live_write_authority": "none",
        "expands_live_write_domain_ids": False,
    }


def _post_apply_plan(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload=None,
):
    return client.post(
        APPLY_PLAN_ROUTE,
        headers=headers or _read_headers(),
        json=payload if payload is not None else {},
    )


def test_happy_path_profile_backup_metadata_and_matching_preview_fingerprint_returns_200(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["route_status"] == "ok"
    assert body["service_status"] == "not_ready"
    assert body["supplied_preview_fingerprint"] == payload["preview_fingerprint"]
    assert body["recomputed_preview_fingerprint"] == payload["preview_fingerprint"]
    assert body["apply_plan"]["target_relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )


def test_x_scope_missing_and_x_scope_config_return_403(tmp_path):
    client = _client(tmp_path)
    missing_headers = _read_headers()
    missing_headers.pop("x-scope")
    config_headers = _read_headers()
    config_headers["x-scope"] = "config"

    missing_response = _post_apply_plan(client, headers=missing_headers)
    config_response = _post_apply_plan(client, headers=config_headers)

    assert missing_response.status_code == 403
    assert config_response.status_code == 403


def test_panel_missing_wrong_and_both_allowed_spellings_are_handled(tmp_path):
    client = _client(tmp_path)
    missing_headers = _read_headers()
    missing_headers.pop("x-panel")
    wrong_headers = _read_headers()
    wrong_headers["x-panel"] = "not-the-wizard"
    hyphen_headers = _read_headers()
    hyphen_headers["x-panel"] = "console-wizard"
    underscore_headers = _read_headers()
    underscore_headers["x-panel"] = "console_wizard"

    assert _post_apply_plan(client, headers=missing_headers).status_code == 403
    assert _post_apply_plan(client, headers=wrong_headers).status_code == 403
    assert _post_apply_plan(client, headers=hyphen_headers).status_code == 400
    assert _post_apply_plan(client, headers=underscore_headers).status_code == 400


def test_diagnostic_mode_missing_false_and_true_with_whitespace_are_handled(tmp_path):
    client = _client(tmp_path)
    missing_headers = _read_headers()
    missing_headers.pop("x-diagnostic-mode")
    false_headers = _read_headers()
    false_headers["x-diagnostic-mode"] = "false"
    true_headers = _read_headers()
    true_headers["x-diagnostic-mode"] = " TRUE "

    assert _post_apply_plan(client, headers=missing_headers).status_code == 400
    assert _post_apply_plan(client, headers=false_headers).status_code == 400
    true_response = _post_apply_plan(client, headers=true_headers)
    assert true_response.status_code == 403
    assert "x-diagnostic-mode" in true_response.json()["detail"]


def test_missing_x_corr_id_without_body_fallback_returns_403_and_body_correlation_id_propagates(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    preview_fingerprint = _preview_fingerprint(client)
    headers = _read_headers()
    headers.pop("x-corr-id")

    missing_response = _post_apply_plan(
        client,
        headers=headers,
        payload=_apply_plan_payload(tmp_path, preview_fingerprint),
    )
    body_payload = _apply_plan_payload(tmp_path, preview_fingerprint)
    body_payload["correlation_id"] = "body-apply-plan-corr"
    body_response = _post_apply_plan(client, headers=headers, payload=body_payload)

    assert missing_response.status_code == 403
    assert body_response.status_code == 200
    assert body_response.json()["correlation_id"] == "body-apply-plan-corr"


def test_structured_intent_mode_is_read_gated_with_x_scope_state(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))
    missing_headers = _read_headers()
    missing_headers.pop("x-scope")
    config_headers = _read_headers()
    config_headers["x-scope"] = "config"

    missing_response = _post_apply_plan(client, headers=missing_headers, payload=payload)
    config_response = _post_apply_plan(client, headers=config_headers, payload=payload)
    ok_response = _post_apply_plan(client, payload=payload)

    assert missing_response.status_code == 403
    assert config_response.status_code == 403
    assert ok_response.status_code == 200
    assert ok_response.json()["input_mode"] == "structured_intent"


def test_structured_intent_mode_uses_regular_chat_mode(tmp_path):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))
    missing_headers = _read_headers()
    missing_headers.pop("x-diagnostic-mode")
    false_headers = _read_headers()
    false_headers["x-diagnostic-mode"] = "false"

    assert _post_apply_plan(client, headers=missing_headers, payload=payload).status_code == 200
    assert _post_apply_plan(client, headers=false_headers, payload=payload).status_code == 200


def test_missing_preview_fingerprint_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
    }

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_non_string_preview_fingerprint_returns_400(tmp_path):
    payload = _apply_plan_payload(tmp_path, "preview")
    payload["preview_fingerprint"] = 123

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_missing_backup_metadata_relative_path_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "proposed_xml_text": PROPOSED_XML,
    }

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_structured_intent_missing_preview_fingerprint_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "intent": {"cemu_controls": {"ButtonA": "button_1"}},
    }

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_structured_intent_missing_backup_metadata_relative_path_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "intent": {"cemu_controls": {"ButtonA": "button_1"}},
    }

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_absolute_backup_metadata_relative_path_rejected_for_drive_root_abs_and_unc(tmp_path):
    client = _client(tmp_path)
    c_drive_payload = _apply_plan_payload(tmp_path, "preview")
    c_drive_payload["backup_metadata_relative_path"] = "C:\\Arcade\\backup.metadata.json"
    abs_payload = _apply_plan_payload(tmp_path, "preview")
    abs_payload["backup_metadata_relative_path"] = "/abs/backup.metadata.json"
    unc_payload = _apply_plan_payload(tmp_path, "preview")
    unc_payload["backup_metadata_relative_path"] = "\\\\server\\share\\backup.metadata.json"

    assert _post_apply_plan(client, payload=c_drive_payload).status_code == 400
    assert _post_apply_plan(client, payload=abs_payload).status_code == 400
    assert _post_apply_plan(client, payload=unc_payload).status_code == 400


def test_backup_metadata_relative_path_outside_cemu_backup_root_returns_400(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))
    payload["backup_metadata_relative_path"] = "state/not-cemu.metadata.json"

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 400


def test_missing_proposed_xml_text_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
    }

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_non_string_proposed_xml_text_returns_400(tmp_path):
    payload = _apply_plan_payload(tmp_path, "preview")
    payload["proposed_xml_text"] = {"xml": PROPOSED_XML}

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_structured_intent_rejects_client_supplied_proposed_xml_text(tmp_path):
    payload = _structured_apply_plan_payload(tmp_path, "preview")
    payload["proposed_xml_text"] = PROPOSED_XML

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_structured_intent_rejects_current_profile_xml_text_and_raw_xml_strings(tmp_path):
    current_payload = _structured_apply_plan_payload(tmp_path, "preview")
    current_payload["current_profile_xml_text"] = PROFILE_XML
    raw_xml_payload = _structured_apply_plan_payload(tmp_path, "preview")
    raw_xml_payload["intent"]["cemu_controls"]["ButtonA"] = "<controllerProfile />"

    assert _post_apply_plan(_client(tmp_path), payload=current_payload).status_code == 400
    assert _post_apply_plan(_client(tmp_path), payload=raw_xml_payload).status_code == 400


def test_proposed_xml_text_exceeding_byte_cap_returns_400(tmp_path, monkeypatch):
    monkeypatch.setattr(console_wizard, "CEMU_PROPOSED_XML_BYTE_CAP", 4)
    payload = _apply_plan_payload(tmp_path, "preview")
    payload["proposed_xml_text"] = "12345"

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_write_authority_and_test_seam_body_fields_are_rejected(tmp_path):
    client = _client(tmp_path)
    rejected_fields = [
        "additional_candidates",
        "running_process_names",
        "operator_consent",
        "confirmation",
        "apply",
        "restore",
        "backup",
        "target_path",
        "desired_bindings_by_section",
        "apply_confirmation_phrase",
    ]

    for field_name in rejected_fields:
        payload = _apply_plan_payload(tmp_path, "preview")
        payload[field_name] = True
        response = _post_apply_plan(client, payload=payload)
        assert response.status_code == 400, field_name


def test_body_containing_absolute_path_like_values_anywhere_returns_400(tmp_path):
    payload = _apply_plan_payload(tmp_path, "preview")
    payload["nested"] = {"target_path": "C:\\Arcade\\Cemu\\controller0.xml"}

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_structured_intent_body_containing_absolute_path_like_values_returns_400(tmp_path):
    payload = _structured_apply_plan_payload(tmp_path, "preview")
    payload["intent"]["cemu_controls"]["ButtonA"] = "C:\\Arcade\\Cemu\\controller0.xml"

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_non_object_body_returns_400(tmp_path):
    response = _post_apply_plan(_client(tmp_path), payload=["not", "an", "object"])

    assert response.status_code == 400


def test_value_equal_to_apply_confirmation_phrase_in_any_field_returns_400(tmp_path):
    payload = _apply_plan_payload(tmp_path, "preview")
    payload["proposed_xml_text"] = "APPLY CEMU CONTROLLER PROFILE"

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_structured_intent_rejects_confirmation_phrases_in_wrong_fields(tmp_path):
    payload = _structured_apply_plan_payload(tmp_path, "preview")
    payload["intent"]["selected_profile_id"] = "APPLY CEMU CONTROLLER PROFILE"

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_preview_fingerprint_mismatch_returns_409_and_does_not_call_plan_service(
    tmp_path,
    monkeypatch,
):
    _write_happy_path_fixture(tmp_path)

    def forbidden_plan_call(*args, **kwargs):
        raise AssertionError("Plan service must not run after preview mismatch")

    monkeypatch.setattr(
        console_wizard,
        "plan_cemu_controller_profile_apply",
        forbidden_plan_call,
    )
    payload = _apply_plan_payload(tmp_path, "stale-preview-fingerprint")

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    assert response.status_code == 409
    body = response.json()
    assert body["success"] is False
    assert body["route_status"] == "preview_fingerprint_mismatch"
    assert body["service_status"] is None
    assert body["apply_plan"] is None
    assert body["proposed_change"] is None
    assert body["fingerprints"] == {
        "preview_fingerprint": None,
        "current_hash": None,
        "target_identity_hash": None,
        "environmental_proof_hash": None,
        "proposed_hash": None,
        "diff_hash": None,
        "apply_plan_hash": None,
    }


def test_structured_intent_preview_mismatch_returns_409_before_rendering_or_planning(
    tmp_path,
    monkeypatch,
):
    _write_happy_path_fixture(tmp_path)

    def forbidden_renderer_call(*args, **kwargs):
        raise AssertionError("Renderer must not run after preview mismatch")

    def forbidden_plan_call(*args, **kwargs):
        raise AssertionError("Plan service must not run after preview mismatch")

    monkeypatch.setattr(
        console_wizard,
        "render_canonical_to_cemu_profile_preview",
        forbidden_renderer_call,
    )
    monkeypatch.setattr(
        console_wizard,
        "plan_cemu_controller_profile_apply",
        forbidden_plan_call,
    )

    response = _post_apply_plan(
        _client(tmp_path),
        payload=_structured_apply_plan_payload(tmp_path, "stale-preview-fingerprint"),
    )

    assert response.status_code == 409
    assert response.json()["route_status"] == "preview_fingerprint_mismatch"


def test_structured_intent_regenerates_proposed_xml_server_side_via_renderer(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))
    captured = {}
    original_renderer = console_wizard.render_canonical_to_cemu_profile_preview

    def recording_renderer(current_profile_xml_text, mapping_intent, **kwargs):
        captured["current_profile_xml_text"] = current_profile_xml_text
        captured["mapping_intent"] = mapping_intent
        captured["selected_profile_id"] = kwargs.get("selected_profile_id")
        return original_renderer(current_profile_xml_text, mapping_intent, **kwargs)

    monkeypatch.setattr(
        console_wizard,
        "render_canonical_to_cemu_profile_preview",
        recording_renderer,
    )

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    assert "proposed_xml_text" not in payload
    assert captured["current_profile_xml_text"] == PROFILE_XML
    assert captured["mapping_intent"] == {"cemu_controls": {"ButtonA": "button_1"}}
    assert captured["selected_profile_id"] == "controller0"


def test_structured_intent_calls_plan_service_with_backend_generated_xml(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))
    captured = {}
    original_plan = console_wizard.plan_cemu_controller_profile_apply

    def recording_plan(*args, **kwargs):
        captured["proposed_xml_text"] = kwargs.get("proposed_xml_text")
        return original_plan(*args, **kwargs)

    monkeypatch.setattr(console_wizard, "plan_cemu_controller_profile_apply", recording_plan)

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    assert "button_1" in captured["proposed_xml_text"]
    assert response.json()["fingerprints"]["proposed_hash"] == hashlib.sha256(
        captured["proposed_xml_text"].encode("utf-8")
    ).hexdigest()
    assert "button_1" in response.json()["proposed_change"]["unified_diff"]


def test_structured_intent_accepts_matching_expected_proposed_hash(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))
    payload["expected_proposed_hash"] = _structured_expected_proposed_hash()

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    assert response.json()["proposed_hash"] == payload["expected_proposed_hash"]


def test_structured_intent_rejects_expected_proposed_hash_mismatch_before_planning(
    tmp_path,
    monkeypatch,
):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))
    payload["expected_proposed_hash"] = "0" * 64

    def forbidden_plan_call(*args, **kwargs):
        raise AssertionError("Plan service must not run after proposed hash mismatch")

    monkeypatch.setattr(
        console_wizard,
        "plan_cemu_controller_profile_apply",
        forbidden_plan_call,
    )

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 409
    assert response.json()["route_status"] == "expected_proposed_hash_mismatch"


def test_structured_intent_response_uses_no_live_write_authority_and_relative_paths(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    body = response.json()
    assert response.status_code == 200
    assert body["safety"]["live_write_authority"] == "none"
    assert body["safety"]["frontend_xml_allowed"] is False
    assert body["provenance"]["source"] == "backend_generated"
    assert body["backup_metadata_relative_path"] == payload["backup_metadata_relative_path"]
    assert str(tmp_path.resolve()) not in json.dumps(body, sort_keys=True)
    assert body["apply_plan"]["target_relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    assert body["apply_plan"]["target_path"] is None
    assert body["apply_plan"]["backup_metadata"]["original_path"] is None
    assert (
        body["apply_authority"]["required_confirmation_phrase_for_future_apply"]
        is None
    )
    assert "APPLY CEMU CONTROLLER PROFILE" not in json.dumps(body, sort_keys=True)


def test_structured_intent_does_not_call_apply_backup_restore_helpers(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))

    def forbidden_write_helper(*args, **kwargs):
        raise AssertionError("Structured apply-plan must not call write helpers")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_write_helper)
    monkeypatch.setattr(console_wizard, "restore_cemu_controller_profile", forbidden_write_helper)
    monkeypatch.setattr(console_wizard, "cemu_controller_config_backup_only", forbidden_write_helper)
    monkeypatch.setattr(console_wizard, "list_cemu_controller_config_backups", forbidden_write_helper)

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200


def test_structured_intent_route_does_not_write_live_cemu_files(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _structured_apply_plan_payload(tmp_path, _preview_fingerprint(client))

    def forbidden_mutation(*args, **kwargs):
        raise AssertionError("Structured apply-plan route must remain read-only")

    monkeypatch.setattr(Path, "write_text", forbidden_mutation)
    monkeypatch.setattr(Path, "write_bytes", forbidden_mutation)
    monkeypatch.setattr(Path, "mkdir", forbidden_mutation)
    monkeypatch.setattr(Path, "unlink", forbidden_mutation)
    monkeypatch.setattr(Path, "rmdir", forbidden_mutation)

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200


def test_response_contains_apply_plan_diff_all_fingerprints_and_apply_authority(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["apply_plan"], dict)
    assert isinstance(body["proposed_change"]["unified_diff"], str)
    assert list(body["fingerprints"]) == [
        "preview_fingerprint",
        "current_hash",
        "target_identity_hash",
        "environmental_proof_hash",
        "proposed_hash",
        "diff_hash",
        "apply_plan_hash",
    ]
    assert body["apply_authority"]["required_confirmation_phrase_for_future_apply"] == (
        "APPLY CEMU CONTROLLER PROFILE"
    )


def test_proposed_hash_equals_sha256_of_body_proposed_xml_text(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    expected_hash = hashlib.sha256(PROPOSED_XML.encode("utf-8")).hexdigest()
    assert response.json()["fingerprints"]["proposed_hash"] == expected_hash


def test_proposed_hash_equals_apply_plan_proposed_sha256(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    body = response.json()
    assert body["fingerprints"]["proposed_hash"] == body["apply_plan"]["proposed_sha256"]


def test_diff_hash_equals_sha256_of_unified_diff(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    unified_diff = response.json()["proposed_change"]["unified_diff"]
    assert response.json()["fingerprints"]["diff_hash"] == (
        hashlib.sha256(unified_diff.encode("utf-8")).hexdigest()
    )


def test_environmental_proof_hash_equals_apply_plan_environmental_proof_hash(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch, proof_hash="fresh-plan-proof")
    profile_path = _write_profile(tmp_path)
    _write_metadata(tmp_path, profile_path=profile_path, proof_hash="fresh-plan-proof")
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    body = response.json()
    assert body["fingerprints"]["environmental_proof_hash"] == (
        body["apply_plan"]["environmental_proof"]["proof_hash"]
    )


def test_apply_plan_hash_is_deterministic_across_two_identical_calls(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    first = _post_apply_plan(client, payload=payload).json()
    second = _post_apply_plan(client, payload=payload).json()

    assert first["fingerprints"]["apply_plan_hash"] == (
        second["fingerprints"]["apply_plan_hash"]
    )


def test_apply_plan_ready_to_apply_is_false_on_successful_i3_calls(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    assert response.json()["apply_plan"]["ready_to_apply"] is False


def test_synthetic_readiness_is_true_only_when_operator_consent_is_the_only_blocker(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch, proof_hash="plan-proof-hash")
    profile_path = _write_profile(tmp_path)
    _write_metadata(tmp_path, profile_path=profile_path, proof_hash="plan-proof-hash")
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))
    only_consent_response = _post_apply_plan(client, payload=payload)

    _write_metadata(tmp_path, profile_path=profile_path, proof_hash="old-proof-hash")
    stale_proof_response = _post_apply_plan(client, payload=payload)

    assert only_consent_response.json()["apply_plan"][
        "ready_to_apply_without_consent_synthetic"
    ] is True
    assert stale_proof_response.json()["apply_plan"][
        "ready_to_apply_without_consent_synthetic"
    ] is False


def test_safety_dict_equals_expected_literal_with_proposes_changes_true(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    assert response.json()["safety"] == _expected_safety()


def test_next_recommended_action_is_operator_reviews_apply_plan_before_apply(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    assert response.json()["next_recommended_action"] == (
        "operator_reviews_apply_plan_before_apply"
    )


def test_unified_diff_has_plain_text_headers_when_target_file_exists(tmp_path, monkeypatch):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    unified_diff = response.json()["proposed_change"]["unified_diff"]
    assert unified_diff.startswith(
        "--- a/LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml\n"
    )
    assert "+++ b/LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml" in unified_diff


def test_missing_target_file_returns_null_diff_warning_and_null_diff_hash(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    preview_profile_path = _write_profile(tmp_path)
    missing_profile_path = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller1.xml"
    )
    _write_metadata(
        tmp_path,
        profile_path=missing_profile_path,
        sha256_before="missing-target-placeholder",
    )
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    body = response.json()
    assert preview_profile_path.exists()
    assert body["proposed_change"]["unified_diff"] is None
    assert body["proposed_change"]["unified_diff_lines"] == 0
    assert body["fingerprints"]["diff_hash"] is None
    assert any(warning["code"] == "target_file_missing_for_diff" for warning in body["warnings"])


def test_runtime_mutation_guard_route_does_not_write_delete_or_create_paths(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    def forbidden_mutation(*args, **kwargs):
        raise AssertionError("Cemu apply-plan route must remain read-only")

    monkeypatch.setattr(Path, "write_text", forbidden_mutation)
    monkeypatch.setattr(Path, "write_bytes", forbidden_mutation)
    monkeypatch.setattr(Path, "mkdir", forbidden_mutation)
    monkeypatch.setattr(Path, "unlink", forbidden_mutation)
    monkeypatch.setattr(Path, "rmdir", forbidden_mutation)

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200


def test_ast_source_guard_route_has_no_write_restore_backup_shell_or_write_gate_coupling():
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

    route_source = inspect.getsource(console_wizard.cemu_controller_profile_apply_plan)
    normalized_route_source = route_source.replace(" ", "")

    assert "apply_cemu_controller_profile" not in route_source
    assert "restore_cemu_controller_profile" not in route_source
    assert "create_cemu_controller_config_backup" not in imported_names
    assert "backup_cemu_controller_config" not in imported_names
    assert "backend.services.cemu_controller_config_apply" not in route_source
    assert "backend.services.cemu_controller_config_restore" not in route_source
    assert "subprocess" not in imported_modules
    assert "Popen" not in imported_names
    assert "shell=True" not in normalized_route_source
    assert "_require_cemu_controller_profile_write_route_gate" not in route_source
    assert "list_cemu_controller_config_backups" not in route_source


def test_live_write_domain_ids_remain_retroarch_only_after_route_module_import():
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_top_level_route_fields_do_not_expose_drive_absolute_path_strings(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    body = response.json()
    root_text = str(tmp_path.resolve())
    for key, value in body.items():
        if key == "apply_plan":
            continue
        if isinstance(value, str):
            assert not value.startswith(root_text)
    assert body["apply_plan"]["target_path"].startswith(root_text)


def test_router_confirmation_phrase_literal_matches_write_service_constant():
    assert console_wizard.CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE == (
        REQUIRED_CONFIRMATION_PHRASE
    )


def test_service_exception_returns_500_service_error_envelope_with_null_fingerprints(
    tmp_path,
    monkeypatch,
):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    def raising_plan(*args, **kwargs):
        raise RuntimeError("forced apply-plan failure")

    monkeypatch.setattr(console_wizard, "plan_cemu_controller_profile_apply", raising_plan)

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["route_status"] == "service_error"
    assert body["service_status"] == "service_error"
    assert body["apply_plan"] is None
    assert body["proposed_change"] is None
    assert body["fingerprints"] == {
        "preview_fingerprint": None,
        "current_hash": None,
        "target_identity_hash": None,
        "environmental_proof_hash": None,
        "proposed_hash": None,
        "diff_hash": None,
        "apply_plan_hash": None,
    }
    assert body["safety"] == _expected_safety()


def test_cemu_running_warning_is_added_and_plan_cemu_process_dead_blocker_remains_visible(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch, running_state=True, proof_hash="running-proof")
    profile_path = _write_profile(tmp_path)
    _write_metadata(tmp_path, profile_path=profile_path, proof_hash="running-proof")

    def preview_with_apply_not_ready(*args, **kwargs):
        return {
            "status": "preview_ready",
            "chosen_candidate": {
                "path": str(profile_path.resolve()),
                "relative_path": profile_path.resolve().relative_to(tmp_path).as_posix(),
                "config_kind": "controller_profile_xml",
            },
            "environmental_proof": {
                "proof_hash": "preview-proof",
                "preflight": {"ready_for_future_apply": False},
            },
            "warnings": [],
        }

    monkeypatch.setattr(
        console_wizard,
        "preview_cemu_controller_config",
        preview_with_apply_not_ready,
    )
    preview = preview_with_apply_not_ready(tmp_path)
    preview_fingerprints = console_wizard._cemu_controller_profile_preview_fingerprints(
        tmp_path,
        preview,
    )
    payload = _apply_plan_payload(tmp_path, preview_fingerprints["preview_fingerprint"])

    response = _post_apply_plan(_client(tmp_path), payload=payload)

    body = response.json()
    assert response.status_code == 200
    assert any(
        warning["code"] == "cemu_running_warning_apply_plan_still_allowed"
        for warning in body["warnings"]
    )
    assert any(blocker["id"] == "cemu_process_dead" for blocker in body["apply_plan"]["blockers"])


def test_plan_side_env_proof_unchanged_blocker_is_surfaced_verbatim(
    tmp_path,
    monkeypatch,
):
    _force_apply_plan_proof(monkeypatch, proof_hash="fresh-proof")
    profile_path = _write_profile(tmp_path)
    _write_metadata(tmp_path, profile_path=profile_path, proof_hash="old-proof")
    client = _client(tmp_path)
    payload = _apply_plan_payload(tmp_path, _preview_fingerprint(client))

    response = _post_apply_plan(client, payload=payload)

    assert response.status_code == 200
    assert any(blocker["id"] == "env_proof_unchanged" for blocker in response.json()["apply_plan"]["blockers"])
