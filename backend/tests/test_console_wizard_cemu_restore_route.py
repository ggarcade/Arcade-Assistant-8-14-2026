import hashlib
import inspect
import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.services.cemu_controller_config_backup as cemu_backup
import backend.services.cemu_controller_config_preview as cemu_preview
import backend.services.cemu_controller_config_restore as cemu_restore
from backend.routers import console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PREVIEW_ROUTE = "/api/local/console_wizard/cemu/controller-profile/preview"
BACKUP_CREATE_ROUTE = "/api/local/console_wizard/cemu/controller-profile/backups/create"
RESTORE_ROUTE = "/api/local/console_wizard/cemu/controller-profile/restore"

LIVE_TARGET_RELATIVE = "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
RESTORE_PHRASE = "RESTORE CEMU CONTROLLER PROFILE"
BACKUP_PHRASE = "BACKUP CEMU CONTROLLER PROFILE"
NEXT_ACTION = "operator_verifies_restored_profile_and_keeps_pre_restore_reference"

BACKUP_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
  </mappings>
</controllerProfile>
"""

LIVE_XML = BACKUP_XML.replace("button_0", "button_9")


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
        "x-corr-id": "restore-corr-1",
    }


def _target_path(root: Path) -> Path:
    return root / LIVE_TARGET_RELATIVE


def _backup_bak_path(root: Path) -> Path:
    return (
        root
        / ".aa"
        / "backups"
        / "cemu"
        / "controller_profile_xml"
        / "20260519"
        / "controller0.xml.bak"
    )


def _metadata_path(root: Path) -> Path:
    return _backup_bak_path(root).with_name("controller0.xml.bak.metadata.json")


def _restore_audit_log_path(root: Path) -> Path:
    return root / ".aa" / "audit" / "cemu" / "restore_log.jsonl"


def _write_cemu_environment(
    root: Path,
    *,
    target_text: str = LIVE_XML,
    target_exists: bool = True,
) -> Path:
    cemu_root = root / "LaunchBox" / "Emulators" / "Cemu"
    target_path = cemu_root / "controllerProfiles" / "controller0.xml"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_exists:
        target_path.write_text(target_text, encoding="utf-8")

    (cemu_root / "Cemu.exe").write_bytes(b"")
    (cemu_root / "settings.xml").write_text("<settings />\n", encoding="utf-8")
    return target_path


def _write_backup_metadata(
    root: Path,
    *,
    target_path: Path,
    backup_bytes: bytes = BACKUP_XML.encode("utf-8"),
    config_kind: str = "controller_profile_xml",
    backup_schema: str = "cemu_controller_config_backup_v1",
    proof_hash: str = "restore-proof-hash",
    sha256_before: str | None = None,
) -> Path:
    if sha256_before is None:
        sha256_before = hashlib.sha256(backup_bytes).hexdigest()

    backup_path = _backup_bak_path(root)
    metadata_path = _metadata_path(root)
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path.write_bytes(backup_bytes)
    metadata_path.write_text(
        json.dumps(
            {
                "backup_schema": backup_schema,
                "emulator": "cemu",
                "config_kind": config_kind,
                "original_path": str(target_path.resolve()),
                "original_relative_path": target_path.resolve()
                .relative_to(root)
                .as_posix(),
                "backup_path": str(backup_path.resolve()),
                "backup_relative_path": backup_path.resolve()
                .relative_to(root)
                .as_posix(),
                "metadata_path": str(metadata_path.resolve()),
                "metadata_relative_path": metadata_path.resolve()
                .relative_to(root)
                .as_posix(),
                "sha256_before": sha256_before,
                "bytes_copied": len(backup_bytes),
                "created_at": "2026-05-19T15:00:00Z",
                "generated_by": "cemu_controller_config_backup_v1",
                "live_write_authority": "none",
                "restore_eligible": True,
                "environmental_proof_hash": proof_hash,
                "environmental_proof_schema_version": "cemu_environmental_proof.v1",
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return metadata_path


def _write_happy_path_fixture(root: Path, proof_hash: str = "restore-proof-hash"):
    target_path = _write_cemu_environment(root)
    metadata_path = _write_backup_metadata(
        root,
        target_path=target_path,
        proof_hash=proof_hash,
    )
    return target_path, metadata_path


def _metadata_relative_path(root: Path, metadata_path: Path) -> str:
    return metadata_path.resolve().relative_to(root).as_posix()


def _valid_restore_payload(
    root: Path,
    *,
    metadata_path: Path | None = None,
    accept_environmental_proof_drift: bool = False,
) -> dict:
    metadata_path = metadata_path or _metadata_path(root)
    return {
        "backup_metadata_relative_path": _metadata_relative_path(root, metadata_path),
        "operator_confirmation_phrase": RESTORE_PHRASE,
        "accept_environmental_proof_drift": accept_environmental_proof_drift,
    }


def _post_restore(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload=None,
):
    return client.post(
        RESTORE_ROUTE,
        headers=headers or _config_headers(),
        json=payload if payload is not None else {},
    )


def _fixed_proof(running_state=False, proof_hash="restore-proof-hash") -> dict:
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
            "ready_for_future_restore": running_state is False,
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


def _force_restore_proof(
    monkeypatch,
    *,
    running_state=False,
    proof_hash="restore-proof-hash",
) -> None:
    monkeypatch.setattr(
        cemu_restore,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: _fixed_proof(running_state, proof_hash),
    )


def _force_backup_create_proofs(monkeypatch, proof_hash="restore-proof-hash") -> None:
    proof = _fixed_proof(False, proof_hash)
    monkeypatch.setattr(
        cemu_preview,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )
    monkeypatch.setattr(
        cemu_backup,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )
    monkeypatch.setattr(
        cemu_restore,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: proof,
    )


def _expected_safety() -> dict[str, object]:
    return {
        "route_gate": "console_wizard_cemu_controller_profile",
        "route_write": True,
        "route_read_only": False,
        "reads_live_config": True,
        "writes_live_config": True,
        "applies_changes": False,
        "restores_backup": True,
        "creates_backup": True,
        "consumes_backup_metadata": True,
        "creates_temp_file": True,
        "atomic_replace": True,
        "appends_log": True,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_device_id": True,
        "requires_confirmation_phrase": True,
        "expands_live_write_domain_ids": False,
    }


def _fake_restore_result(status: str) -> dict:
    return {
        "status": status,
        "restore_succeeded": status
        in {"restored", "restored_but_audit_log_failed", "post_restore_hash_mismatch"},
        "target_relative_path": LIVE_TARGET_RELATIVE,
        "backup_metadata_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/"
            "controller0.xml.bak.metadata.json"
        ),
        "backup_bak_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/controller0.xml.bak"
        ),
        "sha256_backup_bak": hashlib.sha256(BACKUP_XML.encode("utf-8")).hexdigest(),
        "sha256_before_restore": hashlib.sha256(LIVE_XML.encode("utf-8")).hexdigest(),
        "sha256_after_restore": hashlib.sha256(BACKUP_XML.encode("utf-8")).hexdigest(),
        "pre_restore_backup_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/"
            "controller0.xml.pre_restore.bak"
        ),
        "pre_restore_metadata_relative_path": (
            ".aa/backups/cemu/controller_profile_xml/20260519/"
            "controller0.xml.pre_restore.bak.metadata.json"
        ),
        "audit_log_relative_path": ".aa/audit/cemu/restore_log.jsonl",
        "environmental_proof_hash_matched_metadata": True,
        "accept_environmental_proof_drift": False,
        "warnings": [
            {
                "source": "service",
                "code": status,
                "reason": f"service returned {status}",
            }
        ],
    }


def _response_with_fake_restore_status(tmp_path, monkeypatch, status: str):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result(status),
    )
    return _post_restore(client, payload=payload)


def test_x_scope_missing_returns_403(tmp_path):
    headers = _config_headers()
    headers.pop("x-scope")

    response = _post_restore(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_scope_state_rejected_returns_403(tmp_path):
    headers = _config_headers()
    headers["x-scope"] = "state"

    response = _post_restore(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_missing_and_wrong_x_panel_return_403(tmp_path):
    missing_headers = _config_headers()
    missing_headers.pop("x-panel")
    wrong_headers = _config_headers()
    wrong_headers["x-panel"] = "not-the-wizard"

    assert _post_restore(_client(tmp_path), headers=missing_headers).status_code == 403
    assert _post_restore(_client(tmp_path), headers=wrong_headers).status_code == 403


def test_both_panel_spellings_are_accepted(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result("restored"),
    )
    hyphen_headers = _config_headers()
    hyphen_headers["x-panel"] = "console-wizard"
    underscore_headers = _config_headers()
    underscore_headers["x-panel"] = "console_wizard"

    assert _post_restore(client, headers=hyphen_headers, payload=payload).status_code == 200
    assert _post_restore(client, headers=underscore_headers, payload=payload).status_code == 200


def test_diagnostic_mode_missing_and_false_are_regular_chat(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result("restored"),
    )
    missing_headers = _config_headers()
    missing_headers.pop("x-diagnostic-mode")
    false_headers = _config_headers()
    false_headers["x-diagnostic-mode"] = "false"

    assert _post_restore(client, headers=missing_headers, payload=payload).status_code == 200
    assert _post_restore(client, headers=false_headers, payload=payload).status_code == 200


def test_diagnostic_mode_true_with_whitespace_is_rejected(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result("restored"),
    )
    headers = _config_headers()
    headers["x-diagnostic-mode"] = " TRUE "

    response = _post_restore(client, headers=headers, payload=payload)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_x_device_id_missing_and_empty_return_403(tmp_path):
    missing_headers = _config_headers()
    missing_headers.pop("x-device-id")
    empty_headers = _config_headers()
    empty_headers["x-device-id"] = "   "

    assert _post_restore(_client(tmp_path), headers=missing_headers).status_code == 403
    assert _post_restore(_client(tmp_path), headers=empty_headers).status_code == 403


def test_x_device_id_non_empty_is_accepted(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result("restored"),
    )
    headers = _config_headers()
    headers["x-device-id"] = "cabinet-two"

    response = _post_restore(client, headers=headers, payload=payload)

    assert response.status_code == 200


def test_missing_corr_id_without_body_fallback_returns_403(tmp_path):
    headers = _config_headers()
    headers.pop("x-corr-id")
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    response = _post_restore(_client(tmp_path), headers=headers, payload=payload)

    assert response.status_code == 403


def test_body_correlation_id_fallback_works(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    payload["correlation_id"] = "body-restore-corr"
    headers = _config_headers()
    headers.pop("x-corr-id")
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result("restored"),
    )

    response = _post_restore(client, headers=headers, payload=payload)

    assert response.status_code == 200
    assert response.json()["correlation_id"] == "body-restore-corr"


def test_missing_each_required_field_returns_400(tmp_path):
    base_payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    for field_name in base_payload:
        payload = dict(base_payload)
        payload.pop(field_name)
        response = _post_restore(_client(tmp_path), payload=payload)
        assert response.status_code == 400, field_name


def test_non_string_each_required_field_returns_400(tmp_path):
    base_payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    for field_name in base_payload:
        payload = dict(base_payload)
        payload[field_name] = 123
        response = _post_restore(_client(tmp_path), payload=payload)
        assert response.status_code == 400, field_name


def test_non_bool_accept_environmental_proof_drift_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
        "accept_environmental_proof_drift": "true",
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_unknown_field_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
        "target_path": "relative/target.xml",
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_absolute_path_anywhere_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
        "correlation_id": "C:\\Arcade\\controller0.xml",
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_dot_traversal_metadata_path_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/../evil.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_metadata_path_not_under_cemu_backup_root_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/not-cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_metadata_path_not_metadata_json_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_restore_phrase_in_non_phrase_field_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
        "correlation_id": RESTORE_PHRASE,
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_wrong_phrase_returns_403_and_restore_service_not_called(tmp_path, monkeypatch):
    def forbidden_restore(*args, **kwargs):
        raise AssertionError("Restore service must not run for wrong phrase")

    monkeypatch.setattr(console_wizard, "restore_cemu_controller_profile", forbidden_restore)
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": "WRONG",
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 403
    assert response.json()["route_status"] == "operator_confirmation_phrase_mismatch"


def test_missing_phrase_returns_400(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_empty_phrase_returns_403(tmp_path):
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/a.metadata.json",
        "operator_confirmation_phrase": "",
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 403


def test_restore_phrase_is_absent_from_response(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)
    client = _client(tmp_path)
    payload = _valid_restore_payload(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_cemu_controller_profile",
        lambda *args, **kwargs: _fake_restore_result("restored"),
    )

    response = _post_restore(client, payload=payload)

    assert response.status_code == 200
    assert RESTORE_PHRASE not in json.dumps(response.json())


def test_missing_metadata_file_returns_422_and_restore_service_not_called(
    tmp_path,
    monkeypatch,
):
    def forbidden_restore(*args, **kwargs):
        raise AssertionError("Restore service must not run without metadata")

    monkeypatch.setattr(console_wizard, "restore_cemu_controller_profile", forbidden_restore)
    payload = {
        "backup_metadata_relative_path": ".aa/backups/cemu/missing.metadata.json",
        "operator_confirmation_phrase": RESTORE_PHRASE,
    }

    response = _post_restore(_client(tmp_path), payload=payload)

    assert response.status_code == 422
    assert response.json()["route_status"] == "backup_metadata_missing"


def test_backup_schema_mismatch_returns_422(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch)
    target_path, _ = _write_happy_path_fixture(tmp_path)
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=target_path,
        backup_schema="wrong_schema",
    )

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 422
    assert response.json()["route_status"] == "backup_schema_mismatch"


def test_unsupported_config_kind_returns_422(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch)
    _write_cemu_environment(tmp_path)
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=settings_path,
        backup_bytes=b"<settings />\n",
        config_kind="cemu_settings",
    )

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 422
    assert response.json()["route_status"] == "unsupported_config_kind"


def test_backup_bak_missing_or_corrupt_returns_422(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch)
    _, metadata_path = _write_happy_path_fixture(tmp_path)
    _backup_bak_path(tmp_path).unlink()

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 422
    assert response.json()["route_status"] == "backup_bak_missing_or_corrupt"


def test_target_not_cemu_controller_profile_returns_422(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch)
    _write_cemu_environment(tmp_path)
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    metadata_path = _write_backup_metadata(
        tmp_path,
        target_path=settings_path,
        backup_bytes=BACKUP_XML.encode("utf-8"),
    )

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 422
    assert response.json()["route_status"] == "target_not_cemu_controller_profile"


def test_valid_metadata_from_i35_backup_create_is_accepted(tmp_path, monkeypatch):
    _force_backup_create_proofs(monkeypatch)
    target_path = _write_cemu_environment(tmp_path, target_text=BACKUP_XML)
    client = _client(tmp_path)
    preview_response = client.post(PREVIEW_ROUTE, headers=_state_headers(), json={})
    preview_fingerprints = preview_response.json()["fingerprints"]
    backup_response = client.post(
        BACKUP_CREATE_ROUTE,
        headers=_config_headers(),
        json={
            "preview_fingerprint": preview_fingerprints["preview_fingerprint"],
            "target_identity_hash": preview_fingerprints["target_identity_hash"],
            "operator_confirmation_phrase": BACKUP_PHRASE,
        },
    )
    target_path.write_text(LIVE_XML, encoding="utf-8")
    metadata_relative_path = backup_response.json()["backup_artifact"][
        "metadata_relative_path"
    ]

    response = _post_restore(
        client,
        payload={
            "backup_metadata_relative_path": metadata_relative_path,
            "operator_confirmation_phrase": RESTORE_PHRASE,
        },
    )

    assert backup_response.status_code == 200
    assert response.status_code == 200
    assert response.json()["route_status"] == "restored"


def test_cemu_running_returns_409_and_no_write(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch, running_state=True)
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_text(encoding="utf-8")

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 409
    assert response.json()["route_status"] == "cemu_process_not_dead"
    assert target_path.read_text(encoding="utf-8") == before


def test_cemu_exe_started_during_restore_returns_409(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    proofs = [
        _fixed_proof(False, "restore-proof-hash"),
        _fixed_proof(True, "restore-proof-hash"),
    ]

    def proof_sequence(*args, **kwargs):
        if proofs:
            return proofs.pop(0)
        return _fixed_proof(True, "restore-proof-hash")

    monkeypatch.setattr(cemu_restore, "build_cemu_environmental_proof", proof_sequence)

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 409
    assert response.json()["route_status"] == "cemu_exe_started_during_restore"
    assert target_path.read_text(encoding="utf-8") == LIVE_XML


def test_proof_drift_without_acceptance_returns_409(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch, proof_hash="fresh-proof-hash")
    _, metadata_path = _write_happy_path_fixture(tmp_path, proof_hash="stale-proof")

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    assert response.status_code == 409
    assert response.json()["route_status"] == "environmental_proof_drifted"


def test_proof_drift_with_acceptance_returns_200_with_warning(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch, proof_hash="fresh-proof-hash")
    _, metadata_path = _write_happy_path_fixture(tmp_path, proof_hash="stale-proof")

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(
            tmp_path,
            metadata_path=metadata_path,
            accept_environmental_proof_drift=True,
        ),
    )

    body = response.json()
    assert response.status_code == 200
    assert body["route_status"] == "restored"
    assert any(w["code"] == "environmental_proof_drifted" for w in body["warnings"])


def test_service_status_restored_returns_200_success_true(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(tmp_path, monkeypatch, "restored")

    assert response.status_code == 200
    assert response.json()["success"] is True


def test_service_status_restored_but_audit_log_failed_returns_200_with_warning(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "restored_but_audit_log_failed",
    )

    body = response.json()
    assert response.status_code == 200
    assert body["success"] is True
    assert any(w["code"] == "restored_but_audit_log_failed" for w in body["warnings"])


def test_service_status_post_restore_hash_mismatch_returns_500_loud_warning(
    tmp_path,
    monkeypatch,
):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "post_restore_hash_mismatch",
    )

    body = response.json()
    assert response.status_code == 500
    assert body["success"] is False
    assert any(w["code"] == "post_restore_hash_mismatch" for w in body["warnings"])


def test_service_status_pre_restore_backup_failed_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "pre_restore_backup_failed",
    )

    assert response.status_code == 500


def test_service_status_temp_path_already_exists_returns_409(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "temp_path_already_exists",
    )

    assert response.status_code == 409


def test_service_status_temp_path_wrong_parent_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "temp_path_wrong_parent",
    )

    assert response.status_code == 500


def test_service_status_temp_path_outside_drive_root_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "temp_path_outside_drive_root",
    )

    assert response.status_code == 500


def test_service_status_temp_write_failed_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "temp_write_failed",
    )

    assert response.status_code == 500


def test_service_status_replace_failed_returns_500(tmp_path, monkeypatch):
    response = _response_with_fake_restore_status(
        tmp_path,
        monkeypatch,
        "replace_failed",
    )

    assert response.status_code == 500


def test_service_exception_returns_500_service_error(tmp_path, monkeypatch):
    _write_happy_path_fixture(tmp_path)

    def failing_restore(*args, **kwargs):
        raise RuntimeError("restore exploded")

    monkeypatch.setattr(console_wizard, "restore_cemu_controller_profile", failing_restore)

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path),
    )

    assert response.status_code == 500
    assert response.json()["route_status"] == "service_error"


def test_happy_path_restores_target_creates_pre_restore_backup_and_audit_line(
    tmp_path,
    monkeypatch,
):
    _force_restore_proof(monkeypatch)
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    metadata_before = metadata_path.read_bytes()

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path, metadata_path=metadata_path),
    )

    body = response.json()
    audit_lines = _restore_audit_log_path(tmp_path).read_text(encoding="utf-8").splitlines()
    assert response.status_code == 200
    assert body["success"] is True
    assert body["route_status"] == "restored"
    assert target_path.read_text(encoding="utf-8") == BACKUP_XML
    assert Path(body["restored"]["pre_restore_backup_path"]).read_text(
        encoding="utf-8"
    ) == LIVE_XML
    assert len(audit_lines) == 1
    assert metadata_path.read_bytes() == metadata_before
    assert body["pre_restore_reference"]["pre_restore_backup_relative_path"]
    assert body["safety"] == _expected_safety()
    assert body["next_recommended_action"] == NEXT_ACTION


def test_i5_route_source_contains_write_gate_and_restore_service_call():
    route_source = inspect.getsource(console_wizard.cemu_controller_profile_restore)

    assert "_require_cemu_controller_profile_write_route_gate" in route_source
    assert "restore_cemu_controller_profile" in route_source


def test_i5_route_source_does_not_call_apply_backup_shell_or_process_helpers():
    route_source = inspect.getsource(console_wizard.cemu_controller_profile_restore)
    normalized_route_source = route_source.replace(" ", "")

    assert "apply_cemu_controller_profile" not in route_source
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


def test_top_level_route_fields_contain_no_drive_absolute_strings(tmp_path, monkeypatch):
    _force_restore_proof(monkeypatch)
    _write_happy_path_fixture(tmp_path)

    response = _post_restore(
        _client(tmp_path),
        payload=_valid_restore_payload(tmp_path),
    )

    root_text = str(tmp_path.resolve())
    for key, value in response.json().items():
        if key == "restored":
            continue
        if isinstance(value, str):
            assert not value.startswith(root_text)
