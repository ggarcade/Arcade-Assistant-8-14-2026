from __future__ import annotations

import re
from typing import Dict, Iterable, List, Mapping, Optional, Tuple


def normalize_platform(name: str) -> str:
    """Historical helper: normalize PS2 synonyms.

    Kept for backward compatibility; prefer normalize_key for adapter matching.
    """
    if not isinstance(name, str):
        return name
    n = name.strip().lower()
    ps2 = {
        "playstation 2",
        "sony playstation 2",
        "ps2",
        "playstation2",
    }
    if n in ps2:
        return "Sony PlayStation 2"
    return name


_PLATFORM_SYNONYMS: Dict[str, str] = {
    # === Nintendo Consoles ===
    "nes": "nintendo entertainment system",
    "famicom": "nintendo entertainment system",
    "nintendo entertainment system": "nintendo entertainment system",
    "snes": "super nintendo entertainment system",
    "super nintendo": "super nintendo entertainment system",
    "super nintendo entertainment system": "super nintendo entertainment system",
    "n64": "nintendo 64",
    "nintendo 64": "nintendo 64",
    "gamecube": "nintendo gamecube",
    "nintendo gamecube": "nintendo gamecube",
    "gc": "nintendo gamecube",
    "wii": "nintendo wii",
    "nintendo wii": "nintendo wii",
    # === Nintendo Handhelds ===
    "gameboy": "nintendo game boy",
    "game boy": "nintendo game boy",
    "nintendo game boy": "nintendo game boy",
    "gba": "nintendo game boy advance",
    "game boy advance": "nintendo game boy advance",
    "nintendo game boy advance": "nintendo game boy advance",
    "ds": "nintendo ds",
    "nintendo ds": "nintendo ds",
    # === Sony ===
    "ps1": "sony playstation",
    "psx": "sony playstation",
    "playstation": "sony playstation",
    "playstation 1": "sony playstation",
    "sony playstation": "sony playstation",
    "ps2": "sony playstation 2",
    "playstation 2": "sony playstation 2",
    "playstation2": "sony playstation 2",
    "sony playstation 2": "sony playstation 2",
    "ps3": "sony playstation 3",
    "ps 3": "sony playstation 3",
    "playstation 3": "sony playstation 3",
    "sony playstation 3": "sony playstation 3",
    "rpcs3": "sony playstation 3",
    # === Sega ===
    "genesis": "sega genesis",
    "mega drive": "sega genesis",
    "megadrive": "sega genesis",
    "sega genesis": "sega genesis",
    "master system": "sega master system",
    "sega master system": "sega master system",
    "saturn": "sega saturn",
    "sega saturn": "sega saturn",
    "dreamcast": "sega dreamcast",
    "sega dreamcast": "sega dreamcast",
    "naomi": "sega naomi",
    "sega naomi": "sega naomi",
    "model 2": "sega model 2",
    "sega model 2": "sega model 2",
    "model 3": "sega model 3",
    "sega model 3": "sega model 3",
    # === Arcade / MAME ===
    "arcade": "arcade",
    "mame": "arcade",
    "arcade mame": "arcade",
    # === Sammy / SNK ===
    "atomiswave": "sammy atomiswave",
    "sammy atomiswave": "sammy atomiswave",
    "neo geo": "snk neo geo aes",
    "neogeo": "snk neo geo aes",
    "snk neo geo aes": "snk neo geo aes",
    # === Atari ===
    "atari": "atari 2600",
    "atari 2600": "atari 2600",
    # === NEC ===
    "turbografx": "turbografx-16",
    "tg16": "turbografx-16",
    "pc engine": "turbografx-16",
    "turbografx-16": "turbografx-16",
    # === Specialty ===
    "teknoparrot": "teknoparrot",
    "tekno parrot": "teknoparrot",
    "daphne": "daphne",
    "hypseus": "daphne",
    "laserdisc": "daphne",
    "laser disc": "daphne",
    "american laser games": "american laser games",
    "alg": "american laser games",
}


