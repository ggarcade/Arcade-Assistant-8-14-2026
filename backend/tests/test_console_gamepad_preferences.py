import base64
import copy
import hashlib
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console
from backend.services import gamepad_preferences as gamepad_preferences_service


SAVED_AT = "2026-08-04T16:30:00+00:00"
CABINET_ID = "cabinet-basement-01"


def _client(drive_root):
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = {"sanctioned_paths": ["config", "configs", "state", "backups", "logs"]}
    app.state.backup_on_write = False
    app.include_router(console.router, prefix="/api/local/console")
    return TestClient(app)


def _prefs_path(drive_root):
    return drive_root / ".aa" / "state" / "controller" / "gamepad_preferences.json"


def _tendency_path(drive_root, user_id="dad"):
    return drive_root / "Arcade Assistant" / "profiles" / user_id / "tendencies.json"


def _default_physical_id(device_id: str) -> str:
    return "controller-physical-v1:" + hashlib.md5(device_id.encode("utf-8")).hexdigest()


_OMIT_PHYSICAL = object()


def _live_device(
    *,
    device_id="xinput-device-p1",
    interface="xinput",
    joystick_index=0,
    xinput=True,
    name="Xbox 360 Controller (XInput STANDARD GAMEPAD)",
    physical_device_id=_OMIT_PHYSICAL,
):
    value = {
        "device_id": device_id,
        "interface": interface,
        "joystick_index": joystick_index,
        "xinput": xinput,
        "name": name,
    }
    if physical_device_id is _OMIT_PHYSICAL:
        value["physical_device_id"] = _default_physical_id(device_id)
    elif physical_device_id is not None:
        value["physical_device_id"] = physical_device_id
    return value


def _player(
    player=1,
    *,
    profile_id="8bitdo_ultimate",
    physical_alias="apex",
    live_device=None,
):
    value = {
        "player": player,
        "profile_id": profile_id,
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.15,
        "calibration": {"lx_range": [-1, 1], "ly_range": [-1, 1]},
        "live_device": live_device or _live_device(),
    }
    if physical_alias is not None:
        value["physical_alias"] = physical_alias
    return value


def _build_v3(players=None):
    return gamepad_preferences_service.build_gamepad_preferences_v3(
        cabinet_id=CABINET_ID,
        players=[_player()] if players is None else players,
        saved_at=SAVED_AT,
    )


def _expected_location_snapshot(content):
    if content is None:
        return {"exists": False, "sha256": None, "content_b64": None}
    return {
        "exists": True,
        "sha256": hashlib.sha256(content).hexdigest(),
        "content_b64": base64.b64encode(content).decode("ascii"),
    }


