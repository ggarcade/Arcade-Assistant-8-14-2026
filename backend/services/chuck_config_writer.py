"""Controller Chuck config writer service.

This module provides write capability for Chuck-owned arcade emulator
controller configs.  It is the Phase 2 complement to the Phase 1
read-only preview service (chuck_config_preview.py).

WHAT THIS SERVICE DOES
----------------------
* Applies targeted key/value patches to arcade emulator config files.
* Creates a timestamped backup BEFORE every write via backup.py.
* Validates that the write target is within the sanctioned drive root.
* Supports one-click rollback to the most recent backup.
* Enforces CHUCK_LIVE_WRITE_DOMAIN_IDS — an explicit blast radius control.

WHAT THIS SERVICE DOES NOT DO
------------------------------
* Does NOT write to Wizard-owned configs (RetroArch, Dolphin, etc.).
* Does NOT bypass sanctioned path checks.
* Does NOT write without creating a backup first.
* Does NOT modify keys outside the submitted patch (non-controller
  settings are untouched).
* Does NOT import or reference any Wizard write service.

SAFETY ARCHITECTURE
-------------------
1. CHUCK_LIVE_WRITE_DOMAIN_IDS gates which emulators can be written to.
2. require_scope(request, "config") enforces config scope on routes.
3. is_allowed_file() validates the target is under the drive root.
4. create_backup() snapshots the file before any mutation.
5. Post-write validation reads the file back to confirm integrity.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .backup import create_backup, restore_from_backup
from .controller_chuck_domains import (
    ChuckDomain,
    get_chuck_domain,
    CHUCK_DOMAINS,
    forbidden_chuck_domain_message,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Blast radius control — explicit set of emulators Chuck can WRITE to.
# Start conservative (MAME only), expand per-emulator as each is proven.
# ---------------------------------------------------------------------------

# PERMANENT BOUNDARY (AGENTS.md chuck_lane_lock): Chuck ONLY arcade (MAME + mame_gamepad + model2 + supermodel + arcade_profiles + overrides). NEVER RetroArch/console. See domains.py. # CHUCK-2/D7 (Greg 2026-06-11): live writes limited to Chuck's arcade lanes.
# native cabinet lanes; Demul/Flycast routes no longer belong to Chuck.
CHUCK_LIVE_WRITE_DOMAIN_IDS: Set[str] = {
    "mame",
    "mame_gamepad",
    "model2",
    "supermodel",
    "arcade_profiles",
}

# ---------------------------------------------------------------------------
# Backup directory under the .aa state tree
# ---------------------------------------------------------------------------

CHUCK_BACKUP_SUBDIR = ".aa/backups/controller_chuck"


def is_chuck_write_enabled(domain_id: str) -> bool:
    """Return True if Chuck is allowed to write to this emulator's config."""
    normalized = (domain_id or "").strip().lower()
    domain = get_chuck_domain(normalized)
    if domain is None:
        return False
    return (
        normalized in CHUCK_LIVE_WRITE_DOMAIN_IDS
        and domain.controller_config.write_support
    )


