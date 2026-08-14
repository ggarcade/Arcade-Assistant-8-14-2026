import ast
import copy
import inspect
from pathlib import Path

import pytest

from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS
from backend.services.console_wizard_manager import ConsoleWizardManager
import backend.services.dolphin_controller_config_renderer as dolphin_renderer
from backend.services.dolphin_controller_config_parser import (
    parse_dolphin_controller_config_text,
)
from backend.services.dolphin_controller_config_renderer import (
    build_dolphin_controller_config_proposal,
    build_dolphin_native_player_mapping,
)


BASE_GCPAD_CONFIG = (
    "# Dolphin controller config\n"
    "\n"
    "[GCPad1]\n"
    "; player one\n"
    "Buttons/A = `Button A`\n"
    "Buttons/B = `Button B`\n"
    "Profile = Arcade\n"
    "Buttons/X =\n"
)


def _parsed_config(text=BASE_GCPAD_CONFIG):
    return parse_dolphin_controller_config_text(text)


def test_dolphin_native_mapping_compiles_distinct_p1_p2_devices_and_defaults():
    p1 = build_dolphin_native_player_mapping(
        player=1,
        mappings={},
        deadzone=0.15,
        joystick_index=1,
    )
    p2 = build_dolphin_native_player_mapping(
        player=2,
        mappings={},
        deadzone=0.2,
        joystick_index=3,
    )

    assert p1["GCPad1/Device"] == "XInput/1/Gamepad"
    assert p2["GCPad2/Device"] == "XInput/3/Gamepad"
    assert p1["GCPad1/Buttons/A"] == "`Button A`"
    assert p1["GCPad1/Buttons/Z"] == "Back"
    assert p1["GCPad1/Buttons/Start"] == "Start"
    assert p1["GCPad1/D-Pad/Up"] == "`Pad N`"
    assert p1["GCPad1/Triggers/L-Analog"] == "`Trigger L`"
    assert p1["GCPad1/Main Stick/Modifier"] == "`Thumb L`"
    assert p1["GCPad1/C-Stick/Modifier"] == "`Thumb R`"
    assert p1["GCPad1/Main Stick/Dead Zone"] == "15"
    assert p2["GCPad2/C-Stick/Dead Zone"] == "20"


def test_dolphin_native_mapping_translates_all_guided_button_overrides():
    mappings = {
        "a": 15,
        "b": "14",
        "x": 13,
        "y": 12,
        "l": 11,
        "r": 10,
        "zl": 9,
        "zr": 8,
        "select": 7,
        "start": 6,
        "l3": 5,
        "r3": 4,
        "up": 3,
        "down": 2,
        "left": 1,
        "right": 0,
    }

    result = build_dolphin_native_player_mapping(
        player=2,
        mappings=mappings,
        deadzone=0,
        joystick_index=2,
    )

    assert result["GCPad2/Buttons/A"] == "`Pad E`"
    assert result["GCPad2/Buttons/B"] == "`Pad W`"
    assert result["GCPad2/Triggers/L"] == "`Thumb R`"
    assert result["GCPad2/Triggers/L-Analog"] == "Start"
    assert result["GCPad2/Buttons/Z"] == "`Trigger R`"
    assert result["GCPad2/Main Stick/Modifier"] == "`Shoulder R`"
    assert result["GCPad2/D-Pad/Right"] == "`Button A`"


def test_dolphin_native_mapping_translates_supported_axes_with_y_polarity():
    result = build_dolphin_native_player_mapping(
        player=1,
        mappings={
            "up": "axis-1-neg",
            "down": "axis-1-pos",
            "left": "axis-0-neg",
            "right": "axis-0-pos",
        },
        deadzone=0.5,
        joystick_index=0,
    )

    assert result["GCPad1/D-Pad/Up"] == "`Left Y+`"
    assert result["GCPad1/D-Pad/Down"] == "`Left Y-`"
    assert result["GCPad1/D-Pad/Left"] == "`Left X-`"
    assert result["GCPad1/D-Pad/Right"] == "`Left X+`"
    assert result["GCPad1/Main Stick/Up"] == "`Left Y+`"
    assert result["GCPad1/C-Stick/Right"] == "`Right X+`"
    assert result["GCPad1/Main Stick/Dead Zone"] == "50"


