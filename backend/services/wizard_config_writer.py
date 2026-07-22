"""Controller Wizard config writer service.

This module provides write capability for Wizard-owned console/handheld
emulator controller configs.  It mirrors the safety architecture of
chuck_config_writer.py but is independent and does NOT share any write
state with Controller Chuck.

WHAT THIS SERVICE DOES
----------------------
* Applies targeted key/value patches to Wizard-owned emulator config files.
* Creates a timestamped backup BEFORE every write via backup.py.
* Validates that the write target is within the sanctioned drive root.
* Supports one-click rollback to the most recent backup.
* Enforces WIZARD_LIVE_WRITE_DOMAIN_IDS as an explicit blast radius control.
* Handles INI/CFG format via targeted line patching (comments preserved).

WHAT THIS SERVICE DOES NOT DO
------------------------------
* Does NOT write to Chuck-owned configs (MAME, Model 2, Supermodel, etc.).
* Does NOT bypass sanctioned path checks.
* Does NOT write without creating a backup first.
* Does NOT modify keys outside the submitted patch.
* Does NOT import or reference any Chuck write service.

SAFETY ARCHITECTURE
-------------------
1. WIZARD_LIVE_WRITE_DOMAIN_IDS gates which emulators can be written to.
2. require_scope(request, "config") enforces config scope on routes.
3. is_allowed_file() validates the target is under the drive root.
4. create_backup() snapshots the file before any mutation.
5. Post-write validation reads the file back to confirm integrity.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .backup import create_backup, restore_from_backup
from . import audit_log
from .console_wizard_domains import (
    DOMAIN_POLICIES,
    DomainPolicy,
    is_live_write_enabled,
    LIVE_WRITE_DOMAIN_IDS,
)
from .policies import is_allowed_file

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Blast radius control: explicit set of emulators Wizard can WRITE to.
# All console/handheld emulators with preview lanes.
# ---------------------------------------------------------------------------

WIZARD_LIVE_WRITE_DOMAIN_IDS: Set[str] = {
    "retroarch",
    "dolphin",
    "cemu",
    "duckstation",
    "ppsspp",
    "rpcs3",
    "yuzu",
    "redream",
}

# Domains that have their own structured write routes with higher safety bars
# (preview-fingerprint match, apply-plan hash, operator arm checkbox, etc.).
# The generic controller-config-apply/{emulator} route MUST refuse these domains
# so operators can't bypass the structured flow.
STRUCTURED_ROUTE_DOMAINS: Set[str] = {"dolphin", "cemu"}

# flycast_dreamcast is deliberately EXCLUDED from write sets:
# it is an audit-only fallback domain (Redream is primary Dreamcast emulator).

# ---------------------------------------------------------------------------
# Backup directory under the .aa state tree
# ---------------------------------------------------------------------------

WIZARD_BACKUP_SUBDIR = ".aa/backups/controller_wizard"


def is_wizard_write_enabled(domain_id: str) -> bool:
    """Return True if Wizard is allowed to write to this emulator's config."""
    normalized = (domain_id or "").strip().lower()
    if normalized not in WIZARD_LIVE_WRITE_DOMAIN_IDS:
        return False
    policy = DOMAIN_POLICIES.get(normalized)
    if policy is None:
        return False
    cc = policy.controller_config
    return bool(cc and cc.write_support)


