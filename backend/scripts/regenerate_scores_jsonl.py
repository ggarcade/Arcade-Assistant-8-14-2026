"""
Regenerate scores.jsonl from mame_scores.json.

This is a break-glass maintenance tool. It previews by default and refuses to
rewrite ScoreKeeper state unless --apply and an explicit confirmation phrase are
provided. Applied rewrites go through the ScoreKeeper score-write contract.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.drive_root import get_drive_root
from backend.services.scorekeeper.score_write_contract import (
    ScoreWriteContext,
    canonical_score_source,
    rewrite_scores_jsonl,
)


CONFIRM_PHRASE = "REGENERATE SCOREKEEPER"


def _resolve_drive_root(value: Optional[str]) -> Path:
    if value:
        return Path(value)
    return get_drive_root(context="regenerate_scores_jsonl")


def _build_rows(mame_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for rom, entries in mame_data.items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rows.append({
                "timestamp": entry.get("timestamp", datetime.now().isoformat()),
                "game": rom,
                "game_rom": rom,
                "rom_name": rom,
                "player": entry.get("name") or entry.get("player") or "???",
                "score": entry.get("score", 0),
                "rank": entry.get("rank", 0),
                "source": canonical_score_source(entry.get("source"), "hi2txt"),
                "device_id": "maintenance-script",
                "frontend_source": "mame",
            })
    return rows


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Preview or regenerate ScoreKeeper scores.jsonl.")
    parser.add_argument("--drive-root", help="Arcade Assistant drive root. Defaults to configured drive root.")
    parser.add_argument("--apply", action="store_true", help="Actually rewrite scores.jsonl.")
    parser.add_argument("--confirm", help=f"Required with --apply. Must equal '{CONFIRM_PHRASE}'.")
    args = parser.parse_args(argv)

    drive_root = _resolve_drive_root(args.drive_root)
    mame_scores = drive_root / ".aa" / "state" / "scorekeeper" / "mame_scores.json"

    if not mame_scores.exists():
        print(f"ERROR: {mame_scores} not found.")
        return 1

    with open(mame_scores, "r", encoding="utf-8") as handle:
        mame_data = json.load(handle)

    if not isinstance(mame_data, dict):
        print(f"ERROR: {mame_scores} did not contain a ROM-to-scores object.")
        return 1

    rows = _build_rows(mame_data)
    print(f"Prepared {len(rows)} score rows from {len(mame_data)} MAME games.")

    if not args.apply:
        print("DRY RUN: no files were changed. Use --apply with the confirmation phrase to rewrite scores.jsonl.")
        return 0

    if args.confirm != CONFIRM_PHRASE:
        print(f"REFUSING WRITE: --confirm must equal '{CONFIRM_PHRASE}'.")
        return 2

    result = rewrite_scores_jsonl(
        ScoreWriteContext(
            drive_root=drive_root,
            manifest={"sanctioned_paths": [".aa/state"]},
            backup_on_write=True,
            device="maintenance-script",
            panel="maintenance-script",
            trusted_context="regenerate_scores_jsonl",
        ),
        rows,
        action="regenerate_scores_jsonl",
        details={
            "source": "hi2txt",
            "row_count": len(rows),
            "mame_scores_path": str(mame_scores),
        },
    )
    print(f"WRITE {result['status']}: {result.get('rows_written', len(rows))} rows.")
    print(f"Snapshot: {result.get('backup_path')}")
    print(f"File backup: {result.get('file_backup_path')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
