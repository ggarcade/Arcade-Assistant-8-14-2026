import json
import threading

import pytest

import backend.services.device_scanner as device_scanner
from backend.services import encoder_declaration
from backend.services.device_scanner import (
    _ScannedDevice,
    _apply_controller_presence_proofs,
    _apply_encoder_board_identity,
    _attach_controller_identity,
    _pnp_entries_to_gamepad_devices,
    _pnp_entries_to_hid_devices,
    _reset_controller_presence_state_for_tests,
    get_controller_presence_status,
    observe_controller_presence_capture,
    reset_controller_presence_capture,
    start_controller_presence_capture,
)
from backend.services.encoder_board_registry import (
    exact_chuck_native_xinput_slots,
    exact_xinput_topology_member_ids,
    has_exact_xinput_topology_proof,
)


@pytest.fixture(autouse=True)
def _reset_presence_state():
    _reset_controller_presence_state_for_tests()
    device_scanner._xinput_pnp_topology_digest = None
    yield
    _reset_controller_presence_state_for_tests()
    device_scanner._xinput_pnp_topology_digest = None


def _presence_endpoint(label, instance_id, joystick_index, *, domain="identity_unresolved"):
    device = _ScannedDevice(
        {
            "product": "Xbox 360 Controller",
            "manufacturer": "XInput Device",
            "interface": "xinput",
            "xinput": True,
            "joystick_index": joystick_index,
            "num_buttons": 11,
            "num_axes": 6,
            "num_hats": 1,
            "suggested_role": "identity_ambiguous",
            "controller_domain": domain,
            "identity_ambiguous": domain == "identity_unresolved",
            "requires_identity_proof": domain == "identity_unresolved",
            "hidden_from_console_wizard": domain == "identity_unresolved",
            "selectable_by_wizard": False,
        }
    )
    device._wizard_sdl_identity = {
        "sdl_guid": "030000005e0400008e02000000007200",
        "sdl_instance_id": instance_id,
        "sdl_attached": True,
        "sdl_controller_mapping": {
            "a": "b0",
            "b": "b1",
            "leftx": "a0",
            "lefty": "a1",
        },
    }
    return _attach_controller_identity(
        device,
        physical_basis=f"session:{label}:{instance_id}",
        interface_basis=f"joystick:{instance_id}",
        quality="session_only",
        private_evidence={
            "sdl_instance_id": instance_id,
            "raw_instance_ids": [f"PRIVATE-{label}"],
        },
    )


def _foreign_presence_node(label="PACTO"):
    node = _ScannedDevice(
        {
            "product": "Cabinet encoder",
            "interface": "xinput_topology",
            "xinput": True,
            "suggested_role": "arcade_encoder",
            "device_class": "cabinet_encoder",
            "controller_domain": "controller_chuck",
            "selectable_by_wizard": False,
        }
    )
    return _attach_controller_identity(
        node,
        physical_basis=f"foreign:{label}",
        interface_basis="topology",
        quality="port_bound",
        private_evidence={"raw_instance_ids": [f"PRIVATE-{label}"]},
    )


def _confirm_presence_baseline(capture_id, player, baseline, now):
    result = observe_controller_presence_capture(
        capture_id=capture_id,
        player=player,
        devices=baseline,
        _now=now,
    )
    assert result["status"] == "baseline_ready"
    return result


def test_xinput_enumeration_pumps_sdl_before_reading_hotplug_count(monkeypatch):
    calls = []
    sdl_thread_ids = []
    runtime = {"physical_count": 2, "published_count": 2}

    class FakeJoystick:
        def __init__(self, index):
            self.index = index

        def init(self):
            calls.append(("handle_init", self.index))

        def get_name(self):
            return (
                "Controller (8BitDo UM 2 Receiver)"
                if self.index == 2
                else "Xbox 360 Controller"
            )

        @staticmethod
        def get_numbuttons():
            return 11

        @staticmethod
        def get_numaxes():
            return 6

        @staticmethod
        def get_numhats():
            return 1

    class FakeJoystickModule:
        @staticmethod
        def get_init():
            return True

        @staticmethod
        def get_count():
            sdl_thread_ids.append(threading.get_ident())
            calls.append(("get_count", runtime["published_count"]))
            return runtime["published_count"]

        @staticmethod
        def Joystick(index):
            sdl_thread_ids.append(threading.get_ident())
            return FakeJoystick(index)

        @staticmethod
        def init():
            raise AssertionError("The live joystick subsystem must not be reinitialized")

        @staticmethod
        def quit():
            raise AssertionError("The live joystick subsystem must not be stopped")

    class FakeEventModule:
        @staticmethod
        def pump():
            sdl_thread_ids.append(threading.get_ident())
            calls.append("pump")
            # Model SDL retaining an opened index after removal. The native
            # controller attached bit must still remove it from presence.
            runtime["published_count"] = max(
                runtime["published_count"], runtime["physical_count"]
            )

    class FakePygame:
        joystick = FakeJoystickModule()
        event = FakeEventModule()

        @staticmethod
        def get_init():
            return True

    monkeypatch.setattr(device_scanner, "pygame", FakePygame())
    monkeypatch.setattr(
        device_scanner,
        "_pygame_sdl_identity",
        lambda _joystick, index: {
            "sdl_guid": "030000005e0400008e02000000007200",
            "sdl_instance_id": index,
            "sdl_controller_mapping": {"a": "b0"},
            "sdl_attached": index < runtime["physical_count"],
        },
    )

    first_scan = device_scanner._xinput_enumeration()
    runtime["physical_count"] = 3
    second_scan = device_scanner._xinput_enumeration()
    runtime["physical_count"] = 2
    third_scan = device_scanner._xinput_enumeration()

    assert len(first_scan) == 2
    assert len(second_scan) == 3
    assert second_scan[2]["product"] == "Controller (8BitDo UM 2 Receiver)"
    assert second_scan[2]["joystick_index"] == 2
    assert len(third_scan) == 2
    assert calls.index("pump") < calls.index(("get_count", 2))
    from backend.services.pygame_runtime import PYGAME_RUNTIME

    assert set(sdl_thread_ids) == {PYGAME_RUNTIME.owner_ident}
    assert PYGAME_RUNTIME.owner_ident != threading.get_ident()


