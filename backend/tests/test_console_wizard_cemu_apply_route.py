import hashlib
import inspect
import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.services.cemu_controller_config_apply as cemu_apply
import backend.services.cemu_controller_config_apply_plan as cemu_apply_plan
import backend.services.cemu_controller_config_backup as cemu_backup
import backend.services.cemu_controller_config_preview as cemu_preview
from backend.routers import console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PREVIEW_ROUTE = "/api/local/console_wizard/cemu/controller-profile/preview"
PROPOSED_CONFIG_ROUTE = "/api/local/console_wizard/cemu/controller-profile/proposed-config"
APPLY_PLAN_ROUTE = "/api/local/console_wizard/cemu/controller-profile/apply-plan"
BACKUP_CREATE_ROUTE = "/api/local/console_wizard/cemu/controller-profile/backups/create"
APPLY_ROUTE = "/api/local/console_wizard/cemu/controller-profile/apply"

LIVE_TARGET_RELATIVE = "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
APPLY_PHRASE = "APPLY CEMU CONTROLLER PROFILE"
BACKUP_PHRASE = "BACKUP CEMU CONTROLLER PROFILE"
NEXT_ACTION = "operator_verifies_applied_profile_and_keeps_backup_reference_for_restore"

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

RAW_XML_CARRIER_KEYS = {
    "current_profile_xml_text",
    "generated_proposed_xml",
    "generated_proposed_xml_text",
    "proposed_controller_profile_xml",
    "proposed_profile_xml",
    "proposed_xml",
    "proposed_xml_text",
    "raw_xml",
    "raw_xml_text",
    "xml_text",
}


def _client(drive_root: Path) -> TestClient:
    os.environ["AA_DRIVE_ROOT"] = str(drive_root)
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["backups", "state"]}
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _state_headers() -> dict[str, str]:
    return {
        "x-scope": "state",
        "x-panel": "console-wizard",
        "x-diagnostic-mode": "false",
        "x-corr-id": "apply-plan-corr-1",
    }


def _config_headers() -> dict[str, str]:
    return {
        "x-scope": "config",
        "x-panel": "console-wizard",
        "x-diagnostic-mode": "false",
        "x-device-id": "arcade-cabinet-1",
        "x-corr-id": "apply-corr-1",
    }


def _profile_path(root: Path) -> Path:
    return root / LIVE_TARGET_RELATIVE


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


def _proof_with_running_state(running_state=False, proof_hash="apply-proof-hash") -> dict:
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


def _force_all_cemu_proofs(
    monkeypatch,
    *,
    running_state=False,
    proof_hash="apply-proof-hash",
) -> None:
    proof = _proof_with_running_state(running_state, proof_hash)
    monkeypatch.setattr(
        cemu_preview,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )
    monkeypatch.setattr(
        cemu_apply_plan,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )
    monkeypatch.setattr(
        cemu_apply,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )
    monkeypatch.setattr(
        cemu_backup,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )


def _write_metadata(
    root: Path,
    *,
    profile_path: Path,
    proof_hash="apply-proof-hash",
    sha256_before: str | None = None,
) -> Path:
    if sha256_before is None:
        sha256_before = hashlib.sha256(profile_path.read_bytes()).hexdigest()

    metadata_path = _metadata_path(root)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "backup_schema": "cemu_controller_config_backup_v1",
        "emulator": "cemu",
        "config_kind": "controller_profile_xml",
        "original_path": str(profile_path.resolve()),
        "original_relative_path": profile_path.resolve().relative_to(root).as_posix(),
        "sha256_before": sha256_before,
        "environmental_proof_hash": proof_hash,
    }
    metadata_path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return metadata_path


def _write_happy_path_fixture(root: Path) -> tuple[Path, Path]:
    profile_path = _write_profile(root)
    metadata_path = _write_metadata(root, profile_path=profile_path)
    return profile_path, metadata_path


def _metadata_relative_path(root: Path, metadata_path: Path) -> str:
    return metadata_path.resolve().relative_to(root).as_posix()


def _preview_fingerprints(client: TestClient) -> dict:
    response = client.post(PREVIEW_ROUTE, headers=_state_headers(), json={})
    assert response.status_code == 200
    return response.json()["fingerprints"]


