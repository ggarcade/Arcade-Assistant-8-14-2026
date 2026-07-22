"""
MAME Plugin Installer
=====================
Deploys arcade_assistant_scores plugin to a MAME installation and enables it.

The installer derives the scorekeeper state directory from the canonical drive
root (AA_DRIVE_ROOT) at install time and substitutes the placeholder token
in init.lua with the concrete path.  The SOURCE file keeps the placeholder;
only the INSTALLED copy gets the real path.

Usage:
    python -m backend.scripts.install_mame_plugin
    python -m backend.scripts.install_mame_plugin --mame-dir "W:\\Emulators\\MAME"
    python -m backend.scripts.install_mame_plugin --dry-run
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

# The token that must exist in the source init.lua.  The installer refuses to
# run if this token is absent — substitution must never silently no-op.
PLACEHOLDER_TOKEN = "__AA_SCOREKEEPER_STATE_DIR__"

PLUGIN_NAME = "arcade_assistant_scores"

# Source plugin location relative to the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_PLUGIN_DIR = _REPO_ROOT / "backend" / "mame" / "plugins" / PLUGIN_NAME

# Drive-level launchers.json for the MAME exe default.
_DRIVE_LAUNCHERS = _REPO_ROOT.parent / "config" / "launchers.json"


def _resolve_scorekeeper_state_dir() -> Path:
    """Derive the scorekeeper state dir from the canonical drive root."""
    # Import here so the module can be tested without a live .env / drive root.
    from backend.constants.drive_root import get_drive_root

    drive_root = get_drive_root(
        allow_cwd_fallback=False,
        context="install_mame_plugin: scorekeeper state dir requires AA_DRIVE_ROOT",
    )
    return drive_root / ".aa" / "state" / "scorekeeper"


def _resolve_mame_dir(explicit: str | None) -> Path:
    """Resolve the MAME installation directory.

    Priority:
      1. Explicit --mame-dir argument.
      2. config/launchers.json mame.exe parent directory.
      3. Fail loud — never guess.
    """
    if explicit:
        mame_dir = Path(explicit)
        if not mame_dir.is_dir():
            print(f"[Installer] ERROR: --mame-dir does not exist: {mame_dir}")
            sys.exit(1)
        return mame_dir

    # Try launchers.json default.
    if _DRIVE_LAUNCHERS.is_file():
        try:
            with open(_DRIVE_LAUNCHERS, encoding="utf-8") as f:
                cfg = json.load(f)
            mame_exe_raw = cfg.get("emulators", {}).get("mame", {}).get("exe", "")
            if mame_exe_raw:
                # Expand ${AA_DRIVE_ROOT} placeholder used in launchers.json.
                from backend.constants.drive_root import get_drive_root

                drive_root = get_drive_root(allow_cwd_fallback=False,
                                            context="install_mame_plugin: resolving mame exe from launchers.json")
                expanded = mame_exe_raw.replace("${AA_DRIVE_ROOT}", str(drive_root))
                mame_dir = Path(expanded).parent
                return mame_dir
        except Exception as exc:
            print(f"[Installer] WARNING: could not read launchers.json: {exc}")

    print(
        "[Installer] ERROR: No --mame-dir supplied and could not derive a default "
        "from config/launchers.json.  Pass --mame-dir explicitly."
    )
    sys.exit(1)


def _validate_source_plugin() -> None:
    """Refuse to run if the source init.lua is missing the placeholder token."""
    source_init = SOURCE_PLUGIN_DIR / "init.lua"
    if not source_init.is_file():
        print(f"[Installer] ERROR: Source init.lua not found at {source_init}")
        sys.exit(1)

    content = source_init.read_text(encoding="utf-8")
    if PLACEHOLDER_TOKEN not in content:
        print(
            f"[Installer] ERROR: Source init.lua does not contain the placeholder "
            f"token '{PLACEHOLDER_TOKEN}'.  Substitution would silently no-op — "
            f"refusing to install."
        )
        sys.exit(1)


def install_plugin(
    mame_dir: Path,
    scorekeeper_state_dir: Path,
    *,
    dry_run: bool = False,
) -> bool:
    """Copy the plugin and substitute the real scorekeeper path.

    Returns True on success.
    """
    plugins_dir = mame_dir / "plugins"
    dest_dir = plugins_dir / PLUGIN_NAME
    plugin_ini = mame_dir / "plugin.ini"

    print(f"[Installer] Source plugin: {SOURCE_PLUGIN_DIR}")
    print(f"[Installer] MAME dir:     {mame_dir}")
    print(f"[Installer] Destination:  {dest_dir}")
    print(f"[Installer] Score state:  {scorekeeper_state_dir}")
    print()

    if dry_run:
        print("[Installer] --dry-run: would copy plugin tree to destination")
        print(f"[Installer] --dry-run: would substitute '{PLACEHOLDER_TOKEN}' "
              f"with '{scorekeeper_state_dir}' in installed init.lua")
        print(f"[Installer] --dry-run: would ensure '{PLUGIN_NAME}' is enabled "
              f"in {plugin_ini}")
        print(f"[Installer] --dry-run: would create {scorekeeper_state_dir}")
        print("[Installer] --dry-run: no files changed.")
        return True

    # --- Step 1: Copy plugin tree ---
    print("[Step 1] Copying plugin tree...")
    plugins_dir.mkdir(parents=True, exist_ok=True)
    if dest_dir.exists():
        print(f"[Installer] Removing existing plugin at {dest_dir}")
        shutil.rmtree(dest_dir)

    shutil.copytree(SOURCE_PLUGIN_DIR, dest_dir)
    print(f"[Installer] Plugin copied to {dest_dir}")

    # --- Step 2: Substitute placeholder in installed copy ---
    print("[Step 2] Substituting scorekeeper state path in installed init.lua...")
    installed_init = dest_dir / "init.lua"
    content = installed_init.read_text(encoding="utf-8")
    # Use forward slashes for Lua path compatibility.
    concrete_path = str(scorekeeper_state_dir).replace("\\", "/")
    new_content = content.replace(PLACEHOLDER_TOKEN, concrete_path)
    if new_content == content:
        # Safety: substitution did nothing — the token was missing after copy.
        print("[Installer] ERROR: placeholder token not found in copied init.lua")
        return False
    installed_init.write_text(new_content, encoding="utf-8")
    print(f"[Installer] Substituted '{PLACEHOLDER_TOKEN}' -> '{concrete_path}'")

    # --- Step 3: Enable in plugin.ini ---
    print("[Step 3] Enabling plugin in plugin.ini...")
    plugin_line = f"{PLUGIN_NAME}                 1\n"
    existing_lines: list[str] = []
    if plugin_ini.is_file():
        with open(plugin_ini, "r", encoding="utf-8") as f:
            existing_lines = f.readlines()

    found = False
    updated_lines: list[str] = []
    for line in existing_lines:
        if line.strip().startswith(PLUGIN_NAME):
            found = True
            # Ensure it is enabled.
            if "0" in line.strip():
                print(f"[Installer] Enabling {PLUGIN_NAME} (was disabled)")
                updated_lines.append(plugin_line)
            else:
                print(f"[Installer] {PLUGIN_NAME} already enabled")
                updated_lines.append(line)
        else:
            updated_lines.append(line)

    if not found:
        print(f"[Installer] Adding {PLUGIN_NAME} to plugin.ini")
        updated_lines.append(plugin_line)

    with open(plugin_ini, "w", encoding="utf-8") as f:
        f.writelines(updated_lines)
    print("[Installer] plugin.ini updated")

    # --- Step 4: Create output directory ---
    print("[Step 4] Creating scorekeeper state directory...")
    scorekeeper_state_dir.mkdir(parents=True, exist_ok=True)
    print(f"[Installer] State directory ready: {scorekeeper_state_dir}")

    return True


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install arcade_assistant_scores MAME plugin",
    )
    parser.add_argument(
        "--mame-dir",
        default=None,
        help="Path to the MAME installation directory.  Defaults to the mame exe "
             "parent from config/launchers.json when available.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be done without changing anything on disk.",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("MAME PLUGIN INSTALLER — arcade_assistant_scores")
    print("=" * 60)
    print()

    _validate_source_plugin()

    scorekeeper_state_dir = _resolve_scorekeeper_state_dir()
    mame_dir = _resolve_mame_dir(args.mame_dir)

    success = install_plugin(mame_dir, scorekeeper_state_dir, dry_run=args.dry_run)

    if success:
        print()
        print("=" * 60)
        if args.dry_run:
            print("DRY RUN COMPLETE — no changes made.")
        else:
            print("INSTALLATION COMPLETE")
        print("=" * 60)
    else:
        print()
        print("INSTALLATION FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
