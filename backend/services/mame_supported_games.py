"""
MAME supported-game matrix loader.

This matrix is the source of truth for customer-facing automatic MAME capture
claims. Code presence, hi2txt support, or a local parsed score is not proof that
a ROM is supported for V1.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from backend.constants.drive_root import get_project_root


MATRIX_RELATIVE_PATH = Path("configs") / "scorekeeper" / "mame_supported_games.json"
MATRIX_SOURCE_OF_TRUTH = "configs/scorekeeper/mame_supported_games.json"
VALID_STATUSES = {"proven", "partial", "unsupported", "cut", "unproven"}
REQUIRED_FIELDS = {
    "game_title",
    "rom_name",
    "runtime",
    "manual_scoring",
    "hi2txt_post_game_status",
    "lua_live_status",
    "v1_status",
    "proof_date",
    "proof_method",
    "known_issues",
    "ui_label",
}
STATUS_FIELDS = {"hi2txt_post_game_status", "lua_live_status", "v1_status"}


def normalize_rom_name(rom_name: Optional[str]) -> str:
    """Normalize ROM names for case-insensitive matrix lookup."""
    return str(rom_name or "").strip().lower()


def matrix_path(project_root: Optional[Path] = None) -> Path:
    """Return the repo-local matrix path."""
    return Path(project_root or get_project_root()) / MATRIX_RELATIVE_PATH


def default_capture_status(rom_name: Optional[str], game_title: Optional[str] = None) -> Dict[str, Any]:
    """Fail-safe status for ROMs absent from the matrix."""
    normalized = normalize_rom_name(rom_name)
    return {
        "game_title": game_title or normalized or None,
        "rom_name": normalized,
        "runtime": "mame",
        "manual_scoring": True,
        "hi2txt_post_game_status": "unproven",
        "lua_live_status": "unproven",
        "v1_status": "unsupported",
        "proof_date": None,
        "proof_method": None,
        "known_issues": "No supported-game matrix row exists for this ROM.",
        "ui_label": "Manual scoring available; automatic capture unsupported until matrix proof",
        "source_of_truth": MATRIX_SOURCE_OF_TRUTH,
    }


def _validate_row(row: Mapping[str, Any], index: int) -> Dict[str, Any]:
    if not isinstance(row, Mapping):
        raise ValueError(f"row {index} must be an object")

    missing = sorted(REQUIRED_FIELDS - set(row.keys()))
    if missing:
        raise ValueError(f"row {index} missing required fields: {', '.join(missing)}")

    normalized_rom = normalize_rom_name(row.get("rom_name"))
    if not normalized_rom:
        raise ValueError(f"row {index} has empty rom_name")

    if row.get("manual_scoring") is not True:
        raise ValueError(f"{normalized_rom}: manual_scoring must be true")

    for field in STATUS_FIELDS:
        value = row.get(field)
        if value not in VALID_STATUSES:
            raise ValueError(f"{normalized_rom}: {field} must be one of {sorted(VALID_STATUSES)}")

    if row.get("v1_status") == "proven":
        proof_date = str(row.get("proof_date") or "").strip()
        proof_method = str(row.get("proof_method") or "").strip()
        if not proof_date or not proof_method or proof_method == "pending cabinet proof":
            raise ValueError(f"{normalized_rom}: proven status requires proof_date and proof_method")

    clean = dict(row)
    clean["rom_name"] = normalized_rom
    clean["source_of_truth"] = MATRIX_SOURCE_OF_TRUTH
    return clean


def validate_matrix_rows(rows: Any) -> List[Dict[str, Any]]:
    """Validate and return cleaned matrix rows."""
    if not isinstance(rows, list):
        raise ValueError("matrix games must be a list")

    seen = set()
    clean_rows: List[Dict[str, Any]] = []
    for index, row in enumerate(rows):
        clean = _validate_row(row, index)
        rom = clean["rom_name"]
        if rom in seen:
            raise ValueError(f"duplicate matrix rom_name: {rom}")
        seen.add(rom)
        clean_rows.append(clean)
    return clean_rows


def load_mame_supported_games(matrix_file: Optional[Path] = None) -> Dict[str, Any]:
    """
    Load and validate the MAME supported-game matrix.

    Fail safe: missing or invalid matrix data returns an empty lookup plus errors.
    Callers should treat absent rows as manual-only/unsupported for automatic V1
    capture, not as implicit support.
    """
    path = Path(matrix_file) if matrix_file is not None else matrix_path()
    result: Dict[str, Any] = {
        "path": str(path),
        "source_of_truth": MATRIX_SOURCE_OF_TRUTH,
        "rows": [],
        "by_rom": {},
        "errors": [],
    }

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        result["errors"].append(f"matrix_load_failed: {exc}")
        return result

    rows = raw.get("games") if isinstance(raw, dict) else raw
    try:
        clean_rows = validate_matrix_rows(rows)
    except Exception as exc:
        result["errors"].append(f"matrix_validation_failed: {exc}")
        return result

    result["rows"] = clean_rows
    result["by_rom"] = {row["rom_name"]: row for row in clean_rows}
    return result


def lookup_capture_status(rom_name: Optional[str], game_title: Optional[str] = None) -> Dict[str, Any]:
    """Return matrix-backed capture status for a ROM, defaulting to manual-only safety."""
    matrix = load_mame_supported_games()
    normalized = normalize_rom_name(rom_name)
    status = matrix["by_rom"].get(normalized)
    if status:
        status = dict(status)
    else:
        status = default_capture_status(normalized, game_title)
    status["matrix_errors"] = matrix["errors"]
    return status
