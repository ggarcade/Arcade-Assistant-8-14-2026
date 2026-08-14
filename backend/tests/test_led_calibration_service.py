import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.services.blinky_service import BlinkyProcessManager, BlinkyService
from backend.services.led_blinky_translator import LEDBlinkyTranslator
from backend.services.led_calibration_proof import LEDCalibrationProofService
from backend.services.led_native_integration import LEDNativeIntegrationService
from backend.services.led_calibration_service import (
    LEDMappingEntry,
    CalibrationSession,
    LEDCalibrationService,
)


@pytest.fixture(autouse=True)
def reset_calibration_state():
    LEDCalibrationService._session = CalibrationSession()
    LEDCalibrationService._blink_task = None
    yield
    LEDCalibrationService._session = CalibrationSession()
    LEDCalibrationService._blink_task = None


def test_pulse_loop_waits_for_checked_off_before_repeating(monkeypatch):
    writes = []

    async def set_port(port, intensity=48, controller_id=None):
        writes.append((controller_id, port, intensity))
        if intensity == 0:
            LEDCalibrationService._session.is_active = False
        return {"success": True, "message": "ok"}

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(BlinkyService, "set_port", staticmethod(set_port))
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=33,
        total_ports=64,
        device_ids=["ledwiz_0", "ledwiz_1"],
    )

    asyncio.run(LEDCalibrationService._blink_loop(33))

    assert writes == [(2, 1, 48), (2, 1, 0)]
    assert LEDCalibrationService.get_status().error == ""


@pytest.mark.parametrize("busy_count", [1, 2])
def test_pulse_loop_retries_transient_mutation_contention(busy_count, monkeypatch):
    writes = []

    async def set_port(port, intensity=48, controller_id=None):
        writes.append((controller_id, port, intensity))
        if len(writes) <= busy_count:
            return {
                "success": False,
                "message": "Another LEDBlinky command or configuration mutation is active",
            }
        if intensity == 0:
            LEDCalibrationService._session.is_active = False
        return {"success": True, "message": "ok"}

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(BlinkyService, "set_port", staticmethod(set_port))
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=1,
        total_ports=1,
        device_ids=["ledwiz_0"],
    )

    asyncio.run(LEDCalibrationService._blink_loop(1))

    assert writes == ([(1, 1, 48)] * (busy_count + 1)) + [(1, 1, 0)]
    assert LEDCalibrationService.get_status().error == ""


def test_pulse_loop_persistent_mutation_contention_fails_closed(monkeypatch):
    writes = []
    clear_calls = []

    async def set_port(port, intensity=48, controller_id=None):
        writes.append((controller_id, port, intensity))
        return {
            "success": False,
            "message": "Another LEDBlinky command or configuration mutation is active",
        }

    async def all_off(controller_ids=None):
        clear_calls.append(list(controller_ids or []))
        return {"success": True, "message": "cleared"}

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(BlinkyService, "set_port", staticmethod(set_port))
    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=7,
        total_ports=96,
        device_ids=["ledwiz_0", "ledwiz_1", "ledwiz_2"],
    )

    asyncio.run(LEDCalibrationService._blink_loop(7))

    assert writes[:3] == [(1, 7, 48)] * 3
    assert LEDCalibrationService.get_status().current_port == 7
    assert LEDCalibrationService._session.mappings == {}
    assert LEDCalibrationService._session.skipped_ports == []
    assert clear_calls == [[1, 2, 3]]
    assert "failed during ON" in LEDCalibrationService.get_status().error