def apply_chuck_config_patch(
    drive_root: Path,
    emulator: str,
    patch: Dict[str, str],
) -> Dict[str, Any]:
    """Apply a targeted key/value patch to a Chuck-owned emulator config.

    The patch is a dictionary of ``{key: new_value}`` pairs.  Only the
    specified keys are modified — all other lines in the config file
    are preserved exactly as they were.

    Parameters
    ----------
    drive_root : Path
        The arcade drive root.
    emulator : str
        The emulator domain ID (e.g., ``mame``, ``model2``).
    patch : dict
        Key/value pairs to write (e.g., ``{"P1_BUTTON1": "KEYCODE_A"}``).

    Returns
    -------
    dict
        Structured result with ``status``, ``backup_path``, ``keys_changed``,
        ``validation``, etc.  Never raises — all errors are returned as
        status codes in the response dict.
    """

    domain = get_chuck_domain(emulator)
    if domain is None:
        forbidden_reason = forbidden_chuck_domain_message(emulator)
        if forbidden_reason:
            return _result("forbidden_domain", reason=forbidden_reason)
        return _result("unknown_domain", reason=f"'{emulator}' is not a Chuck domain.")

    if not is_chuck_write_enabled(emulator):
        return _result(
            "write_disabled",
            reason=(
                f"Write support is not enabled for '{emulator}'. "
                f"CHUCK_LIVE_WRITE_DOMAIN_IDS = {CHUCK_LIVE_WRITE_DOMAIN_IDS}"
            ),
        )

    if not patch or not isinstance(patch, dict):
        return _result("invalid_patch", reason="Patch must be a non-empty dictionary.")

    # Sanitize patch values — reject newlines to prevent INI line injection
    sanitized_patch: Dict[str, str] = {}
    for k, v in patch.items():
        if not isinstance(v, str):
            return _result("invalid_patch", reason=f"Patch value for '{k}' must be a string.")
        if "\n" in v or "\r" in v:
            return _result(
                "invalid_patch",
                reason=f"Patch value for '{k}' contains newline characters (rejected for safety).",
            )
        sanitized_patch[k.strip()] = v.strip()

    # Resolve the config file path
    resolved_path = _resolve_writable_config(drive_root, domain)
    if resolved_path is None:
        return _result("unresolved", reason="No writable config path found.")

    # Portability check — resolve symlinks and .. before comparing
    if not _is_under_root(resolved_path, drive_root):
        return _result("blocked", reason="Config path is outside the drive root.")

    # Relative path for logging (never expose absolute)
    rel_path = _safe_relative(resolved_path, drive_root) or resolved_path.name

    if not resolved_path.exists():
        return _result(
            "missing",
            path=rel_path,
            reason="Config file does not exist at the resolved path.",
        )

    # ── SAFETY: Create backup BEFORE any mutation ──────────────────────
    try:
        backup_path = create_backup(resolved_path, drive_root)
        backup_rel = _safe_relative(backup_path, drive_root) or str(backup_path)
    except Exception as exc:
        logger.error("Chuck backup failed: emulator=%s error=%s", emulator, exc)
        return _result(
            "backup_failed",
            path=rel_path,
            reason=f"Backup creation failed: {exc}",
        )

    # ── Apply the patch ────────────────────────────────────────────────
    try:
        original_text = resolved_path.read_text(encoding="utf-8", errors="replace")
        patched_text, keys_changed = _apply_ini_patch(original_text, sanitized_patch)

        if not keys_changed:
            return _result(
                "no_changes",
                path=rel_path,
                backup_path=backup_rel,
                reason="No matching keys found in config — nothing was changed.",
            )

        resolved_path.write_text(patched_text, encoding="utf-8")
    except Exception as exc:
        logger.error("Chuck write failed: emulator=%s error=%s", emulator, exc)
        # Attempt rollback
        try:
            restore_from_backup(backup_path, resolved_path)
            logger.info("Chuck auto-rollback succeeded after write failure.")
        except Exception:
            logger.error("Chuck auto-rollback also failed!")
        return _result(
            "write_failed",
            path=rel_path,
            backup_path=backup_rel,
            reason=f"Config write failed: {exc}. Rollback attempted.",
        )

    # ── Post-write validation ──────────────────────────────────────────
    validation = _validate_write(resolved_path, keys_changed, patch)

    return {
        "emulator": domain.domain_id,
        "display_name": domain.display_name,
        "status": "applied",
        "path": rel_path,
        "backup_path": backup_rel,
        "keys_changed": keys_changed,
        "keys_requested": list(sanitized_patch.keys()),
        "validation": validation,
        "owner": "controller_chuck",
    }


