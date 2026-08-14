"""Private SDL identity proofs required before native Redream compilation."""

import copy
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from backend.services import device_scanner
from backend.services.console_wizard_manager import ConsoleWizardManager


SDL_GUID = "030003f05e0400008e02000000007200"
SDL_MAPPING = {
    "a": "b0",
    "b": "b1",
    "x": "b2",
    "y": "b3",
    "start": "b7",
    "dpup": "h0.1",
    "dpdown": "h0.4",
    "dpleft": "h0.8",
    "dpright": "h0.2",
    "leftx": "a0",
    "lefty": "a1",
    "lefttrigger": "a4",
    "righttrigger": "a5",
}


def _manifest():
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


def _opaque_controller_id(kind: str, label: str) -> str:
    digest = hashlib.sha256(
        f"controller_identity.v1\0{kind}\0{label}".encode("utf-8")
    ).hexdigest()
    return f"{kind}-v1:{digest[:32]}"


def _scanned_pad(label: str, *, slot: int, instance_id: int):
    player = slot + 1
    physical_device_id = _opaque_controller_id("controller-physical", label)
    controller_interface_id = _opaque_controller_id(
        "controller-interface", f"{label}\0xinput"
    )
    presence_proof_digest = hashlib.sha256(
        f"controller_hotplug_presence.v1\0{label}\0{player}".encode("utf-8")
    ).hexdigest()
    device = device_scanner._ScannedDevice(
        {
            "device_id": controller_interface_id,
            "physical_device_id": physical_device_id,
            "controller_interface_id": controller_interface_id,
            "identity_contract": "controller_identity.v1",
            "identity_quality": "session_only",
            "name": "Xbox 360 Controller",
            "product": "Xbox 360 Controller",
            "manufacturer": "XInput Device",
            "interface": "xinput",
            "joystick_index": slot,
            "xinput": True,
            "connected": True,
            "identity_proven": True,
            "endpoint_awake": True,
            "presence_contract": "controller_hotplug_presence.v1",
            "presence_proof_method": "controlled_endpoint_cycle.v1",
            "presence_proof_player": player,
            "presence_proof_expires_in_seconds": 1800,
            "controller_domain": "controller_wizard",
            "suggested_role": "gamepad",
            "source": "live_device_scan",
            "num_buttons": 11,
            "num_axes": 6,
            "num_hats": 1,
        }
    )
    device._controller_identity = {
        "fixture_physical_basis": f"private-physical:{label}",
        "fixture_interface_basis": f"private-interface:{label}:xinput",
        "presence_contract": "controller_hotplug_presence.v1",
        "presence_proof_method": "controlled_endpoint_cycle.v1",
        "presence_proof_player": player,
        "presence_proof_digest": presence_proof_digest,
    }
    device._wizard_sdl_identity = {
        "sdl_guid": SDL_GUID,
        "sdl_instance_id": instance_id,
        "sdl_attached": True,
        "sdl_controller_mapping": dict(SDL_MAPPING),
    }
    return device


def _resolved_pair(manager, p1, p2):
    return manager.resolve_live_device_roster(
        [
            {"player": 1, "device_id": p1["device_id"]},
            {"player": 2, "device_id": p2["device_id"]},
        ],
        devices=[p1, p2],
    )


def test_pygame_scan_keeps_normalized_sdl_proof_out_of_public_device_dict():
    joysticks = [
        SimpleNamespace(
            init=lambda: None,
            get_name=lambda: "Xbox 360 Controller",
            get_guid=lambda: SDL_GUID.upper(),
            get_instance_id=lambda: 9,
            get_numbuttons=lambda: 11,
            get_numaxes=lambda: 6,
            get_numhats=lambda: 1,
        )
    ]
    fake_pygame = SimpleNamespace(
        get_init=lambda: True,
        init=lambda: None,
        event=SimpleNamespace(pump=lambda: None),
        joystick=SimpleNamespace(
            get_init=lambda: True,
            init=lambda: None,
            get_count=lambda: len(joysticks),
            Joystick=lambda index: joysticks[index],
        ),
    )
    handle = SimpleNamespace(
        attached=lambda: True,
        get_mapping=lambda: {**SDL_MAPPING, "A": "B0", "crc": "F003"},
        quit=lambda: None,
    )
    fake_controller = SimpleNamespace(
        get_init=lambda: True,
        init=lambda: None,
        is_controller=lambda index: True,
        Controller=SimpleNamespace(from_joystick=lambda joystick: handle),
    )

    with patch.object(device_scanner, "pygame", fake_pygame), patch.object(
        device_scanner,
        "pygame_controller",
        fake_controller,
    ):
        devices = device_scanner._xinput_enumeration()

    assert len(devices) == 1
    assert not any(key.startswith("sdl_") for key in devices[0])
    assert "sdl_" not in json.dumps(devices[0])
    assert devices[0]._wizard_sdl_identity == {
        "sdl_guid": SDL_GUID,
        "sdl_instance_id": 9,
        "sdl_attached": True,
        "sdl_controller_mapping": {
            **dict(sorted(SDL_MAPPING.items())),
            "crc": "f003",
        },
    }

    with patch.object(device_scanner, "pygame", fake_pygame), patch.object(
        device_scanner,
        "pygame_controller",
        None,
    ):
        without_controller_api = device_scanner._xinput_enumeration()

    assert without_controller_api[0]._wizard_sdl_identity == {
        "sdl_guid": SDL_GUID,
        "sdl_instance_id": 9,
    }