def test_controlled_pnp_native_deltas_prove_two_identical_controllers(monkeypatch):
    pacto_container = "{0214ffd8-bfd1-59b8-b403-b19863a4dc71}"
    p1_container = "{1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93}"
    p2_container = "{d1a55db8-8bc0-539e-bf05-76b9cce50c74}"
    def pnp_node(
        container,
        suffix,
        *,
        domain="controller_wizard",
        vid="2DC8",
        pid="310B",
    ):
        device = _pnp_entries_to_gamepad_devices(
            [
                {
                    "InstanceId": f"USB\\VID_{vid}&PID_{pid}\\{suffix}",
                    "FriendlyName": "Xbox 360 Controller for Windows",
                    "Class": "XnaComposite",
                    "ContainerId": container,
                }
            ]
        )[0]
        device["controller_domain"] = domain
        device["suggested_role"] = (
            "arcade_encoder" if domain == "controller_chuck" else "gamepad"
        )
        device["selectable_by_wizard"] = domain != "controller_chuck"
        if domain == "controller_chuck":
            device["device_class"] = "cabinet_encoder"
        return device

    pacto_pnp = pnp_node(
        pacto_container,
        "PACTO",
        domain="controller_chuck",
        vid="045E",
        pid="028E",
    )

    def native_node(slot):
        device = _ScannedDevice(
            {
                "product": "Native XInput endpoint",
                "manufacturer": "Windows XInput",
                "interface": "xinput_native",
                "xinput": True,
                "joystick_index": slot,
                "num_buttons": 16,
                "num_axes": 6,
                "num_hats": 1,
                "suggested_role": "identity_ambiguous",
                "controller_domain": "identity_unresolved",
                "identity_ambiguous": True,
                "requires_identity_proof": True,
                "hidden_from_console_wizard": True,
                "selectable_by_wizard": False,
            }
        )
        return _attach_controller_identity(
            device,
            physical_basis=f"xinput-session-slot:{slot}",
            interface_basis=f"xinput-user-slot:{slot}",
            quality="session_only",
            private_evidence={"xinput_user_index": slot},
        )

    def state(
        *,
        p1=False,
        p1_pnp_suffix=None,
        p2=False,
        p2_pnp_suffix=None,
    ):
        # Slots 0/1 are the always-present Pacto endpoints. They remain
        # unresolved at native XInput and can never become a candidate because
        # they are part of the controlled baseline.
        rows = [native_node(0), native_node(1), pacto_pnp]
        if p1:
            rows.extend(
                [
                    native_node(2),
                    pnp_node(p1_container, p1_pnp_suffix or "P1"),
                ]
            )
        if p2:
            rows.extend(
                [
                    native_node(3),
                    pnp_node(p2_container, p2_pnp_suffix or "P2"),
                ]
            )
        return rows

    baseline = state()
    p1_first = state(p1=True, p1_pnp_suffix="P1-A")
    p1_off = state()
    p1_live = state(p1=True, p1_pnp_suffix="P1-B")
    both_first = state(
        p1=True,
        p1_pnp_suffix="P1-C",
        p2=True,
        p2_pnp_suffix="P2-A",
    )
    p2_off = state(p1=True, p1_pnp_suffix="P1-D")
    both_live = state(
        p1=True,
        p1_pnp_suffix="P1-E",
        p2=True,
        p2_pnp_suffix="P2-B",
    )
    scans = iter(
        [
            baseline,
            baseline,
            p1_first,
            p1_off,
            p1_live,
            p1_live,
            p1_live,
            both_first,
            p2_off,
            both_live,
            both_live,
        ]
    )
    monkeypatch.setattr(device_scanner, "scan_devices", lambda: next(scans))

    started = start_controller_presence_capture(_now=100.0)
    capture_id = started["capture_id"]
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=1, _now=100.1
    )["status"] == "baseline_ready"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=1, _now=100.2
    )["status"] == "candidate_detected"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=1, _now=100.3
    )["status"] == "candidate_off_verified"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=1, _now=100.4
    )["status"] == "stabilizing"
    p1_verified = observe_controller_presence_capture(
        capture_id=capture_id, player=1, _now=101.5
    )
    assert p1_verified["status"] == "player_verified"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=2, _now=101.6
    )["status"] == "baseline_ready"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=2, _now=101.7
    )["status"] == "candidate_detected"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=2, _now=101.8
    )["status"] == "candidate_off_verified"
    assert observe_controller_presence_capture(
        capture_id=capture_id, player=2, _now=101.9
    )["status"] == "stabilizing"
    complete = observe_controller_presence_capture(
        capture_id=capture_id, player=2, _now=103.0
    )
    assert complete["status"] == "complete"

    keyed = {device["device_id"]: device for device in both_live}
    _apply_controller_presence_proofs(keyed, _now=103.1)
    proven = [
        device
        for device in keyed.values()
        if device.get("identity_proven") is True
    ]
    assert len(proven) == 2
    assert {device["presence_proof_player"] for device in proven} == {1, 2}
    assert {device["joystick_index"] for device in proven} == {2, 3}
    assert len({device["physical_device_id"] for device in proven}) == 2
    assert all(device["pnp_identity_correlated"] is True for device in proven)
    assert all(device["native_xinput_binding_proven"] is True for device in proven)
    assert all(device["interface"] == "xinput_native" for device in proven)


def test_presence_capture_accepts_pnp_matched_returning_slot_reassignment(
    monkeypatch,
):
    monkeypatch.setattr(device_scanner.platform, "system", lambda: "Windows")

    def pnp_node(container_id, suffix, *, domain="controller_wizard"):
        device = _pnp_entries_to_gamepad_devices(
            [
                {
                    "InstanceId": f"USB\\VID_2DC8&PID_310B\\{suffix}",
                    "FriendlyName": "Xbox 360 Controller for Windows",
                    "Class": "XnaComposite",
                    "ContainerId": container_id,
                }
            ]
        )[0]
        device["controller_domain"] = domain
        device["suggested_role"] = (
            "arcade_encoder" if domain == "controller_chuck" else "gamepad"
        )
        device["selectable_by_wizard"] = domain != "controller_chuck"
        if domain == "controller_chuck":
            device["device_class"] = "cabinet_encoder"
        return device

    def native_node(slot):
        device = _ScannedDevice(
            {
                "product": "Native XInput endpoint",
                "interface": "xinput_native",
                "xinput": True,
                "joystick_index": slot,
                "num_buttons": 16,
                "num_axes": 6,
                "num_hats": 1,
                "suggested_role": "identity_ambiguous",
                "controller_domain": "identity_unresolved",
                "identity_ambiguous": True,
                "requires_identity_proof": True,
                "hidden_from_console_wizard": True,
                "selectable_by_wizard": False,
            }
        )
        return _attach_controller_identity(
            device,
            physical_basis=f"xinput-session-slot:{slot}",
            interface_basis=f"xinput-user-slot:{slot}",
            quality="session_only",
            private_evidence={"xinput_user_index": slot},
        )

    pacto = pnp_node(
        "{0214ffd8-bfd1-59b8-b403-b19863a4dc71}",
        "PACTO",
        domain="controller_chuck",
    )
    p1_container = "{1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93}"
    baseline = [native_node(0), pacto]
    first_awake = [*baseline, native_node(2), pnp_node(p1_container, "P1-A")]
    returned_awake = [
        *baseline,
        native_node(3),
        pnp_node(p1_container, "P1-B"),
    ]

    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=105.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 105.1)
    assert observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=first_awake,
        _now=106.0,
    )["status"] == "candidate_detected"
    assert observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=baseline,
        _now=107.0,
    )["status"] == "candidate_off_verified"
    assert observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=returned_awake,
        _now=108.0,
    )["status"] == "stabilizing"
    complete = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=returned_awake,
        _now=109.1,
    )

    assert complete["status"] == "complete"
    keyed = {device["device_id"]: device for device in returned_awake}
    _apply_controller_presence_proofs(keyed, _now=109.2)
    proven = [
        device
        for device in keyed.values()
        if device.get("presence_proof_player") == 1
    ]
    assert len(proven) == 1
    assert proven[0]["joystick_index"] == 3


@pytest.mark.parametrize("reverse_sources", [False, True])
def test_presence_deduplicates_exact_pnp_source_observations_only(
    reverse_sources,
):
    def source_pair(container_id, suffix):
        entry = {
            "InstanceId": f"USB\\VID_2DC8&PID_310B\\{suffix}",
            "FriendlyName": "Xbox 360 Controller for Windows",
            "Class": "XnaComposite",
            "ContainerId": container_id,
        }
        return (
            _pnp_entries_to_gamepad_devices([entry])[0],
            _pnp_entries_to_hid_devices([entry])[0],
        )

    first = source_pair(
        "{1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93}",
        "IDENTICAL-A",
    )
    second = source_pair(
        "{d1a55db8-8bc0-539e-bf05-76b9cce50c74}",
        "IDENTICAL-B",
    )
    rows = [*first, *second]
    if reverse_sources:
        rows.reverse()

    presence = device_scanner._controller_presence_snapshot(rows)

    assert len(presence["pnp_endpoints"]) == 2
    assert {
        endpoint["device"].get("source")
        for endpoint in presence["pnp_endpoints"].values()
    } == {"windows_pnp"}
    assert len(
        {
            endpoint["physical_device_id"]
            for endpoint in presence["pnp_endpoints"].values()
        }
    ) == 2


