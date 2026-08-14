import copy
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services.console_wizard_domains import (
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
)
from backend.services.console_wizard_manager import (
    ConsoleWizardManager,
    _ResolvedLiveDevice,
)


DUCKSTATION_RELATIVE = "Emulators/DuckStation/settings.ini"
FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "wizard_native_configs"
    / "duckstation_settings_input_excerpt.ini"
)
GUID = "030000005e0400008e02000000000000"
GUID_ALT = "03000000c82d00000631000000000000"
SDL_CONTROLLER_MAPPING = {
    "a": "b0",
    "b": "b1",
    "x": "b2",
    "y": "b3",
    "back": "b8",
    "start": "b9",
    "leftstick": "b10",
    "rightstick": "b11",
    "leftshoulder": "b4",
    "rightshoulder": "b5",
    "dpup": "b12",
    "dpdown": "b13",
    "dpleft": "b14",
    "dpright": "b15",
    "leftx": "a0",
    "lefty": "a1",
    "rightx": "a3",
    "righty": "a4",
    "lefttrigger": "+a2",
    "righttrigger": "+a5",
}
GUIDED_MAPPINGS = {
    "a": 0,
    "b": 1,
    "x": 2,
    "y": 3,
    "l": 4,
    "r": 5,
    "zl": 6,
    "zr": 7,
    "select": 8,
    "start": 9,
    "l3": 10,
    "r3": 11,
    "up": 12,
    "down": 13,
    "left": 14,
    "right": 15,
}


def _manifest() -> dict:
    return {
        "sanctioned_paths": list(
            dict.fromkeys(
                [
                    "config/mappings",
                    "configs/console_wizard",
                    "state",
                    "state/console_wizard",
                    "backups",
                    "logs",
                    *DEFAULT_SANCTIONED_PATHS,
                ]
            )
        )
    }


