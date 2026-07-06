"""Helpers for MAME artwork layout discovery."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Iterable, List
from xml.etree import ElementTree


BEZEL_VIEW_NAME = "Bezel Artwork"


def command_has_mame_option(command: Iterable[str], option: str) -> bool:
    """Return True when a MAME command already contains the given option."""
    wanted = option.lower().lstrip("-/")
    for raw_part in command:
        part = str(raw_part).strip().lower()
        if not part:
            continue
        normalized = part.lstrip("-/")
        if normalized == wanted or normalized.startswith(f"{wanted}="):
            return True
    return False


def get_mame_art_paths(mame_dir: Path) -> List[Path]:
    """Resolve MAME artpath entries relative to a MAME install directory."""
    mame_dir = Path(mame_dir)
    ini_path = mame_dir / "mame.ini"
    artpath_value = ""

    if ini_path.exists():
        try:
            for line in ini_path.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                parts = stripped.split(None, 1)
                if len(parts) == 2 and parts[0].lower() == "artpath":
                    artpath_value = parts[1].strip()
                    break
        except OSError:
            artpath_value = ""

    if not artpath_value:
        artpath_value = "artwork"

    paths: List[Path] = []
    for raw_entry in artpath_value.strip('"').split(";"):
        entry = raw_entry.strip().strip('"')
        if not entry:
            continue
        path = Path(entry)
        if not path.is_absolute():
            path = mame_dir / path
        paths.append(path)

    return paths or [mame_dir / "artwork"]


def mame_rom_has_bezel_artwork(rom_name: str, mame_dir: Path) -> bool:
    """Return True when a ROM has an exact `Bezel Artwork` view in MAME artpath."""
    return mame_rom_has_view(rom_name, get_mame_art_paths(mame_dir), BEZEL_VIEW_NAME)


def mame_rom_has_view(rom_name: str, art_paths: Iterable[Path], view_name: str) -> bool:
    """Return True when any directory or zip layout for a ROM defines view_name."""
    rom = Path(rom_name).stem
    if not rom:
        return False

    for art_root in art_paths:
        root = Path(art_root)
        if _directory_layout_has_view(root / rom, view_name):
            return True
        if _zip_layout_has_view(root / f"{rom}.zip", view_name):
            return True
    return False


def _directory_layout_has_view(layout_dir: Path, view_name: str) -> bool:
    layout_path = layout_dir / "default.lay"
    if not layout_path.exists():
        return False
    try:
        return _layout_bytes_have_view(layout_path.read_bytes(), view_name)
    except OSError:
        return False


def _zip_layout_has_view(zip_path: Path, view_name: str) -> bool:
    if not zip_path.exists():
        return False

    try:
        with zipfile.ZipFile(zip_path) as archive:
            for entry in archive.infolist():
                if entry.is_dir() or not entry.filename.lower().endswith(".lay"):
                    continue
                try:
                    if _layout_bytes_have_view(archive.read(entry), view_name):
                        return True
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    continue
    except (OSError, zipfile.BadZipFile):
        return False

    return False


def _layout_bytes_have_view(layout_bytes: bytes, view_name: str) -> bool:
    try:
        root = ElementTree.fromstring(layout_bytes)
    except ElementTree.ParseError:
        return False

    for element in root.iter():
        if _local_name(element.tag) == "view" and element.attrib.get("name") == view_name:
            return True
    return False


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag
