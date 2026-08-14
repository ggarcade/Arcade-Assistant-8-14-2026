"""Tests for Controller Wizard emulator-domain classification."""

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from backend.services.console_wizard_domains import (
    CONFIG_SCOPE_GENERATED_SNAPSHOT,
    CONFIG_SCOPE_GLOBAL,
    CONFIG_SCOPE_PER_GAME,
    CONFIG_SCOPE_PROFILE,
    CONFIG_SCOPE_UNKNOWN,
    CONFIG_SCOPE_USER_PROFILE,
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    GOLDEN_REFERENCE_WIZARD_LANES_V1,
    LANE_AUDIT_ONLY,
    LANE_CHUCK_ARCADE,
    LANE_POLICY_EXCLUDED,
    LANE_UNSUPPORTED,
    LANE_WIZARD_CONSOLE,
    LANE_WIZARD_HANDHELD,
    LIVE_WRITE_DOMAIN_IDS,
    PROFILE_DIR,
    STATUS_DEFERRED,
    STATUS_EXCLUDED,
    STATUS_LIVE,
    STATUS_PREVIEW_ONLY,
    STATUS_SNAPSHOT_ONLY,
    STATUS_UNSUPPORTED_DEAD,
    build_console_wizard_domain_inventory,
    build_golden_reference_wizard_capabilities,
    is_live_write_enabled,
    is_snapshot_enabled,
)
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.device_scanner import _ScannedDevice
from backend.services.emulator_discovery import EmulatorDiscoveryService, EmulatorInfo
from backend.services.emulator_registry import EmulatorRegistry


MINIMUM_CONTROLLER_CONFIG_DOMAINS = {
    "retroarch",
    "dolphin",
    "cemu",
    "rpcs3",
    "redream",
    "citra",
    "duckstation",
    "ppsspp",
    "vita3k",
    "xenia",
    "yuzu",
    "pcsx2",
    "project64",
    "mesen",
    "snes9x",
    "melonds",
    "saturn",
    "epsxe",
    "cxbx",
    "pinballfx",
    "daphne",
    "daffy",
    "teknoparrot",
    "mame",
    "mame_gamepad",
    "demul",
    "flycast",
    "flycast_dreamcast",
    "hypseus",
    "model2",
    "supermodel",
}

KNOWN_CONFIG_SCOPES = {
    CONFIG_SCOPE_GLOBAL,
    CONFIG_SCOPE_PROFILE,
    CONFIG_SCOPE_PER_GAME,
    CONFIG_SCOPE_USER_PROFILE,
    CONFIG_SCOPE_GENERATED_SNAPSHOT,
    CONFIG_SCOPE_UNKNOWN,
}


def _domain_map(records):
    return {record["id"]: record for record in records}


def _mock_manifest():
    return {
        "sanctioned_paths": [
            "config/mappings",
            "configs/console_wizard",
            "state",
            "state/console_wizard",
            "backups",
            "logs",
        ]
    }


def _info(
    emulator_type: str,
    name: str | None = None,
    config_path: Path | None = None,
) -> EmulatorInfo:
    return EmulatorInfo(
        name=name or emulator_type,
        type=emulator_type,
        path=Path(f"/fake/{emulator_type}"),
        executable=None,
        config_path=config_path,
        config_format="ini",
        enabled=True,
        priority=50,
    )


def _complete_controls():
    controls = {}
    for player in ("p1", "p2"):
        controls.update(
            {
                f"{player}.up": {"pin": f"{player}-up", "type": "button"},
                f"{player}.down": {"pin": f"{player}-down", "type": "button"},
                f"{player}.left": {"pin": f"{player}-left", "type": "button"},
                f"{player}.right": {"pin": f"{player}-right", "type": "button"},
                f"{player}.button1": {"pin": f"{player}-b1", "type": "button"},
                f"{player}.button2": {"pin": f"{player}-b2", "type": "button"},
                f"{player}.button3": {"pin": f"{player}-b3", "type": "button"},
                f"{player}.button4": {"pin": f"{player}-b4", "type": "button"},
                f"{player}.start": {"pin": f"{player}-start", "type": "button"},
                f"{player}.coin": {"pin": f"{player}-coin", "type": "button"},
            }
        )
    return controls


def _opaque_controller_id(kind: str, label: str) -> str:
    digest = hashlib.sha256(f"{kind}\0{label}".encode("utf-8")).hexdigest()
    return f"{kind}-v1:{digest[:32]}"


def _live_wizard_device(
    label: str,
    *,
    interface: str = "xinput",
    joystick_index: int = 0,
    physical_label: str | None = None,
    interface_label: str | None = None,
    identity_quality: str = "stable",
    presence_proof_player: int = 1,
    **overrides,
):
    physical_id = _opaque_controller_id("controller-physical", physical_label or label)
    interface_id = _opaque_controller_id(
        "controller-interface",
        interface_label or f"{label}\0{interface}\0{joystick_index}",
    )
    private_controller_identity = overrides.pop(
        "_controller_identity",
        {
            "raw_container_id": f"private-container-{label}",
            "raw_interface_path": f"private-interface-{label}",
            "presence_contract": "controller_hotplug_presence.v1",
            "presence_proof_method": "controlled_endpoint_cycle.v1",
            "presence_proof_player": presence_proof_player,
            "presence_proof_digest": hashlib.sha256(
                f"presence-proof\0{label}\0{presence_proof_player}".encode("utf-8")
            ).hexdigest(),
        },
    )
    private_sdl_identity = overrides.pop(
        "_wizard_sdl_identity",
        {
            "sdl_guid": hashlib.sha256(f"sdl-guid\0{label}".encode("utf-8")).hexdigest()[:32],
            "sdl_instance_id": int(
                hashlib.sha256(f"sdl-instance\0{label}".encode("utf-8")).hexdigest()[:8],
                16,
            ),
        },
    )
    device = _ScannedDevice({
        "device_id": interface_id,
        "physical_device_id": physical_id,
        "controller_interface_id": interface_id,
        "identity_contract": "controller_identity.v1",
        "identity_quality": identity_quality,
        "name": "8BitDo Ultimate Controller",
        "product": "8BitDo Ultimate Controller",
        "interface": interface,
        "joystick_index": joystick_index,
        "xinput": True,
        "connected": True,
        "controller_domain": "controller_wizard",
        "suggested_role": "gamepad",
        "source": "live_device_scan",
        "vid_pid": "045e:028e",
        "identity_proven": True,
        "endpoint_awake": True,
        "presence_contract": "controller_hotplug_presence.v1",
        "presence_proof_method": "controlled_endpoint_cycle.v1",
        "presence_proof_expires_in_seconds": 300,
        "presence_proof_player": presence_proof_player,
    })
    device.update(overrides)
    device._controller_identity = private_controller_identity
    device._wizard_sdl_identity = private_sdl_identity
    return device


def _live_native_xinput_device(label: str, *, player: int, slot: int):
    """Build the exact private PnP/native pair emitted by controlled capture."""

    device = _live_wizard_device(
        label,
        interface="xinput_native",
        joystick_index=slot,
        presence_proof_player=player,
        _wizard_sdl_identity=None,
    )
    binding_physical_id = _opaque_controller_id(
        "controller-physical", f"native-slot-{slot}"
    )
    binding_interface_id = _opaque_controller_id(
        "controller-interface", f"native-slot-{slot}"
    )
    device._controller_identity = {
        "presence_pnp_identity": {
            "device_id": device["device_id"],
            "physical_device_id": device["physical_device_id"],
            "controller_interface_id": device["controller_interface_id"],
            "identity_quality": device["identity_quality"],
            "private_identity": {
                "container_id": (
                    f"{{00000000-0000-4000-8000-{player:012d}}}"
                ),
                "primary_instance_id": f"private-pnp-{label}",
                "raw_instance_ids": [f"private-pnp-{label}"],
            },
        },
        "presence_binding_identity": {
            "device_id": binding_interface_id,
            "physical_device_id": binding_physical_id,
            "controller_interface_id": binding_interface_id,
            "private_identity": {"xinput_user_index": slot},
        },
        "presence_contract": "controller_hotplug_presence.v1",
        "presence_proof_method": "controlled_endpoint_cycle.v1",
        "presence_proof_player": player,
        "presence_proof_digest": hashlib.sha256(
            f"native-presence-proof\0{label}\0{player}\0{slot}".encode("utf-8")
        ).hexdigest(),
    }
    return device


def _player_selection(player: int, device_id: str):
    return {"player": player, "device_id": device_id}


def _assert_roster_blocked(result, *, status: str, code: str):
    assert result["status"] == status
    assert result["binding_mode"] == "server_resolved_live"
    assert result["players"] == []
    assert [blocker["code"] for blocker in result["blockers"]] == [code]