def _manager(root: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(root, _manifest())


def _target(root: Path) -> Path:
    return root / DUCKSTATION_RELATIVE


def _install(root: Path, *, settings: bytes | None = None) -> tuple[Path, bytes, bytes]:
    target = _target(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(FIXTURE.read_bytes() if settings is None else settings)
    exe_bytes = b"certified-duckstation-test-executable"
    sdl_bytes = b"certified-duckstation-test-sdl3"
    (target.parent / ConsoleWizardManager.DUCKSTATION_EXE_NAME).write_bytes(exe_bytes)
    (target.parent / ConsoleWizardManager.DUCKSTATION_SDL3_NAME).write_bytes(sdl_bytes)
    (target.parent / ConsoleWizardManager.DUCKSTATION_PORTABLE_MARKER_NAME).write_bytes(b"")
    return target, exe_bytes, sdl_bytes


def _certify_test_build(
    manager: ConsoleWizardManager,
    exe_bytes: bytes,
    sdl_bytes: bytes,
) -> None:
    manager.DUCKSTATION_CERTIFIED_EXE_SHA256 = hashlib.sha256(exe_bytes).hexdigest()
    manager.DUCKSTATION_CERTIFIED_SDL3_SHA256 = hashlib.sha256(sdl_bytes).hexdigest()


def _physical_id(player: int) -> str:
    return f"controller-physical-v1:{player:032x}"


def _device(player: int, *, slot: int, guid: str = GUID) -> _ResolvedLiveDevice:
    device = _ResolvedLiveDevice(
        {
            "device_id": f"wizard-device-{player}",
            "product": "8BitDo Ultimate Wireless Controller",
            "manufacturer": "8BitDo",
            "connected": True,
            "source": "live_device_scan",
            "interface": "xinput",
            "joystick_index": slot,
            "controller_domain": "controller_wizard",
            "xinput": True,
            "identity_contract": "controller_identity.v1",
            "physical_device_id": _physical_id(player),
        }
    )
    device._wizard_sdl_identity = {
        "sdl_guid": guid,
        "sdl_instance_id": 100 + player,
        "sdl_controller_mapping": copy.deepcopy(SDL_CONTROLLER_MAPPING),
    }
    return device


def _roster(*, p1_slot: int = 1, p2_slot: int = 3, same_guid: bool = True) -> list[dict]:
    return [
        {"player": 1, "live_device": _device(1, slot=p1_slot, guid=GUID)},
        {
            "player": 2,
            "live_device": _device(
                2,
                slot=p2_slot,
                guid=GUID if same_guid else GUID_ALT,
            ),
        },
    ]


def _runtime_devices(
    *, p1_slot: int = 1, p2_slot: int = 3, same_guid: bool = True
) -> list[dict]:
    return [
        {
            "enumeration_index": 0,
            "instance_id": 501,
            "native_player_id": p1_slot,
            "guid": GUID,
            "vendor": 0x045E,
            "product": 0x028E,
            "name": "8BitDo Ultimate Wireless Controller",
        },
        {
            "enumeration_index": 1,
            "instance_id": 777,
            "native_player_id": p2_slot,
            "guid": GUID if same_guid else GUID_ALT,
            "vendor": 0x045E,
            "product": 0x028E,
            "name": "8BitDo Ultimate Wireless Controller",
        },
    ]


def _players() -> list[dict]:
    return [
        {
            "player": player,
            "profile_id": "8bitdo_ultimate",
            "mappings": copy.deepcopy(GUIDED_MAPPINGS),
            "deadzone": 0.1 * player,
            "calibration": {"left_stick": "verified"},
            # Client/saved indices are evidence only and must be ignored.
            "joystick_index": 90 + player,
        }
        for player in (1, 2)
    ]


def _preferences(players: list[dict]) -> dict:
    return {
        "schema": "console_wizard_gamepad_preferences.v3",
        "players": [
            {
                **{
                    key: copy.deepcopy(value)
                    for key, value in player.items()
                    if key in {"player", "profile_id", "mappings", "deadzone", "calibration"}
                },
                # The persisted identity the compiler must bind against.
                "device_binding": {
                    "physical_device_id": _physical_id(player["player"]),
                },
            }
            for player in players
        ],
    }


def _prepare(
    tmp_path: Path,
    monkeypatch,
    *,
    runtime_devices: list[dict] | None = None,
) -> tuple[ConsoleWizardManager, Path, list[dict], list[dict]]:
    target, exe_bytes, sdl_bytes = _install(tmp_path)
    manager = _manager(tmp_path)
    _certify_test_build(manager, exe_bytes, sdl_bytes)
    devices = copy.deepcopy(runtime_devices or _runtime_devices())
    monkeypatch.setattr(manager, "_duckstation_process_state", lambda: {"running": False})
    monkeypatch.setattr(
        manager,
        "_duckstation_sdl_runtime_devices",
        lambda _path: copy.deepcopy(devices),
    )
    @contextmanager
    def launch_gate(_executable):
        yield

    monkeypatch.setattr(manager, "_duckstation_executable_mutation_gate", launch_gate)
    players = _players()
    return manager, target, players, _roster()


def _compile(
    manager: ConsoleWizardManager,
    players: list[dict],
    roster: list[dict],
) -> dict:
    return manager._setup_transaction_compile_duckstation_lane(
        user_profile_id="operator",
        players=players,
        resolved_roster=roster,
        preference_document=_preferences(players),
    )


def test_native_compiler_produces_distinct_sdl_p1_p2_without_identity_leaks(
    tmp_path,
    monkeypatch,
):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)

    compiled = _compile(manager, players, roster)
    lane = compiled["lane"]
    entry = lane["adapter_entry"]
    native_players = lane["mapping"]["players"]

    assert lane["domain_id"] == "duckstation"
    assert lane["requested_players"] == [1, 2]
    assert lane["certified_players"] == [1, 2]
    assert lane["planned_players"] == [1, 2]
    assert lane["mapping"]["schema"] == manager.DUCKSTATION_SETUP_MAPPING_SCHEMA
    assert entry["adapter"] == manager.DUCKSTATION_SETUP_ADAPTER
    assert entry["managed_files"] == [DUCKSTATION_RELATIVE]
    assert [row["native_player_id"] for row in native_players] == [1, 3]
    assert native_players[0]["values"]["Cross"] == "SDL-1/A"
    assert native_players[1]["values"]["Cross"] == "SDL-3/A"
    assert native_players[0]["values"]["AnalogDeadzone"] == "0.100000"
    assert native_players[1]["values"]["AnalogDeadzone"] == "0.200000"
    assert {
        "duckstation:settings.ini:bytes",
        "duckstation:executable:bytes",
        "duckstation:sdl3:bytes",
        "duckstation:portable-marker:bytes",
        "duckstation:sdl3:runtime_devices",
    }.issubset(compiled["source_digests"])

    public_plan = json.dumps(compiled, sort_keys=True)
    assert "wizard-device-1" not in public_plan
    assert "wizard-device-2" not in public_plan
    assert GUID not in public_plan
    assert "sdl_instance_id" not in public_plan
    assert "sdl_controller_mapping" not in public_plan
    assert '"joystick_index"' not in public_plan


def test_native_renderer_upgrades_fixture_and_preserves_unrelated_ini_content(
    tmp_path,
    monkeypatch,
):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    original = target.read_bytes()
    compiled = _compile(manager, players, roster)

    proposed = manager._duckstation_render_native_pair_bytes(
        original,
        compiled["lane"]["mapping"]["players"],
    )
    text = proposed.decode("utf-8")

    assert "[ControllerPorts]" in text
    assert "PointerXScale = 8" in text
    assert "SDLControllerEnhancedMode = false" in text
    assert "SDLPS5PlayerLED = false" in text
    assert "Cross = SDL-1/A" in text
    assert "Circle = SDL-1/B" in text
    assert "Square = SDL-1/X" in text
    assert "Triangle = SDL-1/Y" in text
    assert "L2 = SDL-1/+LeftTrigger" in text
    assert "Start = SDL-1/Start" in text
    assert "Select = SDL-1/Back" in text
    assert "Up = SDL-1/DPadUp" in text
    assert "LLeft = SDL-1/-LeftX" in text
    assert "RDown = SDL-1/+RightY" in text
    assert "Cross = SDL-3/A" in text
    assert text.count("Type = AnalogController") == 2
    assert "Type = None" not in text
    assert "Keyboard/" not in text
    assert "p1.button1" not in text
    assert manager._duckstation_render_native_pair_bytes(
        proposed,
        compiled["lane"]["mapping"]["players"],
    ) == proposed


def test_native_renderer_preserves_bom_crlf_comments_and_unknown_pad_keys():
    manager = _manager(Path("."))
    mapping = copy.deepcopy(SDL_CONTROLLER_MAPPING)
    p1 = manager._duckstation_native_player_values(
        GUIDED_MAPPINGS,
        0.15,
        native_player_id=2,
        controller_mapping=mapping,
    )
    p2 = manager._duckstation_native_player_values(
        GUIDED_MAPPINGS,
        0.2,
        native_player_id=3,
        controller_mapping=mapping,
    )
    original = (
        b"\xef\xbb\xbf[InputSources]\r\nSDL = false ; keep\r\nCustomSource = yes\r\n"
        b"\r\n[Pad1]\r\nType = None\r\nRumbleScale = 0.75\r\n"
        b"\r\n[Pad2]\r\nType = None\r\nCustomPadOption = keep\r\n"
        b"\r\n[Hotkeys]\r\nTogglePause = Keyboard/Space\r\n"
    )

    proposed = manager._duckstation_render_native_pair_bytes(
        original,
        [
            {"player": 1, "native_player_id": 2, "values": p1},
            {"player": 2, "native_player_id": 3, "values": p2},
        ],
    )

    assert proposed.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in proposed
    assert b"SDL = true ; keep\r\n" in proposed
    assert b"CustomSource = yes\r\n" in proposed
    assert b"RumbleScale = 0.75\r\n" in proposed
    assert b"CustomPadOption = keep\r\n" in proposed
    assert b"[Hotkeys]\r\nTogglePause = Keyboard/Space\r\n" in proposed


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda mappings: mappings.pop("start"), "exactly the 16"),
        (lambda mappings: mappings.__setitem__("a", mappings["b"]), "one physical input twice"),
        (lambda mappings: mappings.__setitem__("up", "axis-9-neg"), "invalid or unsupported"),
    ],
)
def test_native_mapping_rejects_incomplete_duplicate_or_unsupported_inputs(mutate, message):
    manager = _manager(Path("."))
    mappings = copy.deepcopy(GUIDED_MAPPINGS)
    mutate(mappings)

    with pytest.raises(ValueError, match=message):
        manager._duckstation_native_player_values(
            mappings,
            0.15,
            native_player_id=0,
            controller_mapping=SDL_CONTROLLER_MAPPING,
        )


