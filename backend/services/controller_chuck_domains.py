"""Controller Chuck arcade emulator domain registry.

This module is the backend source of truth for what Controller Chuck knows
about arcade emulator controller-configuration domains.  It is completely
independent from Controller Wizard's domain registry
(console_wizard_domains.py).

OWNERSHIP BOUNDARY
------------------
Controller Chuck owns arcade-cabinet-facing emulator configs: (MAME + mame_gamepad + model2 + supermodel + arcade profiles) -- PERMANENT BOUNDARY per AGENTS.md chuck_lane_lock: ONLY arcade, NEVER RetroArch/console.
    MAME, MAME Gamepad, Sega Model 2, Supermodel (Model 3).

Controller Wizard owns handheld/console emulator configs:
    RetroArch, Dolphin, Cemu, RPCS3, Redream, DuckStation, PPSSPP,
    Yuzu, Citra, Xenia, Vita3K, Flycast Dreamcast (fallback).

WHAT THIS MODULE DOES
---------------------
* Declares Chuck's 4 arcade emulator domains with install/config paths.
* Each domain has read_support=True, preview_support=True, and write_support=True.
* All 4 domains are CHUCK_STATUS_LIVE with full write capability (Phase 2b).
* Provides lookup functions for Chuck config preview and write routes.

WHAT THIS MODULE DOES NOT DO
-----------------------------
* Does NOT import or reference any Wizard domain, lane, or policy.
* Does NOT modify Wizard's EXCLUDED entries for Chuck domains.
* Does NOT contain write service logic (see chuck_config_writer.py).
* Does NOT contain any fetch calls, frontend code, or UI concerns.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Sequence


# ---------------------------------------------------------------------------
# Domain status constants (Chuck-scoped; not shared with Wizard)
# ---------------------------------------------------------------------------

CHUCK_STATUS_PREVIEW_ONLY = "preview_only"
CHUCK_STATUS_LIVE = "live"

WIZARD_OWNED_DOMAIN_IDS = frozenset(
    {
        "retroarch",
        "dolphin",
        "cemu",
        "rpcs3",
        "redream",
        "duckstation",
        "ppsspp",
        "yuzu",
        "citra",
        "xenia",
        "vita3k",
        "flycast",
        "flycast_console",
    }
)

WIZARD_OWNED_DOMAIN_LABELS = {
    "cemu": "CEMU/Wii U",
    "flycast": "Flycast console",
    "flycast_console": "Flycast console",
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ChuckControllerConfig:
    """Controller-config knowledge for one Chuck-owned arcade domain."""

    config_scope: str
    config_path_hints: Sequence[str] = field(default_factory=tuple)
    config_format: str = "ini"
    read_support: bool = False
    preview_support: bool = False
    write_support: bool = False
    read_strategy: str = "none"
    preview_strategy: str = "none"
    support_evidence: str = ""


@dataclass(frozen=True)
class ChuckDomain:
    """Policy entry for one Chuck-owned arcade emulator domain."""

    domain_id: str
    display_name: str
    status: str
    install_path_hints: Sequence[str] = field(default_factory=tuple)
    config_path_hints: Sequence[str] = field(default_factory=tuple)
    controller_config: ChuckControllerConfig = field(
        default_factory=lambda: ChuckControllerConfig(config_scope="global")
    )


# ---------------------------------------------------------------------------
# Chuck's 4 arcade emulator domains
# ---------------------------------------------------------------------------

CHUCK_DOMAINS: Dict[str, ChuckDomain] = {

    "mame": ChuckDomain(
        domain_id="mame",
        display_name="MAME Arcade Controls",
        status=CHUCK_STATUS_LIVE,
        install_path_hints=("Emulators/MAME", "LaunchBox/Emulators/MAME"),
        config_path_hints=(
            "Emulators/MAME/cfg/default.cfg",
            "Emulators/MAME/ctrlr/arcade.cfg",
        ),
        controller_config=ChuckControllerConfig(
            config_scope="global",
            config_path_hints=(
                "mame.ini",
                "cfg/default.cfg",
                "ctrlr/arcade.cfg",
            ),
            config_format="ini",
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence=(
                "MAME cfg/default.cfg and ctrlr/arcade.cfg are INI-style text; "
                "Chuck can read, preview, and write arcade control mappings."
            ),
        ),
    ),

    "mame_gamepad": ChuckDomain(
        domain_id="mame_gamepad",
        display_name="MAME Gamepad Arcade Controls",
        status=CHUCK_STATUS_LIVE,
        install_path_hints=("Emulators/MAME", "LaunchBox/Emulators/MAME"),
        config_path_hints=(
            "Emulators/MAME/cfg/default.cfg",
            "Emulators/MAME/ctrlr/arcade.cfg",
        ),
        controller_config=ChuckControllerConfig(
            config_scope="global",
            config_path_hints=(
                "mame.ini",
                "cfg/default.cfg",
                "ctrlr/arcade.cfg",
            ),
            config_format="ini",
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence=(
                "MAME Gamepad uses the same cfg/ctrlr paths as MAME; "
                "Chuck can read, preview, and write arcade gamepad control entries."
            ),
        ),
    ),

    "model2": ChuckDomain(
        domain_id="model2",
        display_name="Sega Model 2 Arcade Controls",
        status=CHUCK_STATUS_LIVE,
        install_path_hints=("Emulators/Sega Model 2", "Emulators/Model2", "LaunchBox/Emulators/Model2"),
        config_path_hints=("Emulators/Sega Model 2/EMULATOR.INI", "Emulators/Model2/EMULATOR.INI"),
        controller_config=ChuckControllerConfig(
            config_scope="global",
            config_path_hints=(
                "Emulators/Sega Model 2/EMULATOR.INI",
                "Emulators/Model2/EMULATOR.INI",
            ),
            config_format="ini",
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence=(
                "Model 2 EMULATOR.INI is INI-style text with input/control sections; "
                "Chuck can read, preview, and write arcade button mappings."
            ),
        ),
    ),

    "supermodel": ChuckDomain(
        domain_id="supermodel",
        display_name="Supermodel Model 3 Arcade Controls",
        status=CHUCK_STATUS_LIVE,
        install_path_hints=(
            "Emulators/Super Model",
            "Emulators/Supermodel",
            "LaunchBox/Emulators/Supermodel",
        ),
        config_path_hints=("Emulators/Super Model/Config/Supermodel.ini", "Emulators/Supermodel/Config/Supermodel.ini"),
        controller_config=ChuckControllerConfig(
            config_scope="global",
            config_path_hints=(
                "Emulators/Super Model/Config/Supermodel.ini",
                "Emulators/Supermodel/Config/Supermodel.ini",
            ),
            config_format="ini",
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="line_config_reader",
            preview_strategy="controller_key_preview",
            support_evidence=(
                "Supermodel Config/Supermodel.ini is INI-style text; "
                "Chuck can read, preview, and write Model 3 arcade input mappings."
            ),
        ),
    ),

    # CHUCK-2/D7 (Greg 2026-06-11): Demul and flycast_arcade are absent here.
    # Gun Build emulators belong to Gunner; non-gun Naomi/Atomiswave input stays
    # in Wiz's RetroArch canonical configs. R0 fixtures remain as Gunner groundwork

    "arcade_profiles": ChuckDomain(
        domain_id="arcade_profiles",
        display_name="Arcade Profiles (Chuck overrides)",
        status=CHUCK_STATUS_LIVE,
        install_path_hints=("config", "profiles"),
        config_path_hints=("config/profiles",),
        controller_config=ChuckControllerConfig(
            config_scope="profile",
            config_path_hints=(),
            config_format="json",
            read_support=True,
            preview_support=True,
            write_support=True,
            read_strategy="json",
            preview_strategy="profile_preview",
            support_evidence="Arcade profile_game_override for Chuck lanes.",
        ),
    ),
    # under backend/tests/fixtures/chuck_native_configs/.
}


# ---------------------------------------------------------------------------
# Lookup helpers
# ---------------------------------------------------------------------------

def get_chuck_domain(domain_id: str) -> Optional[ChuckDomain]:
    """Return a Chuck domain by ID, or None if not Chuck-owned."""
    normalized = (domain_id or "").strip().lower()
    return CHUCK_DOMAINS.get(normalized)


def is_chuck_domain(domain_id: str) -> bool:
    """Return True if the domain is owned by Controller Chuck."""
    return get_chuck_domain(domain_id) is not None


def is_wizard_owned_domain(domain_id: str) -> bool:
    """Return True when a requested domain is permanently Wiz-owned."""
    normalized = (domain_id or "").strip().lower()
    return normalized in WIZARD_OWNED_DOMAIN_IDS


def forbidden_chuck_domain_message(domain_id: str) -> Optional[str]:
    """Return the lane-lock rejection message for a non-Chuck domain."""
    normalized = (domain_id or "").strip().lower()
    if not is_wizard_owned_domain(normalized):
        return None
    label = WIZARD_OWNED_DOMAIN_LABELS.get(normalized, normalized or "that emulator")
    return (
        f"{label} is Wiz-owned. Controller Chuck only owns arcade lanes: "
        "mame, mame_gamepad, model2, supermodel, and arcade_profiles overrides."
    )


def list_chuck_domain_ids() -> list[str]:
    """Return all Chuck-owned domain IDs."""
    return list(CHUCK_DOMAINS.keys())
