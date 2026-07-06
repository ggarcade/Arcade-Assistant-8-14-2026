import ast
from datetime import datetime, timezone
import hashlib
import inspect
import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.services.cemu_controller_config_apply_plan as cemu_apply_plan
import backend.services.cemu_controller_config_backup as cemu_backup
from backend.routers import console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PREVIEW_ROUTE = "/api/local/console_wizard/cemu/controller-profile/preview"
APPLY_PLAN_ROUTE = "/api/local/console_wizard/cemu/controller-profile/apply-plan"
BACKUP_CREATE_ROUTE = "/api/local/console_wizard/cemu/controller-profile/backups/create"

LIVE_TARGET_RELATIVE = "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
APPLY_PHRASE = "APPLY CEMU CONTROLLER PROFILE"
BACKUP_PHRASE = "BACKUP CEMU CONTROLLER PROFILE"
APPLY_AUTHORITY_NOTE = (
    "This route does not accept the Apply phrase. "
    "Apply is a separate operator-gated route."
)
NEXT_ACTION = "operator_keeps_metadata_relative_path_for_apply_or_restore"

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
FIXED_NOW = datetime(2026, 5, 19, 12, 1, 2, 345678, tzinfo=timezone.utc)
FIXED_STAMP = "20260519T120102345678Z"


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
        "x-corr-id": "preview-corr-1",
    }


def _config_headers() -> dict[str, str]:
    return {
        "x-scope": "config",
        "x-panel": "console-wizard",
        "x-diagnostic-mode": "false",
        "x-device-id": "arcade-cabinet-1",
        "x-corr-id": "backup-corr-1",
    }


def _profile_path(root: Path) -> Path:
    return root / LIVE_TARGET_RELATIVE


def _write_profile(root: Path, text: str = PROFILE_XML) -> Path:
    profile_path = _profile_path(root)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(text, encoding="utf-8")
    return profile_path


def _fixed_proof(running_state=False, proof_hash="backup-proof-hash") -> dict:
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
            "ready_for_future_apply": False,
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


def _make_backup_service_process_safe(monkeypatch, proof_hash="backup-proof-hash") -> None:
    monkeypatch.setattr(
        cemu_backup,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: _fixed_proof(False, proof_hash),
    )


def _freeze_backup_time(monkeypatch) -> None:
    monkeypatch.setattr(cemu_backup, "_utc_now", lambda: FIXED_NOW)


def _preview_fingerprints(client: TestClient) -> dict:
    response = client.post(PREVIEW_ROUTE, headers=_state_headers(), json={})
    assert response.status_code == 200
    return response.json()["fingerprints"]


def _backup_payload(preview_fingerprints: dict) -> dict:
    return {
        "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "target_identity_hash": preview_fingerprints["target_identity_hash"],
        "operator_confirmation_phrase": BACKUP_PHRASE,
    }


def _post_backup_create(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload=None,
):
    return client.post(
        BACKUP_CREATE_ROUTE,
        headers=headers or _config_headers(),
        json=payload if payload is not None else {},
    )


def _expected_safety() -> dict[str, object]:
    return {
        "route_gate": "console_wizard_cemu_controller_profile",
        "route_read_only": False,
        "route_write": True,
        "reads_live_config": True,
        "writes_live_config": False,
        "writes_backup_root_only": True,
        "creates_backup": True,
        "creates_directories": True,
        "applies_changes": False,
        "restores_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_device_id": True,
        "requires_confirmation_phrase": True,
        "expands_live_write_domain_ids": False,
    }


def _expected_apply_authority() -> dict[str, str]:
    return {
        "required_confirmation_phrase_for_future_apply": APPLY_PHRASE,
        "note": APPLY_AUTHORITY_NOTE,
    }


def _fake_backed_up_service_result() -> dict:
    return {
        "status": "backed_up",
        "chosen_candidate": {
            "config_kind": "controller_profile_xml",
        },
        "environmental_proof": {
            "proof_hash": "service-proof-hash",
        },
        "original_relative_path": LIVE_TARGET_RELATIVE,
        "backup_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/fake.bak"
        ),
        "metadata_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/fake.bak.metadata.json"
        ),
        "sha256_before": "fake-before-sha",
        "bytes_copied": 123,
        "warnings": [],
    }


def _fake_service_result(status: str) -> dict:
    return {
        "status": status,
        "chosen_candidate": {
            "config_kind": "controller_profile_xml",
        },
        "environmental_proof": {
            "proof_hash": "service-proof-hash",
        },
        "original_relative_path": LIVE_TARGET_RELATIVE,
        "backup_relative_path": None,
        "metadata_relative_path": None,
        "sha256_before": None,
        "bytes_copied": 0,
        "warnings": [
            {
                "source": "service",
                "code": status,
                "reason": f"service returned {status}",
            }
        ],
    }


def _service_status_response(tmp_path, monkeypatch, status: str):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))
    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        lambda *args, **kwargs: _fake_service_result(status),
    )
    return _post_backup_create(client, payload=payload)


def _valid_payload_for_root(tmp_path) -> tuple[TestClient, dict]:
    _write_profile(tmp_path)
    client = _client(tmp_path)
    return client, _backup_payload(_preview_fingerprints(client))


def test_happy_path_returns_200_service_status_backed_up_and_full_envelope_literal_match(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    _freeze_backup_time(monkeypatch)
    profile_path = _write_profile(tmp_path)
    original_bytes = profile_path.read_bytes()
    original_hash = hashlib.sha256(original_bytes).hexdigest()
    client = _client(tmp_path)
    preview_fingerprints = _preview_fingerprints(client)
    payload = _backup_payload(preview_fingerprints)

    response = _post_backup_create(client, payload=payload)

    backup_relative_path = (
        ".aa/backups/cemu/controller_profile_xml/20260519/"
        f"cemu_controller_profile_xml_{FIXED_STAMP}_{original_hash[:12]}_controller0.xml.bak"
    )
    metadata_relative_path = f"{backup_relative_path}.metadata.json"
    backup_artifact_hash = console_wizard._canonical_json_hash(
        {
            "original_relative_path": LIVE_TARGET_RELATIVE,
            "backup_relative_path": backup_relative_path,
            "metadata_relative_path": metadata_relative_path,
            "sha256_before": original_hash,
            "bytes_copied": len(original_bytes),
            "environmental_proof_hash": "backup-proof-hash",
        }
    )
    expected = {
        "success": True,
        "route_status": "ok",
        "service_status": "backed_up",
        "correlation_id": "backup-corr-1",
        "supplied_preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "recomputed_preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "supplied_target_identity_hash": preview_fingerprints["target_identity_hash"],
        "recomputed_target_identity_hash": preview_fingerprints["target_identity_hash"],
        "backup_artifact": {
            "config_kind": "controller_profile_xml",
            "original_relative_path": LIVE_TARGET_RELATIVE,
            "backup_relative_path": backup_relative_path,
            "metadata_relative_path": metadata_relative_path,
            "sha256_before": original_hash,
            "bytes_copied": len(original_bytes),
            "created_at": "2026-05-19T12:01:02.345678Z",
        },
        "fingerprints": {
            "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
            "target_identity_hash": preview_fingerprints["target_identity_hash"],
            "environmental_proof_hash": "backup-proof-hash",
            "current_hash": original_hash,
            "backup_artifact_hash": backup_artifact_hash,
        },
        "apply_authority": _expected_apply_authority(),
        "warnings": [],
        "safety": _expected_safety(),
        "next_recommended_action": NEXT_ACTION,
    }
    assert response.status_code == 200
    assert response.json() == expected


def test_x_scope_missing_returns_403(tmp_path):
    headers = _config_headers()
    headers.pop("x-scope")

    response = _post_backup_create(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_scope_state_is_rejected_with_403(tmp_path):
    headers = _config_headers()
    headers["x-scope"] = "state"

    response = _post_backup_create(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_panel_missing_returns_403(tmp_path):
    headers = _config_headers()
    headers.pop("x-panel")

    response = _post_backup_create(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_panel_wrong_returns_403(tmp_path):
    headers = _config_headers()
    headers["x-panel"] = "not-the-wizard"

    response = _post_backup_create(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_both_panel_spellings_are_accepted(tmp_path, monkeypatch):
    client, payload = _valid_payload_for_root(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        lambda *args, **kwargs: _fake_backed_up_service_result(),
    )

    hyphen_headers = _config_headers()
    hyphen_headers["x-panel"] = "console-wizard"
    underscore_headers = _config_headers()
    underscore_headers["x-panel"] = "console_wizard"

    assert _post_backup_create(client, headers=hyphen_headers, payload=payload).status_code == 200
    assert _post_backup_create(client, headers=underscore_headers, payload=payload).status_code == 200


def test_x_diagnostic_mode_missing_is_regular_chat(tmp_path, monkeypatch):
    client, payload = _valid_payload_for_root(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        lambda *args, **kwargs: _fake_backed_up_service_result(),
    )
    headers = _config_headers()
    headers.pop("x-diagnostic-mode")

    response = _post_backup_create(client, headers=headers, payload=payload)

    assert response.status_code == 200


def test_x_diagnostic_mode_false_is_regular_chat(tmp_path, monkeypatch):
    client, payload = _valid_payload_for_root(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        lambda *args, **kwargs: _fake_backed_up_service_result(),
    )
    headers = _config_headers()
    headers["x-diagnostic-mode"] = "false"

    response = _post_backup_create(client, headers=headers, payload=payload)

    assert response.status_code == 200


def test_x_diagnostic_mode_true_with_whitespace_is_rejected(tmp_path, monkeypatch):
    client, payload = _valid_payload_for_root(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        lambda *args, **kwargs: _fake_backed_up_service_result(),
    )
    headers = _config_headers()
    headers["x-diagnostic-mode"] = " TRUE "

    response = _post_backup_create(client, headers=headers, payload=payload)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_x_device_id_missing_returns_403(tmp_path):
    headers = _config_headers()
    headers.pop("x-device-id")

    response = _post_backup_create(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_device_id_non_empty_is_accepted(tmp_path, monkeypatch):
    client, payload = _valid_payload_for_root(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        lambda *args, **kwargs: _fake_backed_up_service_result(),
    )
    headers = _config_headers()
    headers["x-device-id"] = "cabinet-two"

    response = _post_backup_create(client, headers=headers, payload=payload)

    assert response.status_code == 200


def test_x_corr_id_missing_without_body_fallback_returns_403(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))
    headers = _config_headers()
    headers.pop("x-corr-id")

    response = _post_backup_create(client, headers=headers, payload=payload)

    assert response.status_code == 403


def test_body_correlation_id_fallback_works(tmp_path, monkeypatch):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))
    payload["correlation_id"] = "body-backup-corr"
    headers = _config_headers()
    headers.pop("x-corr-id")

    response = _post_backup_create(client, headers=headers, payload=payload)

    assert response.status_code == 200
    assert response.json()["correlation_id"] == "body-backup-corr"


def test_missing_preview_fingerprint_returns_400(tmp_path):
    payload = {
        "target_identity_hash": "target",
        "operator_confirmation_phrase": BACKUP_PHRASE,
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_missing_target_identity_hash_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "operator_confirmation_phrase": BACKUP_PHRASE,
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_missing_operator_confirmation_phrase_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_non_string_required_fields_return_400(tmp_path):
    base_payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": BACKUP_PHRASE,
    }

    for field_name in base_payload:
        payload = dict(base_payload)
        payload[field_name] = 123
        response = _post_backup_create(_client(tmp_path), payload=payload)
        assert response.status_code == 400, field_name


def test_non_string_correlation_id_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": BACKUP_PHRASE,
        "correlation_id": 123,
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_each_rejected_field_is_rejected_individually(tmp_path):
    rejected_fields = [
        "additional_candidates",
        "running_process_names",
        "target_path",
        "backup_metadata_relative_path",
        "backup_metadata_path",
        "proposed_xml_text",
        "apply_plan_hash",
        "desired_bindings",
        "desired_bindings_by_section",
        "restore",
        "restore_confirmation_phrase",
        "apply_confirmation_phrase",
        "apply",
        "confirmation",
        "operator_consent",
        "operator_id",
    ]

    for field_name in rejected_fields:
        payload = {
            "preview_fingerprint": "preview",
            "target_identity_hash": "target",
            "operator_confirmation_phrase": BACKUP_PHRASE,
            field_name: True,
        }
        response = _post_backup_create(_client(tmp_path), payload=payload)
        assert response.status_code == 400, field_name


def test_absolute_path_anywhere_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": BACKUP_PHRASE,
        "nested": {"target_path": "C:\\Arcade\\Cemu\\controller0.xml"},
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_body_containing_apply_phrase_literal_anywhere_returns_400(tmp_path):
    payload = {
        "preview_fingerprint": APPLY_PHRASE,
        "target_identity_hash": "target",
        "operator_confirmation_phrase": BACKUP_PHRASE,
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_non_object_body_returns_400(tmp_path):
    response = _post_backup_create(_client(tmp_path), payload=["not", "an", "object"])

    assert response.status_code == 400


def test_wrong_operator_confirmation_phrase_returns_403_and_backup_service_not_called(
    tmp_path,
    monkeypatch,
):
    def forbidden_service(*args, **kwargs):
        raise AssertionError("Backup service must not be called for wrong phrase")

    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        forbidden_service,
    )
    payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": "CREATE BACKUP",
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 403
    assert response.json()["route_status"] == "operator_confirmation_phrase_mismatch_backup"


def test_empty_operator_confirmation_phrase_returns_403(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": "",
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 403


def test_case_mismatch_operator_confirmation_phrase_returns_403(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": "backup cemu controller profile",
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 403


def test_preview_fingerprint_mismatch_returns_409_and_backup_service_not_called(
    tmp_path,
    monkeypatch,
):
    _write_profile(tmp_path)

    def forbidden_service(*args, **kwargs):
        raise AssertionError("Backup service must not run after preview mismatch")

    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        forbidden_service,
    )
    payload = {
        "preview_fingerprint": "stale-preview",
        "target_identity_hash": "target",
        "operator_confirmation_phrase": BACKUP_PHRASE,
    }

    response = _post_backup_create(_client(tmp_path), payload=payload)

    assert response.status_code == 409
    assert response.json()["route_status"] == "preview_fingerprint_mismatch_backup"


def test_target_identity_hash_mismatch_returns_409_and_backup_service_not_called(
    tmp_path,
    monkeypatch,
):
    _write_profile(tmp_path)
    client = _client(tmp_path)

    def forbidden_service(*args, **kwargs):
        raise AssertionError("Backup service must not run after target identity mismatch")

    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        forbidden_service,
    )
    payload = _backup_payload(_preview_fingerprints(client))
    payload["target_identity_hash"] = "stale-target"

    response = _post_backup_create(client, payload=payload)

    assert response.status_code == 409
    assert response.json()["route_status"] == "target_identity_hash_mismatch_backup"


def test_matching_hashes_call_backup_service_exactly_once(tmp_path, monkeypatch):
    client, payload = _valid_payload_for_root(tmp_path)
    call_count = {"value": 0}

    def counted_service(*args, **kwargs):
        call_count["value"] += 1
        return _fake_backed_up_service_result()

    monkeypatch.setattr(
        console_wizard,
        "cemu_controller_config_backup_only",
        counted_service,
    )

    response = _post_backup_create(client, payload=payload)

    assert response.status_code == 200
    assert call_count["value"] == 1


def test_service_status_cemu_process_running_returns_409_and_no_disk_artifact(
    tmp_path,
    monkeypatch,
):
    response = _service_status_response(tmp_path, monkeypatch, "cemu_process_running")

    assert response.status_code == 409
    assert response.json()["route_status"] == "cemu_running_backup_refused"
    assert not (tmp_path / ".aa" / "backups" / "cemu").exists()


def test_service_status_cemu_process_unknown_returns_409_and_no_disk_artifact(
    tmp_path,
    monkeypatch,
):
    response = _service_status_response(tmp_path, monkeypatch, "cemu_process_unknown")

    assert response.status_code == 409
    assert response.json()["route_status"] == "cemu_process_unknown_backup_refused"
    assert not (tmp_path / ".aa" / "backups" / "cemu").exists()


def test_no_candidate_returns_422(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "no_candidate")

    assert response.status_code == 422
    assert response.json()["route_status"] == "no_candidate"


def test_preview_not_ready_returns_422(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "preview_not_ready")

    assert response.status_code == 422
    assert response.json()["route_status"] == "preview_not_ready"


def test_ineligible_candidate_returns_422(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "ineligible_candidate")

    assert response.status_code == 422
    assert response.json()["route_status"] == "ineligible_candidate"


def test_outside_drive_root_returns_422(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "outside_drive_root")

    assert response.status_code == 422
    assert response.json()["route_status"] == "outside_drive_root"


def test_read_error_returns_422(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "read_error")

    assert response.status_code == 422
    assert response.json()["route_status"] == "read_error"


def test_backup_conflict_returns_409(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "backup_conflict")

    assert response.status_code == 409
    assert response.json()["route_status"] == "backup_conflict"


def test_backup_write_error_returns_500(tmp_path, monkeypatch):
    response = _service_status_response(tmp_path, monkeypatch, "backup_write_error")

    assert response.status_code == 500
    assert response.json()["route_status"] == "backup_write_error"


def test_metadata_write_error_returns_500_surfaces_orphan_and_orphan_persists(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    def fail_metadata_write(path, value):
        raise OSError("metadata denied")

    monkeypatch.setattr(cemu_backup, "_write_text_exclusive", fail_metadata_write)

    response = _post_backup_create(client, payload=payload)

    body = response.json()
    backup_relative_path = body["backup_artifact"]["backup_relative_path"]
    assert response.status_code == 500
    assert body["route_status"] == "metadata_write_error"
    assert backup_relative_path
    assert any(
        warning["code"] == "orphan_backup_artifact_requires_manual_cleanup"
        for warning in body["warnings"]
    )
    assert (tmp_path / Path(*backup_relative_path.split("/"))).exists()


def test_response_backup_artifact_paths_match_on_disk_files(tmp_path, monkeypatch):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    backup_artifact = response.json()["backup_artifact"]
    backup_path = tmp_path / Path(*backup_artifact["backup_relative_path"].split("/"))
    metadata_path = tmp_path / Path(*backup_artifact["metadata_relative_path"].split("/"))
    assert response.status_code == 200
    assert backup_path.is_file()
    assert metadata_path.is_file()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["metadata_relative_path"] == backup_artifact["metadata_relative_path"]


def test_backup_artifact_hash_can_be_recomputed_from_response_fields(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    body = response.json()
    artifact = body["backup_artifact"]
    expected_hash = console_wizard._canonical_json_hash(
        {
            "original_relative_path": artifact["original_relative_path"],
            "backup_relative_path": artifact["backup_relative_path"],
            "metadata_relative_path": artifact["metadata_relative_path"],
            "sha256_before": artifact["sha256_before"],
            "bytes_copied": artifact["bytes_copied"],
            "environmental_proof_hash": body["fingerprints"][
                "environmental_proof_hash"
            ],
        }
    )
    assert body["fingerprints"]["backup_artifact_hash"] == expected_hash


def test_safety_dict_equals_exact_expected_literal(tmp_path, monkeypatch):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    assert response.json()["safety"] == _expected_safety()


def test_next_recommended_action_keeps_metadata_relative_path_for_apply_or_restore(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    assert response.json()["next_recommended_action"] == NEXT_ACTION


def test_apply_authority_surfaces_apply_phrase_and_rejects_it_for_this_route(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    assert response.json()["apply_authority"] == _expected_apply_authority()


def test_ast_guard_route_imports_backup_service():
    source = inspect.getsource(console_wizard)
    tree = ast.parse(source)
    imported_original_names = set()
    imported_local_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported_original_names.add(alias.name)
                imported_local_names.add(alias.asname or alias.name)

    assert "backup_cemu_controller_config" in imported_original_names
    assert "cemu_controller_config_backup_only" in imported_local_names


def test_ast_guard_route_does_not_import_apply_restore_or_shell_symbols():
    source = inspect.getsource(console_wizard)
    tree = ast.parse(source)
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

    route_source = inspect.getsource(console_wizard.cemu_controller_profile_backup_create)

    assert "apply_cemu_controller_profile" not in route_source
    assert "restore_cemu_controller_profile" not in route_source
    assert "subprocess" not in imported_modules
    assert "Popen" not in imported_names
    assert "shell=True" not in source.replace(" ", "")


def test_ast_guard_route_calls_write_gate():
    route_source = inspect.getsource(console_wizard.cemu_controller_profile_backup_create)

    assert "_require_cemu_controller_profile_write_route_gate" in route_source


def test_read_routes_do_not_call_backup_helper_alias_or_symbol():
    preview_src = inspect.getsource(console_wizard.cemu_controller_profile_preview)
    apply_plan_src = inspect.getsource(console_wizard.cemu_controller_profile_apply_plan)

    for src in (preview_src, apply_plan_src):
        assert "cemu_controller_config_backup_only" not in src
        assert "backup_cemu_controller_config" not in src


def test_ast_guard_route_function_body_does_not_reference_apply_phrase_constant():
    route_source = inspect.getsource(console_wizard.cemu_controller_profile_backup_create)

    assert "CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE" not in route_source


def test_live_write_domain_ids_remain_retroarch_only_after_route_module_import():
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_top_level_fields_contain_no_drive_absolute_path_strings(tmp_path, monkeypatch):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    root_text = str(tmp_path.resolve())
    for value in response.json().values():
        if isinstance(value, str):
            assert not value.startswith(root_text)


def test_backup_confirmation_phrase_literal_exists_once_and_has_expected_value():
    source = inspect.getsource(console_wizard)

    assert source.count('"BACKUP CEMU CONTROLLER PROFILE"') == 1
    assert (
        console_wizard.CEMU_CONTROLLER_PROFILE_BACKUP_CONFIRMATION_PHRASE
        == BACKUP_PHRASE
    )


def test_backup_phrase_is_distinct_from_apply_phrase():
    assert console_wizard.CEMU_CONTROLLER_PROFILE_BACKUP_CONFIRMATION_PHRASE != (
        console_wizard.CEMU_CONTROLLER_PROFILE_APPLY_CONFIRMATION_PHRASE
    )


def test_apply_audit_log_is_not_created_by_successful_backup(tmp_path, monkeypatch):
    _make_backup_service_process_safe(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    assert response.status_code == 200
    assert not (tmp_path / ".aa" / "audit" / "cemu" / "apply_log.jsonl").exists()


def test_live_cemu_target_sha256_is_unchanged_before_and_after_happy_path(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    profile_path = _write_profile(tmp_path)
    before_hash = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    response = _post_backup_create(client, payload=payload)

    after_hash = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    assert response.status_code == 200
    assert after_hash == before_hash


def test_second_valid_call_produces_different_backup_relative_path(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch)
    _freeze_backup_time(monkeypatch)
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _backup_payload(_preview_fingerprints(client))

    first = _post_backup_create(client, payload=payload).json()
    second = _post_backup_create(client, payload=payload).json()

    assert first["backup_artifact"]["backup_relative_path"] != (
        second["backup_artifact"]["backup_relative_path"]
    )


def test_returned_metadata_relative_path_feeds_i3_apply_plan_route(
    tmp_path,
    monkeypatch,
):
    _make_backup_service_process_safe(monkeypatch, proof_hash="shared-proof")
    monkeypatch.setattr(
        cemu_apply_plan,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: _fixed_proof(False, "shared-proof"),
    )
    _write_profile(tmp_path)
    client = _client(tmp_path)
    preview_fingerprints = _preview_fingerprints(client)
    backup_response = _post_backup_create(
        client,
        payload=_backup_payload(preview_fingerprints),
    )
    metadata_relative_path = backup_response.json()["backup_artifact"][
        "metadata_relative_path"
    ]

    apply_plan_payload = {
        "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
        "backup_metadata_relative_path": metadata_relative_path,
        "proposed_xml_text": PROPOSED_XML,
    }
    apply_plan_response = client.post(
        APPLY_PLAN_ROUTE,
        headers=_state_headers(),
        json=apply_plan_payload,
    )

    assert backup_response.status_code == 200
    assert apply_plan_response.status_code == 200
    assert apply_plan_response.json()["apply_plan"]["target_relative_path"] == (
        LIVE_TARGET_RELATIVE
    )