def test_parent_stop_owns_clear_and_cancelled_pulse_sends_no_off(monkeypatch):
    writes = []
    clear_calls = []
    first_on = None

    async def set_port(port, intensity=48, controller_id=None):
        writes.append((controller_id, port, intensity))
        if first_on is not None:
            first_on.set()
        return {"success": True, "message": "ok"}

    async def all_off(controller_ids=None):
        clear_calls.append(list(controller_ids or []))
        return {"success": True, "message": "cleared"}

    monkeypatch.setattr(BlinkyService, "set_port", staticmethod(set_port))
    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=1,
        total_ports=1,
        device_ids=["ledwiz_0"],
    )

    async def stop_after_first_on():
        nonlocal first_on
        first_on = asyncio.Event()
        pulse = asyncio.create_task(LEDCalibrationService._blink_loop(1))
        LEDCalibrationService._blink_task = pulse
        await asyncio.wait_for(first_on.wait(), timeout=1.0)
        await LEDCalibrationService._stop_blinking()

    asyncio.run(stop_after_first_on())

    assert writes == [(1, 1, 48)]
    assert clear_calls == [[1]]
    assert LEDCalibrationService.get_status().error == ""


def test_on_failure_attempts_targeted_off_and_every_board_clear(monkeypatch):
    writes = []
    cleared_boards = []
    errors_seen_before_cleanup = []

    async def set_port(port, intensity=48, controller_id=None):
        writes.append((controller_id, port, intensity))
        if intensity == 48:
            return {"success": False, "message": "command 14 timed out"}
        errors_seen_before_cleanup.append(LEDCalibrationService.get_status().error)
        return {"success": True, "message": "off"}

    async def all_off(controller_ids=None):
        cleared_boards.extend(controller_ids or [])
        return {"success": True, "message": "cleared"}

    monkeypatch.setattr(BlinkyService, "set_port", staticmethod(set_port))
    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=33,
        total_ports=64,
        device_ids=["ledwiz_0", "ledwiz_1"],
    )

    asyncio.run(LEDCalibrationService._blink_loop(33))

    assert writes == [(2, 1, 48), (2, 1, 0)]
    assert cleared_boards == [1, 2]
    assert "all-board clear are in progress" in errors_seen_before_cleanup[0]
    assert "wizard remains on this output" in errors_seen_before_cleanup[0]
    status = LEDCalibrationService.get_status()
    assert status.current_port == 33
    assert "failed during ON: command 14 timed out" in status.error
    assert "wizard remains on this output" in status.error


def test_off_failure_retries_targeted_off_and_clears_every_board(monkeypatch):
    writes = []
    cleared_boards = []

    async def set_port(port, intensity=48, controller_id=None):
        writes.append((controller_id, port, intensity))
        if intensity == 0:
            return {"success": False, "message": "OFF timed out"}
        return {"success": True, "message": "on"}

    async def all_off(controller_ids=None):
        cleared_boards.extend(controller_ids or [])
        return {"success": True, "message": "cleared"}

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(BlinkyService, "set_port", staticmethod(set_port))
    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    monkeypatch.setattr(asyncio, "sleep", no_wait)
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=2,
        total_ports=64,
        device_ids=["ledwiz_0", "ledwiz_1"],
    )

    asyncio.run(LEDCalibrationService._blink_loop(2))

    assert writes == [(1, 2, 48), (1, 2, 0), (1, 2, 0)]
    assert cleared_boards == [1, 2]
    status = LEDCalibrationService.get_status()
    assert status.current_port == 2
    assert "failed during OFF: OFF timed out" in status.error


def test_stop_clears_every_session_board(monkeypatch):
    clear_calls = []

    async def all_off(controller_ids=None):
        clear_calls.append(list(controller_ids or []))
        return {"success": True, "message": "cleared"}

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        device_ids=["ledwiz_0", "ledwiz_1", "ledwiz_2"],
    )

    asyncio.run(LEDCalibrationService._stop_blinking())

    assert clear_calls == [[1, 2, 3]]


