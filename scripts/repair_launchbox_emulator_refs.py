"""Safely repair the cabinet's known stale LaunchBox emulator references."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.services.launchbox_emulator_inventory import (  # noqa: E402
    repair_emulator_references,
    validate_repair_targets,
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _decode_xml(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    return data.decode("utf-8"), "utf-8"


def _encode_xml(text: str, encoding: str) -> bytes:
    return text.encode(encoding)


def build_repair_report(launchbox_data: Path) -> tuple[dict, dict[Path, bytes]]:
    platforms_dir = launchbox_data / "Platforms"
    target_validation = validate_repair_targets(launchbox_data / "Emulators.xml")
    if target_validation["status"] != "ok":
        raise RuntimeError(
            "LaunchBox repair targets are not configured: "
            + ", ".join(target_validation["missing_target_ids"])
        )

    changes: dict[Path, bytes] = {}
    files = []
    totals = {"flash_player": 0, "cobra_play_2x6": 0, "daphne_hypseus": 0}
    for xml_path in sorted(platforms_dir.glob("*.xml")):
        before = xml_path.read_bytes()
        text, encoding = _decode_xml(before)
        repaired, counts = repair_emulator_references(text)
        after = _encode_xml(repaired, encoding)
        if before == after:
            continue

        changes[xml_path] = after
        for name, count in counts.items():
            totals[name] += count
        files.append(
            {
                "path": str(xml_path),
                "counts": counts,
                "before_sha256": _sha256(before),
                "after_sha256": _sha256(after),
                "before_bytes": len(before),
                "after_bytes": len(after),
            }
        )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "launchbox_data": str(launchbox_data),
        "target_validation": target_validation,
        "totals": totals,
        "changed_file_count": len(files),
        "files": files,
    }
    return report, changes


def apply_repairs(
    report: dict,
    changes: dict[Path, bytes],
    backup_root: Path,
    state_report: Path,
) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = backup_root / timestamp
    backup_dir.mkdir(parents=True, exist_ok=False)

    for source, repaired in changes.items():
        backup_path = backup_dir / source.name
        shutil.copy2(source, backup_path)
        temp_path = source.with_suffix(source.suffix + ".aa-repair.tmp")
        temp_path.write_bytes(repaired)
        os.replace(temp_path, source)

    report["applied"] = True
    report["applied_at"] = datetime.now(timezone.utc).isoformat()
    report["backup_dir"] = str(backup_dir)
    report_json = json.dumps(report, indent=2) + "\n"
    (backup_dir / "repair-report.json").write_text(report_json, encoding="utf-8")
    state_report.parent.mkdir(parents=True, exist_ok=True)
    state_report.write_text(report_json, encoding="utf-8")
    return backup_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launchbox-data", type=Path, default=Path("W:/LaunchBox/Data"))
    parser.add_argument(
        "--backup-root",
        type=Path,
        default=REPO_ROOT / ".aa" / "backups" / "launchbox-emulator-repair",
    )
    parser.add_argument(
        "--state-report",
        type=Path,
        default=REPO_ROOT / ".aa" / "state" / "launchbox_emulator_repair.json",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    report, changes = build_repair_report(args.launchbox_data.resolve())
    report["applied"] = False
    if args.apply and changes:
        apply_repairs(report, changes, args.backup_root.resolve(), args.state_report.resolve())
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