def test_stable_windows_views_reject_scan_race_and_commit_only_after_success(
    monkeypatch,
):
    def topology(device_id):
        return [
            {
                "device_id": device_id,
                "physical_device_id": f"physical-{device_id}",
                "interface": "xinput_pnp",
                "xinput": True,
            }
        ]

    previous_digest = "previous-stable-digest"
    device_scanner._xinput_pnp_topology_digest = previous_digest
    pnp_reads = iter([topology("before"), topology("after")])
    monkeypatch.setattr(
        device_scanner,
        "_windows_pnp_gamepad_enumeration",
        lambda: next(pnp_reads),
    )
    native_calls = []
    monkeypatch.setattr(
        device_scanner,
        "_native_xinput_enumeration",
        lambda: native_calls.append(True) or ["native"],
    )
    monkeypatch.setattr(device_scanner, "_xinput_enumeration", lambda: ["sdl"])

    with pytest.raises(RuntimeError, match="topology changed"):
        device_scanner._stable_windows_controller_enumeration()
    assert native_calls == [True]
    assert device_scanner._xinput_pnp_topology_digest == previous_digest

    stable = topology("stable")
    pnp_reads = iter([stable, stable])
    monkeypatch.setattr(
        device_scanner,
        "_windows_pnp_gamepad_enumeration",
        lambda: next(pnp_reads),
    )
    monkeypatch.setattr(
        device_scanner,
        "_native_xinput_enumeration",
        lambda: (_ for _ in ()).throw(
            RuntimeError("native sample failed")
        ),
    )
    with pytest.raises(RuntimeError, match="native sample failed"):
        device_scanner._stable_windows_controller_enumeration()
    assert device_scanner._xinput_pnp_topology_digest == previous_digest

    pnp_reads = iter([stable, stable])
    monkeypatch.setattr(
        device_scanner,
        "_windows_pnp_gamepad_enumeration",
        lambda: next(pnp_reads),
    )
    monkeypatch.setattr(
        device_scanner,
        "_native_xinput_enumeration",
        lambda: ["native"],
    )
    monkeypatch.setattr(device_scanner, "_xinput_enumeration", lambda: ["sdl"])
    sdl, native, pnp = device_scanner._stable_windows_controller_enumeration()
    assert sdl == ["sdl"]
    assert native == ["native"]
    assert pnp == stable
    assert device_scanner._xinput_pnp_topology_digest != previous_digest


def test_automatic_roster_rejects_pnp_drift_around_final_board_scan(
    monkeypatch,
):
    initial = [
        _automatic_roster_pnp_node(
            "{1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93}",
            "PAD-A",
        )
    ]
    changed = [
        _automatic_roster_pnp_node(
            "{d1a55db8-8bc0-539e-bf05-76b9cce50c74}",
            "PAD-B",
        )
    ]
    monkeypatch.setattr(device_scanner.platform, "system", lambda: "Windows")
    monkeypatch.setattr(device_scanner, "_hid_enumeration", lambda: [])
    monkeypatch.setattr(device_scanner, "_usb_enumeration", lambda: [])
    monkeypatch.setattr(
        device_scanner,
        "_stable_windows_controller_enumeration",
        lambda: ([], [], initial),
    )
    monkeypatch.setattr(
        device_scanner,
        "_windows_pnp_hid_enumeration",
        lambda: [],
    )
    final_pnp_reads = iter([initial, changed])
    monkeypatch.setattr(
        device_scanner,
        "_windows_pnp_gamepad_enumeration",
        lambda: next(final_pnp_reads),
    )
    monkeypatch.setattr(
        device_scanner,
        "_authoritative_encoder_boards",
        lambda: [_pacto_board([])],
    )

    result = device_scanner.scan_devices_with_automatic_roster()

    assert result["devices"] == []
    assert result["automatic_roster"]["status"] == "blocked"
    assert result["automatic_roster"]["code"] == "controller_topology_changed"
    assert result["automatic_roster"]["physical_identity_joined"] is False


def _complete_presence_cycle(capture_id, player, baseline, candidate, now):
    detected = observe_controller_presence_capture(
        capture_id=capture_id,
        player=player,
        devices=[*baseline, candidate],
        _now=now,
    )
    assert detected["status"] == "candidate_detected"
    powered_off = observe_controller_presence_capture(
        capture_id=capture_id,
        player=player,
        devices=baseline,
        _now=now + 1.0,
    )
    assert powered_off["status"] == "candidate_off_verified"
    powered_on = observe_controller_presence_capture(
        capture_id=capture_id,
        player=player,
        devices=[*baseline, candidate],
        _now=now + 2.0,
    )
    assert powered_on["status"] == "stabilizing"
    return observe_controller_presence_capture(
        capture_id=capture_id,
        player=player,
        devices=[*baseline, candidate],
        _now=now + 3.1,
    )


@pytest.fixture
def declared_pacto_cabinet(tmp_path, monkeypatch):
    """Declare the standard 2P Pacto cabinet contract for roster tests."""

    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    encoder_declaration.save_encoder_declaration(tmp_path, board_model="pacto_2000t")
    return tmp_path


def _pacto_board(raw_device_ids):
    return {
        "name": "PactoTech 2000T",
        "vendor": "PactoTech",
        "vid": "0x045e",
        "pid": "0x028e",
        "registry_id": "pactotech_2000t",
        "board_class": "cabinet_encoder",
        "authority_status": "cabinet_authoritative",
        "board_type": "Pacto_2000T",
        "players": 2,
        "xinput_interfaces": ["IG_00", "IG_01"],
        "raw_device_ids": raw_device_ids,
        "confidence": 0.98,
        "detection_source": "windows_pnp_xinput_topology",
        "parent_hub": "045e:028e:7&cabinet",
    }


def _automatic_roster_native_node(slot):
    device = _ScannedDevice(
        {
            "product": "Native XInput endpoint",
            "manufacturer": "Windows XInput",
            "interface": "xinput_native",
            "xinput": True,
            "joystick_index": slot,
            "num_buttons": 16,
            "num_axes": 6,
            "num_hats": 1,
            "suggested_role": "identity_ambiguous",
            "controller_domain": "identity_unresolved",
            "identity_ambiguous": True,
            "requires_identity_proof": True,
            "hidden_from_console_wizard": True,
            "selectable_by_wizard": False,
        }
    )
    return _attach_controller_identity(
        device,
        physical_basis=f"xinput-session-slot:{slot}",
        interface_basis=f"xinput-user-slot:{slot}",
        quality="session_only",
        private_evidence={"xinput_user_index": slot},
    )


def _automatic_roster_pnp_node(container_id, suffix):
    device = _pnp_entries_to_gamepad_devices(
        [
            {
                "InstanceId": f"USB\\VID_2DC8&PID_310B\\{suffix}",
                "FriendlyName": "Xbox 360 Controller for Windows",
                "Class": "XnaComposite",
                "ContainerId": container_id,
            }
        ]
    )[0]
    device["suggested_role"] = "gamepad"
    device["controller_domain"] = "controller_wizard"
    device["selectable_by_wizard"] = True
    return device


def _automatic_roster_owned_pnp_node(raw_instance_id):
    device = _ScannedDevice(
        {
            "vid": "0x045e",
            "pid": "0x028e",
            "product": "Cabinet XInput interface",
            "manufacturer": "PactoTech",
            "interface": "xinput_pnp",
            "xinput": True,
            "suggested_role": "identity_ambiguous",
            "controller_domain": "identity_unresolved",
            "selectable_by_wizard": False,
        }
    )
    return _attach_controller_identity(
        device,
        physical_basis="container:pacto-cabinet",
        interface_basis=f"pnp-cabinet:{raw_instance_id}",
        quality="port_bound",
        private_evidence={"raw_instance_ids": [raw_instance_id]},
    )


def _automatic_roster_rows():
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    board = _pacto_board(raw_ids)
    rows = [
        *[_automatic_roster_native_node(slot) for slot in range(4)],
        _automatic_roster_pnp_node(
            "{1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93}",
            "PAD-A",
        ),
        _automatic_roster_pnp_node(
            "{d1a55db8-8bc0-539e-bf05-76b9cce50c74}",
            "PAD-B",
        ),
        _automatic_roster_owned_pnp_node(raw_ids[0]),
    ]
    snapshot = {device["device_id"]: device for device in rows}
    _apply_encoder_board_identity(snapshot, [board])
    return list(snapshot.values())


def test_exact_chuck_native_slots_require_registry_declared_topology_guards():
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]

    assert exact_chuck_native_xinput_slots(_pacto_board(raw_ids)) == [0, 1]
    assert exact_chuck_native_xinput_slots(_pacto_board(raw_ids[:1])) == []