def test_start_preclears_union_of_old_and_new_noncontiguous_boards(monkeypatch):
    clear_calls = []
    started_ports = []

    async def system_start():
        return {"success": True}

    async def all_off(controller_ids=None):
        clear_calls.append(list(controller_ids or []))
        return {"success": True, "message": "cleared"}

    async def start_blinking(port):
        started_ports.append(port)

    monkeypatch.setattr(BlinkyService, "system_start", staticmethod(system_start))
    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    monkeypatch.setattr(
        LEDCalibrationService,
        "_start_blinking",
        staticmethod(start_blinking),
    )
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        device_ids=["ledwiz_0", "ledwiz_2"],
    )

    session = asyncio.run(
        LEDCalibrationService.start_wizard(
            total_ports=32,
            device_ids=["ledwiz_4"],
        )
    )

    assert clear_calls == [[1, 3, 5]]
    assert started_ports == [1]
    assert session.device_ids == ["ledwiz_4"]


@pytest.mark.parametrize("action", ["confirm", "skip"])
def test_review_transition_clear_failure_rolls_back_without_advancing(action, monkeypatch):
    clear_calls = 0

    async def all_off(controller_ids=None):
        nonlocal clear_calls
        clear_calls += 1
        return {"success": False, "message": "review clear timed out"}

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=1,
        total_ports=1,
        device_ids=["ledwiz_0"],
    )

    with pytest.raises(RuntimeError, match="review clear timed out"):
        if action == "confirm":
            asyncio.run(LEDCalibrationService.confirm_mapping("p1.button1"))
        else:
            asyncio.run(LEDCalibrationService.skip_port())

    assert clear_calls == 1
    assert LEDCalibrationService._session.current_port == 1
    assert LEDCalibrationService._session.mappings == {}
    assert LEDCalibrationService._session.skipped_ports == []


@pytest.mark.parametrize("action", ["confirm", "skip"])
def test_final_output_waits_for_explicit_review_and_save(action, monkeypatch):
    clear_calls = []

    async def all_off(controller_ids=None):
        clear_calls.append(list(controller_ids or []))
        return {"success": True, "message": "cleared"}

    async def unexpected_finish(*_args, **_kwargs):
        pytest.fail("The final output must not persist automatically")

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    monkeypatch.setattr(
        LEDCalibrationService,
        "finish",
        staticmethod(unexpected_finish),
    )
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=1,
        total_ports=1,
        device_ids=["ledwiz_0"],
    )

    if action == "confirm":
        session = asyncio.run(LEDCalibrationService.confirm_mapping("p1.button1"))
    else:
        session = asyncio.run(LEDCalibrationService.skip_port())

    status = LEDCalibrationService.get_status()
    assert clear_calls == [[1]]
    assert session.is_active is True
    assert session.ready_to_finish is True
    assert status.ready_to_finish is True
    assert status.progress_percent == 100.0
    assert len(session.mappings) + len(session.skipped_ports) == 1


def test_back_one_output_rewinds_mapping_and_preserves_rgb_sequence(monkeypatch):
    started_ports = []

    async def all_off(controller_ids=None):
        return {"success": True, "message": "cleared"}

    async def start_blinking(port):
        started_ports.append(port)

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    monkeypatch.setattr(
        LEDCalibrationService,
        "_start_blinking",
        staticmethod(start_blinking),
    )
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        token="session-a",
        current_port=3,
        total_ports=4,
        mappings={
            "1": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="red",
                channel=1,
            ),
            "2": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="green",
                channel=2,
            ),
        },
    )

    rewound = asyncio.run(
        LEDCalibrationService.back_one_output(
            token="session-a",
            expected_current_port=3,
            expected_ready_to_finish=False,
        )
    )

    assert rewound.current_port == 2
    assert set(rewound.mappings) == {"1"}
    assert started_ports == [2]

    remapped = asyncio.run(LEDCalibrationService.confirm_mapping("p1.button1"))
    assert remapped.mappings["2"].color_component == "green"
    assert remapped.current_port == 3
    assert started_ports == [2, 3]


