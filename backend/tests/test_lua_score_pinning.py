"""Cross-language filename pinning test — SAM-3.

Reads the SOURCE init.lua and asserts that the live filename the Lua plugin
writes equals the Python constant.  If someone renames the file on either
side, this test breaks instead of the watcher silently going dead.
"""

import re
from pathlib import Path

from backend.services.score_service import MAME_LIVE_SCORE_FILENAME

# Repo-relative path to the Lua plugin source.
_REPO_ROOT = Path(__file__).resolve().parents[2]
_INIT_LUA = _REPO_ROOT / "backend" / "mame" / "plugins" / "arcade_assistant_scores" / "init.lua"


def test_lua_plugin_writes_the_same_live_filename_as_python_constant():
    """The Lua plugin must write to the same filename Python watches.

    The plugin derives its live path from OUTPUT_PATH via gsub:
        local live_path = OUTPUT_PATH:gsub("mame_scores.json", "mame_live_score.json")
    so the live filename is always whatever replaces 'mame_scores.json'.

    This test reads the source init.lua and asserts that replacement string
    equals MAME_LIVE_SCORE_FILENAME.
    """
    assert _INIT_LUA.is_file(), f"init.lua not found at {_INIT_LUA}"

    lua_source = _INIT_LUA.read_text(encoding="utf-8")

    # Match the gsub line:  OUTPUT_PATH:gsub("mame_scores.json", "mame_live_score.json")
    gsub_pattern = re.compile(
        r'OUTPUT_PATH:gsub\(\s*"[^"]+"\s*,\s*"([^"]+)"\s*\)'
    )
    match = gsub_pattern.search(lua_source)
    assert match, (
        "Could not find OUTPUT_PATH:gsub(...) in init.lua — "
        "the live-path derivation may have changed"
    )

    lua_live_filename = match.group(1)
    assert lua_live_filename == MAME_LIVE_SCORE_FILENAME, (
        f"Cross-language drift detected!\n"
        f"  Lua writes:    {lua_live_filename}\n"
        f"  Python reads:  {MAME_LIVE_SCORE_FILENAME}\n"
        f"  These MUST match."
    )


def test_lua_output_path_uses_placeholder_token():
    """The SOURCE init.lua must use the placeholder token, not a hardcoded path.

    SAM-2 replaced the hardcoded A:/ path with __AA_SCOREKEEPER_STATE_DIR__.
    If someone reverts that, this test catches it.
    """
    assert _INIT_LUA.is_file(), f"init.lua not found at {_INIT_LUA}"

    lua_source = _INIT_LUA.read_text(encoding="utf-8")

    # The placeholder must appear in the OUTPUT_PATH assignment.
    assert "__AA_SCOREKEEPER_STATE_DIR__" in lua_source, (
        "init.lua does not contain the placeholder token — "
        "it may have been reverted to a hardcoded path"
    )


def test_lua_plugin_maps_cabinet_pacman_parent_rom():
    """The cabinet launches puckman, so the pacman parent must have a live map."""

    lua_source = _INIT_LUA.read_text(encoding="utf-8")
    assert "puckman = {" in lua_source


def test_lua_plugin_waits_for_mame_machine_start():
    """Plugin initialization must not query manager.machine during early load."""

    lua_source = _INIT_LUA.read_text(encoding="utf-8")
    startplugin = lua_source.split("function exports.startplugin()", 1)[1]

    assert "emu.add_machine_reset_notifier(function()" in startplugin
    assert "emu.add_machine_frame_notifier(function()" in startplugin
    assert "initialize_score_tracking()" in startplugin
    assert "poll_score()" in startplugin


def test_lua_plugin_baselines_first_ram_sample_without_publishing():
    """Attract-mode RAM at boot must not be reported as a live player score."""

    lua_source = _INIT_LUA.read_text(encoding="utf-8")

    assert "if last_score == nil then" in lua_source
    assert "last_score = score\n        return" in lua_source
    assert "last_poll_time = now" in lua_source