def _apply_plan_fingerprints(
    client: TestClient,
    *,
    preview_fingerprint: str,
    metadata_relative_path: str,
    proposed_xml_text: str = PROPOSED_XML,
) -> dict:
    response = client.post(
        APPLY_PLAN_ROUTE,
        headers=_state_headers(),
        json={
            "preview_fingerprint": preview_fingerprint,
            "backup_metadata_relative_path": metadata_relative_path,
            "proposed_xml_text": proposed_xml_text,
        },
    )
    assert response.status_code == 200
    return response.json()["fingerprints"]


def _structured_intent() -> dict:
    return {
        "selected_profile_id": "controller0",
        "cemu_controls": {"ButtonA": "button_1"},
    }


def _profile_scoped_intent(*, device_id: str | None = "live-controller-1") -> dict:
    intent = {
        "user_profile_id": "fergdaddy",
        "controller_binding_fingerprint": "binding-fingerprint",
    }
    if device_id is not None:
        intent["device_id"] = device_id
    return intent


def _structured_renderer_result() -> dict:
    return console_wizard.render_canonical_to_cemu_profile_preview(
        PROFILE_XML,
        {"cemu_controls": {"ButtonA": "button_1"}},
        selected_profile_id="controller0",
    )


def _structured_expected_proposed_hash() -> str:
    return str(_structured_renderer_result()["proposed_hash"])


def _apply_plan_fingerprints_from_structured_intent(
    client: TestClient,
    *,
    preview_fingerprint: str,
    metadata_relative_path: str,
    expected_proposed_hash: str | None = None,
) -> dict:
    response = client.post(
        APPLY_PLAN_ROUTE,
        headers=_state_headers(),
        json={
            "preview_fingerprint": preview_fingerprint,
            "backup_metadata_relative_path": metadata_relative_path,
            "intent": _structured_intent(),
            "expected_proposed_hash": (
                expected_proposed_hash or _structured_expected_proposed_hash()
            ),
        },
    )
    assert response.status_code == 200
    return response.json()["fingerprints"]


def _valid_apply_payload(
    root: Path,
    client: TestClient,
    *,
    proposed_xml_text: str = PROPOSED_XML,
    metadata_path: Path | None = None,
) -> dict:
    if metadata_path is None:
        metadata_path = _metadata_path(root)
    preview_fingerprints = _preview_fingerprints(client)
    metadata_relative_path = _metadata_relative_path(root, metadata_path)
    apply_plan_fingerprints = _apply_plan_fingerprints(
        client,
        preview_fingerprint=preview_fingerprints["preview_fingerprint"],
        metadata_relative_path=metadata_relative_path,
        proposed_xml_text=proposed_xml_text,
    )
    return {
        "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "apply_plan_hash": apply_plan_fingerprints["apply_plan_hash"],
        "backup_metadata_relative_path": metadata_relative_path,
        "proposed_xml_text": proposed_xml_text,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }


def _valid_structured_apply_payload(
    root: Path,
    client: TestClient,
    *,
    metadata_path: Path | None = None,
    expected_proposed_hash: str | None = None,
) -> dict:
    if metadata_path is None:
        metadata_path = _metadata_path(root)
    preview_fingerprints = _preview_fingerprints(client)
    metadata_relative_path = _metadata_relative_path(root, metadata_path)
    proposed_hash = expected_proposed_hash or _structured_expected_proposed_hash()
    apply_plan_fingerprints = _apply_plan_fingerprints_from_structured_intent(
        client,
        preview_fingerprint=preview_fingerprints["preview_fingerprint"],
        metadata_relative_path=metadata_relative_path,
        expected_proposed_hash=proposed_hash,
    )
    return {
        "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "apply_plan_hash": apply_plan_fingerprints["apply_plan_hash"],
        "backup_metadata_relative_path": metadata_relative_path,
        "intent": _structured_intent(),
        "expected_proposed_hash": proposed_hash,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }


def _minimal_structured_apply_payload() -> dict:
    return {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "intent": _structured_intent(),
        "expected_proposed_hash": _structured_expected_proposed_hash(),
        "operator_confirmation_phrase": APPLY_PHRASE,
    }


def _assert_no_raw_xml_carrier_keys(value: object) -> None:
    if isinstance(value, dict):
        forbidden_keys = RAW_XML_CARRIER_KEYS.intersection(value)
        assert forbidden_keys == set()
        for nested_value in value.values():
            _assert_no_raw_xml_carrier_keys(nested_value)
        return

    if isinstance(value, list):
        for nested_value in value:
            _assert_no_raw_xml_carrier_keys(nested_value)