def test_automatic_roster_excludes_exact_pacto_slots_and_assigns_external_slots(
    monkeypatch,
    declared_pacto_cabinet,
):
    rows = _automatic_roster_rows()
    assert any(
        device.get("interface") == "xinput_pnp"
        and device.get("controller_domain") == "controller_chuck"
        for device in rows
    )
    monkeypatch.setattr(device_scanner, "scan_devices", lambda: rows)

    result = device_scanner.scan_devices_with_automatic_roster()
    roster = result["automatic_roster"]

    assert result["devices"] is rows
    assert roster["status"] == "ready"
    assert roster["contract"] == "controller_native_slot_roster.v1"
    assert roster["method"] == "stable_bracketed_xinput.v1"
    assert roster["authority_scope"] == "session_projection"
    assert roster["join_scope"] == "set_not_pairwise"
    assert roster["physical_identity_joined"] is False
    assert roster["required_players"] == [1, 2]
    assert [entry["joystick_index"] for entry in roster["players"]] == [2, 3]
    assert [entry["player"] for entry in roster["players"]] == [1, 2]
    assert roster["chuck_native_slot_count"] == 2
    assert roster["external_endpoint_count"] == 2
    assert "identity_proven" not in roster
    assert "presence_proof_player" not in roster

    serialized = json.dumps(result)
    assert "1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93" not in serialized
    assert "d1a55db8-8bc0-539e-bf05-76b9cce50c74" not in serialized


@pytest.mark.parametrize(
    ("domain", "suggested_role"),
    (
        ("led_blinky", "led_controller"),
        ("third_party_owner", "gamepad"),
    ),
)
def test_automatic_roster_fails_closed_on_foreign_external_xinput_pnp(
    domain,
    suggested_role,
    declared_pacto_cabinet,
):
    rows = _automatic_roster_rows()
    foreign = _ScannedDevice(
        {
            "vid": "0x045e",
            "pid": "0x02ea",
            "product": "Foreign XInput endpoint",
            "manufacturer": "Foreign owner",
            "interface": "xinput_pnp",
            "xinput": True,
            "suggested_role": suggested_role,
            "controller_domain": domain,
            "selectable_by_wizard": False,
            "is_led_device": domain == "led_blinky",
        }
    )
    _attach_controller_identity(
        foreign,
        physical_basis=f"container:{domain}",
        interface_basis=f"pnp-foreign:{domain}",
        quality="port_bound",
        private_evidence={
            "raw_instance_ids": [
                rf"USB\VID_045E&PID_02EA\{domain.upper()}"
            ]
        },
    )
    rows.append(foreign)

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "blocked"
    assert roster["code"] == "native_xinput_ownership_ambiguous"
    assert roster["physical_identity_joined"] is False


def test_automatic_roster_digest_is_stable_across_enumeration_order(
    declared_pacto_cabinet,
):
    rows = _automatic_roster_rows()

    first = device_scanner._build_automatic_controller_roster(rows)
    second = device_scanner._build_automatic_controller_roster(list(reversed(rows)))

    assert first["status"] == second["status"] == "ready"
    assert first["players"] == second["players"]
    assert first["roster_digest"] == second["roster_digest"]
    assert first["external_pnp_set_digest"] == second["external_pnp_set_digest"]


def test_automatic_roster_uses_2p_declaration_when_chuck_publishes_no_slots(
    declared_pacto_cabinet,
):
    """A saved 2P declaration excludes cabinet endpoints without Chuck slots."""

    rows = [
        device
        for device in _automatic_roster_rows()
        if device.get("interface") != "xinput_topology"
    ]

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "ready"
    assert [entry["joystick_index"] for entry in roster["players"]] == [2, 3]
    assert roster["physical_identity_joined"] is False


def test_automatic_roster_fails_closed_without_a_declaration_when_chuck_is_silent(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    rows = [
        device
        for device in _automatic_roster_rows()
        if device.get("interface") != "xinput_topology"
    ]

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "blocked"
    assert roster["code"] == "cabinet_topology_unverified"
    assert roster["declaration_missing"] is True


def test_automatic_roster_fails_closed_without_a_cabinet_declaration(
    tmp_path,
    monkeypatch,
):
    """An undeclared cabinet has no exclusion contract; nothing may proceed."""

    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))

    roster = device_scanner._build_automatic_controller_roster(
        _automatic_roster_rows()
    )

    assert roster["status"] == "blocked"
    assert roster["code"] == "cabinet_topology_unverified"
    assert roster["declaration_missing"] is True
    assert roster["physical_identity_joined"] is False


def test_automatic_roster_fails_closed_when_declaration_contradicts_topology(
    tmp_path,
    monkeypatch,
):
    """A declared/observed mismatch means hardware changed; relearn required."""

    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    encoder_declaration.save_encoder_declaration(tmp_path, board_model="pacto_4000t")

    roster = device_scanner._build_automatic_controller_roster(
        _automatic_roster_rows()
    )

    assert roster["status"] == "blocked"
    assert roster["code"] == "cabinet_topology_unverified"
    assert roster["declared_board_model"] == "pacto_4000t"
    assert roster["declared_cabinet_endpoints"] == 4
    assert roster["observed_cabinet_endpoints"] == 2


def test_declared_4p_cabinet_keeps_failing_closed_with_zero_handheld_slots(
    tmp_path,
    monkeypatch,
):
    """A 4P board owns every XInput slot; Configure All must not invent room."""

    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    encoder_declaration.save_encoder_declaration(tmp_path, board_model="pacto_4000t")
    raw_ids = [
        rf"USB\VID_045E&PID_028E&IG_0{index}\7&CABINET&0&0{index}"
        for index in range(4)
    ]
    board = _pacto_board(raw_ids)
    board.update(
        {
            "name": "PactoTech 4000T",
            "registry_id": "pactotech_4000t",
            "board_type": "Pacto_4000T",
            "players": 4,
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        }
    )
    rows = [
        *[_automatic_roster_native_node(slot) for slot in range(4)],
        _automatic_roster_pnp_node(
            "{1d69dbf6-cff3-11f0-bb1e-3c7c3f22fc93}",
            "PAD-A",
        ),
        _automatic_roster_pnp_node(
            "{d1a55db8-8bc0-539e-bf05-76b9cce50c74}",
            "PAD-B",
        ),
        *[_automatic_roster_owned_pnp_node(raw_id) for raw_id in raw_ids],
    ]
    snapshot = {device["device_id"]: device for device in rows}
    _apply_encoder_board_identity(snapshot, [board])

    roster = device_scanner._build_automatic_controller_roster(
        list(snapshot.values())
    )

    assert roster["status"] == "blocked"
    assert roster["code"] == "native_xinput_slot_count_mismatch"
    assert roster["observed_external_controller_count"] == 0


def test_automatic_roster_fails_closed_on_external_native_count_mismatch(
    declared_pacto_cabinet,
):
    rows = _automatic_roster_rows()
    first_external = next(
        device
        for device in rows
        if device.get("interface") == "xinput_pnp"
        and device.get("controller_domain") == "controller_wizard"
    )
    rows.remove(first_external)

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "blocked"
    assert roster["code"] == "external_endpoint_count_mismatch"
    assert roster["observed_external_controller_count"] == 1


def test_automatic_roster_reports_one_remaining_external_native_controller(
    declared_pacto_cabinet,
):
    rows = [
        device
        for device in _automatic_roster_rows()
        if not (
            device.get("interface") == "xinput_native"
            and device.get("joystick_index") == 3
        )
    ]

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "blocked"
    assert roster["code"] == "native_xinput_slot_count_mismatch"
    assert roster["observed_external_controller_count"] == 1


def test_automatic_roster_fails_closed_on_extra_external_endpoint(
    declared_pacto_cabinet,
):
    rows = _automatic_roster_rows()
    rows.append(
        _automatic_roster_pnp_node(
            "{7ab28084-e6fb-4b79-b5a7-2a12c7ff3195}",
            "PAD-C",
        )
    )

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "blocked"
    assert roster["code"] == "external_endpoint_count_mismatch"


def test_automatic_roster_fails_closed_when_exact_chuck_slot_is_not_awake(
    declared_pacto_cabinet,
):
    rows = [
        device
        for device in _automatic_roster_rows()
        if not (
            device.get("interface") == "xinput_native"
            and device.get("joystick_index") == 1
        )
    ]

    roster = device_scanner._build_automatic_controller_roster(rows)

    assert roster["status"] == "blocked"
    assert roster["code"] == "chuck_native_slot_unavailable"


