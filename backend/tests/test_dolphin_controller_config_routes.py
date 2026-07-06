import ast
import inspect
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.routers.console_wizard as console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


BASE_GCPAD_TEXT = (
    "[GCPad1]\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
)


def _gcpad_path(root: Path) -> Path:
    return (
        root
        / "Emulators"
        / "Dolphin Tri-Force"
        / "User"
        / "Config"
        / "GCPadNew.ini"
    )


def _write_gcpad(root: Path, text: str = BASE_GCPAD_TEXT) -> Path:
    path = _gcpad_path(root)
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def _client(root: Path) -> TestClient:
    app = FastAPI()
    app.state.drive_root = root
    app.state.manifest = {"sanctioned_paths": ["emulators", ".aa"]}
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _headers(**overrides) -> dict:
    headers = {
        "x-scope": "state",
        "x-panel": "console-wizard",
        "x-diagnostic-mode": "false",
        "x-corr-id": "route-corr",
    }
    headers.update(overrides)
    return headers


def _apply_headers(**overrides) -> dict:
    headers = _headers(**{"x-scope": "config", "x-device-id": "cabinet-1"})
    headers.update(overrides)
    return headers


def _payload(**overrides) -> dict:
    payload = {
        "desired_bindings_by_section": {
            "GCPad1": {
                "Buttons/A": "`Button 1`",
            }
        }
    }
    payload.update(overrides)
    return payload


def _post_preview(client: TestClient, *, headers=None, payload=None):
    return client.post(
        "/api/local/console_wizard/dolphin/gcpadnew/preview",
        headers=headers or _headers(),
        json=payload if payload is not None else _payload(),
    )


def _post_apply(client: TestClient, *, headers=None, payload=None):
    return client.post(
        "/api/local/console_wizard/dolphin/gcpadnew/apply",
        headers=headers or _apply_headers(),
        json=payload if payload is not None else _apply_payload(client),
    )


def _post_restore(client: TestClient, *, headers=None, payload=None):
    return client.post(
        "/api/local/console_wizard/dolphin/gcpadnew/restore",
        headers=headers or _apply_headers(),
        json=payload if payload is not None else _restore_payload(),
    )


def _apply_payload(client: TestClient, **overrides) -> dict:
    desired = overrides.pop("desired_bindings_by_section", _payload()["desired_bindings_by_section"])
    preview_response = _post_preview(
        client,
        payload={"desired_bindings_by_section": desired},
    )
    assert preview_response.status_code == 200
    preview = preview_response.json()
    payload = {
        "desired_bindings_by_section": desired,
        "confirmation": "APPLY DOLPHIN GCPADNEW",
        "preview_hash": preview["preview_hash"],
        "expected_target_hash": preview["target_hash"],
        "expected_proposed_hash": preview["proposed_hash"],
        "expected_diff_hash": preview["diff_hash"],
    }
    payload.update(overrides)
    return payload


def _restore_payload(**overrides) -> dict:
    payload = {
        "target_path": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini",
        "backup_path": (
            ".aa/backups/dolphin/gcpadnew/20260517/"
            "20260517T123456000000Z_restore_GCPadNew.ini.bak"
        ),
        "backup_metadata_path": (
            ".aa/backups/dolphin/gcpadnew/20260517/"
            "20260517T123456000000Z_restore_GCPadNew.ini.bak.metadata.json"
        ),
        "confirmation": "RESTORE DOLPHIN GCPADNEW",
    }
    payload.update(overrides)
    return payload


def _fake_apply_result(
    status: str,
    *,
    write_completed: bool = False,
    rollback_available: bool = False,
) -> dict:
    rollback = {
        "available": rollback_available,
        "backup_path": "backup.bak" if rollback_available else None,
        "backup_metadata_path": "backup.bak.metadata.json" if rollback_available else None,
        "target_path": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
        if rollback_available
        else None,
        "instruction": "Restore backup_path to target_path after revalidating both paths."
        if rollback_available
        else None,
    }
    return {
        "status": status,
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "write_completed": write_completed,
        "warnings": [],
        "rollback": rollback,
        "validation": {"status": "passed" if status == "applied" else "not_run"},
    }


