import importlib.util
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from backend.services.launcher import GameLauncher
from backend.services.mame_artwork import (
    BEZEL_VIEW_NAME,
    get_mame_art_paths,
    mame_rom_has_bezel_artwork,
    mame_rom_has_view,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "repair_mame_bezel_views.py"
SPEC = importlib.util.spec_from_file_location("repair_mame_bezel_views", SCRIPT_PATH)
repair_mame_bezel_views = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = repair_mame_bezel_views
SPEC.loader.exec_module(repair_mame_bezel_views)


def _write_layout(path: Path, view_name: str = BEZEL_VIEW_NAME) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""<mamelayout version="2">
  <view name="{view_name}">
    <screen index="0" />
  </view>
</mamelayout>
""",
        encoding="utf-8",
    )


def _write_cfg(path: Path, view_name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""<?xml version="1.0"?>
<mameconfig version="10">
    <system name="{path.stem}">
        <video>
            <target index="0" view="{view_name}" />
        </video>
    </system>
</mameconfig>
""",
        encoding="utf-8",
    )


def _fake_mame_root(tmp_path: Path) -> Path:
    mame_root = tmp_path / "Emulators" / "MAME"
    mame_root.mkdir(parents=True)
    (mame_root / "mame.exe").write_text("", encoding="utf-8")
    (mame_root / "mame.ini").write_text("artpath                   artwork\n", encoding="utf-8")
    return mame_root


def test_mame_artwork_detects_directory_and_zip_layouts(tmp_path):
    mame_root = _fake_mame_root(tmp_path)
    _write_layout(mame_root / "artwork" / "galaga" / "default.lay")

    zip_path = mame_root / "artwork" / "zipgame.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "default.lay",
            f'<mamelayout version="2"><view name="{BEZEL_VIEW_NAME}" /></mamelayout>',
        )

    assert mame_rom_has_bezel_artwork("galaga", mame_root) is True
    assert mame_rom_has_view("zipgame", [mame_root / "artwork"], BEZEL_VIEW_NAME) is True


def test_mame_artwork_rejects_missing_malformed_and_non_bezel_layouts(tmp_path):
    mame_root = _fake_mame_root(tmp_path)
    _write_layout(mame_root / "artwork" / "plain" / "default.lay", "Screen 0 Standard (4:3)")
    malformed = mame_root / "artwork" / "broken" / "default.lay"
    malformed.parent.mkdir(parents=True, exist_ok=True)
    malformed.write_text("<mamelayout><view", encoding="utf-8")

    assert mame_rom_has_bezel_artwork("missing", mame_root) is False
    assert mame_rom_has_bezel_artwork("broken", mame_root) is False
    assert mame_rom_has_bezel_artwork("plain", mame_root) is False


def test_get_mame_art_paths_resolves_relative_semicolon_artpath(tmp_path):
    mame_root = tmp_path / "Emulators" / "MAME"
    gamepad_art = tmp_path / "Emulators" / "MAME Gamepad" / "artwork"
    mame_root.mkdir(parents=True)
    gamepad_art.mkdir(parents=True)
    (mame_root / "mame.ini").write_text(
        "artpath                   artwork;..\\MAME Gamepad\\artwork\n",
        encoding="utf-8",
    )

    paths = get_mame_art_paths(mame_root)

    assert paths == [mame_root / "artwork", mame_root / "..\\MAME Gamepad\\artwork"]


def test_build_mame_command_adds_bezel_view_for_bezel_capable_rom(tmp_path):
    mame_root = _fake_mame_root(tmp_path)
    _write_layout(mame_root / "artwork" / "galaga" / "default.lay")
    rom_path = tmp_path / "Roms" / "MAME" / "galaga.zip"

    with patch.object(
        GameLauncher,
        "_load_launchers_config",
        return_value={"emulators": {"mame": {"exe": str(mame_root / "mame.exe"), "flags": ["-skip_gameinfo"]}}},
    ):
        with patch("backend.services.launcher.get_drive_root_or_none", return_value=None):
            command = GameLauncher._build_mame_command(rom_path)

    assert command[-2:] == ["-view", BEZEL_VIEW_NAME]


