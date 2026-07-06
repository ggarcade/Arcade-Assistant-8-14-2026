from typing import Any, Dict, Tuple
from pathlib import Path
from .adapter_utils import (
    find_emulator_exe,
    dry_run_enabled,
    success_with_command,
    resolve_rom_for_launch,
    get_game_rom_path,
    launch_fullscreen_enabled,
    launch_nogui_enabled,
)
from backend.constants.a_drive_paths import LaunchBoxPaths
from backend.services.platform_names import normalize_key


_GUN_PLATFORM_MARKERS = ("gun", "light gun", "lightgun", "gun games")


def is_enabled(manifest: Dict[str, Any]) -> bool:
    return True


def _is_gun_platform(raw_platform: str) -> bool:
    raw_key = (raw_platform or "").strip().lower()
    return any(marker in raw_key for marker in _GUN_PLATFORM_MARKERS)


def can_handle(game: Any, manifest: Dict[str, Any], return_reason: bool = False):
    raw = (getattr(game, 'platform', None) or (game.get('platform') if isinstance(game, dict) else '') or '')
    key = normalize_key(raw)
    rejected_gun_lane = _is_gun_platform(raw)
    ok = key == 'sony playstation' and not rejected_gun_lane
    if return_reason:
        return ok, f"platform_key={key}; raw_platform={raw}; rejected_gun_lane={rejected_gun_lane}"
    return ok


def _absolute_launchbox_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    launchbox_relative = (LaunchBoxPaths.LAUNCHBOX_ROOT / path).resolve()
    if launchbox_relative.exists():
        return launchbox_relative
    drive_relative = (Path(LaunchBoxPaths.AA_DRIVE_ROOT) / path).resolve()
    if drive_relative.exists():
        return drive_relative
    return launchbox_relative


def resolve(game: Any, manifest: Dict[str, Any]) -> Dict[str, Any]:
    exe = find_emulator_exe('duckstation')
    if not exe:
        return {"success": False, "message": "MISSING-EMU: emulators.DuckStation.executable_path"}
    resolved, extracted_root, notes = resolve_rom_for_launch(game, 'duckstation')
    if not resolved:
        # Include stem + tried_exts for parity
        rp = get_game_rom_path(game)
        stem = Path(str(rp)).stem if rp else ""
        tried = ['.cue', '.chd', '.bin']
        return {
            "success": False,
            "message": f"MISSING-ROM: stem='{stem}', tried_exts={tried}"
        }
    resolved = _absolute_launchbox_path(Path(resolved))
    args = []
    if launch_nogui_enabled():
        args.append('-batch')
    if launch_fullscreen_enabled():
        args.append('-fullscreen')
    args.append('--')
    args.append(str(resolved))
    return {"exe": str(exe), "args": args, "cwd": str(exe.parent), "extracted_root": str(extracted_root) if extracted_root else None}


def launch(game: Any, manifest: Dict[str, Any], runner) -> Dict[str, Any]:
    cfg = resolve(game, manifest)
    if not cfg.get('exe'):
        return cfg
    exe = Path(cfg['exe'])
    args = cfg['args']
    if dry_run_enabled():
        out = success_with_command(exe, args)
        out.update({
            "resolved_file": args[-1] if args else "",
            "extracted": cfg.get('extracted_root')
        })
        return out
    return runner.run(cfg)