def _fake_restore_result(
    status: str,
    *,
    write_completed: bool = False,
    rollback_available: bool = False,
) -> dict:
    rollback = {
        "available": rollback_available,
        "backup_path": "pre-restore.bak" if rollback_available else None,
        "backup_metadata_path": (
            "pre-restore.bak.metadata.json" if rollback_available else None
        ),
        "target_path": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
        if rollback_available
        else None,
        "instruction": (
            "Restore pre_restore_backup_path to target_path after revalidating both paths."
            if rollback_available
            else None
        ),
    }
    return {
        "status": status,
        "emulator": "dolphin",
        "config_type": "gcpadnew_ini",
        "write_completed": write_completed,
        "warnings": [],
        "rollback": rollback,
        "pre_restore_backup_path": "pre-restore.bak" if rollback_available else None,
        "pre_restore_backup_metadata_path": (
            "pre-restore.bak.metadata.json" if rollback_available else None
        ),
        "validation": {"status": "passed" if status == "restored" else "not_run"},
    }


def test_dolphin_preview_route_succeeds_with_console_wizard_panel(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["route_status"] == "ok"
    assert data["service_status"] == "proposed"
    assert data["correlation_id"] == "route-corr"
    assert data["confirmation_phrase_for_apply"] == "APPLY DOLPHIN GCPADNEW"
    assert data["preview"]["status"] == "proposed"
    assert data["preview"]["chosen_path"] == (
        "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini"
    )
    assert data["safety"] == {
        "route_gate": "console_wizard_dolphin_gcpadnew",
        "route_read_only": True,
        "writes_live_config": False,
        "creates_backup": False,
        "appends_log": False,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "state",
        "expands_live_write_domain_ids": False,
    }


def test_dolphin_preview_route_accepts_console_wizard_underscore_panel(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path), headers=_headers(**{"x-panel": "console_wizard"}))

    assert response.status_code == 200
    assert response.json()["service_status"] == "proposed"


def test_dolphin_preview_route_rejects_wrong_scope(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path), headers=_headers(**{"x-scope": "config"}))

    assert response.status_code == 403
    assert "x-scope" in response.json()["detail"]


def test_dolphin_preview_route_rejects_wrong_panel(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path), headers=_headers(**{"x-panel": "controller"}))

    assert response.status_code == 403
    assert "x-panel" in response.json()["detail"]


@pytest.mark.parametrize("header_value", [None, "false"])
def test_dolphin_preview_route_accepts_regular_chat_diagnostic_mode(
    tmp_path,
    header_value,
):
    _write_gcpad(tmp_path)
    headers = _headers()
    if header_value is None:
        headers.pop("x-diagnostic-mode")
    else:
        headers["x-diagnostic-mode"] = header_value

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 200


@pytest.mark.parametrize("header_value", ["1", "TRUE "])
def test_dolphin_preview_route_rejects_truthy_diagnostic_mode(
    tmp_path,
    header_value,
):
    _write_gcpad(tmp_path)
    headers = _headers(**{"x-diagnostic-mode": header_value})

    response = _post_preview(_client(tmp_path), headers=headers)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_dolphin_preview_route_rejects_missing_desired_bindings(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path), payload={})

    assert response.status_code == 400
    assert "desired_bindings_by_section" in response.json()["detail"]