def _expected_device_fingerprint(device):
    basis = {
        "physical_device_id": device["physical_device_id"],
        "interface": device["interface"],
        "transport_name": device.get("name") or device.get("product"),
        "xinput": device["xinput"],
    }
    canonical = json.dumps(
        basis,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_build_v3_p1_has_exact_subordinate_schema_and_preserves_index_zero():
    document = _build_v3()
    fingerprint = _expected_device_fingerprint(_live_device())

    assert document == {
        "schema": "console_wizard_gamepad_preferences.v3",
        "version": 3,
        "authority": {
            "scope": "external_gamepad_projection",
            "cabinet_encoder_authority": False,
            "lighting_authority": False,
            "cabinet_encoder_source": "controller_chuck.controls_json",
            "lighting_source": "blinky.durable_overrides",
        },
        "saved_at": SAVED_AT,
        "players": [
            {
                "player": 1,
                "profile_id": "8bitdo_ultimate",
                "physical_alias": "apex",
                "mappings": {"a": 1, "b": 0, "up": 12},
                "deadzone": 0.15,
                "calibration": {"lx_range": [-1, 1], "ly_range": [-1, 1]},
                "device_binding": {
                    "binding_scope": "cabinet_local",
                    "cabinet_id": CABINET_ID,
                    "device_fingerprint": fingerprint,
                    "transport_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
                    "interface": "xinput",
                    "xinput": True,
                    "verified_at": SAVED_AT,
                    "source": "live_device_scan",
                    "physical_device_id": _default_physical_id("xinput-device-p1"),
                },
            }
        ],
    }
    assert gamepad_preferences_service.GAMEPAD_PREFERENCES_SCHEMA_V3 == document["schema"]
    assert gamepad_preferences_service.GAMEPAD_PREFERENCES_AUTHORITY_V3 == document["authority"]
    assert len(fingerprint) == 64
    assert set(fingerprint) <= set("0123456789abcdef")
    gamepad_preferences_service.validate_gamepad_preferences_v3(document)


def test_build_v3_p1_p2_is_canonical_and_omits_empty_optional_alias():
    p1 = _player()
    p2 = _player(
        2,
        profile_id="dualsense",
        physical_alias=None,
        live_device=_live_device(
            device_id="hid-device-p2",
            interface="sdl",
            joystick_index=1,
            xinput=False,
            name="Wireless Controller",
        ),
    )
    p2["mappings"] = {"a": 0, "b": 1, "up": 11}
    p2["deadzone"] = 0.2
    p2["calibration"] = {}

    document = _build_v3([p2, p1])
    p1_fingerprint = _expected_device_fingerprint(p1["live_device"])
    p2_fingerprint = _expected_device_fingerprint(p2["live_device"])

    assert document == {
        "schema": "console_wizard_gamepad_preferences.v3",
        "version": 3,
        "authority": {
            "scope": "external_gamepad_projection",
            "cabinet_encoder_authority": False,
            "lighting_authority": False,
            "cabinet_encoder_source": "controller_chuck.controls_json",
            "lighting_source": "blinky.durable_overrides",
        },
        "saved_at": SAVED_AT,
        "players": [
            {
                "player": 1,
                "profile_id": "8bitdo_ultimate",
                "physical_alias": "apex",
                "mappings": {"a": 1, "b": 0, "up": 12},
                "deadzone": 0.15,
                "calibration": {"lx_range": [-1, 1], "ly_range": [-1, 1]},
                "device_binding": {
                    "binding_scope": "cabinet_local",
                    "cabinet_id": CABINET_ID,
                    "device_fingerprint": p1_fingerprint,
                    "transport_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
                    "interface": "xinput",
                    "xinput": True,
                    "verified_at": SAVED_AT,
                    "source": "live_device_scan",
                    "physical_device_id": p1["live_device"]["physical_device_id"],
                },
            },
            {
                "player": 2,
                "profile_id": "dualsense",
                "mappings": {"a": 0, "b": 1, "up": 11},
                "deadzone": 0.2,
                "calibration": {},
                "device_binding": {
                    "binding_scope": "cabinet_local",
                    "cabinet_id": CABINET_ID,
                    "device_fingerprint": p2_fingerprint,
                    "transport_name": "Wireless Controller",
                    "interface": "sdl",
                    "xinput": False,
                    "verified_at": SAVED_AT,
                    "source": "live_device_scan",
                    "physical_device_id": p2["live_device"]["physical_device_id"],
                },
            },
        ],
    }
    assert p1_fingerprint != p2_fingerprint


def test_build_v3_persists_only_valid_proof_backed_physical_identity():
    physical_id = "controller-physical-v1:0123456789abcdef0123456789abcdef"
    player = _player(
        live_device=_live_device(physical_device_id=physical_id),
    )

    document = _build_v3([player])

    assert document["players"][0]["device_binding"]["physical_device_id"] == physical_id
    assert "physical_device_id" not in document["players"][0]

    invalid = copy.deepcopy(document)
    invalid["players"][0]["device_binding"]["physical_device_id"] = "left-controller"
    with pytest.raises(ValueError):
        gamepad_preferences_service.validate_gamepad_preferences_v3(invalid)

    p1 = _player(live_device=_live_device(physical_device_id=physical_id))
    p2 = _player(
        2,
        physical_alias=None,
        live_device=_live_device(
            device_id="xinput-device-p2",
            joystick_index=1,
            physical_device_id=None,
        ),
    )
    with pytest.raises(ValueError):
        _build_v3([p1, p2])


def test_build_v3_rejects_invalid_rosters_and_duplicate_live_bindings():
    invalid_rosters = [
        [],
        [_player(2)],
        [_player(3)],
        [_player(), _player(3)],
        [
            _player(),
            _player(
                live_device=_live_device(
                    device_id="second-p1",
                    joystick_index=1,
                    name="Second P1",
                )
            ),
        ],
    ]
    for players in invalid_rosters:
        with pytest.raises(ValueError):
            _build_v3(players)

    with pytest.raises(ValueError):
        _build_v3([_player(), _player(2)])

    distinct_physical = _build_v3([
        _player(),
        _player(
            2,
            live_device=_live_device(
                device_id="different-device-id",
                name="Different transport name",
            ),
        ),
    ])
    assert {
        row["device_binding"]["physical_device_id"]
        for row in distinct_physical["players"]
    } == {
        _default_physical_id("xinput-device-p1"),
        _default_physical_id("different-device-id"),
    }

    with pytest.raises(ValueError):
        _build_v3([
            _player(),
            _player(
                2,
                live_device=_live_device(
                    device_id="xinput-device-p1",
                    joystick_index=1,
                    name="Duplicate live device identifier",
                ),
            ),
        ])


def test_build_and_validate_v3_fail_closed_on_unknown_or_forbidden_fields():
    player_with_unknown = _player()
    player_with_unknown["future_field"] = True
    with pytest.raises(ValueError):
        _build_v3([player_with_unknown])

    player_with_led = _player()
    player_with_led["live_device"]["led_port"] = 7
    with pytest.raises(ValueError):
        _build_v3([player_with_led])

    with pytest.raises(TypeError):
        gamepad_preferences_service.build_gamepad_preferences_v3(
            cabinet_id=CABINET_ID,
            players=[_player()],
            saved_at=SAVED_AT,
            authority={"scope": "caller_override"},
        )

    document = _build_v3()
    mutations = [
        lambda value: value.__setitem__("unknown", True),
        lambda value: value.__setitem__("version", 3.0),
        lambda value: value.__setitem__("cabinet_encoder", {"code": "JOYCODE_1"}),
        lambda value: value.__setitem__("lighting", {"led": 1}),
        lambda value: value["authority"].__setitem__("lighting_authority", 0),
        lambda value: value["authority"].__setitem__("lighting_authority", True),
        lambda value: value["players"][0].__setitem__("encoder_code", "JOYCODE_1"),
        lambda value: value["players"][0].__setitem__("led_binding", 1),
        lambda value: value["players"][0].__setitem__("unknown", True),
        lambda value: value["players"][0]["mappings"].__setitem__("bad", float("nan")),
        lambda value: value["players"][0]["device_binding"].__setitem__("unknown", True),
    ]
    for mutate in mutations:
        candidate = copy.deepcopy(document)
        mutate(candidate)
        with pytest.raises(ValueError):
            gamepad_preferences_service.validate_gamepad_preferences_v3(candidate)


def test_build_and_validate_v3_reject_missing_live_identity_and_bad_timestamps():
    for missing in ("device_id", "interface", "xinput", "name", "physical_device_id"):
        player = _player()
        player["live_device"].pop(missing)
        with pytest.raises(ValueError):
            _build_v3([player])

    slot_is_lookup = _player()
    slot_is_lookup["live_device"].pop("joystick_index")
    document = _build_v3([slot_is_lookup])
    assert "joystick_index" not in document["players"][0]["device_binding"]

    product_player = _player()
    product_player["live_device"]["product"] = product_player["live_device"].pop("name")
    assert _build_v3([product_player])["players"][0]["device_binding"]["transport_name"]

    for invalid_calibration in (None, [], "uncalibrated"):
        player = _player()
        player["calibration"] = invalid_calibration
        with pytest.raises(ValueError):
            _build_v3([player])

    with pytest.raises(ValueError):
        gamepad_preferences_service.build_gamepad_preferences_v3(
            cabinet_id=CABINET_ID,
            players=[_player()],
            saved_at="not-a-timestamp",
        )

    for path in (("saved_at",), ("players", 0, "device_binding", "verified_at")):
        candidate = _build_v3()
        target = candidate
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = "2026-99-99T99:99:99"
        with pytest.raises(ValueError):
            gamepad_preferences_service.validate_gamepad_preferences_v3(candidate)


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("selected_user", [False, True])
def test_legacy_reads_return_nonpersisted_p1_rebind_drafts_without_rewriting(
    tmp_path,
    version,
    selected_user,
):
    legacy = {
        "version": version,
        "saved_at": "2026-05-16T13:40:17.214398",
        "profile_id": "8bitdo_ultimate",
        "physical_alias": "apex",
        "gamepad_name": "Saved transport display name",
        "gamepad_identity": {
            "transport_name": "Saved transport display name",
            "transport_source": "saved_preference",
            "joystick_index": 0,
            "xinput": False,
        },
        "joystick_index": 0,
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.15,
        "calibration": {"lx_range": [-1, 1]},
    }
    if selected_user:
        path = _tendency_path(tmp_path)
        stored = {
            "profile": {"display_name": "Dad"},
            "panels": {
                "console_wizard": {"gamepad_preferences": legacy},
                "blinky": {"durable_override": "untouched"},
            },
        }
    else:
        path = _prefs_path(tmp_path)
        stored = legacy
    path.parent.mkdir(parents=True, exist_ok=True)
    original = (" \n" + json.dumps(stored, separators=(",", ":")) + "\n").encode("utf-8")
    path.write_bytes(original)

    result = gamepad_preferences_service.read_gamepad_preferences_v3(
        tmp_path,
        user_profile_id="dad" if selected_user else None,
    )

    assert result["rebind_required"] is True
    assert result["source"] == ("user_tendency" if selected_user else "global_fallback")
    draft = result["preferences"]
    assert len(draft["players"]) == 1
    player = draft["players"][0]
    assert player["player"] == 1
    assert player["profile_id"] == "8bitdo_ultimate"
    assert player["physical_alias"] == "apex"
    assert player["mappings"] == legacy["mappings"]
    assert player["deadzone"] == legacy["deadzone"]
    assert player["calibration"] == legacy["calibration"]
    assert "device_binding" not in player
    rendered = json.dumps(result, sort_keys=True)
    assert "Saved transport display name" in rendered
    assert '"joystick_index": 0' in rendered
    assert draft["saved_binding_evidence"]["xinput"] is False
    assert "live_device_scan" not in rendered
    assert "device_fingerprint" not in rendered
    assert path.read_bytes() == original


def test_native_v3_read_is_exact_nonmutating_and_flat_reader_projects_safe_p1(tmp_path):
    document = _build_v3()
    path = _prefs_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    original = ("\n" + json.dumps(document, separators=(",", ":")) + "\n").encode("utf-8")
    path.write_bytes(original)

    native = gamepad_preferences_service.read_gamepad_preferences_v3(tmp_path)

    assert native["rebind_required"] is True
    assert native["preferences"] == document
    assert path.read_bytes() == original

    legacy = gamepad_preferences_service.read_gamepad_preferences(tmp_path)

    assert legacy["source"] == "global_fallback"
    projection = legacy["preferences"]
    assert projection["profile_id"] == "8bitdo_ultimate"
    assert projection["physical_alias"] == "apex"
    assert projection["mappings"] == {"a": 1, "b": 0, "up": 12}
    assert projection["deadzone"] == 0.15
    assert projection["calibration"] == {"lx_range": [-1, 1], "ly_range": [-1, 1]}
    assert "players" not in projection
    rendered = json.dumps(projection, sort_keys=True)
    assert CABINET_ID not in rendered
    assert "device_fingerprint" not in rendered
    assert "live_device_scan" not in rendered
    assert path.read_bytes() == original


def test_snapshot_and_restore_exact_present_bytes_preserves_unrelated_files(tmp_path):
    global_content = b'{ "version": 2, "profile_id": "global" }\r\n'
    tendency_content = (
        b'{"profile":{"display_name":"Dad"},"panels":{"console_wizard":'
        b'{"gamepad_preferences":{"version":2}},"blinky":{"mode":"durable"}}}\n'
    )
    global_path = _prefs_path(tmp_path)
    tendency_path = _tendency_path(tmp_path)
    global_path.parent.mkdir(parents=True, exist_ok=True)
    tendency_path.parent.mkdir(parents=True, exist_ok=True)
    global_path.write_bytes(global_content)
    tendency_path.write_bytes(tendency_content)

    unrelated = {
        _tendency_path(tmp_path, "mom"): b'{"panels":{"console_wizard":{"keep":true}}}\n',
        tmp_path / "config" / "mappings" / "controls.json": b'{"chuck":"authority"}\n',
        tmp_path / "configs" / "blinky" / "overrides.json": b'{"lighting":"authority"}\n',
        tmp_path / "emulators" / "retroarch.cfg": b'input_driver = "xinput"\n',
    }
    for path, content in unrelated.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    snapshot = gamepad_preferences_service.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="dad",
    )

    assert snapshot == {
        "schema": "console_wizard_gamepad_preference_snapshot.v1",
        "user_profile_id": "dad",
        "locations": {
            "global": _expected_location_snapshot(global_content),
            "user_tendency": _expected_location_snapshot(tendency_content),
        },
    }

    global_path.write_bytes(b"modified global")
    tendency_path.unlink()
    gamepad_preferences_service.restore_gamepad_preference_locations(tmp_path, snapshot)

    assert global_path.read_bytes() == global_content
    assert tendency_path.read_bytes() == tendency_content
    assert {path: path.read_bytes() for path in unrelated} == unrelated