def test_dolphin_native_mapping_rejects_untrusted_or_unsupported_values():
    base = {"player": 1, "mappings": {}, "deadzone": 0.15, "joystick_index": 1}
    invalid = (
        {**base, "player": 3},
        {**base, "player": True},
        {**base, "joystick_index": -1},
        {**base, "joystick_index": True},
        {**base, "deadzone": float("nan")},
        {**base, "deadzone": 0.51},
        {**base, "mappings": {"guide": 0}},
        {**base, "mappings": {"a": -1}},
        {**base, "mappings": {"a": 16}},
        {**base, "mappings": {"a": "axis-2-neg"}},
        {**base, "mappings": {"a": "\u0661"}},
        {**base, "mappings": {"a": True}},
    )

    for arguments in invalid:
        try:
            build_dolphin_native_player_mapping(**arguments)
        except ValueError:
            continue
        raise AssertionError(f"Expected invalid native Dolphin mapping: {arguments!r}")


def test_dolphin_native_mapping_is_pure_and_does_not_mutate_input(monkeypatch):
    mappings = {"a": 3, "up": "axis-1-neg"}
    before = copy.deepcopy(mappings)

    def fail_if_filesystem_is_touched(*args, **kwargs):
        raise AssertionError("Dolphin native compiler must not touch the filesystem")

    monkeypatch.setattr("builtins.open", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_text", fail_if_filesystem_is_touched)

    result = build_dolphin_native_player_mapping(
        player=1,
        mappings=mappings,
        deadzone=0.15,
        joystick_index=1,
    )

    assert mappings == before
    assert result["GCPad1/Buttons/A"] == "`Button Y`"


def _native_dolphin_manager(tmp_path: Path, monkeypatch):
    config_root = (
        tmp_path
        / "LaunchBox"
        / "Emulators"
        / "dolphin-2412-x64"
        / "Dolphin-x64"
        / "User"
        / "Config"
    )
    config_root.mkdir(parents=True)
    gcpad_path = config_root / "GCPadNew.ini"
    dolphin_ini_path = config_root / "Dolphin.ini"
    gcpad_original = (
        "# preserve this header\n"
        "[GCPad1]\n"
        "Device = XInput/0/Gamepad\n"
        "Buttons/A = `Button A`\n"
        "Main Stick/Calibration = preserve-p1\n"
        "[GCPad2]\n"
        "Device = DInput/0/Keyboard Mouse\n"
        "Main Stick/Calibration = preserve-p2\n"
        "[GCPad3]\n"
        "Device = DInput/0/Keyboard Mouse\n"
        "Profile = preserve-p3\n"
    ).encode("utf-8")
    dolphin_original = (
        "[Analytics]\n"
        "ID = preserve-analytics\n"
        "[Core]\n"
        "PauseOnFocusLost = True\n"
        "SIDevice0 = 6\n"
        "AdapterRumble0 = True\n"
    ).encode("utf-8")
    gcpad_path.write_bytes(gcpad_original)
    dolphin_ini_path.write_bytes(dolphin_original)

    manager = ConsoleWizardManager(
        tmp_path,
        {
            "sanctioned_paths": [
                ".aa",
                "backups",
                "config/mappings",
                "LaunchBox/Emulators/dolphin-2412-x64",
            ]
        },
    )
    monkeypatch.setattr(
        manager,
        "_domain_for_preview",
        lambda domain_id: {
            "id": domain_id,
            "display_name": "Dolphin",
            "classification": "live",
            "config_format": "ini",
            "capability": {"lane_status": "live", "config_path": None},
        },
    )
    return manager, gcpad_path, dolphin_ini_path, gcpad_original, dolphin_original


def _native_dolphin_players():
    return [
        {
            "player": 1,
            "profile_id": "8bitdo_ultimate",
            "mappings": {"a": 3, "up": "axis-1-neg"},
            "deadzone": 0.11,
            "calibration": {"left_stick": "centered"},
            "joystick_index": 99,
        },
        {
            "player": 2,
            "profile_id": "8bitdo_ultimate",
            "mappings": {"a": 2, "up": "axis-1-neg"},
            "deadzone": 0.22,
            "calibration": {"left_stick": "centered"},
            "joystick_index": 98,
        },
    ]


def _native_dolphin_physical_id(player):
    return f"controller-physical-v1:{player:032x}"


def _native_dolphin_preferences(players):
    return {
        "schema": "console_wizard_gamepad_preferences.v3",
        "version": 3,
        "players": [
            {
                **{
                    key: copy.deepcopy(value)
                    for key, value in player.items()
                    if key in {"player", "profile_id", "mappings", "deadzone", "calibration"}
                },
                # The persisted identity the compiler must bind against.
                "device_binding": {
                    "physical_device_id": _native_dolphin_physical_id(player["player"]),
                },
            }
            for player in players
        ],
    }


def _native_dolphin_roster(*, duplicate_index=False, interface="xinput", connected=True):
    return [
        {
            "player": player,
            "live_device": {
                "device_id": f"live-pad-{player}",
                "joystick_index": 1 if duplicate_index else player,
                "interface": interface,
                "xinput": interface == "xinput",
                "connected": connected,
                "source": "live_device_scan",
                "identity_contract": "controller_identity.v1",
                "physical_device_id": _native_dolphin_physical_id(player),
            },
        }
        for player in (1, 2)
    ]


def _compile_native_dolphin(manager, *, players=None, roster=None, preferences=None):
    players = players or _native_dolphin_players()
    return manager._setup_transaction_compile_dolphin_lane(
        user_profile_id="profile",
        players=players,
        resolved_roster=roster or _native_dolphin_roster(),
        preference_document=preferences or _native_dolphin_preferences(players),
    )


def test_dolphin_native_compiler_uses_live_roster_and_exact_two_file_target(
    tmp_path,
    monkeypatch,
):
    manager, _gcpad, _dolphin_ini, _gcpad_before, _dolphin_before = (
        _native_dolphin_manager(tmp_path, monkeypatch)
    )

    compiled = _compile_native_dolphin(manager)
    lane = compiled["lane"]

    assert lane["domain_id"] == "dolphin"
    assert lane["players"] == [1, 2]
    assert lane["certified_players"] == [1, 2]
    assert lane["mapping"]["GCPad1/Device"] == "XInput/1/Gamepad"
    assert lane["mapping"]["GCPad2/Device"] == "XInput/2/Gamepad"
    assert lane["mapping"]["GCPad1/Device"] != "XInput/99/Gamepad"
    assert lane["mapping"]["GCPad2/Device"] != "XInput/98/Gamepad"
    assert {
        Path(path).name for path in lane["adapter_entry"]["managed_files"]
    } == {"GCPadNew.ini", "Dolphin.ini"}
    assert sorted(compiled["source_digests"]) == [
        "dolphin:player1:profile:8bitdo_ultimate:bytes",
        "dolphin:player1:profile:8bitdo_ultimate:normalized",
        "dolphin:player2:profile:8bitdo_ultimate:bytes",
        "dolphin:player2:profile:8bitdo_ultimate:normalized",
    ]


@pytest.mark.parametrize(
    ("roster", "reason"),
    [
        (_native_dolphin_roster(duplicate_index=True), "distinct this-boot XInput slots"),
        (_native_dolphin_roster(interface="dinput"), "server-resolved XInput"),
        (_native_dolphin_roster(connected=False), "server-resolved XInput"),
    ],
)
def test_dolphin_native_compiler_rejects_untrusted_rosters(
    tmp_path,
    monkeypatch,
    roster,
    reason,
):
    manager, *_rest = _native_dolphin_manager(tmp_path, monkeypatch)

    with pytest.raises(ValueError, match=reason):
        _compile_native_dolphin(manager, roster=roster)


def test_dolphin_native_compiler_rejects_preference_drift_and_missing_profile(
    tmp_path,
    monkeypatch,
):
    manager, *_rest = _native_dolphin_manager(tmp_path, monkeypatch)
    players = _native_dolphin_players()
    drifted = _native_dolphin_preferences(players)
    drifted["players"][1]["deadzone"] = 0.3

    with pytest.raises(ValueError, match="changed after preference-v3 compilation"):
        _compile_native_dolphin(manager, players=players, preferences=drifted)

    monkeypatch.setattr(
        "backend.services.console_wizard_manager.get_profile_details",
        lambda _profile_id: None,
    )
    with pytest.raises(ValueError, match="profile is not installed"):
        _compile_native_dolphin(manager, players=players)


def test_dolphin_dispatcher_adds_native_lane_without_unlocking_remaining_inventory(
    tmp_path,
    monkeypatch,
):
    manager, *_rest = _native_dolphin_manager(tmp_path, monkeypatch)
    players = _native_dolphin_players()
    monkeypatch.setattr(
        manager,
        "_setup_transaction_compile_retroarch_lane",
        lambda **_kwargs: {
            "lane": {
                "domain_id": "retroarch",
                "status": "ready",
                "players": [1, 2],
                "mapping": {"input_player1_joypad_index": "1"},
            },
            "source_digests": {"retroarch:test": "digest"},
        },
    )
    capabilities = [
        {"domain_id": domain_id}
        for domain_id in manager._setup_transaction_inventory_domains()
    ]
    for capability in capabilities[:2]:
        capability.update({
            "certification_inventory": "golden_reference_wizard_lanes.v1",
            "ownership_lane": "wizard_console",
            "installed": True,
            "player_contract": "p1_p2",
            "required_external_gamepad_players": [1, 2],
            "binding_mode": "server_resolved_live",
            "requires_live_rebind": True,
            "clone_safe": True,
        })

    compiled = manager.setup_transaction_compile_api_lanes(
        cabinet_id="server-cabinet",
        user_profile_id="profile",
        players=players,
        resolved_roster=_native_dolphin_roster(),
        preference_document=_native_dolphin_preferences(players),
        capabilities=capabilities,
        inventory_version="golden_reference_wizard_lanes.v1",
    )

    assert compiled["status"] == "native_certification_pending"
    assert [lane["domain_id"] for lane in compiled["lanes"]] == ["retroarch", "dolphin"]
    assert compiled["pending_domains"] == [
        "pcsx2", "cemu", "rpcs3", "redream", "duckstation", "yuzu", "ppsspp",
    ]


def test_dolphin_native_apply_readback_and_exact_restore_preserve_unowned_data(
    tmp_path,
    monkeypatch,
):
    manager, gcpad_path, dolphin_ini_path, gcpad_before, dolphin_before = (
        _native_dolphin_manager(tmp_path, monkeypatch)
    )
    lane = _compile_native_dolphin(manager)["lane"]
    snapshot = manager.setup_transaction_snapshot_lane(lane)

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "applied"
    assert result["validation"]["status"] == "pass"
    gcpad_after = gcpad_path.read_text(encoding="utf-8")
    dolphin_after = dolphin_ini_path.read_text(encoding="utf-8")
    assert gcpad_after.count("[GCPad1]") == 1
    assert gcpad_after.count("[GCPad2]") == 1
    assert "Device = XInput/1/Gamepad" in gcpad_after
    assert "Device = XInput/2/Gamepad" in gcpad_after
    assert "Main Stick/Calibration = preserve-p1" in gcpad_after
    assert "Main Stick/Calibration = preserve-p2" in gcpad_after
    assert "[GCPad3]\nDevice = DInput/0/Keyboard Mouse\nProfile = preserve-p3" in gcpad_after
    assert "SIDevice0 = 6" in dolphin_after
    assert "SIDevice1 = 6" in dolphin_after
    assert "AdapterRumble1 = True" in dolphin_after
    assert "[Analytics]\nID = preserve-analytics" in dolphin_after

    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)

    assert restored["verified"] is True
    assert gcpad_path.read_bytes() == gcpad_before
    assert dolphin_ini_path.read_bytes() == dolphin_before


