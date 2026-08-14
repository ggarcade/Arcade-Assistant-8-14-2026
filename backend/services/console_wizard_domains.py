"""Controller Wizard emulator-domain classification.

This module is the backend source of truth for what Controller Wizard knows
about emulator/controller configuration domains. It deliberately separates
domain awareness from write support so discovery can improve without silently
making emulator config files writable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

from .emulator_registry import EmulatorPattern, EmulatorRegistry

STATUS_LIVE = "live"
STATUS_SNAPSHOT_ONLY = "snapshot_only"
STATUS_PREVIEW_ONLY = "preview_only"
STATUS_DEFERRED = "deferred"
STATUS_EXCLUDED = "excluded"
STATUS_UNSUPPORTED_DEAD = "unsupported/dead"

LANE_WIZARD_CONSOLE = "wizard_console"
LANE_WIZARD_HANDHELD = "wizard_handheld"
LANE_CHUCK_ARCADE = "chuck_arcade"
LANE_POLICY_EXCLUDED = "policy_excluded"
LANE_UNSUPPORTED = "unsupported"
LANE_AUDIT_ONLY = "audit_only"

CONFIG_SCOPE_GLOBAL = "global"
CONFIG_SCOPE_PROFILE = "profile"
CONFIG_SCOPE_PER_GAME = "per-game"
CONFIG_SCOPE_USER_PROFILE = "user-profile"
CONFIG_SCOPE_GENERATED_SNAPSHOT = "generated_snapshot"
CONFIG_SCOPE_UNKNOWN = "unknown"

LIVE_WRITE_STATUSES = {STATUS_LIVE}
SNAPSHOT_STATUSES = {STATUS_LIVE, STATUS_SNAPSHOT_ONLY}
VISIBLE_STATUSES = {
    STATUS_LIVE,
    STATUS_SNAPSHOT_ONLY,
    STATUS_PREVIEW_ONLY,
    STATUS_DEFERRED,
    STATUS_EXCLUDED,
    STATUS_UNSUPPORTED_DEAD,
}

PROFILE_DIR = Path(__file__).resolve().parents[1] / "profiles" / "console_wizard"

DEFAULT_VISIBLE_WIZARD_DOMAIN_IDS: Set[str] = {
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

HANDHELD_WIZARD_DOMAIN_IDS: Set[str] = {
    "ppsspp",
    "vita3k",
}

AUDIT_ONLY_DOMAIN_IDS: Set[str] = {
    "flycast_dreamcast",
}

PCSX2_PORTABLE_CONFIG_HINTS: Sequence[str] = (
    "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
    "Emulators/PCSX2/inis/PCSX2.ini",
)

GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION = "golden_reference_wizard_lanes.v1"
GOLDEN_REFERENCE_WIZARD_LANES_V1 = {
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


@dataclass(frozen=True)
class ControllerConfigKnowledge:
    """Static controller-config knowledge for one emulator domain."""

    install_path_source: str
    controller_config_path_source: str
    config_scope: str
    controller_config_path_hints: Sequence[str] = field(default_factory=tuple)
    read_support: bool = False
    preview_support: bool = False
    write_support: bool = False
    read_strategy: str = "none"
    preview_strategy: str = "none"
    support_evidence: str = ""
    reason: str = ""


@dataclass(frozen=True)
class DomainPolicy:
    """Static policy for one Wizard-relevant config domain."""

    domain_id: str
    display_name: str
    classification: str
    ownership: str
    reason: str
    install_path_hints: Sequence[str] = field(default_factory=tuple)
    config_path_hints: Sequence[str] = field(default_factory=tuple)
    config_format: Optional[str] = None
    controller_config: ControllerConfigKnowledge = field(
        default_factory=lambda: _controller_config(
            "unknown",
            "unknown",
            CONFIG_SCOPE_UNKNOWN,
            reason="No explicit controller-config knowledge is declared for this domain.",
        )
    )
    ownership_lane: str = LANE_AUDIT_ONLY
    default_visible_in_wizard: bool = False
    operator_actionable: bool = False
    hidden_reason: Optional[str] = None
    exclusion_reason: Optional[str] = None


@dataclass(frozen=True)
class ProfileSummary:
    """Small, stable view of a Console Wizard profile file."""

    domain_id: str
    display_name: str
    config_format: Optional[str]


def _default_ownership_lane(domain_id: str, classification: str, ownership: str) -> str:
    normalized = (domain_id or "").strip().lower()
    normalized_ownership = str(ownership or "").lower()

    if normalized in AUDIT_ONLY_DOMAIN_IDS:
        return LANE_AUDIT_ONLY
    if normalized_ownership == "controller_chuck":
        return LANE_CHUCK_ARCADE
    if classification == STATUS_EXCLUDED:
        return LANE_POLICY_EXCLUDED
    if classification == STATUS_UNSUPPORTED_DEAD:
        return LANE_UNSUPPORTED
    if normalized in HANDHELD_WIZARD_DOMAIN_IDS:
        return LANE_WIZARD_HANDHELD
    if normalized_ownership.startswith("controller_wizard"):
        return LANE_WIZARD_CONSOLE
    return LANE_AUDIT_ONLY


def _default_visible_in_wizard(domain_id: str, classification: str, ownership_lane: str) -> bool:
    normalized = (domain_id or "").strip().lower()
    return bool(
        normalized in DEFAULT_VISIBLE_WIZARD_DOMAIN_IDS
        and ownership_lane in {LANE_WIZARD_CONSOLE, LANE_WIZARD_HANDHELD}
        and classification in {STATUS_LIVE, STATUS_SNAPSHOT_ONLY, STATUS_PREVIEW_ONLY}
    )


def _default_operator_actionable(default_visible: bool, classification: str) -> bool:
    return bool(default_visible and classification in {STATUS_LIVE, STATUS_SNAPSHOT_ONLY, STATUS_PREVIEW_ONLY})


def _default_hidden_reason(
    *,
    classification: str,
    ownership_lane: str,
    reason: str,
    default_visible: bool,
) -> Optional[str]:
    if default_visible:
        return None
    if ownership_lane == LANE_CHUCK_ARCADE:
        return "Chuck-owned arcade/cabinet controls are handled by Controller Chuck, not Console Wizard."
    if ownership_lane == LANE_POLICY_EXCLUDED:
        return "Policy-excluded domain is retained for audit truth but hidden from the default Wizard workflow."
    if ownership_lane == LANE_AUDIT_ONLY:
        return "Audit-only or duplicate/variant domain is retained for backend truth but hidden from the default Wizard workflow."
    if classification == STATUS_DEFERRED:
        return "Deferred until portable Wizard controller-config support is proven."
    if classification == STATUS_UNSUPPORTED_DEAD:
        return "Unsupported domain has no current Wizard controller-config contract."
    return reason or "Domain is hidden from the default Wizard workflow."


def _policy(
    domain_id: str,
    display_name: str,
    classification: str,
    ownership: str,
    reason: str,
    install_path_hints: Sequence[str] = (),
    config_path_hints: Sequence[str] = (),
    config_format: Optional[str] = None,
    controller_config: Optional[ControllerConfigKnowledge] = None,
    *,
    ownership_lane: Optional[str] = None,
    default_visible_in_wizard: Optional[bool] = None,
    operator_actionable: Optional[bool] = None,
    hidden_reason: Optional[str] = None,
    exclusion_reason: Optional[str] = None,
) -> DomainPolicy:
    resolved_lane = ownership_lane or _default_ownership_lane(domain_id, classification, ownership)
    resolved_default_visible = (
        _default_visible_in_wizard(domain_id, classification, resolved_lane)
        if default_visible_in_wizard is None
        else bool(default_visible_in_wizard)
    )
    resolved_operator_actionable = (
        _default_operator_actionable(resolved_default_visible, classification)
        if operator_actionable is None
        else bool(operator_actionable)
    )
    resolved_hidden_reason = (
        hidden_reason
        if hidden_reason is not None
        else _default_hidden_reason(
            classification=classification,
            ownership_lane=resolved_lane,
            reason=reason,
            default_visible=resolved_default_visible,
        )
    )
    resolved_exclusion_reason = exclusion_reason
    if resolved_exclusion_reason is None and (
        not resolved_default_visible
        or classification in {STATUS_EXCLUDED, STATUS_UNSUPPORTED_DEAD, STATUS_DEFERRED}
    ):
        resolved_exclusion_reason = resolved_hidden_reason or reason

    return DomainPolicy(
        domain_id=domain_id,
        display_name=display_name,
        classification=classification,
        ownership=ownership,
        reason=reason,
        install_path_hints=tuple(install_path_hints),
        config_path_hints=tuple(config_path_hints),
        config_format=config_format,
        controller_config=controller_config
        or _controller_config(
            "unknown",
            "unknown",
            CONFIG_SCOPE_UNKNOWN,
            reason=reason,
        ),
        ownership_lane=resolved_lane,
        default_visible_in_wizard=resolved_default_visible,
        operator_actionable=resolved_operator_actionable,
        hidden_reason=resolved_hidden_reason,
        exclusion_reason=resolved_exclusion_reason,
    )


def _controller_config(
    install_path_source: str,
    controller_config_path_source: str,
    config_scope: str,
    controller_config_path_hints: Sequence[str] = (),
    *,
    read_support: bool = False,
    preview_support: bool = False,
    write_support: bool = False,
    read_strategy: str = "none",
    preview_strategy: str = "none",
    support_evidence: str = "",
    reason: str = "",
) -> ControllerConfigKnowledge:
    return ControllerConfigKnowledge(
        install_path_source=install_path_source,
        controller_config_path_source=controller_config_path_source,
        config_scope=config_scope,
        controller_config_path_hints=tuple(controller_config_path_hints),
        read_support=read_support,
        preview_support=preview_support,
        write_support=write_support,
        read_strategy=read_strategy,
        preview_strategy=preview_strategy,
        support_evidence=support_evidence,
        reason=reason,
    )


DOMAIN_POLICIES: Dict[str, DomainPolicy] = {
    "retroarch": _policy(
        "retroarch",
        "RetroArch",
        STATUS_LIVE,
        "controller_wizard",
        "Proven Wizard pilot: discovered install, deterministic live config path, renderer, preview, apply, and restore are covered by tests.",
        ("Emulators/RetroArch", "LaunchBox/Emulators/RetroArch"),
        ("Emulators/RetroArch/retroarch.cfg", "LaunchBox/Emulators/RetroArch/retroarch.cfg"),
        "cfg",
        controller_config=_controller_config(
            "policy+registry",
            "profile+policy",
            CONFIG_SCOPE_GLOBAL,
            ("config/retroarch.cfg", "Emulators/RetroArch/retroarch.cfg", "LaunchBox/Emulators/RetroArch/retroarch.cfg"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence="RetroArch CFG is a line-oriented key/value file; Wizard can read, preview, write, and validate controller input keys through the batch contract.",
            reason="RetroArch CFG is ready for guarded Preview -> Apply -> Backup -> Restore.",
        ),
    ),
    "dolphin": _policy(
        "dolphin",
        "Dolphin",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: LaunchBox GameCube Dolphin GCPadNew.ini target, Dolphin-native section writer, Dolphin.ini port enablement, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        (
            "LaunchBox/Emulators/dolphin-2412-x64",
            "LaunchBox/Emulators/dolphin*",
            "Emulators/Dolphin",
            "Emulators/Dolphin Tri-Force",
            "LaunchBox/Emulators/Dolphin Tri-Force",
        ),
        (
            "LaunchBox/Emulators/dolphin-2412-x64/Dolphin-x64/User/Config/GCPadNew.ini",
            "LaunchBox/Emulators/dolphin*/Dolphin-x64/User/Config/GCPadNew.ini",
            "Emulators/Dolphin/User/Config/GCPadNew.ini",
            "Emulators/Dolphin Tri-Force/User/Config/GCPadNew.ini",
        ),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_USER_PROFILE,
            (
                "LaunchBox/Emulators/dolphin-2412-x64/Dolphin-x64/User/Config/GCPadNew.ini",
                "User/Config/GCPadNew.ini",
                "User/Config/Dolphin.ini",
            ),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence="Nintendo GameCube defaults to LaunchBox Dolphin-Controller; Wizard writes that portable GCPadNew.ini, sets Dolphin.ini Core/SIDevice0 to Standard Controller, and validates both files after apply.",
            reason="Dolphin GameCube controls are ready for guarded Preview -> Apply -> Backup -> Restore when the LaunchBox Dolphin-Controller folder exists.",
        ),
    ),
    "cemu": _policy(
        "cemu",
        "Cemu",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: deterministic controllerProfiles/controller0.xml target, XML writer, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        ("Emulators/cemu*", "LaunchBox/Emulators/cemu*", "Emulators/Cemu"),
        ("LaunchBox/Emulators/cemu*/controllerProfiles/controller0.xml",),
        "xml",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_PROFILE,
            ("controllerProfiles/controller0.xml", "settings.xml"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="xml_config_reader",
            preview_strategy="xml_controller_profile_preview",
            support_evidence=(
                "WIZ-2 certification: R0 proof_collected hash "
                "8ced76d867aaa249843aa1cd167f5f92183e929ad188b7e4f3f78b8313810b78 found "
                "LaunchBox/Emulators/cemu_1.26.2/controllerProfiles/controller0.xml; "
                "Configure All uses the dedicated Cemu batch adapter "
                "(preview -> backup -> apply -> readback/restore), not the generic XML writer."
            ),
            reason="Cemu controller profile XML is ready for guarded Preview -> Apply -> Backup -> Restore when the Cemu folder exists.",
        ),
    ),
    "rpcs3": _policy(
        "rpcs3",
        "RPCS3",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: active-profile input target, dedicated WIZ-4 YAML adapter, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        ("Emulators/rpcs3", "LaunchBox/Emulators/rpcs3", "Emulators/RPCS3"),
        (
            "LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml",
            "LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml",
        ),
        "yaml",
        controller_config=_controller_config(
            "policy+profile+registry",
            "profile",
            CONFIG_SCOPE_PROFILE,
            (
                "config/input_configs/active_profiles.yml",
                "config/input_configs/global/Default.yml",
            ),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="yaml_config_reader",
            preview_strategy="yaml_controller_key_preview",
            support_evidence=(
                "WIZ-4 R3 certification: R0 fixtures prove RPCS3 controller input is resolved "
                "through config/input_configs/active_profiles.yml to input_configs/global/Default.yml, "
                "whose native shape is Player 1 Input -> Handler/Device/Config. Configure All uses "
                "a dedicated active-profile adapter and removes stale Wizard-shaped rpcs3_preview/pad* "
                "blocks from config.yml at the next legitimate apply."
            ),
            reason="RPCS3 is ready for guarded Preview -> Apply -> Backup -> Restore through the active input profile chain when the emulator folder exists.",
        ),
    ),
    "redream": _policy(
        "redream",
        "Redream (Dreamcast console)",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: deterministic redream.cfg target, CFG writer, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        ("Emulators/redream*", "LaunchBox/Emulators/redream*"),
        ("LaunchBox/Emulators/redream*/redream.cfg",),
        "cfg",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_GLOBAL,
            ("redream.cfg", "LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence="Redream CFG is line-oriented text under a deterministic portable folder; Wizard validates intended keys after apply.",
            reason="Redream CFG is ready for guarded Preview -> Apply -> Backup -> Restore when the emulator folder exists.",
        ),
    ),
    "pcsx2": _policy(
        "pcsx2",
        "PCSX2",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: exact portable PCSX2.ini target, Keyboard INI Pad1-only writer, preview, backup, apply, validation, rollback, and restore are covered by the dedicated PCSX2 contract.",
        ("Emulators/PCSX2", "LaunchBox/Emulators/PCSX2"),
        PCSX2_PORTABLE_CONFIG_HINTS,
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "exact_portable_pcsx2_ini",
            CONFIG_SCOPE_PROFILE,
            (
                "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
            ),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="pcsx2_keyboard_pad1_preview",
            support_evidence="PCSX2 V1 writes only the exact root-relative LaunchBox/Emulators/PCSX2/inis/PCSX2.ini target through the dedicated Keyboard INI Pad1 service. Documents and AppData paths are never considered.",
            reason="PCSX2 is active only when the exact portable PCSX2.ini exists under AA_DRIVE_ROOT and is explicitly sanctioned.",
        ),
    ),
    "duckstation": _policy(
        "duckstation",
        "DuckStation",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: deterministic settings.ini target, dedicated WIZ-4 Keyboard Pad1 adapter, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        ("Emulators/DuckStation", "LaunchBox/Emulators/DuckStation"),
        ("Emulators/DuckStation/settings.ini", "Emulators/Duckstation/settings.ini"),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_GLOBAL,
            ("settings.ini", "Emulators/DuckStation/settings.ini"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence=(
                "WIZ-4 R1 certification: R0 fixture "
                "duckstation_settings_input_excerpt.ini proves native sectioned [InputSources]/[Pad1] "
                "settings.ini grammar. Configure All uses the dedicated DuckStation Keyboard Pad1 adapter, "
                "removes stale flat p1./p2. generic keys, and validates native section keys after apply."
            ),
            reason="DuckStation settings.ini is ready for guarded Preview -> Apply -> Backup -> Restore through the WIZ-4 native Keyboard Pad1 adapter when the emulator folder exists.",
        ),
    ),
    "ppsspp": _policy(
        "ppsspp",
        "PPSSPP",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: deterministic controls.ini target, PPSSPP-native ControlMapping writer, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        ("Emulators/PPSSPP", "LaunchBox/Emulators/PPSSPP"),
        ("LaunchBox/Emulators/PPSSPPGold/memstick/PSP/SYSTEM/controls.ini", "Emulators/PPSSPP/memstick/PSP/SYSTEM/controls.ini"),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_PROFILE,
            ("memstick/PSP/SYSTEM/controls.ini", "ppsspp.ini"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence="PPSSPP controls.ini uses a [ControlMapping] section; Wizard writes only native gameplay bindings, clears stale generic p1.* keys, and validates intended keys after apply.",
            reason="PPSSPP controls.ini is ready for guarded Preview -> Apply -> Backup -> Restore when the emulator folder exists.",
        ),
    ),
    "yuzu": _policy(
        "yuzu",
        "Yuzu",
        STATUS_LIVE,
        "controller_wizard",
        "Certified Wizard lane: deterministic qt-config.ini target, dedicated WIZ-4 Qt [Controls] adapter, preview, apply, backup, read-back validation, and restore are covered by the batch contract.",
        ("Emulators/Yuzu", "LaunchBox/Emulators/Yuzu"),
        ("LaunchBox/Emulators/yuzu/user/config/qt-config.ini", "Emulators/Yuzu/user/config/qt-config.ini"),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_PROFILE,
            ("qt-config.ini", "user/config/qt-config.ini"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence=(
                "WIZ-4 R4 certification: R0 fixtures prove Yuzu player-zero controls live in "
                "qt-config.ini [Controls] as player_0_* keys with player_0_*\\default companions "
                "and existing SDL guid/port/pad templates. Configure All uses a dedicated Qt adapter "
                "that preserves those templates and validates readback; sdl2-config.ini is evidence only."
            ),
            reason="Yuzu qt-config.ini is ready for guarded Preview -> Apply -> Backup -> Restore through the WIZ-4 native Qt [Controls] adapter when the emulator folder exists.",
        ),
    ),
    "citra": _policy(
        "citra",
        "Citra",
        STATUS_EXCLUDED,
        "retroarch_core",
        "Standalone Citra is retired from the default Wizard flow; Nintendo 3DS is handled through the RetroArch Citra core on this cabinet.",
        (
            "Emulators/Citra",
            "Emulators/Citra/nightly",
            "Emulators/Citra/canary",
            "Emulators/Lime3DS",
            "LaunchBox/Emulators/Citra",
            "LaunchBox/Emulators/Citra/nightly",
            "LaunchBox/Emulators/Citra/canary",
            "LaunchBox/Emulators/Lime3DS",
        ),
        (
            "LaunchBox/Emulators/Citra/user/config/qt-config.ini",
            "LaunchBox/Emulators/Citra/nightly/user/config/qt-config.ini",
            "LaunchBox/Emulators/Citra/canary/user/config/qt-config.ini",
            "LaunchBox/Emulators/Citra*/user/config/qt-config.ini",
            "LaunchBox/Emulators/Lime3DS*/user/config/qt-config.ini",
            "Emulators/Citra/user/config/qt-config.ini",
            "Emulators/Citra/nightly/user/config/qt-config.ini",
            "Emulators/Citra/canary/user/config/qt-config.ini",
            "Emulators/Citra*/user/config/qt-config.ini",
            "Emulators/Lime3DS*/user/config/qt-config.ini",
        ),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_PROFILE,
            (
                "qt-config.ini",
                "user/config/qt-config.ini",
                "Citra/nightly/user/config/qt-config.ini",
                "Citra/canary/user/config/qt-config.ini",
                "Lime3DS/user/config/qt-config.ini",
            ),
            read_support=False,
            preview_support=False,
            write_support=False,
            read_strategy="none",
            preview_strategy="none",
            support_evidence="Standalone Citra is retained only as audit knowledge; 3DS controller tuning now belongs to the RetroArch core path.",
            reason="Standalone Citra is hidden from Configure All because 3DS is handled through RetroArch on this cabinet.",
        ),
        ownership_lane=LANE_POLICY_EXCLUDED,
        default_visible_in_wizard=False,
        operator_actionable=False,
        hidden_reason="Standalone Citra is retired from the default Wizard workflow; use RetroArch for Nintendo 3DS.",
        exclusion_reason="Standalone Citra is not installed or maintained for this cabinet image; Nintendo 3DS configuration is handled through RetroArch.",
    ),
    "xenia": _policy(
        "xenia",
        "Xenia",
        STATUS_DEFERRED,
        "controller_wizard",
        "Parked for a later cabinet version because Xbox 360/Xenia is not installed for this release.",
        ("Emulators/Xenia", "LaunchBox/Emulators/Xenia"),
        ("LaunchBox/Emulators/Xenia/xenia.config.toml", "Emulators/Xenia/xenia.config.toml"),
        "toml",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_GLOBAL,
            ("xenia.config.toml", "Emulators/Xenia/xenia.config.toml"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="toml_config_reader",
            preview_strategy="toml_controller_key_preview",
            support_evidence="Xenia TOML path is deterministic and sanctioned; Wizard validates nested TOML values after apply when TOML support is available.",
            reason="Xenia is parked for V2; no GUI or auto-configure action should promote it in this release.",
        ),
        default_visible_in_wizard=False,
        operator_actionable=False,
        hidden_reason="Xenia is parked for V2 because Xbox 360/Xenia is not installed in this release.",
        exclusion_reason="Xenia is retained as backend knowledge only; it is not a current-version Wizard target.",
    ),
    "vita3k": _policy(
        "vita3k",
        "Vita3K",
        STATUS_DEFERRED,
        "controller_wizard",
        "Parked for a later cabinet version because Vita3K/PS Vita is not installed for this release.",
        ("Emulators/Vita3K", "LaunchBox/Emulators/Vita3K"),
        ("LaunchBox/Emulators/Vita3K/config.yml", "Emulators/Vita3K/config.yml"),
        "yaml",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_GLOBAL,
            ("config.yml", "Emulators/Vita3K/config.yml"),
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="yaml_config_reader",
            preview_strategy="yaml_controller_key_preview",
            support_evidence="Vita3K config.yml is a deterministic portable YAML target; Wizard validates nested values after apply.",
            reason="Vita3K is parked for V2; no GUI or auto-configure action should promote it in this release.",
        ),
        default_visible_in_wizard=False,
        operator_actionable=False,
        hidden_reason="Vita3K is parked for V2 because PS Vita/Vita3K is not installed in this release.",
        exclusion_reason="Vita3K is retained as backend knowledge only; it is not a current-version Wizard target.",
    ),
    "project64": _policy(
        "project64",
        "Project64",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Profile exists, but the emulator registry has no executable/config discovery pattern yet.",
        ("Emulators/Project64", "LaunchBox/Emulators/Project64"),
        ("Emulators/Project64/Project64.cfg",),
        "cfg",
        controller_config=_controller_config(
            "profile",
            "profile",
            CONFIG_SCOPE_GLOBAL,
            ("Config/Project64.cfg", "Emulators/Project64/Config/Project64.cfg"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Project64 profile metadata exists, but Wizard has no supported registry-backed parser or writer.",
        ),
    ),
    "mame": _policy(
        "mame",
        "MAME arcade controls",
        STATUS_EXCLUDED,
        "controller_chuck",
        "Chuck owns arcade cabinet control truth and MAME-facing control mapping.",
        ("Emulators/MAME", "LaunchBox/Emulators/MAME"),
        ("Emulators/MAME/cfg/default.cfg", "Emulators/MAME/ctrlr/arcade.cfg"),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile+registry",
            CONFIG_SCOPE_GLOBAL,
            ("mame.ini", "cfg/default.cfg", "ctrlr/arcade.cfg"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Excluded from Wizard ownership: Chuck owns arcade cabinet truth and MAME control mapping.",
        ),
    ),
    "mame_gamepad": _policy(
        "mame_gamepad",
        "MAME Gamepad arcade controls",
        STATUS_EXCLUDED,
        "controller_chuck",
        "Chuck owns cabinet and arcade control mappings; Wizard may preview impact but does not own this target.",
        ("Emulators/MAME", "LaunchBox/Emulators/MAME"),
        ("Emulators/MAME/cfg/default.cfg", "Emulators/MAME/ctrlr/arcade.cfg"),
        "ini",
        controller_config=_controller_config(
            "policy",
            "policy",
            CONFIG_SCOPE_GLOBAL,
            ("mame.ini", "cfg/default.cfg", "ctrlr/arcade.cfg"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Excluded from Wizard ownership: Chuck owns MAME Gamepad arcade-facing mapping.",
        ),
    ),
    "model2": _policy(
        "model2",
        "Sega Model 2 arcade controls",
        STATUS_EXCLUDED,
        "controller_chuck",
        "Chuck owns arcade-facing control mapping for this cabinet domain.",
        ("Emulators/Sega Model 2", "Emulators/Model2", "LaunchBox/Emulators/Model2"),
        ("Emulators/Sega Model 2/EMULATOR.INI", "Emulators/Model2/EMULATOR.INI"),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile+registry",
            CONFIG_SCOPE_GLOBAL,
            ("Emulators/Sega Model 2/EMULATOR.INI", "Emulators/Model2/EMULATOR.INI"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Excluded from Wizard ownership: Chuck owns Sega Model 2 arcade-facing controls.",
        ),
    ),
    "supermodel": _policy(
        "supermodel",
        "Supermodel Model 3 arcade controls",
        STATUS_EXCLUDED,
        "controller_chuck",
        "Chuck owns arcade-facing control mapping for this cabinet domain.",
        ("Emulators/Super Model", "Emulators/Supermodel", "LaunchBox/Emulators/Supermodel"),
        ("Emulators/Super Model/Config/Supermodel.ini", "Emulators/Supermodel/Config/Supermodel.ini"),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile+registry",
            CONFIG_SCOPE_GLOBAL,
            ("Emulators/Super Model/Config/Supermodel.ini", "Emulators/Supermodel/Config/Supermodel.ini"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Excluded from Wizard ownership: Chuck owns Supermodel arcade-facing controls.",
        ),
    ),
    "demul": _policy(
        "demul",
        "Demul arcade controls",
        STATUS_EXCLUDED,
        "controller_chuck",
        "CHUCK-2/D7 note: Demul is no longer a Chuck lane; Gun Build Demul belongs to Gunner, and Wizard keeps this row non-actionable for audit truth.",
        ("Emulators/Demul", "LaunchBox/Emulators/Demul"),
        ("Emulators/Demul/padDemul.ini",),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "profile",
            CONFIG_SCOPE_GLOBAL,
            ("Demul.ini", "padDemul.ini", "Emulators/Demul/padDemul.ini"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="CHUCK-2/D7: Demul config work moved out of Chuck and belongs with Gunner when Gun Build is in scope; Wizard does not claim it.",
        ),
    ),
    "flycast": _policy(
        "flycast",
        "Flycast arcade (Naomi/Atomiswave)",
        STATUS_EXCLUDED,
        "controller_chuck",
        "CHUCK-2/D7 note: non-gun Naomi/Atomiswave input stays in Wiz's RetroArch canonical configs; light-gun Flycast work belongs to Gunner. This row remains non-actionable audit truth.",
        ("Emulators/Flycast", "LaunchBox/Emulators/Flycast"),
        ("Emulators/Flycast/emu.cfg",),
        "cfg",
        controller_config=_controller_config(
            "policy+registry",
            "registry",
            CONFIG_SCOPE_GLOBAL,
            ("emu.cfg", "Emulators/Flycast/emu.cfg"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="CHUCK-2/D7: standalone Flycast is not a Chuck write lane; non-gun Naomi/Atomiswave input is handled by Wiz canonical configs, and light-gun work routes to Gunner.",
        ),
    ),
    "flycast_dreamcast": _policy(
        "flycast_dreamcast",
        "Flycast Dreamcast fallback (read-only)",
        STATUS_PREVIEW_ONLY,
        "controller_wizard_read_only",
        "Read-only Dreamcast fallback remains separate from Redream and D7 arcade/light-gun Flycast ownership: non-gun Naomi/Atomiswave input uses Wiz canonical configs; light-gun work routes to Gunner.",
        ("Emulators/Flycast", "LaunchBox/Emulators/Flycast"),
        ("Emulators/Flycast/emu.cfg",),
        "cfg",
        controller_config=_controller_config(
            "policy+adapter",
            "registry+adapter",
            CONFIG_SCOPE_GLOBAL,
            ("emu.cfg", "Emulators/Flycast/emu.cfg"),
            read_support=True,
            preview_support=True,
            write_support=False,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence="Flycast emu.cfg is line-oriented text; Wizard may read/preview the Dreamcast fallback config, while D7 keeps Naomi/Atomiswave input in Wiz canonical configs and light-gun work with Gunner.",
            reason="Dreamcast fallback only: Wizard may read/preview Flycast emu.cfg when Redream is unavailable, but it cannot write or claim D7 arcade/light-gun controls.",
        ),
    ),
    "teknoparrot": _policy(
        "teknoparrot",
        "TeknoParrot arcade profiles (policy excluded)",
        STATUS_EXCLUDED,
        "deferred_explicit_exclusion",
        "Explicitly excluded from this pass; do not wire TeknoParrot as Wizard live-supported.",
        ("Emulators/TeknoParrot", "LaunchBox/Emulators/TeknoParrot"),
        ("Emulators/TeknoParrot/UserProfiles",),
        "xml",
        controller_config=_controller_config(
            "policy+registry",
            "profile+adapter",
            CONFIG_SCOPE_PER_GAME,
            ("UserProfiles/*.xml", "TeknoParrot/UserProfiles/", "TeknoParrot/TeknoParrotUi.Common/GameProfiles/"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Explicit exclusion: TeknoParrot uses per-game UserProfiles XML and is not half-wired into Wizard.",
        ),
    ),
    "hypseus": _policy(
        "hypseus",
        "Hypseus/Daphne",
        STATUS_EXCLUDED,
        "deferred_explicit_exclusion",
        "Daphne/Daffy/Hypseus is explicitly excluded from this pass and remains outside Wizard live support.",
        ("Emulators/Hypseus", "LaunchBox/Emulators/Hypseus", "Emulators/Daphne"),
        ("Emulators/Hypseus/hypinput.ini",),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "registry",
            CONFIG_SCOPE_GLOBAL,
            ("hypinput.ini", "Emulators/Hypseus/hypinput.ini"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Daphne/Daffy/Hypseus policy exclusion remains in force; Wizard does not own this arcade-facing input file.",
        ),
    ),
    "daphne": _policy(
        "daphne",
        "Daphne",
        STATUS_EXCLUDED,
        "deferred_explicit_exclusion",
        "Daphne is explicitly excluded from this pass; Hypseus registry aliases daphne.exe but Wizard does not wire it live.",
        ("Emulators/Daphne", "LaunchBox/Emulators/Daphne"),
        ("Emulators/Daphne/dapinput.ini",),
        "ini",
        controller_config=_controller_config(
            "policy",
            "policy",
            CONFIG_SCOPE_GLOBAL,
            ("dapinput.ini", "Emulators/Daphne/dapinput.ini"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Daphne remains explicitly excluded; no Wizard read/preview/write ownership is claimed.",
        ),
    ),
    "daffy": _policy(
        "daffy",
        "Daffy",
        STATUS_EXCLUDED,
        "deferred_explicit_exclusion",
        "Daffy is explicitly excluded from this pass; no Wizard live config ownership is claimed.",
        ("Emulators/Daffy", "LaunchBox/Emulators/Daffy"),
        (),
        None,
        controller_config=_controller_config(
            "policy",
            "policy",
            CONFIG_SCOPE_UNKNOWN,
            (),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Daffy remains explicitly excluded and has no Wizard controller-config contract.",
        ),
    ),
    "epsxe": _policy(
        "epsxe",
        "ePSXe",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Registry can identify the emulator, but Console Wizard has no profile-backed mapping renderer.",
        ("Emulators/ePSXe", "LaunchBox/Emulators/ePSXe"),
        ("Emulators/ePSXe/epsxe.ini",),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "registry",
            CONFIG_SCOPE_GLOBAL,
            ("ePSXe.ini", "Emulators/ePSXe/ePSXe.ini"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="ePSXe config path is known, but Wizard has no supported profile-backed parser or renderer.",
        ),
    ),
    "mesen": _policy(
        "mesen",
        "Mesen",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Registry can identify the emulator, but Console Wizard has no profile-backed mapping renderer.",
        ("Emulators/Mesen", "LaunchBox/Emulators/Mesen"),
        ("Emulators/Mesen/settings.xml",),
        "xml",
        controller_config=_controller_config(
            "policy+registry",
            "registry",
            CONFIG_SCOPE_GLOBAL,
            ("settings.xml", "Emulators/Mesen/settings.xml"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Mesen settings path is known, but Wizard has no supported parser or renderer.",
        ),
    ),
    "snes9x": _policy(
        "snes9x",
        "Snes9x",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Registry can identify the emulator, but Console Wizard has no profile-backed mapping renderer.",
        ("Emulators/Snes9x", "LaunchBox/Emulators/Snes9x"),
        ("Emulators/Snes9x/snes9x.conf",),
        "cfg",
        controller_config=_controller_config(
            "policy+registry",
            "registry",
            CONFIG_SCOPE_GLOBAL,
            ("snes9x.conf", "Emulators/Snes9x/snes9x.conf"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Snes9x config path is known, but Wizard has no supported parser or renderer.",
        ),
    ),
    "cxbx": _policy(
        "cxbx",
        "CXBX Reloaded",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Registry can identify the emulator, but Console Wizard has no profile-backed mapping renderer.",
        ("Emulators/CXBX", "LaunchBox/Emulators/CXBX", "Emulators/Cxbx-Reloaded"),
        ("Emulators/CXBX/settings.ini",),
        "ini",
        controller_config=_controller_config(
            "policy+registry",
            "registry",
            CONFIG_SCOPE_GLOBAL,
            ("settings.ini", "Emulators/CXBX/settings.ini"),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="CXBX config path is known, but Wizard has no supported profile-backed parser or renderer.",
        ),
    ),
    "melonds": _policy(
        "melonds",
        "melonDS",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Launch adapter knowledge exists, but Wizard has no registry/profile-backed config-domain contract.",
        ("Emulators/melonDS", "LaunchBox/Emulators/melonDS"),
        (),
        None,
        controller_config=_controller_config(
            "policy",
            "unknown",
            CONFIG_SCOPE_UNKNOWN,
            (),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="melonDS launch knowledge exists, but no controller-config path contract is present.",
        ),
    ),
    "saturn": _policy(
        "saturn",
        "Saturn",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "Launch adapter knowledge exists, but Wizard has no registry/profile-backed config-domain contract.",
        ("Emulators/Saturn", "LaunchBox/Emulators/Saturn"),
        (),
        None,
        controller_config=_controller_config(
            "policy",
            "unknown",
            CONFIG_SCOPE_UNKNOWN,
            (),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Saturn launch knowledge exists, but no controller-config path contract is present.",
        ),
    ),
    "pinballfx": _policy(
        "pinballfx",
        "Pinball FX",
        STATUS_UNSUPPORTED_DEAD,
        "outside_controller_wizard_v1",
        "Launch adapter knowledge exists, but this is not a Wizard controller config domain in V1.",
        ("Emulators/PinballFX", "LaunchBox/Emulators/PinballFX"),
        (),
        None,
        controller_config=_controller_config(
            "policy",
            "unknown",
            CONFIG_SCOPE_UNKNOWN,
            (),
            read_support=False,
            preview_support=False,
            write_support=False,
            reason="Pinball FX is outside Controller Wizard V1 controller-config ownership.",
        ),
    ),
}

# Exact write allowlists. Unknown variants can inherit inventory hints from their
# base emulator, but they never inherit mutation permission.
LIVE_WRITE_DOMAIN_IDS: Set[str] = {
    "retroarch",
    "dolphin",
    "cemu",
    "pcsx2",
    "duckstation",
    "ppsspp",
    "rpcs3",
    "yuzu",
    "redream",
}
# flycast_dreamcast is deliberately EXCLUDED: audit-only fallback
# (Redream is the primary Dreamcast emulator for Wizard).
SNAPSHOT_WRITE_DOMAIN_IDS: Set[str] = {
    domain_id
    for domain_id, policy in DOMAIN_POLICIES.items()
    if policy.classification in SNAPSHOT_STATUSES
}

DEFAULT_RENDERER_METADATA: Dict[str, Any] = {
    "has_emulator_shaped_renderer": False,
    "emulator_shape": None,
    "live_config_syntax": None,
    "live_write_authority": "none",
}

# Renderer metadata is a UI/chat truth surface, not a write gate. Mutation
# authority still comes from policy classification plus LIVE_WRITE_DOMAIN_IDS.
RENDERER_METADATA_BY_DOMAIN: Dict[str, Dict[str, Any]] = {
    "retroarch": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "retroarch_input_config",
        "live_config_syntax": "retroarch_cfg",
        "live_write_authority": "retroarch",
    },
    "dolphin": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "dolphin_gcpad",
        "live_config_syntax": "dolphin_gcpadnew_ini",
        "live_write_authority": "dolphin",
    },
    "pcsx2": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "pcsx2_keyboard_pad1_ini",
        "live_config_syntax": "pcsx2_ini",
        "live_write_authority": "pcsx2",
    },
    "redream": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "redream_ports_and_profiles",
        "live_config_syntax": "redream_cfg",
        "live_write_authority": "redream",
    },
    "cemu": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "cemu_controller_profiles",
        "live_config_syntax": "cemu_controller_profile_xml",
        "live_write_authority": "cemu",
    },
    "rpcs3": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "rpcs3_pad_profile_preview",
        "live_config_syntax": "rpcs3_yaml",
        "live_write_authority": "rpcs3",
    },
    "duckstation": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "duckstation_settings_ini",
        "live_config_syntax": "duckstation_ini",
        "live_write_authority": "duckstation",
    },
    "ppsspp": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "ppsspp_controls_ini",
        "live_config_syntax": "ppsspp_ini",
        "live_write_authority": "ppsspp",
    },
    "yuzu": {
        "has_emulator_shaped_renderer": True,
        "emulator_shape": "yuzu_qt_config_ini",
        "live_config_syntax": "yuzu_ini",
        "live_write_authority": "yuzu",
    },
}


def normalize_domain_id(domain_id: Optional[str]) -> str:
    """Return the stable lowercase id used for domain policy lookups."""

    return (domain_id or "").strip().lower()


def base_domain_id(domain_id: Optional[str]) -> str:
    """Return the registry/profile base id for a discovered variant."""

    normalized = normalize_domain_id(domain_id)
    if normalized in DOMAIN_POLICIES:
        return normalized
    if "_" in normalized:
        candidate = normalized.split("_", 1)[0]
        if candidate in DOMAIN_POLICIES:
            return candidate
    return normalized


def renderer_metadata_for(domain_id: Optional[str]) -> Dict[str, Any]:
    """Return renderer/provenance truth for UI and chat payloads.

    A renderer can be emulator-shaped without being a live config writer. This
    helper deliberately reports the distinction instead of deriving write
    permission from preview capability.
    """

    metadata = RENDERER_METADATA_BY_DOMAIN.get(normalize_domain_id(domain_id))
    return dict(metadata or DEFAULT_RENDERER_METADATA)


def _inherits_base_policy(normalized: str, base_id: str) -> bool:
    return normalized != base_id and base_id in DOMAIN_POLICIES


def _effective_classification(normalized: str, base_id: str, policy: DomainPolicy) -> str:
    if _inherits_base_policy(normalized, base_id) and policy.classification in SNAPSHOT_STATUSES:
        return STATUS_PREVIEW_ONLY
    return policy.classification


def _effective_reason(normalized: str, base_id: str, policy: DomainPolicy) -> str:
    if _inherits_base_policy(normalized, base_id) and policy.classification in SNAPSHOT_STATUSES:
        return (
            f"Variant/alias is inventoried from {policy.display_name}, but variants do not "
            "inherit snapshot or live-write permission. Add an explicit policy and tests before enabling writes."
        )
    return policy.reason


def _controller_config_reason(
    normalized: str,
    base_id: str,
    policy: DomainPolicy,
) -> str:
    if _inherits_base_policy(normalized, base_id) and policy.classification in SNAPSHOT_STATUSES:
        return (
            f"Variant/alias is inventoried from {policy.display_name}, including controller "
            "config path hints, but it does not inherit live write or snapshot permission."
        )
    return policy.controller_config.reason or policy.reason


def _effective_default_visible_in_wizard(normalized: str, base_id: str, policy: DomainPolicy) -> bool:
    if _inherits_base_policy(normalized, base_id):
        return False
    return bool(policy.default_visible_in_wizard)


def _effective_operator_actionable(normalized: str, base_id: str, policy: DomainPolicy) -> bool:
    if _inherits_base_policy(normalized, base_id):
        return False
    return bool(policy.operator_actionable)


def _effective_hidden_reason(normalized: str, base_id: str, policy: DomainPolicy) -> Optional[str]:
    if _inherits_base_policy(normalized, base_id):
        return (
            f"Duplicate/variant domain inherited from {policy.display_name}; retained for audit truth "
            "but hidden from the default Wizard workflow until explicitly promoted by policy and tests."
        )
    return policy.hidden_reason


def _effective_exclusion_reason(normalized: str, base_id: str, policy: DomainPolicy) -> Optional[str]:
    if _inherits_base_policy(normalized, base_id):
        return _effective_hidden_reason(normalized, base_id, policy)
    return policy.exclusion_reason


def _controller_config_payload(
    normalized: str,
    base_id: str,
    policy: DomainPolicy,
    status: str,
    path_hints: Sequence[str],
    path_resolution: Mapping[str, Any],
    *,
    live_write_enabled: bool,
    snapshot_enabled: bool,
    reason_override: Optional[str] = None,
) -> Dict[str, Any]:
    knowledge = policy.controller_config
    readable_classification = status in {
        STATUS_LIVE,
        STATUS_SNAPSHOT_ONLY,
        STATUS_PREVIEW_ONLY,
    }
    read_support = bool(knowledge.read_support and readable_classification)
    preview_support = bool(knowledge.preview_support and readable_classification)

    # Controller-config write support is intentionally stricter than inventory
    # support: variants may reuse base path knowledge, but only exact domain ids
    # on the live-write allowlist can ever report write_support=True.
    write_support = bool(knowledge.write_support and live_write_enabled)

    return {
        "install_path_source": knowledge.install_path_source,
        "controller_config_path_source": knowledge.controller_config_path_source,
        "config_scope": knowledge.config_scope,
        "path_hints": _merge_hints(knowledge.controller_config_path_hints, path_hints),
        "read_support": read_support,
        "preview_support": preview_support,
        "write_support": write_support,
        "read_strategy": knowledge.read_strategy if read_support else "none",
        "preview_strategy": knowledge.preview_strategy if preview_support else "none",
        "support_evidence": knowledge.support_evidence,
        "path_resolution": dict(path_resolution),
        "actionable": bool(snapshot_enabled or write_support),
        "reason": reason_override or _controller_config_reason(normalized, base_id, policy),
    }


def load_profile_summaries(profiles_dir: Path = PROFILE_DIR) -> Dict[str, ProfileSummary]:
    """Load Console Wizard profile names and formats without importing manager state."""

    summaries: Dict[str, ProfileSummary] = {}
    if not profiles_dir.exists():
        return summaries

    for profile_path in sorted(profiles_dir.glob("*.json")):
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        domain_id = normalize_domain_id(data.get("id") or profile_path.stem)
        summaries[domain_id] = ProfileSummary(
            domain_id=domain_id,
            display_name=str(data.get("name") or domain_id),
            config_format=data.get("config_format"),
        )
    return summaries


def _relative_path(path: Path, drive_root: Path) -> str:
    try:
        return path.resolve().relative_to(drive_root.resolve()).as_posix()
    except Exception:
        return str(path)


def _as_path(value: Any) -> Optional[Path]:
    if value is None:
        return None
    try:
        return Path(value)
    except TypeError:
        return None


def _discovery_path_exists(value: Any, drive_root: Path) -> bool:
    path = _as_path(value)
    if path is None:
        return False
    candidate = path if path.is_absolute() else Path(drive_root) / path
    try:
        return candidate.resolve().exists()
    except (OSError, RuntimeError):
        return False


def _first_discovery(discovered_infos: Iterable[Any]) -> Dict[str, Any]:
    first_by_id: Dict[str, Any] = {}
    for info in discovered_infos:
        info_type = normalize_domain_id(getattr(info, "type", ""))
        if not info_type:
            continue
        first_by_id.setdefault(info_type, info)
        first_by_id.setdefault(base_domain_id(info_type), info)
    return first_by_id


def _pattern_map(registry: EmulatorRegistry) -> Dict[str, EmulatorPattern]:
    return {
        normalize_domain_id(pattern.type): pattern
        for pattern in registry.get_all_patterns().values()
    }


def _merge_hints(*hint_groups: Sequence[str]) -> List[str]:
    merged: List[str] = []
    seen: Set[str] = set()
    for hints in hint_groups:
        for hint in hints:
            normalized = str(hint).replace("\\", "/")
            if normalized in seen:
                continue
            seen.add(normalized)
            merged.append(normalized)
    return merged


ROOT_RELATIVE_HINT_PREFIXES = ("emulators/", "launchbox/", "configs/", "state/")
USER_PROFILE_HINT_MARKERS = ("~/", "%appdata%", "%localappdata%", "appdata/", "documents/")


def _is_drive_absolute_hint(hint: str) -> bool:
    return len(hint) >= 3 and hint[1:3] == ":/"


def _is_portable_path_hint(hint: str) -> bool:
    lower = hint.lower()
    if not hint or "*" in hint:
        return False
    if _is_drive_absolute_hint(hint) or Path(hint).is_absolute():
        return False
    return not any(marker in lower for marker in USER_PROFILE_HINT_MARKERS)


def _is_portable_glob_hint(hint: str) -> bool:
    lower = hint.lower()
    if not hint or "*" not in hint:
        return False
    if _is_drive_absolute_hint(hint) or Path(hint).is_absolute():
        return False
    return not any(marker in lower for marker in USER_PROFILE_HINT_MARKERS)


def _is_root_relative_hint(hint: str) -> bool:
    return hint.lower().startswith(ROOT_RELATIVE_HINT_PREFIXES)


def _append_candidate(candidates: List[Dict[str, Any]], seen: Set[str], drive_root: Path, hint: str) -> None:
    normalized = hint.replace("\\", "/").strip("/")
    if not _is_portable_path_hint(normalized):
        return
    key = normalized.lower()
    if key in seen:
        return
    seen.add(key)
    path = drive_root / Path(normalized)
    candidates.append(
        {
            "path": normalized,
            "exists": path.exists(),
            "source": "policy_candidate",
        }
    )


def _append_glob_candidates(
    candidates: List[Dict[str, Any]],
    seen: Set[str],
    drive_root: Path,
    hint: str,
) -> bool:
    normalized = hint.replace("\\", "/").strip("/")
    if not _is_portable_glob_hint(normalized) or not _is_root_relative_hint(normalized):
        return False

    matches = sorted(
        (path for path in drive_root.glob(normalized) if path.is_file()),
        key=lambda path: path.as_posix().lower(),
    )
    for path in matches[:8]:
        try:
            rel = path.resolve().relative_to(drive_root.resolve()).as_posix()
        except Exception:
            continue
        key = rel.lower()
        if key in seen:
            continue
        seen.add(key)
        candidates.append(
            {
                "path": rel,
                "exists": True,
                "source": "policy_glob_match",
            }
        )
    return bool(matches)


def _controller_path_resolution(
    drive_root: Path,
    discovered_config_path: Optional[Path],
    install_hints: Sequence[str],
    config_hints: Sequence[str],
    controller_hints: Sequence[str],
) -> Dict[str, Any]:
    """Resolve root-relative controller-config candidates without guessing user paths."""

    candidates: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    skipped_user_profile = False
    skipped_pattern = False
    skipped_absolute = False

    if discovered_config_path:
        try:
            rel = discovered_config_path.resolve().relative_to(drive_root.resolve()).as_posix()
            key = rel.lower()
            if key not in seen:
                seen.add(key)
                candidates.append(
                    {
                        "path": rel,
                        "exists": discovered_config_path.exists(),
                        "source": "discovery_config_path",
                    }
                )
        except Exception:
            skipped_absolute = True

    portable_install_hints = [
        hint.replace("\\", "/").strip("/")
        for hint in install_hints
        if _is_portable_path_hint(hint.replace("\\", "/").strip("/"))
        and _is_root_relative_hint(hint.replace("\\", "/").strip("/"))
    ]

    for raw_hint in _merge_hints(config_hints, controller_hints):
        hint = raw_hint.replace("\\", "/").strip("/")
        lower = hint.lower()
        if "*" in hint:
            if not _append_glob_candidates(candidates, seen, drive_root, hint):
                skipped_pattern = True
            continue
        if any(marker in lower for marker in USER_PROFILE_HINT_MARKERS):
            skipped_user_profile = True
            continue
        if _is_drive_absolute_hint(hint) or Path(hint).is_absolute():
            skipped_absolute = True
            continue
        if _is_root_relative_hint(hint):
            _append_candidate(candidates, seen, drive_root, hint)
            continue
        for install_hint in portable_install_hints:
            _append_candidate(candidates, seen, drive_root, f"{install_hint}/{hint}")

    existing = next((candidate for candidate in candidates if candidate["exists"]), None)
    resolved = existing or (candidates[0] if candidates else None)

    if existing:
        status = "resolved_existing"
        reason = "Resolved to an existing root-relative controller config file."
    elif candidates:
        status = "candidate_missing"
        reason = "Backend can infer root-relative controller config candidates, but none exists in this root yet."
    elif skipped_user_profile:
        status = "user_profile_not_portable"
        reason = "Only user-profile controller config paths are known; Wizard does not guess outside the arcade root."
    elif skipped_pattern:
        status = "pattern_only"
        reason = "Only wildcard/pattern controller config paths are known; no deterministic file can be resolved yet."
    elif skipped_absolute:
        status = "outside_root"
        reason = "Discovery pointed outside the configured arcade root; Wizard will not treat that as portable."
    else:
        status = "unresolved"
        reason = "No deterministic controller config path candidate is known."

    return {
        "status": status,
        "resolved_path": resolved["path"] if resolved else None,
        "exists": bool(existing),
        "candidates": candidates[:8],
        "reason": reason,
    }


def _pcsx2_path_resolution_for_visibility(path_resolution: Mapping[str, Any]) -> Dict[str, Any]:
    """Keep PCSX2 visible only when portable discovery is deterministic."""

    adjusted = dict(path_resolution)
    existing = [
        dict(candidate)
        for candidate in adjusted.get("candidates", [])
        if candidate.get("exists")
    ]
    if len(existing) > 1:
        adjusted.update(
            {
                "status": "ambiguous_existing",
                "resolved_path": None,
                "exists": False,
                "reason": (
                    "Multiple portable PCSX2.ini candidates exist under the arcade root; "
                    "Wizard will not choose one automatically."
                ),
            }
        )
    return adjusted


def _pcsx2_visibility_override(
    path_resolution: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    if path_resolution.get("status") != "resolved_existing":
        return None

    return {
        "classification": STATUS_LIVE,
        "reason": (
            "PCSX2 portable config was found under the arcade root. Controller Wizard "
            "may use the dedicated Keyboard INI Pad1 contract when runtime safety gates pass."
        ),
        "controller_reason": (
            "PCSX2 portable PCSX2.ini is resolved for the dedicated Keyboard INI Pad1 lane. "
            "Controller Wizard will not touch user-profile paths or generic PCSX2 writers."
        ),
        "default_visible_in_wizard": True,
        "operator_actionable": True,
        "hidden_reason": None,
        "exclusion_reason": None,
    }


def _registry_install_hints(pattern: Optional[EmulatorPattern], display_name: str) -> List[str]:
    hints = [f"Emulators/{display_name}", f"LaunchBox/Emulators/{display_name}"]
    if pattern:
        hints.extend([f"Emulators/{pattern.display_name}", f"LaunchBox/Emulators/{pattern.display_name}"])
    return hints


def _registry_config_hints(pattern: Optional[EmulatorPattern], display_name: str) -> List[str]:
    if not pattern or not pattern.config_path_pattern:
        return []
    config_pattern = str(pattern.config_path_pattern).replace("\\", "/")
    if config_pattern.startswith("~/"):
        return [config_pattern]
    return [
        f"Emulators/{display_name}/{config_pattern}",
        f"LaunchBox/Emulators/{display_name}/{config_pattern}",
    ]


def build_console_wizard_domain_inventory(
    drive_root: Path,
    discovered_infos: Optional[Iterable[Any]] = None,
    registry: Optional[EmulatorRegistry] = None,
    profiles_dir: Path = PROFILE_DIR,
) -> List[Dict[str, Any]]:
    """Return deterministic classification records for all known Wizard domains."""

    registry = registry or EmulatorRegistry()
    discovered_list = list(discovered_infos or [])
    discoveries = _first_discovery(discovered_list)
    registry_patterns = _pattern_map(registry)
    profiles = load_profile_summaries(profiles_dir)

    known_ids: Set[str] = set(DOMAIN_POLICIES)
    known_ids.update(registry_patterns)
    known_ids.update(profiles)
    known_ids.update(normalize_domain_id(getattr(info, "type", "")) for info in discovered_list)
    known_ids.discard("")

    records = [
        _build_domain_record(domain_id, drive_root, discoveries, registry_patterns, profiles)
        for domain_id in sorted(known_ids)
    ]
    return sorted(records, key=lambda item: (item["sort_rank"], item["id"]))


def build_golden_reference_wizard_capabilities(
    drive_root: Path,
    discovered_infos: Optional[Iterable[Any]] = None,
    registry: Optional[EmulatorRegistry] = None,
    profiles_dir: Path = PROFILE_DIR,
) -> List[Dict[str, Any]]:
    """Return the exact V1 certification inventory without broad-domain inference.

    Registry/profile arguments mirror the broad inventory API for callers, but
    neither can add domains or infer player certification. Discovery contributes
    only install evidence from the actual ``EmulatorInfo`` path fields.
    """

    # ponytail: keep the compatibility signature; the locked inventory must not
    # inherit registry/profile membership or profile-supported player counts.
    _ = (registry, profiles_dir)
    installed_domain_ids: Set[str] = set()
    for info in discovered_infos or ():
        discovered_id = normalize_domain_id(getattr(info, "type", ""))
        if not discovered_id or getattr(info, "enabled", True) is False:
            continue
        has_install_evidence = any(
            _discovery_path_exists(getattr(info, field_name, None), drive_root)
            for field_name in ("path", "executable", "config_path")
        )
        if has_install_evidence:
            installed_domain_ids.add(base_domain_id(discovered_id))

    capabilities: List[Dict[str, Any]] = []
    for inventory_lane, domain_ids in GOLDEN_REFERENCE_WIZARD_LANES_V1.items():
        multiplayer = inventory_lane == "multiplayer"
        for domain_id in domain_ids:
            capabilities.append(
                {
                    "domain_id": domain_id,
                    "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                    "ownership_lane": LANE_WIZARD_CONSOLE,
                    "installed": domain_id in installed_domain_ids,
                    "player_contract": "p1_p2" if multiplayer else "p1_only_inherent",
                    "required_external_gamepad_players": [1, 2] if multiplayer else [1],
                    "certified_external_gamepad_players": [],
                    "certification_status": "pending_native_proof",
                    "binding_mode": "server_resolved_live",
                    "requires_live_rebind": True,
                    "clone_safe": True,
                }
            )
    return capabilities


def domain_policy_for(domain_id: str) -> DomainPolicy:
    """Return explicit policy or a conservative unsupported policy."""

    normalized = normalize_domain_id(domain_id)
    policy = DOMAIN_POLICIES.get(normalized)
    if policy:
        return policy
    base_policy = DOMAIN_POLICIES.get(base_domain_id(normalized))
    if base_policy:
        return base_policy
    return _policy(
        normalized,
        normalized or "Unknown",
        STATUS_UNSUPPORTED_DEAD,
        "controller_wizard",
        "No Console Wizard policy exists for this discovered domain.",
    )


def _build_domain_record(
    domain_id: str,
    drive_root: Path,
    discoveries: Mapping[str, Any],
    registry_patterns: Mapping[str, EmulatorPattern],
    profiles: Mapping[str, ProfileSummary],
) -> Dict[str, Any]:
    normalized = normalize_domain_id(domain_id)
    base_id = base_domain_id(normalized)
    policy = domain_policy_for(normalized)
    pattern = registry_patterns.get(normalized) or registry_patterns.get(base_id)
    profile = profiles.get(normalized) or profiles.get(base_id)
    discovery = discoveries.get(normalized) or discoveries.get(base_id)

    display_name = (
        policy.display_name
        or (getattr(discovery, "name", None) if discovery else None)
        or (profile.display_name if profile else None)
        or (pattern.display_name if pattern else None)
        or normalized
    )
    config_format = policy.config_format or (profile.config_format if profile else None)

    install_path = _as_path(getattr(discovery, "path", None)) if discovery else None
    executable_path = _as_path(getattr(discovery, "executable", None)) if discovery else None
    config_path = _as_path(getattr(discovery, "config_path", None)) if discovery else None

    install_hints = _merge_hints(policy.install_path_hints, _registry_install_hints(pattern, display_name))
    config_hints = _merge_hints(policy.config_path_hints, _registry_config_hints(pattern, display_name))
    if normalized == "pcsx2":
        # The dedicated PCSX2 lane is portable-only.  Registry Documents/AppData
        # hints are useful to generic discovery but are forbidden in Wizard's
        # target contract.
        config_hints = tuple(PCSX2_PORTABLE_CONFIG_HINTS)

    executable_patterns = list(pattern.executable_patterns) if pattern else []
    status = _effective_classification(normalized, base_id, policy)
    reason = _effective_reason(normalized, base_id, policy)
    default_visible_in_wizard = _effective_default_visible_in_wizard(normalized, base_id, policy)
    operator_actionable = _effective_operator_actionable(normalized, base_id, policy)
    hidden_reason = _effective_hidden_reason(normalized, base_id, policy)
    exclusion_reason = _effective_exclusion_reason(normalized, base_id, policy)
    snapshot_enabled = is_snapshot_enabled(normalized)
    live_write_enabled = is_live_write_enabled(normalized)
    preview_enabled = status in {STATUS_LIVE, STATUS_SNAPSHOT_ONLY, STATUS_PREVIEW_ONLY}
    controller_path_resolution = _controller_path_resolution(
        drive_root,
        config_path,
        install_hints,
        config_hints,
        policy.controller_config.controller_config_path_hints,
    )
    controller_reason_override: Optional[str] = None
    if normalized == "pcsx2":
        controller_path_resolution = _pcsx2_path_resolution_for_visibility(controller_path_resolution)
        pcsx2_override = _pcsx2_visibility_override(controller_path_resolution)
        if pcsx2_override:
            status = str(pcsx2_override["classification"])
            reason = str(pcsx2_override["reason"])
            default_visible_in_wizard = bool(pcsx2_override["default_visible_in_wizard"])
            operator_actionable = bool(pcsx2_override["operator_actionable"])
            hidden_reason = pcsx2_override["hidden_reason"]
            exclusion_reason = pcsx2_override["exclusion_reason"]
            controller_reason_override = str(pcsx2_override["controller_reason"])
    controller_config = _controller_config_payload(
        normalized,
        base_id,
        policy,
        status,
        config_hints,
        controller_path_resolution,
        live_write_enabled=live_write_enabled,
        snapshot_enabled=snapshot_enabled,
        reason_override=controller_reason_override,
    )

    return {
        "id": normalized,
        "base_id": base_id,
        "name": display_name,
        "display_name": display_name,
        "classification": status,
        "status": _ui_status_for_classification(status),
        "ownership": policy.ownership,
        "ownership_lane": policy.ownership_lane,
        "default_visible_in_wizard": default_visible_in_wizard,
        "operator_actionable": operator_actionable,
        "hidden_reason": hidden_reason,
        "exclusion_reason": exclusion_reason,
        "reason": reason,
        "profile_backed": bool(profile),
        "registry_backed": bool(pattern),
        "discovered": bool(discovery),
        "enabled": status in {STATUS_LIVE, STATUS_SNAPSHOT_ONLY, STATUS_PREVIEW_ONLY},
        "preview_enabled": preview_enabled,
        "snapshot_enabled": snapshot_enabled,
        "live_write_enabled": live_write_enabled,
        "renderer": renderer_metadata_for(normalized),
        "config_format": config_format,
        "controller_config": controller_config,
        "install_path_source": controller_config["install_path_source"],
        "controller_config_path_source": controller_config["controller_config_path_source"],
        "controller_config_scope": controller_config["config_scope"],
        "controller_config_path_hints": controller_config["path_hints"],
        "controller_config_read_support": controller_config["read_support"],
        "controller_config_preview_support": controller_config["preview_support"],
        "controller_config_write_support": controller_config["write_support"],
        "controller_config_read_strategy": controller_config["read_strategy"],
        "controller_config_preview_strategy": controller_config["preview_strategy"],
        "controller_config_support_evidence": controller_config["support_evidence"],
        "controller_config_path_resolution": controller_config["path_resolution"],
        "controller_config_actionable": controller_config["actionable"],
        "controller_config_reason": controller_config["reason"],
        "visibility": {
            "ownership_lane": policy.ownership_lane,
            "default_visible_in_wizard": default_visible_in_wizard,
            "operator_actionable": operator_actionable,
            "hidden_reason": hidden_reason,
            "exclusion_reason": exclusion_reason,
        },
        "install_path": _relative_path(install_path, drive_root) if install_path else None,
        "executable_path": _relative_path(executable_path, drive_root) if executable_path else None,
        "config_path": _relative_path(config_path, drive_root) if config_path else None,
        "install_path_hints": install_hints,
        "config_path_hints": config_hints,
        "executable_patterns": executable_patterns,
        "sort_rank": _classification_rank(status),
    }


def _classification_rank(classification: str) -> int:
    order = {
        STATUS_LIVE: 0,
        STATUS_SNAPSHOT_ONLY: 1,
        STATUS_PREVIEW_ONLY: 2,
        STATUS_DEFERRED: 3,
        STATUS_EXCLUDED: 4,
        STATUS_UNSUPPORTED_DEAD: 5,
    }
    return order.get(classification, 9)


def _ui_status_for_classification(classification: str) -> str:
    if classification in {STATUS_LIVE, STATUS_SNAPSHOT_ONLY, STATUS_PREVIEW_ONLY}:
        return "ok"
    if classification == STATUS_DEFERRED:
        return "pending"
    return "excluded"


def domain_record_by_id(
    domain_id: str,
    drive_root: Path,
    discovered_infos: Optional[Iterable[Any]] = None,
    registry: Optional[EmulatorRegistry] = None,
    profiles_dir: Path = PROFILE_DIR,
) -> Dict[str, Any]:
    """Convenience lookup for manager safety gates."""

    target_id = normalize_domain_id(domain_id)
    for record in build_console_wizard_domain_inventory(drive_root, discovered_infos, registry, profiles_dir):
        if record["id"] == target_id or record["base_id"] == target_id:
            return record
    return _build_domain_record(
        target_id,
        drive_root,
        {},
        _pattern_map(registry or EmulatorRegistry()),
        load_profile_summaries(profiles_dir),
    )


def domain_ids_for_classifications(
    classifications: Set[str],
    drive_root: Path,
    discovered_infos: Optional[Iterable[Any]] = None,
    registry: Optional[EmulatorRegistry] = None,
    profiles_dir: Path = PROFILE_DIR,
) -> Set[str]:
    """Return ids currently classified in the provided set."""

    return {
        record["id"]
        for record in build_console_wizard_domain_inventory(drive_root, discovered_infos, registry, profiles_dir)
        if record["classification"] in classifications
    }


def is_live_write_enabled(domain_id: str) -> bool:
    normalized = normalize_domain_id(domain_id)
    policy = DOMAIN_POLICIES.get(normalized)
    return bool(
        normalized in LIVE_WRITE_DOMAIN_IDS
        and policy
        and policy.classification in LIVE_WRITE_STATUSES
    )


def is_snapshot_enabled(domain_id: str) -> bool:
    normalized = normalize_domain_id(domain_id)
    policy = DOMAIN_POLICIES.get(normalized)
    return bool(
        normalized in SNAPSHOT_WRITE_DOMAIN_IDS
        and policy
        and policy.classification in SNAPSHOT_STATUSES
    )
