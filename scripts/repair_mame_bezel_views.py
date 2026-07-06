"""Guarded repair for MAME cfg files saved to screen-only views."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional
from xml.etree import ElementTree

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.constants.drive_root import get_drive_root  # noqa: E402
from backend.services.backup import create_backup, restore_from_backup  # noqa: E402
from backend.services.mame_artwork import BEZEL_VIEW_NAME, mame_rom_has_bezel_artwork  # noqa: E402


@dataclass
class BezelViewRepairResult:
    status: str
    cfg_path: Path
    rom: str
    old_view: Optional[str]
    new_view: Optional[str] = None
    reason: str = ""
    backup_path: Optional[Path] = None

    def as_dict(self, drive_root: Optional[Path] = None) -> dict:
        return {
            "status": self.status,
            "cfg_path": _display_path(self.cfg_path, drive_root),
            "rom": self.rom,
            "old_view": self.old_view,
            "new_view": self.new_view,
            "reason": self.reason,
            "backup_path": _display_path(self.backup_path, drive_root) if self.backup_path else None,
        }


def known_mame_roots(drive_root: Path) -> List[Path]:
    root = Path(drive_root)
    return [
        root / "Emulators" / "MAME",
        root / "Emulators" / "MAME Gamepad",
        root / "Gun Build" / "Emulators" / "MAME",
        root / "Gun Build" / "Emulators" / "MAME 4x3",
    ]


def repair_mame_bezel_views(
    drive_root: Path,
    *,
    apply: bool = False,
    mame_roots: Optional[Iterable[Path]] = None,
) -> List[BezelViewRepairResult]:
    roots = list(mame_roots) if mame_roots is not None else known_mame_roots(drive_root)
    results: List[BezelViewRepairResult] = []

    for mame_root in roots:
        cfg_dir = Path(mame_root) / "cfg"
        if not cfg_dir.exists():
            continue
        for cfg_path in sorted(cfg_dir.glob("*.cfg")):
            candidate = _classify_cfg(cfg_path, Path(mame_root))
            if candidate is None:
                continue
            if not apply or candidate.status != "proposed":
                results.append(candidate)
                continue
            results.append(_apply_repair(candidate, Path(drive_root), Path(mame_root)))

    return results


def _classify_cfg(cfg_path: Path, mame_root: Path) -> Optional[BezelViewRepairResult]:
    rom = cfg_path.stem
    try:
        tree = ElementTree.parse(cfg_path)
    except (ElementTree.ParseError, OSError) as exc:
        return BezelViewRepairResult(
            status="skipped",
            cfg_path=cfg_path,
            rom=rom,
            old_view=None,
            reason=f"unreadable_cfg:{exc}",
        )

    targets = [
        element
        for element in tree.getroot().iter()
        if _local_name(element.tag) == "target" and element.attrib.get("index") == "0" and element.attrib.get("view")
    ]
    if not targets:
        return None

    view = targets[0].attrib.get("view")
    if view == BEZEL_VIEW_NAME:
        return BezelViewRepairResult(
            status="skipped",
            cfg_path=cfg_path,
            rom=rom,
            old_view=view,
            reason="already_bezel_view",
        )
    if not view or not view.startswith("Screen "):
        return BezelViewRepairResult(
            status="skipped",
            cfg_path=cfg_path,
            rom=rom,
            old_view=view,
            reason="non_screen_view",
        )
    if not mame_rom_has_bezel_artwork(rom, mame_root):
        return BezelViewRepairResult(
            status="skipped",
            cfg_path=cfg_path,
            rom=rom,
            old_view=view,
            reason="missing_bezel_artwork",
        )

    return BezelViewRepairResult(
        status="proposed",
        cfg_path=cfg_path,
        rom=rom,
        old_view=view,
        new_view=BEZEL_VIEW_NAME,
        reason="screen_view_with_bezel_artwork",
    )


def _apply_repair(candidate: BezelViewRepairResult, drive_root: Path, mame_root: Path) -> BezelViewRepairResult:
    refreshed = _classify_cfg(candidate.cfg_path, mame_root)
    if refreshed is None:
        return BezelViewRepairResult(
            status="skipped",
            cfg_path=candidate.cfg_path,
            rom=candidate.rom,
            old_view=None,
            reason="cfg_no_longer_has_target_view",
        )
    if refreshed.status != "proposed":
        return refreshed

    try:
        backup_path = create_backup(refreshed.cfg_path, drive_root)
    except Exception as exc:
        refreshed.status = "backup_failed"
        refreshed.reason = f"backup_failed:{exc}"
        return refreshed

    try:
        tree = ElementTree.parse(refreshed.cfg_path)
        changed = False
        for element in tree.getroot().iter():
            if (
                _local_name(element.tag) == "target"
                and element.attrib.get("index") == "0"
                and element.attrib.get("view") == refreshed.old_view
            ):
                element.set("view", BEZEL_VIEW_NAME)
                changed = True
        if not changed:
            return BezelViewRepairResult(
                status="skipped",
                cfg_path=refreshed.cfg_path,
                rom=refreshed.rom,
                old_view=refreshed.old_view,
                new_view=BEZEL_VIEW_NAME,
                reason="target_view_changed_before_write",
                backup_path=backup_path,
            )
        ElementTree.indent(tree, space="    ")
        tree.write(refreshed.cfg_path, encoding="utf-8", xml_declaration=True)
        validation = _classify_cfg(refreshed.cfg_path, mame_root)
        if validation and validation.status == "skipped" and validation.reason == "already_bezel_view":
            return BezelViewRepairResult(
                status="applied",
                cfg_path=refreshed.cfg_path,
                rom=refreshed.rom,
                old_view=refreshed.old_view,
                new_view=BEZEL_VIEW_NAME,
                reason="applied",
                backup_path=backup_path,
            )
        restore_from_backup(backup_path, refreshed.cfg_path)
        return BezelViewRepairResult(
            status="write_failed",
            cfg_path=refreshed.cfg_path,
            rom=refreshed.rom,
            old_view=refreshed.old_view,
            new_view=BEZEL_VIEW_NAME,
            reason="post_write_validation_failed; restored_backup",
            backup_path=backup_path,
        )
    except Exception as exc:
        try:
            restore_from_backup(backup_path, refreshed.cfg_path)
            reason = f"write_failed:{exc}; restored_backup"
        except Exception as restore_exc:
            reason = f"write_failed:{exc}; restore_failed:{restore_exc}"
        return BezelViewRepairResult(
            status="write_failed",
            cfg_path=refreshed.cfg_path,
            rom=refreshed.rom,
            old_view=refreshed.old_view,
            new_view=BEZEL_VIEW_NAME,
            reason=reason,
            backup_path=backup_path,
        )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _display_path(path: Optional[Path], drive_root: Optional[Path]) -> Optional[str]:
    if path is None:
        return None
    if drive_root is not None:
        try:
            return str(Path(path).relative_to(drive_root))
        except ValueError:
            pass
    return str(path)


def _print_human(results: List[BezelViewRepairResult], drive_root: Path, apply: bool) -> None:
    mode = "apply" if apply else "dry-run"
    print(f"MAME bezel view repair {mode}")
    proposed_or_applied = [r for r in results if r.status in {"proposed", "applied"}]
    for result in proposed_or_applied:
        line = (
            f"{result.status.upper()} {_display_path(result.cfg_path, drive_root)}: "
            f"{result.old_view!r} -> {result.new_view!r}"
        )
        if result.backup_path:
            line += f" backup={_display_path(result.backup_path, drive_root)}"
        print(line)

    counts = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    if not proposed_or_applied:
        print("No bezel view repairs proposed.")
    print("Summary: " + ", ".join(f"{key}={counts[key]}" for key in sorted(counts)))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write guarded repairs after creating backups.")
    parser.add_argument("--drive-root", type=Path, default=None, help="Cabinet drive root. Defaults to AA_DRIVE_ROOT.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = parser.parse_args(argv)

    drive_root = args.drive_root or get_drive_root(context="repair_mame_bezel_views")
    results = repair_mame_bezel_views(drive_root, apply=args.apply)
    if args.json:
        print(json.dumps([result.as_dict(drive_root) for result in results], indent=2))
    else:
        _print_human(results, drive_root, args.apply)

    failures = {"backup_failed", "write_failed"}
    return 1 if any(result.status in failures for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