def test_snapshot_and_restore_exact_absence_removes_only_created_targets(tmp_path):
    unrelated = {
        _tendency_path(tmp_path, "mom"): b'{"mom":"untouched"}\n',
        tmp_path / "config" / "mappings" / "controls.json": b"chuck-bytes",
        tmp_path / "configs" / "blinky" / "durable.json": b"blinky-bytes",
        tmp_path / "emulators" / "mame" / "mame.ini": b"emulator-bytes",
    }
    for path, content in unrelated.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    snapshot = gamepad_preferences_service.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="dad",
    )

    assert snapshot == {
        "schema": "console_wizard_gamepad_preference_snapshot.v1",
        "user_profile_id": "dad",
        "locations": {
            "global": _expected_location_snapshot(None),
            "user_tendency": _expected_location_snapshot(None),
        },
    }

    global_path = _prefs_path(tmp_path)
    tendency_path = _tendency_path(tmp_path)
    global_path.parent.mkdir(parents=True, exist_ok=True)
    tendency_path.parent.mkdir(parents=True, exist_ok=True)
    global_path.write_bytes(b"created after snapshot")
    tendency_path.write_bytes(b"created after snapshot")

    gamepad_preferences_service.restore_gamepad_preference_locations(tmp_path, snapshot)

    assert not global_path.exists()
    assert not tendency_path.exists()
    assert {path: path.read_bytes() for path in unrelated} == unrelated