def test_native_mapping_supports_proven_left_stick_direction_axes():
    manager = _manager(Path("."))
    mappings = copy.deepcopy(GUIDED_MAPPINGS)
    mappings.update(
        {
            "up": "axis-1-neg",
            "down": "axis-1-pos",
            "left": "axis-0-neg",
            "right": "axis-0-pos",
        }
    )

    values = manager._duckstation_native_player_values(
        mappings,
        0.15,
        native_player_id=2,
        controller_mapping=SDL_CONTROLLER_MAPPING,
    )

    assert {key: values[key] for key in ("Up", "Down", "Left", "Right")} == {
        "Up": "SDL-2/-LeftY",
        "Down": "SDL-2/+LeftY",
        "Left": "SDL-2/-LeftX",
        "Right": "SDL-2/+LeftX",
    }


def test_native_mapping_translates_custom_face_assignment_through_live_sdl_map():
    manager = _manager(Path("."))
    mappings = copy.deepcopy(GUIDED_MAPPINGS)
    mappings["a"], mappings["y"] = mappings["y"], mappings["a"]

    values = manager._duckstation_native_player_values(
        mappings,
        0.15,
        native_player_id=2,
        controller_mapping=SDL_CONTROLLER_MAPPING,
    )

    assert values["Cross"] == "SDL-2/Y"
    assert values["Triangle"] == "SDL-2/A"