# Curated from backend _PLATFORM_SYNONYMS, gateway PLATFORM_ALIASES, and PLATFORM_HINT_ALIASES.
# Generated resolver keys already cover names like NES/SNES/PS2 and suffixes like Genesis.
CURATED_PLATFORM_ALIAS_TARGETS: Dict[str, str] = {
    # LoRa hears "Demon Attack from 2600"; explicit numeric aliases are required
    # because the gateway correctly refuses generated all-number platform guesses.
    "2600": "Atari 2600",
    "atari 2600": "Atari 2600",
    "vcs": "Atari 2600",
    "famicom": "Nintendo Entertainment System",
    "n64": "Nintendo 64",
    "atari vcs": "Atari 2600",
    "7800": "Atari 7800",
    "atari 7800": "Atari 7800",
    "mega drive": "Sega Genesis",
    "megadrive": "Sega Genesis",
    "ps1": "Sony Playstation",
    "psx": "Sony Playstation",
    "playstation 1": "Sony Playstation",
    # WHY(LORA-PS1-DUCKSTATION): spoken "Sony Playstation" must lock to the
    # base PS1 shelf, not the broader PlayStation family bucket or PSX guns.
    "sony playstation": "Sony Playstation",
    # WHY(LORA-PS2): typed/spoken "PS2" must lock to the base PS2 lane
    # before fuzzy matching can pick a similarly named RetroArch/PS1/PSP title.
    "ps2": "Sony Playstation 2",
    "playstation 2": "Sony Playstation 2",
    "playstation2": "Sony Playstation 2",
    "sony ps2": "Sony Playstation 2",
    "sony playstation 2": "Sony Playstation 2",
    "sony playstation2": "Sony Playstation 2",
    # WHY(LORA-PS3-RPCS3): explicit PS3 wording must lock to the base RPCS3
    # lane before fuzzy matching can drift into PS1/PS2/PSP or PS3 Gun Games.
    "ps3": "Sony Playstation 3",
    "playstation 3": "Sony Playstation 3",
    "playstation3": "Sony Playstation 3",
    "sony ps3": "Sony Playstation 3",
    "sony playstation 3": "Sony Playstation 3",
    "sony playstation3": "Sony Playstation 3",
    "rpcs3": "Sony Playstation 3",
    "gc": "Nintendo GameCube",
    "gamecube": "Nintendo GameCube",
    "game cube": "Nintendo GameCube",
    "gcn": "Nintendo GameCube",
    # WHY(LORA-WII-GUN-GAMES): explicit Wii U aliases must outrank the shorter
    # live "wii" fallback so Wii U requests never bleed into the gun shelf.
    "wii u": "Nintendo Wii U",
    "wiiu": "Nintendo Wii U",
    "nintendo wii u": "Nintendo Wii U",
    # WHY(LORA-WII-GUN-GAMES): the live cabinet currently exposes Wii only as
    # the Wii Gun Games shelf; explicit gun wording must lock there instead of
    # drifting into Wii U/GameCube/global Nintendo matches.
    "wii gun games": "Wii Gun Games",
    "wii gun": "Wii Gun Games",
    "wii guns": "Wii Gun Games",
    "wii light gun": "Wii Gun Games",
    "wii light guns": "Wii Gun Games",
    "wii shooter": "Wii Gun Games",
    "wii shooters": "Wii Gun Games",
    # WHY(LORA-REDREAM-DREAMCAST): LoRa must lock spoken Dreamcast/DC requests
    # to the cabinet's ReDream lane before global title matching can pick another port.
    "dreamcast": "Sega Dreamcast",
    "sega dreamcast": "Sega Dreamcast",
    "dc": "Sega Dreamcast",
    # WHY(LORA-NAOMI-FLYCAST): explicit Naomi wording must lock to the base
    # arcade-board shelf before fuzzy matching can drift into Dreamcast ports or Naomi Gun Games.
    "naomi": "Sega Naomi",
    "sega naomi": "Sega Naomi",
    # WHY(LORA-PINBALL-FX): FX2/FX3 are table libraries; exact suffix aliases
    # must filter to the named shelf while bare "pinball" remains browse text.
    "fx2": "Pinball FX2",
    "pinball fx2": "Pinball FX2",
    "pinball fx 2": "Pinball FX2",
    "pinball fx two": "Pinball FX2",
    "fx3": "Pinball FX3",
    "pinball fx3": "Pinball FX3",
    "pinball fx 3": "Pinball FX3",
    "pinball fx three": "Pinball FX3",
    "gb": "Nintendo Game Boy",
    "gba": "Nintendo Game Boy Advance",
    "gbc": "Nintendo Game Boy Color",
    "psp": "Sony PSP",
    "sony psp": "Sony PSP",
    "playstation portable": "Sony PSP",
    "psp minis": "Sony PSP Minis",
    "sony psp minis": "Sony PSP Minis",
    "playstation minis": "Sony PSP Minis",
    "tg16": "NEC TurboGrafx-16",
    "pc engine": "NEC TurboGrafx-16",
    "turbografx": "NEC TurboGrafx-16",
    "turbo grafx": "NEC TurboGrafx-16",
    "turbo grafx 16": "NEC TurboGrafx-16",
    "neo geo": "SNK Neo Geo AES",
    "neogeo": "SNK Neo Geo AES",
    "hypseus": "Daphne",
    "laserdisc": "Daphne",
    "laser disc": "Daphne",
    "alg": "American Laser Games",
}