def test_back_from_review_reopens_final_skipped_output(monkeypatch):
    started_ports = []

    async def all_off(controller_ids=None):
        return {"success": True, "message": "cleared"}

    async def start_blinking(port):
        started_ports.append(port)

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    monkeypatch.setattr(
        LEDCalibrationService,
        "_start_blinking",
        staticmethod(start_blinking),
    )
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        token="session-b",
        ready_to_finish=True,
        current_port=3,
        total_ports=3,
        mappings={
            "1": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="red",
                channel=1,
            ),
            "2": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="green",
                channel=2,
            ),
        },
        skipped_ports=[3],
    )

    session = asyncio.run(
        LEDCalibrationService.back_one_output(
            token="session-b",
            expected_current_port=3,
            expected_ready_to_finish=True,
        )
    )

    assert session.current_port == 3
    assert session.ready_to_finish is False
    assert session.skipped_ports == []
    assert started_ports == [3]
    assert LEDCalibrationService.get_status().progress_percent < 100

    with pytest.raises(ValueError, match="review state changed"):
        asyncio.run(
            LEDCalibrationService.back_one_output(
                token="session-b",
                expected_current_port=3,
                expected_ready_to_finish=True,
            )
        )
    assert set(LEDCalibrationService._session.mappings) == {"1", "2"}


def test_back_fails_closed_without_a_previous_answer_or_clear(monkeypatch):
    clear_calls = 0

    async def all_off(controller_ids=None):
        nonlocal clear_calls
        clear_calls += 1
        return {"success": False, "message": "should not run"}

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        token="session-c",
        current_port=2,
        total_ports=4,
    )

    with pytest.raises(ValueError, match="history is inconsistent"):
        asyncio.run(
            LEDCalibrationService.back_one_output(
                token="session-c",
                expected_current_port=2,
                expected_ready_to_finish=False,
            )
        )

    assert clear_calls == 0
    assert LEDCalibrationService._session.current_port == 2
    assert LEDCalibrationService._session.mappings == {}


@pytest.mark.parametrize(
    ("token", "expected_port", "message"),
    [
        ("stale-session", 3, "session changed"),
        ("live-session", 4, "output changed"),
    ],
)
def test_back_rejects_stale_session_or_cursor_before_hardware(
    token,
    expected_port,
    message,
    monkeypatch,
):
    clear_calls = 0

    async def all_off(controller_ids=None):
        nonlocal clear_calls
        clear_calls += 1
        return {"success": True, "message": "cleared"}

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        token="live-session",
        current_port=3,
        total_ports=4,
        skipped_ports=[1, 2],
    )

    with pytest.raises(ValueError, match=message):
        asyncio.run(
            LEDCalibrationService.back_one_output(
                token=token,
                expected_current_port=expected_port,
                expected_ready_to_finish=False,
            )
        )

    assert clear_calls == 0
    assert LEDCalibrationService._session.current_port == 3
    assert LEDCalibrationService._session.skipped_ports == [1, 2]


def test_finish_rejects_partial_calibration_before_any_write_or_clear(monkeypatch):
    async def unexpected_stop():
        pytest.fail("A premature Finish must not touch cabinet output")

    def unexpected_mapping_service(**_kwargs):
        pytest.fail("A premature Finish must not reach the mapping writer")

    monkeypatch.setattr(
        LEDCalibrationService,
        "_stop_blinking",
        staticmethod(unexpected_stop),
    )
    monkeypatch.setattr(
        LEDCalibrationService,
        "_mapping_service",
        staticmethod(unexpected_mapping_service),
    )
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=2,
        total_ports=3,
        mappings={
            "1": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="red",
                channel=1,
            )
        },
    )

    with pytest.raises(ValueError, match="not ready to save"):
        asyncio.run(LEDCalibrationService.finish())