def test_snapshot_rejects_linked_global_preference_location(tmp_path, monkeypatch):
    path_type = type(tmp_path)
    original_resolve = path_type.resolve

    def resolve_with_link_alias(path, strict=False):
        resolved = original_resolve(path, strict=strict)
        if path.name == "gamepad_preferences.json":
            return tmp_path / "linked-preferences" / path.name
        return resolved

    monkeypatch.setattr(path_type, "resolve", resolve_with_link_alias)

    with pytest.raises(ValueError, match="links or aliases"):
        gamepad_preferences_service.snapshot_gamepad_preference_locations(tmp_path)


def test_restore_prevalidates_all_payloads_before_mutating_any_location(tmp_path):
    global_path = _prefs_path(tmp_path)
    tendency_path = _tendency_path(tmp_path)
    global_path.parent.mkdir(parents=True, exist_ok=True)
    tendency_path.parent.mkdir(parents=True, exist_ok=True)
    global_path.write_bytes(b"global-before")
    tendency_path.write_bytes(b"tendency-before")
    snapshot = gamepad_preferences_service.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="dad",
    )
    unsafe_path_snapshot = copy.deepcopy(snapshot)
    unsafe_path_snapshot["user_profile_id"] = "../dad"

    with pytest.raises(ValueError):
        gamepad_preferences_service.restore_gamepad_preference_locations(
            tmp_path,
            unsafe_path_snapshot,
        )

    assert global_path.read_bytes() == b"global-before"
    assert tendency_path.read_bytes() == b"tendency-before"

    snapshot["locations"]["global"]["content_b64"] = base64.b64encode(
        b"does-not-match-the-saved-hash"
    ).decode("ascii")

    with pytest.raises((ValueError, gamepad_preferences_service.GamepadPreferenceRestoreError)):
        gamepad_preferences_service.restore_gamepad_preference_locations(tmp_path, snapshot)

    assert global_path.read_bytes() == b"global-before"
    assert tendency_path.read_bytes() == b"tendency-before"