def test_dolphin_preview_route_returns_hash_fields(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    data = response.json()
    assert len(data["preview_hash"]) == 64
    assert len(data["target_hash"]) == 64
    assert len(data["proposed_hash"]) == 64
    assert len(data["diff_hash"]) == 64
    assert data["confirmation_phrase_for_apply"] == "APPLY DOLPHIN GCPADNEW"


def test_dolphin_preview_route_calls_only_slice_d_preview_helper(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    calls = []

    def fake_preview(drive_root, desired_bindings_by_section, **kwargs):
        calls.append(
            {
                "drive_root": Path(drive_root),
                "desired": desired_bindings_by_section,
                "kwargs": kwargs,
            }
        )
        return {
            "status": "proposed",
            "chosen_path": "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini",
            "source_file": {"content_sha256": "target-hash"},
            "proposal": {"proposed_text": "[GCPad1]\n"},
            "diff": {"text": "diff\n"},
            "warnings": [],
        }

    monkeypatch.setattr(
        console_wizard,
        "preview_dolphin_controller_config_changes",
        fake_preview,
    )

    response = _post_preview(
        _client(tmp_path),
        payload={
            **_payload(),
            "additional_candidate_paths": ["must/not/be/forwarded"],
        },
    )

    assert response.status_code == 200
    assert len(calls) == 1
    assert calls[0]["drive_root"] == tmp_path
    assert calls[0]["desired"] == _payload()["desired_bindings_by_section"]
    assert calls[0]["kwargs"] == {}


def test_dolphin_preview_route_is_read_only(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)

    def fail_if_write_or_create(*args, **kwargs):
        raise AssertionError("Dolphin preview route must not write or create files")

    monkeypatch.setattr(Path, "write_text", fail_if_write_or_create)
    monkeypatch.setattr(Path, "write_bytes", fail_if_write_or_create)
    monkeypatch.setattr(Path, "mkdir", fail_if_write_or_create)

    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    data = response.json()
    assert data["safety"]["route_read_only"] is True
    assert data["safety"]["writes_live_config"] is False
    assert data["safety"]["creates_backup"] is False
    assert data["safety"]["appends_log"] is False


def test_dolphin_route_family_contains_only_preview_apply_and_restore(tmp_path):
    client = _client(tmp_path)
    route_paths = {
        getattr(route, "path", "")
        for route in client.app.routes
    }
    dolphin_paths = {
        path for path in route_paths if "/dolphin/gcpadnew" in path
    }

    assert dolphin_paths == {
        "/api/local/console_wizard/dolphin/gcpadnew/preview",
        "/api/local/console_wizard/dolphin/gcpadnew/apply",
        "/api/local/console_wizard/dolphin/gcpadnew/restore",
    }


def test_dolphin_apply_route_accepts_correct_gates_and_calls_e3a(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    calls = []

    def fake_apply(drive_root, desired_bindings_by_section, **kwargs):
        calls.append(
            {
                "drive_root": Path(drive_root),
                "desired": desired_bindings_by_section,
                "kwargs": kwargs,
            }
        )
        return _fake_apply_result("applied", write_completed=True, rollback_available=True)

    monkeypatch.setattr(console_wizard, "apply_dolphin_controller_config_changes", fake_apply)

    response = _post_apply(
        client,
        payload=_apply_payload(
            client,
            correlation_id="apply-corr",
            operator_id="operator-1",
        ),
        headers=_apply_headers(**{"x-corr-id": "apply-corr"}),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["route_status"] == "applied"
    assert data["service_status"] == "applied"
    assert data["write_completed"] is True
    assert data["rollback_available"] is True
    assert data["safety"] == {
        "route_gate": "console_wizard_dolphin_gcpadnew",
        "route_read_only": False,
        "writes_live_config": True,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_confirmation_phrase": True,
        "requires_preview_fingerprint": True,
        "expands_live_write_domain_ids": False,
    }
    assert calls == [
        {
            "drive_root": tmp_path,
            "desired": _payload()["desired_bindings_by_section"],
            "kwargs": {"correlation_id": "apply-corr", "operator_id": "operator-1"},
        }
    ]


def test_dolphin_apply_route_rejects_state_scope_before_e3a(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, headers=_headers())

    assert response.status_code == 403
    assert "x-scope" in response.json()["detail"]


def test_dolphin_apply_route_rejects_wrong_panel_before_e3a(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, headers=_apply_headers(**{"x-panel": "controller"}))

    assert response.status_code == 403
    assert "x-panel" in response.json()["detail"]


@pytest.mark.parametrize("header_value", ["1", "TRUE "])
def test_dolphin_apply_route_rejects_truthy_diagnostic_mode_before_e3a(
    tmp_path,
    monkeypatch,
    header_value,
):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    headers = _apply_headers()
    headers["x-diagnostic-mode"] = header_value
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, headers=headers)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_dolphin_apply_route_rejects_missing_x_device_id_before_e3a(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    headers = _apply_headers()
    headers.pop("x-device-id")
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, headers=headers)

    assert response.status_code == 403
    assert "x-device-id" in response.json()["detail"]


def test_dolphin_apply_route_rejects_missing_confirmation_before_e3a(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client)
    payload.pop("confirmation")
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, payload=payload)

    assert response.status_code == 403
    assert "confirmation" in response.json()["detail"]


@pytest.mark.parametrize("confirmation", ["apply dolphin gcpadnew", "APPLY DOLPHIN GCPADNEW!"])
def test_dolphin_apply_route_rejects_wrong_confirmation_before_e3a(
    tmp_path,
    monkeypatch,
    confirmation,
):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client, confirmation=confirmation)
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, payload=payload)

    assert response.status_code == 403
    assert "confirmation" in response.json()["detail"]