def _post_apply(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload=None,
):
    return client.post(
        APPLY_ROUTE,
        headers=headers or _config_headers(),
        json=payload if payload is not None else {},
    )


def _expected_safety() -> dict[str, object]:
    return {
        "route_gate": "console_wizard_cemu_controller_profile",
        "route_write": True,
        "route_read_only": False,
        "reads_live_config": True,
        "writes_live_config": True,
        "creates_backup": False,
        "consumes_backup_metadata": True,
        "creates_temp_file": True,
        "atomic_replace": True,
        "applies_changes": True,
        "restores_backup": False,
        "appends_log": True,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_device_id": True,
        "requires_confirmation_phrase": True,
        "expands_live_write_domain_ids": False,
    }


def _fake_apply_result(status: str, *, sha256_before="before", sha256_after="after") -> dict:
    return {
        "status": status,
        "target_relative_path": LIVE_TARGET_RELATIVE,
        "backup_metadata_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/controller0.xml.bak.metadata.json"
        ),
        "sha256_before": sha256_before,
        "sha256_after": sha256_after,
        "proposed_sha256": sha256_after,
        "audit_log_relative_path": ".aa/audit/cemu/apply_log.jsonl",
        "temp_path_relative": (
            f"{LIVE_TARGET_RELATIVE}.tmp.20260519T120000000000Z"
        ),
        "warnings": [
            {
                "source": "service",
                "code": status,
                "reason": f"service returned {status}",
            }
        ],
    }


def _response_with_fake_apply_status(tmp_path, monkeypatch, status: str):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result(status),
    )
    return _post_apply(client, payload=payload)


def _audit_log_path(root: Path) -> Path:
    return root / ".aa" / "audit" / "cemu" / "apply_log.jsonl"


