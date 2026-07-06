import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PREVIEW_ROUTE = "/api/local/console_wizard/cemu/controller-profile/preview"
PROPOSED_CONFIG_ROUTE = "/api/local/console_wizard/cemu/controller-profile/proposed-config"

PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
    <button name="ButtonB">button_9</button>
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
        "x-corr-id": "proposed-config-corr-1",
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


def _write_profile(root: Path, text: str = PROFILE_XML) -> Path:
    profile_path = _profile_path(root)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(text, encoding="utf-8")
    return profile_path


def _preview_fingerprint(client: TestClient) -> str:
    response = client.post(PREVIEW_ROUTE, headers=_read_headers(), json={})
    assert response.status_code == 200
    return response.json()["fingerprints"]["preview_fingerprint"]


def _payload(preview_fingerprint: str) -> dict:
    return {
        "preview_fingerprint": preview_fingerprint,
        "intent": {
            "selected_profile_id": "controller0",
            "cemu_controls": {"ButtonA": "button_1"},
        },
    }


def _post_proposed_config(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    payload=None,
):
    return client.post(
        PROPOSED_CONFIG_ROUTE,
        headers=headers or _read_headers(),
        json=payload if payload is not None else {},
    )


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
        "source": "backend_generated",
        "frontend_xml_allowed": False,
        "live_write_authority": "none",
        "expands_live_write_domain_ids": False,
    }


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


def _assert_sha256_hex(value: object) -> None:
    assert isinstance(value, str)
    assert len(value) == 64
    int(value, 16)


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