def test_dolphin_apply_route_rejects_missing_preview_hash_before_e3a(tmp_path, monkeypatch):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client)
    payload.pop("preview_hash")
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, payload=payload)

    assert response.status_code == 400
    assert "preview_hash" in response.json()["detail"]


@pytest.mark.parametrize(
    ("payload_field", "mismatch_name"),
    [
        ("expected_target_hash", "target_hash"),
        ("expected_proposed_hash", "proposed_hash"),
        ("expected_diff_hash", "diff_hash"),
        ("preview_hash", "preview_hash"),
    ],
)
def test_dolphin_apply_route_rejects_hash_mismatch_before_e3a(
    tmp_path,
    monkeypatch,
    payload_field,
    mismatch_name,
):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client)
    payload[payload_field] = "wrong"
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(client, payload=payload)

    assert response.status_code == 409
    data = response.json()
    assert data["route_status"] == "conflict"
    assert data["apply"] is None
    assert data["write_completed"] is False
    assert mismatch_name in data["fingerprint"]["mismatches"]
    assert data["next_recommended_action"] == "refresh_preview_before_apply"


def test_dolphin_apply_route_rejects_mismatched_correlation_ids_before_e3a(
    tmp_path,
    monkeypatch,
):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    payload = _apply_payload(client, correlation_id="body-corr")
    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: pytest.fail("E3A must not be called"),
    )

    response = _post_apply(
        client,
        payload=payload,
        headers=_apply_headers(**{"x-corr-id": "header-corr"}),
    )

    assert response.status_code == 400
    assert "correlation_id" in response.json()["detail"]


def test_dolphin_apply_route_uses_x_device_id_as_default_operator_id(
    tmp_path,
    monkeypatch,
):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    calls = []

    def fake_apply(drive_root, desired_bindings_by_section, **kwargs):
        calls.append(kwargs)
        return _fake_apply_result("applied", write_completed=True, rollback_available=True)

    monkeypatch.setattr(console_wizard, "apply_dolphin_controller_config_changes", fake_apply)

    response = _post_apply(
        client,
        payload=_apply_payload(client),
        headers=_apply_headers(**{"x-device-id": "cabinet-default-op"}),
    )

    assert response.status_code == 200
    assert calls[0]["operator_id"] == "cabinet-default-op"
    assert calls[0]["correlation_id"] == "route-corr"


