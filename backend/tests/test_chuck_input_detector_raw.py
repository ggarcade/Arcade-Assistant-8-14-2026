import json
import threading

from backend.routers.chuck_hardware import _register_input_event_handler
from backend.services.chuck.input_detector import InputDetectionService, detect_input_mode
from backend.services.controller_shared import serialize_input_event
from backend.routers.controller import validate_mapping_structure
from backend.services.mame_config_generator import _convert_captured_to_mame_joycode


EXPECTED_PACTO_2000T = {
    "board_type": "Pacto_2000T",
    "logical_name": "PactoTech 2000T",
    "logical_vid": "0x045e",
    "logical_pid": "0x028e",
    "interfaces": ["IG_00", "IG_01"],
    "expected_joystick_indices": [0, 1],
    "detection_source": "windows_pnp_xinput_topology",
}

EXPECTED_BROOK_UFB = {
    "logical_name": "Brook Universal Fighting Board",
    "logical_vid": "0x0c12",
    "logical_pid": "0x0ef8",
    "authority_status": "cabinet_authoritative",
    "cabinet_authoritative": "true",
    "selected_authority": {
        "board_class": "fight_stick_encoder",
        "evidence": {"usb_personality": "xinput_pnp"},
    },
}


def test_xinput_learn_event_preserves_raw_button_evidence(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service.set_learn_mode(True)

    event = service.on_input_detected("BTN_99_JS1")
    payload = serialize_input_event(event)

    assert payload["pin"] == 0
    assert payload["keycode"] == "BTN_99_JS1"
    assert payload["input_mode"] == "xinput"
    assert payload["device_id"] == 2
    assert payload["raw_input"] == {
        "keycode": "BTN_99_JS1",
        "input_mode": "xinput",
        "type": "button",
        "backend": "pygame",
        "button": 99,
        "joystick_index": 1,
        "device_id": 2,
    }
    assert payload["button"] == 99
    assert payload["joystick_index"] == 1


def test_xinput_learn_event_preserves_axis_and_dpad_evidence(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service.set_learn_mode(True)

    axis_event = serialize_input_event(service.on_input_detected("AXIS_0-_JS0"))
    dpad_event = serialize_input_event(service.on_input_detected("DPAD_UP_JS0"))

    assert axis_event["raw_input"]["type"] == "axis"
    assert axis_event["raw_input"]["backend"] == "pygame"
    assert axis_event["axis"] == 0
    assert axis_event["axis_direction"] == "negative"
    assert dpad_event["raw_input"]["type"] == "dpad"
    assert dpad_event["raw_input"]["backend"] == "pygame"
    assert dpad_event["dpad"] == "up"


def test_js_keycodes_are_classified_as_xinput():
    assert detect_input_mode("BTN_0_JS0") == "xinput"
    assert detect_input_mode("AXIS_0+_JS0") == "xinput"
    assert detect_input_mode("DPAD_LEFT_JS0") == "xinput"
    assert detect_input_mode("XINPUT_0_A") == "xinput"
    assert detect_input_mode("WINMM_0_BTN_0") == "xinput"


def test_windows_native_xinput_event_preserves_source_guard_shape(tmp_path, monkeypatch):
    service = InputDetectionService("pacto_2000t", tmp_path)
    service.set_learn_mode(True)
    service.set_expected_learn_source(EXPECTED_PACTO_2000T)

    monkeypatch.setattr(
        service,
        "_device_identity_from_raw_input",
        lambda raw: {
            "input_mode": "xinput",
            "device_id": 1,
            "joystick_index": 0,
            "name": "Xbox 360 Controller",
        },
    )

    payload = serialize_input_event(service.on_input_detected("XINPUT_0_A"))

    assert payload["input_mode"] == "xinput"
    assert payload["source_matches_cabinet"] is True
    assert payload["raw_input"]["type"] == "xinput"
    assert payload["raw_input"]["backend"] == "xinput"
    assert payload["raw_input"]["xinput_index"] == 0
    assert payload["raw_input"]["joystick_index"] == 0
    assert payload["raw_input"]["device_id"] == 1
    assert payload["raw_input"]["xinput_control"] == "A"
    assert payload["raw_input"]["button"] == "A"
    assert payload["raw_input"]["xinput_button_bit"] == 4096


def test_pactotech_expected_source_accepts_matching_xinput_event(tmp_path, monkeypatch):
    service = InputDetectionService("pacto_2000t", tmp_path)
    service.set_learn_mode(True)
    service.set_expected_learn_source(EXPECTED_PACTO_2000T)

    monkeypatch.setattr(
        service,
        "_device_identity_from_raw_input",
        lambda raw: {
            "input_mode": "xinput",
            "device_id": 1,
            "joystick_index": 0,
            "name": "Xbox 360 Controller for Windows",
            "vid": "0x045e",
            "pid": "0x028e",
            "vid_pid": "045e:028e",
        },
    )

    payload = serialize_input_event(service.on_input_detected("BTN_99_JS0"))

    assert payload["source_matches_cabinet"] is True
    assert payload["source_warning"] is None
    assert payload["expected_source"]["logical_name"] == "PactoTech 2000T"


def test_different_controller_source_is_flagged_as_mismatch(tmp_path, monkeypatch):
    service = InputDetectionService("pacto_2000t", tmp_path)
    service.set_learn_mode(True)
    service.set_expected_learn_source(EXPECTED_PACTO_2000T)

    monkeypatch.setattr(
        service,
        "_device_identity_from_raw_input",
        lambda raw: {
            "input_mode": "xinput",
            "device_id": 3,
            "joystick_index": 2,
            "name": "8BitDo Arcade Stick",
            "vid": "0x2dc8",
            "pid": "0x3109",
            "vid_pid": "2dc8:3109",
        },
    )

    payload = serialize_input_event(service.on_input_detected("BTN_99_JS2"))

    assert payload["source_matches_cabinet"] is False
    assert payload["source_warning"] == "Captured input came from 8BitDo Arcade Stick, not PactoTech 2000T."
    assert payload["device_identity"]["vid_pid"] == "2dc8:3109"


def test_brook_xinput_expected_source_rejects_keyboard_capture(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service.set_learn_mode(True)
    service.set_expected_learn_source(EXPECTED_BROOK_UFB)

    payload = serialize_input_event(service.on_input_detected("KEY_CMD"))

    assert payload["input_mode"] == "keyboard"
    assert payload["source_matches_cabinet"] is False
    assert "Brook Universal Fighting Board" in payload["source_warning"]


def test_winmm_learn_event_preserves_raw_joystick_evidence(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service.set_learn_mode(True)

    button = serialize_input_event(service.on_input_detected("WINMM_0_BTN_0"))
    dpad = serialize_input_event(service.on_input_detected("WINMM_0_POV_UP"))
    axis = serialize_input_event(service.on_input_detected("WINMM_0_Y_NEGATIVE"))

    assert button["input_mode"] == "xinput"
    assert button["raw_input"]["backend"] == "winmm"
    assert button["raw_input"]["button"] == 0
    assert button["raw_input"]["winmm_device_index"] == 0
    assert dpad["raw_input"]["type"] == "dpad"
    assert dpad["dpad"] == "up"
    assert axis["raw_input"]["type"] == "axis"
    assert axis["axis"] == 1
    assert axis["axis_direction"] == "negative"


def test_winmm_captures_convert_to_mame_joycodes():
    assert _convert_captured_to_mame_joycode("WINMM_0_BTN_0", "p1.button1") == "JOYCODE_1_BUTTON1"
    assert _convert_captured_to_mame_joycode("WINMM_0_POV_UP", "p1.up") == "JOYCODE_1_HAT1UP"
    assert _convert_captured_to_mame_joycode("WINMM_0_Y_NEGATIVE", "p1.up") == "JOYCODE_1_YAXIS_UP_SWITCH"
    assert _convert_captured_to_mame_joycode("WINMM_0_BTN_6", "p1.coin") == "JOYCODE_1_SELECT"


def test_chuck_router_handler_persists_teach_events(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service.set_learn_mode(True)
    _register_input_event_handler(service)

    service.on_input_detected("BTN_0_JS0")

    log_path = tmp_path / "state" / "controller" / "teach_events.jsonl"
    assert log_path.exists()
    payload = json.loads(log_path.read_text(encoding="utf-8").splitlines()[0])
    assert payload["keycode"] == "BTN_0_JS0"
    assert payload["raw_input"]["type"] == "button"


def test_mismatched_source_is_not_valid_cabinet_truth():
    mapping = {
        "version": "1.0",
        "board": {"vid": "0x045e", "pid": "0x028e", "name": "PactoTech 2000T"},
        "mappings": {
            "p1.button1": {
                "pin": 0,
                "type": "button",
                "label": "P1 Button 1",
                "raw_input": {"keycode": "BTN_99_JS2", "type": "button", "button": 99},
                "source_matches_cabinet": False,
                "source_warning": "Captured input came from 8BitDo Arcade Stick, not PactoTech 2000T.",
                "learned": True,
            }
        },
    }

    validation = validate_mapping_structure(mapping)

    assert validation.valid is False
    assert any("Source mismatch for p1.button1" in error for error in validation.errors)


def test_input_diagnostics_snapshot_is_read_only(tmp_path):
    service = InputDetectionService("generic", tmp_path)

    before_learn = service._learn_mode
    before_source = service._expected_learn_source
    diagnostics = service.diagnostics_snapshot()

    assert diagnostics["listener_active"] is False
    assert diagnostics["learn_mode"] is False
    assert "joystick_count" in diagnostics
    assert "pygame_available" in diagnostics
    assert service._learn_mode is before_learn
    assert service._expected_learn_source is before_source


def test_current_active_input_codes_ignore_idle_trigger_and_unused_winmm_axis(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service._last_axis_states_sample = {
        0: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    }
    service._winmm_last_devices = [
        {
            "index": 0,
            "connected": True,
            "num_axes": 5,
            "buttons_bitmask": 0,
            "pov": 65535,
            "axis_ranges": {
                "x": [0, 65535],
                "y": [0, 65535],
                "z": [0, 65535],
                "r": [0, 65535],
                "u": [0, 65535],
                "v": [0, 65535],
            },
            "axes": {
                "x": 32767,
                "y": 32767,
                "z": 32767,
                "r": 32767,
                "u": 32767,
                "v": 0,
            },
        }
    ]

    assert service.current_active_input_codes() == []


def test_current_active_input_codes_report_held_button_and_hat(tmp_path):
    service = InputDetectionService("generic", tmp_path)
    service._last_button_states_sample = {0: [False, True]}
    service._last_hat_states_sample = {0: [(0, 1)]}

    assert service.current_active_input_codes() == [
        "BTN_1_JS0",
        "DPAD_UP_JS0",
    ]


class _FakeJoystick:
    def __init__(self, index=0, name="Fake XInput Pad"):
        self.index = index
        self.name = name
        self.initialized = False

    def init(self):
        self.initialized = True

    def get_init(self):
        return self.initialized

    def get_name(self):
        return self.name

    def get_numbuttons(self):
        if not self.initialized:
            raise RuntimeError("Joystick not initialized")
        return 2

    def get_numaxes(self):
        if not self.initialized:
            raise RuntimeError("Joystick not initialized")
        return 2

    def get_numhats(self):
        if not self.initialized:
            raise RuntimeError("Joystick not initialized")
        return 1

    def get_button(self, _index):
        if not self.initialized:
            raise RuntimeError("Joystick not initialized")
        return False

    def get_axis(self, _index):
        if not self.initialized:
            raise RuntimeError("Joystick not initialized")
        return 0.0

    def get_hat(self, _index):
        if not self.initialized:
            raise RuntimeError("Joystick not initialized")
        return (0, 0)


class _FakeJoystickModule:
    def __init__(self):
        self.initialized = True
        self.init_calls = 0
        self.quit_calls = 0

    def get_init(self):
        return self.initialized

    def init(self):
        self.initialized = True
        self.init_calls += 1

    def quit(self):
        self.quit_calls += 1
        self.initialized = False

    def get_count(self):
        return 1

    def Joystick(self, index):
        return _FakeJoystick(index)


class _FakePygameEvent:
    def pump(self):
        return None

    def peek(self, _event_type):
        return False


class _FakePygame:
    JOYAXISMOTION = 1
    JOYBALLMOTION = 2
    JOYBUTTONDOWN = 3
    JOYBUTTONUP = 4
    JOYHATMOTION = 5
    JOYDEVICEADDED = 6
    JOYDEVICEREMOVED = 7

    def __init__(self):
        self.initialized = True
        self.joystick = _FakeJoystickModule()
        self.event = _FakePygameEvent()

    def get_init(self):
        return self.initialized

    def init(self):
        self.initialized = True


def test_device_scanner_xinput_enumeration_does_not_reset_live_pygame_handles(monkeypatch):
    import backend.services.device_scanner as device_scanner

    fake_pygame = _FakePygame()
    monkeypatch.setattr(device_scanner, "pygame", fake_pygame)

    devices = device_scanner._xinput_enumeration()

    assert fake_pygame.joystick.quit_calls == 0
    assert devices[0]["product"] == "Fake XInput Pad"


def test_scanner_and_chuck_run_on_the_same_sdl_owner_thread(monkeypatch):
    import backend.services.device_scanner as device_scanner
    import backend.services.chuck.input_detector as input_detector

    scanner_entered = threading.Event()
    release_scanner = threading.Event()
    listener_entered = threading.Event()
    callback_threads = []
    caller_threads = []

    def blocked_scan():
        callback_threads.append(threading.get_ident())
        scanner_entered.set()
        assert release_scanner.wait(timeout=2.0)
        return []

    monkeypatch.setattr(device_scanner, "_xinput_enumeration_unlocked", blocked_scan)
    scanner_thread = threading.Thread(target=device_scanner._xinput_enumeration)

    def listener_transaction():
        caller_threads.append(threading.get_ident())

        def listener_callback():
            callback_threads.append(threading.get_ident())
            listener_entered.set()

        input_detector.run_on_sdl_thread(listener_callback)

    listener_thread = threading.Thread(target=listener_transaction)
    scanner_thread.start()
    assert scanner_entered.wait(timeout=1.0)
    listener_thread.start()
    assert listener_entered.wait(timeout=0.05) is False
    release_scanner.set()
    scanner_thread.join(timeout=1.0)
    listener_thread.join(timeout=1.0)

    assert scanner_thread.is_alive() is False
    assert listener_thread.is_alive() is False
    assert listener_entered.is_set() is True
    assert len(set(callback_threads)) == 1
    assert callback_threads[0] not in caller_threads


def test_gamepad_listener_recovers_after_pygame_handle_invalidation(tmp_path, monkeypatch):
    import backend.services.chuck.input_detector as input_detector

    fake_pygame = _FakePygame()
    monkeypatch.setattr(input_detector, "pygame", fake_pygame)
    service = input_detector.InputDetectionService("generic", tmp_path)

    recovered = service._recover_pygame_joysticks_after_error(
        RuntimeError("Joystick not initialized")
    )

    assert recovered is not None
    joysticks, prev_buttons, prev_axes, prev_hats = recovered
    assert len(joysticks) == 1
    assert prev_buttons == {0: [False, False]}
    assert prev_axes == {0: [0.0, 0.0]}
    assert prev_hats == {0: [(0, 0)]}
    assert service._capture_loop_error is None
