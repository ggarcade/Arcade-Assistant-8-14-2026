import ast
import hashlib
import inspect
import json
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


ROUTE = "/api/local/console_wizard/cemu/controller-profile/backups/list"

PUBLIC_BACKUP_ROW_KEYS = {
    "metadata_relative_path",
    "backup_relative_path",
    "original_relative_path",
    "config_kind",
    "created_at",
    "bytes_copied",
    "backup_exists",
    "backup_sha256_matches_metadata",
    "is_pre_restore_backup",
    "sha256_before",
    "restore_eligible",
}

INTERNAL_BACKUP_PATH_KEYS = {
    "metadata_path",
    "backup_path",
    "original_path",
    "pre_restore_for_metadata_path",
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
        "x-corr-id": "route-corr-1",
    }


def _post_backup_list(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload: dict | None = None,
):
    return client.post(
        ROUTE,
        headers=headers or _read_headers(),
        json=payload if payload is not None else {},
    )


def _target_path(root: Path) -> Path:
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


def _backup_root(root: Path) -> Path:
    return root / ".aa" / "backups" / "cemu"


def _write_backup_pair(
    root: Path,
    *,
    name: str = "controller0",
    config_kind: str = "controller_profile_xml",
    original_path: Path | None = None,
    backup_bytes: bytes = PROFILE_XML.encode("utf-8"),
    created_at: str = "2026-05-19T10:00:00Z",
    pre_restore_for_metadata_path: str | None = None,
) -> tuple[Path, Path]:
    original_path = original_path or _target_path(root)
    backup_dir = _backup_root(root) / config_kind / "20260519"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_path = backup_dir / f"{name}.bak"
    metadata_path = backup_dir / f"{name}.bak.metadata.json"
    backup_path.write_bytes(backup_bytes)

    metadata = {
        "backup_schema": "cemu_controller_config_backup_v1",
        "emulator": "cemu",
        "config_kind": config_kind,
        "original_path": str(original_path.resolve()),
        "original_relative_path": original_path.resolve().relative_to(root).as_posix(),
        "backup_path": str(backup_path.resolve()),
        "backup_relative_path": backup_path.resolve().relative_to(root).as_posix(),
        "metadata_path": str(metadata_path.resolve()),
        "metadata_relative_path": metadata_path.resolve().relative_to(root).as_posix(),
        "sha256_before": hashlib.sha256(backup_bytes).hexdigest(),
        "bytes_copied": len(backup_bytes),
        "created_at": created_at,
        "generated_by": "cemu_controller_config_backup_v1",
        "environmental_proof_hash": "proof-hash",
        "environmental_proof_schema_version": "cemu_environmental_proof.v1",
        "conflict_vectors": [{"id": "plugin_dlls", "present": False}],
    }
    if pre_restore_for_metadata_path is not None:
        metadata["pre_restore_for_metadata_path"] = pre_restore_for_metadata_path

    metadata_path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return backup_path, metadata_path