def _resolve_roster(manager, *devices):
    for player, device in enumerate(devices, start=1):
        device["presence_proof_player"] = player
        if isinstance(device._controller_identity, dict):
            device._controller_identity["presence_proof_player"] = player
    return manager.resolve_live_device_roster(
        [
            _player_selection(player, device["device_id"])
            for player, device in enumerate(devices, start=1)
        ],
        devices=list(devices),
    )


def test_golden_reference_wizard_inventory_is_exact_versioned_and_ordered(tmp_path):
    records = build_golden_reference_wizard_capabilities(
        tmp_path,
        discovered_infos=[],
        registry=EmulatorRegistry(),
    )

    assert GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION == "golden_reference_wizard_lanes.v1"
    assert GOLDEN_REFERENCE_WIZARD_LANES_V1 == {
        "multiplayer": (
            "retroarch",
            "dolphin",
            "pcsx2",
            "cemu",
            "rpcs3",
            "redream",
            "duckstation",
            "yuzu",
        ),
        "single_player": ("ppsspp",),
    }
    assert [record["domain_id"] for record in records] == [
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
        "redream",
        "duckstation",
        "yuzu",
        "ppsspp",
    ]
    assert all(
        record["certification_inventory"] == GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION
        for record in records
    )


def test_golden_reference_wizard_inventory_is_honest_about_player_certification(tmp_path):
    records = build_golden_reference_wizard_capabilities(tmp_path, discovered_infos=[])

    for record in records:
        expected_players = [1] if record["domain_id"] == "ppsspp" else [1, 2]
        expected_contract = "p1_only_inherent" if record["domain_id"] == "ppsspp" else "p1_p2"
        assert record == {
            "domain_id": record["domain_id"],
            "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
            "ownership_lane": LANE_WIZARD_CONSOLE,
            "installed": False,
            "player_contract": expected_contract,
            "required_external_gamepad_players": expected_players,
            "certified_external_gamepad_players": [],
            "certification_status": "pending_native_proof",
            "binding_mode": "server_resolved_live",
            "requires_live_rebind": True,
            "clone_safe": True,
        }


def test_golden_reference_install_truth_collapses_variants_and_excludes_runtime_extras(tmp_path):
    dolphin_dir = tmp_path / "Dolphin Triforce"
    dolphin_dir.mkdir()
    cemu_executable = tmp_path / "cemu.exe"
    cemu_executable.write_text("", encoding="utf-8")
    disabled_dir = tmp_path / "disabled-rpcs3"
    disabled_dir.mkdir()
    discoveries = [
        EmulatorInfo(
            name="Dolphin Triforce",
            type="dolphin_arcade",
            path=dolphin_dir,
            executable=None,
            config_path=None,
            config_format="ini",
        ),
        EmulatorInfo(
            name="Cemu",
            type="cemu",
            path=tmp_path / "stale-cemu-folder",
            executable=cemu_executable,
            config_path=None,
            config_format="xml",
        ),
        EmulatorInfo(
            name="RPCS3 Disabled",
            type="rpcs3",
            path=disabled_dir,
            executable=None,
            config_path=None,
            config_format="yaml",
            enabled=False,
        ),
        _info("mame", "MAME"),
        _info("vita3k", "Vita3K"),
        SimpleNamespace(
            type="retroarch",
            path=None,
            executable=None,
            install_path=tmp_path / "legacy-retroarch",
            executable_path=tmp_path / "legacy-retroarch.exe",
        ),
    ]

    records = build_golden_reference_wizard_capabilities(
        tmp_path,
        discovered_infos=discoveries,
        registry=EmulatorRegistry(),
    )

    assert [record["domain_id"] for record in records] == [
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
        "redream",
        "duckstation",
        "yuzu",
        "ppsspp",
    ]
    assert {
        record["domain_id"]
        for record in records
        if record["installed"]
    } == {"dolphin", "cemu"}


def test_profile_supported_players_cannot_expand_locked_player_contracts(tmp_path):
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    (profiles_dir / "retroarch.json").write_text(
        json.dumps({"supported_players": 99}),
        encoding="utf-8",
    )
    (profiles_dir / "ppsspp.json").write_text(
        json.dumps({"supported_players": 4}),
        encoding="utf-8",
    )
    (profiles_dir / "runtime_extra.json").write_text(
        json.dumps({"supported_players": 8}),
        encoding="utf-8",
    )

    records = build_golden_reference_wizard_capabilities(
        tmp_path,
        profiles_dir=profiles_dir,
    )
    domains = {record["domain_id"]: record for record in records}

    assert list(domains) == [
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
        "redream",
        "duckstation",
        "yuzu",
        "ppsspp",
    ]
    assert domains["retroarch"]["required_external_gamepad_players"] == [1, 2]
    assert domains["ppsspp"]["required_external_gamepad_players"] == [1]
    assert all(not record["certified_external_gamepad_players"] for record in records)


def test_manager_exposes_only_the_locked_golden_reference_inventory(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    installed_dir = tmp_path / "installed-retroarch"
    installed_dir.mkdir()
    discovered = [
        EmulatorInfo(
            name="RetroArch",
            type="retroarch_gamepad",
            path=installed_dir,
            executable=None,
            config_path=None,
            config_format="ini",
        ),
        _info("mame", "Runtime-only extra"),
    ]

    with patch.object(manager.discovery, "discover_emulators", return_value=discovered):
        records = manager.get_golden_reference_wizard_capabilities()

    assert records == build_golden_reference_wizard_capabilities(
        tmp_path,
        discovered_infos=discovered,
    )
    assert {record["domain_id"] for record in records if record["installed"]} == {
        "retroarch"
    }


def test_live_roster_uses_fresh_vendor_neutral_proof_not_vid_pid_name_or_ordinal(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    pacto_slot = _live_wizard_device(
        "pacto-slot-zero",
        joystick_index=0,
        controller_domain="controller_chuck",
        suggested_role="arcade_encoder",
        product="PactoTech 2000T",
        name="PactoTech 2000T",
    )
    external_p1 = _live_wizard_device(
        "arbitrary-vendor-pad",
        joystick_index=0,
        controller_domain="",
        suggested_role="gamepad",
        name="Travel Pad",
        product="Travel Pad",
    )
    explicit_p2 = _live_wizard_device(
        "explicit-wizard-pad",
        joystick_index=2,
        presence_proof_player=2,
    )

    result = manager.resolve_live_device_roster(
        [
            _player_selection(1, external_p1["device_id"]),
            _player_selection(2, explicit_p2["device_id"]),
        ],
        devices=[explicit_p2, pacto_slot, external_p1],
    )

    assert result["status"] == "ready"
    assert result["binding_mode"] == "server_resolved_live"
    assert result["blockers"] == []
    assert [player["player"] for player in result["players"]] == [1, 2]
    assert [player["live_device"]["device_id"] for player in result["players"]] == [
        external_p1["device_id"],
        explicit_p2["device_id"],
    ]
    assert result["players"][0]["live_device"]["joystick_index"] == 0
    assert result["players"][0]["live_device"]["vid_pid"] == "045e:028e"
    assert result["players"][0]["binding_evidence"]["binding_contract"] == (
        "controller_binding_proof.v1"
    )
    assert result["players"][1]["binding_evidence"]["binding_contract"] == (
        "controller_binding_proof.v1"
    )
    assert result["players"][0]["live_device"]["physical_device_id"] != pacto_slot["physical_device_id"]


@pytest.mark.parametrize("proof_value", [None, False], ids=["missing", "false"])
def test_live_roster_rejects_missing_or_false_presence_proof(tmp_path, proof_value):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("legacy-hints-are-not-proof")
    if proof_value is None:
        device.pop("identity_proven")
    else:
        device["identity_proven"] = proof_value

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


def test_live_roster_rejects_proven_but_asleep_endpoint(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("asleep-proof-pad", endpoint_awake=False)

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"presence_contract": "controller_hotplug_presence.v0"},
        {"presence_proof_method": "name_vid_or_ordinal.v1"},
    ],
    ids=["wrong-contract", "wrong-method"],
)
def test_live_roster_rejects_wrong_presence_contract_or_method(tmp_path, overrides):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("wrong-proof-contract-pad", **overrides)

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


@pytest.mark.parametrize(
    "private_overrides",
    [
        {"presence_contract": None},
        {"presence_contract": "controller_hotplug_presence.v0"},
        {"presence_proof_method": "name_vid_or_ordinal.v1"},
        {"presence_proof_player": 2},
        {"presence_proof_digest": "not-a-proof-digest"},
    ],
    ids=[
        "missing-private-contract",
        "wrong-private-contract",
        "wrong-private-method",
        "wrong-private-player",
        "malformed-private-digest",
    ],
)
def test_live_roster_rejects_missing_or_mismatched_private_presence_proof(
    tmp_path,
    private_overrides,
):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("private-proof-required")
    if private_overrides.get("presence_contract", object()) is None:
        device._controller_identity.pop("presence_contract")
    else:
        device._controller_identity.update(private_overrides)

    result = manager.resolve_live_device_roster(
        [_player_selection(1, device["device_id"])],
        devices=[device],
    )

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


