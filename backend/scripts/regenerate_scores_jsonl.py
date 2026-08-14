"""Safely regenerate ScoreKeeper's scores.jsonl from MAME hi2txt data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.drive_root import get_drive_root
from backend.services.hiscore_watcher import (
    HiscoreWatcher,
    read_scores_jsonl_strict,
)
from backend.services.scorekeeper.score_write_contract import scores_file_path


CONFIRM_PHRASE = "REGENERATE SCOREKEEPER"
APPLY_DISABLED_REASON = (
    "coordinated maintenance writes are unavailable until every ScoreKeeper "
    "writer shares an inter-process lock; run without --apply for a safe preview"
)


def _resolve_drive_root(value: Optional[str]) -> Path:
    return Path(value) if value else get_drive_root(context="regenerate_scores_jsonl")


def _validate_mame_data(value: Any) -> Optional[str]:
    if not isinstance(value, dict):
        return "source must contain a ROM-to-scores object"
    if not value:
        return "source contains no MAME games"
    total_entries = 0
    for rom, entries in value.items():
        if not isinstance(rom, str) or not rom.strip():
            return "every ROM key must be a non-empty string"
        if not isinstance(entries, list) or not all(
            isinstance(entry, dict) for entry in entries
        ):
            return f"scores for {rom!r} must be a list of objects"
        total_entries += len(entries)
    if not total_entries:
        return "source contains no MAME score entries"
    return None


def _is_mame_row(row: Dict[str, Any]) -> bool:
    game_id = str(row.get("game_id") or "").casefold()
    return bool(
        row.get("game_rom")
        or str(row.get("frontend_source") or "").casefold() == "mame"
        or game_id.startswith("mame_")
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Preview or regenerate ScoreKeeper scores.jsonl."
    )
    parser.add_argument(
        "--drive-root",
        help="Arcade Assistant drive root. Defaults to the configured drive root.",
    )
    parser.add_argument("--apply", action="store_true", help="Rewrite scores.jsonl.")
    parser.add_argument(
        "--confirm",
        help=f"Required with --apply. Must equal '{CONFIRM_PHRASE}'.",
    )
    args = parser.parse_args(argv)
    if args.apply and args.confirm != CONFIRM_PHRASE:
        print(f"REFUSING WRITE: --confirm must equal '{CONFIRM_PHRASE}'.")
        return 2
    if args.apply:
        # ponytail: fail closed until the shared score contract supplies a
        # process-wide maintenance lock; a port probe cannot close the TOCTOU race.
        print(f"REFUSING WRITE: {APPLY_DISABLED_REASON}.")
        return 1

    drive_root = _resolve_drive_root(args.drive_root)
    mame_scores = drive_root / ".aa" / "state" / "scorekeeper" / "mame_scores.json"
    scores_file = scores_file_path(drive_root)
    if not mame_scores.exists():
        print(f"ERROR: {mame_scores} not found.")
        return 1
    try:
        watcher = HiscoreWatcher(str(drive_root), recover_transactions=False)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: could not establish safe ScoreKeeper state: {exc}")
        return 1

    try:
        with open(mame_scores, "r", encoding="utf-8") as handle:
            mame_data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: could not read {mame_scores}: {exc}")
        return 1

    validation_error = _validate_mame_data(mame_data)
    if validation_error:
        print(f"ERROR: {validation_error}.")
        return 1

    try:
        mame_rows = watcher.compile_mame_score_rows(
            mame_data,
            hydrate_live_player_context=False,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: could not compile a safe ScoreKeeper projection: {exc}")
        return 1
    if not mame_rows:
        print("ERROR: canonical MAME projection contains no persistent score rows.")
        return 1
    try:
        preserved = [
            row for row in read_scores_jsonl_strict(scores_file)
            if not _is_mame_row(row)
        ]
    except (OSError, ValueError) as exc:
        print(f"ERROR: refusing malformed {scores_file}: {exc}")
        return 1
    print(
        f"Prepared {len(mame_rows)} MAME score rows "
        f"from {len(mame_data)} games; would preserve "
        f"{len(preserved)} non-MAME rows."
    )
    print("DRY RUN: no files were changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
