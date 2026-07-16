from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

from .backup import create_backup, restore_from_backup

logger = logging.getLogger(__name__)

MAME_PRIMARY_CFG_RELATIVE = Path("Emulators") / "MAME" / "cfg" / "default.cfg"
MAME_GAMEPAD_CFG_RELATIVE = (
    Path("Emulators") / "MAME Gamepad" / "cfg" / "default.cfg"
)


class MAMEConfigWriteError(Exception):
    """Raised when synced MAME config writes fail."""


def get_mame_default_cfg_targets(drive_root: Path) -> List[Path]:
    """Return the installed MAME config targets Chuck should keep in sync."""
    targets = [drive_root / MAME_PRIMARY_CFG_RELATIVE]
    gamepad_root = drive_root / "Emulators" / "MAME Gamepad"
    gamepad_cfg = drive_root / MAME_GAMEPAD_CFG_RELATIVE
    if gamepad_root.exists() or gamepad_cfg.exists():
        targets.append(gamepad_cfg)
    return targets


def relative_to_drive_root(path: Path, drive_root: Path) -> str:
    try:
        return str(path.relative_to(drive_root))
    except ValueError:
        return str(path)


def write_mame_default_cfg_targets(
    drive_root: Path,
    xml_content: str,
    *,
    backup_existing: bool = True,
) -> Dict[Path, Optional[Path]]:
    """Write the generated MAME config to every installed Chuck MAME lane."""
    targets = get_mame_default_cfg_targets(drive_root)
    backup_map: Dict[Path, Optional[Path]] = {}
    original_text: Dict[Path, Optional[str]] = {}
    existed_before: Dict[Path, bool] = {}
    written_targets: List[Path] = []

    try:
        for target_path in targets:
            existed = target_path.exists()
            existed_before[target_path] = existed
            if existed:
                with open(target_path, "r", encoding="utf-8") as handle:
                    original_text[target_path] = handle.read()
            else:
                original_text[target_path] = None
            target_path.parent.mkdir(parents=True, exist_ok=True)
            backup_map[target_path] = (
                create_backup(target_path, drive_root)
                if backup_existing and existed
                else None
            )
            with open(target_path, "w", encoding="utf-8") as handle:
                handle.write(xml_content)
            written_targets.append(target_path)
    except Exception as exc:
        for target_path in reversed(written_targets):
            try:
                backup_path = backup_map.get(target_path)
                if backup_path:
                    restore_from_backup(backup_path, target_path)
                elif existed_before.get(target_path):
                    with open(target_path, "w", encoding="utf-8") as handle:
                        handle.write(original_text.get(target_path) or "")
                elif target_path.exists():
                    target_path.unlink()
            except Exception as rollback_exc:
                logger.error(
                    "Failed to rollback MAME config target %s after write failure: %s",
                    target_path,
                    rollback_exc,
                )
        raise MAMEConfigWriteError(str(exc)) from exc

    return backup_map