def test_live_roster_rejects_expired_presence_proof(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device(
        "expired-proof-pad",
        presence_proof_expires_in_seconds=0,
    )

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


def test_live_roster_rejects_presence_proof_for_the_wrong_player(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("wrong-player-proof-pad", presence_proof_player=2)

    result = manager.resolve_live_device_roster(
        [_player_selection(1, device["device_id"])],
        devices=[device],
    )

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


def test_live_roster_rejects_swapped_p1_p2_presence_proofs(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    p1 = _live_wizard_device(
        "swapped-proof-left",
        joystick_index=0,
        presence_proof_player=2,
    )
    p2 = _live_wizard_device(
        "swapped-proof-right",
        joystick_index=1,
        presence_proof_player=1,
    )

    result = manager.resolve_live_device_roster(
        [
            _player_selection(1, p1["device_id"]),
            _player_selection(2, p2["device_id"]),
        ],
        devices=[p1, p2],
    )

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


def test_live_roster_preserves_explicit_wizard_slot_zero(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("wizard-pad-zero", joystick_index=0)

    result = manager.resolve_live_device_roster(
        [_player_selection(1, device["device_id"])],
        devices=[device],
    )

    assert result["status"] == "ready"
    assert result["players"][0]["live_device"]["joystick_index"] == 0
    assert result["players"][0]["binding_evidence"]["binding_contract"] == (
        "controller_binding_proof.v1"
    )


def test_live_roster_resolves_two_exact_proofed_native_xinput_pairs(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    devices = [
        _live_native_xinput_device("native-left", player=1, slot=2),
        _live_native_xinput_device("native-right", player=2, slot=3),
    ]

    result = manager.resolve_live_device_roster(
        [
            _player_selection(1, devices[0]["device_id"]),
            _player_selection(2, devices[1]["device_id"]),
        ],
        devices=devices,
    )

    assert result["status"] == "ready"
    assert [
        (row["live_device"]["interface"], row["live_device"]["joystick_index"])
        for row in result["players"]
    ] == [("xinput_native", 2), ("xinput_native", 3)]
    assert all(
        row["live_device"]._wizard_sdl_identity is None
        for row in result["players"]
    )
    assert len(
        {
            row["binding_evidence"]["binding_digest"]
            for row in result["players"]
        }
    ) == 2
    serialized = json.dumps(result, sort_keys=True)
    assert "private-pnp-native" not in serialized
    assert "xinput_user_index" not in serialized


def test_live_roster_requires_current_presence_proof_for_native_xinput(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_native_xinput_device("native-unproofed", player=1, slot=2)
    device["identity_proven"] = False

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="controller_presence_proof_required",
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda device: device._controller_identity.pop("presence_pnp_identity"),
        lambda device: device._controller_identity["presence_pnp_identity"][
            "private_identity"
        ].update(container_id="not-a-container-id"),
        lambda device: device._controller_identity.pop("presence_binding_identity"),
        lambda device: device._controller_identity["presence_binding_identity"][
            "private_identity"
        ].update(xinput_user_index=1),
        lambda device: device._controller_identity["presence_binding_identity"].update(
            device_id="raw-native-id"
        ),
        lambda device: device.update(joystick_index=4),
        lambda device: device.update(xinput=False),
        lambda device: device.update(identity_quality="session_only"),
    ],
)
def test_live_roster_rejects_malformed_native_xinput_pair(tmp_path, mutate):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_native_xinput_device("native-malformed", player=1, slot=2)
    mutate(device)

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="live_binding_incomplete",
    )


def test_live_roster_rejects_clean_alias_of_exact_chuck_physical_device(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    pacto = _live_wizard_device(
        "pacto-owned-interface",
        physical_label="shared-cabinet-encoder",
        joystick_index=0,
        controller_domain="controller_chuck",
        suggested_role="arcade_encoder",
        product="PactoTech 2000T",
        name="PactoTech 2000T",
    )
    clean_alias = _live_wizard_device(
        "clean-looking-alias",
        physical_label="shared-cabinet-encoder",
        joystick_index=1,
        controller_domain="controller_wizard",
        suggested_role="gamepad",
    )

    result = manager.resolve_live_device_roster(
        [_player_selection(1, clean_alias["device_id"])],
        devices=[pacto, clean_alias],
    )

    _assert_roster_blocked(
        result,
        status="blocked",
        code="controller_chuck_owned",
    )


@pytest.mark.parametrize("shared_identity", ["physical", "interface"])
def test_live_roster_rejects_alias_of_unknown_foreign_domain(tmp_path, shared_identity):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    shared_label = "third-party-owned-controller"
    foreign = _live_wizard_device(
        "foreign-domain-interface",
        physical_label=shared_label if shared_identity == "physical" else None,
        interface_label=shared_label if shared_identity == "interface" else None,
        joystick_index=4,
        controller_domain="third_party_owner",
        suggested_role="gamepad",
    )
    clean_alias = _live_wizard_device(
        "clean-foreign-alias",
        physical_label=shared_label if shared_identity == "physical" else None,
        interface_label=shared_label if shared_identity == "interface" else None,
        joystick_index=5,
        controller_domain="controller_wizard",
        suggested_role="gamepad",
    )

    result = manager.resolve_live_device_roster(
        [_player_selection(1, clean_alias["device_id"])],
        devices=[foreign, clean_alias],
    )

    _assert_roster_blocked(
        result,
        status="blocked",
        code="device_ownership_unproven",
    )


@pytest.mark.parametrize("identity_quality", ["stable", "port_bound", "session_only"])
def test_live_roster_accepts_each_controller_identity_quality(tmp_path, identity_quality):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("quality-pad", identity_quality=identity_quality)

    result = _resolve_roster(manager, device)

    assert result["status"] == "ready"
    live_device = result["players"][0]["live_device"]
    evidence = result["players"][0]["binding_evidence"]
    assert live_device["identity_contract"] == "controller_identity.v1"
    assert live_device["identity_quality"] == identity_quality
    assert live_device["device_id"] == live_device["controller_interface_id"]
    assert evidence["binding_contract"] == "controller_binding_proof.v1"
    assert re.fullmatch(r"[0-9a-f]{64}", evidence["binding_digest"])
    assert re.fullmatch(r"[0-9a-f]{64}", evidence["source_policy_digest"])


def test_live_roster_keeps_raw_identity_and_sdl_evidence_private(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    raw_values = {
        "container": "RAW-CONTAINER-MUST-NOT-LEAK",
        "path": r"RAW\\USB\\PATH-MUST-NOT-LEAK",
        "guid": "0123456789abcdef0123456789abcdef",
        "mapping": {"a": "b314159", "leftx": "a271828"},
    }
    device = _live_wizard_device(
        "private-proof-pad",
        _controller_identity={
            "container_id": raw_values["container"],
            "interface_path": raw_values["path"],
            "presence_contract": "controller_hotplug_presence.v1",
            "presence_proof_method": "controlled_endpoint_cycle.v1",
            "presence_proof_player": 1,
            "presence_proof_digest": hashlib.sha256(b"private-proof-pad").hexdigest(),
        },
        _wizard_sdl_identity={
            "sdl_guid": raw_values["guid"],
            "sdl_instance_id": 314159,
            "sdl_controller_mapping": raw_values["mapping"],
        },
    )

    result = _resolve_roster(manager, device)

    assert result["status"] == "ready"
    serialized = json.dumps(result, sort_keys=True)
    for raw_value in (
        raw_values["container"],
        raw_values["path"],
        raw_values["guid"],
        "314159",
        "b314159",
        "a271828",
    ):
        assert raw_value not in serialized


@pytest.mark.parametrize(
    "overrides",
    [
        {"identity_contract": "controller_identity.v0"},
        {"physical_device_id": "raw-physical-id"},
        {"controller_interface_id": "raw-interface-id"},
        {"device_id": "does-not-match-controller-interface-id"},
        {"identity_quality": "unknown"},
        {"_controller_identity": None},
        {"_controller_identity": {}},
        {"_wizard_sdl_identity": None},
        {"_wizard_sdl_identity": {"sdl_guid": "not-a-guid", "sdl_instance_id": 2}},
        {"_wizard_sdl_identity": {"sdl_guid": "0" * 32, "sdl_instance_id": -1}},
    ],
)
def test_live_roster_rejects_malformed_identity_or_sdl_proof(tmp_path, overrides):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("malformed-proof-pad", **overrides)

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code=(
            "controller_presence_proof_required"
            if "_controller_identity" in overrides
            else "live_binding_incomplete"
        ),
    )


def test_live_roster_requires_proof_for_distinct_identity_sharing_chuck_ordinal(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    chuck_slot = _live_wizard_device(
        "chuck-slot-zero",
        joystick_index=0,
        controller_domain="controller_chuck",
        suggested_role="arcade_encoder",
    )
    unclassified_shadow = _live_wizard_device(
        "unclassified-shadow",
        joystick_index=0,
        controller_domain="",
        suggested_role="gamepad",
    )

    result = manager.resolve_live_device_roster(
        [_player_selection(1, unclassified_shadow["device_id"])],
        devices=[chuck_slot, unclassified_shadow],
    )

    assert result["status"] == "ready"
    assert result["players"][0]["binding_evidence"]["binding_contract"] == (
        "controller_binding_proof.v1"
    )
    assert (
        result["players"][0]["live_device"]["physical_device_id"]
        != chuck_slot["physical_device_id"]
    )


def test_live_roster_performs_one_fresh_server_scan(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("fresh-live-pad")

    with patch("backend.services.device_scanner.scan_devices", return_value=[device]) as scan:
        result = manager.resolve_live_device_roster(
            [_player_selection(1, device["device_id"])],
        )

    assert result["status"] == "ready"
    scan.assert_called_once_with()


def test_live_roster_treats_fresh_scan_presence_as_connected(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("fresh-presence-pad")
    device.pop("connected")

    with patch("backend.services.device_scanner.scan_devices", return_value=[device]):
        result = manager.resolve_live_device_roster(
            [_player_selection(1, device["device_id"])],
        )

    assert result["status"] == "ready"
    assert result["players"][0]["live_device"]["connected"] is True


@pytest.mark.parametrize("connected", [None, False])
def test_live_roster_requires_injected_snapshot_to_assert_connected(tmp_path, connected):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("injected-connection-pad", connected=connected)
    if connected is None:
        device.pop("connected")

    result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="live_rebind_required",
    )


def test_live_roster_rejects_explicit_disconnected_fresh_scan_row(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("fresh-disconnected-pad", connected=False)

    with patch("backend.services.device_scanner.scan_devices", return_value=[device]):
        result = manager.resolve_live_device_roster(
            [_player_selection(1, device["device_id"])],
        )

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="live_rebind_required",
    )


def test_live_roster_fails_closed_when_exclusion_policy_is_unreadable(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("exclusion-warning-pad")

    with patch(
        "backend.services.console_wizard_manager.gamepad_prefs.read_wizard_cabinet_exclusions",
        return_value={
            "status": "ok",
            "source": "none",
            "exclusions": [],
            "warning": "cabinet exclusions could not be read",
        },
    ):
        result = _resolve_roster(manager, device)

    _assert_roster_blocked(
        result,
        status="blocked",
        code="device_ownership_unproven",
    )


def test_live_roster_binding_digest_is_scan_order_stable_and_policy_bound(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    selected = _live_wizard_device("selected-policy-pad", joystick_index=1)
    pacto = _live_wizard_device(
        "policy-pacto",
        joystick_index=0,
        controller_domain="controller_chuck",
        suggested_role="arcade_encoder",
        product="PactoTech 2000T",
        name="PactoTech 2000T",
    )
    selection = [_player_selection(1, selected["device_id"])]

    forward = manager.resolve_live_device_roster(selection, devices=[selected, pacto])
    reversed_scan = manager.resolve_live_device_roster(selection, devices=[pacto, selected])
    without_pacto = manager.resolve_live_device_roster(selection, devices=[selected])

    assert forward["status"] == reversed_scan["status"] == without_pacto["status"] == "ready"
    forward_evidence = forward["players"][0]["binding_evidence"]
    reversed_evidence = reversed_scan["players"][0]["binding_evidence"]
    without_evidence = without_pacto["players"][0]["binding_evidence"]
    assert forward_evidence["source_policy_digest"] == reversed_evidence["source_policy_digest"]
    assert forward_evidence["binding_digest"] == reversed_evidence["binding_digest"]
    assert forward_evidence["source_policy_digest"] != without_evidence["source_policy_digest"]
    assert forward_evidence["binding_digest"] != without_evidence["binding_digest"]


@pytest.mark.parametrize(
    ("selections", "expected_code"),
    [
        (None, "device_selection_required"),
        ([], "device_selection_required"),
        ([{"player": 1}], "invalid_player_roster"),
        ([{"player": 1, "device_id": ""}], "device_selection_required"),
        ([_player_selection(2, "pad-2")], "invalid_player_roster"),
        (
            [_player_selection(2, "pad-2"), _player_selection(1, "pad-1")],
            "invalid_player_roster",
        ),
        (
            [_player_selection(1, "pad-1"), _player_selection(1, "pad-2")],
            "invalid_player_roster",
        ),
        (
            [{"player": "1", "device_id": "pad-1"}],
            "invalid_player_roster",
        ),
        (
            [{"player": True, "device_id": "pad-1"}],
            "invalid_player_roster",
        ),
        (
            [{"player": 1, "device_id": "pad-1", "joystick_index": 0}],
            "invalid_player_roster",
        ),
        (
            [
                _player_selection(1, "pad-1"),
                _player_selection(2, "pad-2"),
                _player_selection(3, "pad-3"),
            ],
            "invalid_player_roster",
        ),
    ],
)
def test_live_roster_rejects_noncanonical_or_implicit_player_selections(
    tmp_path,
    selections,
    expected_code,
):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    devices = [
        _live_wizard_device("pad-1", joystick_index=0),
        _live_wizard_device("pad-2", joystick_index=1),
        _live_wizard_device("pad-3", joystick_index=2),
    ]

    result = manager.resolve_live_device_roster(selections, devices=devices)

    _assert_roster_blocked(result, status="blocked", code=expected_code)


@pytest.mark.parametrize("case", ["unknown", "offline", "saved"])
def test_live_roster_requires_each_selector_to_resolve_live_without_fallback(tmp_path, case):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    fallback = _live_wizard_device("fallback-live-pad")
    selected_id = "missing-pad"
    devices = [fallback]
    if case == "offline":
        offline = _live_wizard_device("offline-pad", connected=False, joystick_index=1)
        selected_id = offline["device_id"]
        devices.append(offline)
    elif case == "saved":
        selected_id = "saved-gamepad-preferences"
        devices.append(
            _live_wizard_device(
                selected_id,
                joystick_index=1,
                source="saved_gamepad_preferences",
            )
        )

    result = manager.resolve_live_device_roster(
        [_player_selection(1, selected_id)],
        devices=devices,
    )

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="live_rebind_required",
    )


@pytest.mark.parametrize("duplicate_kind", ["device_id", "physical_id", "live_slot"])
def test_live_roster_rejects_duplicate_physical_bindings(tmp_path, duplicate_kind):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    p1 = _live_wizard_device("pad-1", interface="xinput", joystick_index=0)
    if duplicate_kind == "device_id":
        p2 = p1
        selections = [
            _player_selection(1, p1["device_id"]),
            _player_selection(2, p1["device_id"]),
        ]
        devices = [p1]
    elif duplicate_kind == "physical_id":
        p2 = _live_wizard_device(
            "pad-2",
            interface="xinput",
            joystick_index=1,
            physical_label="pad-1",
            presence_proof_player=2,
        )
        selections = [
            _player_selection(1, p1["device_id"]),
            _player_selection(2, p2["device_id"]),
        ]
        devices = [p1, p2]
    else:
        p2 = _live_wizard_device(
            "pad-2",
            interface="xinput",
            joystick_index=0,
            presence_proof_player=2,
        )
        selections = [
            _player_selection(1, p1["device_id"]),
            _player_selection(2, p2["device_id"]),
        ]
        devices = [p1, p2]

    result = manager.resolve_live_device_roster(selections, devices=devices)

    _assert_roster_blocked(
        result,
        status="blocked",
        code="duplicate_device_binding",
    )


@pytest.mark.parametrize(
    ("device", "expected_code"),
    [
        (
            _live_wizard_device(
                "chuck-board",
                controller_domain="controller_chuck",
                suggested_role="arcade_encoder",
                product="PactoTech 2000T",
                name="PactoTech 2000T",
            ),
            "controller_chuck_owned",
        ),
        (
            _live_wizard_device(
                "led-board",
                controller_domain="led_blinky",
                suggested_role="led_controller",
                product="LED-Wiz",
                name="LED-Wiz",
            ),
            "led_blinky_owned",
        ),
        (
            _live_wizard_device(
                "conflicting-led-board",
                controller_domain="controller_wizard",
                suggested_role="gamepad",
                device_class="led_controller",
            ),
            "led_blinky_owned",
        ),
        (
            _live_wizard_device(
                "conflicting-chuck-board",
                controller_domain="controller_wizard",
                suggested_role="gamepad",
                device_class="cabinet_encoder",
                encoder_board={"registry_id": "pactotech_2000t"},
            ),
            "controller_chuck_owned",
        ),
        (
            _live_wizard_device(
                "ambiguous-xinput",
                controller_domain="",
                suggested_role="gamepad",
                product="Generic XInput Device",
                name="Generic XInput Device",
                identity_ambiguous=True,
            ),
            "device_ownership_unproven",
        ),
    ],
)
def test_live_roster_rejects_foreign_or_unproven_ownership(tmp_path, device, expected_code):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())

    result = manager.resolve_live_device_roster(
        [_player_selection(1, device["device_id"])],
        devices=[device],
    )

    _assert_roster_blocked(result, status="blocked", code=expected_code)


def test_live_roster_rejects_active_user_exclusions(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("excluded-pad")

    with patch(
        "backend.services.console_wizard_manager.gamepad_prefs.wizard_device_is_excluded",
        return_value={"action": "ignore_on_this_cabinet"},
    ):
        result = manager.resolve_live_device_roster(
            [_player_selection(1, device["device_id"])],
            devices=[device],
            user_profile_id="operator",
        )

    _assert_roster_blocked(result, status="blocked", code="device_excluded")


@pytest.mark.parametrize(
    "incomplete_fields",
    [
        {"interface": ""},
        {"joystick_index": None},
        {"joystick_index": -1},
        {"joystick_index": "0"},
        {"xinput": "yes"},
        {"name": "", "product": ""},
    ],
)
def test_live_roster_rejects_incomplete_live_binding_evidence(tmp_path, incomplete_fields):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("incomplete-pad", **incomplete_fields)

    result = manager.resolve_live_device_roster(
        [_player_selection(1, device["device_id"])],
        devices=[device],
    )

    _assert_roster_blocked(
        result,
        status="rebind_required",
        code="live_binding_incomplete",
    )


def test_live_roster_fails_closed_when_device_scan_fails(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())

    with patch(
        "backend.services.device_scanner.scan_devices",
        side_effect=RuntimeError("scanner offline"),
    ):
        result = manager.resolve_live_device_roster(
            [_player_selection(1, "selected-pad")],
        )

    _assert_roster_blocked(result, status="blocked", code="device_scan_failed")


def test_active_selector_is_exact_and_never_substituted(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    fallback = _live_wizard_device("first-live-pad", joystick_index=0)
    selected = _live_wizard_device("operator-selected-pad", joystick_index=1)

    exact = manager._select_auto_configure_device(
        device_id=selected["device_id"],
        devices=[fallback, selected],
    )
    missing = manager._select_auto_configure_device(
        device_id=None,
        devices=[fallback, selected],
    )
    stale = manager._select_auto_configure_device(
        device_id="offline-or-unknown-pad",
        devices=[fallback, selected],
    )

    assert exact["status"] == "selected"
    assert exact["device"]["device_id"] == selected["device_id"]
    assert missing["status"] == "device_selection_required"
    assert missing["device"] is None
    assert stale["status"] == "rebind_required"
    assert stale["device"] is None


def test_live_roster_never_uses_chuck_controls_json_as_device_authority(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("selected-live-pad")
    controls_path = tmp_path / "config" / "mappings" / "controls.json"
    controls_path.parent.mkdir(parents=True)
    controls_path.write_text(
        json.dumps({"mappings": _complete_controls(), "device_id": "poison-fallback"}),
        encoding="utf-8",
    )

    with patch.object(
        manager.mapping_service,
        "load_current",
        side_effect=AssertionError("roster touched controls.json"),
    ), patch.object(
        manager,
        "_controls_summary",
        side_effect=AssertionError("roster summarized controls.json"),
    ):
        result = manager.resolve_live_device_roster(
            [_player_selection(1, device["device_id"])],
            devices=[device],
        )

    assert result["status"] == "ready"
    assert result["players"][0]["live_device"]["device_id"] == device["device_id"]


def _revalidate_roster(manager, expected_roster, devices):
    with patch("backend.services.device_scanner.scan_devices", return_value=devices):
        return manager.setup_transaction_revalidate_preview(
            {
                "user_profile_id": "operator",
                "resolved_roster": expected_roster,
            }
        )


def test_live_roster_revalidation_accepts_unchanged_binding_proof(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    p1 = _live_wizard_device("unchanged-p1", joystick_index=0)
    p2 = _live_wizard_device("unchanged-p2", joystick_index=1)
    preview = _resolve_roster(manager, p1, p2)

    result = _revalidate_roster(manager, preview["players"], [p2, p1])

    assert result["status"] == "ready"
    assert result["blockers"] == []


def test_live_roster_revalidation_rejects_legacy_preview_without_digest(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    device = _live_wizard_device("legacy-preview-pad")
    preview = _resolve_roster(manager, device)
    legacy_roster = deepcopy(preview["players"])
    legacy_roster[0]["binding_evidence"].pop("binding_digest")

    result = _revalidate_roster(manager, legacy_roster, [device])

    _assert_roster_blocked(
        {
            "status": result["status"],
            "binding_mode": "server_resolved_live",
            "players": [],
            "blockers": result["blockers"],
        },
        status="blocked",
        code="live_rebind_required",
    )


@pytest.mark.parametrize(
    "drift",
    [
        "physical_identity",
        "controller_interface_evidence",
        "identity_quality",
        "transport",
        "slot",
        "sdl_identity",
        "ownership",
        "source_policy",
        "player_assignment",
    ],
)
def test_live_roster_revalidation_rejects_identity_and_policy_drift(tmp_path, drift):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    p1 = _live_wizard_device("drift-p1", joystick_index=0)
    p2 = _live_wizard_device("drift-p2", joystick_index=1)
    preview = _resolve_roster(manager, p1, p2)
    expected_roster = deepcopy(preview["players"])
    current_devices = [p1, p2]

    if drift == "physical_identity":
        p1["physical_device_id"] = _opaque_controller_id(
            "controller-physical", "replacement-body"
        )
    elif drift == "controller_interface_evidence":
        p1._controller_identity = {
            **p1._controller_identity,
            "raw_container_id": "private-container-drift-p1",
            "raw_interface_path": "different-private-interface-path",
        }
    elif drift == "identity_quality":
        p1["identity_quality"] = "port_bound"
    elif drift == "transport":
        p1["interface"] = "sdl"
    elif drift == "slot":
        p1["joystick_index"] = 4
    elif drift == "sdl_identity":
        p1._wizard_sdl_identity = {
            **p1._wizard_sdl_identity,
            "sdl_instance_id": p1._wizard_sdl_identity["sdl_instance_id"] + 1,
        }
    elif drift == "ownership":
        p1["controller_domain"] = ""
    elif drift == "source_policy":
        current_devices.append(
            _live_wizard_device(
                "new-pacto-policy-row",
                joystick_index=7,
                controller_domain="controller_chuck",
                suggested_role="arcade_encoder",
                product="PactoTech 2000T",
                name="PactoTech 2000T",
            )
        )
    else:
        expected_roster = [deepcopy(expected_roster[1]), deepcopy(expected_roster[0])]
        expected_roster[0]["player"] = 1
        expected_roster[1]["player"] = 2

    result = _revalidate_roster(manager, expected_roster, current_devices)

    assert result["status"] == "blocked"
    assert [blocker["code"] for blocker in result["blockers"]] == [
        (
            "controller_presence_proof_required"
            if drift == "player_assignment"
            else "live_binding_changed"
        )
    ]


def test_profiles_and_registry_domains_are_classified(tmp_path):
    registry = EmulatorRegistry()
    records = build_console_wizard_domain_inventory(tmp_path, registry=registry)
    domains = _domain_map(records)

    profile_ids = {path.stem for path in PROFILE_DIR.glob("*.json")}
    registry_ids = set(registry.get_all_patterns())

    assert profile_ids <= set(domains)
    assert registry_ids <= set(domains)
    for domain_id in [
        "retroarch",
        "dolphin",
        "cemu",
        "pcsx2",
        "rpcs3",
        "redream",
        "duckstation",
        "ppsspp",
        "yuzu",
    ]:
        assert domains[domain_id]["classification"] == STATUS_LIVE
    for domain_id in ["xenia", "vita3k"]:
        assert domains[domain_id]["classification"] == STATUS_DEFERRED
        assert domains[domain_id]["default_visible_in_wizard"] is False
        assert domains[domain_id]["operator_actionable"] is False
    assert domains["citra"]["classification"] == STATUS_EXCLUDED
    assert domains["citra"]["default_visible_in_wizard"] is False
    assert domains["citra"]["operator_actionable"] is False
    assert "RetroArch" in domains["citra"]["reason"]
    assert domains["pcsx2"]["classification"] == STATUS_LIVE
    assert domains["project64"]["classification"] == STATUS_UNSUPPORTED_DEAD


def test_every_known_domain_declares_controller_config_knowledge(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    assert MINIMUM_CONTROLLER_CONFIG_DOMAINS <= set(domains)

    for domain_id in sorted(MINIMUM_CONTROLLER_CONFIG_DOMAINS):
        domain = domains[domain_id]
        controller_config = domain["controller_config"]

        assert controller_config["config_scope"] in KNOWN_CONFIG_SCOPES
        assert controller_config["install_path_source"]
        assert controller_config["controller_config_path_source"]
        assert isinstance(controller_config["read_support"], bool)
        assert isinstance(controller_config["preview_support"], bool)
        assert isinstance(controller_config["write_support"], bool)
        assert isinstance(controller_config["actionable"], bool)
        assert controller_config["read_strategy"]
        assert controller_config["preview_strategy"]
        assert isinstance(controller_config["path_resolution"], dict)
        assert controller_config["path_resolution"]["status"]
        assert controller_config["reason"]
        assert domain["controller_config_reason"] == controller_config["reason"]
        assert domain["controller_config_path_resolution"] == controller_config["path_resolution"]

        if controller_config["read_support"]:
            assert controller_config["read_strategy"] != "none"
            assert controller_config["support_evidence"]
        if controller_config["preview_support"]:
            assert controller_config["preview_strategy"] != "none"

        for hint in controller_config["path_hints"]:
            assert not str(hint).startswith(("W:", "W:/", "A:", "A:/"))
        for candidate in controller_config["path_resolution"].get("candidates", []):
            assert not candidate["path"].startswith(("W:", "W:/", "A:", "A:/"))


def test_every_visible_domain_has_backend_truth_fields(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())

    required_domain_fields = {
        "id",
        "display_name",
        "classification",
        "status",
        "ownership",
        "controller_config",
        "renderer",
        "controller_config_path_hints",
        "controller_config_read_support",
        "controller_config_preview_support",
        "controller_config_write_support",
        "controller_config_actionable",
        "controller_config_support_evidence",
        "install_path_source",
        "controller_config_path_source",
        "ownership_lane",
        "default_visible_in_wizard",
        "operator_actionable",
        "hidden_reason",
        "exclusion_reason",
        "visibility",
        "reason",
    }
    required_config_fields = {
        "install_path_source",
        "controller_config_path_source",
        "config_scope",
        "path_hints",
        "read_support",
        "preview_support",
        "write_support",
        "read_strategy",
        "preview_strategy",
        "support_evidence",
        "path_resolution",
        "actionable",
        "reason",
    }
    required_visibility_fields = {
        "ownership_lane",
        "default_visible_in_wizard",
        "operator_actionable",
        "hidden_reason",
        "exclusion_reason",
    }
    required_renderer_fields = {
        "has_emulator_shaped_renderer",
        "emulator_shape",
        "live_config_syntax",
        "live_write_authority",
    }

    for domain in records:
        assert required_domain_fields <= set(domain)
        assert required_config_fields <= set(domain["controller_config"])
        assert required_visibility_fields <= set(domain["visibility"])
        assert required_renderer_fields <= set(domain["renderer"])
        assert domain["id"]
        assert domain["display_name"]
        assert domain["classification"]
        assert domain["ownership"]
        assert domain["ownership_lane"] in {
            LANE_WIZARD_CONSOLE,
            LANE_WIZARD_HANDHELD,
            LANE_CHUCK_ARCADE,
            LANE_POLICY_EXCLUDED,
            LANE_UNSUPPORTED,
            LANE_AUDIT_ONLY,
        }
        assert domain["visibility"]["ownership_lane"] == domain["ownership_lane"]
        assert domain["visibility"]["default_visible_in_wizard"] is domain["default_visible_in_wizard"]
        assert domain["visibility"]["operator_actionable"] is domain["operator_actionable"]
        if not domain["default_visible_in_wizard"]:
            assert domain["hidden_reason"] or domain["exclusion_reason"]
        assert domain["controller_config"]["reason"]
        assert isinstance(domain["renderer"]["has_emulator_shaped_renderer"], bool)
        assert domain["renderer"]["live_write_authority"] in LIVE_WRITE_DOMAIN_IDS | {"none"}
        if domain["renderer"]["has_emulator_shaped_renderer"]:
            assert domain["renderer"]["emulator_shape"]
        assert domain["controller_config"]["actionable"] is (
            domain["snapshot_enabled"] or domain["controller_config"]["write_support"]
        )


def test_default_wizard_visibility_scope_is_customer_safe(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    default_visible = {
        domain_id
        for domain_id, domain in domains.items()
        if domain["default_visible_in_wizard"]
    }

    assert default_visible == {
        "retroarch",
        "dolphin",
        "cemu",
        "pcsx2",
        "rpcs3",
        "redream",
        "duckstation",
        "ppsspp",
        "yuzu",
    }

    for domain_id in default_visible:
        assert domains[domain_id]["ownership_lane"] in {
            LANE_WIZARD_CONSOLE,
            LANE_WIZARD_HANDHELD,
        }
        assert domains[domain_id]["operator_actionable"] is True
        assert domains[domain_id]["classification"] in {
            STATUS_LIVE,
            STATUS_SNAPSHOT_ONLY,
            STATUS_PREVIEW_ONLY,
        }

    hidden_ids = set(domains) - default_visible
    for domain_id in hidden_ids:
        assert domains[domain_id]["operator_actionable"] is False
        assert domains[domain_id]["hidden_reason"] or domains[domain_id]["exclusion_reason"]


def test_excluded_unsupported_deferred_and_audit_domains_are_not_operator_actionable(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    for domain_id in [
        "mame",
        "mame_gamepad",
        "model2",
        "supermodel",
        "demul",
        "flycast",
        "teknoparrot",
        "hypseus",
        "daphne",
        "daffy",
        "project64",
        "flycast_dreamcast",
        "citra",
        "xenia",
        "vita3k",
    ]:
        assert domains[domain_id]["default_visible_in_wizard"] is False
        assert domains[domain_id]["operator_actionable"] is False
        assert domains[domain_id]["controller_config"]["actionable"] is False


def test_controller_config_support_preserves_wizard_boundaries(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    retroarch_config = domains["retroarch"]["controller_config"]
    assert domains["retroarch"]["classification"] == STATUS_LIVE
    assert retroarch_config["read_support"] is True
    assert retroarch_config["preview_support"] is True
    assert retroarch_config["write_support"] is True
    assert retroarch_config["actionable"] is True

    for domain_id, domain in domains.items():
        cc = domain["controller_config"]
        if domain_id in LIVE_WRITE_DOMAIN_IDS:
            assert cc["write_support"] is True, f"{domain_id} should be write_support=True (STATUS_LIVE)"
        else:
            assert cc["write_support"] is False, f"{domain_id}: inventory output is False without live policy"

    # Excluded/deferred/unsupported domains must never have preview or write
    for domain_id, domain in domains.items():
        if domain["classification"] in {
            STATUS_DEFERRED,
            STATUS_EXCLUDED,
            STATUS_UNSUPPORTED_DEAD,
        }:
            assert domain["controller_config"]["preview_support"] is False
            assert domain["controller_config"]["write_support"] is False
            assert domain["controller_config"]["actionable"] is False


def test_controller_config_inventory_path_hints_are_present(tmp_path):
    """Path hints must exist for all Wizard-owned live-write domains."""
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    write_policy_domains = [
        "dolphin", "cemu", "rpcs3", "redream", "duckstation", "ppsspp",
        "yuzu", "pcsx2",
    ]
    for domain_id in write_policy_domains:
        controller_config = domains[domain_id]["controller_config"]
        assert controller_config["path_hints"]
        assert controller_config["write_support"] is True

    # Non-Wizard domains must remain write_support=False
    non_writable = ["teknoparrot", "mame", "project64"]
    for domain_id in non_writable:
        controller_config = domains[domain_id]["controller_config"]
        assert controller_config["path_hints"]
        assert controller_config["write_support"] is False


def test_renderer_metadata_surfaces_live_write_truth(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    # Blast-radius ratified - 9 current-version Wizard console/handheld emulators.
    # Standalone Citra is policy-excluded; 3DS is handled through RetroArch.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "duckstation", "ppsspp", "rpcs3",
        "yuzu", "redream", "pcsx2",
    }
    assert domains["retroarch"]["renderer"] == {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "retroarch_input_config",
        "live_config_syntax": "retroarch_cfg",
        "live_write_authority": "retroarch",
    }

    live_renderers = {
        "dolphin": ("dolphin_gcpad", "dolphin_gcpadnew_ini"),
        "pcsx2": ("pcsx2_keyboard_pad1_ini", "pcsx2_ini"),
        "redream": ("redream_ports_and_profiles", "redream_cfg"),
        "cemu": ("cemu_controller_profiles", "cemu_controller_profile_xml"),
        "rpcs3": ("rpcs3_pad_profile_preview", "rpcs3_yaml"),
        "duckstation": ("duckstation_settings_ini", "duckstation_ini"),
        "ppsspp": ("ppsspp_controls_ini", "ppsspp_ini"),
        "yuzu": ("yuzu_qt_config_ini", "yuzu_ini"),
    }
    for domain_id, (emulator_shape, config_syntax) in live_renderers.items():
        renderer = domains[domain_id]["renderer"]
        assert renderer["has_emulator_shaped_renderer"] is True
        assert renderer["emulator_shape"] == emulator_shape
        assert renderer["live_config_syntax"] == config_syntax
        assert renderer["live_write_authority"] == domain_id
        assert domains[domain_id]["controller_config_write_support"] is True

    for domain_id in ["xenia", "vita3k"]:
        renderer = domains[domain_id]["renderer"]
        assert renderer["has_emulator_shaped_renderer"] is False
        assert renderer["live_write_authority"] == "none"
        assert domains[domain_id]["controller_config_write_support"] is False

    for domain_id in ["flycast_dreamcast", "mame", "flycast"]:
        renderer = domains[domain_id]["renderer"]
        assert renderer["has_emulator_shaped_renderer"] is False
        assert renderer["emulator_shape"] is None
        assert renderer["live_config_syntax"] is None
        assert renderer["live_write_authority"] == "none"


def test_controller_config_path_resolution_is_root_relative_and_evidence_based(tmp_path):
    config_path = tmp_path / "Emulators" / "DuckStation" / "settings.ini"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("[Controller1]\nButtonCross = Keyboard/Z\n", encoding="utf-8")

    records = build_console_wizard_domain_inventory(
        tmp_path,
        discovered_infos=[_info("duckstation", "DuckStation", config_path=config_path)],
        registry=EmulatorRegistry(),
    )
    domains = _domain_map(records)

    path_resolution = domains["duckstation"]["controller_config"]["path_resolution"]
    assert path_resolution["status"] == "resolved_existing"
    assert path_resolution["resolved_path"] == "Emulators/DuckStation/settings.ini"
    assert path_resolution["exists"] is True
    assert path_resolution["candidates"][0]["source"] == "discovery_config_path"
    assert not Path(path_resolution["resolved_path"]).is_absolute()


def test_pcsx2_portable_config_promotes_dedicated_live_visibility(tmp_path):
    config_path = tmp_path / "LaunchBox" / "Emulators" / "PCSX2" / "inis" / "PCSX2.ini"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("[Pad1]\nCross = Keyboard/K\n", encoding="utf-8")

    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)
    pcsx2 = domains["pcsx2"]
    controller_config = pcsx2["controller_config"]
    path_resolution = controller_config["path_resolution"]

    assert pcsx2["classification"] == STATUS_LIVE
    assert pcsx2["default_visible_in_wizard"] is True
    assert pcsx2["operator_actionable"] is True
    assert pcsx2["hidden_reason"] is None
    assert controller_config["config_scope"] == CONFIG_SCOPE_PROFILE
    assert controller_config["read_support"] is True
    assert controller_config["preview_support"] is True
    assert controller_config["write_support"] is True
    assert controller_config["actionable"] is True
    assert path_resolution["status"] == "resolved_existing"
    assert path_resolution["resolved_path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
    assert "Documents" not in " ".join(controller_config["path_hints"])


def test_pcsx2_ambiguous_portable_configs_block_runtime_path_resolution(tmp_path):
    for relative_path in [
        Path("LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"),
        Path("Emulators/PCSX2/inis/PCSX2.ini"),
    ]:
        config_path = tmp_path / relative_path
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text("[Pad1]\nCross = Keyboard/K\n", encoding="utf-8")

    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)
    pcsx2 = domains["pcsx2"]
    path_resolution = pcsx2["controller_config"]["path_resolution"]

    assert pcsx2["classification"] == STATUS_LIVE
    assert pcsx2["default_visible_in_wizard"] is True
    assert pcsx2["operator_actionable"] is True
    assert pcsx2["controller_config"]["read_support"] is True
    assert pcsx2["controller_config"]["preview_support"] is True
    assert path_resolution["status"] == "ambiguous_existing"
    assert path_resolution["resolved_path"] is None
    assert "Multiple portable PCSX2.ini candidates" in path_resolution["reason"]


def test_live_write_allowlist_is_exact_for_wizard_owned_domains(tmp_path):
    records = build_console_wizard_domain_inventory(
        tmp_path,
        discovered_infos=[
            _info("retroarch_gamepad", "RetroArch (Gamepad)"),
            _info("retroarch_anything", "RetroArch (Anything)"),
        ],
        registry=EmulatorRegistry(),
    )
    domains = _domain_map(records)

    # Blast-radius ratified - 9 current-version Wizard console/handheld emulators.
    # Standalone Citra is policy-excluded; 3DS is handled through RetroArch.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "duckstation", "ppsspp", "rpcs3",
        "yuzu", "redream", "pcsx2",
    }
    assert domains["retroarch"]["classification"] == STATUS_LIVE
    assert domains["retroarch"]["live_write_enabled"] is True
    assert is_live_write_enabled("retroarch") is True
    assert is_snapshot_enabled("retroarch") is True

    for domain_id in ["cemu", "rpcs3", "redream", "pcsx2"]:
        assert domains[domain_id]["classification"] == STATUS_LIVE
        assert domains[domain_id]["live_write_enabled"] is True
        assert domains[domain_id]["controller_config_write_support"] is True
        assert is_live_write_enabled(domain_id) is True

    for domain_id in ["retroarch_gamepad", "retroarch_anything"]:
        assert domains[domain_id]["classification"] == STATUS_PREVIEW_ONLY
        assert domains[domain_id]["live_write_enabled"] is False
        assert domains[domain_id]["snapshot_enabled"] is False
        assert domains[domain_id]["controller_config"]["write_support"] is False
        assert domains[domain_id]["controller_config"]["actionable"] is False
        assert "does not inherit live write" in domains[domain_id]["controller_config"]["reason"]
        assert "variants do not inherit" in domains[domain_id]["reason"]
        assert is_live_write_enabled(domain_id) is False
        assert is_snapshot_enabled(domain_id) is False


def test_explicit_exclusions_are_visible_and_reasoned(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    for domain_id in ["mame", "mame_gamepad", "model2", "supermodel", "demul", "flycast"]:
        assert domains[domain_id]["classification"] == STATUS_EXCLUDED
        assert domains[domain_id]["ownership"] == "controller_chuck"
        assert domains[domain_id]["ownership_lane"] == LANE_CHUCK_ARCADE
        assert domains[domain_id]["default_visible_in_wizard"] is False
        assert domains[domain_id]["operator_actionable"] is False
        assert "arcade" in domains[domain_id]["display_name"].lower()

    for domain_id in ["teknoparrot", "hypseus", "daphne", "daffy"]:
        assert domains[domain_id]["classification"] == STATUS_EXCLUDED
        assert domains[domain_id]["ownership_lane"] == LANE_POLICY_EXCLUDED
        assert domains[domain_id]["default_visible_in_wizard"] is False
        assert domains[domain_id]["operator_actionable"] is False
        assert domains[domain_id]["reason"]

    assert "excluded" in domains["teknoparrot"]["classification"]
    assert "excluded" in domains["daphne"]["classification"]
    assert "policy excluded" in domains["teknoparrot"]["display_name"].lower()


def test_chuck_exclusion_metadata_uses_real_cabinet_model_paths(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    assert domains["model2"]["install_path_hints"][0] == "Emulators/Sega Model 2"
    assert domains["model2"]["controller_config"]["path_hints"][0] == "Emulators/Sega Model 2/EMULATOR.INI"
    assert domains["supermodel"]["install_path_hints"][0] == "Emulators/Super Model"
    assert domains["supermodel"]["controller_config"]["path_hints"][0] == "Emulators/Super Model/Config/Supermodel.ini"


def test_flycast_ownership_split_is_explicit(tmp_path):
    records = build_console_wizard_domain_inventory(tmp_path, registry=EmulatorRegistry())
    domains = _domain_map(records)

    arcade_flycast = domains["flycast"]
    dreamcast_fallback = domains["flycast_dreamcast"]

    assert arcade_flycast["classification"] == STATUS_EXCLUDED
    assert arcade_flycast["ownership"] == "controller_chuck"
    assert arcade_flycast["ownership_lane"] == LANE_CHUCK_ARCADE
    assert arcade_flycast["default_visible_in_wizard"] is False
    assert arcade_flycast["operator_actionable"] is False
    assert arcade_flycast["controller_config"]["actionable"] is False
    assert "Naomi" in arcade_flycast["reason"]
    assert "Chuck" in arcade_flycast["controller_config"]["reason"]
    assert "arcade" in arcade_flycast["display_name"].lower()

    assert dreamcast_fallback["classification"] == STATUS_PREVIEW_ONLY
    assert dreamcast_fallback["ownership"] == "controller_wizard_read_only"
    assert dreamcast_fallback["ownership_lane"] == LANE_AUDIT_ONLY
    assert dreamcast_fallback["default_visible_in_wizard"] is False
    assert dreamcast_fallback["operator_actionable"] is False
    assert dreamcast_fallback["controller_config"]["read_support"] is True
    assert dreamcast_fallback["controller_config"]["preview_support"] is True
    assert dreamcast_fallback["controller_config"]["write_support"] is False
    assert dreamcast_fallback["controller_config"]["actionable"] is False
    assert "Redream" in dreamcast_fallback["reason"]
    assert "Dreamcast fallback" in dreamcast_fallback["controller_config"]["reason"]
    assert "read-only" in dreamcast_fallback["display_name"].lower()


def test_discovery_finds_expected_emulator_exe_patterns(tmp_path):
    emulator_tree = tmp_path / "LaunchBox" / "Emulators"
    exe_paths = {
        "RetroArch": "retroarch.exe",
        "Dolphin": "Dolphin.exe",
        "Cemu": "Cemu.exe",
        "RPCS3": "rpcs3.exe",
        "DuckStation": "duckstation.exe",
        "Yuzu": "yuzu.exe",
        "Citra": "citra-qt.exe",
        "PPSSPP": "PPSSPPWindows.exe",
        "Xenia": "xenia_canary.exe",
        "Vita3K": "Vita3K.exe",
        "TeknoParrot": "TeknoParrotUi.exe",
        "Hypseus": "daphne.exe",
    }
    for folder, exe_name in exe_paths.items():
        install_dir = emulator_tree / folder
        install_dir.mkdir(parents=True, exist_ok=True)
        (install_dir / exe_name).write_text("", encoding="utf-8")

    discovered = EmulatorDiscoveryService(tmp_path, _mock_manifest()).discover_emulators(console_only=True)
    discovered_types = {info.type for info in discovered}

    assert {
        "retroarch",
        "dolphin",
        "cemu",
        "rpcs3",
        "duckstation",
        "yuzu",
        "citra",
        "ppsspp",
        "xenia",
        "vita3k",
    } <= discovered_types
    assert "teknoparrot" not in discovered_types
    assert "hypseus" not in discovered_types


def test_manager_filter_uses_only_live_and_snapshot_domains(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    mock_emulators = [
        _info("retroarch", "RetroArch"),
        _info("retroarch_gamepad", "RetroArch (Gamepad)"),
        _info("dolphin", "Dolphin"),
        _info("pcsx2", "PCSX2"),
        _info("duckstation", "DuckStation"),
        _info("mame", "MAME"),
        _info("teknoparrot", "TeknoParrot"),
    ]

    with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
        filtered = manager._filter_emulators(None)
        filtered_ids = [info.type for info in filtered]

    assert filtered_ids == ["retroarch", "dolphin", "pcsx2", "duckstation"]


def test_retroarch_variant_does_not_enter_generate_config_mutation_paths(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    mock_emulators = [_info("retroarch_gamepad", "RetroArch (Gamepad)")]

    with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
        with pytest.raises(HTTPException) as exc_info:
            manager.generate_configs(
                ["retroarch_gamepad"],
                dry_run=False,
                controls_override=_complete_controls(),
            )

    assert exc_info.value.status_code == 404
    assert not (tmp_path / "configs" / "console_wizard" / "current" / "retroarch_gamepad").exists()


def test_pcsx2_apply_is_blocked_without_exact_portable_target(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    result = manager._apply_to_emulator_config("pcsx2", {"input": "value"}, _info("pcsx2"))

    assert result["real_config_status"] == "path_not_found"
    assert result["real_config_file"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
    assert "missing at the exact supported path" in result["real_config_reason"]


def test_retroarch_variant_live_apply_is_blocked_before_file_write(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    config_path = tmp_path / "Emulators" / "RetroArch Gamepad" / "config" / "retroarch.cfg"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("original=true\n", encoding="utf-8")

    result = manager._apply_to_emulator_config(
        "retroarch_gamepad",
        {"input_player1_b_btn": "1"},
        _info("retroarch_gamepad", "RetroArch (Gamepad)", config_path=config_path),
    )

    assert result["real_config_status"] == STATUS_PREVIEW_ONLY
    assert result["real_config_file"] is None
    assert "live emulator config write not attempted" in result["real_config_reason"]
    assert config_path.read_text(encoding="utf-8") == "original=true\n"


def test_manager_list_emulators_includes_classification_truth(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    mock_emulators = [
        _info("retroarch", "RetroArch"),
        _info("retroarch_gamepad", "RetroArch (Gamepad)"),
        _info("mame", "MAME"),
    ]

    with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
        listed = _domain_map(manager.list_emulators())

    assert listed["retroarch"]["classification"] == STATUS_LIVE
    assert listed["retroarch"]["live_write_enabled"] is True
    assert listed["retroarch"]["controller_config_write_support"] is True
    assert listed["retroarch"]["renderer"]["live_write_authority"] == "retroarch"
    assert listed["retroarch"]["default_visible_in_wizard"] is True
    assert listed["retroarch"]["operator_actionable"] is True
    assert listed["retroarch_gamepad"]["classification"] == STATUS_PREVIEW_ONLY
    assert listed["retroarch_gamepad"]["live_write_enabled"] is False
    assert listed["retroarch_gamepad"]["controller_config_write_support"] is False
    assert listed["retroarch_gamepad"]["renderer"]["has_emulator_shaped_renderer"] is False
    assert listed["retroarch_gamepad"]["default_visible_in_wizard"] is False
    assert listed["retroarch_gamepad"]["operator_actionable"] is False
    assert "Duplicate/variant" in listed["retroarch_gamepad"]["hidden_reason"]
    assert listed["mame"]["classification"] == STATUS_EXCLUDED
    assert listed["mame"]["live_write_enabled"] is False
    assert listed["mame"]["controller_config"]["actionable"] is False
    assert listed["mame"]["renderer"]["live_write_authority"] == "none"
    assert listed["mame"]["default_visible_in_wizard"] is False
    assert listed["mame"]["operator_actionable"] is False
    assert listed["mame"]["ownership_lane"] == LANE_CHUCK_ARCADE
    assert listed["project64"]["classification"] == STATUS_UNSUPPORTED_DEAD
    assert listed["project64"]["default_visible_in_wizard"] is False
    assert listed["project64"]["operator_actionable"] is False


def test_cabinet_context_targets_include_controller_config_truth(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _mock_manifest())
    controls_path = tmp_path / "config/mappings/controls.json"
    controls_path.parent.mkdir(parents=True, exist_ok=True)
    controls_path.write_text(
        json.dumps({"mappings": _complete_controls()}),
        encoding="utf-8",
    )
    mock_emulators = [
        _info("retroarch", "RetroArch"),
        _info("dolphin", "Dolphin"),
        _info("pcsx2", "PCSX2"),
    ]

    with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
        context = manager.get_cabinet_context()

    targets = {target["id"]: target for target in context["targets"]}
    domains = {domain["id"]: domain for domain in context["domains"]}
    assert context["player_count"] == 2
    assert domains["dolphin"]["renderer"]["emulator_shape"] == "dolphin_gcpad"
    assert domains["dolphin"]["renderer"]["live_write_authority"] == "dolphin"
    assert targets["retroarch"]["controller_config_write_support"] is True
    assert targets["retroarch"]["controller_config"]["config_scope"] == CONFIG_SCOPE_GLOBAL
    assert targets["retroarch"]["controller_config"]["path_resolution"]["status"]
    assert targets["retroarch"]["controller_config_read_strategy"] == "line_config_reader"
    assert targets["retroarch"]["renderer"]["emulator_shape"] == "retroarch_input_config"
    assert targets["retroarch"]["renderer"]["live_write_authority"] == "retroarch"
    assert targets["dolphin"]["controller_config_write_support"] is True
    assert targets["dolphin"]["controller_config_scope"] == CONFIG_SCOPE_USER_PROFILE
    assert targets["dolphin"]["controller_config_preview_strategy"] == "controller_key_preview"
    assert targets["dolphin"]["renderer"]["emulator_shape"] == "dolphin_gcpad"
    assert targets["dolphin"]["renderer"]["live_write_authority"] == "dolphin"
    assert targets["pcsx2"]["controller_config_preview_support"] is True
    assert targets["pcsx2"]["controller_config_write_support"] is True
    assert targets["pcsx2"]["renderer"]["has_emulator_shaped_renderer"] is True
    assert targets["pcsx2"]["renderer"]["live_write_authority"] == "pcsx2"
