import json
import os
from pathlib import Path

from backend.services.state_root_migration import (
    apply_state_migration,
    build_state_migration_plan,
)


def _write(path: Path, text: str, mtime_ns: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(mtime_ns, mtime_ns))


def test_plan_and_apply_preserve_both_sides_of_conflicts(tmp_path):
    legacy = tmp_path / "legacy" / ".aa"
    canonical = tmp_path / "canonical" / ".aa"
    second = 1_000_000_000
    _write(legacy / "state" / "missing.json", "legacy only", 1_700_000_010 * second)
    _write(legacy / "state" / "newer.json", "legacy newer", 1_700_000_030 * second)
    _write(canonical / "state" / "newer.json", "canonical old", 1_700_000_020 * second)
    _write(legacy / "state" / "older.json", "legacy old", 1_700_000_010 * second)
    _write(canonical / "state" / "older.json", "canonical newer", 1_700_000_040 * second)
    _write(legacy / "state" / "same.json", "same", 1_700_000_010 * second)
    _write(canonical / "state" / "same.json", "same", 1_700_000_020 * second)

    plan = build_state_migration_plan(legacy, canonical)
    assert plan["counts"] == {
        "copy_missing": 1,
        "copy_newer_legacy": 1,
        "keep_newer_canonical": 1,
        "identical": 1,
    }

    backup = canonical / "backups" / "migration"
    result = apply_state_migration(plan, backup)

    assert (canonical / "state" / "missing.json").read_text() == "legacy only"
    assert (canonical / "state" / "newer.json").read_text() == "legacy newer"
    assert (backup / "canonical-overwritten" / "newer.json").read_text() == "canonical old"
    assert (canonical / "state" / "older.json").read_text() == "canonical newer"
    assert (backup / "legacy-conflicts" / "older.json").read_text() == "legacy old"
    assert json.loads(Path(result["report_path"]).read_text())["version"] == 1