@pytest.mark.parametrize(
    ("service_status", "http_status", "route_status", "success", "write_completed"),
    [
        ("applied", 200, "applied", True, True),
        ("no_changes", 200, "no_changes", True, False),
        ("rejected", 422, "rejected", False, False),
        ("backup_failed", 200, "service_failed", False, False),
        ("write_failed", 200, "service_failed", False, False),
        ("validation_failed", 200, "service_failed", False, True),
        ("log_failed", 200, "service_failed", False, True),
    ],
)
def test_dolphin_apply_route_surfaces_e3a_statuses(
    tmp_path,
    monkeypatch,
    service_status,
    http_status,
    route_status,
    success,
    write_completed,
):
    _write_gcpad(tmp_path)
    client = _client(tmp_path)
    rollback_available = write_completed

    monkeypatch.setattr(
        console_wizard,
        "apply_dolphin_controller_config_changes",
        lambda *args, **kwargs: _fake_apply_result(
            service_status,
            write_completed=write_completed,
            rollback_available=rollback_available,
        ),
    )

    response = _post_apply(client, payload=_apply_payload(client))

    assert response.status_code == http_status
    data = response.json()
    assert data["success"] is success
    assert data["route_status"] == route_status
    assert data["service_status"] == service_status
    assert data["write_completed"] is write_completed
    assert data["rollback_available"] is rollback_available
    if write_completed and service_status != "applied":
        assert any("Live write completed" in warning["reason"] for warning in data["warnings"])
        assert data["rollback_reference"]["available"] is True


def test_dolphin_restore_route_accepts_correct_gates_and_calls_e3b(tmp_path, monkeypatch):
    client = _client(tmp_path)
    calls = []

    def fake_restore(drive_root, **kwargs):
        calls.append({"drive_root": Path(drive_root), "kwargs": kwargs})
        return _fake_restore_result(
            "restored",
            write_completed=True,
            rollback_available=True,
        )

    monkeypatch.setattr(console_wizard, "restore_dolphin_gcpadnew_backup", fake_restore)

    response = _post_restore(
        client,
        payload=_restore_payload(
            correlation_id="restore-corr",
            operator_id="operator-restore",
        ),
        headers=_apply_headers(**{"x-corr-id": "restore-corr"}),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["route_status"] == "restored"
    assert data["service_status"] == "restored"
    assert data["write_completed"] is True
    assert data["rollback_available"] is True
    assert data["pre_restore_backup_path"] == "pre-restore.bak"
    assert data["pre_restore_backup_metadata_path"] == "pre-restore.bak.metadata.json"
    assert data["safety"] == {
        "route_gate": "console_wizard_dolphin_gcpadnew",
        "route_read_only": False,
        "writes_live_config": True,
        "requires_diagnostic_mode": False,
        "requires_regular_chat": True,
        "requires_scope": "config",
        "requires_confirmation_phrase": True,
        "requires_backup_metadata_path": True,
        "uses_restore_helper": "dolphin_controller_config_restore_v1",
        "expands_live_write_domain_ids": False,
    }
    assert calls == [
        {
            "drive_root": tmp_path,
            "kwargs": {
                "target_path": _restore_payload()["target_path"],
                "backup_path": _restore_payload()["backup_path"],
                "backup_metadata_path": _restore_payload()["backup_metadata_path"],
                "correlation_id": "restore-corr",
                "operator_id": "operator-restore",
            },
        }
    ]


def test_dolphin_restore_route_accepts_console_wizard_underscore_panel(tmp_path, monkeypatch):
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: _fake_restore_result("restored", write_completed=True),
    )

    response = _post_restore(client, headers=_apply_headers(**{"x-panel": "console_wizard"}))

    assert response.status_code == 200
    assert response.json()["service_status"] == "restored"


def test_dolphin_restore_route_rejects_state_scope_before_e3b(tmp_path, monkeypatch):
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, headers=_headers())

    assert response.status_code == 403
    assert "x-scope" in response.json()["detail"]


def test_dolphin_restore_route_rejects_wrong_panel_before_e3b(tmp_path, monkeypatch):
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, headers=_apply_headers(**{"x-panel": "controller"}))

    assert response.status_code == 403
    assert "x-panel" in response.json()["detail"]


@pytest.mark.parametrize("header_value", ["1", "TRUE "])
def test_dolphin_restore_route_rejects_truthy_diagnostic_mode_before_e3b(
    tmp_path,
    monkeypatch,
    header_value,
):
    client = _client(tmp_path)
    headers = _apply_headers()
    headers["x-diagnostic-mode"] = header_value
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, headers=headers)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_dolphin_restore_route_rejects_missing_x_device_id_before_e3b(
    tmp_path,
    monkeypatch,
):
    client = _client(tmp_path)
    headers = _apply_headers()
    headers.pop("x-device-id")
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, headers=headers)

    assert response.status_code == 403
    assert "x-device-id" in response.json()["detail"]