def _string_looks_like_raw_xml(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered.startswith("<?xml") or lowered.startswith("<controllerprofile")


def _assert_no_browser_facing_raw_xml(body: object) -> None:
    _assert_no_raw_xml_carrier_keys(body)
    for public_value in _public_string_values(body):
        assert not _string_looks_like_raw_xml(public_value)


def test_route_is_read_gated_with_x_scope_state(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _payload(_preview_fingerprint(client))
    missing_headers = _read_headers()
    missing_headers.pop("x-scope")
    config_headers = _read_headers()
    config_headers["x-scope"] = "config"

    missing_response = _post_proposed_config(client, headers=missing_headers, payload=payload)
    config_response = _post_proposed_config(client, headers=config_headers, payload=payload)
    ok_response = _post_proposed_config(client, payload=payload)

    assert missing_response.status_code == 403
    assert config_response.status_code == 403
    assert ok_response.status_code == 200


def test_route_uses_regular_chat_mode_and_rejects_truthy_diagnostic_mode(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _payload(_preview_fingerprint(client))
    missing_headers = _read_headers()
    missing_headers.pop("x-diagnostic-mode")
    false_headers = _read_headers()
    false_headers["x-diagnostic-mode"] = "false"
    true_headers = _read_headers()
    true_headers["x-diagnostic-mode"] = " TRUE "

    assert _post_proposed_config(client, headers=missing_headers, payload=payload).status_code == 200
    assert _post_proposed_config(client, headers=false_headers, payload=payload).status_code == 200
    true_response = _post_proposed_config(client, headers=true_headers, payload=payload)
    assert true_response.status_code == 403
    assert "x-diagnostic-mode" in true_response.json()["detail"]


def test_route_rejects_missing_preview_fingerprint(tmp_path):
    response = _post_proposed_config(
        _client(tmp_path),
        payload={"intent": {"cemu_controls": {"ButtonA": "button_1"}}},
    )

    assert response.status_code == 400


def test_route_returns_409_on_stale_preview_fingerprint_before_rendering(
    tmp_path,
    monkeypatch,
):
    _write_profile(tmp_path)

    def forbidden_renderer_call(*args, **kwargs):
        raise AssertionError("Renderer must not run after preview fingerprint mismatch")

    monkeypatch.setattr(
        console_wizard,
        "render_canonical_to_cemu_profile_preview",
        forbidden_renderer_call,
    )

    response = _post_proposed_config(
        _client(tmp_path),
        payload=_payload("stale-preview-fingerprint"),
    )

    assert response.status_code == 409
    body = response.json()
    assert body["status"] == "preview_fingerprint_mismatch"
    assert body["proposed_hash"] is None
    assert body["unified_diff"] is None
    assert body["unified_diff_lines"] == 0
    _assert_no_browser_facing_raw_xml(body)


def test_route_rejects_client_supplied_proposed_xml_text(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "proposed_xml_text": PROFILE_XML,
        "intent": {"cemu_controls": {"ButtonA": "button_1"}},
    }

    response = _post_proposed_config(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_route_rejects_confirmation_phrases(tmp_path):
    payload = {
        "preview_fingerprint": "preview",
        "intent": {
            "cemu_controls": {"ButtonA": "button_1"},
            "selected_profile_id": "APPLY CEMU CONTROLLER PROFILE",
        },
    }

    response = _post_proposed_config(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_route_rejects_malformed_intent(tmp_path):
    payload = {"preview_fingerprint": "preview", "intent": {"selected_profile_id": 123}}

    response = _post_proposed_config(_client(tmp_path), payload=payload)

    assert response.status_code == 400


def test_route_returns_backend_generated_proposed_xml_hash_and_diff(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    preview_fingerprint = _preview_fingerprint(client)
    expected_renderer_result = console_wizard.render_canonical_to_cemu_profile_preview(
        PROFILE_XML,
        {"cemu_controls": {"ButtonA": "button_1"}},
        selected_profile_id="controller0",
    )

    response = _post_proposed_config(client, payload=_payload(preview_fingerprint))

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["status"] == "ok"
    assert body["renderer_status"] == "preview_ready"
    assert body["preview_fingerprint"] == preview_fingerprint
    assert body["target_relative_path"] == (
        "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    )
    _assert_no_browser_facing_raw_xml(body)
    _assert_sha256_hex(body["proposed_hash"])
    assert body["proposed_hash"] == expected_renderer_result["proposed_hash"]
    assert body["unified_diff"].startswith(
        "--- a/LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml\n"
    )
    assert (
        "+++ b/LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
        in body["unified_diff"]
    )
    assert "button_1" in body["unified_diff"]
    assert body["unified_diff_lines"] > 0
    assert "apply_plan" not in json.dumps(body, sort_keys=True)


def test_route_response_omits_raw_xml_but_keeps_diff_and_hash(tmp_path):
    _write_profile(
        tmp_path,
        """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonX">button_8</button>
    <button name="ButtonY">button_7</button>
    <button name="ButtonZ">button_6</button>
    <button name="ButtonA">button_0</button>
    <button name="ButtonB">button_9</button>
    <button name="ButtonC">button_5</button>
    <button name="ButtonD">button_4</button>
    <button name="ButtonE">button_3</button>
    <button name="ButtonF">button_2</button>
  </mappings>
</controllerProfile>
""",
    )
    client = _client(tmp_path)

    response = _post_proposed_config(
        client,
        payload=_payload(_preview_fingerprint(client)),
    )

    assert response.status_code == 200
    body = response.json()
    assert "proposed_xml_text" not in body
    _assert_sha256_hex(body["proposed_hash"])
    assert isinstance(body["unified_diff"], str)
    assert body["unified_diff"].startswith(
        "--- a/LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml\n"
    )
    assert (
        "+++ b/LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
        in body["unified_diff"]
    )
    _assert_no_browser_facing_raw_xml(body)


def test_route_response_uses_relative_target_path_only(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)

    response = _post_proposed_config(
        client,
        payload=_payload(_preview_fingerprint(client)),
    )

    body = response.json()
    serialized_body = json.dumps(body, sort_keys=True)
    assert str(tmp_path.resolve()) not in serialized_body
    assert "\\" not in body["target_relative_path"]
    assert body["target_relative_path"].endswith("controllerProfiles/controller0.xml")


def test_route_does_not_call_apply_plan_apply_backup_or_restore_helpers(
    tmp_path,
    monkeypatch,
):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _payload(_preview_fingerprint(client))

    def forbidden_helper_call(*args, **kwargs):
        raise AssertionError("Proposed-config route must not call write or plan helpers")

    monkeypatch.setattr(console_wizard, "plan_cemu_controller_profile_apply", forbidden_helper_call)
    monkeypatch.setattr(console_wizard, "apply_cemu_controller_profile", forbidden_helper_call)
    monkeypatch.setattr(console_wizard, "cemu_controller_config_backup_only", forbidden_helper_call)
    monkeypatch.setattr(console_wizard, "restore_cemu_controller_profile", forbidden_helper_call)

    response = _post_proposed_config(client, payload=payload)

    assert response.status_code == 200


def test_route_rejects_renderer_safety_validation_failed(tmp_path, monkeypatch):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _payload(_preview_fingerprint(client))

    def unsafe_renderer_result(*args, **kwargs):
        return {
            "status": "safety_validation_failed",
            "live_write_authority": "none",
            "proposed_xml_text": "<controllerProfile />",
            "proposed_hash": "hash",
            "warnings": [
                {
                    "source": "parse_validation",
                    "code": "absolute_paths_introduced",
                    "reason": "forced failure",
                }
            ],
            "safety": {"live_write_authority": "none"},
        }

    monkeypatch.setattr(
        console_wizard,
        "render_canonical_to_cemu_profile_preview",
        unsafe_renderer_result,
    )

    response = _post_proposed_config(client, payload=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["status"] == "renderer_safety_validation_failed"
    assert body["proposed_hash"] is None
    assert body["unified_diff"] is None
    assert body["unified_diff_lines"] == 0
    _assert_no_browser_facing_raw_xml(body)


def test_route_does_not_change_live_write_domain_ids_and_preserves_no_authority(tmp_path):
    _write_profile(tmp_path)
    client = _client(tmp_path)

    response = _post_proposed_config(
        client,
        payload=_payload(_preview_fingerprint(client)),
    )

    body = response.json()
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert body["safety"] == _expected_safety()
    assert body["safety"]["live_write_authority"] == "none"
    assert body["provenance"]["live_write_authority"] == "none"


def test_route_does_not_write_live_cemu_files(tmp_path, monkeypatch):
    profile_path = _write_profile(tmp_path)
    before = profile_path.read_text(encoding="utf-8")
    client = _client(tmp_path)
    payload = _payload(_preview_fingerprint(client))

    def forbidden_mutation(*args, **kwargs):
        raise AssertionError("Proposed-config route must not write files")

    monkeypatch.setattr(Path, "write_text", forbidden_mutation)
    monkeypatch.setattr(Path, "write_bytes", forbidden_mutation)
    monkeypatch.setattr(Path, "mkdir", forbidden_mutation)
    monkeypatch.setattr(Path, "unlink", forbidden_mutation)
    monkeypatch.setattr(Path, "rmdir", forbidden_mutation)

    response = _post_proposed_config(client, payload=payload)
    after = profile_path.read_text(encoding="utf-8")

    assert response.status_code == 200
    assert after == before


def test_route_rejects_oversized_generated_xml(tmp_path, monkeypatch):
    _write_profile(tmp_path)
    client = _client(tmp_path)
    payload = _payload(_preview_fingerprint(client))
    monkeypatch.setattr(console_wizard, "CEMU_PROPOSED_XML_BYTE_CAP", 4)

    response = _post_proposed_config(client, payload=payload)

    assert response.status_code == 422
    assert response.json()["status"] == "generated_proposed_xml_too_large"