def test_dolphin_duplicate_managed_section_blocks_before_mutation(tmp_path, monkeypatch):
    manager, gcpad_path, dolphin_ini_path, _gcpad_before, _dolphin_before = (
        _native_dolphin_manager(tmp_path, monkeypatch)
    )
    gcpad_path.write_text(
        gcpad_path.read_text(encoding="utf-8") + "[GCPad2]\nDevice = XInput/9/Gamepad\n",
        encoding="utf-8",
    )
    before = gcpad_path.read_bytes()
    sidecar_before = dolphin_ini_path.read_bytes()

    with pytest.raises(ValueError, match="must be unique"):
        _compile_native_dolphin(manager)

    assert gcpad_path.read_bytes() == before
    assert dolphin_ini_path.read_bytes() == sidecar_before


def test_dolphin_legacy_projection_is_p1_only_and_requires_selected_live_slot():
    manager = object.__new__(ConsoleWizardManager)
    controls = {
        "p1.button1": {"pin": "1"},
        "p2.button1": {"pin": "2"},
    }
    mapping = manager._dolphin_mapping(controls, profile={"supported_players": 4})

    assert "GCPad1/Buttons/A" in mapping
    assert not any(key.startswith("GCPad2/") for key in mapping)
    bound = manager._dolphin_mapping_for_device(
        mapping,
        {
            "joystick_index": 4,
            "interface": "xinput",
            "xinput": True,
            "connected": True,
            "source": "live_device_scan",
            "identity_contract": "controller_identity.v1",
            "physical_device_id": f"controller-physical-v1:{4:032x}",
        },
    )
    assert "GCPad1/Device" not in bound
    assert bound["GCPad1/Buttons/A"] == mapping["GCPad1/Buttons/A"]
    assert manager._dolphin_core_settings(bound) == {
        "SIDevice0": "6",
        "AdapterRumble0": "True",
    }
    with pytest.raises(ValueError, match="physical controller identity"):
        manager._dolphin_mapping_for_device(mapping, {"joystick_index": 0})


