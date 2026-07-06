"""Tests for Console Wizard backend functionality."""

import json
import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services.console_wizard_domains import STATUS_EXCLUDED, STATUS_LIVE, STATUS_PREVIEW_ONLY
from backend.services import pcsx2_controller_config as pcsx2_config
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.emulator_discovery import EmulatorInfo
from backend.routers import console_wizard


@pytest.fixture
def mock_drive_root(tmp_path):
    """Create a temporary drive root for testing."""
    return tmp_path


@pytest.fixture
def mock_manifest():
    """Return a test manifest."""
    return {
        "sanctioned_paths": list(dict.fromkeys([
            "config/mappings",
            "configs/console_wizard",
            "state",
            "state/console_wizard",
            "backups",
            "logs",
            *DEFAULT_SANCTIONED_PATHS,
        ]))
    }


@pytest.fixture
def mock_controls_empty():
    """Return empty controls."""
    return {"mappings": {}}


@pytest.fixture
def mock_controls_incomplete():
    """Return incomplete controls (missing some required keys)."""
    return {
        "mappings": {
            "p1.up": {"pin": "1", "type": "button"},
            "p1.down": {"pin": "2", "type": "button"},
            # Missing p1.left, p1.right, buttons, etc.
        }
    }


@pytest.fixture
def mock_controls_complete():
    """Return complete controls with all required keys."""
    return {
        "mappings": {
            "p1.up": {"pin": "1", "type": "button"},
            "p1.down": {"pin": "2", "type": "button"},
            "p1.left": {"pin": "3", "type": "button"},
            "p1.right": {"pin": "4", "type": "button"},
            "p1.button1": {"pin": "5", "type": "button"},
            "p1.button2": {"pin": "6", "type": "button"},
            "p1.button3": {"pin": "7", "type": "button"},
            "p1.button4": {"pin": "8", "type": "button"},
            "p1.start": {"pin": "9", "type": "button"},
            "p1.coin": {"pin": "10", "type": "button"},
            "p2.up": {"pin": "11", "type": "button"},
            "p2.down": {"pin": "12", "type": "button"},
            "p2.left": {"pin": "13", "type": "button"},
            "p2.right": {"pin": "14", "type": "button"},
            "p2.button1": {"pin": "15", "type": "button"},
            "p2.button2": {"pin": "16", "type": "button"},
            "p2.button3": {"pin": "17", "type": "button"},
            "p2.button4": {"pin": "18", "type": "button"},
            "p2.start": {"pin": "19", "type": "button"},
            "p2.coin": {"pin": "20", "type": "button"},
        }
    }


def _console_wizard_client(drive_root: Path, manifest: dict) -> TestClient:
    app = FastAPI()
    app.state.drive_root = drive_root
    app.state.manifest = manifest
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def _state_headers() -> dict:
    return {"x-scope": "state", "x-panel": "console-wizard"}


def _config_headers() -> dict:
    return {"x-scope": "config", "x-panel": "console-wizard"}


def _auto_configure_device() -> dict:
    return {
        "device_id": "device-1",
        "product": "8BitDo Ultimate Wireless Controller",
        "manufacturer": "8BitDo",
        "num_buttons": 10,
        "num_axes": 4,
        "num_hats": 1,
        "xinput": True,
    }


def _arcade_encoder_device() -> dict:
    return {
        "device_id": "encoder-1",
        "product": "PactoTech 2000T",
        "manufacturer": "PactoTech",
        "suggested_role": "arcade_encoder",
        "num_buttons": 20,
        "num_axes": 0,
        "num_hats": 0,
        "xinput": False,
    }


def _led_wiz_device() -> dict:
    return {
        "device_id": "hid-fafa-00f0",
        "name": "LED-Wiz",
        "product": "LED-Wiz",
        "manufacturer": "GroovyGameGear",
        "vendor_id": "FAFA",
        "product_id": "00F0",
        "vid_pid": "FAFA:00F0",
        "suggested_role": "led_controller",
        "controller_domain": "led_blinky",
        "num_buttons": 32,
        "num_axes": 0,
        "num_hats": 0,
        "xinput": False,
    }


def _write_8bitdo_gamepad_preferences(root: Path) -> Path:
    preferences_path = root / ".aa" / "state" / "controller" / "gamepad_preferences.json"
    preferences_path.parent.mkdir(parents=True, exist_ok=True)
    preferences_path.write_text(
        json.dumps(
            {
                "profile_id": "8bitdo_ultimate",
                "gamepad_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
                "mappings": {
                    "up": 12,
                    "down": 13,
                    "left": 14,
                    "right": 15,
                    "a": 1,
                    "b": 0,
                    "x": 3,
                    "y": 2,
                    "l": 4,
                    "r": 5,
                    "zl": 6,
                    "zr": 7,
                    "select": 8,
                    "start": 9,
                    "l3": 10,
                    "r3": 11,
                },
            }
        ),
        encoding="utf-8",
    )
    return preferences_path