@pytest.mark.parametrize(
    "runtime_devices",
    [
        [
            *_runtime_devices(),
            {
                **_runtime_devices()[0],
                "enumeration_index": 2,
                "instance_id": 999,
            },
        ],
        [
            {**_runtime_devices()[0], "native_player_id": -1},
            _runtime_devices()[1],
        ],
    ],
)
def test_compiler_fails_closed_on_ambiguous_or_unassigned_native_id(
    tmp_path,
    monkeypatch,
    runtime_devices,
):
    manager, _target_path, players, roster = _prepare(
        tmp_path,
        monkeypatch,
        runtime_devices=runtime_devices,
    )

    with pytest.raises(ValueError, match="uniquely bind"):
        _compile(manager, players, roster)


def test_compiler_fails_closed_when_private_sdl_evidence_is_missing(tmp_path, monkeypatch):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)
    roster[0]["live_device"]._wizard_sdl_identity = None

    with pytest.raises(ValueError, match="incomplete"):
        _compile(manager, players, roster)


def test_compiler_rejects_duplicate_private_sdl_instance(tmp_path, monkeypatch):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)
    roster[1]["live_device"]._wizard_sdl_identity["sdl_instance_id"] = 101

    with pytest.raises(ValueError, match="same native controller"):
        _compile(manager, players, roster)


def test_runtime_resolver_rejects_build_drift_and_ambiguous_install(tmp_path, monkeypatch):
    manager, target, _players_rows, _roster_rows = _prepare(tmp_path, monkeypatch)
    (target.parent / manager.DUCKSTATION_EXE_NAME).write_bytes(b"changed")
    with pytest.raises(ValueError, match="executable changed"):
        manager._duckstation_setup_resolve_runtime()

    target, exe_bytes, sdl_bytes = _install(tmp_path)
    _certify_test_build(manager, exe_bytes, sdl_bytes)
    second = tmp_path / "LaunchBox" / "Emulators" / "DuckStation" / "settings.ini"
    second.parent.mkdir(parents=True, exist_ok=True)
    second.write_bytes(FIXTURE.read_bytes())
    with pytest.raises(ValueError, match="exactly one"):
        manager._duckstation_setup_resolve_runtime()


