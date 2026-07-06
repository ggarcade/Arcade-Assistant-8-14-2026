from backend.services.device_scanner import (
    _apply_encoder_board_identity,
    _pnp_entries_to_gamepad_devices,
    _pnp_entries_to_hid_devices,
)


def test_windows_pnp_fallback_recovers_8bitdo_gamepad_identity():
    devices = _pnp_entries_to_gamepad_devices(
        [
            {
                "InstanceId": r"USB\VID_2DC8&PID_3106&D6DAC2D817E4",
                "FriendlyName": "Xbox 360 Controller for Windows",
                "Class": "XnaComposite",
            },
            {
                "InstanceId": r"HID\VID_2DC8&PID_3106&IG_00\D&2B80BE8B&1&0000",
                "FriendlyName": "HID-compliant game controller",
                "Class": "HIDClass",
            },
        ]
    )

    assert len(devices) == 1
    device = devices[0]
    assert device["product"] == "8BitDo Ultimate"
    assert device["manufacturer"] == "8BitDo"
    assert device["profile_id"] == "8bitdo_ultimate"
    assert device["suggested_role"] == "gamepad"
    assert device["xinput"] is True


def test_pactotech_topology_marks_generic_xinput_as_chuck_owned():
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
        "8bitdo": {
            "device_id": "8bitdo",
            "product": "(Ultimate Wireless Controller)",
            "manufacturer": "XInput Device",
            "interface": "xinput",
            "xinput": True,
            "joystick_index": 1,
            "num_buttons": 11,
            "suggested_role": "gamepad",
        },
    }
    boards = [
        {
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
            "confidence": 0.98,
            "detection_source": "windows_pnp_xinput_topology",
            "parent_hub": "045e:028e:test",
        }
    ]

    _apply_encoder_board_identity(snapshot, boards)

    generic = snapshot["generic-xinput"]
    assert generic["suggested_role"] == "arcade_encoder"
    assert generic["controller_domain"] == "controller_chuck"
    assert generic["hidden_from_console_wizard"] is True
    assert generic["encoder_board"]["registry_id"] == "pactotech_2000t"
    assert snapshot["8bitdo"]["suggested_role"] == "gamepad"
    assert any(
        device["product"] == "PactoTech 2000T"
        and device["suggested_role"] == "arcade_encoder"
        for device in snapshot.values()
    )


def test_pactotech_topology_marks_generic_pnp_xinput_as_chuck_owned():
    pnp_device = _pnp_entries_to_gamepad_devices(
        [
            {
                "InstanceId": r"USB\VID_045E&PID_028E\05DAFF353246363043258234",
                "FriendlyName": "Xbox 360 Controller for Windows",
                "Class": "XnaComposite",
            }
        ]
    )[0]
    snapshot = {pnp_device["device_id"]: pnp_device}
    boards = [
        {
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
            "confidence": 0.98,
            "detection_source": "windows_pnp_xinput_topology",
            "parent_hub": "045e:028e:test",
        }
    ]

    _apply_encoder_board_identity(snapshot, boards)

    device = snapshot[pnp_device["device_id"]]
    assert device["suggested_role"] == "arcade_encoder"
    assert device["controller_domain"] == "controller_chuck"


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
                "FriendlyName": "8BitDo Ultimate Wireless Controller",
                "Class": "HIDClass",
                "Manufacturer": "8BitDo",
            }
        ]
    )

    assert len(devices) == 1
    device = devices[0]
    assert device["suggested_role"] == "gamepad"
    assert device["controller_domain"] == "controller_wizard"
    assert device["hidden_from_controller_chuck"] is True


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