def test_finish_restores_exact_files_when_translation_fails(tmp_path, monkeypatch):
    channel_path = tmp_path / "configs" / "ledblinky" / "led_channels.json"
    xml_path = tmp_path / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    settings_path = tmp_path / "LaunchBox" / "Data" / "Settings.xml"
    for path in (channel_path, xml_path, settings_path):
        path.parent.mkdir(parents=True, exist_ok=True)

    original_channel = b'{"channels": {}}\n'
    original_xml = b"<original-input-map />\n"
    original_settings = b"<Settings><EnableLedBlinky>false</EnableLedBlinky></Settings>\n"
    channel_path.write_bytes(original_channel)
    xml_path.write_bytes(original_xml)
    settings_path.write_bytes(original_settings)

    async def stop_blinking():
        return None

    def configure_native(native_service):
        native_service.launchbox_settings.write_bytes(b"<changed-settings />\n")
        return {"status": "configured", "ready": True}

    def fail_translation(drive_root=None):
        LEDBlinkyTranslator.xml_path(drive_root).write_bytes(b"<partial-input-map />\n")
        return {"success": False, "error": "simulated translation failure"}

    monkeypatch.setattr(
        LEDCalibrationService,
        "_stop_blinking",
        staticmethod(stop_blinking),
    )
    monkeypatch.setattr(
        LEDNativeIntegrationService,
        "ensure_launchbox_integration",
        configure_native,
    )
    monkeypatch.setattr(
        LEDBlinkyTranslator,
        "translate",
        staticmethod(fail_translation),
    )
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        ready_to_finish=True,
        current_port=1,
        total_ports=1,
        mappings={
            "1": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="red",
                channel=1,
            )
        },
    )

    with pytest.raises(RuntimeError, match="Every changed file was restored"):
        asyncio.run(LEDCalibrationService.finish(drive_root=tmp_path))

    assert channel_path.read_bytes() == original_channel
    assert xml_path.read_bytes() == original_xml
    assert settings_path.read_bytes() == original_settings
    assert LEDCalibrationService._session.is_active is True
    assert LEDCalibrationService._session.ready_to_finish is True
    assert LEDCalibrationService._session.error == ""


def test_calibration_answer_routes_share_the_exclusive_mutation_gate():
    root = Path(__file__).resolve().parents[2]
    router = (root / "backend" / "routers" / "led.py").read_text(encoding="utf-8")
    confirm = router[router.index("async def calibrate_wizard_confirm"):router.index("async def calibrate_wizard_skip")]
    skip = router[router.index("async def calibrate_wizard_skip"):router.index("async def calibrate_wizard_back")]
    back = router[router.index("async def calibrate_wizard_back"):router.index("async def calibrate_wizard_preview")]

    assert 'action="LED calibration confirm"' in confirm
    assert 'action="LED calibration skip"' in skip
    assert 'action="LED calibration back one output"' in back
    assert "token=payload.token" in back
    assert "expected_current_port=payload.expected_current_port" in back
    assert "expected_ready_to_finish=payload.expected_ready_to_finish" in back


@pytest.mark.parametrize("action", ["run", "clear"])
def test_speaking_light_patterns_are_suppressed_during_calibration(action, tmp_path, monkeypatch):
    from backend.routers import led as led_router

    dispatches = []

    class FakeManager:
        async def external_mutation_allowed(self):
            return True, ""

        async def play_animation(self, _animation):
            dispatches.append("run")
            return {"success": True}

        async def stop_effects(self, _controller_ids):
            dispatches.append("clear")
            return {"success": True}

    fake_manager = FakeManager()
    monkeypatch.setattr(
        led_router.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: fake_manager),
    )
    request = SimpleNamespace(
        headers={"x-scope": "state"},
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )
    LEDCalibrationService._session = CalibrationSession(is_active=True)

    with pytest.raises(led_router.HTTPException) as blocked:
        if action == "run":
            asyncio.run(
                led_router.run_led_pattern(
                    request,
                    led_router.LEDPatternRequest(pattern="idle_pulse"),
                )
            )
        else:
            asyncio.run(led_router.clear_led_pattern(request))

    assert blocked.value.status_code == 409
    assert "while LED calibration is active" in blocked.value.detail
    assert dispatches == []