def test_sdl_runtime_enumeration_uses_hash_pinned_isolated_child(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    original = tmp_path / manager.DUCKSTATION_SDL3_NAME
    sdl_bytes = b"certified-sdl3-for-isolated-enumeration"
    original.write_bytes(sdl_bytes)
    manager.DUCKSTATION_CERTIFIED_SDL3_SHA256 = hashlib.sha256(sdl_bytes).hexdigest()
    observed = {}

    def fake_run(command, **kwargs):
        isolated = Path(command[-1])
        observed.update(
            {
                "command": command,
                "isolated": isolated,
                "bytes": isolated.read_bytes(),
                "cwd": kwargs["cwd"],
            }
        )
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "schema": "duckstation_sdl3_devices.v1",
                    "devices": _runtime_devices(),
                }
            ),
            stderr="",
        )

    monkeypatch.setattr(
        "backend.services.console_wizard_manager.subprocess.run",
        fake_run,
    )

    rows = manager._duckstation_sdl_runtime_devices(original)

    assert rows == _runtime_devices()
    assert observed["command"][1:3] == ["-I", "-c"]
    assert "ctypes.WinDLL(path, winmode=0x00000900)" in observed["command"][3]
    assert observed["isolated"] != original
    assert observed["bytes"] == sdl_bytes
    assert Path(observed["cwd"]) == observed["isolated"].parent


def test_snapshot_apply_readback_and_exact_restore_use_native_pair(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    original = target.read_bytes()
    lane = _compile(manager, players, roster)["lane"]

    snapshot = manager.setup_transaction_snapshot_lane(lane)
    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "applied"
    assert result["adapter"] == manager.DUCKSTATION_SETUP_ADAPTER
    assert result["players"] == [1, 2]
    assert result["validation"]["status"] == "pass"
    assert target.read_bytes() != original
    assert b"Cross = SDL-1/A" in target.read_bytes()
    assert b"Cross = SDL-3/A" in target.read_bytes()

    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)
    assert restored["verified"] is True
    assert target.read_bytes() == original


def test_apply_holds_launch_gate_through_final_check_write_and_readback(
    tmp_path,
    monkeypatch,
):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]
    events = []

    @contextmanager
    def launch_gate(executable):
        assert executable == target.parent / manager.DUCKSTATION_EXE_NAME
        events.append("gate_enter")
        try:
            yield
        finally:
            events.append("gate_exit")

    def process_state():
        assert events == ["gate_enter"]
        events.append("process_check")
        return {"running": False}

    def writer(path, payload):
        assert events == ["gate_enter", "process_check"]
        events.append("write")
        path.write_bytes(payload)

    monkeypatch.setattr(manager, "_duckstation_executable_mutation_gate", launch_gate)
    monkeypatch.setattr(manager, "_duckstation_process_state", process_state)
    monkeypatch.setattr(manager, "_atomic_replace_and_verify", writer)

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "applied"
    assert events == ["gate_enter", "process_check", "write", "gate_exit"]