_ARCADE_FAMILY_PLATFORMS = {
    "American Laser Games",
    "Arcade",
    "Arcade MAME",
    "Atomiswave Gun Games",
    "Daphne",
    "MAME",
    "MAME Gun Games",
    "Model 2 Gun Games",
    "Model 3 Gun Games",
    "Naomi Gun Games",
    "Sammy Atomiswave",
    "Sega Model 2",
    "Sega Model 3",
    "Sega Naomi",
    "Taito Type X",
    "TeknoParrot Arcade",
    "TeknoParrot Gun Games",
}


def _compact_platform_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name or "").casefold())


def _platform_tokens(name: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(name or "").casefold()))


def _contains_any_phrase(name: str, phrases: Iterable[str]) -> bool:
    normalized = re.sub(r"\s+", " ", str(name or "").casefold()).strip()
    return any(phrase in normalized for phrase in phrases)


def _family_platform_aliases(platforms: Iterable[str]) -> Dict[str, List[str]]:
    platform_set = {p.strip() for p in platforms if isinstance(p, str) and p.strip()}

    def take(predicate):
        return sorted([platform for platform in platform_set if predicate(platform)])

    return {
        "arcade": sorted(
            set(
                take(
                    lambda platform: platform in _ARCADE_FAMILY_PLATFORMS
                    or _contains_any_phrase(platform, ("arcade", "mame", "teknoparrot"))
                )
            )
        ),
        "nintendo": take(
            lambda platform: "nintendo" in platform.casefold()
            or _contains_any_phrase(platform, ("game boy", "gamecube", "wii", "switch"))
            or bool(_platform_tokens(platform) & {"nes", "snes", "n64", "gba", "gbc"})
        ),
        "playstation": take(
            lambda platform: "playstation" in platform.casefold()
            or bool(_platform_tokens(platform) & {"ps1", "ps2", "ps3", "ps4", "ps5", "psp", "psx", "vita"})
        ),
        "sega": take(
            lambda platform: "sega" in platform.casefold()
            or _contains_any_phrase(platform, ("genesis", "mega drive", "saturn", "dreamcast", "game gear", "master system"))
            or "32x" in _platform_tokens(platform)
        ),
        "atari": take(
            lambda platform: "atari" in platform.casefold()
            or bool(_platform_tokens(platform) & {"2600", "5200", "7800", "lynx", "jaguar"})
        ),
        "xbox": take(lambda platform: "xbox" in platform.casefold()),
        "pc": take(lambda platform: bool(_platform_tokens(platform) & {"pc", "windows", "dos", "steam"})),
    }