def test_x_scope_missing_returns_403(tmp_path):
    headers = _config_headers()
    headers.pop("x-scope")

    response = _post_apply(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_scope_state_rejected_returns_403(tmp_path):
    headers = _config_headers()
    headers["x-scope"] = "state"

    response = _post_apply(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_missing_and_wrong_x_panel_return_403(tmp_path):
    missing_headers = _config_headers()
    missing_headers.pop("x-panel")
    wrong_headers = _config_headers()
    wrong_headers["x-panel"] = "not-the-wizard"

    assert _post_apply(_client(tmp_path), headers=missing_headers).status_code == 403
    assert _post_apply(_client(tmp_path), headers=wrong_headers).status_code == 403


def test_both_panel_spellings_are_accepted(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result("applied"),
    )
    hyphen_headers = _config_headers()
    hyphen_headers["x-panel"] = "console-wizard"
    underscore_headers = _config_headers()
    underscore_headers["x-panel"] = "console_wizard"

    assert _post_apply(client, headers=hyphen_headers, payload=payload).status_code == 200
    assert _post_apply(client, headers=underscore_headers, payload=payload).status_code == 200


def test_diagnostic_mode_missing_and_false_are_regular_chat(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result("applied"),
    )
    missing_headers = _config_headers()
    missing_headers.pop("x-diagnostic-mode")
    false_headers = _config_headers()
    false_headers["x-diagnostic-mode"] = "false"

    assert _post_apply(client, headers=missing_headers, payload=payload).status_code == 200
    assert _post_apply(client, headers=false_headers, payload=payload).status_code == 200


def test_diagnostic_mode_true_with_whitespace_is_rejected(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result("applied"),
    )
    headers = _config_headers()
    headers["x-diagnostic-mode"] = " TRUE "

    response = _post_apply(client, headers=headers, payload=payload)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_x_device_id_missing_and_empty_return_403(tmp_path):
    missing_headers = _config_headers()
    missing_headers.pop("x-device-id")
    empty_headers = _config_headers()
    empty_headers["x-device-id"] = "   "

    assert _post_apply(_client(tmp_path), headers=missing_headers).status_code == 403
    assert _post_apply(_client(tmp_path), headers=empty_headers).status_code == 403


def test_x_device_id_non_empty_is_accepted(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result("applied"),
    )
    headers = _config_headers()
    headers["x-device-id"] = "cabinet-two"

    response = _post_apply(client, headers=headers, payload=payload)

    assert response.status_code == 200


def test_missing_corr_id_without_body_fallback_returns_403(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    headers = _config_headers()
    headers.pop("x-corr-id")

    response = _post_apply(client, headers=headers, payload=payload)

    assert response.status_code == 403


def test_body_correlation_id_fallback_works(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    payload["correlation_id"] = "body-apply-corr"
    headers = _config_headers()
    headers.pop("x-corr-id")
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result("applied"),
    )

    response = _post_apply(client, headers=headers, payload=payload)

    assert response.status_code == 200
    assert response.json()["correlation_id"] == "body-apply-corr"


def test_missing_each_required_field_returns_400(tmp_path):
    base_payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    for field_name in base_payload:
        payload = dict(base_payload)
        payload.pop(field_name)
        response = _post_apply(_client(tmp_path), payload=payload)
        assert response.status_code == 400, field_name


def test_non_string_each_required_field_returns_400(tmp_path):
    base_payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    for field_name in base_payload:
        payload = dict(base_payload)
        payload[field_name] = 123
        response = _post_apply(_client(tmp_path), payload=payload)
        assert response.status_code == 400, field_name


def test_unknown_field_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
        "running_process_names": ["Cemu.exe"],
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_absolute_path_anywhere_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
        "target_path": "C:\\Arcade\\controller0.xml",
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_dot_traversal_backup_metadata_path_returns_400(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    payload["backup_metadata_relative_path"] = ".aa/backups/cemu/../evil.metadata.json"

    response = _post_apply(client, payload=payload)

    assert response.status_code == 400


def test_metadata_path_not_under_cemu_backup_root_returns_400(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    payload["backup_metadata_relative_path"] = ".aa/backups/not-cemu/a.metadata.json"

    response = _post_apply(client, payload=payload)

    assert response.status_code == 400


def test_metadata_path_not_metadata_json_returns_400(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    payload["backup_metadata_relative_path"] = ".aa/backups/cemu/a.json"

    response = _post_apply(client, payload=payload)

    assert response.status_code == 400


def test_oversized_proposed_xml_text_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": "x" * (console_wizard.CEMU_PROPOSED_XML_BYTE_CAP + 1),
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_apply_phrase_in_non_phrase_field_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": APPLY_PHRASE,
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_wrong_phrase_returns_403_and_apply_service_not_called(tmp_path, monkeypatch):
    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run for wrong phrase")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)
    payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": "WRONG",
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 403
    assert response.json()["route_status"] == "operator_confirmation_phrase_mismatch"


def test_missing_phrase_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_empty_phrase_returns_403(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": "",
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 403


def test_operator_phrase_is_absent_from_response(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)
    monkeypatch.setattr(
        console_wizard,
        "apply_cemu_controller_profile",
        lambda *args, **kwargs: _fake_apply_result("applied"),
    )

    response = _post_apply(client, payload=payload)

    assert response.status_code == 200
    assert APPLY_PHRASE not in json.dumps(response.json())


def test_structured_intent_happy_path_regenerates_xml_server_side_and_reaches_apply(
    tmp_path,
    monkeypatch,
):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_structured_apply_payload(tmp_path, client)
    expected_proposed_xml = _structured_renderer_result()["proposed_xml_text"]
    captured = {}

    def recording_apply(*args, **kwargs):
        captured["proposed_xml_text"] = kwargs.get("proposed_xml_text")
        return _fake_apply_result(
            "applied",
            sha256_after=hashlib.sha256(
                str(captured["proposed_xml_text"]).encode("utf-8")
            ).hexdigest(),
        )

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", recording_apply)

    response = _post_apply(client, payload=payload)

    body = response.json()
    assert response.status_code == 200
    assert body["route_status"] == "applied"
    assert "proposed_xml_text" not in payload
    assert captured["proposed_xml_text"] == expected_proposed_xml
    assert body["fingerprints"]["proposed_hash"] == payload["expected_proposed_hash"]
    _assert_no_raw_xml_carrier_keys(body)


def test_structured_intent_rejects_client_supplied_proposed_xml_text():
    payload = _minimal_structured_apply_payload()
    payload["proposed_xml_text"] = PROPOSED_XML

    response = _post_apply(_client(Path("unused")), payload=payload)

    assert response.status_code == 400


def test_structured_intent_rejects_current_profile_xml_text():
    payload = _minimal_structured_apply_payload()
    payload["current_profile_xml_text"] = PROFILE_XML

    response = _post_apply(_client(Path("unused")), payload=payload)

    assert response.status_code == 400


def test_structured_intent_rejects_alternate_raw_xml_carrier_key():
    payload = _minimal_structured_apply_payload()
    payload["intent"]["canonical_mapping"] = {"raw_xml": PROFILE_XML}

    response = _post_apply(_client(Path("unused")), payload=payload)

    assert response.status_code == 400


def test_structured_intent_rejects_raw_xml_looking_strings():
    payload = _minimal_structured_apply_payload()
    payload["intent"]["cemu_controls"]["ButtonB"] = "<controllerProfile />"

    response = _post_apply(_client(Path("unused")), payload=payload)

    assert response.status_code == 400


def test_structured_intent_expected_proposed_hash_mismatch_blocks_before_plan_or_apply(
    tmp_path,
    monkeypatch,
):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    preview_fingerprints = _preview_fingerprints(client)
    payload = {
        "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "apply_plan_hash": "not-used-before-expected-hash-check",
        "backup_metadata_relative_path": _metadata_relative_path(
            tmp_path,
            _metadata_path(tmp_path),
        ),
        "intent": _structured_intent(),
        "expected_proposed_hash": "0" * 64,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    def forbidden_plan(*args, **kwargs):
        raise AssertionError("Plan service must not run after proposed hash mismatch")

    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run after proposed hash mismatch")

    monkeypatch.setattr(console_wizard, "plan_cemu_controller_profile_apply", forbidden_plan)
    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)

    response = _post_apply(client, payload=payload)

    body = response.json()
    assert response.status_code == 409
    assert body["route_status"] == "expected_proposed_hash_mismatch"
    assert body["fingerprints"]["proposed_hash"] != payload["expected_proposed_hash"]
    _assert_no_raw_xml_carrier_keys(body)


def test_structured_intent_stale_apply_plan_hash_blocks_before_apply(
    tmp_path,
    monkeypatch,
):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_structured_apply_payload(tmp_path, client)
    payload["apply_plan_hash"] = "stale-plan"

    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run after apply-plan mismatch")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)

    response = _post_apply(client, payload=payload)

    body = response.json()
    assert response.status_code == 409
    assert body["route_status"] == "apply_plan_hash_mismatch"
    _assert_no_raw_xml_carrier_keys(body)


def test_structured_intent_cemu_running_blocks_before_apply(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch, running_state=True)
    profile_path, _ = _write_happy_path_fixture(tmp_path)
    before = profile_path.read_text(encoding="utf-8")
    client = _client(tmp_path)
    payload = _valid_structured_apply_payload(tmp_path, client)

    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run while Cemu is running")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)

    response = _post_apply(client, payload=payload)

    body = response.json()
    assert response.status_code == 409
    assert body["route_status"] == "cemu_running_apply_refused"
    assert profile_path.read_text(encoding="utf-8") == before
    _assert_no_raw_xml_carrier_keys(body)


def test_stale_preview_fingerprint_returns_409_and_no_plan_or_apply_write(
    tmp_path,
    monkeypatch,
):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)

    def forbidden_plan(*args, **kwargs):
        raise AssertionError("Plan service must not run after preview mismatch")

    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run after preview mismatch")

    monkeypatch.setattr(console_wizard, "plan_cemu_controller_profile_apply", forbidden_plan)
    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)
    payload = {
        "preview_fingerprint": "stale-preview",
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": _metadata_relative_path(
            tmp_path,
            _metadata_path(tmp_path),
        ),
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    response = _post_apply(_client(tmp_path), payload=payload)

    assert response.status_code == 409
    assert response.json()["route_status"] == "preview_fingerprint_mismatch"


def test_stale_apply_plan_hash_returns_409_and_no_apply_write(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)

    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run after apply-plan mismatch")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)
    payload = _valid_apply_payload(tmp_path, client)
    payload["apply_plan_hash"] = "stale-plan"

    response = _post_apply(client, payload=payload)

    assert response.status_code == 409
    assert response.json()["route_status"] == "apply_plan_hash_mismatch"


def test_cemu_running_returns_409_and_no_write(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch, running_state=True)
    profile_path, _ = _write_happy_path_fixture(tmp_path)
    before = profile_path.read_text(encoding="utf-8")
    client = _client(tmp_path)

    def forbidden_apply(*args, **kwargs):
        raise AssertionError("Apply service must not run while Cemu is running")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_apply)
    payload = _valid_apply_payload(tmp_path, client)

    response = _post_apply(client, payload=payload)

    assert response.status_code == 409
    assert response.json()["route_status"] == "cemu_running_apply_refused"
    assert profile_path.read_text(encoding="utf-8") == before


def test_missing_metadata_file_returns_422(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    missing_metadata = _metadata_path(tmp_path)
    missing_metadata.unlink()
    client = _client(tmp_path)
    preview_fingerprints = _preview_fingerprints(client)
    payload = {
        "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "apply_plan_hash": "plan",
        "backup_metadata_relative_path": _metadata_relative_path(
            tmp_path,
            missing_metadata,
        ),
        "proposed_xml_text": PROPOSED_XML,
        "operator_confirmation_phrase": APPLY_PHRASE,
    }

    response = _post_apply(client, payload=payload)

    assert response.status_code == 422
    assert response.json()["route_status"] == "backup_metadata_missing"


def test_valid_metadata_from_i35_backup_create_is_accepted(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    preview_fingerprints = _preview_fingerprints(client)
    backup_response = client.post(
        BACKUP_CREATE_ROUTE,
        headers=_config_headers(),
        json={
            "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
            "target_identity_hash": preview_fingerprints["target_identity_hash"],
            "operator_confirmation_phrase": BACKUP_PHRASE,
        },
    )
    metadata_relative_path = backup_response.json()["backup_artifact"][
        "metadata_relative_path"
    ]
    payload = _valid_apply_payload(
        tmp_path,
        client,
        metadata_path=tmp_path / Path(*metadata_relative_path.split("/")),
    )
    payload["backup_metadata_relative_path"] = metadata_relative_path

    response = _post_apply(client, payload=payload)

    assert backup_response.status_code == 200
    assert response.status_code == 200
    assert response.json()["route_status"] == "applied"


def test_service_status_applied_returns_200_success_true(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(tmp_path, monkeypatch, "applied")

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["route_status"] == "applied"


def test_service_status_audit_log_failed_rolled_back_returns_422_with_warning(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "audit_log_failed_rolled_back",
    )

    body = response.json()
    assert response.status_code == 422
    assert body["success"] is False
    assert body["route_status"] == "audit_log_failed_rolled_back"
    assert any(w["code"] == "audit_log_failed_rolled_back" for w in body["warnings"])


def test_service_status_settings_cleanup_failed_rolled_back_returns_422_with_warning(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "settings_cleanup_failed_rolled_back",
    )

    body = response.json()
    assert response.status_code == 422
    assert body["success"] is False
    assert body["route_status"] == "settings_cleanup_failed_rolled_back"
    assert any(
        warning["code"] == "settings_cleanup_failed_rolled_back"
        for warning in body["warnings"]
    )


def test_service_status_post_apply_hash_mismatch_returns_500_loud_warning(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "post_apply_hash_mismatch",
    )

    body = response.json()
    assert response.status_code == 500
    assert body["success"] is False
    assert any(w["code"] == "post_apply_hash_mismatch" for w in body["warnings"])


def test_service_status_plan_not_ready_returns_409(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(tmp_path, monkeypatch, "plan_not_ready")

    assert response.status_code == 409


def test_service_status_target_drifted_between_plan_and_apply_returns_409(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "target_drifted_between_plan_and_apply",
    )

    assert response.status_code == 409


def test_service_status_environmental_proof_drifted_between_plan_and_apply_returns_409(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "environmental_proof_drifted_between_plan_and_apply",
    )

    assert response.status_code == 409


def test_service_status_cemu_process_no_longer_dead_returns_409(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "cemu_process_no_longer_dead",
    )

    assert response.status_code == 409


def test_service_status_target_outside_drive_root_returns_422(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "target_outside_drive_root",
    )

    assert response.status_code == 422


def test_service_status_target_not_cemu_controller_profile_returns_422(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "target_not_cemu_controller_profile",
    )

    assert response.status_code == 422


def test_service_status_target_path_missing_returns_422(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "target_path_missing",
    )

    assert response.status_code == 422


def test_service_status_target_recheck_failed_returns_422(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "target_recheck_failed",
    )

    assert response.status_code == 422


def test_service_status_temp_path_already_exists_returns_409(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "temp_path_already_exists",
    )

    assert response.status_code == 409


def test_service_status_temp_path_wrong_parent_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "temp_path_wrong_parent",
    )

    assert response.status_code == 500


def test_service_status_temp_path_outside_drive_root_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "temp_path_outside_drive_root",
    )

    assert response.status_code == 500


def test_service_status_temp_write_failed_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "temp_write_failed",
    )

    assert response.status_code == 500


def test_service_status_temp_written_replace_failed_returns_500_and_surfaces_temp_path(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_apply_status(
        tmp_path,
        monkeypatch,
        "temp_written_replace_failed",
    )

    body = response.json()
    assert response.status_code == 500
    assert body["temp_path_relative"].endswith(".tmp.20260519T120000000000Z")
    assert any(
        w["code"] == "temp_written_replace_failed_manual_inspection"
        for w in body["warnings"]
    )


def test_service_exception_returns_500(tmp_path, monkeypatch):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)

    def failing_apply(*args, **kwargs):
        raise RuntimeError("apply exploded")

    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", failing_apply)

    response = _post_apply(client, payload=payload)

    assert response.status_code == 500
    assert response.json()["route_status"] == "service_error"


def test_happy_path_writes_target_appends_one_audit_line_and_preserves_metadata(
    tmp_path,
    monkeypatch,
):
    _force_all_cemu_proofs(monkeypatch)
    profile_path, metadata_path = _write_happy_path_fixture(tmp_path)
    metadata_before = metadata_path.read_bytes()
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)

    response = _post_apply(client, payload=payload)

    body = response.json()
    audit_lines = _audit_log_path(tmp_path).read_text(encoding="utf-8").splitlines()
    assert response.status_code == 200
    assert body["success"] is True
    assert body["route_status"] == "applied"
    assert profile_path.read_text(encoding="utf-8") == PROPOSED_XML
    assert body["fingerprints"]["sha256_after"] == hashlib.sha256(
        PROPOSED_XML.encode("utf-8")
    ).hexdigest()
    assert len(audit_lines) == 1
    assert metadata_path.read_bytes() == metadata_before
    assert body["safety"] == _expected_safety()
    assert body["next_recommended_action"] == NEXT_ACTION


def test_i4_route_source_contains_write_gate_and_apply_service_call():
    route_source = inspect.getsource(console_wizard.cemu_controller_profile_apply)

    assert "_require_cemu_controller_profile_write_route_gate" in route_source
    assert "apply_cemu_controller_profile" in route_source


def test_i4_route_source_does_not_call_restore_backup_shell_or_process_helpers():
    route_source = inspect.getsource(console_wizard.cemu_controller_profile_apply)
    normalized_route_source = route_source.replace(" ", "")

    assert "restore_cemu_controller_profile" not in route_source
    assert "cemu_controller_config_backup_only" not in route_source
    assert "backup_cemu_controller_config" not in route_source
    assert "subprocess" not in route_source
    assert "Popen" not in route_source
    assert "shell=True" not in normalized_route_source


def test_live_write_domain_ids_remain_retroarch_only_after_route_import():
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_top_level_route_fields_contain_no_drive_absolute_strings(
    tmp_path,
    monkeypatch,
):
    _force_all_cemu_proofs(monkeypatch)
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_apply_payload(tmp_path, client)

    response = _post_apply(client, payload=payload)

    root_text = str(tmp_path.resolve())
    for key, value in response.json().items():
        if key == "applied":
            continue
        if isinstance(value, str):
            assert not value.startswith(root_text)


def _profile_scoped_route_requests(*, device_id: str | None):
    intent = _profile_scoped_intent(device_id=device_id)
    return (
        (
            PROPOSED_CONFIG_ROUTE,
            _state_headers(),
            {
                "preview_fingerprint": "preview",
                "intent": intent,
            },
        ),
        (
            APPLY_PLAN_ROUTE,
            _state_headers(),
            {
                "preview_fingerprint": "preview",
                "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
                "intent": intent,
                "expected_proposed_hash": "0" * 64,
            },
        ),
        (
            APPLY_ROUTE,
            _config_headers(),
            {
                "preview_fingerprint": "preview",
                "apply_plan_hash": "plan",
                "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
                "intent": intent,
                "expected_proposed_hash": "0" * 64,
                "operator_confirmation_phrase": APPLY_PHRASE,
            },
        ),
    )


def _forbid_profile_scoped_render_or_write(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Blocked controller selection must not render or write Cemu config")

    monkeypatch.setattr(console_wizard, "preview_cemu_controller_config", forbidden)
    monkeypatch.setattr(console_wizard, "render_canonical_to_cemu_profile_preview", forbidden)
    monkeypatch.setattr(console_wizard, "plan_cemu_controller_profile_apply", forbidden)
    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden)


def test_profile_scoped_routes_require_explicit_json_device_before_resolution_or_write(
    tmp_path,
    monkeypatch,
):
    def forbidden_binding(*args, **kwargs):
        raise AssertionError("Missing device_id must not reach binding resolution")

    monkeypatch.setattr(
        console_wizard.ConsoleWizardManager,
        "cemu_profile_binding",
        forbidden_binding,
    )
    _forbid_profile_scoped_render_or_write(monkeypatch)
    client = _client(tmp_path)

    for route, headers, payload in _profile_scoped_route_requests(device_id=None):
        response = client.post(route, headers=headers, json=payload)
        assert response.status_code == 400, route
        assert response.json()["detail"] == (
            "intent.device_id is required for profile-scoped Cemu configuration."
        )


def test_profile_scoped_routes_forward_json_device_and_block_unverified_selection(
    tmp_path,
    monkeypatch,
):
    observed = []

    def blocked_binding(_manager, *, user_profile_id, device_id=None):
        observed.append((user_profile_id, device_id))
        return {
            "safe_to_apply": False,
            "controller_binding": {},
            "blockers": [
                {
                    "code": "device_selection_required",
                    "reason": "The selected controller is not a current Wizard device.",
                }
            ],
        }

    monkeypatch.setattr(
        console_wizard.ConsoleWizardManager,
        "cemu_profile_binding",
        blocked_binding,
    )
    _forbid_profile_scoped_render_or_write(monkeypatch)
    client = _client(tmp_path)

    for route, headers, payload in _profile_scoped_route_requests(
        device_id="live-controller-1"
    ):
        response = client.post(route, headers=headers, json=payload)
        assert response.status_code == 409, route
        assert response.json()["detail"]["error"] == "cemu_controller_binding_blocked"

    assert observed == [("fergdaddy", "live-controller-1")] * 3
    assert _config_headers()["x-device-id"] != "live-controller-1"


def test_profile_scoped_routes_reject_changed_device_before_render_or_write(
    tmp_path,
    monkeypatch,
):
    def changed_binding(_manager, *, user_profile_id, device_id=None):
        assert user_profile_id == "fergdaddy"
        assert device_id == "live-controller-1"
        return {
            "safe_to_apply": True,
            "controller_binding": {"device_id": "different-live-controller"},
            "controller_binding_fingerprint": "binding-fingerprint",
            "blockers": [],
        }

    monkeypatch.setattr(
        console_wizard.ConsoleWizardManager,
        "cemu_profile_binding",
        changed_binding,
    )
    _forbid_profile_scoped_render_or_write(monkeypatch)
    client = _client(tmp_path)

    for route, headers, payload in _profile_scoped_route_requests(
        device_id="live-controller-1"
    ):
        response = client.post(route, headers=headers, json=payload)
        assert response.status_code == 409, route
        assert response.json()["detail"]["error"] == "cemu_controller_device_changed"


def test_profile_scoped_routes_reject_binding_fingerprint_drift_before_render_or_write(
    tmp_path,
    monkeypatch,
):
    def drifted_binding(_manager, *, user_profile_id, device_id=None):
        assert user_profile_id == "fergdaddy"
        assert device_id == "live-controller-1"
        return {
            "safe_to_apply": True,
            "controller_binding": {"device_id": "live-controller-1"},
            "controller_binding_fingerprint": "new-binding-fingerprint",
            "blockers": [],
        }

    monkeypatch.setattr(
        console_wizard.ConsoleWizardManager,
        "cemu_profile_binding",
        drifted_binding,
    )
    _forbid_profile_scoped_render_or_write(monkeypatch)
    client = _client(tmp_path)

    for route, headers, payload in _profile_scoped_route_requests(
        device_id="live-controller-1"
    ):
        response = client.post(route, headers=headers, json=payload)
        assert response.status_code == 409, route
        assert response.json()["detail"]["error"] == "cemu_controller_binding_stale"
