from __future__ import annotations

import re
from typing import Dict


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