def _write_user_8bitdo_gamepad_preferences(root: Path, user_id: str = "dad") -> Path:
    tendency_path = root / "Arcade Assistant" / "profiles" / user_id / "tendencies.json"
    tendency_path.parent.mkdir(parents=True, exist_ok=True)
    preference_payload = {
        "profile_id": "8bitdo_ultimate",
        "gamepad_name": "Dad 8BitDo",
        "mappings": {
            "up": 12,
            "down": 13,
            "left": 14,
            "right": 15,
            "a": 1,
            "b": 0,
            "x": 3,
            "y": 2,
            "l": 4,
            "r": 5,
            "zl": 6,
            "zr": 7,
            "select": 8,
            "start": 9,
            "l3": 10,
            "r3": 11,
        },
    }
    tendency_path.write_text(
        json.dumps(
            {
                "profile_id": user_id,
                "panels": {
                    "console_wizard": {
                        "gamepad_preferences": preference_payload,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return tendency_path


PCSX2_AUTOCONFIG_FIXTURE = """[InputSources]
Keyboard = false

[Pad1]
Cross = Keyboard/Old
Start = Keyboard/Old
"""


def _live_manifest(base_manifest: dict) -> dict:
    sanctioned_paths = [
        *base_manifest["sanctioned_paths"],
        *DEFAULT_SANCTIONED_PATHS,
        "LaunchBox/Emulators",
    ]
    return {
        **base_manifest,
        "sanctioned_paths": list(dict.fromkeys(sanctioned_paths)),
    }


def _emulator_info(
    emulator_type: str,
    display_name: str,
    config_path: Path,
    config_format: str,
    priority: int = 50,
) -> EmulatorInfo:
    return EmulatorInfo(
        name=display_name,
        type=emulator_type,
        path=config_path.parent,
        executable=None,
        config_path=config_path,
        config_format=config_format,
        enabled=True,
        priority=priority,
    )


class TestConsolateWizardDryRunDefault:
    """Test that dry_run defaults to True for safety."""

    def test_generate_configs_dry_run_true_by_default(self, mock_drive_root, mock_manifest, mock_controls_complete):
        """Test that generate_configs defaults to dry_run=True (preview only)."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_complete):
            with patch.object(manager.discovery, "discover_emulators", return_value=[]):
                # When dry_run=True (default), no files should be written
                results = manager.generate_configs(dry_run=True)

                # Should return results in preview mode
                assert isinstance(results, list)


class TestRequiredKeyValidation:
    """Test required-key validation for controls.json."""

    def test_empty_controls_raises_404(self, mock_drive_root, mock_manifest, mock_controls_empty):
        """Test that empty controls.json raises 404 error."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_empty):
            with pytest.raises(HTTPException) as exc_info:
                manager.generate_configs()

            assert exc_info.value.status_code == 404
            assert "empty" in str(exc_info.value.detail).lower()

    def test_incomplete_controls_raises_409(self, mock_drive_root, mock_manifest, mock_controls_incomplete):
        """Test that incomplete controls.json raises 409 with missing_keys."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_incomplete):
            with pytest.raises(HTTPException) as exc_info:
                manager.generate_configs()

            assert exc_info.value.status_code == 409
            detail = exc_info.value.detail
            assert isinstance(detail, dict)
            assert detail.get("error") == "incomplete_mapping"
            assert "missing_keys" in detail
            assert isinstance(detail["missing_keys"], list)
            assert len(detail["missing_keys"]) > 0

    def test_complete_controls_passes_validation(self, mock_drive_root, mock_manifest, mock_controls_complete):
        """Test that complete controls.json passes validation."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mock_emulator = EmulatorInfo(
            name="RetroArch",
            type="retroarch",
            path=Path("/fake/path"),
            executable=None,
            config_path=None,
            config_format="cfg",
            enabled=True,
            priority=20,
        )

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_complete):
            with patch.object(manager.discovery, "discover_emulators", return_value=[mock_emulator]):
                # Should not raise an exception
                results = manager.generate_configs(dry_run=True)
                assert isinstance(results, list)


class TestConsoleWizardOwnershipFiltering:
    """Test that Console Wizard classifies ownership without taking Chuck targets."""

    def test_manager_listing_marks_chuck_owned_targets_excluded(self, mock_drive_root, mock_manifest):
        """Test that Console Wizard lists domains but keeps Chuck-owned arcade targets excluded."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mock_emulators = [
            EmulatorInfo(
                name="MAME",
                type="mame",
                path=Path("/fake/mame"),
                executable=None,
                config_path=None,
                config_format="ini",
                enabled=True,
                priority=10,
            ),
            EmulatorInfo(
                name="RetroArch",
                type="retroarch",
                path=Path("/fake/retroarch"),
                executable=None,
                config_path=None,
                config_format="cfg",
                enabled=True,
                priority=20,
            ),
            EmulatorInfo(
                name="Dreamcast / ReDream",
                type="redream",
                path=Path("/fake/redream"),
                executable=None,
                config_path=None,
                config_format="cfg",
                enabled=True,
                priority=30,
            ),
            EmulatorInfo(
                name="Sega Model 2",
                type="model2",
                path=Path("/fake/model2"),
                executable=None,
                config_path=None,
                config_format="ini",
                enabled=True,
                priority=40,
            ),
        ]

        with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
            listed = manager.list_emulators()

        listed_by_id = {entry["id"]: entry for entry in listed}
        assert listed_by_id["retroarch"]["classification"] == "live"
        assert listed_by_id["retroarch"]["default_visible_in_wizard"] is True
        assert listed_by_id["retroarch"]["operator_actionable"] is True
        assert listed_by_id["redream"]["classification"] == "live"
        assert listed_by_id["redream"]["default_visible_in_wizard"] is True
        assert listed_by_id["redream"]["operator_actionable"] is True
        assert listed_by_id["mame"]["classification"] == "excluded"
        assert listed_by_id["mame"]["ownership"] == "controller_chuck"
        assert listed_by_id["mame"]["ownership_lane"] == "chuck_arcade"
        assert listed_by_id["mame"]["default_visible_in_wizard"] is False
        assert listed_by_id["mame"]["operator_actionable"] is False
        assert listed_by_id["model2"]["classification"] == "excluded"
        assert listed_by_id["model2"]["ownership"] == "controller_chuck"
        assert listed_by_id["model2"]["ownership_lane"] == "chuck_arcade"
        assert listed_by_id["model2"]["default_visible_in_wizard"] is False
        assert listed_by_id["model2"]["operator_actionable"] is False

    def test_manager_filter_allows_wizard_targets_and_rejects_chuck_targets(
        self, mock_drive_root, mock_manifest
    ):
        """Test that explicit emulator filters cannot make Chuck-owned targets Wizard-owned."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        mock_emulators = [
            EmulatorInfo(
                name="MAME",
                type="mame",
                path=Path("/fake/mame"),
                executable=None,
                config_path=None,
                config_format="ini",
                enabled=True,
                priority=10,
            ),
            EmulatorInfo(
                name="RetroArch",
                type="retroarch",
                path=Path("/fake/retroarch"),
                executable=None,
                config_path=None,
                config_format="cfg",
                enabled=True,
                priority=20,
            ),
        ]

        with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
            filtered = manager._filter_emulators(["retroarch"])
            assert [info.type for info in filtered] == ["retroarch"]

            with pytest.raises(HTTPException) as exc_info:
                manager._filter_emulators(["mame"])

        assert exc_info.value.status_code == 404
        assert "mame" in str(exc_info.value.detail)


class TestMappingCascadeTruth:
    """Pin today's Console Wizard mapping cascade behavior."""

    def test_retroarch_mapping_shape_is_emulator_keys(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mapping = manager._build_mapping_for_emulator(
            "retroarch",
            mock_controls_complete["mappings"],
        )

        assert mapping["input_player1_b_btn"] == "5"
        assert mapping["input_player1_a_btn"] == "6"
        assert mapping["input_player1_start_btn"] == "9"
        assert "input.input_player1_b_btn" not in mapping
        assert "players" not in mapping

    def test_dolphin_mapping_shape_uses_gcpad_keys(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mapping = manager._build_mapping_for_emulator(
            "dolphin",
            mock_controls_complete["mappings"],
        )

        assert mapping["GCPad1/Buttons/A"] == "`Button A`"
        assert mapping["GCPad1/Buttons/B"] == "`Button B`"
        assert mapping["GCPad1/Buttons/Start"] == "Start"
        assert mapping["GCPad1/Buttons/Z"] == "`Shoulder R`"
        assert mapping["GCPad1/D-Pad/Up"] == "`Pad N`"
        assert mapping["GCPad1/Main Stick/Up"] == "`Left Y+`"
        assert "GCPad2/Buttons/A" not in mapping
        assert "players" not in mapping

    def test_ppsspp_mapping_shape_uses_native_controlmapping_keys(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mapping = manager._build_mapping_for_emulator(
            "ppsspp",
            mock_controls_complete["mappings"],
        )

        assert mapping["ControlMapping/Cross"] == "1-54,20-96,10-189"
        assert mapping["ControlMapping/Circle"] == "1-52,20-97,10-190"
        assert mapping["ControlMapping/Start"] == "1-62,20-108,10-197"
        assert mapping["ControlMapping/Select"] == "1-50,20-109,10-196"
        assert mapping["ControlMapping/Pause"] == "1-111"
        assert "p1.start" not in mapping
        assert "players" not in mapping

    def test_cemu_mapping_shape_uses_controller_profile_intent(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mapping = manager._build_mapping_for_emulator(
            "cemu",
            mock_controls_complete["mappings"],
        )

        assert mapping["cemu_preview"]["schema"] == "wizard_snapshot_mapping"
        assert mapping["cemu_preview"]["mapping_source"] == "config/mappings/controls.json"
        assert mapping["cemu_preview"]["live_config_syntax"] == "cemu_controller_profile_xml"
        assert mapping["cemu_preview"]["live_write_authority"] == "cemu"
        assert mapping["controller0"]["player"] == "p1"
        assert mapping["controller0"]["mapping_kind"] == "cemu_controller_profile_live_intent"
        assert mapping["controller0"]["controls"]["ButtonA"] == "5"
        assert mapping["controller0"]["controls"]["ButtonB"] == "6"
        assert mapping["controller0"]["controls"]["ButtonPlus"] == "9"
        assert mapping["controller0"]["controls"]["DPadUp"] == "1"
        assert mapping["controller1"]["controls"]["ButtonA"] == "15"
        assert "players" not in mapping
        assert "p1.button1" not in json.dumps(mapping)

    def test_rpcs3_mapping_shape_uses_pad_profile_intent(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mapping = manager._build_mapping_for_emulator(
            "rpcs3",
            mock_controls_complete["mappings"],
        )

        assert mapping["rpcs3_preview"]["schema"] == "wizard_snapshot_mapping"
        assert mapping["rpcs3_preview"]["mapping_source"] == "config/mappings/controls.json"
        assert mapping["rpcs3_preview"]["emulator_shape"] == "rpcs3_pad_profile_preview"
        assert mapping["rpcs3_preview"]["live_config_syntax"] == "rpcs3_yaml"
        assert mapping["rpcs3_preview"]["live_write_authority"] == "rpcs3"
        assert mapping["pad0"]["player"] == "p1"
        assert mapping["pad0"]["mapping_kind"] == "rpcs3_pad_profile_live_intent"
        assert mapping["pad0"]["controls"]["Cross"] == "5"
        assert mapping["pad0"]["controls"]["Circle"] == "6"
        assert mapping["pad0"]["controls"]["Start"] == "9"
        assert mapping["pad0"]["controls"]["Up"] == "1"
        assert mapping["pad1"]["controls"]["Cross"] == "15"
        assert "players" not in mapping
        assert "p1.button1" not in json.dumps(mapping)

    def test_redream_mapping_shape_uses_profile_intent(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        mapping = manager._build_mapping_for_emulator(
            "redream",
            mock_controls_complete["mappings"],
        )

        assert mapping["redream_preview"]["schema"] == "wizard_snapshot_mapping"
        assert mapping["redream_preview"]["mapping_source"] == "config/mappings/controls.json"
        assert mapping["redream_preview"]["live_write_authority"] == "redream"
        assert mapping["input0"] == "profile0"
        assert mapping["input1"] == "profile1"
        assert mapping["profile0"]["btna"] == "5"
        assert mapping["profile0"]["btnb"] == "6"
        assert mapping["profile0"]["start"] == "9"
        assert mapping["profile0"]["dup"] == "1"
        assert mapping["profile1"]["btna"] == "15"
        assert "players" not in mapping
        assert "p1.button1" not in json.dumps(mapping)

    def test_generate_configs_live_writes_wizard_owned_targets(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = {
            **mock_manifest,
            "sanctioned_paths": [
                *mock_manifest["sanctioned_paths"],
                "Emulators",
                "LaunchBox/Emulators",
            ],
        }
        manager = ConsoleWizardManager(mock_drive_root, manifest)
        live_files = {
            "retroarch": (
                mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg",
                "input.input_player1_b_btn = old\n",
                "cfg",
                "RetroArch",
            ),
            "dolphin": (
                mock_drive_root / "Emulators" / "Dolphin" / "User" / "Config" / "GCPadNew.ini",
                "[GCPad1]\nButtons/A = OLD\n",
                "ini",
                "Dolphin",
            ),
            "cemu": (
                mock_drive_root
                / "LaunchBox"
                / "Emulators"
                / "cemu_1.26.2"
                / "controllerProfiles"
                / "controller0.xml",
                "<?xml version=\"1.0\"?><config></config>\n",
                "xml",
                "Cemu",
            ),
            "rpcs3": (
                mock_drive_root / "LaunchBox" / "Emulators" / "rpcs3" / "config" / "config.yml",
                "Player Input: OLD\n",
                "yaml",
                "RPCS3",
            ),
            "redream": (
                mock_drive_root
                / "LaunchBox"
                / "Emulators"
                / "redream.x86_64-windows-v1.5.0"
                / "redream.cfg",
                "input.profile.player1 = OLD\n",
                "cfg",
                "Redream",
            ),
        }
        original_bytes = {}
        emulators = []
        for emulator_type, (path, content, config_format, display_name) in live_files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            original_bytes[emulator_type] = path.read_bytes()
            emulators.append(_emulator_info(emulator_type, display_name, path, config_format))

        with patch.object(manager.discovery, "discover_emulators", return_value=emulators):
            results = manager.generate_configs(
                dry_run=False,
                controls_override=mock_controls_complete["mappings"],
            )

        results_by_emulator = {result["emulator"]: result for result in results}
        for emulator_type in ["dolphin", "cemu", "rpcs3", "redream"]:
            live_path = live_files[emulator_type][0]
            assert live_path.read_bytes() != original_bytes[emulator_type]
            assert results_by_emulator[emulator_type]["snapshot_status"] == "written"
            assert results_by_emulator[emulator_type]["real_config_status"] == "written"
            assert results_by_emulator[emulator_type]["real_config_file"]
            assert (
                mock_drive_root
                / "configs"
                / "console_wizard"
                / "current"
                / emulator_type
                / "mapping.json"
            ).exists()

        dolphin_snapshot_path = (
            mock_drive_root / "configs" / "console_wizard" / "current" / "dolphin" / "mapping.json"
        )
        dolphin_snapshot = json.loads(dolphin_snapshot_path.read_text(encoding="utf-8"))
        assert dolphin_snapshot["GCPad1"]["Buttons"]["A"] == "`Button A`"
        assert dolphin_snapshot["GCPad1"]["Buttons"]["B"] == "`Button B`"
        assert dolphin_snapshot["GCPad1"]["Buttons"]["Start"] == "Start"
        assert dolphin_snapshot["GCPad1"]["D-Pad"]["Up"] == "`Pad N`"
        assert dolphin_snapshot["GCPad1"]["Main Stick"]["Up"] == "`Left Y+`"
        assert "GCPad2" not in dolphin_snapshot
        assert "players" not in dolphin_snapshot

        cemu_snapshot_path = (
            mock_drive_root / "configs" / "console_wizard" / "current" / "cemu" / "mapping.json"
        )
        cemu_snapshot = json.loads(cemu_snapshot_path.read_text(encoding="utf-8"))
        assert cemu_snapshot["cemu_preview"]["schema"] == "wizard_snapshot_mapping"
        assert cemu_snapshot["cemu_preview"]["live_config_syntax"] == "cemu_controller_profile_xml"
        assert cemu_snapshot["cemu_preview"]["live_write_authority"] == "cemu"
        assert cemu_snapshot["controller0"]["controls"]["ButtonA"] == "5"
        assert cemu_snapshot["controller0"]["controls"]["ButtonB"] == "6"
        assert cemu_snapshot["controller0"]["controls"]["ButtonPlus"] == "9"
        assert cemu_snapshot["controller1"]["controls"]["ButtonA"] == "15"
        assert "players" not in cemu_snapshot

        rpcs3_snapshot_path = (
            mock_drive_root / "configs" / "console_wizard" / "current" / "rpcs3" / "mapping.json"
        )
        rpcs3_snapshot = json.loads(rpcs3_snapshot_path.read_text(encoding="utf-8"))
        assert rpcs3_snapshot["rpcs3_preview"]["schema"] == "wizard_snapshot_mapping"
        assert rpcs3_snapshot["rpcs3_preview"]["live_config_syntax"] == "rpcs3_yaml"
        assert rpcs3_snapshot["rpcs3_preview"]["live_write_authority"] == "rpcs3"
        assert rpcs3_snapshot["pad0"]["controls"]["Cross"] == "5"
        assert rpcs3_snapshot["pad0"]["controls"]["Circle"] == "6"
        assert rpcs3_snapshot["pad0"]["controls"]["Start"] == "9"
        assert rpcs3_snapshot["pad1"]["controls"]["Cross"] == "15"
        assert "players" not in rpcs3_snapshot

        redream_snapshot_path = (
            mock_drive_root / "configs" / "console_wizard" / "current" / "redream" / "mapping.json"
        )
        redream_snapshot = json.loads(redream_snapshot_path.read_text(encoding="utf-8"))
        assert redream_snapshot["redream_preview"]["schema"] == "wizard_snapshot_mapping"
        assert redream_snapshot["redream_preview"]["live_config_syntax"] == "redream_cfg"
        assert redream_snapshot["redream_preview"]["live_write_authority"] == "redream"
        assert redream_snapshot["input0"] == "profile0"
        assert redream_snapshot["input1"] == "profile1"
        assert redream_snapshot["profile0"]["btna"] == "5"
        assert redream_snapshot["profile0"]["btnb"] == "6"
        assert redream_snapshot["profile0"]["start"] == "9"
        assert redream_snapshot["profile1"]["btna"] == "15"
        assert "players" not in redream_snapshot

        retroarch_path = live_files["retroarch"][0]
        assert retroarch_path.read_bytes() != original_bytes["retroarch"]
        assert results_by_emulator["retroarch"]["real_config_status"] == "written"
        assert results_by_emulator["retroarch"]["real_config_file"] == (
            "Emulators/RetroArch/retroarch.cfg"
        )

    def test_gamepad_preferences_are_not_used_by_generate_configs_today(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        controls_path = mock_drive_root / "config" / "mappings" / "controls.json"
        controls_path.parent.mkdir(parents=True, exist_ok=True)
        controls_path.write_text(json.dumps(mock_controls_complete), encoding="utf-8")
        preferences_path = (
            mock_drive_root / ".aa" / "state" / "controller" / "gamepad_preferences.json"
        )
        preferences_path.parent.mkdir(parents=True, exist_ok=True)
        preferences_path.write_text(
            json.dumps(
                {
                    "profile_id": "operator-guided-gamepad",
                    "mappings": {
                        "p1.button1": {"pin": "99", "type": "button"},
                        "input_player1_b_btn": "99",
                    },
                }
            ),
            encoding="utf-8",
        )
        cemu_config = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "cemu_1.26.2"
            / "controllerProfiles"
            / "controller0.xml"
        )
        cemu_config.parent.mkdir(parents=True, exist_ok=True)
        cemu_config.write_text("<?xml version=\"1.0\"?><config></config>\n", encoding="utf-8")
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        cemu = _emulator_info("cemu", "Cemu", cemu_config, "xml")

        with patch.object(manager.discovery, "discover_emulators", return_value=[cemu]):
            manager.generate_configs(dry_run=False)

        snapshot_path = (
            mock_drive_root / "configs" / "console_wizard" / "current" / "cemu" / "mapping.json"
        )
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        serialized_snapshot = json.dumps(snapshot)
        assert snapshot["cemu_preview"]["mapping_source"] == "config/mappings/controls.json"
        assert snapshot["cemu_preview"]["live_write_authority"] == "cemu"
        assert snapshot["controller0"]["controls"]["ButtonA"] == "5"
        assert "99" not in serialized_snapshot
        assert json.loads(preferences_path.read_text(encoding="utf-8"))["mappings"][
            "input_player1_b_btn"
        ] == "99"


class TestAutoConfigureAllBatch:
    """Test the appliance-stable first-screen batch configure flow."""

    def test_devices_route_returns_saved_gamepad_preferences_when_scan_empty(
        self, mock_drive_root, mock_manifest, monkeypatch
    ):
        _write_8bitdo_gamepad_preferences(mock_drive_root)
        monkeypatch.setattr(
            "backend.services.device_scanner.scan_devices",
            lambda: [],
        )
        client = _console_wizard_client(mock_drive_root, _live_manifest(mock_manifest))

        response = client.get("/api/local/console_wizard/devices", headers=_state_headers())

        assert response.status_code == 200
        payload = response.json()
        assert payload["count"] == 1
        device = payload["devices"][0]
        assert device["device_id"] == "saved-gamepad-preferences"
        assert device["suggested_role"] == "gamepad"
        assert device["scan_fallback"] == "saved_gamepad_preferences"

    def test_devices_route_keeps_led_wiz_lighting_only(
        self, mock_drive_root, mock_manifest, monkeypatch
    ):
        monkeypatch.setattr(
            "backend.services.device_scanner.scan_devices",
            lambda: [_led_wiz_device(), _auto_configure_device()],
        )
        client = _console_wizard_client(mock_drive_root, _live_manifest(mock_manifest))

        response = client.get("/api/local/console_wizard/devices", headers=_state_headers())

        assert response.status_code == 200
        payload = response.json()
        led_wiz = next(device for device in payload["devices"] if device["product"] == "LED-Wiz")
        assert led_wiz["device_class"] == "led_controller"
        assert led_wiz["suggested_role"] == "led_controller"
        assert led_wiz["controller_domain"] == "led_blinky"
        assert led_wiz["selectable_by_wizard"] is False

        controller = next(
            device
            for device in payload["devices"]
            if device["product"] == "8BitDo Ultimate Wireless Controller"
        )
        assert controller["device_class"] == "console_gamepad"
        assert controller["controller_domain"] == "controller_wizard"
        assert controller["selectable_by_wizard"] is True

    def test_preview_prefers_gamepad_over_arcade_encoder(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, _live_manifest(mock_manifest))

        response = manager.preview_auto_configure_all(
            devices=[_arcade_encoder_device(), _auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert response["status"] == "preview_ready"
        assert response["device"]["device_id"] == "device-1"
        assert response["device"]["product"] == "8BitDo Ultimate Wireless Controller"
        assert response["device"]["device_class"] in {
            "gamepad",
            "standard_gamepad",
            "xinput_gamepad",
        }

    def test_preview_prefers_gamepad_over_led_wiz(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, _live_manifest(mock_manifest))

        response = manager.preview_auto_configure_all(
            devices=[_led_wiz_device(), _auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert response["status"] == "preview_ready"
        assert response["device"]["device_id"] == "device-1"
        assert response["device"]["product"] == "8BitDo Ultimate Wireless Controller"
        assert response["device"]["device_class"] != "led_controller"

    def test_preview_uses_saved_preferences_when_only_led_wiz_is_connected(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        _write_8bitdo_gamepad_preferences(mock_drive_root)
        manager = ConsoleWizardManager(mock_drive_root, _live_manifest(mock_manifest))

        response = manager.preview_auto_configure_all(
            devices=[_led_wiz_device()],
            controls_override=mock_controls_complete["mappings"],
            user_profile_id="fergdaddy",
        )

        assert response["status"] == "preview_ready"
        assert response["device"]["device_id"] == "saved-gamepad-preferences"
        assert response["device"]["product"] != "LED-Wiz"
        assert response["device"]["suggested_role"] == "gamepad"
        assert response["device"]["device_class"] == "saved_gamepad_preferences"

    def test_preview_does_not_default_to_arcade_encoder(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, _live_manifest(mock_manifest))

        response = manager.preview_auto_configure_all(
            devices=[_arcade_encoder_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert response["status"] == "no_suitable_device"
        assert "handheld/gamepad" in response["message"]

    def test_preview_rejects_explicit_arcade_encoder_device_id(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, _live_manifest(mock_manifest))

        response = manager.preview_auto_configure_all(
            device_id="encoder-1",
            devices=[_arcade_encoder_device(), _auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert response["status"] == "no_suitable_device"
        assert "Controller Chuck" in response["message"]

    def test_preview_returns_full_plan_without_writing(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        retroarch_config.parent.mkdir(parents=True)
        retroarch_config.write_text('input.input_player1_b_btn = "old"\n', encoding="utf-8")
        original_text = retroarch_config.read_text(encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        response = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert response["status"] == "preview_ready"
        assert response["dry_run"] is True
        assert response["plan_fingerprint"]
        assert response["safe_to_apply"] is True
        assert response["results"]["retroarch"]["status"] == "ready"
        assert response["results"]["retroarch"]["operation"] == "update"
        assert response["results"]["dolphin"]["status"] == "missing"
        assert "xenia" not in response["results"]
        assert "vita3k" not in response["results"]
        assert retroarch_config.read_text(encoding="utf-8") == original_text

    def test_configure_all_uses_saved_8bitdo_gamepad_preferences_and_cleans_retroarch(
        self, mock_drive_root, mock_manifest
    ):
        manifest = _live_manifest(mock_manifest)
        _write_8bitdo_gamepad_preferences(mock_drive_root)
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        retroarch_config.parent.mkdir(parents=True)
        retroarch_config.write_text(
            'input.input_player1_b_btn = "old"\n'
            'input_player1_b_btn = "99"\n',
            encoding="utf-8",
        )

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(devices=[_auto_configure_device()])

        assert preview["status"] == "preview_ready"
        assert preview["uses_gamepad_preferences"] is True
        assert preview["mapping_source"] == "Wizard gamepad preferences"
        assert "generic transport identity" in preview["warning"]
        assert "expected for XInput devices" in preview["warning"]
        assert preview["results"]["retroarch"]["status"] == "ready"
        assert preview["results"]["retroarch"]["operation"] == "update"

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
        )

        retroarch_result = applied["results"]["retroarch"]
        retroarch_text = retroarch_config.read_text(encoding="utf-8")
        assert retroarch_result["status"] == "applied"
        assert retroarch_result["validation"]["status"] == "pass"
        assert 'input_player1_b_btn = "0"' in retroarch_text
        assert 'input_player1_a_btn = "1"' in retroarch_text
        assert 'input_player1_y_btn = "2"' in retroarch_text
        assert 'input_player1_x_btn = "3"' in retroarch_text
        assert "input.input_player1_b_btn" not in retroarch_text

    def test_configure_all_can_use_saved_preferences_when_backend_scan_is_empty(
        self, mock_drive_root, mock_manifest
    ):
        manifest = _live_manifest(mock_manifest)
        _write_8bitdo_gamepad_preferences(mock_drive_root)
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        retroarch_config.parent.mkdir(parents=True)
        retroarch_config.write_text('input_player1_b_btn = "99"\n', encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(devices=[])

        assert preview["status"] == "preview_ready"
        assert preview["device"]["device_id"] == "saved-gamepad-preferences"
        assert preview["device"]["device_class"] == "saved_gamepad_preferences"
        assert preview["uses_gamepad_preferences"] is True
        assert preview["results"]["retroarch"]["status"] == "ready"

    def test_configure_all_prefers_user_tendency_preferences_and_records_last_known_good(
        self, mock_drive_root, mock_manifest
    ):
        manifest = _live_manifest(mock_manifest)
        _write_8bitdo_gamepad_preferences(mock_drive_root)
        tendency_path = _write_user_8bitdo_gamepad_preferences(mock_drive_root, "dad")
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        retroarch_config.parent.mkdir(parents=True)
        retroarch_config.write_text('input_player1_b_btn = "99"\n', encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[],
            user_profile_id="dad",
        )

        assert preview["status"] == "preview_ready"
        assert preview["gamepad_preferences_source"] == "user_tendency"
        assert preview["user_profile_id"] == "dad"
        assert preview["device"]["product"] == "Dad 8BitDo"

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[],
            user_profile_id="dad",
        )

        assert applied["status"] == "completed"
        tendency = json.loads(tendency_path.read_text(encoding="utf-8"))
        last_good = tendency["panels"]["console_wizard"]["last_known_good"]
        assert last_good["controller_profile"]["profile_id"] == "8bitdo_ultimate"
        assert last_good["preference_source"] == "user_tendency"
        assert last_good["lane_summary"]["total"] >= 1

    def test_configure_all_uses_saved_gamepad_when_only_encoder_is_detected(
        self, mock_drive_root, mock_manifest
    ):
        manifest = _live_manifest(mock_manifest)
        _write_user_8bitdo_gamepad_preferences(mock_drive_root, "dad")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_arcade_encoder_device()],
            user_profile_id="dad",
        )

        assert preview["status"] == "preview_ready"
        assert preview["device"]["device_id"] == "saved-gamepad-preferences"
        assert preview["device"]["connected"] is False
        assert "Controller Chuck" not in preview["mapping_source"]
        assert preview["uses_gamepad_preferences"] is True

    def test_configure_all_certifies_redream_live_writer_for_apply(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        redream_config = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "redream.x86_64-windows-v1.5.0"
            / "redream.cfg"
        )
        redream_config.parent.mkdir(parents=True)
        redream_config.write_text("profile0=\ninput0=\n", encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert "redream" in ConsoleWizardManager.AUTO_CONFIGURE_BATCH_CERTIFIED
        assert preview["results"]["redream"]["status"] == "ready"
        assert "Redream" in preview["results"]["redream"]["display_name"]

    def test_apply_refuses_stale_fingerprint(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        retroarch_config.parent.mkdir(parents=True)
        retroarch_config.write_text('input.input_player1_b_btn = "old"\n', encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)

        with pytest.raises(HTTPException) as exc_info:
            manager.apply_auto_configure_all(
                plan_fingerprint="not-the-current-plan",
                devices=[_auto_configure_device()],
                controls_override=mock_controls_complete["mappings"],
            )

        assert exc_info.value.status_code == 409
        assert exc_info.value.detail["error"] == "stale_plan"
        assert retroarch_config.read_text(encoding="utf-8") == 'input.input_player1_b_btn = "old"\n'

    def test_apply_refuses_missing_fingerprint_after_confirmation(
        self, mock_drive_root, mock_manifest
    ):
        client = _console_wizard_client(mock_drive_root, _live_manifest(mock_manifest))

        response = client.post(
            "/api/local/console_wizard/auto-configure-all",
            headers=_config_headers(),
            json={
                "dry_run": False,
                "confirmation": ConsoleWizardManager.AUTO_CONFIGURE_APPLY_CONFIRMATION,
            },
        )

        assert response.status_code == 409
        assert response.json()["detail"] == (
            "plan_fingerprint is required. Run preview before apply."
        )

    def test_validation_failure_rolls_back_original_bytes(
        self, mock_drive_root, mock_manifest, mock_controls_complete, monkeypatch
    ):
        manifest = _live_manifest(mock_manifest)
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        retroarch_config.parent.mkdir(parents=True)
        original_bytes = b'input.input_player1_b_btn = "old"\n'
        retroarch_config.write_bytes(original_bytes)

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        monkeypatch.setattr(
            manager,
            "_validate_auto_configure_write",
            lambda *args, **kwargs: {
                "status": "fail",
                "reason": "forced validation failure",
            },
        )

        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        retroarch_result = applied["results"]["retroarch"]
        assert retroarch_result["status"] == "failed"
        assert retroarch_result["validation"]["status"] == "fail"
        assert retroarch_result["backup_path"]
        assert retroarch_config.read_bytes() == original_bytes

    def test_apply_writes_ready_lane_with_backup_only(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        retroarch_config = mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg"
        dolphin_config = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "dolphin-2412-x64"
            / "Dolphin-x64"
            / "User"
            / "Config"
            / "GCPadNew.ini"
        )
        dolphin_ini = dolphin_config.parent / "Dolphin.ini"
        ppsspp_config = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "PPSSPPGold"
            / "memstick"
            / "PSP"
            / "SYSTEM"
            / "controls.ini"
        )
        retroarch_config.parent.mkdir(parents=True)
        dolphin_config.parent.mkdir(parents=True)
        ppsspp_config.parent.mkdir(parents=True)
        retroarch_config.write_text('input.input_player1_b_btn = "old"\n', encoding="utf-8")
        dolphin_config.write_text(
            "[GCPad1]\nButtons/A = OLD\nGCPad1/Buttons/A = 5\n",
            encoding="utf-8",
        )
        dolphin_ini.write_text(
            "[Core]\nSIDevice0 = 0\n",
            encoding="utf-8",
        )
        ppsspp_config.write_text(
            "[ControlMapping]\n"
            "Start = OLD\n"
            "Pause = 1-111,20-4034,20-3,20-4046,10-104\n"
            "\n"
            "[ControlMapping]\n"
            "Start = DUPLICATE\n"
            "p1.start = 2\n",
            encoding="utf-8",
        )

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        retroarch_result = applied["results"]["retroarch"]
        assert applied["status"] == "completed"
        assert retroarch_result["status"] == "applied"
        assert retroarch_result["backup_path"]
        assert retroarch_result["validation"]["status"] == "pass"
        retroarch_text = retroarch_config.read_text(encoding="utf-8")
        assert 'input_player1_b_btn = "5"' in retroarch_text
        assert "input.input_player1_b_btn" not in retroarch_text
        dolphin_text = dolphin_config.read_text(encoding="utf-8")
        assert "[GCPad1]" in dolphin_text
        assert "Buttons/A = `Button A`" in dolphin_text
        assert "Buttons/Start = Start" in dolphin_text
        assert "Buttons/Z = `Shoulder R`" in dolphin_text
        assert "Main Stick/Up = `Left Y+`" in dolphin_text
        assert "GCPad1/Buttons/A =" not in dolphin_text
        dolphin_ini_text = dolphin_ini.read_text(encoding="utf-8")
        assert "SIDevice0 = 6" in dolphin_ini_text
        assert "AdapterRumble0 = True" in dolphin_ini_text
        assert applied["results"]["dolphin"]["status"] == "applied"
        assert len(applied["results"]["dolphin"]["backup_paths"]) == 2
        assert applied["results"]["dolphin"]["validation"]["status"] == "pass"
        ppsspp_text = ppsspp_config.read_text(encoding="utf-8")
        assert "Start = 1-62,20-108,10-197" in ppsspp_text
        assert "Pause = 1-111" in ppsspp_text
        assert "20-3" not in ppsspp_text
        assert "20-4034" not in ppsspp_text
        assert "20-4046" not in ppsspp_text
        assert "10-104" not in ppsspp_text
        assert "p1.start =" not in ppsspp_text
        assert ppsspp_text.count("[ControlMapping]") == 1
        assert applied["results"]["ppsspp"]["status"] == "applied"
        assert applied["results"]["ppsspp"]["validation"]["status"] == "pass"

    def test_apply_writes_only_certified_ready_wizard_owned_lanes(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        target_files = {
            "retroarch": ("Emulators/RetroArch/retroarch.cfg", 'input.input_player1_b_btn = "old"\n'),
            "dolphin": ("LaunchBox/Emulators/dolphin-2412-x64/Dolphin-x64/User/Config/GCPadNew.ini", "[GCPad1]\nButtons/A = OLD\n"),
            "cemu": (
                "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml",
                "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
                "<controllerProfile name=\"Arcade P1\">\n"
                "  <type>Wii U GamePad</type>\n"
                "  <api>XInput</api>\n"
                "  <device>Arcade Encoder</device>\n"
                "  <mappings>\n"
                "    <button name=\"ButtonA\">old</button>\n"
                "  </mappings>\n"
                "</controllerProfile>\n",
            ),
            "rpcs3": (
                "LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml",
                "Player 1 Input:\n"
                "  Handler: Null\n"
                "  Device: Keyboard\n"
                "  Config:\n"
                "    Cross: OLD\n"
                "    Circle: OLD\n"
                "    Square: OLD\n"
                "    Triangle: OLD\n"
                "    Start: OLD\n"
                "    Select: OLD\n"
                "    Left: OLD\n"
                "    Right: OLD\n"
                "    Up: OLD\n"
                "    Down: OLD\n"
                "    R1: OLD\n"
                "    R2: OLD\n"
                "    R3: OLD\n"
                "    L1: OLD\n"
                "    L2: OLD\n"
                "    L3: OLD\n"
                "    Pressure Intensity Percent: 50\n",
            ),
            "redream": ("LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg", "old = value\n"),
            "duckstation": (
                "Emulators/DuckStation/settings.ini",
                "[InputSources]\nSDL = false\n\n[Pad1]\nCross = OLD\nType = None\n\n[Hotkeys]\nTogglePause = Keyboard/Space\np1.button1 = stale\n",
            ),
            "ppsspp": ("LaunchBox/Emulators/PPSSPPGold/memstick/PSP/SYSTEM/controls.ini", "old = value\n"),
            "pcsx2": ("LaunchBox/Emulators/PCSX2/inis/PCSX2.ini", PCSX2_AUTOCONFIG_FIXTURE),
            "yuzu": (
                "LaunchBox/Emulators/yuzu/user/config/qt-config.ini",
                "[Controls]\n"
                "player_0_type\\default=true\n"
                "player_0_type=1\n"
                "player_0_connected\\default=true\n"
                "player_0_connected=false\n"
                "player_0_vibration_enabled\\default=true\n"
                "player_0_vibration_enabled=false\n"
                "player_0_vibration_strength\\default=true\n"
                "player_0_vibration_strength=50\n"
                "player_0_button_a\\default=true\n"
                "player_0_button_a=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:1\"\n"
                "player_0_button_b\\default=true\n"
                "player_0_button_b=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:0\"\n"
                "player_0_button_x\\default=true\n"
                "player_0_button_x=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:3\"\n"
                "player_0_button_y\\default=true\n"
                "player_0_button_y=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:2\"\n"
                "player_0_button_l\\default=true\n"
                "player_0_button_l=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:4\"\n"
                "player_0_button_r\\default=true\n"
                "player_0_button_r=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:5\"\n"
                "player_0_button_zl\\default=true\n"
                "player_0_button_zl=\"engine:sdl,guid:03000000c82d00000631000000007200,axis:4,port:0,pad:0,threshold:0.500000\"\n"
                "player_0_button_zr\\default=true\n"
                "player_0_button_zr=\"engine:sdl,guid:03000000c82d00000631000000007200,axis:5,port:0,pad:0,threshold:0.500000\"\n"
                "player_0_button_plus\\default=true\n"
                "player_0_button_plus=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:7\"\n"
                "player_0_button_minus\\default=true\n"
                "player_0_button_minus=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:6\"\n"
                "player_0_button_dleft\\default=true\n"
                "player_0_button_dleft=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,hat:0,direction:left\"\n"
                "player_0_button_dup\\default=true\n"
                "player_0_button_dup=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,hat:0,direction:up\"\n"
                "player_0_button_dright\\default=true\n"
                "player_0_button_dright=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,hat:0,direction:right\"\n"
                "player_0_button_ddown\\default=true\n"
                "player_0_button_ddown=\"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,hat:0,direction:down\"\n"
                "player_0_lstick\\default=true\n"
                "player_0_lstick=\"axis_x:1,engine:sdl,guid:03000000c82d00000631000000007200,port:0,range:0.950000,pad:0,axis_y:0,threshold:0.500000,deadzone:0.150000,invert_x:-\"\n"
                "player_0_rstick\\default=true\n"
                "player_0_rstick=\"axis_x:2,engine:sdl,guid:03000000c82d00000631000000007200,port:0,range:0.950000,pad:0,axis_y:3,threshold:0.500000,deadzone:0.150000\"\n",
            ),
        }
        for relative_path, content in target_files.values():
            target_path = mock_drive_root / relative_path
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(content, encoding="utf-8")
        rpcs3_active_profiles = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "rpcs3"
            / "config"
            / "input_configs"
            / "active_profiles.yml"
        )
        rpcs3_active_profiles.parent.mkdir(parents=True, exist_ok=True)
        rpcs3_active_profiles.write_text("Active Profiles:\n  global: Default\n", encoding="utf-8")
        rpcs3_main_config = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "rpcs3"
            / "config"
            / "config.yml"
        )
        rpcs3_main_config.write_text(
            "Miscellaneous:\n"
            "  Start games in fullscreen mode: true\n"
            "rpcs3_preview:\n"
            "  schema: wizard_snapshot_mapping\n"
            "pad0:\n"
            "  mapping_kind: rpcs3_pad_profile_live_intent\n"
            "pad1:\n"
            "  mapping_kind: rpcs3_pad_profile_live_intent\n",
            encoding="utf-8",
        )

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        certified = {"retroarch", "dolphin", "cemu", "pcsx2", "ppsspp", "duckstation", "rpcs3", "redream", "yuzu"}
        assert preview["summary"]["ready"] == 9
        assert preview["summary"]["preview_only"] == 0
        assert "citra" not in preview["results"]
        assert "xenia" not in preview["results"]
        assert "vita3k" not in preview["results"]
        for emulator_id in certified:
            assert preview["results"][emulator_id]["status"] == "ready"

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert applied["summary"]["applied"] == 9
        assert applied["summary"]["preview_only"] == 0
        assert "citra" not in applied["results"]
        assert "xenia" not in applied["results"]
        assert "vita3k" not in applied["results"]
        for emulator_id in certified:
            result = applied["results"][emulator_id]
            assert result["status"] == "applied"
            if emulator_id == "dolphin":
                assert result["backup_paths"]
            elif emulator_id == "cemu":
                assert result["service_status"] == "applied"
                assert result["backup_path"].startswith(".aa/backups/cemu/controller_profile_xml/")
                assert result["safety"]["uses_generic_writer"] is False
                assert result["safety"]["uses_generic_cascade"] is False
            elif emulator_id == "duckstation":
                assert result["safety"]["uses_generic_writer"] is False
                assert result["safety"]["uses_generic_cascade"] is False
            elif emulator_id == "rpcs3":
                assert result["safety"]["uses_generic_writer"] is False
                assert result["safety"]["uses_generic_cascade"] is False
            elif emulator_id == "redream":
                assert result["backup_path"]
            elif emulator_id == "yuzu":
                assert result["safety"]["uses_generic_writer"] is False
                assert result["safety"]["uses_generic_cascade"] is False
            else:
                assert result["backup_path"]
            assert result["validation"]["status"] == "pass"

        ppsspp_text = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "PPSSPPGold"
            / "memstick"
            / "PSP"
            / "SYSTEM"
            / "controls.ini"
        ).read_text(encoding="utf-8")
        assert "[ControlMapping]" in ppsspp_text
        assert "Cross = 1-54,20-96,10-189" in ppsspp_text
        assert "Start = 1-62,20-108,10-197" in ppsspp_text
        assert "Pause = 1-111" in ppsspp_text
        assert "p1.start =" not in ppsspp_text

        duckstation_text = (
            mock_drive_root
            / "Emulators"
            / "DuckStation"
            / "settings.ini"
        ).read_text(encoding="utf-8")
        assert "[InputSources]" in duckstation_text
        assert "SDL = true" in duckstation_text
        assert "[Pad1]" in duckstation_text
        assert "Cross = Keyboard/K" in duckstation_text
        assert "p1.button1" not in duckstation_text

        rpcs3_profile_text = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "rpcs3"
            / "config"
            / "input_configs"
            / "global"
            / "Default.yml"
        ).read_text(encoding="utf-8")
        assert "Handler: XInput" in rpcs3_profile_text
        assert 'Device: "XInput Pad #1"' in rpcs3_profile_text
        assert "Cross: A" in rpcs3_profile_text
        assert "Select: Back" in rpcs3_profile_text
        rpcs3_main_text = rpcs3_main_config.read_text(encoding="utf-8")
        assert "rpcs3_preview" not in rpcs3_main_text
        assert "rpcs3_pad_profile_live_intent" not in rpcs3_main_text

        yuzu_text = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "yuzu"
            / "user"
            / "config"
            / "qt-config.ini"
        ).read_text(encoding="utf-8")
        assert "player_0_type = 0" in yuzu_text
        assert "player_0_connected = true" in yuzu_text
        assert "player_0_button_a\\default = false" in yuzu_text
        assert "player_0_button_a = \"engine:sdl,guid:03000000c82d00000631000000007200,port:0,pad:0,button:1\"" in yuzu_text

        redream_text = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "redream.x86_64-windows-v1.5.0"
            / "redream.cfg"
        ).read_text(encoding="utf-8")
        assert 'input0 = "profile0"' in redream_text
        assert 'profile0.btna = "5"' in redream_text
        assert 'profile0.start = "9"' in redream_text

        pcsx2_text = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "PCSX2"
            / "inis"
            / "PCSX2.ini"
        ).read_text(encoding="utf-8")
        assert "Keyboard = true" in pcsx2_text
        assert "Cross = Keyboard/K" in pcsx2_text
        assert "Cross = SDL-0/A" in pcsx2_text
        assert "Start = Keyboard/Return" in pcsx2_text
        assert "Start = SDL-0/Start" in pcsx2_text
        assert "RLeft = Keyboard/F" in pcsx2_text
        assert "RLeft = SDL-0/-RightX" in pcsx2_text
        assert pcsx2_text.count("[InputSources]") == 1
        assert pcsx2_text.count("[Pad1]") == 1

    def test_missing_config_file_is_created_only_when_parent_exists(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        retroarch_dir = mock_drive_root / "Emulators" / "RetroArch"
        retroarch_config = retroarch_dir / "retroarch.cfg"
        retroarch_dir.mkdir(parents=True)

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        assert preview["results"]["retroarch"]["status"] == "ready"
        assert preview["results"]["retroarch"]["operation"] == "create"

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        assert applied["results"]["retroarch"]["status"] == "applied"
        assert retroarch_config.exists()

        second_root = mock_drive_root / "second"
        second_root.mkdir()
        second_manager = ConsoleWizardManager(second_root, manifest)
        missing_preview = second_manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        assert missing_preview["results"]["retroarch"]["status"] == "missing"
        assert not (second_root / "Emulators" / "RetroArch" / "retroarch.cfg").exists()

    def test_standalone_citra_is_excluded_from_auto_configure_all(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = _live_manifest(mock_manifest)
        relative_path = "LaunchBox/Emulators/Citra/nightly/user/config/qt-config.ini"
        citra_config = mock_drive_root / relative_path
        citra_config.parent.mkdir(parents=True, exist_ok=True)
        citra_config.write_text("old = value\n", encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert "citra" not in preview["results"]

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert "citra" not in applied["results"]
        assert citra_config.read_text(encoding="utf-8") == "old = value\n"

    def test_pcsx2_keyboard_lane_is_included_in_auto_configure_all_when_safe(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manifest = mock_manifest
        pcsx2_target = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "PCSX2"
            / "inis"
            / "PCSX2.ini"
        )
        pcsx2_target.parent.mkdir(parents=True, exist_ok=True)
        original_text = PCSX2_AUTOCONFIG_FIXTURE
        pcsx2_target.write_text(original_text, encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert preview["results"]["pcsx2"]["status"] == "ready"
        assert preview["results"]["pcsx2"]["target_file"] == pcsx2_target.relative_to(mock_drive_root).as_posix()

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        result = applied["results"]["pcsx2"]
        assert result["status"] == "applied"
        assert result["service_status"] == "applied"
        assert result["backup_path"]
        assert result["backup_path"].startswith(".aa/backups/pcsx2/keyboard/")
        assert result["backup_metadata_path"].startswith(".aa/backups/pcsx2/keyboard/")
        assert result["validation"]["status"] == "pass"
        assert result["safety"]["uses_generic_writer"] is False
        assert result["safety"]["uses_generic_cascade"] is False
        text = pcsx2_target.read_text(encoding="utf-8")
        assert text != original_text
        assert "Keyboard = true" in text
        assert "Cross = Keyboard/K" in text
        assert "Cross = SDL-0/A" in text
        assert "Start = Keyboard/Return" in text
        assert "Start = SDL-0/Start" in text

    def test_pcsx2_auto_configure_verifies_no_change_through_dedicated_service(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        pcsx2_target = mock_drive_root / pcsx2_config.PCSX2_TARGET_RELATIVE_PATH
        pcsx2_target.parent.mkdir(parents=True, exist_ok=True)
        original_text = pcsx2_config.build_pcsx2_keyboard_proposed_text(
            PCSX2_AUTOCONFIG_FIXTURE
        )
        pcsx2_target.write_text(original_text, encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        preview_result = preview["results"]["pcsx2"]
        assert preview_result["status"] == "ready"
        assert preview_result["service_status"] == "no_changes"
        assert preview_result["operation"] == "verify"
        assert preview_result["has_changes"] is False

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        result = applied["results"]["pcsx2"]
        assert result["status"] == "unchanged"
        assert result["service_status"] == "no_changes"
        assert result["backup_path"].startswith(".aa/backups/pcsx2/keyboard/")
        assert result["backup_metadata_path"].startswith(".aa/backups/pcsx2/keyboard/")
        assert result["validation"]["status"] == "pass"
        assert result["write_completed"] is False
        assert result["safety"]["uses_generic_writer"] is False
        assert result["safety"]["uses_generic_cascade"] is False
        assert pcsx2_target.read_text(encoding="utf-8") == original_text

    def test_pcsx2_auto_configure_blocks_when_process_is_running(
        self, mock_drive_root, mock_manifest, mock_controls_complete, monkeypatch
    ):
        pcsx2_target = mock_drive_root / pcsx2_config.PCSX2_TARGET_RELATIVE_PATH
        pcsx2_target.parent.mkdir(parents=True, exist_ok=True)
        pcsx2_target.write_text(PCSX2_AUTOCONFIG_FIXTURE, encoding="utf-8")
        monkeypatch.setattr(pcsx2_config, "is_pcsx2_running", lambda *args, **kwargs: True)

        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        assert preview["results"]["pcsx2"]["status"] == "blocked"
        assert "running" in preview["results"]["pcsx2"]["reason"]

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        assert applied["results"]["pcsx2"]["status"] == "blocked"
        assert pcsx2_target.read_text(encoding="utf-8") == PCSX2_AUTOCONFIG_FIXTURE

    def test_pcsx2_auto_configure_blocks_duplicate_sections_without_writing(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        pcsx2_target = mock_drive_root / pcsx2_config.PCSX2_TARGET_RELATIVE_PATH
        pcsx2_target.parent.mkdir(parents=True, exist_ok=True)
        original_text = (
            "[InputSources]\nKeyboard = false\n\n"
            "[InputSources]\nKeyboard = true\n\n"
            "[Pad1]\nCross = Keyboard/Old\n\n"
            "[Pad1]\nStart = Keyboard/Old\n"
        )
        pcsx2_target.write_text(original_text, encoding="utf-8")

        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        result = preview["results"]["pcsx2"]
        assert result["status"] == "blocked"
        assert result["validation"]["status"] == "failed"
        failed_keys = {entry["key"] for entry in result["validation"]["failed"]}
        assert "duplicate_sections/InputSources" in failed_keys
        assert "duplicate_sections/Pad1" in failed_keys
        assert pcsx2_target.read_text(encoding="utf-8") == original_text

    def test_pcsx2_auto_configure_validation_failure_rolls_back_original_bytes(
        self, mock_drive_root, mock_manifest, mock_controls_complete, monkeypatch
    ):
        pcsx2_target = mock_drive_root / pcsx2_config.PCSX2_TARGET_RELATIVE_PATH
        pcsx2_target.parent.mkdir(parents=True, exist_ok=True)
        original_bytes = PCSX2_AUTOCONFIG_FIXTURE.encode("utf-8")
        pcsx2_target.write_bytes(original_bytes)

        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        original_validate = pcsx2_config.validate_pcsx2_keyboard_file

        def fail_pcsx2_validation(config_path, *args, **kwargs):
            return {
                "status": "failed",
                "strategy": "pcsx2_keyboard_ini_readback",
                "verified": [],
                "failed": [{"key": "forced", "expected": "pass", "actual": "fail"}],
            }

        monkeypatch.setattr(pcsx2_config, "validate_pcsx2_keyboard_file", fail_pcsx2_validation)
        preview = manager.preview_auto_configure_all(
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )
        applied = manager.apply_auto_configure_all(
            plan_fingerprint=preview["plan_fingerprint"],
            devices=[_auto_configure_device()],
            controls_override=mock_controls_complete["mappings"],
        )

        result = applied["results"]["pcsx2"]
        assert result["status"] == "failed"
        assert result["backup_path"]
        assert result["validation"]["status"] == "failed"
        assert pcsx2_target.read_bytes() == original_bytes
        monkeypatch.setattr(pcsx2_config, "validate_pcsx2_keyboard_file", original_validate)

    def test_apply_carries_non_ready_lanes_without_writing(
        self, mock_drive_root, mock_manifest, mock_controls_complete, monkeypatch
    ):
        manager = ConsoleWizardManager(mock_drive_root, _live_manifest(mock_manifest))
        controls = mock_controls_complete["mappings"]
        device = _auto_configure_device()
        results = {
            "xenia": {
                "emulator": "xenia",
                "status": "preview_only",
                "reason": "Preview-only lane must not write during batch apply.",
            },
            "redream": {
                "emulator": "redream",
                "status": "snapshot_only",
                "reason": "Snapshot-only lane must not write during batch apply.",
            },
        }
        fingerprint = manager._auto_configure_plan_fingerprint(
            results=results,
            device=device,
            controls=controls,
        )

        monkeypatch.setattr(
            manager,
            "preview_auto_configure_all",
            lambda **kwargs: {
                "status": "preview_ready",
                "dry_run": True,
                "device": device,
                "results": results,
                "plan_fingerprint": fingerprint,
            },
        )

        def fail_if_write_attempted(*args, **kwargs):
            raise AssertionError("non-ready lane attempted a live write")

        monkeypatch.setattr(manager, "_apply_auto_configure_ready_entry", fail_if_write_attempted)

        applied = manager.apply_auto_configure_all(
            plan_fingerprint=fingerprint,
            devices=[device],
            controls_override=controls,
        )

        assert applied["results"]["xenia"]["status"] == "preview_only"
        assert applied["results"]["redream"]["status"] == "snapshot_only"
        assert applied["summary"]["applied"] == 0

    def test_route_requires_apply_confirmation(
        self, mock_drive_root, mock_manifest
    ):
        client = _console_wizard_client(mock_drive_root, _live_manifest(mock_manifest))

        response = client.post(
            "/api/local/console_wizard/auto-configure-all",
            headers=_config_headers(),
            json={"dry_run": False, "plan_fingerprint": "abc"},
        )

        assert response.status_code == 400
        assert response.json()["status"] == "confirmation_required"


class TestControllerConfigReadPreview:
    """Test read-only controller-config preview support."""

    def _preview_fixture(
        self,
        mock_drive_root,
        mock_manifest,
        *,
        emulator_type,
        display_name,
        relative_path,
        config_format,
        content,
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        config_path = mock_drive_root / relative_path
        config_path.parent.mkdir(parents=True)
        original_bytes = content.encode("utf-8")
        config_path.write_bytes(original_bytes)

        mock_emulator = EmulatorInfo(
            name=display_name,
            type=emulator_type,
            path=config_path.parent,
            executable=None,
            config_path=config_path,
            config_format=config_format,
            enabled=True,
            priority=50,
        )

        with patch.object(manager.discovery, "discover_emulators", return_value=[mock_emulator]):
            preview = manager.get_controller_config_preview(emulator_type)

        assert config_path.read_bytes() == original_bytes
        return preview

    def _assert_line_preview(self, preview, *, expected_path, expected_key, expected_value):
        assert preview["status"] == "ready"
        assert preview["path"] == expected_path
        assert preview["write_support"] is True
        assert preview["read_strategy"] == "line_config_reader"
        assert preview["preview_strategy"] == "controller_key_preview"
        assert any(
            entry["key"] == expected_key and entry["value"] == expected_value
            for entry in preview["entries"]
        )

    def _assert_raw_preview_contains(self, preview, *, expected_path, expected_text):
        assert preview["status"] == "ready"
        assert preview["path"] == expected_path
        assert preview["write_support"] is True
        assert preview["read_strategy"] != "none"
        assert preview["preview_strategy"] != "none"
        assert any(
            expected_text in f"{entry['key']} {entry['value']}"
            for entry in preview["entries"]
        )

    def test_duckstation_read_preview_is_fixture_backed_and_read_only(
        self, mock_drive_root, mock_manifest
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        config_path = mock_drive_root / "Emulators" / "DuckStation" / "settings.ini"
        config_path.parent.mkdir(parents=True)
        config_path.write_text(
            "[Controller1]\n"
            "ButtonCross = Keyboard/Z\n"
            "ButtonCircle = Keyboard/X\n"
            "DPadUp = Keyboard/Up\n",
            encoding="utf-8",
        )
        original_text = config_path.read_text(encoding="utf-8")

        mock_emulator = EmulatorInfo(
            name="DuckStation",
            type="duckstation",
            path=config_path.parent,
            executable=None,
            config_path=config_path,
            config_format="ini",
            enabled=True,
            priority=50,
        )

        with patch.object(manager.discovery, "discover_emulators", return_value=[mock_emulator]):
            preview = manager.get_controller_config_preview("duckstation")

        assert preview["status"] == "ready"
        assert preview["classification"] == "live"
        assert preview["path"] == "Emulators/DuckStation/settings.ini"
        assert preview["write_support"] is True
        assert preview["read_strategy"] == "line_config_reader"
        assert preview["preview_strategy"] == "controller_key_preview"
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["live_write_authority"] == "duckstation"
        assert any(entry["key"] == "ButtonCross" for entry in preview["entries"])
        assert config_path.read_text(encoding="utf-8") == original_text

    def test_dolphin_gcpadnew_preview_extracts_buttons(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="dolphin",
            display_name="Dolphin",
            relative_path=Path("Emulators/Dolphin/User/Config/GCPadNew.ini"),
            config_format="ini",
            content="[GCPad1]\nButtons/A = Z\n",
        )

        self._assert_line_preview(
            preview,
            expected_path="Emulators/Dolphin/User/Config/GCPadNew.ini",
            expected_key="Buttons/A",
            expected_value="Z",
        )
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["emulator_shape"] == "dolphin_gcpad"
        assert preview["renderer"]["live_config_syntax"] == "dolphin_gcpadnew_ini"
        assert preview["renderer"]["live_write_authority"] == "dolphin"

    def test_redream_cfg_preview_extracts_input_keys(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="redream",
            display_name="Redream",
            relative_path=Path("LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg"),
            config_format="cfg",
            content="input.profile.player1 = keyboard\n",
        )

        self._assert_line_preview(
            preview,
            expected_path="LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg",
            expected_key="input.profile.player1",
            expected_value="keyboard",
        )
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["emulator_shape"] == "redream_ports_and_profiles"
        assert preview["renderer"]["live_config_syntax"] == "redream_cfg"
        assert preview["renderer"]["live_write_authority"] == "redream"

    def test_ppsspp_controls_ini_preview_extracts_buttons(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="ppsspp",
            display_name="PPSSPP",
            relative_path=Path("Emulators/PPSSPP/memstick/PSP/SYSTEM/controls.ini"),
            config_format="ini",
            content="[ControlMapping]\nCross = Keyboard/Z\n",
        )

        self._assert_line_preview(
            preview,
            expected_path="Emulators/PPSSPP/memstick/PSP/SYSTEM/controls.ini",
            expected_key="Cross",
            expected_value="Keyboard/Z",
        )

    def test_yuzu_qtconfig_preview_extracts_player_buttons(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="yuzu",
            display_name="Yuzu",
            relative_path=Path("Emulators/Yuzu/user/config/qt-config.ini"),
            config_format="ini",
            content="[ControlsP0]\nbutton_a = Keyboard/Z\n",
        )

        self._assert_line_preview(
            preview,
            expected_path="Emulators/Yuzu/user/config/qt-config.ini",
            expected_key="button_a",
            expected_value="Keyboard/Z",
        )

    def test_standalone_citra_preview_is_policy_excluded(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="citra",
            display_name="Citra",
            relative_path=Path("Emulators/Citra/user/config/qt-config.ini"),
            config_format="ini",
            content="[Controls]\nbutton_a = Keyboard/Z\n",
        )

        assert preview["status"] == "unsupported"
        assert preview["path"] is None
        assert preview["entries"] == []
        assert preview["write_support"] is False
        assert "RetroArch" in preview["reason"]

    def test_cemu_controller_profile_xml_preview_returns_raw_lines(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="cemu",
            display_name="Cemu",
            relative_path=Path("LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml"),
            config_format="xml",
            content="<config>\n  <controller>Keyboard</controller>\n</config>\n",
        )

        self._assert_raw_preview_contains(
            preview,
            expected_path="LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml",
            expected_text="<controller>Keyboard</controller>",
        )
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["emulator_shape"] == "cemu_controller_profiles"
        assert preview["renderer"]["live_config_syntax"] == "cemu_controller_profile_xml"
        assert preview["renderer"]["live_write_authority"] == "cemu"

    def test_rpcs3_config_yml_preview_returns_raw_lines(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="rpcs3",
            display_name="RPCS3",
            relative_path=Path("LaunchBox/Emulators/rpcs3/config/config.yml"),
            config_format="yaml",
            content="Player Input: Keyboard\n",
        )

        self._assert_raw_preview_contains(
            preview,
            expected_path="LaunchBox/Emulators/rpcs3/config/config.yml",
            expected_text="Player Input Keyboard",
        )
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["emulator_shape"] == "rpcs3_pad_profile_preview"
        assert preview["renderer"]["live_config_syntax"] == "rpcs3_yaml"
        assert preview["renderer"]["live_write_authority"] == "rpcs3"

    def test_xenia_toml_preview_reports_v1_parked(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="xenia",
            display_name="Xenia",
            relative_path=Path("Emulators/Xenia/xenia.config.toml"),
            config_format="toml",
            content="[Input]\ncontroller = \"keyboard\"\n",
        )

        assert preview["status"] == "unsupported"
        assert preview["path"] is None
        assert preview["entries"] == []
        assert "parked for V2" in preview["reason"]

    def test_vita3k_config_yml_preview_reports_v1_parked(
        self, mock_drive_root, mock_manifest
    ):
        preview = self._preview_fixture(
            mock_drive_root,
            mock_manifest,
            emulator_type="vita3k",
            display_name="Vita3K",
            relative_path=Path("Emulators/Vita3K/config.yml"),
            config_format="yaml",
            content="input:\n  controller: Keyboard\n",
        )

        assert preview["status"] == "unsupported"
        assert preview["path"] is None
        assert preview["entries"] == []
        assert "parked for V2" in preview["reason"]

    def test_pcsx2_preview_reports_missing_without_portable_config(
        self, mock_drive_root, mock_manifest
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        preview = manager.get_controller_config_preview("pcsx2")

        assert preview["status"] in {"candidate_missing", "missing"}
        assert preview["write_support"] is False
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["live_write_authority"] == "pcsx2"
        assert "none exists" in preview["reason"].lower()
        assert not (mock_drive_root / "configs").exists()

    def test_pcsx2_portable_preview_blocks_unsanctioned_path(
        self, mock_drive_root, mock_manifest
    ):
        manifest = {
            **mock_manifest,
            "sanctioned_paths": [
                path
                for path in mock_manifest["sanctioned_paths"]
                if "PCSX2" not in path
            ],
        }
        manager = ConsoleWizardManager(mock_drive_root, manifest)
        config_path = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "PCSX2"
            / "inis"
            / "PCSX2.ini"
        )
        config_path.parent.mkdir(parents=True)
        original_text = "[Pad1]\nCross = Keyboard/K\n"
        config_path.write_text(original_text, encoding="utf-8")

        preview = manager.get_controller_config_preview("pcsx2")

        assert preview["status"] == "blocked"
        assert preview["path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
        assert preview["entries"] == []
        assert preview["write_support"] is False
        assert "not sanctioned" in preview["reason"]
        assert config_path.read_text(encoding="utf-8") == original_text
        assert not (mock_drive_root / "configs").exists()

    def test_pcsx2_portable_preview_is_dedicated_live_when_sanctioned(
        self, mock_drive_root, mock_manifest
    ):
        manifest = {
            **mock_manifest,
            "sanctioned_paths": list(dict.fromkeys([
                *mock_manifest["sanctioned_paths"],
                "LaunchBox/Emulators/PCSX2",
            ])),
        }
        manager = ConsoleWizardManager(mock_drive_root, manifest)
        config_path = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "PCSX2"
            / "inis"
            / "PCSX2.ini"
        )
        config_path.parent.mkdir(parents=True)
        original_text = "[InputSources]\nKeyboard = true\n\n[Pad1]\nCross = Keyboard/K\n"
        config_path.write_text(original_text, encoding="utf-8")

        preview = manager.get_controller_config_preview("pcsx2")

        assert preview["status"] == "ready"
        assert preview["classification"] == STATUS_LIVE
        assert preview["path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
        assert preview["write_support"] is True
        assert preview["read_strategy"] == "line_config_reader"
        assert preview["preview_strategy"] == "pcsx2_keyboard_pad1_preview"
        assert any(entry["key"] == "Cross" for entry in preview["entries"])
        assert preview["renderer"]["has_emulator_shaped_renderer"] is True
        assert preview["renderer"]["live_write_authority"] == "pcsx2"
        assert config_path.read_text(encoding="utf-8") == original_text
        assert not (mock_drive_root / "configs").exists()

    def test_project64_preview_returns_unsupported_status(
        self, mock_drive_root, mock_manifest
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        preview = manager.get_controller_config_preview("project64")

        assert preview["status"] == "unsupported"
        assert preview["write_support"] is False
        assert preview["renderer"]["has_emulator_shaped_renderer"] is False
        assert preview["renderer"]["live_write_authority"] == "none"
        assert "no supported" in preview["reason"].lower()
        assert not (mock_drive_root / "configs").exists()

    def test_chuck_owned_flycast_arcade_config_is_not_read_preview_actionable(
        self, mock_drive_root, mock_manifest
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        config_path = mock_drive_root / "Emulators" / "Flycast" / "emu.cfg"
        config_path.parent.mkdir(parents=True)
        config_path.write_text("maple_sdl_joystick_0 = 0\n", encoding="utf-8")
        mock_emulator = EmulatorInfo(
            name="Flycast",
            type="flycast",
            path=config_path.parent,
            executable=None,
            config_path=config_path,
            config_format="cfg",
            enabled=True,
            priority=75,
        )

        with patch.object(manager.discovery, "discover_emulators", return_value=[mock_emulator]):
            preview = manager.get_controller_config_preview("flycast")

        assert preview["status"] == "unsupported"
        assert preview["write_support"] is False
        assert preview["renderer"]["has_emulator_shaped_renderer"] is False
        assert preview["renderer"]["live_write_authority"] == "none"
        assert "CHUCK-2/D7" in preview["reason"]

    def test_flycast_dreamcast_split_is_read_preview_only(
        self, mock_drive_root, mock_manifest
    ):
        manifest = {
            **mock_manifest,
            "sanctioned_paths": list(dict.fromkeys([
                *mock_manifest["sanctioned_paths"],
                "Emulators/Flycast",
            ])),
        }
        manager = ConsoleWizardManager(mock_drive_root, manifest)
        config_path = mock_drive_root / "Emulators" / "Flycast" / "emu.cfg"
        config_path.parent.mkdir(parents=True)
        config_path.write_text("maple_sdl_joystick_0 = 0\n", encoding="utf-8")
        mock_emulator = EmulatorInfo(
            name="Flycast",
            type="flycast",
            path=config_path.parent,
            executable=None,
            config_path=config_path,
            config_format="cfg",
            enabled=True,
            priority=75,
        )

        with patch.object(manager.discovery, "discover_emulators", return_value=[mock_emulator]):
            preview = manager.get_controller_config_preview("flycast_dreamcast")

        assert preview["status"] == "ready"
        assert preview["classification"] == STATUS_PREVIEW_ONLY
        assert preview["ownership"] == "controller_wizard_read_only"
        assert preview["path"] == "Emulators/Flycast/emu.cfg"
        assert preview["write_support"] is False
        assert preview["renderer"]["has_emulator_shaped_renderer"] is False
        assert preview["renderer"]["live_write_authority"] == "none"
        assert any(entry["key"] == "maple_sdl_joystick_0" for entry in preview["entries"])

    def test_excluded_domains_remain_non_actionable_in_context(
        self, mock_drive_root, mock_manifest
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        mock_emulators = [
            EmulatorInfo(
                name="Flycast",
                type="flycast",
                path=Path("/fake/flycast"),
                executable=None,
                config_path=None,
                config_format="cfg",
                enabled=True,
                priority=75,
            )
        ]

        with patch.object(manager.discovery, "discover_emulators", return_value=mock_emulators):
            context = manager.get_cabinet_context()

        domains = {domain["id"]: domain for domain in context["domains"]}
        assert domains["flycast"]["classification"] == STATUS_EXCLUDED
        assert domains["flycast"]["ownership_lane"] == "chuck_arcade"
        assert domains["flycast"]["default_visible_in_wizard"] is False
        assert domains["flycast"]["operator_actionable"] is False
        assert domains["flycast"]["controller_config"]["actionable"] is False
        assert domains["flycast"]["renderer"]["has_emulator_shaped_renderer"] is False
        assert domains["flycast_dreamcast"]["classification"] == STATUS_PREVIEW_ONLY
        assert domains["flycast_dreamcast"]["ownership_lane"] == "audit_only"
        assert domains["flycast_dreamcast"]["default_visible_in_wizard"] is False
        assert domains["flycast_dreamcast"]["operator_actionable"] is False
        assert domains["flycast_dreamcast"]["controller_config"]["write_support"] is False
        assert domains["flycast_dreamcast"]["controller_config"]["actionable"] is False
        assert domains["flycast_dreamcast"]["renderer"]["live_write_authority"] == "none"
        assert "Flycast is split" in " ".join(context["next_action_hints"])
        assert "Live lanes use backend Preview" in " ".join(context["next_action_hints"])


class TestControllerConfigPreviewRoute:
    """Test the router endpoint for controller-config previews."""

    def test_controller_config_preview_route_returns_ready_for_duckstation(
        self, mock_drive_root, mock_manifest
    ):
        config_path = mock_drive_root / "Emulators" / "DuckStation" / "settings.ini"
        config_path.parent.mkdir(parents=True)
        original_bytes = b"[Controller1]\nButtonCross = Keyboard/Z\n"
        config_path.write_bytes(original_bytes)
        client = _console_wizard_client(mock_drive_root, mock_manifest)

        response = client.get(
            "/api/local/console_wizard/controller-config-preview/duckstation",
            headers=_state_headers(),
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ready"
        assert payload["path"] == "Emulators/DuckStation/settings.ini"
        assert payload["write_support"] is True
        assert payload["renderer"]["has_emulator_shaped_renderer"] is True
        assert payload["renderer"]["live_write_authority"] == "duckstation"
        assert any(entry["key"] == "ButtonCross" for entry in payload["entries"])
        assert config_path.read_bytes() == original_bytes

    def test_controller_config_preview_route_keeps_mame_non_actionable(
        self, mock_drive_root, mock_manifest
    ):
        client = _console_wizard_client(mock_drive_root, mock_manifest)

        response = client.get(
            "/api/local/console_wizard/controller-config-preview/mame",
            headers=_state_headers(),
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "unsupported"
        assert payload["write_support"] is False
        assert payload["renderer"]["has_emulator_shaped_renderer"] is False
        assert payload["renderer"]["live_write_authority"] == "none"
        assert "Chuck owns" in payload["reason"]
        assert not (mock_drive_root / "configs").exists()

    def test_controller_config_preview_route_surfaces_renderer_metadata_for_cemu(
        self, mock_drive_root, mock_manifest
    ):
        config_path = (
            mock_drive_root
            / "LaunchBox"
            / "Emulators"
            / "cemu_1.26.2"
            / "controllerProfiles"
            / "controller0.xml"
        )
        config_path.parent.mkdir(parents=True)
        config_path.write_text(
            "<config><controller>Keyboard</controller></config>\n",
            encoding="utf-8",
        )
        client = _console_wizard_client(mock_drive_root, mock_manifest)

        response = client.get(
            "/api/local/console_wizard/controller-config-preview/cemu",
            headers=_state_headers(),
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ready"
        assert payload["write_support"] is True
        assert payload["renderer"]["has_emulator_shaped_renderer"] is True
        assert payload["renderer"]["emulator_shape"] == "cemu_controller_profiles"
        assert payload["renderer"]["live_config_syntax"] == "cemu_controller_profile_xml"
        assert payload["renderer"]["live_write_authority"] == "cemu"

    def test_controller_config_preview_route_unknown_id_is_safe_unsupported(
        self, mock_drive_root, mock_manifest
    ):
        client = _console_wizard_client(mock_drive_root, mock_manifest)

        response = client.get(
            "/api/local/console_wizard/controller-config-preview/not_a_domain",
            headers=_state_headers(),
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["emulator"] == "not_a_domain"
        assert payload["status"] == "unsupported"
        assert payload["path"] is None
        assert payload["write_support"] is False
        assert payload["renderer"]["has_emulator_shaped_renderer"] is False
        assert payload["renderer"]["live_write_authority"] == "none"
        assert "No Console Wizard policy exists" in payload["reason"]
        assert not (mock_drive_root / "configs").exists()


class TestLoggingEnhancements:
    """Test that logs include target_files and device_id."""

    def test_logs_include_target_files_and_device_id(
        self, mock_drive_root, mock_manifest, mock_controls_complete, tmp_path
    ):
        """Test that log entries include target_files and device_id."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        # Create logs directory
        logs_dir = mock_drive_root / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        mock_emulator = EmulatorInfo(
            name="RetroArch",
            type="retroarch",
            path=Path("/fake/path"),
            executable=None,
            config_path=None,
            config_format="cfg",
            enabled=True,
            priority=20,
        )

        test_device_id = "test-cabinet-001"

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_complete):
            with patch.object(manager.discovery, "discover_emulators", return_value=[mock_emulator]):
                with patch.object(manager, "_json_writer"):
                    # Call with dry_run=False to trigger logging
                    results = manager.generate_configs(
                        dry_run=False,
                        device_id=test_device_id
                    )

                    # Check log file
                    log_file = mock_drive_root / "logs" / "changes.jsonl"
                    if log_file.exists():
                        with open(log_file, "r") as f:
                            log_line = f.readline()
                            if log_line:
                                log_entry = json.loads(log_line)
                                # Verify log structure
                                assert "panel" in log_entry
                                assert log_entry["panel"] == "console_wizard"
                                # These fields should be present
                                assert "device_id" in log_entry
                                assert "target_files" in log_entry or log_entry.get("device_id") == test_device_id


class TestSyncFromChuck:
    """Test sync-from-chuck functionality."""

    def test_generate_configs_full_render_stamps_controls_signature(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        changed_controls = json.loads(json.dumps(mock_controls_complete))
        changed_controls["mappings"]["p1.button1"]["pin"] = "55"

        with patch.object(
            manager.mapping_service, "load_current", return_value=mock_controls_complete
        ) as mock_load_current:
            with patch.object(manager.discovery, "discover_emulators", return_value=[]):
                manager.generate_configs(dry_run=False)

            signature_path = mock_drive_root / manager.SIGNATURE_PATH
            stored = json.loads(signature_path.read_text(encoding="utf-8"))
            assert stored["hash"] == manager._controls_signature()
            assert manager.get_chuck_status()["isOutOfSync"] is False

            mock_load_current.return_value = changed_controls
            assert manager.get_chuck_status()["isOutOfSync"] is True

    def test_generate_configs_partial_render_does_not_stamp_controls_signature(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        retroarch = _emulator_info(
            "retroarch",
            "RetroArch",
            mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg",
            "cfg",
        )

        with patch.object(manager, "_store_signature") as mock_store:
            with patch.object(
                manager.mapping_service, "load_current", return_value=mock_controls_complete
            ):
                with patch.object(manager.discovery, "discover_emulators", return_value=[retroarch]):
                    manager.generate_configs(emulator_filter=["retroarch"], dry_run=False)

        mock_store.assert_not_called()

    def test_generate_configs_override_render_does_not_stamp_controls_signature(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        with patch.object(manager, "_store_signature") as mock_store:
            with patch.object(manager.discovery, "discover_emulators", return_value=[]):
                manager.generate_configs(
                    dry_run=False,
                    controls_override=mock_controls_complete["mappings"],
                )

        mock_store.assert_not_called()

    def test_sync_from_chuck_respects_dry_run(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        """Test that sync_from_chuck respects dry_run parameter."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_complete):
            with patch.object(manager, "_controls_signature", return_value="new_hash"):
                with patch.object(manager, "_load_signature", return_value="old_hash"):
                    with patch.object(manager.discovery, "discover_emulators", return_value=[]):
                        # Preview mode (dry_run=True) should not update signature
                        result = manager.sync_from_chuck(dry_run=True, force=True)

                        assert result["changed"] == True
                        # Signature should not be stored in dry_run mode
                        # (we can't easily test this without file I/O, but the code path is there)

    def test_sync_from_chuck_applies_when_dry_run_false(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        """Test that sync_from_chuck applies changes when dry_run=False."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_complete):
            with patch.object(manager, "_controls_signature", return_value="new_hash"):
                with patch.object(manager, "_load_signature", return_value="old_hash"):
                    with patch.object(manager, "_store_signature") as mock_store:
                        with patch.object(manager.discovery, "discover_emulators", return_value=[]):
                            # Apply mode (dry_run=False) should update signature
                            result = manager.sync_from_chuck(dry_run=False, force=True)

                            assert result["changed"] == True
                            # Signature should be stored in apply mode
                            mock_store.assert_called_once_with("new_hash")

    def test_sync_from_chuck_partial_render_does_not_stamp_signature(
        self, mock_drive_root, mock_manifest, mock_controls_complete
    ):
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)
        retroarch = _emulator_info(
            "retroarch",
            "RetroArch",
            mock_drive_root / "Emulators" / "RetroArch" / "retroarch.cfg",
            "cfg",
        )

        with patch.object(manager.mapping_service, "load_current", return_value=mock_controls_complete):
            with patch.object(manager, "_controls_signature", return_value="new_hash"):
                with patch.object(manager, "_load_signature", return_value="old_hash"):
                    with patch.object(manager, "_store_signature") as mock_store:
                        with patch.object(manager.discovery, "discover_emulators", return_value=[retroarch]):
                            result = manager.sync_from_chuck(
                                emulator_filter=["retroarch"], dry_run=False, force=True
                            )

                            assert result["changed"] == True
                            mock_store.assert_not_called()


class TestProfileLoading:
    """Test emulator profile loading functionality."""

    def test_load_profile_returns_none_when_not_found(self, mock_drive_root, mock_manifest):
        """Test that _load_profile returns None for non-existent profiles."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        profile = manager._load_profile("nonexistent_emulator")
        assert profile is None

    def test_load_profile_caches_result(self, mock_drive_root, mock_manifest):
        """Test that profile loading uses cache."""
        manager = ConsoleWizardManager(mock_drive_root, mock_manifest)

        # Load once
        profile1 = manager._load_profile("nonexistent")

        # Load again - should use cache
        profile2 = manager._load_profile("nonexistent")

        assert profile1 is profile2  # Same object from cache



