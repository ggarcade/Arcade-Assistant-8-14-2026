"""Audit and provision ScoreKeeper Sam's MAME live-score plugin."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List


PLUGIN_NAME = "arcade_assistant_scores"
PLUGIN_FILES = ("plugin.json", "init.lua")
PLACEHOLDER_TOKEN = "__AA_SCOREKEEPER_STATE_DIR__"
SOURCE_PLUGIN_DIR = (
    Path(__file__).resolve().parents[1]
    / "mame"
    / "plugins"
    / PLUGIN_NAME
)


def discover_mame_installations(drive_root: Path) -> List[Path]:
    """Return existing cabinet MAME installations in stable priority order."""

    root = Path(drive_root)
    candidates = [
        root / "Emulators" / "MAME",
        root / "Emulators" / "MAME Gamepad",
    ]

    launchers_path = root / "config" / "launchers.json"
    if launchers_path.exists():
        try:
            launchers = json.loads(launchers_path.read_text(encoding="utf-8"))
            for config in (launchers.get("emulators") or {}).values():
                if not isinstance(config, dict):
                    continue
                executable = str(config.get("exe") or "").replace(
                    "${AA_DRIVE_ROOT}", str(root)
                )
                if executable and "mame" in Path(executable).name.lower():
                    candidates.append(Path(executable).parent)
        except (OSError, json.JSONDecodeError, TypeError):
            pass

    installations: List[Path] = []
    seen = set()
    for candidate in candidates:
        key = str(candidate).replace("/", "\\").rstrip("\\").lower()
        if key in seen or not (candidate / "mame.exe").exists():
            continue
        seen.add(key)
        installations.append(candidate)
    return installations


def _ini_value(path: Path, setting: str) -> str:
    if not path.exists():
        return ""
    pattern = re.compile(rf"^\s*{re.escape(setting)}\s+(.*?)\s*$", re.IGNORECASE)
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = pattern.match(line)
            if match:
                return match.group(1).strip()
    except OSError:
        return ""
    return ""


def _plugin_enabled(path: Path) -> bool:
    value = _ini_value(path, PLUGIN_NAME)
    return value == "1"


def _expected_plugin_text(filename: str, state_dir_posix: str) -> str:
    source_path = SOURCE_PLUGIN_DIR / filename
    try:
        content = source_path.read_text(encoding="utf-8")
    except OSError:
        return ""
    if filename == "init.lua":
        content = content.replace(PLACEHOLDER_TOKEN, state_dir_posix)
    return content


def audit_mame_score_plugins(drive_root: Path) -> Dict[str, Any]:
    """Return read-only installation evidence for every cabinet MAME runtime."""

    root = Path(drive_root)
    state_dir = root / ".aa" / "state" / "scorekeeper"
    state_dir_posix = str(state_dir).replace("\\", "/")
    expected_output = f"{state_dir_posix}/mame_scores.json"
    installations = []

    for mame_dir in discover_mame_installations(root):
        plugin_dir = mame_dir / "plugins" / PLUGIN_NAME
        init_path = plugin_dir / "init.lua"
        init_text = ""
        if init_path.exists():
            try:
                init_text = init_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                init_text = ""

        files = {name: (plugin_dir / name).exists() for name in PLUGIN_FILES}
        stale_files = []
        for name in PLUGIN_FILES:
            installed_path = plugin_dir / name
            try:
                installed_text = installed_path.read_text(encoding="utf-8")
            except OSError:
                installed_text = ""
            if installed_text != _expected_plugin_text(name, state_dir_posix):
                stale_files.append(name)
        source_current = not stale_files
        output_path_current = expected_output in init_text
        plugins_enabled = _ini_value(mame_dir / "mame.ini", "plugins") == "1"
        plugin_enabled = _plugin_enabled(mame_dir / "plugin.ini")
        ready = bool(
            all(files.values())
            and source_current
            and output_path_current
            and plugins_enabled
            and plugin_enabled
        )
        installations.append(
            {
                "path": str(mame_dir),
                "ready": ready,
                "files": files,
                "plugin_enabled": plugin_enabled,
                "mame_plugins_enabled": plugins_enabled,
                "source_current": source_current,
                "stale_files": stale_files,
                "output_path_current": output_path_current,
                "expected_output_path": expected_output,
            }
        )

    ready_count = sum(1 for item in installations if item["ready"])
    return {
        "status": (
            "ready"
            if installations and ready_count == len(installations)
            else "blocked"
            if not installations
            else "degraded"
        ),
        "all_ready": bool(installations and ready_count == len(installations)),
        "installation_count": len(installations),
        "ready_count": ready_count,
        "installations": installations,
        "state_dir": str(state_dir),
    }


def ensure_mame_score_plugins(drive_root: Path) -> Dict[str, Any]:
    """Install or refresh Sam's plugin where audit evidence is incomplete."""

    root = Path(drive_root)
    before = audit_mame_score_plugins(root)
    state_dir = root / ".aa" / "state" / "scorekeeper"
    state_dir.mkdir(parents=True, exist_ok=True)
    actions = []

    from backend.scripts.install_mame_plugin import install_plugin

    before_by_path = {item["path"]: item for item in before["installations"]}
    for mame_dir in discover_mame_installations(root):
        existing = before_by_path.get(str(mame_dir)) or {}
        if existing.get("ready"):
            actions.append({"path": str(mame_dir), "action": "reused", "success": True})
            continue
        success = install_plugin(mame_dir, state_dir, dry_run=False)
        actions.append({"path": str(mame_dir), "action": "installed", "success": bool(success)})

    after = audit_mame_score_plugins(root)
    return {
        **after,
        "before": before,
        "actions": actions,
    }
