"""Tests for Controller Wizard emulator-domain classification."""

import json
from pathlib import Path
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
    is_live_write_enabled,
    is_snapshot_enabled,
)
from backend.services.console_wizard_manager import ConsoleWizardManager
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