def test_dolphin_legacy_configure_all_previews_but_never_applies_the_legacy_batch(
    tmp_path,
    monkeypatch,
):
    """Preview stays a dry run; the legacy 'ready lanes' apply door is retired."""

    import hashlib

    from fastapi import HTTPException

    from backend.services import device_scanner

    manager, gcpad_path, dolphin_ini_path, gcpad_before, dolphin_before = (
        _native_dolphin_manager(tmp_path, monkeypatch)
    )
    monkeypatch.setattr(
        manager,
        "_auto_configure_domains",
        lambda: [{
            "id": "dolphin",
            "display_name": "Dolphin",
            "classification": "live",
            "config_format": "ini",
            "capability": {"lane_status": "live", "config_path": None},
        }],
    )
    controls = {
        f"p{player}.{control}": {"pin": str(index), "type": "button"}
        for index, (player, control) in enumerate(
            (
                (player, control)
                for player in (1, 2)
                for control in (
                    "up", "down", "left", "right",
                    "button1", "button2", "button3", "button4",
                    "start", "coin",
                )
            ),
            start=1,
        )
    }
    physical_id = (
        "controller-physical-v1:"
        + hashlib.sha256(b"dolphin-legacy-physical").hexdigest()[:32]
    )
    interface_id = (
        "controller-interface-v1:"
        + hashlib.sha256(b"dolphin-legacy-interface").hexdigest()[:32]
    )
    device = device_scanner._ScannedDevice(
        {
            "device_id": interface_id,
            "physical_device_id": physical_id,
            "controller_interface_id": interface_id,
            "identity_contract": "controller_identity.v1",
            "identity_quality": "session_only",
            "product": "8BitDo Ultimate Wireless Controller",
            "name": "8BitDo Ultimate Wireless Controller",
            "manufacturer": "8BitDo",
            "connected": True,
            "source": "live_device_scan",
            "interface": "xinput",
            "joystick_index": 4,
            "controller_domain": "controller_wizard",
            "identity_proven": True,
            "endpoint_awake": True,
            "presence_contract": "controller_hotplug_presence.v1",
            "presence_proof_method": "controlled_endpoint_cycle.v1",
            "presence_proof_player": 1,
            "presence_proof_expires_in_seconds": 1800,
            "num_buttons": 16,
            "num_axes": 4,
            "num_hats": 1,
            "xinput": True,
        }
    )
    device._controller_identity = {
        "fixture_physical_basis": "dolphin-legacy-physical",
        "fixture_interface_basis": "dolphin-legacy-interface",
        "presence_contract": "controller_hotplug_presence.v1",
        "presence_proof_method": "controlled_endpoint_cycle.v1",
        "presence_proof_player": 1,
        "presence_proof_digest": hashlib.sha256(
            b"dolphin-legacy-presence-proof"
        ).hexdigest(),
    }
    device._wizard_sdl_identity = {
        "sdl_guid": "030003f05e0400008e02000000007200",
        "sdl_instance_id": 0,
    }

    with pytest.raises(HTTPException) as preview_refusal:
        manager.preview_auto_configure_all(
            device_id=device["device_id"],
            devices=[device],
            controls_override=controls,
        )
    assert preview_refusal.value.status_code == 409
    assert preview_refusal.value.detail["code"] == "legacy_batch_disabled"

    with pytest.raises(HTTPException) as refusal:
        manager.apply_auto_configure_all(
            plan_fingerprint="retired-subset-plan",
            device_id=device["device_id"],
            devices=[device],
            controls_override=controls,
        )

    assert refusal.value.status_code == 409
    assert refusal.value.detail["code"] == "legacy_batch_disabled"
    assert gcpad_path.read_bytes() == gcpad_before
    assert dolphin_ini_path.read_bytes() == dolphin_before