def test_restore_reports_incomplete_recovery_after_second_location_failure(
    tmp_path,
    monkeypatch,
):
    global_path = _prefs_path(tmp_path)
    tendency_path = _tendency_path(tmp_path)
    global_path.parent.mkdir(parents=True, exist_ok=True)
    tendency_path.parent.mkdir(parents=True, exist_ok=True)
    global_path.write_bytes(b"global-before")
    tendency_path.write_bytes(b"tendency-before")
    snapshot = gamepad_preferences_service.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="dad",
    )
    global_path.write_bytes(b"global-after")
    tendency_path.write_bytes(b"tendency-after")
    original_write = gamepad_preferences_service._atomic_write_bytes

    def fail_user_tendency_write(path, content):
        if path == tendency_path:
            raise OSError("injected user tendency restore failure")
        original_write(path, content)

    monkeypatch.setattr(
        gamepad_preferences_service,
        "_atomic_write_bytes",
        fail_user_tendency_write,
    )

    with pytest.raises(gamepad_preferences_service.GamepadPreferenceRestoreError) as exc_info:
        gamepad_preferences_service.restore_gamepad_preference_locations(tmp_path, snapshot)

    assert exc_info.value.failed_locations == ["user_tendency"]
    assert global_path.read_bytes() == b"global-before"
    assert tendency_path.read_bytes() == b"tendency-after"