def test_dolphin_restore_route_rejects_missing_correlation_id_before_e3b(
    tmp_path,
    monkeypatch,
):
    client = _client(tmp_path)
    headers = _apply_headers()
    headers.pop("x-corr-id")
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, headers=headers)

    assert response.status_code == 403
    assert "x-corr-id" in response.json()["detail"]


def test_dolphin_restore_route_rejects_mismatched_correlation_ids_before_e3b(
    tmp_path,
    monkeypatch,
):
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(
        client,
        payload=_restore_payload(correlation_id="body-corr"),
        headers=_apply_headers(**{"x-corr-id": "header-corr"}),
    )

    assert response.status_code == 400
    assert "correlation_id" in response.json()["detail"]


def test_dolphin_restore_route_rejects_missing_confirmation_before_e3b(
    tmp_path,
    monkeypatch,
):
    client = _client(tmp_path)
    payload = _restore_payload()
    payload.pop("confirmation")
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, payload=payload)

    assert response.status_code == 403
    assert "confirmation" in response.json()["detail"]


def test_dolphin_restore_route_rejects_non_object_body_before_e3b(
    tmp_path,
    monkeypatch,
):
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, payload=["not", "an", "object"])

    assert response.status_code == 400
    assert "JSON object body" in response.json()["detail"]


@pytest.mark.parametrize(
    "confirmation",
    ["restore dolphin gcpadnew", "RESTORE DOLPHIN GCPADNEW!"],
)
def test_dolphin_restore_route_rejects_wrong_confirmation_before_e3b(
    tmp_path,
    monkeypatch,
    confirmation,
):
    client = _client(tmp_path)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(
        client,
        payload=_restore_payload(confirmation=confirmation),
    )

    assert response.status_code == 403
    assert "confirmation" in response.json()["detail"]


@pytest.mark.parametrize("field_name", ["target_path", "backup_path", "backup_metadata_path"])
def test_dolphin_restore_route_rejects_missing_required_path_fields_before_e3b(
    tmp_path,
    monkeypatch,
    field_name,
):
    client = _client(tmp_path)
    payload = _restore_payload()
    payload.pop(field_name)
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: pytest.fail("E3B must not be called"),
    )

    response = _post_restore(client, payload=payload)

    assert response.status_code == 400
    assert field_name in response.json()["detail"]


def test_dolphin_restore_route_uses_x_device_id_as_default_operator_id(
    tmp_path,
    monkeypatch,
):
    client = _client(tmp_path)
    calls = []

    def fake_restore(*args, **kwargs):
        calls.append(kwargs)
        return _fake_restore_result("restored", write_completed=True)

    monkeypatch.setattr(console_wizard, "restore_dolphin_gcpadnew_backup", fake_restore)

    response = _post_restore(
        client,
        headers=_apply_headers(**{"x-device-id": "cabinet-restore-op"}),
    )

    assert response.status_code == 200
    assert calls[0]["operator_id"] == "cabinet-restore-op"
    assert calls[0]["correlation_id"] == "route-corr"


