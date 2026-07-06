"""Tests for install_mame_plugin.py — SAM-2.

All tests use temporary directories; no real MAME installation is touched.
"""

import json
import textwrap
from pathlib import Path
from unittest import mock

import pytest

# The module under test uses late imports for drive_root so it can be
# loaded in test environments without a live .env.
import backend.scripts.install_mame_plugin as installer


PLACEHOLDER = installer.PLACEHOLDER_TOKEN
PLUGIN_NAME = installer.PLUGIN_NAME


@pytest.fixture
def source_plugin(tmp_path: Path) -> Path:
    """Create a minimal source plugin tree with the placeholder token."""
    src = tmp_path / "source" / PLUGIN_NAME
    src.mkdir(parents=True)
    init_lua = src.joinpath("init.lua")
    init_lua.write_text(
        f'local OUTPUT_PATH = "{PLACEHOLDER}/mame_scores.json"\n'
        'local POLL_INTERVAL = 0.5\n',
        encoding="utf-8",
    )
    src.joinpath("plugin.json").write_text(
        json.dumps({"name": PLUGIN_NAME, "version": "1.0"}),
        encoding="utf-8",
    )
    return src


@pytest.fixture
def mame_dir(tmp_path: Path) -> Path:
    """Create a minimal MAME directory."""
    d = tmp_path / "MAME"
    d.mkdir()
    return d


@pytest.fixture
def state_dir(tmp_path: Path) -> Path:
    """Return a scorekeeper state dir path (not yet created)."""
    return tmp_path / ".aa" / "state" / "scorekeeper"


# ── dry-run prints and changes nothing ──────────────────────────────


def test_dry_run_changes_nothing(source_plugin, mame_dir, state_dir):
    """--dry-run must print intentions but leave the filesystem untouched."""
    with mock.patch.object(installer, "SOURCE_PLUGIN_DIR", source_plugin):
        result = installer.install_plugin(
            mame_dir, state_dir, dry_run=True,
        )

    assert result is True
    # Nothing was created on disk.
    assert not (mame_dir / "plugins" / PLUGIN_NAME).exists()
    assert not state_dir.exists()


# ── install copies + substitutes correctly ──────────────────────────


def test_install_substitutes_placeholder_with_real_path(
    source_plugin, mame_dir, state_dir,
):
    """After install, the installed init.lua must contain the concrete state
    dir and NOT the placeholder token."""
    with mock.patch.object(installer, "SOURCE_PLUGIN_DIR", source_plugin):
        result = installer.install_plugin(mame_dir, state_dir)

    assert result is True

    installed_init = mame_dir / "plugins" / PLUGIN_NAME / "init.lua"
    assert installed_init.is_file()

    content = installed_init.read_text(encoding="utf-8")
    # The concrete path must be present (forward-slash form for Lua).
    concrete = str(state_dir).replace("\\", "/")
    assert concrete in content, f"Expected '{concrete}' in installed init.lua"
    # The placeholder must be gone.
    assert PLACEHOLDER not in content, "Placeholder token was not substituted"


# ── source init.lua keeps its placeholder ───────────────────────────


def test_source_init_lua_is_not_mutated(source_plugin, mame_dir, state_dir):
    """The SOURCE init.lua must still have the placeholder after install."""
    original = (source_plugin / "init.lua").read_text(encoding="utf-8")
    with mock.patch.object(installer, "SOURCE_PLUGIN_DIR", source_plugin):
        installer.install_plugin(mame_dir, state_dir)

    assert (source_plugin / "init.lua").read_text(encoding="utf-8") == original


# ── missing placeholder fails loud ─────────────────────────────────


def test_missing_placeholder_refuses_to_install(tmp_path, mame_dir, state_dir):
    """If the source init.lua lacks the placeholder, validation must exit."""
    bad_src = tmp_path / "bad_source" / PLUGIN_NAME
    bad_src.mkdir(parents=True)
    bad_src.joinpath("init.lua").write_text(
        'local OUTPUT_PATH = "some/hardcoded/path"\n',
        encoding="utf-8",
    )
    bad_src.joinpath("plugin.json").write_text("{}", encoding="utf-8")

    with (
        mock.patch.object(installer, "SOURCE_PLUGIN_DIR", bad_src),
        pytest.raises(SystemExit) as exc_info,
    ):
        installer._validate_source_plugin()

    assert exc_info.value.code == 1


# ── absent --mame-dir with no launchers.json fails loud ─────────────


def test_absent_mame_dir_with_no_config_fails_loud(tmp_path):
    """When neither --mame-dir nor launchers.json provides a MAME path,
    the resolver must exit with a clear error."""
    with (
        mock.patch.object(installer, "_DRIVE_LAUNCHERS", tmp_path / "nonexistent.json"),
        pytest.raises(SystemExit) as exc_info,
    ):
        installer._resolve_mame_dir(None)

    assert exc_info.value.code == 1


# ── plugin.ini gets the plugin enabled ──────────────────────────────


def test_plugin_ini_is_created_and_enabled(source_plugin, mame_dir, state_dir):
    """If plugin.ini doesn't exist, it should be created with the plugin enabled."""
    with mock.patch.object(installer, "SOURCE_PLUGIN_DIR", source_plugin):
        installer.install_plugin(mame_dir, state_dir)

    plugin_ini = mame_dir / "plugin.ini"
    assert plugin_ini.is_file()
    content = plugin_ini.read_text(encoding="utf-8")
    assert PLUGIN_NAME in content
    assert "1" in content