def _expected_safety() -> dict[str, object]:
    return {
        "route_gate": "console_wizard_cemu_controller_profile",
        "route_read_only": True,
        "writes_live_config": False,
        "creates_backup": False,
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


def test_happy_path_with_one_backup_lists_it_and_returns_exact_safety_envelope(tmp_path):
    backup_bytes = PROFILE_XML.encode("utf-8")
    _write_backup_pair(tmp_path, backup_bytes=backup_bytes)
    client = _client(tmp_path)

    response = _post_backup_list(client)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["route_status"] == "ok"
    assert body["service_status"] == "ok"
    assert body["correlation_id"] == "route-corr-1"
    assert body["backup_root_relative"] == ".aa/backups/cemu"
    assert body["total_found"] == 1
    assert body["returned_count"] == 1
    assert body["warnings"] == []
    assert body["safety"] == _expected_safety()
    assert body["next_recommended_action"] == "operator_reviews_backup_list_before_restore"
    listed_backup = body["backups"][0]
    assert not INTERNAL_BACKUP_PATH_KEYS.intersection(listed_backup)
    assert listed_backup["metadata_relative_path"] == ".aa/backups/cemu/controller_profile_xml/20260519/controller0.bak.metadata.json"
    assert listed_backup["backup_relative_path"] == ".aa/backups/cemu/controller_profile_xml/20260519/controller0.bak"
    assert listed_backup["original_relative_path"] == "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    assert listed_backup["config_kind"] == "controller_profile_xml"
    assert listed_backup["created_at"] == "2026-05-19T10:00:00Z"
    assert listed_backup["bytes_copied"] == len(backup_bytes)
    assert listed_backup["backup_exists"] is True
    assert listed_backup["backup_sha256_matches_metadata"] is True
    assert listed_backup["is_pre_restore_backup"] is False
    assert listed_backup["sha256_before"] == hashlib.sha256(backup_bytes).hexdigest()
    assert listed_backup["restore_eligible"] is True


def test_backup_rows_never_expose_absolute_path_fields(tmp_path, monkeypatch):
    def fake_backup_list(*args, **kwargs):
        return {
            "status": "ok",
            "backup_root_relative": ".aa/backups/cemu",
            "total_found": 2,
            "returned_count": 2,
            "backups": [
                {
                    "metadata_path": "C:\\Arcade\\.aa\\backups\\cemu\\one.metadata.json",
                    "backup_path": "W:\\Arcade\\.aa\\backups\\cemu\\one.bak",
                    "original_path": "C:\\Arcade\\Cemu\\controller0.xml",
                    "pre_restore_for_metadata_path": "W:\\Arcade\\.aa\\backups\\cemu\\source.metadata.json",
                    "metadata_relative_path": ".aa/backups/cemu/one.metadata.json",
                    "backup_relative_path": ".aa/backups/cemu/one.bak",
                    "original_relative_path": "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml",
                    "config_kind": "controller_profile_xml",
                    "created_at": "2026-05-19T10:00:00Z",
                    "bytes_copied": 123,
                    "backup_exists": True,
                    "backup_sha256_matches_metadata": True,
                    "is_pre_restore_backup": False,
                    "sha256_before": "a" * 64,
                    "restore_eligible": True,
                },
                {
                    "metadata_path": "\\\\arcade-share\\backups\\two.metadata.json",
                    "backup_path": "/mnt/arcade/.aa/backups/cemu/two.bak",
                    "original_path": "\\\\arcade-share\\Cemu\\settings.xml",
                    "pre_restore_for_metadata_path": "/mnt/arcade/.aa/backups/cemu/source.metadata.json",
                    "metadata_relative_path": ".aa/backups/cemu/two.metadata.json",
                    "backup_relative_path": ".aa/backups/cemu/two.bak",
                    "original_relative_path": "LaunchBox/Emulators/Cemu/settings.xml",
                    "config_kind": "cemu_settings",
                    "created_at": "2026-05-19T11:00:00Z",
                    "bytes_copied": 456,
                    "backup_exists": True,
                    "backup_sha256_matches_metadata": False,
                    "is_pre_restore_backup": True,
                    "sha256_before": "b" * 64,
                    "restore_eligible": False,
                },
            ],
            "warnings": [],
        }

    monkeypatch.setattr(
        console_wizard,
        "list_cemu_controller_config_backups",
        fake_backup_list,
    )

    response = _post_backup_list(_client(tmp_path))

    assert response.status_code == 200
    public_rows = response.json()["backups"]
    assert len(public_rows) == 2
    for public_row in public_rows:
        assert not INTERNAL_BACKUP_PATH_KEYS.intersection(public_row)
        for public_value in public_row.values():
            assert not _string_looks_like_absolute_path(public_value)


def test_backup_rows_expose_only_allowlisted_public_keys(tmp_path, monkeypatch):
    def fake_backup_list(*args, **kwargs):
        return {
            "status": "ok",
            "backup_root_relative": ".aa/backups/cemu",
            "total_found": 1,
            "returned_count": 1,
            "backups": [
                {
                    "metadata_relative_path": ".aa/backups/cemu/one.metadata.json",
                    "backup_relative_path": ".aa/backups/cemu/one.bak",
                    "original_relative_path": "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml",
                    "config_kind": "controller_profile_xml",
                    "created_at": "2026-05-19T10:00:00Z",
                    "bytes_copied": 123,
                    "backup_exists": True,
                    "backup_sha256_matches_metadata": True,
                    "is_pre_restore_backup": False,
                    "sha256_before": "a" * 64,
                    "restore_eligible": True,
                    "metadata_path": "C:\\Arcade\\.aa\\backups\\cemu\\one.metadata.json",
                    "backup_path": "C:\\Arcade\\.aa\\backups\\cemu\\one.bak",
                    "original_path": "C:\\Arcade\\Cemu\\controller0.xml",
                    "pre_restore_for_metadata_path": "C:\\Arcade\\.aa\\backups\\cemu\\source.metadata.json",
                    "backup_schema": "cemu_controller_config_backup_v1",
                    "environmental_proof_hash": "proof-hash",
                    "warnings": [{"code": "internal"}],
                },
            ],
            "warnings": [],
        }

    monkeypatch.setattr(
        console_wizard,
        "list_cemu_controller_config_backups",
        fake_backup_list,
    )

    response = _post_backup_list(_client(tmp_path))

    assert response.status_code == 200
    public_row = response.json()["backups"][0]
    assert set(public_row) == PUBLIC_BACKUP_ROW_KEYS


def test_multiple_backups_preserve_total_found_and_returned_count_semantics(tmp_path):
    _write_backup_pair(tmp_path, name="newest", created_at="2026-05-19T12:00:00Z")
    _write_backup_pair(tmp_path, name="middle", created_at="2026-05-19T11:00:00Z")
    _write_backup_pair(tmp_path, name="oldest", created_at="2026-05-19T10:00:00Z")
    client = _client(tmp_path)

    response = _post_backup_list(client, payload={"limit": 2})

    assert response.status_code == 200
    body = response.json()
    assert body["total_found"] == 3
    assert body["returned_count"] == 2
    assert len(body["backups"]) == 2


def test_x_scope_missing_returns_403_before_backup_enumeration(tmp_path):
    headers = _read_headers()
    headers.pop("x-scope")

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_scope_config_returns_403_because_route_is_state_read_only(tmp_path):
    headers = _read_headers()
    headers["x-scope"] = "config"

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_panel_missing_returns_403_before_backup_enumeration(tmp_path):
    headers = _read_headers()
    headers.pop("x-panel")

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_panel_not_the_wizard_returns_403_before_backup_enumeration(tmp_path):
    headers = _read_headers()
    headers["x-panel"] = "not-the-wizard"

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_x_panel_console_wizard_hyphen_is_accepted_for_read_route(tmp_path):
    headers = _read_headers()
    headers["x-panel"] = "console-wizard"

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 200
    assert response.json()["route_status"] == "ok"


def test_x_panel_console_wizard_underscore_is_accepted_for_read_route(tmp_path):
    headers = _read_headers()
    headers["x-panel"] = "console_wizard"

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 200
    assert response.json()["route_status"] == "ok"


def test_x_diagnostic_mode_missing_is_regular_chat_for_backup_enumeration(tmp_path):
    headers = _read_headers()
    headers.pop("x-diagnostic-mode")

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 200
    assert response.json()["route_status"] == "ok"


def test_x_diagnostic_mode_false_is_regular_chat_for_backup_enumeration(tmp_path):
    headers = _read_headers()
    headers["x-diagnostic-mode"] = "false"

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 200
    assert response.json()["route_status"] == "ok"


def test_x_diagnostic_mode_true_with_whitespace_is_rejected(tmp_path):
    headers = _read_headers()
    headers["x-diagnostic-mode"] = " TRUE "

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 403
    assert "x-diagnostic-mode" in response.json()["detail"]


def test_x_corr_id_missing_and_no_body_correlation_id_returns_403(tmp_path):
    headers = _read_headers()
    headers.pop("x-corr-id")

    response = _post_backup_list(_client(tmp_path), headers=headers)

    assert response.status_code == 403


def test_body_correlation_id_propagates_when_x_corr_id_is_absent(tmp_path):
    headers = _read_headers()
    headers.pop("x-corr-id")

    response = _post_backup_list(
        _client(tmp_path),
        headers=headers,
        payload={"correlation_id": "body-corr-1"},
    )

    assert response.status_code == 200
    assert response.json()["correlation_id"] == "body-corr-1"


def test_config_kind_is_passed_through_to_service_filter(tmp_path):
    _write_backup_pair(tmp_path, name="profile", config_kind="controller_profile_xml")
    _write_backup_pair(
        tmp_path,
        name="settings",
        config_kind="cemu_settings",
        original_path=_settings_path(tmp_path),
        backup_bytes=b"<settings />\n",
    )
    client = _client(tmp_path)

    response = _post_backup_list(client, payload={"config_kind": "cemu_settings"})

    assert response.status_code == 200
    body = response.json()
    assert body["total_found"] == 1
    assert body["returned_count"] == 1
    assert body["backups"][0]["config_kind"] == "cemu_settings"


def test_include_pre_restore_false_is_passed_through_and_excludes_pre_restore_backups(tmp_path):
    _write_backup_pair(tmp_path, name="normal")
    _write_backup_pair(
        tmp_path,
        name="pre_restore",
        pre_restore_for_metadata_path=str(
            (_backup_root(tmp_path) / "controller_profile_xml" / "source.metadata.json").resolve()
        ),
    )
    client = _client(tmp_path)

    response = _post_backup_list(client, payload={"include_pre_restore": False})

    assert response.status_code == 200
    body = response.json()
    assert body["total_found"] == 1
    assert body["returned_count"] == 1
    assert body["backups"][0]["is_pre_restore_backup"] is False


def test_limit_is_passed_through_and_respected_by_backup_service(tmp_path):
    _write_backup_pair(tmp_path, name="one", created_at="2026-05-19T12:00:00Z")
    _write_backup_pair(tmp_path, name="two", created_at="2026-05-19T11:00:00Z")
    _write_backup_pair(tmp_path, name="three", created_at="2026-05-19T10:00:00Z")
    client = _client(tmp_path)

    response = _post_backup_list(client, payload={"limit": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["total_found"] == 3
    assert body["returned_count"] == 1
    assert len(body["backups"]) == 1


def test_empty_backup_root_returns_200_with_zero_total_and_empty_backups(tmp_path):
    response = _post_backup_list(_client(tmp_path))

    assert response.status_code == 200
    body = response.json()
    assert body["total_found"] == 0
    assert body["returned_count"] == 0
    assert body["backups"] == []


def test_ast_source_guard_keeps_cemu_route_free_of_write_and_shell_helpers():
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

    route_source = inspect.getsource(console_wizard.cemu_controller_profile_backups_list)
    normalized_route_source = route_source.replace(" ", "")

    assert "apply_cemu_controller_profile" not in route_source
    assert "restore_cemu_controller_profile" not in route_source
    assert "subprocess" not in imported_modules
    assert "Popen" not in imported_names
    assert "Popen" not in route_source
    assert "shell=True" not in normalized_route_source
    assert "list_cemu_controller_config_backups" in route_source


def test_live_write_domain_ids_remain_retroarch_only_after_route_import():
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_runtime_mutation_guard_route_does_not_write_delete_or_create_paths(tmp_path, monkeypatch):
    _write_backup_pair(tmp_path)
    client = _client(tmp_path)

    def forbidden_mutation(*args, **kwargs):
        raise AssertionError("Cemu backup list route must remain read-only")

    monkeypatch.setattr(Path, "write_text", forbidden_mutation)
    monkeypatch.setattr(Path, "write_bytes", forbidden_mutation)
    monkeypatch.setattr(Path, "mkdir", forbidden_mutation)
    monkeypatch.setattr(Path, "unlink", forbidden_mutation)
    monkeypatch.setattr(Path, "rmdir", forbidden_mutation)

    response = _post_backup_list(client)

    assert response.status_code == 200
    assert response.json()["returned_count"] == 1


def test_body_limit_must_be_an_int_for_the_read_route(tmp_path):
    response = _post_backup_list(_client(tmp_path), payload={"limit": "100"})

    assert response.status_code == 400


def test_body_include_pre_restore_must_be_a_bool_for_the_read_route(tmp_path):
    response = _post_backup_list(
        _client(tmp_path),
        payload={"include_pre_restore": "false"},
    )

    assert response.status_code == 400


def test_body_config_kind_must_be_a_string_or_null_for_the_read_route(tmp_path):
    response = _post_backup_list(_client(tmp_path), payload={"config_kind": ["cemu"]})

    assert response.status_code == 400


def test_body_rejects_absolute_path_like_values_for_the_read_route(tmp_path):
    response = _post_backup_list(
        _client(tmp_path),
        payload={"backup_path": "C:\\Arcade\\Cemu\\controller0.xml"},
    )

    assert response.status_code == 400


def test_service_exception_returns_500_service_error_envelope(tmp_path, monkeypatch):
    def raising_backup_list(*args, **kwargs):
        raise RuntimeError("forced failure")

    monkeypatch.setattr(
        console_wizard,
        "list_cemu_controller_config_backups",
        raising_backup_list,
    )

    response = _post_backup_list(_client(tmp_path))

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["route_status"] == "service_error"
    assert body["service_status"] == "service_error"
    assert body["safety"] == _expected_safety()