def test_dolphin_renderer_generates_proposed_gcpadnew_text_from_parsed_config():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"
    assert result["emulator"] == "dolphin"
    assert result["config_type"] == "gcpadnew_ini"
    assert result["proposed_text"] == (
        "# Dolphin controller config\n"
        "\n"
        "[GCPad1]\n"
        "; player one\n"
        "Buttons/A = `Button 1`\n"
        "Buttons/B = `Button B`\n"
        "Profile = Arcade\n"
        "Buttons/X =\n"
    )


def test_dolphin_renderer_updates_known_gcpad_binding():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/B": "`Button South`"}},
    )

    assert result["changes"] == [
        {
            "section": "GCPad1",
            "key": "Buttons/B",
            "old_value": "`Button B`",
            "new_value": "`Button South`",
        }
    ]
    assert result["change_summary"] == {
        "changed_sections": ["GCPad1"],
        "changed_keys": [{"section": "GCPad1", "key": "Buttons/B"}],
        "changed_key_count": 1,
    }
    assert "Buttons/B = `Button South`" in result["proposed_text"]


def test_dolphin_renderer_updates_multiple_sections_deterministically():
    parsed = _parsed_config(
        "[GCPad1]\n"
        "Buttons/B = `P1 B`\n"
        "[GCPad2]\n"
        "Buttons/B = `P2 B`\n"
    )

    result = build_dolphin_controller_config_proposal(
        parsed,
        {
            "GCPad2": {"Buttons/A": "`P2 A`", "Buttons/B": "`P2 South`"},
            "GCPad1": {"Buttons/A": "`P1 A`", "Buttons/B": "`P1 South`"},
        },
    )

    assert result["section_order"] == ["GCPad1", "GCPad2"]
    assert result["change_summary"]["changed_sections"] == ["GCPad1", "GCPad2"]
    assert result["changes"] == [
        {
            "section": "GCPad1",
            "key": "Buttons/B",
            "old_value": "`P1 B`",
            "new_value": "`P1 South`",
        },
        {
            "section": "GCPad1",
            "key": "Buttons/A",
            "old_value": None,
            "new_value": "`P1 A`",
        },
        {
            "section": "GCPad2",
            "key": "Buttons/B",
            "old_value": "`P2 B`",
            "new_value": "`P2 South`",
        },
        {
            "section": "GCPad2",
            "key": "Buttons/A",
            "old_value": None,
            "new_value": "`P2 A`",
        },
    ]