@pytest.mark.parametrize("process_state", [{"running": True}, {"running": None}])
def test_apply_blocks_running_or_unknown_process_without_writing(
    tmp_path,
    monkeypatch,
    process_state,
):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    original = target.read_bytes()
    lane = _compile(manager, players, roster)["lane"]
    monkeypatch.setattr(manager, "_duckstation_process_state", lambda: process_state)
    writes = []
    monkeypatch.setattr(
        manager,
        "_atomic_replace_and_verify",
        lambda *_args: writes.append(True),
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert not writes
    assert target.read_bytes() == original


def test_apply_blocks_source_drift_before_atomic_writer(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]
    target.write_bytes(target.read_bytes() + b"\n# external drift\n")
    drifted = target.read_bytes()
    writes = []
    monkeypatch.setattr(
        manager,
        "_atomic_replace_and_verify",
        lambda *_args: writes.append(True),
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "duckstation_pair_source_drift"
    assert not writes
    assert target.read_bytes() == drifted


def test_apply_blocks_native_device_drift_before_atomic_writer(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    original = target.read_bytes()
    lane = _compile(manager, players, roster)["lane"]
    changed_runtime = _runtime_devices()
    changed_runtime[1]["instance_id"] = 778
    monkeypatch.setattr(
        manager,
        "_duckstation_sdl_runtime_devices",
        lambda _path: copy.deepcopy(changed_runtime),
    )
    writes = []
    monkeypatch.setattr(
        manager,
        "_atomic_replace_and_verify",
        lambda *_args: writes.append(True),
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "duckstation_pair_source_drift"
    assert not writes
    assert target.read_bytes() == original


def test_apply_failure_leaves_exact_outer_snapshot_available_for_restore(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    original = target.read_bytes()
    lane = _compile(manager, players, roster)["lane"]
    snapshot = manager.setup_transaction_snapshot_lane(lane)

    def broken_writer(path: Path, _payload: bytes) -> None:
        path.write_bytes(b"partial")

    monkeypatch.setattr(manager, "_atomic_replace_and_verify", broken_writer)
    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "failed"
    assert result["failure_code"] == "duckstation_pair_apply_failed"
    assert target.read_bytes() == b"partial"
    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)
    assert restored["verified"] is True
    assert target.read_bytes() == original


def test_unchanged_native_lane_does_not_dispatch_writer(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    first = _compile(manager, players, roster)["lane"]
    target.write_bytes(
        manager._duckstation_render_native_pair_bytes(
            target.read_bytes(), first["mapping"]["players"]
        )
    )
    lane = _compile(manager, players, roster)["lane"]
    writes = []
    monkeypatch.setattr(
        manager,
        "_atomic_replace_and_verify",
        lambda *_args: writes.append(True),
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert lane["status"] == "unchanged"
    assert result["status"] == "unchanged"
    assert not writes


def test_legacy_keyboard_adapter_is_retired_and_unreachable(tmp_path, monkeypatch):
    _install(tmp_path)
    manager = _manager(tmp_path)
    base = {
        "emulator": "duckstation",
        "display_name": "DuckStation",
        "config_format": "ini",
        "target_file": DUCKSTATION_RELATIVE,
        "status": "pending",
        "operation": "none",
        "has_changes": False,
        "backup_path": None,
        "validation": None,
    }

    entry = manager._build_auto_configure_duckstation_entry(base, {})

    legacy_calls = []
    monkeypatch.setattr(
        manager,
        "_apply_auto_configure_duckstation_entry",
        lambda *_args: legacy_calls.append(True),
    )
    result = manager._apply_auto_configure_ready_entry(entry, {})

    assert entry["status"] == "blocked"
    assert entry["safety"]["adapter"] == "duckstation_legacy_writer_retired"
    assert entry["safety"]["receipt_setup_required"] is True
    assert entry["safety"]["adapter"] != manager.DUCKSTATION_SETUP_ADAPTER
    assert result["status"] == "blocked"
    assert not legacy_calls
    assert manager.DUCKSTATION_MANAGED_SECTIONS == ("InputSources", "Pad1")
    assert manager.DUCKSTATION_NATIVE_MANAGED_SECTIONS == (
        "InputSources",
        "Pad1",
        "Pad2",
    )


def test_dispatcher_includes_duckstation_without_falsely_completing_inventory(
    tmp_path,
    monkeypatch,
):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)
    already_certified = {"retroarch", "dolphin", "pcsx2", "cemu", "rpcs3"}

    def stub(domain_id: str):
        return lambda **_kwargs: {
            "lane": {"domain_id": domain_id},
            "source_digests": {f"{domain_id}:test": "0" * 64},
        }

    for domain_id in already_certified:
        monkeypatch.setattr(
            manager,
            f"_setup_transaction_compile_{domain_id}_lane",
            stub(domain_id),
        )
    compilable = already_certified | {"duckstation"}
    capabilities = []
    for domain_id in manager._setup_transaction_inventory_domains():
        if domain_id not in compilable:
            capabilities.append({"domain_id": domain_id})
            continue
        capabilities.append(
            {
                "domain_id": domain_id,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": True,
                "player_contract": "p1_p2",
                "required_external_gamepad_players": [1, 2],
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
        )

    result = manager.setup_transaction_compile_api_lanes(
        cabinet_id="cabinet",
        user_profile_id="operator",
        players=players,
        resolved_roster=roster,
        preference_document=_preferences(players),
        capabilities=capabilities,
        inventory_version=GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    )

    assert result["status"] == "native_certification_pending"
    assert "duckstation" in {lane["domain_id"] for lane in result["lanes"]}
    assert result["pending_domains"] == ["redream", "yuzu", "ppsspp"]