def test_automatic_roster_wrapper_fails_closed_on_bracketed_topology_drift(
    monkeypatch,
):
    monkeypatch.setattr(
        device_scanner,
        "scan_devices",
        lambda: (_ for _ in ()).throw(
            RuntimeError("Windows controller topology changed during observation")
        ),
    )

    result = device_scanner.scan_devices_with_automatic_roster()

    assert result["devices"] == []
    assert result["automatic_roster"]["status"] == "blocked"
    assert result["automatic_roster"]["code"] == "controller_topology_changed"


def test_windows_pnp_fallback_recovers_8bitdo_gamepad_identity():
    devices = _pnp_entries_to_gamepad_devices(
        [
            {
                "InstanceId": r"USB\VID_2DC8&PID_3106&D6DAC2D817E4",
                "FriendlyName": "Xbox 360 Controller for Windows",
                "Class": "XnaComposite",
                "ContainerId": "8bitdo-container",
            },
            {
                "InstanceId": r"HID\VID_2DC8&PID_3106&IG_00\D&2B80BE8B&1&0000",
                "FriendlyName": "HID-compliant game controller",
                "Class": "HIDClass",
                "ContainerId": "8bitdo-container",
            },
        ]
    )

    assert len(devices) == 2
    assert len({device["controller_interface_id"] for device in devices}) == 2
    assert len({device["physical_device_id"] for device in devices}) == 1
    device = next(device for device in devices if device["xinput"] is True)
    assert device["product"] == "8BitDo Ultimate"
    assert device["manufacturer"] == "8BitDo"
    assert device["profile_id"] == "8bitdo_ultimate"
    assert device["suggested_role"] == "gamepad"
    assert device["xinput"] is True
    assert device["identity_contract"] == "controller_identity.v1"
    assert device["identity_quality"] == "port_bound"
    assert device["device_id"] == device["controller_interface_id"]
    serialized = json.dumps(device)
    assert "D6DAC2D817E4" not in serialized
    assert "2B80BE8B" not in serialized


def test_declared_cabinet_promotes_leftover_xbox360_named_xinput_as_handhelds(
    declared_pacto_cabinet,
):
    """After 2P declaration + Chuck occupancy, leftover Xbox 360 names are handhelds."""

    snapshot = {
        "leftover-xbox": _ScannedDevice(
            {
                "device_id": "leftover-xbox",
                "product": "Xbox 360 Controller for Windows",
                "manufacturer": "XInput Device",
                "interface": "xinput_native",
                "xinput": True,
                "joystick_index": 2,
                "num_buttons": 16,
                "suggested_role": "identity_ambiguous",
                "controller_domain": "identity_unresolved",
                "identity_ambiguous": True,
                "requires_identity_proof": True,
                "hidden_from_console_wizard": True,
                "selectable_by_wizard": False,
            }
        ),
        "cabinet-native-0": _automatic_roster_native_node(0),
        "cabinet-native-1": _automatic_roster_native_node(1),
    }
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    _apply_encoder_board_identity(snapshot, [_pacto_board(raw_ids)])

    leftover = snapshot["leftover-xbox"]
    assert leftover["suggested_role"] == "gamepad"
    assert leftover["controller_domain"] == "controller_wizard"
    assert leftover["selectable_by_wizard"] is True
    assert leftover.get("hidden_from_console_wizard") is False
    assert leftover.get("identity_ambiguous") is not True


def test_pactotech_topology_never_claims_generic_xinput_by_slot_order():
    snapshot = {
        "generic-xinput": {
            "device_id": "generic-xinput",
            "product": "Xbox 360 Controller for Windows",
            "manufacturer": "XInput Device",
            "interface": "xinput",
            "xinput": True,
            "joystick_index": 0,
            "num_buttons": 11,
        },
        "8bitdo": _ScannedDevice({
            "device_id": "8bitdo",
            "product": "(Ultimate Wireless Controller)",
            "manufacturer": "XInput Device",
            "interface": "xinput",
            "xinput": True,
            "joystick_index": 1,
            "num_buttons": 11,
            "num_axes": 6,
            "suggested_role": "gamepad",
        }),
    }
    snapshot["8bitdo"]._wizard_sdl_identity = {
        "sdl_guid": "03000166c82d00000b31000000007200",
        "sdl_instance_id": 8,
    }
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    boards = [_pacto_board(raw_ids)]

    _apply_encoder_board_identity(snapshot, boards)

    generic = snapshot["generic-xinput"]
    assert generic["suggested_role"] == "identity_ambiguous"
    assert generic["controller_domain"] == "identity_unresolved"
    assert generic["identity_ambiguous"] is True
    assert generic["hidden_from_console_wizard"] is True
    assert generic["selectable_by_wizard"] is False
    assert "encoder_board" not in generic
    assert snapshot["8bitdo"]["suggested_role"] == "gamepad"
    assert snapshot["8bitdo"]["selectable_by_wizard"] is True
    assert any(
        device["product"] == "PactoTech 2000T"
        and device["suggested_role"] == "arcade_encoder"
        for device in snapshot.values()
    )


def test_pactotech_topology_marks_generic_pnp_xinput_as_chuck_owned():
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    pnp_devices = _pnp_entries_to_gamepad_devices(
        [
            {
                "InstanceId": raw_id,
                "FriendlyName": "Xbox 360 Controller for Windows",
                "Class": "XnaComposite",
            }
            for raw_id in raw_ids
        ]
    )
    snapshot = {device["device_id"]: device for device in pnp_devices}
    boards = [_pacto_board(raw_ids)]

    _apply_encoder_board_identity(snapshot, boards)

    assert len(pnp_devices) == 2
    assert all(device["suggested_role"] == "arcade_encoder" for device in pnp_devices)
    assert all(device["controller_domain"] == "controller_chuck" for device in pnp_devices)
    assert all(device["selectable_by_wizard"] is False for device in pnp_devices)


def test_duplicate_vid_pid_devices_keep_distinct_order_stable_opaque_ids():
    entries = [
        {
            "InstanceId": r"USB\VID_2DC8&PID_3106\PAD-A",
            "FriendlyName": "Xbox 360 Controller for Windows",
            "Class": "XnaComposite",
        },
        {
            "InstanceId": r"USB\VID_2DC8&PID_3106\PAD-B",
            "FriendlyName": "Xbox 360 Controller for Windows",
            "Class": "XnaComposite",
        },
    ]

    first = _pnp_entries_to_gamepad_devices(entries)
    reversed_scan = _pnp_entries_to_gamepad_devices(list(reversed(entries)))

    assert len(first) == 2
    assert len({device["physical_device_id"] for device in first}) == 2
    assert {device["device_id"] for device in first} == {
        device["device_id"] for device in reversed_scan
    }
    serialized = json.dumps(first)
    assert "PAD-A" not in serialized
    assert "PAD-B" not in serialized


def test_exact_pacto_membership_does_not_exclude_separate_same_vid_pid_pad():
    pacto_raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    external_raw_id = r"USB\VID_045E&PID_028E\EXTERNAL-PAD"
    devices = _pnp_entries_to_gamepad_devices(
        [
            *[
                {
                    "InstanceId": raw_id,
                    "FriendlyName": "Xbox 360 Controller for Windows",
                    "Class": "XnaComposite",
                }
                for raw_id in pacto_raw_ids
            ],
            {
                "InstanceId": external_raw_id,
                "FriendlyName": "Xbox 360 Controller for Windows",
                "Class": "XnaComposite",
            },
        ]
    )
    snapshot = {device["device_id"]: device for device in devices}

    _apply_encoder_board_identity(snapshot, [_pacto_board(pacto_raw_ids)])

    chuck_devices = [
        device
        for device in devices
        if device.get("controller_domain") == "controller_chuck"
    ]
    wizard_devices = [
        device
        for device in devices
        if device.get("controller_domain") == "controller_wizard"
    ]
    assert len(chuck_devices) == 2
    assert all(device["selectable_by_wizard"] is False for device in chuck_devices)
    assert len(wizard_devices) == 1
    assert wizard_devices[0]["selectable_by_wizard"] is True