def test_cancel_clears_noncontiguous_boards_and_resets_stored_error(monkeypatch):
    clear_calls = []

    async def all_off(controller_ids=None):
        clear_calls.append(list(controller_ids or []))
        return {"success": True, "message": "cleared"}

    monkeypatch.setattr(BlinkyService, "all_off", staticmethod(all_off))
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=17,
        device_ids=["ledwiz_0", "ledwiz_2"],
        error="stored hardware failure",
    )

    result = asyncio.run(LEDCalibrationService.cancel())

    assert clear_calls == [[1, 3]]
    assert result["status"] == "cancelled"
    status = LEDCalibrationService.get_status()
    assert status.is_active is False
    assert status.current_port == 1
    assert status.error == ""


def test_hardware_error_blocks_mapping_and_skip_on_same_output():
    LEDCalibrationService._session = CalibrationSession(
        is_active=True,
        current_port=7,
        error="command 14 timed out",
    )

    with pytest.raises(ValueError, match="command 14 timed out"):
        asyncio.run(LEDCalibrationService.confirm_mapping("p1.button1"))
    with pytest.raises(ValueError, match="command 14 timed out"):
        asyncio.run(LEDCalibrationService.skip_port())

    assert LEDCalibrationService._session.current_port == 7
    assert LEDCalibrationService._session.mappings == {}
    assert LEDCalibrationService._session.skipped_ports == []


def test_completed_session_reports_100_and_repeated_skip_is_harmless():
    LEDCalibrationService._session = CalibrationSession(
        is_active=False,
        current_port=96,
        total_ports=96,
        skipped_ports=list(range(1, 97)),
    )

    status = LEDCalibrationService.get_status()
    repeated = asyncio.run(LEDCalibrationService.skip_port())

    assert status.progress_percent == 100.0
    assert repeated is LEDCalibrationService._session
    assert repeated.current_port == 96
    assert len(repeated.skipped_ports) == 96


def test_inactive_incomplete_session_still_rejects_skip():
    LEDCalibrationService._session = CalibrationSession(
        is_active=False,
        current_port=96,
        total_ports=96,
        skipped_ports=list(range(1, 96)),
    )

    with pytest.raises(ValueError, match="No active calibration session"):
        asyncio.run(LEDCalibrationService.skip_port())

    assert LEDCalibrationService.get_status().progress_percent < 100


@pytest.mark.parametrize(
    "session",
    [
        CalibrationSession(
            is_active=False,
            current_port=97,
            total_ports=96,
            skipped_ports=list(range(1, 96)),
        ),
        CalibrationSession(
            is_active=False,
            current_port=96,
            total_ports=96,
            skipped_ports=list(range(1, 97)),
            error="stored hardware failure",
        ),
        CalibrationSession(
            is_active=False,
            current_port=96,
            total_ports=96,
            mappings={
                "1": LEDMappingEntry(
                    logical_id="p1.button1",
                    color_component="red",
                    channel=1,
                )
            },
            skipped_ports=list(range(1, 96)),
        ),
        CalibrationSession(
            is_active=False,
            current_port=96,
            total_ports=96,
            skipped_ports=[*range(1, 97), 96],
        ),
        CalibrationSession(
            is_active=False,
            current_port=96,
            total_ports=96,
            mappings={
                "97": LEDMappingEntry(
                    logical_id="p1.button1",
                    color_component="red",
                    channel=1,
                )
            },
            skipped_ports=list(range(1, 96)),
        ),
    ],
    ids=[
        "past-terminal-with-95-records",
        "stored-error-with-full-records",
        "mapping-skip-overlap",
        "duplicate-skip",
        "out-of-range-mapping",
    ],
)
def test_invalid_completion_invariants_never_reach_100_or_allow_skip(session):
    LEDCalibrationService._session = session

    assert LEDCalibrationService.get_status().progress_percent < 100
    with pytest.raises(ValueError, match="No active calibration session"):
        asyncio.run(LEDCalibrationService.skip_port())