def test_build_mame_command_does_not_add_bezel_view_without_layout(tmp_path):
    mame_root = _fake_mame_root(tmp_path)
    rom_path = tmp_path / "Roms" / "MAME" / "firefox.zip"

    with patch.object(
        GameLauncher,
        "_load_launchers_config",
        return_value={"emulators": {"mame": {"exe": str(mame_root / "mame.exe"), "flags": ["-skip_gameinfo"]}}},
    ):
        with patch("backend.services.launcher.get_drive_root_or_none", return_value=None):
            command = GameLauncher._build_mame_command(rom_path)

    assert "-view" not in command


def test_build_mame_command_preserves_explicit_configured_view(tmp_path):
    mame_root = _fake_mame_root(tmp_path)
    _write_layout(mame_root / "artwork" / "galaga" / "default.lay")
    rom_path = tmp_path / "Roms" / "MAME" / "galaga.zip"

    with patch.object(
        GameLauncher,
        "_load_launchers_config",
        return_value={
            "emulators": {
                "mame": {
                    "exe": str(mame_root / "mame.exe"),
                    "flags": ["-skip_gameinfo", "-view", "Cocktail"],
                }
            }
        },
    ):
        with patch("backend.services.launcher.get_drive_root_or_none", return_value=None):
            command = GameLauncher._build_mame_command(rom_path)

    assert command.count("-view") == 1
    assert command[command.index("-view") + 1] == "Cocktail"
    assert BEZEL_VIEW_NAME not in command


def test_repair_script_dry_run_and_apply_are_guarded(tmp_path):
    drive_root = tmp_path
    mame_root = drive_root / "Emulators" / "MAME"
    gamepad_root = drive_root / "Emulators" / "MAME Gamepad"
    (mame_root / "cfg").mkdir(parents=True)
    (gamepad_root / "artwork").mkdir(parents=True)
    (mame_root / "mame.ini").write_text(
        "artpath                   artwork;..\\MAME Gamepad\\artwork\n",
        encoding="utf-8",
    )

    _write_layout(gamepad_root / "artwork" / "galaga" / "default.lay")
    _write_cfg(mame_root / "cfg" / "galaga.cfg", "Screen 0 Pixel Aspect (7:9)")
    _write_cfg(mame_root / "cfg" / "firefox.cfg", "Screen 0 Pixel Aspect (22:15)")
    _write_cfg(mame_root / "cfg" / "gnw_mickdon.cfg", "Unit and Backdrop (No Shadow)")

    dry_run = repair_mame_bezel_views.repair_mame_bezel_views(
        drive_root,
        apply=False,
        mame_roots=[mame_root],
    )

    assert [result.rom for result in dry_run if result.status == "proposed"] == ["galaga"]
    assert ElementTree.parse(mame_root / "cfg" / "galaga.cfg").find(".//target").attrib["view"].startswith("Screen ")

    applied = repair_mame_bezel_views.repair_mame_bezel_views(
        drive_root,
        apply=True,
        mame_roots=[mame_root],
    )

    applied_results = [result for result in applied if result.status == "applied"]
    assert [result.rom for result in applied_results] == ["galaga"]
    assert applied_results[0].backup_path.exists()
    assert ElementTree.parse(mame_root / "cfg" / "galaga.cfg").find(".//target").attrib["view"] == BEZEL_VIEW_NAME
    assert ElementTree.parse(mame_root / "cfg" / "firefox.cfg").find(".//target").attrib["view"].startswith("Screen ")
    assert (
        ElementTree.parse(mame_root / "cfg" / "gnw_mickdon.cfg").find(".//target").attrib["view"]
        == "Unit and Backdrop (No Shadow)"
    )