def test_arbitrary_vendor_gamepad_is_allowed_by_live_sdl_nonmembership_proof():
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    pad = _ScannedDevice(
        {
            "device_id": "session-pad",
            "product": "Generic USB Controller",
            "manufacturer": "Independent Vendor",
            "interface": "xinput",
            "xinput": True,
            "num_buttons": 10,
            "num_axes": 4,
            "joystick_index": 0,
            "suggested_role": "gamepad",
        }
    )
    pad._wizard_sdl_identity = {
        "sdl_guid": "03000000341200007856000000007200",
        "sdl_instance_id": 41,
    }
    snapshot = {pad["device_id"]: pad}

    _apply_encoder_board_identity(snapshot, [_pacto_board(raw_ids)])

    assert pad["suggested_role"] == "gamepad"
    assert pad["controller_domain"] == "controller_wizard"
    assert pad["selectable_by_wizard"] is True
    assert pad.get("identity_ambiguous") is not True


def test_count_name_and_vid_pid_without_exact_membership_are_not_authority():
    incomplete = {
        **_pacto_board([]),
        "parent_hub": "045e:028e:xinput_topology",
    }
    snapshot = {
        "generic": {
            "device_id": "generic",
            "product": "Xbox 360 Controller",
            "interface": "xinput",
            "xinput": True,
            "joystick_index": 0,
        }
    }

    assert has_exact_xinput_topology_proof(incomplete) is False
    _apply_encoder_board_identity(snapshot, [incomplete])

    assert snapshot["generic"].get("controller_domain") != "controller_chuck"
    assert len(snapshot) == 1


def test_topology_rejects_child_with_mismatched_vid_pid():
    raw_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_2DC8&PID_310B&IG_01\7&CABINET&0&01",
    ]

    assert has_exact_xinput_topology_proof(_pacto_board(raw_ids)) is False


def test_ancillary_topology_observation_is_never_promoted_to_exact_member():
    exact_ids = [
        r"USB\VID_045E&PID_028E&IG_00\7&CABINET&0&00",
        r"USB\VID_045E&PID_028E&IG_01\7&CABINET&0&01",
    ]
    ancillary_id = r"HID\VID_045E&PID_028E&IG_00\7&ANCILLARY"
    board = _pacto_board([*exact_ids, ancillary_id])
    device = _ScannedDevice(
        {
            "device_id": "ancillary",
            "vid": "0x045e",
            "pid": "0x028e",
            "product": "Xbox 360 Controller",
            "interface": "xinput_pnp",
            "xinput": True,
        }
    )
    device._controller_identity = {"raw_instance_ids": [ancillary_id]}
    snapshot = {device["device_id"]: device}

    assert has_exact_xinput_topology_proof(board) is True
    assert exact_xinput_topology_member_ids(board) == exact_ids
    _apply_encoder_board_identity(snapshot, [board])

    assert device["controller_domain"] == "identity_unresolved"
    assert device["selectable_by_wizard"] is False
    assert "encoder_board" not in device


def test_windows_pnp_hid_fallback_keeps_led_wiz_out_of_chuck():
    devices = _pnp_entries_to_hid_devices(
        [
            {
                "InstanceId": r"HID\VID_FAFA&PID_00F0\6&12F00D&0&0000",
                "FriendlyName": "GGG LED-Wiz",
                "Class": "HIDClass",
                "Manufacturer": "GroovyGameGear",
            }
        ]
    )

    assert len(devices) == 1
    device = devices[0]
    assert device["suggested_role"] == "led_controller"
    assert device["controller_domain"] == "led_blinky"
    assert device["hidden_from_controller_chuck"] is True


def test_windows_pnp_hid_fallback_marks_brook_as_chuck_candidate_not_ready():
    devices = _pnp_entries_to_hid_devices(
        [
            {
                "InstanceId": r"HID\VID_0C12&PID_0E30\7&12F00D&0&0000",
                "FriendlyName": "Brook Arcade Fighting Board",
                "Class": "HIDClass",
                "Manufacturer": "Brook",
            }
        ]
    )

    assert len(devices) == 1
    device = devices[0]
    assert device["suggested_role"] == "arcade_encoder"
    assert device["controller_domain"] == "controller_chuck"
    assert device["requires_operator_declaration"] is True
    assert device["ready_for_input_learn"] is False


def test_windows_pnp_hid_fallback_routes_8bitdo_to_wiz():
    devices = _pnp_entries_to_hid_devices(
        [
            {
                "InstanceId": r"HID\VID_2DC8&PID_3109\8&12F00D&0&0000",
                "FriendlyName": "USB Input Device",
                "Class": "HIDClass",
                "Manufacturer": "Windows",
                "BusReportedDeviceDesc": "8BitDo UM 2 Receiver",
                "ContainerId": "receiver-one",
            },
            {
                "InstanceId": r"HID\VID_2DC8&PID_6013\8&12F00D&0&0000",
                "FriendlyName": "HID-compliant vendor-defined device",
                "Class": "HIDClass",
                "Manufacturer": "Windows",
                "BusReportedDeviceDesc": "Ultimate 2",
                "ContainerId": "receiver-two",
            },
        ]
    )

    assert len(devices) == 2
    assert all(device["suggested_role"] == "gamepad" for device in devices)
    assert all(device["controller_domain"] == "controller_wizard" for device in devices)
    assert all(device["hidden_from_controller_chuck"] is True for device in devices)
    assert len({device["physical_device_id"] for device in devices}) == 2


def test_windows_pnp_hid_fallback_unknown_requires_declaration():
    devices = _pnp_entries_to_hid_devices(
        [
            {
                "InstanceId": r"HID\VID_3554&PID_FA09\9&12F00D&0&0000",
                "FriendlyName": "USB Input Device",
                "Class": "Keyboard",
                "Manufacturer": "Windows",
            }
        ]
    )

    assert len(devices) == 1
    device = devices[0]
    assert device["suggested_role"] == "unknown_hid"
    assert device["requires_operator_declaration"] is True


def test_presence_capture_proves_two_identical_named_controllers_sequentially():
    pacto_1 = _presence_endpoint("pacto-1", 1, 0)
    pacto_2 = _presence_endpoint("pacto-2", 2, 1)
    foreign = _foreign_presence_node()
    baseline = [pacto_1, pacto_2, foreign]
    p1 = _presence_endpoint("handheld-left", 31, 2)
    p2 = _presence_endpoint("handheld-right", 32, 3)

    started = start_controller_presence_capture(
        players=2,
        devices=baseline,
        _now=10.0,
    )
    capture_id = started["capture_id"]
    assert started["status"] == "stabilizing_baseline"
    assert started["endpoint_awake_count"] == 2
    _confirm_presence_baseline(capture_id, 1, baseline, 10.5)

    p1_verified = _complete_presence_cycle(capture_id, 1, baseline, p1, 11.0)
    assert p1_verified["status"] == "player_verified"
    assert p1_verified["next_player"] == 2
    duplicate_p1 = observe_controller_presence_capture(
        capture_id=capture_id,
        player=1,
        devices=[*baseline, p1],
        _now=14.2,
    )
    assert duplicate_p1 == p1_verified
    _confirm_presence_baseline(capture_id, 2, [*baseline, p1], 14.3)

    completed = _complete_presence_cycle(
        capture_id,
        2,
        [*baseline, p1],
        p2,
        15.0,
    )
    assert completed["status"] == "complete"
    assert completed["verified_players"] == 2

    live = {device["device_id"]: device for device in [*baseline, p1, p2]}
    _apply_controller_presence_proofs(live, _now=18.2)
    for handheld in (p1, p2):
        assert handheld["controller_domain"] == "controller_wizard"
        assert handheld["selectable_by_wizard"] is True
        assert handheld["identity_proven"] is True
        assert handheld["presence_contract"] == "controller_hotplug_presence.v1"
        assert handheld["presence_proof_method"] == "controlled_endpoint_cycle.v1"
        assert handheld.get("identity_ambiguous") is not True

    status = get_controller_presence_status(
        devices=[*baseline, p1, p2],
        _now=18.3,
    )
    assert status["endpoint_awake_count"] == 4
    assert status["identity_proven_count"] == 2
    assert [proof["player"] for proof in status["proofs"]] == [1, 2]

    public_json = json.dumps({"started": started, "completed": completed, "status": status})
    assert "PRIVATE-PACTO" not in public_json
    assert "PRIVATE-handheld-left" not in public_json
    assert "PRIVATE-handheld-right" not in public_json
    assert "sdl_guid" not in public_json
    assert "sdl_instance_id" not in public_json


