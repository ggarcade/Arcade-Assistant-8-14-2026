"""Cemu Adapter for Nintendo Wii U games.

Launches Wii U games via Cemu emulator.
Supports both .wud/.wux disc images and .rpx executables.
"""

from typing import Any, Dict, List, Optional
from pathlib import Path
import logging

from .adapter_utils import (
    find_emulator_exe,
    dry_run_enabled,
    success_with_command,
    get_game_rom_path,
)
from backend.constants.drive_root import resolve_runtime_path
from backend.services.platform_names import normalize_key

logger = logging.getLogger(__name__)


def is_enabled(manifest: Dict[str, Any]) -> bool:
    """Check if Cemu adapter should be enabled."""
    return True


def can_handle(game: Any, manifest: Dict[str, Any], return_reason: bool = False):
    """Check if this adapter can handle the given game.
    
    Handles Nintendo Wii U platform games.
    """
    platform = getattr(game, 'platform', None) or (game.get('platform') if isinstance(game, dict) else '')
    key = normalize_key(platform or '')
    
    # Match various Wii U platform naming conventions
    wii_u_keys = {'nintendo wii u', 'wii u', 'wiiu'}
    ok = key in wii_u_keys
    
    if return_reason:
        return ok, f"platform_key={key}"
    return ok


def _manifest_cemu_flags(manifest: Dict[str, Any]) -> List[str]:
    """Return operator-provided Cemu flags without hiding malformed config."""
    if not isinstance(manifest, dict):
        logger.warning("Ignoring Cemu manifest flags: manifest is %s, expected dict", type(manifest).__name__)
        return []

    emulators = manifest.get("emulators", {})
    if not emulators:
        return []
    if not isinstance(emulators, dict):
        logger.warning("Ignoring Cemu manifest flags: emulators block is %s, expected dict", type(emulators).__name__)
        return []

    cemu_cfg = emulators.get("cemu", {})
    if not cemu_cfg:
        return []
    if not isinstance(cemu_cfg, dict):
        logger.warning("Ignoring Cemu manifest flags: emulators.cemu is %s, expected dict", type(cemu_cfg).__name__)
        return []

    raw_flags = cemu_cfg.get("flags", [])
    if raw_flags in (None, ""):
        return []
    if not isinstance(raw_flags, list):
        logger.warning("Ignoring Cemu manifest flags: emulators.cemu.flags is %s, expected list", type(raw_flags).__name__)
        return []

    flags: List[str] = []
    for flag in raw_flags:
        text = str(flag).strip()
        if text:
            flags.append(text)
    return flags


def _build_cemu_args(rom_path: Path, manifest: Dict[str, Any]) -> List[str]:
    """Build a single Cemu game-launch command shape: flags, then -g <rom>."""
    manifest_flags = _manifest_cemu_flags(manifest)
    args: List[str] = []
    for flag in manifest_flags or ["-f"]:
        normalized = flag.strip().lower()
        if normalized in {"-g", "--game"} or "%romfile%" in normalized:
            # WHY(LORA-WII-U-CEMU): LaunchBox stores Cemu's game switch in the
            # manifest flags, but the adapter owns the ROM value. Keeping both
            # created "-f -g -g <rom>", which Cemu cannot audit cleanly.
            continue
        args.append(flag)

    normalized_args = {arg.strip().lower() for arg in args}
    if "-f" not in normalized_args and "--fullscreen" not in normalized_args:
        args.insert(0, "-f")

    args.extend(["-g", str(rom_path)])
    return args


def resolve(game: Any, manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve Cemu launch configuration.
    
    Args:
        game: Game object with rom_path and other metadata
        manifest: Launcher configuration manifest
        
    Returns:
        Dict with exe, args, cwd keys for launching
    """
    # Find Cemu executable
    exe = None
    # Read from launchers.json manifest
    manifest_exe = manifest.get("emulators", {}).get("cemu", {}).get("exe", "")
    if manifest_exe:
        resolved = resolve_runtime_path(manifest_exe)
        if resolved and resolved.exists():
            exe = resolved

    if not exe:
        exe = find_emulator_exe('cemu')
    if not exe:
        return {"success": False, "message": "MISSING-EMU: emulators.cemu.exe - Cemu not found"}
    
    # Get ROM path
    rom_path = get_game_rom_path(game)
    if not rom_path:
        return {"success": False, "message": "MISSING-ROM: No ROM path found for Wii U game"}
    
    p = Path(str(rom_path))
    if not p.is_absolute():
        try:
            from backend.constants.a_drive_paths import LaunchBoxPaths
            p = (LaunchBoxPaths.LAUNCHBOX_ROOT / p).resolve()
        except Exception as exc:
            logger.warning("Cemu ROM path fallback used for %s: %s", rom_path, exc)
            p = p.resolve()
    
    if not p.exists():
        return {"success": False, "message": f"ROM not found: {p}"}
    
    args = _build_cemu_args(p, manifest)
    
    return {
        "exe": str(exe),
        "args": args,
        "cwd": str(exe.parent),
        "notes": f"cemu:rom={p.name}",
        "no_pipe": True,
    }


def launch(game: Any, manifest: Dict[str, Any], runner) -> Dict[str, Any]:
    """Launch Wii U game via Cemu.
    
    Args:
        game: Game object
        manifest: Launcher configuration
        runner: Process runner instance
        
    Returns:
        Launch result dict
    """
    cfg = resolve(game, manifest)
    if not cfg.get('exe'):
        return cfg
    
    exe = Path(cfg['exe'])
    args = cfg['args']
    
    if dry_run_enabled():
        out = success_with_command(exe, args)
        out.update({
            "resolved_file": cfg.get('cwd', ''),
            "message": cfg.get('notes', 'dry-run'),
        })
        return out
    
    return runner.run(cfg)
