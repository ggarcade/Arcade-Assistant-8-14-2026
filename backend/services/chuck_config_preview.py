"""Controller Chuck config preview service.

This module provides read-only controller-config previews for Chuck-owned
arcade emulator domains.  It is the Chuck equivalent of the Wizard's
``get_controller_config_preview`` method but operates independently using
Chuck's own domain registry (controller_chuck_domains.py).

WHAT THIS SERVICE DOES
----------------------
* Resolves the config file path for a Chuck-owned emulator.
* Reads the file (if it exists) and extracts controller-relevant entries.
* Returns a structured preview dict (emulator, status, path, entries).

WHAT THIS SERVICE DOES NOT DO
------------------------------
* Does NOT write, modify, or delete any config file.
* Does NOT call any Wizard service, domain, or route.
* Does NOT perform any mutation (POST/PUT/PATCH/DELETE).
* Does NOT expand LIVE_WRITE_DOMAIN_IDS.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .controller_chuck_domains import (
    ChuckDomain,
    get_chuck_domain,
)

logger = logging.getLogger(__name__)

# Controller-relevant terms for INI/CFG key filtering
# (same concept as Wizard's CONTROLLER_PREVIEW_KEY_TERMS)
CHUCK_PREVIEW_KEY_TERMS = frozenset({
    "input",
    "controller",
    "button",
    "joystick",
    "coin",
    "start",
    "player",
    "pad",
    "key",
    "axis",
    "dpad",
    "stick",
    "trigger",
    "control",
    "p1",
    "p2",
    "p3",
    "p4",
    "analog",
    "digital",
    "mapping",
    "bind",
    "joypad",
    "gamepad",
})


def get_chuck_config_preview(
    drive_root: Path,
    emulator: str,
    *,
    max_entries: int = 40,
) -> Dict[str, Any]:
    """Return a read-only controller-config preview for a Chuck-owned domain.

    Parameters
    ----------
    drive_root : Path
        The arcade drive root (e.g., ``W:\\Arcade Assistant Master Build``).
    emulator : str
        The emulator domain ID (e.g., ``mame``, ``model2``).
    max_entries : int
        Maximum number of config entries to return.

    Returns
    -------
    dict
        Structured preview with ``emulator``, ``status``, ``path``,
        ``entries``, and metadata.  Never raises — all errors are
        returned as status codes in the response dict.
    """

    domain = get_chuck_domain(emulator)
    if domain is None:
        return {
            "emulator": emulator,
            "status": "unknown_domain",
            "path": None,
            "entries": [],
            "entry_count": 0,
            "reason": (
                f"'{emulator}' is not a Controller Chuck domain. "
                "Chuck owns arcade-cabinet emulators: MAME, Model 2, "
                "Supermodel, and MAME Gamepad."
            ),
            "write_support": False,
            "owner": "controller_chuck",
        }

    if domain.domain_id == "model2":
        cfg_dir = drive_root / "Emulators" / "Sega Model 2" / "CFG"
        fixture_count = len(list(cfg_dir.glob("*.input"))) if cfg_dir.exists() else 0
        return {
            "emulator": domain.domain_id,
            "display_name": domain.display_name,
            "status": "blocked",
            "path": "Emulators/Sega Model 2/CFG/*.input",
            "config_format": "native binary .input",
            "config_scope": "per-game",
            "read_strategy": "fixture inventory only",
            "preview_strategy": "native schema proof required",
            "entries": [],
            "entry_count": 0,
            "fixture_count": fixture_count,
            "reason": (
                "Model 2 controller mappings are native binary CFG/*.input files. "
                "Chuck will not write invented EMULATOR.INI keys until the binary schema is proven on hardware."
            ),
            "write_support": False,
            "owner": "controller_chuck",
        }

    cc = domain.controller_config
    if not cc.read_support or not cc.preview_support:
        return {
            "emulator": domain.domain_id,
            "display_name": domain.display_name,
            "status": "unsupported",
            "path": None,
            "entries": [],
            "entry_count": 0,
            "reason": cc.support_evidence or "Read/preview support is not enabled.",
            "write_support": cc.write_support,
            "owner": "controller_chuck",
        }

    # Resolve the config file path
    resolved_path = _resolve_config_path(drive_root, domain)
    if resolved_path is None:
        return {
            "emulator": domain.domain_id,
            "display_name": domain.display_name,
            "status": "unresolved",
            "path": None,
            "entries": [],
            "entry_count": 0,
            "reason": "No config file path could be resolved on this drive.",
            "write_support": False,
            "owner": "controller_chuck",
        }

    # Portability check — must be under the drive root
    try:
        resolved_path.relative_to(drive_root)
    except ValueError:
        return {
            "emulator": domain.domain_id,
            "display_name": domain.display_name,
            "status": "blocked",
            "path": str(resolved_path.relative_to(drive_root))
            if _safe_relative(resolved_path, drive_root)
            else str(resolved_path),
            "entries": [],
            "entry_count": 0,
            "reason": "Resolved config path is outside the arcade drive root.",
            "write_support": False,
            "owner": "controller_chuck",
        }

    # Relative path for display (never expose absolute paths)
    try:
        rel_path = str(resolved_path.relative_to(drive_root))
    except ValueError:
        rel_path = resolved_path.name

    if not resolved_path.exists():
        return {
            "emulator": domain.domain_id,
            "display_name": domain.display_name,
            "status": "missing",
            "path": rel_path,
            "entries": [],
            "entry_count": 0,
            "reason": "Config file does not exist at the resolved path.",
            "write_support": False,
            "owner": "controller_chuck",
        }

    # Read the file
    try:
        text = resolved_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning(
            "Chuck config preview read failed: emulator=%s path=%s error=%s",
            domain.domain_id,
            rel_path,
            exc,
        )
        return {
            "emulator": domain.domain_id,
            "display_name": domain.display_name,
            "status": "failed",
            "path": rel_path,
            "entries": [],
            "entry_count": 0,
            "reason": f"Failed to read config file: {exc}",
            "write_support": False,
            "owner": "controller_chuck",
        }

    # Parse and extract controller-relevant entries
    entries = _preview_config_text(
        text,
        preview_strategy=cc.preview_strategy,
        max_entries=max_entries,
    )

    return {
        "emulator": domain.domain_id,
        "display_name": domain.display_name,
        "status": "ready",
        "path": rel_path,
        "config_format": cc.config_format,
        "config_scope": cc.config_scope,
        "read_strategy": cc.read_strategy,
        "preview_strategy": cc.preview_strategy,
        "entries": entries,
        "entry_count": len(entries),
        "write_support": False,
        "reason": cc.support_evidence,
        "native_apply": "Use Chuck's mapping preview and confirmed configure-all flow.",
        "owner": "controller_chuck",
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_config_path(drive_root: Path, domain: ChuckDomain) -> Optional[Path]:
    """Try each config_path_hint until one resolves to a file."""
    for hint in domain.controller_config.config_path_hints:
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate
    # Also try the domain-level config_path_hints
    for hint in domain.config_path_hints:
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate
    # Return the first hint as a non-existent path (for status=missing reporting)
    if domain.controller_config.config_path_hints:
        return drive_root / domain.controller_config.config_path_hints[0]
    if domain.config_path_hints:
        return drive_root / domain.config_path_hints[0]
    return None


def _safe_relative(path: Path, base: Path) -> Optional[str]:
    """Return relative path string or None if not under base."""
    try:
        return str(path.relative_to(base))
    except ValueError:
        return None


def _preview_config_text(
    text: str,
    *,
    preview_strategy: str,
    max_entries: int,
) -> List[Dict[str, str]]:
    """Extract controller-relevant config lines without mutating the file.

    This is Chuck's own implementation — intentionally does not import
    from the Wizard's manager to maintain separation of concerns.
    """
    entries: List[Dict[str, str]] = []
    current_section = ""
    key_filter_mode = preview_strategy == "controller_key_preview"

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current_section = stripped[1:-1].strip()
            continue

        key, value = _split_config_line(stripped)
        if key_filter_mode:
            haystack = f"{current_section} {key} {value}".lower()
            if not any(term in haystack for term in CHUCK_PREVIEW_KEY_TERMS):
                continue

        entries.append({
            "line": str(line_number),
            "section": current_section,
            "key": key[:120],
            "value": value[:160],
        })
        if len(entries) >= max_entries:
            break

    return entries


def _split_config_line(line: str) -> tuple[str, str]:
    """Split a config line into key/value on the first delimiter."""
    for delimiter in ("=", ":", "\t"):
        if delimiter in line:
            key, value = line.split(delimiter, 1)
            return key.strip(), value.strip()
    return line[:120], ""