def test_dolphin_renderer_preserves_unknown_keys():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert "Profile = Arcade" in result["proposed_text"]


def test_dolphin_renderer_preserves_empty_bindings_when_untouched():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert "Buttons/X =\n" in result["proposed_text"]
    assert not any(change["key"] == "Buttons/X" for change in result["changes"])


def test_dolphin_renderer_preserves_header_lines_and_section_order():
    parsed = _parsed_config(
        "# header one\n"
        "; header two\n"
        "[GCPad2]\n"
        "Buttons/A = `P2 A`\n"
        "[GCPad1]\n"
        "Buttons/A = `P1 A`\n"
    )

    result = build_dolphin_controller_config_proposal(
        parsed,
        {"GCPad1": {"Buttons/A": "`P1 New`"}},
    )

    assert result["section_order"] == ["GCPad2", "GCPad1"]
    assert result["proposed_text"].startswith("# header one\n; header two\n[GCPad2]\n")
    assert result["proposed_text"].index("[GCPad2]") < result["proposed_text"].index("[GCPad1]")


def test_dolphin_renderer_reports_unsupported_binding_keys():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"A": "`Button A`", "Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"
    assert any(
        warning["section"] == "GCPad1"
        and warning["key"] == "A"
        and "Unsupported Dolphin GCPad binding key" in warning["reason"]
        for warning in result["warnings"]
    )
    assert all(change["key"] != "A" for change in result["changes"])