def test_production_windows_status_never_reports_stale_sdl_as_awake(monkeypatch):
    stale_sdl = _presence_endpoint("stale-sdl", 91, 0)
    monkeypatch.setattr(device_scanner, "scan_devices", lambda: [stale_sdl])
    monkeypatch.setattr(device_scanner.platform, "system", lambda: "Windows")

    status = get_controller_presence_status(_now=20.0)

    assert status["endpoint_awake_count"] == 0


def test_presence_capture_waits_when_no_new_endpoint_is_awake():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    started = start_controller_presence_capture(devices=baseline, _now=20.0)
    _confirm_presence_baseline(started["capture_id"], 1, list(reversed(baseline)), 20.5)

    waiting = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=list(reversed(baseline)),
        _now=21.0,
    )

    assert waiting["status"] == "waiting"
    assert waiting["endpoint_awake_count"] == 2


def test_presence_capture_accepts_p1_woken_before_baseline_confirmation():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 2)
    started = start_controller_presence_capture(devices=baseline, _now=25.0)

    detected = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, p1],
        _now=25.1,
    )

    assert detected["status"] == "candidate_detected"
    powered_off = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=baseline,
        _now=26.1,
    )
    assert powered_off["status"] == "candidate_off_verified"


def test_presence_capture_scan_failure_clears_active_capture_for_restart(monkeypatch):
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _foreign_presence_node(),
    ]
    started = start_controller_presence_capture(devices=baseline, _now=27.0)
    monkeypatch.setattr(
        device_scanner,
        "scan_devices",
        lambda: (_ for _ in ()).throw(RuntimeError("scanner unavailable")),
    )

    blocked = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        _now=27.1,
    )

    assert blocked["status"] == "blocked"
    assert blocked["code"] == "device_scan_failed"
    status = get_controller_presence_status(devices=baseline, _now=27.2)
    assert status["active_capture"] is None
    restarted = start_controller_presence_capture(devices=baseline, _now=27.3)
    assert restarted["status"] == "stabilizing_baseline"


def test_presence_capture_rejects_multiple_simultaneous_additions():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    started = start_controller_presence_capture(devices=baseline, _now=30.0)
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 30.5)
    p1 = _presence_endpoint("handheld-left", 31, 2)
    p2 = _presence_endpoint("handheld-right", 32, 3)

    blocked = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, p1, p2],
        _now=31.0,
    )

    assert blocked["status"] == "blocked"
    assert blocked["code"] == "ambiguous_endpoint_delta"
    assert get_controller_presence_status(
        devices=[*baseline, p1, p2], _now=31.1
    )["identity_proven_count"] == 0


def test_presence_capture_rejects_foreign_topology_drift():
    pacto_1 = _presence_endpoint("pacto-1", 1, 0)
    pacto_2 = _presence_endpoint("pacto-2", 2, 1)
    baseline = [pacto_1, pacto_2, _foreign_presence_node("PACTO-A")]
    started = start_controller_presence_capture(devices=baseline, _now=40.0)
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 40.5)
    p1 = _presence_endpoint("handheld-left", 31, 2)

    blocked = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[pacto_1, pacto_2, _foreign_presence_node("PACTO-B"), p1],
        _now=41.0,
    )

    assert blocked["status"] == "blocked"
    assert blocked["code"] == "foreign_topology_changed"


def test_presence_capture_rejects_existing_endpoint_disappearance():
    pacto_1 = _presence_endpoint("pacto-1", 1, 0)
    pacto_2 = _presence_endpoint("pacto-2", 2, 1)
    foreign = _foreign_presence_node()
    started = start_controller_presence_capture(
        devices=[pacto_1, pacto_2, foreign],
        _now=50.0,
    )
    _confirm_presence_baseline(
        started["capture_id"], 1, [pacto_1, pacto_2, foreign], 50.5
    )
    p1 = _presence_endpoint("handheld-left", 31, 2)

    blocked = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[pacto_1, foreign, p1],
        _now=51.0,
    )

    assert blocked["status"] == "blocked"
    assert blocked["code"] == "baseline_endpoint_changed"


def test_presence_proof_revokes_when_proven_endpoint_disappears():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 2)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=60.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 60.5)
    completed = _complete_presence_cycle(
        started["capture_id"], 1, baseline, p1, 61.0
    )
    assert completed["status"] == "complete"

    without_p1 = {device["device_id"]: device for device in baseline}
    _apply_controller_presence_proofs(without_p1, _now=64.2)
    returned = {device["device_id"]: device for device in [*baseline, p1]}
    _apply_controller_presence_proofs(returned, _now=64.3)

    assert p1.get("identity_proven") is not True
    assert get_controller_presence_status(
        devices=[*baseline, p1], _now=64.4
    )["identity_proven_count"] == 0


def test_presence_capture_expires_fail_closed_without_serializing_private_evidence():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node("EXPIRY-SENTINEL"),
    ]
    started = start_controller_presence_capture(devices=baseline, _now=70.0)

    expired = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=baseline,
        _now=70.0 + 601.0,
    )

    assert expired["status"] == "blocked"
    assert expired["code"] == "capture_not_found"
    assert "PRIVATE-EXPIRY-SENTINEL" not in json.dumps(expired)


def test_presence_proof_reports_nonnegative_expiry_and_expires_fail_closed():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 1)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=72.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 72.5)
    completed = _complete_presence_cycle(
        started["capture_id"], 1, baseline, p1, 73.0
    )
    assert completed["status"] == "complete"

    current = get_controller_presence_status(
        devices=[*baseline, p1],
        _now=76.2,
    )
    assert current["identity_proven_count"] == 1
    assert current["proofs"] == [
        {
            "player": 1,
            "device_id": p1["device_id"],
            "identity_proven": True,
            "expires_in_seconds": 1799,
        }
    ]
    assert p1["presence_proof_expires_in_seconds"] >= 0

    expired = get_controller_presence_status(
        devices=[*baseline, p1],
        _now=1877.0,
    )
    assert expired["identity_proven_count"] == 0
    assert expired["proofs"] == []


def test_presence_proof_overlay_does_not_change_hardware_topology_continuity():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 1)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=1880.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 1880.5)
    completed = _complete_presence_cycle(
        started["capture_id"], 1, baseline, p1, 1881.0
    )
    assert completed["status"] == "complete"
    devices = [*baseline, p1]
    before = device_scanner._controller_presence_snapshot(devices)

    _apply_controller_presence_proofs(
        {device["device_id"]: device for device in devices},
        _now=1884.0,
    )
    after = device_scanner._controller_presence_snapshot(devices)
    first_status = get_controller_presence_status(devices=devices, _now=1884.1)
    second_status = get_controller_presence_status(devices=devices, _now=1884.2)

    assert after["topology_digest"] == before["topology_digest"]
    assert after["endpoints"][p1["device_id"]]["private_identity_digest"] == (
        before["endpoints"][p1["device_id"]]["private_identity_digest"]
    )
    assert first_status["topology_generation"] == second_status["topology_generation"]
    assert first_status["identity_proven_count"] == second_status["identity_proven_count"] == 1
    assert [proof["player"] for proof in second_status["proofs"]] == [1]


def test_presence_reset_clears_active_capture_but_preserves_topology_authority():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _foreign_presence_node(),
    ]
    started = start_controller_presence_capture(devices=baseline, _now=1900.0)
    authority_before = (
        device_scanner._controller_presence_topology_digest,
        device_scanner._controller_presence_topology_generation,
        device_scanner._controller_presence_last_observed_at,
    )

    reset = reset_controller_presence_capture()

    assert reset["status"] == "reset"
    assert reset["cleared_active_capture"] is True
    assert reset["cleared_proof_count"] == 0
    assert reset["identity_proven_count"] == 0
    assert reset["proofs"] == []
    assert reset["active_capture"] is None
    assert (
        device_scanner._controller_presence_topology_digest,
        device_scanner._controller_presence_topology_generation,
        device_scanner._controller_presence_last_observed_at,
    ) == authority_before

    rejected = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=baseline,
        _now=1900.5,
    )
    assert rejected["code"] == "capture_not_found"