def apply_wizard_config_patch(
    drive_root: Path,
    emulator: str,
    patch: Dict[str, str],
    *,
    manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Apply a targeted key/value patch to a Wizard-owned emulator config.

    Parameters
    ----------
    drive_root : Path
        The arcade drive root.
    emulator : str
        The emulator domain ID.
    patch : dict
        Key/value pairs to write.

    Returns
    -------
    dict
        Structured result. Never raises.
    """

    normalized = (emulator or "").strip().lower()
    policy = DOMAIN_POLICIES.get(normalized)
    if policy is None:
        return _result("unknown_domain", reason=f"'{emulator}' is not a Wizard domain.")

    if not is_wizard_write_enabled(normalized):
        return _result(
            "write_disabled",
            reason=(
                f"Write support is not enabled for '{emulator}'. "
                f"WIZARD_LIVE_WRITE_DOMAIN_IDS = {WIZARD_LIVE_WRITE_DOMAIN_IDS}"
            ),
        )

    # Domains with structured routes (Dolphin GCPadNew, Cemu controller-profile)
    # must NOT be writable via the generic patch route because they have higher safety
    # bars (preview-fingerprint, apply-plan hash, confirmation phrase).
    if normalized in STRUCTURED_ROUTE_DOMAINS:
        return _result(
            "structured_route_required",
            reason=(
                f"'{emulator}' has a dedicated structured write route with higher "
                f"safety requirements. Use the emulator-specific apply route instead "
                f"of the generic patch endpoint."
            ),
        )

    if not patch or not isinstance(patch, dict):
        return _result("invalid_patch", reason="Patch must be a non-empty dictionary.")

    # Sanitize patch values and reject newlines to prevent line injection.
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
    cc = policy.controller_config
    if cc is None:
        return _result("unresolved", reason="No controller_config defined for this domain.")

    resolved_path = _resolve_writable_config(
        drive_root,
        cc.controller_config_path_hints,
        policy.config_path_hints,
    )
    if resolved_path is None:
        return _result("unresolved", reason="No writable config path found.")

    # Portability check: resolve symlinks and .. before comparing.
    if not _is_under_root(resolved_path, drive_root):
        return _result("blocked", reason="Config path is outside the drive root.")

    sanctioned_paths = (manifest or {}).get("sanctioned_paths") or []
    if not sanctioned_paths or not is_allowed_file(resolved_path, drive_root, sanctioned_paths):
        return _result("blocked", reason="Config path is not sanctioned by manifest.")

    rel_path = _safe_relative(resolved_path, drive_root) or resolved_path.name

    if not resolved_path.exists():
        return _result(
            "missing",
            path=rel_path,
            reason="Config file does not exist at the resolved path.",
        )

    # Compute the requested change before creating a backup.  A no-op is not a
    # write and should not create misleading transaction evidence.
    try:
        original_bytes = resolved_path.read_bytes()
        original_text = original_bytes.decode("utf-8", errors="replace")
        patched_text, keys_changed = _apply_config_patch(original_text, sanitized_patch)
    except Exception as exc:
        return _result(
            "read_failed",
            path=rel_path,
            reason=f"Config could not be read before previewing the write: {exc}",
        )

    if not keys_changed:
        return _result(
            "no_changes",
            path=rel_path,
            reason="No matching keys found in config; nothing was changed.",
        )

    # SAFETY: Create backup BEFORE any mutation.
    try:
        backup_path = create_backup(resolved_path, drive_root)
        backup_rel = _safe_relative(backup_path, drive_root) or str(backup_path)
    except Exception as exc:
        logger.error("Wizard backup failed: emulator=%s error=%s", emulator, exc)
        return _result(
            "backup_failed",
            path=rel_path,
            reason=f"Backup creation failed: {exc}",
        )

    # Apply, verify, and audit as one transaction.  Audit is part of success:
    # if it cannot be written, restore the exact original bytes.
    try:
        _atomic_replace_bytes(resolved_path, patched_text.encode("utf-8"))
        validation = _validate_write(resolved_path, keys_changed, sanitized_patch)
        if validation.get("status") != "pass":
            raise RuntimeError(f"Readback validation failed: {validation}")

        audit_log.append_strict(
            {
                "scope": "controller_wizard",
                "action": "controller_config_apply",
                "emulator": normalized,
                "path": rel_path,
                "backup_path": backup_rel,
                "keys_changed": keys_changed,
                "result": "applied",
            },
            drive_root=drive_root,
        )
    except Exception as exc:
        logger.error("Wizard transaction failed: emulator=%s error=%s", emulator, exc)
        rollback_verified = False
        try:
            _atomic_replace_bytes(resolved_path, original_bytes)
            rollback_verified = resolved_path.read_bytes() == original_bytes
            logger.info("Wizard byte-exact rollback completed after transaction failure.")
        except Exception as rollback_exc:
            logger.error("Wizard byte-exact rollback failed: %s", rollback_exc)
        return _result(
            "transaction_failed",
            path=rel_path,
            backup_path=backup_rel,
            rollback_verified=rollback_verified,
            reason=f"Config transaction failed: {exc}. Original bytes were restored: {rollback_verified}.",
        )

    return {
        "emulator": normalized,
        "display_name": policy.display_name,
        "status": "applied",
        "path": rel_path,
        "backup_path": backup_rel,
        "keys_changed": keys_changed,
        "keys_requested": list(sanitized_patch.keys()),
        "validation": validation,
        "readback_verified": True,
        "audit_log_written": True,
        "transactional": True,
        "owner": "controller_wizard",
    }


def restore_wizard_config(
    drive_root: Path,
    emulator: str,
    *,
    manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Restore a Wizard-owned emulator config from its most recent backup."""

    normalized = (emulator or "").strip().lower()
    policy = DOMAIN_POLICIES.get(normalized)
    if policy is None:
        return _result("unknown_domain", reason=f"'{emulator}' is not a Wizard domain.")

    if not is_wizard_write_enabled(normalized):
        return _result(
            "write_disabled",
            reason=f"Write/restore is not enabled for '{emulator}'.",
        )

    cc = policy.controller_config
    if cc is None:
        return _result("unresolved", reason="No controller_config defined.")

    resolved_path = _resolve_writable_config(
        drive_root,
        cc.controller_config_path_hints,
        policy.config_path_hints,
    )
    if resolved_path is None:
        return _result("unresolved", reason="No config path found to restore.")

    sanctioned_paths = (manifest or {}).get("sanctioned_paths") or []
    if not sanctioned_paths or not is_allowed_file(resolved_path, drive_root, sanctioned_paths):
        return _result("blocked", reason="Config path is not sanctioned by manifest.")

    rel_path = _safe_relative(resolved_path, drive_root) or resolved_path.name

    backup = _find_latest_backup(drive_root, resolved_path)
    if backup is None:
        return _result(
            "no_backup",
            path=rel_path,
            reason="No backup found to restore from.",
        )

    backup_rel = _safe_relative(backup, drive_root) or str(backup)

    try:
        original_bytes = resolved_path.read_bytes()
        pre_restore_backup = create_backup(resolved_path, drive_root)
        pre_restore_backup_rel = _safe_relative(pre_restore_backup, drive_root) or str(pre_restore_backup)
    except Exception as exc:
        return _result(
            "backup_failed",
            path=rel_path,
            reason=f"Could not back up the current config before restore: {exc}",
        )

    try:
        restored_bytes = backup.read_bytes()
        _atomic_replace_bytes(resolved_path, restored_bytes)
        if resolved_path.read_bytes() != restored_bytes:
            raise RuntimeError("Restored file did not match the selected backup during readback.")
        audit_log.append_strict(
            {
                "scope": "controller_wizard",
                "action": "controller_config_restore",
                "emulator": normalized,
                "path": rel_path,
                "restored_from": backup_rel,
                "pre_restore_backup": pre_restore_backup_rel,
                "result": "restored",
            },
            drive_root=drive_root,
        )
    except Exception as exc:
        logger.error("Wizard restore transaction failed: emulator=%s error=%s", emulator, exc)
        rollback_verified = False
        try:
            _atomic_replace_bytes(resolved_path, original_bytes)
            rollback_verified = resolved_path.read_bytes() == original_bytes
        except Exception as rollback_exc:
            logger.error("Wizard restore rollback failed: %s", rollback_exc)
        return _result(
            "transaction_failed",
            path=rel_path,
            rollback_verified=rollback_verified,
            reason=f"Restore transaction failed: {exc}. Original bytes were restored: {rollback_verified}.",
        )

    return {
        "emulator": normalized,
        "display_name": policy.display_name,
        "status": "restored",
        "path": rel_path,
        "restored_from": backup_rel,
        "pre_restore_backup": pre_restore_backup_rel,
        "readback_verified": True,
        "audit_log_written": True,
        "transactional": True,
        "owner": "controller_wizard",
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _result(status: str, **kwargs) -> Dict[str, Any]:
    """Build a standard result dict."""
    base = {"status": status, "owner": "controller_wizard"}
    base.update(kwargs)
    return base


def _atomic_replace_bytes(target: Path, payload: bytes) -> None:
    """Atomically replace *target* with *payload* in the same directory."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _resolve_writable_config(
    drive_root: Path,
    cc_hints: tuple,
    policy_hints: tuple,
) -> Optional[Path]:
    """Resolve the first existing config path from hints."""
    for hint in (cc_hints or ()):
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate
    for hint in (policy_hints or ()):
        candidate = drive_root / hint
        if candidate.exists() and candidate.is_file():
            return candidate
    if cc_hints:
        return drive_root / cc_hints[0]
    if policy_hints:
        return drive_root / policy_hints[0]
    return None


def _is_under_root(path: Path, root: Path) -> bool:
    """Return True if resolved path is under the resolved drive root."""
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


def _apply_config_patch(
    text: str, patch: Dict[str, str]
) -> Tuple[str, List[str]]:
    """Apply key/value patches to config text (INI/CFG/YAML-style).

    Only lines matching ``key = value`` (with ``=``, ``:``, or tab
    delimiters) are modified. All other lines are preserved exactly.

    Returns the patched text and a list of keys that were actually changed.
    """
    patch_lower = {k.strip().lower(): v for k, v in patch.items()}
    keys_changed: List[str] = []
    result_lines: List[str] = []

    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";", "[", "//")):
            result_lines.append(line)
            continue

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
            leading_ws = line[: len(line) - len(line.lstrip())]
            original_key = key_part.strip()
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
            if not stripped or stripped.startswith(("#", ";", "[", "//")):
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
    backup_base = drive_root / ".aa" / "backups"
    if not backup_base.exists():
        return None

    try:
        rel = str(config_path.relative_to(drive_root))
    except ValueError:
        return None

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

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]
