"""One-time merge from the legacy drive-level .aa state into the identity root."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_state_migration_plan(legacy_aa_root: Path, canonical_aa_root: Path) -> Dict[str, Any]:
    legacy_state = Path(legacy_aa_root) / "state"
    canonical_state = Path(canonical_aa_root) / "state"
    items: List[Dict[str, Any]] = []

    if legacy_state.exists():
        for source in sorted(path for path in legacy_state.rglob("*") if path.is_file()):
            relative = source.relative_to(legacy_state)
            target = canonical_state / relative
            if not target.exists():
                action = "copy_missing"
                target_hash = None
            else:
                source_hash = _sha256(source)
                target_hash = _sha256(target)
                if source_hash == target_hash:
                    action = "identical"
                elif source.stat().st_mtime_ns > target.stat().st_mtime_ns:
                    action = "copy_newer_legacy"
                else:
                    action = "keep_newer_canonical"
            items.append(
                {
                    "relative_path": relative.as_posix(),
                    "source": str(source),
                    "target": str(target),
                    "action": action,
                    "source_sha256": _sha256(source),
                    "target_sha256": target_hash,
                }
            )

    counts: Dict[str, int] = {}
    for item in items:
        counts[item["action"]] = counts.get(item["action"], 0) + 1
    return {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "legacy_aa_root": str(legacy_aa_root),
        "canonical_aa_root": str(canonical_aa_root),
        "counts": counts,
        "items": items,
    }


def apply_state_migration(plan: Dict[str, Any], backup_root: Path) -> Dict[str, Any]:
    backup_root = Path(backup_root)
    applied: List[Dict[str, Any]] = []

    for item in plan.get("items", []):
        action = item["action"]
        source = Path(item["source"])
        target = Path(item["target"])
        relative = Path(item["relative_path"])

        if action in {"copy_missing", "copy_newer_legacy"}:
            if target.exists():
                backup = backup_root / "canonical-overwritten" / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            applied.append({**item, "result": "copied"})
        elif action == "keep_newer_canonical":
            backup = backup_root / "legacy-conflicts" / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, backup)
            applied.append({**item, "result": "legacy_conflict_preserved"})
        else:
            applied.append({**item, "result": "unchanged"})

    result = {
        **plan,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "backup_root": str(backup_root),
        "items": applied,
    }
    report_path = backup_root / "state-root-migration-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    result["report_path"] = str(report_path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy-aa-root", type=Path, required=True)
    parser.add_argument("--canonical-aa-root", type=Path, required=True)
    parser.add_argument("--backup-root", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    plan = build_state_migration_plan(args.legacy_aa_root, args.canonical_aa_root)
    result = apply_state_migration(plan, args.backup_root) if args.apply else plan
    summary = {
        "applied": bool(args.apply),
        "counts": result.get("counts", {}),
        "report_path": result.get("report_path"),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