def test_redream_allows_same_guid_when_live_slots_and_instances_are_distinct(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _manifest())
    roster = _resolved_pair(
        manager,
        _scanned_pad("pad-one", slot=0, instance_id=40),
        _scanned_pad("pad-two", slot=1, instance_id=41),
    )

    assert roster["status"] == "ready"
    assert [
        row["live_device"]._wizard_sdl_identity["sdl_guid"]
        for row in roster["players"]
    ] == [
        SDL_GUID,
        SDL_GUID,
    ]
    assert "sdl_" not in json.dumps(roster)

    proof = manager._redream_live_binding_proof(roster["players"])
    copied_proof = manager._redream_live_binding_proof(
        copy.deepcopy(roster["players"])
    )

    assert proof["status"] == "ready"
    assert copied_proof == proof
    assert [row["joystick_index"] for row in proof["players"]] == [0, 1]
    assert [row["sdl_instance_id"] for row in proof["players"]] == [40, 41]


@pytest.mark.parametrize("invalid_part", ["missing", "guid", "instance", "mapping"])
def test_redream_never_treats_missing_or_invalid_sdl_proof_as_ready(tmp_path, invalid_part):
    manager = ConsoleWizardManager(tmp_path, _manifest())
    p1 = _scanned_pad("pad-one", slot=0, instance_id=40)
    p2 = _scanned_pad("pad-two", slot=1, instance_id=41)
    if invalid_part == "missing":
        p2._wizard_sdl_identity = None
    elif invalid_part == "guid":
        p2._wizard_sdl_identity["sdl_guid"] = "NOT-A-GUID"
    elif invalid_part == "instance":
        p2._wizard_sdl_identity["sdl_instance_id"] = -1
    else:
        p2._wizard_sdl_identity["sdl_controller_mapping"].pop("lefttrigger")

    roster = _resolved_pair(manager, p1, p2)
    if invalid_part != "mapping":
        assert roster["status"] == "rebind_required"
        assert roster["players"] == []
        assert [item["code"] for item in roster["blockers"]] == [
            "live_binding_incomplete"
        ]
        return

    assert roster["status"] == "ready"

    proof = manager._redream_live_binding_proof(roster["players"])

    assert proof["status"] == "blocked"
    assert proof["players"] == []
    assert [item["code"] for item in proof["blockers"]] == [
        "redream_sdl_identity_unproven"
    ]


def test_redream_rejects_duplicate_sdl_instance_even_with_distinct_slots(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _manifest())
    roster = _resolved_pair(
        manager,
        _scanned_pad("pad-one", slot=0, instance_id=40),
        _scanned_pad("pad-two", slot=1, instance_id=40),
    )

    proof = manager._redream_live_binding_proof(roster["players"])

    assert proof["status"] == "blocked"
    assert proof["blockers"][0]["code"] == "redream_sdl_identity_unproven"


def test_redream_does_not_trust_dictionary_injected_sdl_fields(tmp_path):
    manager = ConsoleWizardManager(tmp_path, _manifest())
    p1 = dict(_scanned_pad("pad-one", slot=0, instance_id=40))
    p2 = dict(_scanned_pad("pad-two", slot=1, instance_id=41))
    for slot, device in enumerate((p1, p2)):
        device.update(
            {
                "sdl_guid": SDL_GUID,
                "sdl_instance_id": slot,
                "sdl_controller_mapping": dict(SDL_MAPPING),
            }
        )

    roster = _resolved_pair(manager, p1, p2)
    proof = manager._redream_live_binding_proof(roster["players"])

    assert proof["status"] == "blocked"
    assert "sdl_" not in json.dumps(roster)
    assert all(
        row["live_device"]._wizard_sdl_identity is None
        for row in roster["players"]
    )