def test_v1_preferences_load_as_v2_without_dropping_mapping_state(tmp_path):
    path = _prefs_path(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    v1_preferences = {
        "version": 1,
        "saved_at": "2026-05-16T13:40:17.214398",
        "profile_id": "8bitdo_ultimate",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.15,
        "calibration": {"lx_range": [-1, 1]},
        "future_safe_field": {"kept": True},
    }
    path.write_text(json.dumps(v1_preferences), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences")

    assert response.status_code == 200
    preferences = response.json()["preferences"]
    assert preferences["version"] == 2
    assert preferences["profile_id"] == "8bitdo_ultimate"
    assert preferences["gamepad_name"] == "Xbox 360 Controller (XInput STANDARD GAMEPAD)"
    assert preferences["mappings"] == v1_preferences["mappings"]
    assert preferences["deadzone"] == v1_preferences["deadzone"]
    assert preferences["calibration"] == v1_preferences["calibration"]
    assert preferences["future_safe_field"] == {"kept": True}
    assert preferences["gamepad_identity"]["transport_name"] == v1_preferences["gamepad_name"]
    assert preferences["gamepad_identity"]["transport_source"] == "saved_preference"
    assert preferences["gamepad_identity"]["profile_source"] == "restored_from_preferences"
    assert preferences["gamepad_identity"]["profile_id"] == "8bitdo_ultimate"
    assert preferences["usb_identity"] is None


def test_v2_save_preserves_identity_fields_and_apex_alias(tmp_path):
    payload = {
        "version": 2,
        "profile_id": "8bitdo_ultimate",
        "physical_alias": "apex",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "gamepad_identity": {
            "transport_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
            "transport_source": "browser_gamepad_api",
            "profile_id": "8bitdo_ultimate",
            "profile_name": "8BitDo Ultimate",
            "profile_source": "user_selected",
            "physical_alias": "apex",
            "confidence": "medium",
            "notes": "XInput may report compatible controllers as Xbox controllers even when using an 8BitDo/APEX-style profile.",
        },
        "usb_identity": None,
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.2,
        "calibration": {"lx_range": [-1, 1], "ly_range": [-1, 1]},
    }

    response = _client(tmp_path).post("/api/local/console/gamepad/preferences", json=payload)

    assert response.status_code == 200
    assert response.json()["status"] == "saved"
    saved = json.loads(_prefs_path(tmp_path).read_text(encoding="utf-8"))
    assert saved["version"] == 2
    assert saved["profile_id"] == "8bitdo_ultimate"
    assert saved["physical_alias"] == "apex"
    assert saved["gamepad_identity"] == payload["gamepad_identity"]
    assert saved["usb_identity"] is None
    assert saved["mappings"] == payload["mappings"]
    assert saved["deadzone"] == payload["deadzone"]
    assert saved["calibration"] == payload["calibration"]
    tendency = json.loads(_tendency_path(tmp_path, "guest").read_text(encoding="utf-8"))
    panel = tendency["panels"]["console_wizard"]
    assert panel["gamepad_preferences"]["profile_id"] == "8bitdo_ultimate"
    assert panel["gamepad_preferences"]["physical_alias"] == "apex"


def test_user_profile_save_writes_tendency_and_global_fallback(tmp_path):
    payload = {
        "version": 2,
        "user_profile_id": "Dad",
        "profile_id": "8bitdo_ultimate",
        "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
        "mappings": {"a": 1, "b": 0, "up": 12},
        "deadzone": 0.15,
    }

    response = _client(tmp_path).post("/api/local/console/gamepad/preferences", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "user_tendency"
    assert body["user_profile_id"] == "dad"
    assert _prefs_path(tmp_path).exists()
    tendency = json.loads(_tendency_path(tmp_path, "dad").read_text(encoding="utf-8"))
    panel = tendency["panels"]["console_wizard"]
    assert panel["gamepad_preferences"]["profile_id"] == "8bitdo_ultimate"
    assert panel["gamepad_preferences"]["mappings"] == payload["mappings"]


def test_user_profile_preferences_win_over_global_fallback(tmp_path):
    _prefs_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _prefs_path(tmp_path).write_text(json.dumps({
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Global Xbox",
        "mappings": {"a": 0},
    }), encoding="utf-8")
    tendency = {
        "panels": {
            "console_wizard": {
                "gamepad_preferences": {
                    "version": 2,
                    "profile_id": "8bitdo_ultimate",
                    "gamepad_name": "Dad 8BitDo",
                    "mappings": {"a": 1},
                }
            }
        }
    }
    path = _tendency_path(tmp_path, "dad")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tendency), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences?user_profile_id=dad")

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "user_tendency"
    assert body["user_profile_id"] == "dad"
    assert body["warning"] is None
    assert body["preferences"]["profile_id"] == "8bitdo_ultimate"
    assert body["preferences"]["gamepad_name"] == "Dad 8BitDo"


def test_missing_user_preferences_fall_back_to_global_without_seeding_tendency(tmp_path):
    _prefs_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _prefs_path(tmp_path).write_text(json.dumps({
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Global Xbox",
        "mappings": {"a": 0},
    }), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences?user_profile_id=dad")

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "global_fallback"
    assert body["preferences"]["profile_id"] == "xbox_360"
    assert "profile DAD" in body["warning"]
    assert "machine fallback mapping" in body["warning"]
    assert "profile-specific" in body["warning"]
    assert not _tendency_path(tmp_path, "dad").exists()


def test_corrupt_user_tendency_falls_back_to_global(tmp_path):
    path = _tendency_path(tmp_path, "dad")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not-json", encoding="utf-8")
    _prefs_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _prefs_path(tmp_path).write_text(json.dumps({
        "version": 2,
        "profile_id": "xbox_360",
        "gamepad_name": "Global Xbox",
        "mappings": {"a": 0},
    }), encoding="utf-8")

    response = _client(tmp_path).get("/api/local/console/gamepad/preferences?user_profile_id=dad")

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "global_fallback"
    assert "unreadable" in body["warning"]


def test_gamepad_preference_save_does_not_touch_chuck_or_trigger_writes(tmp_path, monkeypatch):
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("gamepad preference save must not trigger downstream writes")

    monkeypatch.setattr(console, "_console_wizard_manager", fail_if_called)

    response = _client(tmp_path).post(
        "/api/local/console/gamepad/preferences",
        json={
            "profile_id": "8bitdo_ultimate",
            "physical_alias": "apex",
            "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
            "mappings": {"a": 1},
            "deadzone": 0.15,
            "calibration": None,
        },
    )

    assert response.status_code == 200
    assert not (tmp_path / "config" / "mappings" / "controls.json").exists()
    assert not (tmp_path / "configs" / "console_wizard").exists()