def test_dolphin_renderer_rejects_invalid_section_names():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"Pad1": {"Buttons/A": "`Button A`"}},
    )

    assert result["status"] == "invalid"
    assert result["proposed_text"] == ""
    assert result["changes"] == []
    assert any("Expected GCPad1 through GCPad4" in warning["reason"] for warning in result["warnings"])


def test_dolphin_renderer_handles_no_requested_changes_cleanly():
    result = build_dolphin_controller_config_proposal(_parsed_config(), {})

    assert result["status"] == "no_changes"
    assert result["changes"] == []
    assert result["change_summary"]["changed_key_count"] == 0
    assert result["proposed_text"] == BASE_GCPAD_CONFIG


def test_dolphin_renderer_rejects_invalid_parsed_config_clearly():
    result = build_dolphin_controller_config_proposal(
        {"emulator": "dolphin", "config_type": "not_gcpad"},
        {"GCPad1": {"Buttons/A": "`Button A`"}},
    )

    assert result["status"] == "invalid"
    assert result["proposed_text"] == ""
    assert any("not a Dolphin GCPadNew.ini parse result" in warning["reason"] for warning in result["warnings"])


def test_dolphin_renderer_does_not_mutate_parsed_input():
    parsed = _parsed_config()
    before = copy.deepcopy(parsed)

    build_dolphin_controller_config_proposal(
        parsed,
        {"GCPad1": {"Buttons/A": "`Button 1`", "Buttons/Y": "`Button Y`"}},
    )

    assert parsed == before


def test_dolphin_renderer_does_not_read_or_write_files(monkeypatch):
    def fail_if_filesystem_is_touched(*args, **kwargs):
        raise AssertionError("Dolphin renderer must not touch the filesystem")

    monkeypatch.setattr("builtins.open", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "read_bytes", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_text", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "write_bytes", fail_if_filesystem_is_touched)
    monkeypatch.setattr(Path, "mkdir", fail_if_filesystem_is_touched)

    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["status"] == "proposed"


def test_dolphin_renderer_does_not_import_adapters_or_generate_configs():
    source = inspect.getsource(dolphin_renderer)
    tree = ast.parse(source)
    imported_modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)

    assert imported_modules == {
        "__future__",
        "typing",
        "dolphin_controller_config_parser",
    }
    assert "config/mappings/controls.json" not in source


def test_dolphin_renderer_does_not_expand_live_write_domains():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["safety"]["safe_for_apply"] is False


def test_dolphin_renderer_returns_read_only_safety_metadata():
    result = build_dolphin_controller_config_proposal(
        _parsed_config(),
        {"GCPad1": {"Buttons/A": "`Button 1`"}},
    )

    assert result["safety"] == {
        "read_only": True,
        "renders_text_only": True,
        "file_io": False,
        "writes_files": False,
        "creates_directories": False,
        "live_write_authority": "none",
        "safe_for_apply": False,
        "byte_exact_reconstruction": False,
        "calls_emulator_adapters": False,
        "calls_generate_configs": False,
        "reads_chuck_controls_json": False,
    }
    assert result["provenance"]["generated_by"] == (
        "dolphin_controller_config_renderer_v1"
    )
    assert any(
        "does not claim byte-exact reconstruction" in note
        for note in result["provenance"]["notes"]
    )