def _resolve_live_alias_target(alias: str, target: str, platforms: Iterable[str], logger=None) -> Optional[str]:
    live_platforms = [p.strip() for p in platforms if isinstance(p, str) and p.strip()]
    target_text = str(target or "").strip()
    if not target_text:
        if logger:
            logger.warning("Dropping platform alias '%s' because its configured target is empty", alias)
        return None

    exact_match = next((platform for platform in live_platforms if platform.casefold() == target_text.casefold()), None)
    if exact_match:
        return exact_match

    target_key = _compact_platform_key(target_text)
    compact_matches = [platform for platform in live_platforms if _compact_platform_key(platform) == target_key]
    if len(compact_matches) == 1:
        return compact_matches[0]

    substring_matches = [
        platform
        for platform in live_platforms
        if target_key and target_key in _compact_platform_key(platform)
    ]
    if len(substring_matches) == 1:
        return substring_matches[0]
    if len(substring_matches) > 1:
        if logger:
            logger.warning(
                "Dropping platform alias '%s' because target '%s' matched multiple live platforms: %s",
                alias,
                target_text,
                sorted(substring_matches),
            )
        return None

    if logger:
        logger.warning(
            "Dropping platform alias '%s' because target '%s' is not in the live LaunchBox platform list",
            alias,
            target_text,
        )
    return None


def build_platform_alias_contract(
    platforms: Iterable[str],
    logger=None,
    curated_alias_targets: Optional[Mapping[str, str]] = None,
) -> Dict[str, List[str]]:
    """Build the live /platform-aliases contract without emitting dead targets."""
    live_platforms = [p.strip() for p in platforms if isinstance(p, str) and p.strip()]

    def find_exact_live_platform(target: str) -> Optional[str]:
        target_text = str(target or "").strip()
        target_key = _compact_platform_key(target_text)
        return next(
            (
                platform
                for platform in live_platforms
                if platform.casefold() == target_text.casefold()
                or _compact_platform_key(platform) == target_key
            ),
            None,
        )

    aliases = {
        key: values
        for key, values in _family_platform_aliases(live_platforms).items()
        if values
    }
    alias_targets = curated_alias_targets if curated_alias_targets is not None else CURATED_PLATFORM_ALIAS_TARGETS

    for alias, target in sorted(alias_targets.items()):
        live_target = _resolve_live_alias_target(alias, target, live_platforms, logger=logger)
        if live_target:
            aliases[alias] = [live_target]

    base_wii = find_exact_live_platform("Nintendo Wii")
    wii_gun_games = find_exact_live_platform("Wii Gun Games")
    if base_wii:
        aliases["wii"] = [base_wii]
        aliases["nintendo wii"] = [base_wii]
    elif wii_gun_games:
        # WHY(LORA-WII-GUN-GAMES): bare Wii is allowed to mean the live gun shelf
        # only while base Nintendo Wii is absent. Exact matching prevents Wii U
        # from being mistaken for base Wii.
        aliases["wii"] = [wii_gun_games]
        aliases["nintendo wii"] = [wii_gun_games]

    return aliases


def normalize_key(name: str) -> str:
    """Normalize platform name into a lowercase canonical key for adapter matching.

    - Strips trailing qualifiers like 'Gun Games', '(Light Guns)'.
    - Applies known synonym folding (e.g., 'psx' -> 'sony playstation').
    - Returns the best-effort canonical key (lowercase string).
    """
    if not isinstance(name, str) or not name:
        return ""
    s = name.strip().lower()
    # Remove '(light guns)' and similar parentheticals
    s = re.sub(r"\(.*?light\s*guns.*?\)", "", s)
    # Remove 'light gun games' / 'gun games'
    s = s.replace("light gun games", "").replace("gun games", "")
    s = s.strip()
    # Collapse whitespace
    s = re.sub(r"\s+", " ", s)
    # Apply synonyms
    return _PLATFORM_SYNONYMS.get(s, s)


def resolve_platform_filter(name: str, platforms: Iterable[str]) -> Tuple[Optional[str], bool]:
    """Resolve a requested platform to live library casing without inventing names."""
    if not isinstance(name, str):
        return None, False

    requested = name.strip()
    if not requested or requested.casefold() == "all":
        return None, True

    for platform in platforms:
        if not isinstance(platform, str):
            continue
        canonical_platform = platform.strip()
        if canonical_platform and canonical_platform.casefold() == requested.casefold():
            return canonical_platform, True

    # Unknown filters must stay empty instead of dropping the platform and returning every game.
    return None, False