def test_valid_mixed_exact_coverage_is_complete_and_idempotent():
    LEDCalibrationService._session = CalibrationSession(
        is_active=False,
        current_port=96,
        total_ports=96,
        mappings={
            "1": LEDMappingEntry(
                logical_id="p1.button1",
                color_component="red",
                channel=1,
            ),
            "96": LEDMappingEntry(
                logical_id="trackball",
                color_component="blue",
                channel=32,
                device_id="ledwiz_2",
            ),
        },
        skipped_ports=list(range(2, 96)),
    )

    assert LEDCalibrationService.get_status().progress_percent == 100.0
    repeated = asyncio.run(LEDCalibrationService.skip_port())
    assert repeated.current_port == 96
    assert len(repeated.mappings) == 2
    assert len(repeated.skipped_ports) == 94


def test_frontend_latches_skip_and_exits_completed_calibration():
    root = Path(__file__).resolve().parents[2]
    panel_state = (
        root / "frontend" / "src" / "hooks" / "useLEDPanelState.js"
    ).read_text(encoding="utf-8")

    assert "const skipInFlightRef = useRef(false)" in panel_state
    assert "|| skipInFlightRef.current" in panel_state
    assert "skipInFlightRef.current = true" in panel_state
    assert "skipInFlightRef.current = false" in panel_state
    assert "result?.status === 'complete'" in panel_state
    assert "setMode('idle')" in panel_state


def test_cancelled_cli_reaps_spawned_secondary_process(tmp_path, monkeypatch):
    executable = tmp_path / "LEDBlinky.exe"
    executable.write_bytes(b"fixture")
    communicate_started = asyncio.Event()

    class FakeProcess:
        returncode = None
        killed = False
        waited = False

        async def communicate(self):
            communicate_started.set()
            await asyncio.Future()

        def kill(self):
            self.killed = True

        async def wait(self):
            self.waited = True
            self.returncode = -9
            return self.returncode

    process = FakeProcess()

    async def allow_command(**_kwargs):
        return True, ""

    async def spawn(*_args, **_kwargs):
        return process

    manager = SimpleNamespace(
        executable_path=executable,
        working_directory=tmp_path,
        _physical_try_command_allowed=allow_command,
        _last_command=None,
        _last_command_at=None,
    )
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    async def cancel_pending_command():
        task = asyncio.create_task(
            BlinkyProcessManager._run_cli_locked(manager, "14", "1,48", timeout=30)
        )
        await communicate_started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_pending_command())

    assert process.killed is True
    assert process.waited is True


def test_timestamp_only_translation_preserves_raw_xml_calibration_proof(tmp_path):
    drive_root = tmp_path / "drive"
    mapping_path = drive_root / "configs" / "ledblinky" / "led_channels.json"
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    mapping_path.write_text(
        json.dumps(
            {
                "channels": {
                    "mouse.left.red": {
                        "device_id": "ledwiz_0",
                        "channel": 1,
                    }
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    exported = LEDBlinkyTranslator.translate(drive_root=drive_root)
    assert exported["success"] is True

    boards = [{"unit": 1, "vid_pid": "FAFA:00F0", "serial_number": "cabinet-board"}]
    proof = LEDCalibrationProofService(drive_root, "cabinet-a")
    confirmed = proof.confirm(boards, observed=True)
    assert confirmed["ready"] is True

    xml_path = drive_root / "LEDBlinky" / "LEDBlinkyInputMap.xml"
    before = xml_path.read_bytes()
    before_fingerprint = proof.status(boards)["fingerprint"]

    rerun = LEDBlinkyTranslator.translate(drive_root=drive_root)

    assert rerun["status"] == "no_changes"
    assert xml_path.read_bytes() == before
    stable = proof.status(boards)
    assert stable["ready"] is True
    assert stable["fingerprint"] == before_fingerprint

    changed_xml = before.replace(b'number="1"', b'number="2"', 1)
    assert changed_xml != before
    xml_path.write_bytes(changed_xml)

    invalidated = proof.status(boards)
    assert invalidated["ready"] is False
    assert "mapping changed after proof" in invalidated["next_action"]