@pytest.mark.parametrize(
    ("service_status", "http_status", "route_status", "success", "write_completed"),
    [
        ("restored", 200, "restored", True, True),
        ("rejected", 422, "rejected", False, False),
        ("backup_missing", 404, "backup_missing", False, False),
        ("metadata_mismatch", 422, "metadata_mismatch", False, False),
        ("pre_restore_backup_failed", 200, "service_failed", False, False),
        ("write_failed", 200, "service_failed", False, False),
        ("validation_failed", 200, "service_failed", False, True),
        ("log_failed", 200, "service_failed", False, True),
    ],
)
def test_dolphin_restore_route_surfaces_e3b_statuses(
    tmp_path,
    monkeypatch,
    service_status,
    http_status,
    route_status,
    success,
    write_completed,
):
    client = _client(tmp_path)
    rollback_available = write_completed
    monkeypatch.setattr(
        console_wizard,
        "restore_dolphin_gcpadnew_backup",
        lambda *args, **kwargs: _fake_restore_result(
            service_status,
            write_completed=write_completed,
            rollback_available=rollback_available,
        ),
    )

    response = _post_restore(client)

    assert response.status_code == http_status
    data = response.json()
    assert data["success"] is success
    assert data["route_status"] == route_status
    assert data["service_status"] == service_status
    assert data["write_completed"] is write_completed
    assert data["rollback_available"] is rollback_available
    assert data["pre_restore_backup_path"] == (
        "pre-restore.bak" if rollback_available else None
    )
    assert data["pre_restore_backup_metadata_path"] == (
        "pre-restore.bak.metadata.json" if rollback_available else None
    )
    if write_completed and service_status != "restored":
        assert any("Live restore write completed" in warning["reason"] for warning in data["warnings"])
        assert data["rollback_reference"]["available"] is True


def test_dolphin_preview_route_source_has_no_forbidden_imports_or_coupling():
    source_path = Path(console_wizard.__file__)
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_modules = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    route_sources = "\n".join(
        inspect.getsource(item)
        for item in [
            console_wizard._require_dolphin_preview_route_gate,
            console_wizard._require_dolphin_apply_route_gate,
            console_wizard._dolphin_preview_desired_bindings,
            console_wizard._dolphin_route_correlation_id,
            console_wizard._dolphin_apply_correlation_id,
            console_wizard._sha256_text,
            console_wizard._canonical_json_hash,
            console_wizard._dolphin_preview_chosen_path,
            console_wizard._dolphin_preview_fingerprint,
            console_wizard._dolphin_preview_route_response,
            console_wizard._dolphin_apply_request_fields,
            console_wizard._dolphin_apply_operator_id,
            console_wizard._dolphin_apply_fingerprint_conflict,
            console_wizard._dolphin_apply_route_safety,
            console_wizard._dolphin_apply_conflict_response,
            console_wizard._dolphin_apply_route_response,
            console_wizard._required_non_empty_string,
            console_wizard._dolphin_restore_payload,
            console_wizard._dolphin_restore_request_fields,
            console_wizard._dolphin_restore_route_safety,
            console_wizard._dolphin_restore_route_status,
            console_wizard._dolphin_restore_http_status,
            console_wizard._dolphin_restore_next_action,
            console_wizard._dolphin_restore_route_response,
            console_wizard.dolphin_gcpadnew_preview,
            console_wizard.dolphin_gcpadnew_apply,
            console_wizard.dolphin_gcpadnew_restore,
        ]
    )

    assert "backend.services.dolphin_controller_config_preview" in imported_modules
    assert "backend.services.dolphin_controller_config_apply" in imported_modules
    assert "backend.services.dolphin_controller_config_restore" in imported_modules
    assert "backend.routers.config_ops" not in imported_modules
    assert "backend.services.backup" not in imported_modules
    assert not any("adapter" in module for module in imported_modules)
    assert "create_dolphin_gcpadnew_backup" not in source
    assert "append_dolphin_gcpadnew_apply_log" not in source
    assert "additional_candidate_paths" not in route_sources
    assert "controls.json" not in route_sources
    assert "gamepad_preferences.json" not in route_sources
    assert "generate_configs(" not in route_sources
    assert "config_ops" not in route_sources
    assert "frontend" not in route_sources
    assert "LIVE_WRITE_DOMAIN_IDS" not in route_sources
    assert "restore_dolphin_gcpadnew_backup" in route_sources


def test_dolphin_preview_route_does_not_expand_live_write_domains(tmp_path):
    _write_gcpad(tmp_path)
    response = _post_preview(_client(tmp_path))

    assert response.status_code == 200
    assert response.json()["safety"]["expands_live_write_domain_ids"] is False
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