def restore_chuck_config(
    drive_root: Path,
    emulator: str,
) -> Dict[str, Any]:
    """Restore a Chuck-owned emulator config from its most recent backup.

    Parameters
    ----------
    drive_root : Path
        The arcade drive root.
    emulator : str
        The emulator domain ID.

    Returns
    -------
    dict
        Structured result with ``status`` and ``restored_from``.
    """

    domain = get_chuck_domain(emulator)
    if domain is None:
        forbidden_reason = forbidden_chuck_domain_message(emulator)
        if forbidden_reason:
            return _result("forbidden_domain", reason=forbidden_reason)
        return _result("unknown_domain", reason=f"'{emulator}' is not a Chuck domain.")

    if not is_chuck_write_enabled(emulator):
        return _result(
            "write_disabled",
            reason=f"Write/restore is not enabled for '{emulator}'.",
        )

    resolved_path = _resolve_writable_config(drive_root, domain)
    if resolved_path is None:
        return _result("unresolved", reason="No config path found to restore.")

    rel_path = _safe_relative(resolved_path, drive_root) or resolved_path.name

    # Find the most recent backup
    backup = _find_latest_backup(drive_root, resolved_path)
    if backup is None:
        return _result(
            "no_backup",
            path=rel_path,
            reason="No backup found to restore from.",
        )

    backup_rel = _safe_relative(backup, drive_root) or str(backup)

    try:
        restore_from_backup(backup, resolved_path)
    except Exception as exc:
        logger.error("Chuck restore failed: emulator=%s error=%s", emulator, exc)
        return _result(
            "restore_failed",
            path=rel_path,
            reason=f"Restore failed: {exc}",
        )

    return {
        "emulator": domain.domain_id,
        "display_name": domain.display_name,
        "status": "restored",
        "path": rel_path,
        "restored_from": backup_rel,
        "owner": "controller_chuck",
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _result(status: str, **kwargs) -> Dict[str, Any]:
    """Build a standard result dict."""
    base = {"status": status, "owner": "controller_chuck"}
    base.update(kwargs)
    return base


def _resolve_writable_config(
    drive_root: Path, domain: ChuckDomain
) -> Optional[Path]:
    """Resolve the first existing config path for a domain."""
    for hint in domain.controller_config.config_path_hints:
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate
    for hint in domain.config_path_hints:
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate
    # Return first hint even if it doesn't exist (for status reporting)
    if domain.controller_config.config_path_hints:
        return drive_root / domain.controller_config.config_path_hints[0]
    if domain.config_path_hints:
        return drive_root / domain.config_path_hints[0]
    return None


def _is_under_root(path: Path, root: Path) -> bool:
    """Return True if resolved path is under the resolved drive root.

    Uses .resolve() to catch symlinks and '..' traversals.
    """
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _safe_relative(path: Path, base: Path) -> Optional[str]:
    """Return relative path string or None."""
    try:
        return str(path.relative_to(base))
    except ValueError:
        return None


def _apply_ini_patch(
    text: str, patch: Dict[str, str]
) -> Tuple[str, List[str]]:
    """Apply key/value patches to INI/CFG-style text.

    Only lines matching ``key = value`` (with ``=``, ``:``, or tab
    delimiters) are modified.  All other lines — including comments,
    section headers, and blank lines — are preserved exactly.

    Returns the patched text and a list of keys that were actually changed.
    """
    # Build a case-insensitive lookup of the patch
    patch_lower = {k.strip().lower(): v for k, v in patch.items()}
    keys_changed: List[str] = []
    result_lines: List[str] = []

    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        # Skip comments, blanks, section headers
        if not stripped or stripped.startswith(("#", ";", "[")):
            result_lines.append(line)
            continue

        # Try to split on known delimiters
        key_part = None
        delimiter = None
        for delim in ("=", ":", "\t"):
            if delim in stripped:
                key_part, _ = stripped.split(delim, 1)
                delimiter = delim
                break

        if key_part is None:
            result_lines.append(line)
            continue

        key_normalized = key_part.strip().lower()
        if key_normalized in patch_lower:
            new_value = patch_lower[key_normalized]
            # Preserve original indentation and key casing
            leading_ws = line[: len(line) - len(line.lstrip())]
            original_key = key_part.strip()
            # Preserve the line ending style
            line_end = ""
            if line.endswith("\r\n"):
                line_end = "\r\n"
            elif line.endswith("\n"):
                line_end = "\n"
            elif line.endswith("\r"):
                line_end = "\r"

            new_line = f"{leading_ws}{original_key} {delimiter} {new_value}{line_end}"
            result_lines.append(new_line)
            keys_changed.append(original_key)
        else:
            result_lines.append(line)

    return "".join(result_lines), keys_changed


def _validate_write(
    config_path: Path,
    keys_changed: List[str],
    patch: Dict[str, str],
) -> Dict[str, Any]:
    """Read back the config and verify the patched keys are correct."""
    try:
        text = config_path.read_text(encoding="utf-8", errors="replace")
        patch_lower = {k.strip().lower(): v for k, v in patch.items()}
        verified = []
        failed = []

        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", ";", "[")):
                continue
            for delim in ("=", ":", "\t"):
                if delim in stripped:
                    key, value = stripped.split(delim, 1)
                    key_norm = key.strip().lower()
                    if key_norm in patch_lower:
                        expected = patch_lower[key_norm].strip()
                        actual = value.strip()
                        if actual == expected:
                            verified.append(key.strip())
                        else:
                            failed.append({
                                "key": key.strip(),
                                "expected": expected,
                                "actual": actual,
                            })
                    break

        return {
            "status": "pass" if not failed else "partial",
            "verified": verified,
            "failed": failed,
        }
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def _find_latest_backup(drive_root: Path, config_path: Path) -> Optional[Path]:
    """Find the most recent backup for a config file."""
    # Check the standard backup directory structure
    backup_base = drive_root / ".aa" / "backups"
    if not backup_base.exists():
        return None

    # The backup filename contains the relative path with underscores
    try:
        rel = str(config_path.relative_to(drive_root))
    except ValueError:
        return None

    # Build the expected backup filename pattern
    import os
    filename_fragment = rel.replace(os.sep, "_").replace("/", "_")

    candidates: List[Tuple[float, Path]] = []
    for date_dir in backup_base.iterdir():
        if not date_dir.is_dir():
            continue
        for backup_file in date_dir.iterdir():
            if filename_fragment in backup_file.name and backup_file.is_file():
                candidates.append((backup_file.stat().st_mtime, backup_file))

    if not candidates:
        return None

    # Return the most recent
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]