def test_presence_reset_clears_completed_proofs():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 1)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=1910.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 1910.5)
    completed = _complete_presence_cycle(
        started["capture_id"], 1, baseline, p1, 1911.0
    )
    assert completed["status"] == "complete"

    reset = reset_controller_presence_capture()

    assert reset["cleared_active_capture"] is False
    assert reset["cleared_proof_count"] == 1
    assert get_controller_presence_status(
        devices=[*baseline, p1],
        _now=1914.2,
    )["identity_proven_count"] == 0


def test_presence_reset_is_idempotent():
    first = reset_controller_presence_capture()
    second = reset_controller_presence_capture()

    assert first == second
    assert second["status"] == "reset"
    assert second["cleared_active_capture"] is False
    assert second["cleared_proof_count"] == 0


def test_presence_reset_response_redacts_capture_and_proof_evidence():
    baseline = [
        _presence_endpoint("pacto-private", 1, 0),
        _foreign_presence_node("FOREIGN-RESET-SENTINEL"),
    ]
    p1 = _presence_endpoint("HANDHELD-RESET-SENTINEL", 31, 1)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=1920.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 1920.5)
    completed = _complete_presence_cycle(
        started["capture_id"], 1, baseline, p1, 1921.0
    )
    assert completed["status"] == "complete"

    public_json = json.dumps(reset_controller_presence_capture())

    assert "PRIVATE-" not in public_json
    assert "SENTINEL" not in public_json
    assert started["capture_id"] not in public_json
    assert "stable_signature" not in public_json
    assert "private_identity_digest" not in public_json
    assert "proof_digest" not in public_json


def test_presence_capture_never_promotes_candidate_before_exact_off_on_cycle():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _foreign_presence_node(),
    ]
    late_pacto_endpoint = _presence_endpoint("pacto-late", 2, 1)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=80.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 80.5)

    detected = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, late_pacto_endpoint],
        _now=81.0,
    )
    still_present = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, late_pacto_endpoint],
        _now=90.0,
    )

    assert detected["status"] == "candidate_detected"
    assert still_present["status"] == "waiting_for_power_off"
    assert get_controller_presence_status(
        devices=[*baseline, late_pacto_endpoint], _now=90.1
    )["identity_proven_count"] == 0


def test_presence_cycle_rejects_identical_controller_with_new_private_identity():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    first_session = _presence_endpoint("handheld-left-first", 31, 2)
    returned_session = _presence_endpoint("handheld-left-returned", 131, 2)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=95.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 95.5)
    detected = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, first_session],
        _now=96.0,
    )
    powered_off = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=baseline,
        _now=97.0,
    )
    powered_on = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, returned_session],
        _now=98.0,
    )

    assert detected["status"] == "candidate_detected"
    assert powered_off["status"] == "candidate_off_verified"
    assert powered_on["status"] == "blocked"
    assert powered_on["code"] == "candidate_endpoint_changed"
    assert powered_on["restart_required"] is True
    assert get_controller_presence_status(
        devices=[*baseline, returned_session], _now=99.1
    )["identity_proven_count"] == 0


@pytest.mark.parametrize("attached", [None, False])
def test_presence_requires_affirmative_native_attachment(attached):
    device = _presence_endpoint("handheld", 41, 2)
    if attached is None:
        device._wizard_sdl_identity.pop("sdl_attached")
    else:
        device._wizard_sdl_identity["sdl_attached"] = attached

    snapshot = device_scanner._controller_presence_snapshot([device])

    assert snapshot["endpoints"] == {}


def test_presence_capture_rejects_third_party_or_operator_owned_candidate():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    for offset, candidate in enumerate(
        (
            _presence_endpoint("third-party", 41, 2, domain="third_party_owner"),
            _presence_endpoint("operator-row", 42, 2, domain=""),
        )
    ):
        _reset_controller_presence_state_for_tests()
        if offset:
            candidate["requires_operator_declaration"] = True
        started = start_controller_presence_capture(
            players=1,
            devices=baseline,
            _now=100.0 + offset * 10,
        )
        _confirm_presence_baseline(
            started["capture_id"],
            1,
            baseline,
            100.5 + offset * 10,
        )
        blocked = observe_controller_presence_capture(
            capture_id=started["capture_id"],
            player=1,
            devices=[*baseline, candidate],
            _now=101.0 + offset * 10,
        )
        assert blocked["status"] == "blocked"
        assert blocked["code"] == "foreign_endpoint_selected"


def test_presence_capture_rejects_observed_a_to_b_to_a_topology_replay():
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 2)
    transient = _presence_endpoint("transient", 51, 3)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=120.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 120.5)
    detected = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, p1],
        _now=121.0,
    )
    assert detected["status"] == "candidate_detected"

    get_controller_presence_status(
        devices=[*baseline, p1, transient],
        _now=121.2,
    )
    get_controller_presence_status(
        devices=[*baseline, p1],
        _now=121.3,
    )
    blocked = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, p1],
        _now=121.4,
    )

    assert blocked["status"] == "blocked"
    assert blocked["code"] == "candidate_endpoint_changed"


def test_presence_capture_rejects_generation_race_before_state_lock(monkeypatch):
    baseline = [
        _presence_endpoint("pacto-1", 1, 0),
        _presence_endpoint("pacto-2", 2, 1),
        _foreign_presence_node(),
    ]
    p1 = _presence_endpoint("handheld-left", 31, 2)
    started = start_controller_presence_capture(
        players=1,
        devices=baseline,
        _now=130.0,
    )
    _confirm_presence_baseline(started["capture_id"], 1, baseline, 130.5)
    original_observer = device_scanner._observe_controller_presence_topology

    def observe_with_interleaved_generation(snapshot):
        generation = original_observer(snapshot)
        with device_scanner._controller_presence_lock:
            device_scanner._controller_presence_topology_generation += 1
        return generation

    monkeypatch.setattr(
        device_scanner,
        "_observe_controller_presence_topology",
        observe_with_interleaved_generation,
    )
    blocked = observe_controller_presence_capture(
        capture_id=started["capture_id"],
        player=1,
        devices=[*baseline, p1],
        _now=131.0,
    )

    assert blocked["status"] == "blocked"
    assert blocked["code"] == "unexpected_topology_generation"
    assert get_controller_presence_status(
        devices=[*baseline, p1], _now=131.1
    )["identity_proven_count"] == 0


def test_presence_status_excludes_foreign_physical_alias_from_transport_count():
    foreign = _ScannedDevice(
        {
            "vid": "0x045e",
            "pid": "0x028e",
            "product": "Pacto exact interface",
            "interface": "xinput_pnp",
            "controller_domain": "controller_chuck",
            "suggested_role": "arcade_encoder",
            "selectable_by_wizard": False,
        }
    )
    _attach_controller_identity(
        foreign,
        physical_basis="container:pacto",
        interface_basis="pacto-exact",
        quality="port_bound",
        private_evidence={"raw_instance_ids": ["PRIVATE-PACTO-EXACT"]},
    )
    pacto_shadow = _ScannedDevice(
        {
            "vid": "0x045e",
            "pid": "0x028e",
            "product": "Xbox 360 Controller",
            "interface": "windows_pnp_hid",
            "suggested_role": "gamepad",
        }
    )
    _attach_controller_identity(
        pacto_shadow,
        physical_basis="container:pacto",
        interface_basis="pacto-shadow",
        quality="port_bound",
        private_evidence={"raw_instance_ids": ["PRIVATE-PACTO-SHADOW"]},
    )
    external = _ScannedDevice(
        {
            "vid": "0x045e",
            "pid": "0x028e",
            "product": "External controller transport",
            "interface": "windows_pnp_hid",
            "suggested_role": "gamepad",
            "controller_domain": "controller_wizard",
        }
    )
    _attach_controller_identity(
        external,
        physical_basis="container:external",
        interface_basis="external-transport",
        quality="port_bound",
        private_evidence={"raw_instance_ids": ["PRIVATE-EXTERNAL"]},
    )

    status = get_controller_presence_status(
        devices=[foreign, pacto_shadow, external],
        _now=140.0,
    )

    assert status["physical_transport_present"] is True
    assert status["candidate_transport_present_count"] == 1
