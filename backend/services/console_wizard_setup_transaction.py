"""Durable receipts and recovery for confirmed Controller Wizard setup batches.

The manager remains the only emulator adapter dispatcher.  This module owns the
small amount of transaction machinery that must survive a process restart:
preview proof, exact before-state snapshots, receipts, idempotency and Undo.
"""

from __future__ import annotations

import base64
import copy
from contextlib import contextmanager
import hashlib
import json
import os
import re
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import gamepad_preferences as gamepad_prefs
from .cabinet_identity import is_placeholder_device_id, load_cabinet_identity
from .console_wizard_domains import (
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    GOLDEN_REFERENCE_WIZARD_LANES_V1,
)
from .tendency_service import TendencyService


RECEIPT_SCHEMA = "console_wizard_setup_receipt.v1"
PREVIEW_SCHEMA = "console_wizard_setup_preview.v1"
SNAPSHOT_SCHEMA = "console_wizard_setup_snapshot.v1"
JOURNAL_SCHEMA = "console_wizard_setup_journal.v1"
API_PREVIEW_CONTRACT = "console_wizard_setup_api_preview.v1"
CONFIGURE_ALL_RESULT_SCHEMA = "console_wizard_configure_all_result.v1"
APPLY_CONFIRMATION = "APPLY CONSOLE CONTROLLER SETUP"
CONFIGURE_ALL_DEADLINE_SECONDS = 180.0
AUTOMATIC_ROSTER_SETTLE_SECONDS = 15.0
AUTOMATIC_ROSTER_SETTLE_POLL_SECONDS = 0.5
AUTOMATIC_STRICT_CERTIFIED_DOMAINS = frozenset(
    {
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
        "duckstation",
        "ppsspp",
    }
)
AUTOMATIC_ROSTER_MODES = frozenset(
    {"automatic_runtime", "controlled_presence", "slot_projection"}
)
_AUTOMATIC_ROSTER_TRANSIENT_CODES = frozenset(
    {
        "controllers_missing",
        "one_controller_found",
        "external_controllers_missing",
        "external_controller_count_ambiguous",
        "native_xinput_unavailable",
        "cabinet_topology_unverified",
    }
)
STATE_RELATIVE = Path("state/console_wizard/setup_transactions")
_SAFE_PROFILE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_PROCESS_GENERATION = uuid.uuid4().hex
_API_PLAYER_FIELDS = {
    "player",
    "profile_id",
    "device_id",
    "mappings",
    "deadzone",
    "calibration",
}
_ROOT_LOCKS_GUARD = threading.Lock()
_ROOT_LOCKS: Dict[str, threading.RLock] = {}


class SetupTransactionError(RuntimeError):
    """A fail-closed setup transaction rejection with a stable public code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _monotonic() -> float:
    return time.monotonic()


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def _read_json(path: Path) -> Dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise SetupTransactionError("invalid_state", "Controller Wizard transaction state is invalid.")
    return value


class ConsoleWizardSetupTransactionService:
    """One durable owner for a confirmed multi-lane Controller Wizard setup."""

    def __init__(self, drive_root: Path, adapter: Any):
        self.drive_root = Path(drive_root).resolve()
        self.adapter = adapter
        expected_root = self.drive_root / STATE_RELATIVE
        if expected_root.resolve(strict=False) != expected_root:
            raise SetupTransactionError(
                "invalid_state_path",
                "Controller Wizard transaction state cannot use links or aliases.",
            )
        self.root = expected_root
        self.previews = self.root / "previews"
        self.receipts = self.root / "receipts"
        self.snapshots = self.root / "snapshots"
        self.idempotency = self.root / "idempotency"
        self.consumed = self.root / "consumed_previews"
        self.lock_path = self.root / "transaction.lock"
        self.journal_path = self.root / "journal.json"
        self.latest_path = self.root / "latest_receipt.json"
        lock_key = os.path.normcase(str(self.root))
        with _ROOT_LOCKS_GUARD:
            self._lock = _ROOT_LOCKS.setdefault(lock_key, threading.RLock())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def stage_preview(
        self,
        *,
        cabinet_id: str,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
        lanes: List[Dict[str, Any]],
        source_digests: Optional[Dict[str, Any]] = None,
        confirmation_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persist one server-compiled preview without mutating preferences or lanes."""

        with self._exclusive():
            self._assert_unlocked()
            return self._stage_preview_locked(
                cabinet_id=cabinet_id,
                user_profile_id=user_profile_id,
                players=players,
                resolved_roster=resolved_roster,
                preference_document=preference_document,
                lanes=lanes,
                source_digests=source_digests,
                confirmation_text=confirmation_text,
            )

    def preview_api(
        self,
        *,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        target_domain: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Build and persist one server-owned public Setup API preview."""

        with self._exclusive():
            self._assert_unlocked()
            target = self._normalize_api_target_domain(target_domain)
            profile = self._profile_id(user_profile_id)
            draft = self._normalize_api_players(players)
            cabinet_id = self._resolve_local_cabinet_id()
            roster = self._resolve_api_roster(profile, draft)
            saved_at = _utc_now()
            preference_document = self._build_api_preferences(
                cabinet_id=cabinet_id,
                players=draft,
                resolved_roster=roster,
                saved_at=saved_at,
            )
            capabilities = self._certified_api_inventory(target)
            compiled = self._compile_api_lanes(
                cabinet_id=cabinet_id,
                user_profile_id=profile,
                players=draft,
                resolved_roster=roster,
                preference_document=preference_document,
                capabilities=capabilities,
                pending_code="native_certification_pending",
                target_domain=target,
            )
            lanes = self._normalize_lanes(compiled["lanes"])
            self._validate_api_lanes(lanes, capabilities, draft, target_domain=target)
            source_digests = self._normalize_source_digests(compiled.get("source_digests"))
            target_manifest = self._target_manifest(lanes)
            proof = self._api_proof(
                cabinet_id=cabinet_id,
                capabilities=capabilities,
                resolved_roster=roster,
                preference_document=preference_document,
                lanes=lanes,
                source_digests=source_digests,
                target_manifest=target_manifest,
            )
            api_private = {
                "process_generation": _PROCESS_GENERATION,
                "players": copy.deepcopy(draft),
                "saved_at": saved_at,
                "capabilities": copy.deepcopy(capabilities),
                "target_domain": target,
                "target_manifest": target_manifest,
                "proof": proof,
            }
            return self._stage_preview_locked(
                cabinet_id=cabinet_id,
                user_profile_id=profile,
                players=draft,
                resolved_roster=roster,
                preference_document=preference_document,
                lanes=lanes,
                source_digests=source_digests,
                confirmation_text=compiled.get("confirmation_text"),
                extra_content={
                    "api_contract": API_PREVIEW_CONTRACT,
                    "api_private": api_private,
                },
            )

    def configure_all_api(
        self,
        *,
        user_profile_id: str,
        idempotency_key: str,
    ) -> Dict[str, Any]:
        """Resolve, compile, revalidate, and atomically apply the live setup once."""

        deadline = _monotonic() + CONFIGURE_ALL_DEADLINE_SECONDS
        with self._exclusive(deadline=deadline):
            profile = self._profile_id(user_profile_id)
            key_hash = self._idempotency_hash(idempotency_key)
            request_digest = _digest(
                {
                    "schema": CONFIGURE_ALL_RESULT_SCHEMA,
                    "user_profile_id": profile,
                }
            )
            self._assert_unlocked()
            # A replay must obey the same recovery lock as a new Configure All
            # request.  Returning it first would make the locked primary door
            # appear successful while exact recovery is still required.
            replay = self._idempotent_configure_result(key_hash, request_digest)
            if replay is not None:
                return replay
            if _monotonic() >= deadline:
                raise SetupTransactionError(
                    "setup_timed_out",
                    "Controller setup took too long. Nothing was changed.",
                )

            cabinet_id = self._resolve_local_cabinet_id()
            roster, roster_mode = self._resolve_settled_automatic_api_roster_result(
                profile,
                deadline=deadline,
            )
            draft = self._build_automatic_api_players(profile, roster)
            saved_at = _utc_now()
            preserve_existing_preferences = (
                roster_mode == "slot_projection"
                and self._has_persisted_physical_pair(user_profile_id=profile)
            )
            preference_document = self._build_api_preferences(
                cabinet_id=cabinet_id,
                players=draft,
                resolved_roster=roster,
                saved_at=saved_at,
                user_profile_id=profile,
                roster_mode=roster_mode,
            )
            capabilities = self._automatic_api_inventory()
            installed_domains = [
                row["domain_id"] for row in capabilities if row.get("installed") is True
            ]
            if not installed_domains:
                raise SetupTransactionError(
                    "no_installed_targets",
                    "No supported emulator targets are installed on this arcade.",
                )
            compiled = self._compile_api_lanes(
                cabinet_id=cabinet_id,
                user_profile_id=profile,
                players=draft,
                resolved_roster=roster,
                preference_document=preference_document,
                capabilities=capabilities,
                pending_code="native_certification_pending",
                roster_mode=roster_mode,
            )
            lanes = self._normalize_lanes(compiled["lanes"])
            self._validate_api_lanes(
                lanes,
                capabilities,
                draft,
                expected_domains=installed_domains,
            )
            source_digests = self._normalize_source_digests(compiled.get("source_digests"))
            target_manifest = self._target_manifest(lanes)
            proof = self._api_proof(
                cabinet_id=cabinet_id,
                capabilities=capabilities,
                resolved_roster=roster,
                preference_document=preference_document,
                lanes=lanes,
                source_digests=source_digests,
                target_manifest=target_manifest,
            )
            if _monotonic() >= deadline:
                raise SetupTransactionError(
                    "setup_timed_out",
                    "Controller setup took too long. Nothing was changed.",
                )
            private = {
                "process_generation": _PROCESS_GENERATION,
                "players": copy.deepcopy(draft),
                "saved_at": saved_at,
                "capabilities": copy.deepcopy(capabilities),
                "target_domain": None,
                "target_manifest": target_manifest,
                "proof": proof,
                "roster_mode": roster_mode,
                "preserve_existing_preferences": preserve_existing_preferences,
                "atomic_batch": True,
                "configure_request_digest": request_digest,
                "installed_domains": installed_domains,
            }
            staged = self._stage_preview_locked(
                cabinet_id=cabinet_id,
                user_profile_id=profile,
                players=draft,
                resolved_roster=roster,
                preference_document=preference_document,
                lanes=lanes,
                source_digests=source_digests,
                confirmation_text=compiled.get("confirmation_text"),
                extra_content={
                    "api_contract": API_PREVIEW_CONTRACT,
                    "api_private": private,
                },
            )
            preview = self._read_preview(str(staged["preview_id"]))
            stored_private = preview.get("api_private")
            if (
                not isinstance(stored_private, Mapping)
                or stored_private.get("process_generation") != _PROCESS_GENERATION
                or stored_private.get("roster_mode") != roster_mode
                or stored_private.get("preserve_existing_preferences")
                is not preserve_existing_preferences
                or stored_private.get("atomic_batch") is not True
                or stored_private.get("configure_request_digest") != request_digest
            ):
                raise SetupTransactionError(
                    "stale_preview",
                    "The automatic controller setup proof is invalid.",
                )
            self._revalidate_api_preview(preview, stored_private)
            if _monotonic() >= deadline:
                raise SetupTransactionError(
                    "setup_timed_out",
                    "Controller setup took too long. Nothing was changed.",
                )
            receipt = self._apply_verified_locked(
                preview=preview,
                preview_id=str(staged["preview_id"]),
                preview_digest=str(staged["preview_digest"]),
                idempotency_hash=key_hash,
                expected_target_digest=str(proof["targets"]),
                configure_request_digest=request_digest,
                automatic_installed_domains=installed_domains,
                deadline=deadline,
            )
            idempotency_record = self._read_state_json(
                self.idempotency / f"{key_hash}.json"
            )
            result = self._configure_result_from_receipt(
                receipt,
                installed_domains=installed_domains,
                reason_code=str(idempotency_record.get("configure_reason_code") or "") or None,
            )
            self._persist_configure_result(key_hash, request_digest, result)
            return result

    def apply(
        self,
        *,
        preview_id: str,
        preview_digest: str,
        idempotency_key: str,
        confirmation: str,
    ) -> Dict[str, Any]:
        """Apply a stored preview and durably return its exact receipt."""

        with self._exclusive():
            if confirmation != APPLY_CONFIRMATION:
                raise SetupTransactionError("confirmation_required", "Confirm the reviewed controller setup on screen.")
            preview_key = self._opaque_id(preview_id, "preview_id")
            supplied_digest = self._hex_digest(preview_digest, "preview_digest")
            key_hash = self._idempotency_hash(idempotency_key)
            self._assert_unlocked()
            replay = self._idempotent_receipt(key_hash, supplied_digest)
            if replay is not None:
                return replay
            consumed = self._consumed_preview_receipt(preview_key, supplied_digest, key_hash)
            if consumed is not None:
                return consumed
            preview = self._read_preview(preview_key)
            if preview.get("preview_digest") != supplied_digest:
                raise SetupTransactionError("stale_preview", "The setup preview changed. Refresh and review again.")
            content = self._preview_content(preview, api=False)
            if _digest(content) != supplied_digest:
                raise SetupTransactionError("stale_preview", "The stored setup preview failed verification.")
            validation = self.adapter.setup_transaction_revalidate_preview(preview)
            if not isinstance(validation, Mapping) or validation.get("status") != "ready":
                raise SetupTransactionError("stale_preview", "The controller roster changed after preview. Refresh and review again.")
            return self._apply_verified_locked(
                preview=preview,
                preview_id=preview_key,
                preview_digest=supplied_digest,
                idempotency_hash=key_hash,
            )

    def apply_api(
        self,
        *,
        preview_id: str,
        preview_digest: str,
        idempotency_key: str,
        confirmation: str,
    ) -> Dict[str, Any]:
        """Apply only a current, server-owned Setup API preview."""

        with self._exclusive():
            if confirmation != APPLY_CONFIRMATION:
                raise SetupTransactionError("confirmation_required", "Confirm the reviewed controller setup on screen.")
            preview_key = self._opaque_id(preview_id, "preview_id")
            supplied_digest = self._hex_digest(preview_digest, "preview_digest")
            key_hash = self._idempotency_hash(idempotency_key)
            self._assert_unlocked()
            preview = self._read_preview(preview_key)
            if preview.get("api_contract") != API_PREVIEW_CONTRACT:
                raise SetupTransactionError(
                    "invalid_preview_contract",
                    "This preview was not created by the Controller Wizard Setup API.",
                )
            if preview.get("preview_digest") != supplied_digest:
                raise SetupTransactionError("stale_preview", "The setup preview changed. Refresh and review again.")
            if _digest(self._preview_content(preview, api=True)) != supplied_digest:
                raise SetupTransactionError("stale_preview", "The stored setup preview failed verification.")

            replay = self._idempotent_receipt(key_hash, supplied_digest)
            if replay is not None:
                return replay
            private = preview.get("api_private")
            if not isinstance(private, Mapping):
                raise SetupTransactionError("stale_preview", "The setup preview is missing its private proof.")
            if private.get("process_generation") != _PROCESS_GENERATION:
                raise SetupTransactionError(
                    "process_restarted",
                    "The application restarted after preview. Refresh and review again.",
                )
            if (self.consumed / f"{preview_key}.json").exists():
                raise SetupTransactionError("preview_consumed", "This setup preview was already applied.")

            self._revalidate_api_preview(preview, private)
            return self._apply_verified_locked(
                preview=preview,
                preview_id=preview_key,
                preview_digest=supplied_digest,
                idempotency_hash=key_hash,
                expected_target_digest=str((private.get("proof") or {}).get("targets") or ""),
            )

    def undo(self, *, receipt_id: str) -> Dict[str, Any]:
        """Undo only the latest eligible receipt after exact after-state proof."""

        with self._exclusive():
            self._assert_unlocked()
            receipt_key = self._opaque_id(receipt_id, "receipt_id")
            receipt_path = self.receipts / f"{receipt_key}.json"
            receipt = self._read_receipt(receipt_key)
            latest = self._read_state_json(self.latest_path) if self.latest_path.exists() else {}
            if latest.get("receipt_id") != receipt_key:
                raise SetupTransactionError("undo_not_latest", "Only the latest controller setup can be undone.")
            if receipt.get("undo", {}).get("eligible") is not True:
                raise SetupTransactionError("undo_not_eligible", "This controller setup is not eligible for Undo.")
            archive = self._read_state_json(self.snapshots / f"{receipt_key}.json")
            self._verify_receipt_after_state(receipt)
            for snapshot in archive.get("lane_snapshots") or []:
                self._preflight_restore_lane(snapshot)
            journal = {
                "schema": JOURNAL_SCHEMA,
                "operation": "undo",
                "stage": "undoing",
                "receipt_id": receipt_key,
                "preview_digest": receipt.get("preview_digest"),
                "idempotency_hash": archive.get("idempotency_hash"),
                "previous_latest_receipt_id": archive.get("previous_latest_receipt_id"),
                "preview": archive.get("preview"),
                "preference_snapshot": archive["preference_snapshot"],
                "lane_snapshots": archive["lane_snapshots"],
                "lane_results": receipt.get("lanes") or [],
                "preference_result": receipt.get("preferences"),
                "created_at": _utc_now(),
            }
            self._write_journal(journal)
            if not self._restore_all(journal):
                return self._recovery_required(journal, "Undo recovery is incomplete.")
            rolled_back = copy.deepcopy(receipt)
            rolled_back["status"] = "rolled_back"
            rolled_back["preferences"]["status"] = "rolled_back"
            rolled_back["preferences"]["after_hash"] = rolled_back["preferences"]["before_hash"]
            for lane in rolled_back.get("lanes") or []:
                if lane.get("status") in {"applied", "unchanged", "failed_rolled_back"}:
                    lane["status"] = "rolled_back"
                for target in lane.get("target_files") or []:
                    target["after_exists"] = target["before_exists"]
                    target["after_hash"] = target["before_hash"]
            rolled_back["undo"] = {"eligible": False, "latest_receipt_only": True}
            rolled_back["recovery_required"] = False
            _atomic_write_json(receipt_path, rolled_back)
            self._restore_previous_latest(journal)
            journal["stage"] = "committed"
            self._write_journal(journal)
            self.journal_path.unlink(missing_ok=True)
            return rolled_back

    def status(self) -> Dict[str, Any]:
        with self._exclusive():
            if self.journal_path.exists():
                journal = self._read_state_json(self.journal_path)
                return {
                    "status": "recovery_required",
                    "recovery_required": True,
                    "operation": journal.get("operation"),
                    "stage": journal.get("stage"),
                    "receipt_id": journal.get("receipt_id"),
                }
            latest = self._read_state_json(self.latest_path) if self.latest_path.exists() else {}
            return {
                "status": "ready",
                "recovery_required": False,
                "latest_receipt_id": latest.get("receipt_id"),
            }

    def recover(self) -> Dict[str, Any]:
        """Finalize a committed receipt or restore an interrupted mutation exactly."""

        with self._exclusive():
            if not self.journal_path.exists():
                latest = self._read_state_json(self.latest_path) if self.latest_path.exists() else {}
                return {
                    "status": "ready",
                    "recovery_required": False,
                    "latest_receipt_id": latest.get("receipt_id"),
                }
            journal = self._read_state_json(self.journal_path)
            receipt_id = self._opaque_id(str(journal.get("receipt_id") or ""), "receipt_id")
            receipt_path = self.receipts / f"{receipt_id}.json"
            if journal.get("stage") in {"committing", "committed"} and receipt_path.exists():
                receipt = self._read_state_json(receipt_path)
                self._finalize_committed(journal, receipt)
                return receipt
            if not self._restore_all(journal):
                return self._recovery_required(journal, "Restart recovery is incomplete.")
            receipt = self._receipt_from_journal(journal, status="rolled_back")
            _atomic_write_json(receipt_path, receipt)
            self._write_idempotency(journal, receipt_id)
            self._write_consumed_preview(journal, receipt_id)
            self._restore_previous_latest(journal)
            journal["stage"] = "committed"
            self._write_journal(journal)
            self.journal_path.unlink(missing_ok=True)
            return receipt

    # ------------------------------------------------------------------
    # Preview and apply internals
    # ------------------------------------------------------------------
    def _stage_preview_locked(
        self,
        *,
        cabinet_id: str,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
        lanes: List[Dict[str, Any]],
        source_digests: Optional[Dict[str, Any]],
        confirmation_text: Optional[str],
        extra_content: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        cabinet = self._nonempty(cabinet_id, "cabinet_id")
        profile = self._profile_id(user_profile_id)
        if not isinstance(players, list) or not players:
            raise SetupTransactionError("invalid_players", "A P1 or P1/P2 setup draft is required.")
        if not isinstance(resolved_roster, list) or not resolved_roster:
            raise SetupTransactionError("live_rebind_required", "A verified live controller roster is required.")
        preferences = gamepad_prefs.validate_gamepad_preferences_v3(preference_document)
        self._validate_preference_roster(cabinet, preferences, resolved_roster)
        normalized_lanes = self._normalize_lanes(lanes)
        content = {
            "schema": PREVIEW_SCHEMA,
            "inventory_version": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
            "cabinet_id": cabinet,
            "user_profile_id": profile,
            "players": copy.deepcopy(players),
            "resolved_roster": copy.deepcopy(resolved_roster),
            "preference_document": preferences,
            "lanes": normalized_lanes,
            "source_digests": copy.deepcopy(source_digests or {}),
            "confirmation_text": confirmation_text or self._default_confirmation_text(normalized_lanes),
        }
        if extra_content:
            content.update(copy.deepcopy(extra_content))
        preview_id = uuid.uuid4().hex
        preview_digest = _digest(content)
        record = {
            **content,
            "preview_id": preview_id,
            "preview_digest": preview_digest,
            "created_at": _utc_now(),
        }
        _atomic_write_json(self.previews / f"{preview_id}.json", record)
        return self._public_preview(record)

    def _apply_verified_locked(
        self,
        *,
        preview: Mapping[str, Any],
        preview_id: str,
        preview_digest: str,
        idempotency_hash: str,
        expected_target_digest: Optional[str] = None,
        configure_request_digest: Optional[str] = None,
        automatic_installed_domains: Optional[List[str]] = None,
        deadline: Optional[float] = None,
    ) -> Dict[str, Any]:
        preview_lanes = list(preview["lanes"])
        api_private = preview.get("api_private")
        targeted_rpcs3 = (
            preview.get("api_contract") == API_PREVIEW_CONTRACT
            and isinstance(api_private, Mapping)
            and api_private.get("target_domain") == "rpcs3"
            and len(preview_lanes) == 1
            and preview_lanes[0].get("domain_id") == "rpcs3"
        )
        automatic_atomic = (
            preview.get("api_contract") == API_PREVIEW_CONTRACT
            and isinstance(api_private, Mapping)
            and api_private.get("roster_mode") in AUTOMATIC_ROSTER_MODES
            and api_private.get("atomic_batch") is True
        )
        preserve_slot_projection_preferences = (
            automatic_atomic
            and isinstance(api_private, Mapping)
            and api_private.get("roster_mode") == "slot_projection"
            and api_private.get("preserve_existing_preferences") is True
        )
        atomic_batch = targeted_rpcs3 or automatic_atomic
        receipt_id = uuid.uuid4().hex
        previous_latest_receipt_id = self._current_latest_receipt_id()
        preference_snapshot = gamepad_prefs.snapshot_gamepad_preference_locations(
            self.drive_root,
            user_profile_id=str(preview["user_profile_id"]),
        )
        lane_snapshots = self._capture_lane_snapshots(preview_lanes)
        if expected_target_digest and _digest(self._snapshot_target_manifest(lane_snapshots)) != expected_target_digest:
            raise SetupTransactionError(
                "target_drift",
                "An emulator target changed after preview. Nothing was changed.",
            )
        self._require_adapter_preflight(
            "setup_transaction_preflight_apply",
            preview_lanes,
            default_code="apply_preflight_failed",
            default_message="The emulator process state could not be verified before Apply.",
        )
        if deadline is not None and _monotonic() >= deadline:
            raise SetupTransactionError(
                "setup_timed_out",
                "Controller setup took too long. Nothing was changed.",
            )
        journal = {
            "schema": JOURNAL_SCHEMA,
            "operation": "apply",
            "stage": "prepared",
            "receipt_id": receipt_id,
            "preview_id": preview_id,
            "preview_digest": preview_digest,
            "idempotency_hash": idempotency_hash,
            "previous_latest_receipt_id": previous_latest_receipt_id,
            "preview": self._recovery_preview(preview),
            "preference_snapshot": preference_snapshot,
            "lane_snapshots": lane_snapshots,
            "lane_results": [],
            "preference_result": None,
            "created_at": _utc_now(),
        }
        if configure_request_digest is not None:
            journal["configure_request_digest"] = configure_request_digest
            journal["automatic_installed_domains"] = list(automatic_installed_domains or [])
        _atomic_write_json(self.snapshots / f"{receipt_id}.json", self._snapshot_archive(journal))
        self._write_journal(journal)

        if deadline is not None and _monotonic() >= deadline:
            journal["configure_reason_code"] = "setup_timed_out"
            if not self._restore_all(journal):
                return self._recovery_required(
                    journal,
                    "Timed-out controller setup recovery is incomplete.",
                )
            journal["preference_result"] = {
                "status": "rolled_back",
                "before_hash": self._preference_hash(preference_snapshot),
                "after_hash": self._preference_hash(preference_snapshot),
                "rollback_ready": True,
            }
            return self._commit_receipt(journal, status="rolled_back")

        try:
            before_preference_hash = self._preference_hash(preference_snapshot)
            if preserve_slot_projection_preferences:
                # Slot order is intentionally not a new physical pairing.  Do
                # not rewrite (or re-verify) an existing proof-backed pair.
                after_preference_hash = before_preference_hash
            else:
                self._write_preferences_v3(
                    str(preview["user_profile_id"]),
                    dict(preview["preference_document"]),
                )
                after_preference_snapshot = gamepad_prefs.snapshot_gamepad_preference_locations(
                    self.drive_root,
                    user_profile_id=str(preview["user_profile_id"]),
                )
                after_preference_hash = self._preference_hash(after_preference_snapshot)
            journal["preference_result"] = {
                "status": "unchanged" if before_preference_hash == after_preference_hash else "applied",
                "before_hash": before_preference_hash,
                "after_hash": after_preference_hash,
                "rollback_ready": True,
            }
            journal["stage"] = "preferences_applied"
            self._write_journal(journal)
        except Exception as exc:
            restored = (
                self._restore_all(journal)
                if automatic_atomic
                else self._restore_preferences(preference_snapshot)
            )
            if not restored:
                return self._recovery_required(journal, f"Preference recovery failed: {type(exc).__name__}")
            journal["preference_result"] = {
                "status": "rolled_back",
                "before_hash": self._preference_hash(preference_snapshot),
                "after_hash": self._preference_hash(preference_snapshot),
                "rollback_ready": True,
            }
            return self._commit_receipt(journal, status="rolled_back")

        contained_failure = False
        for lane, lane_snapshot in zip(preview_lanes, lane_snapshots):
            if deadline is not None and _monotonic() >= deadline:
                journal["configure_reason_code"] = "setup_timed_out"
                if not self._restore_all(journal):
                    return self._recovery_required(
                        journal,
                        "Timed-out controller setup recovery is incomplete.",
                    )
                journal["preference_result"] = {
                    "status": "rolled_back",
                    "before_hash": self._preference_hash(preference_snapshot),
                    "after_hash": self._preference_hash(preference_snapshot),
                    "rollback_ready": True,
                }
                return self._commit_receipt(journal, status="rolled_back")
            journal["stage"] = "applying_lane"
            journal["active_lane"] = lane["domain_id"]
            self._write_journal(journal)
            try:
                raw_result = self.adapter.setup_transaction_apply_lane(lane)
            except Exception as exc:  # the exact snapshot remains authoritative
                raw_result = {"status": "failed", "reason": type(exc).__name__}
            status = str((raw_result or {}).get("status") or "failed").strip().lower()
            if status not in {"applied", "unchanged", "failed_rolled_back"}:
                if not atomic_batch:
                    rollback = self._restore_lane(lane_snapshot)
                    if not rollback:
                        return self._recovery_required(
                            journal,
                            f"{lane['domain_id']} recovery is incomplete.",
                        )
                status = "failed_rolled_back"
            elif status == "failed_rolled_back" and not self._lane_matches_snapshot(lane_snapshot):
                if not atomic_batch:
                    return self._recovery_required(
                        journal,
                        f"{lane['domain_id']} reported rollback but exact verification failed.",
                    )
            elif status == "unchanged" and not self._lane_matches_snapshot(lane_snapshot):
                if not atomic_batch and not self._restore_lane(lane_snapshot):
                    return self._recovery_required(
                        journal,
                        f"{lane['domain_id']} changed files while reporting unchanged.",
                    )
                status = "failed_rolled_back"
            elif status == "applied" and self._lane_matches_snapshot(lane_snapshot):
                status = "unchanged"
            contained_failure = contained_failure or status == "failed_rolled_back"
            lane_result = self._receipt_lane(lane, lane_snapshot, status)
            journal["lane_results"].append(lane_result)
            journal["stage"] = "lane_completed"
            journal.pop("active_lane", None)
            self._write_journal(journal)
            if atomic_batch and status not in {"applied", "unchanged"}:
                if not self._restore_all(journal):
                    return self._recovery_required(
                        journal,
                        "Atomic controller setup recovery is incomplete.",
                    )
                journal["preference_result"] = {
                    "status": "rolled_back",
                    "before_hash": self._preference_hash(preference_snapshot),
                    "after_hash": self._preference_hash(preference_snapshot),
                    "rollback_ready": True,
                }
                return self._commit_receipt(journal, status="rolled_back")
            if deadline is not None and _monotonic() >= deadline:
                journal["configure_reason_code"] = "setup_timed_out"
                if not self._restore_all(journal):
                    return self._recovery_required(
                        journal,
                        "Timed-out controller setup recovery is incomplete.",
                    )
                journal["preference_result"] = {
                    "status": "rolled_back",
                    "before_hash": self._preference_hash(preference_snapshot),
                    "after_hash": self._preference_hash(preference_snapshot),
                    "rollback_ready": True,
                }
                return self._commit_receipt(journal, status="rolled_back")

        if contained_failure:
            # The primary door is all-or-nothing: a contained lane failure
            # must leave the cabinet exactly as it was, never a partial batch.
            if not self._restore_all(journal):
                return self._recovery_required(
                    journal,
                    "Contained-failure controller setup recovery is incomplete.",
                )
            journal["preference_result"] = {
                "status": "rolled_back",
                "before_hash": self._preference_hash(preference_snapshot),
                "after_hash": self._preference_hash(preference_snapshot),
                "rollback_ready": True,
            }
            return self._commit_receipt(journal, status="rolled_back")

        changed = journal["preference_result"]["status"] == "applied" or any(
            lane["status"] == "applied" for lane in journal["lane_results"]
        )
        final_status = "completed" if changed else "nothing_changed"
        return self._commit_receipt(journal, status=final_status)

    # ------------------------------------------------------------------
    # Setup API trust-boundary helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_api_players(players: Any) -> List[Dict[str, Any]]:
        if not isinstance(players, list) or len(players) not in {1, 2}:
            raise SetupTransactionError("invalid_players", "Setup requires P1 and permits one optional P2.")
        normalized: List[Dict[str, Any]] = []
        device_ids = set()
        for expected_player, raw in enumerate(players, start=1):
            if not isinstance(raw, Mapping) or set(raw) != _API_PLAYER_FIELDS:
                raise SetupTransactionError("invalid_players", "Each player draft has an invalid field set.")
            if type(raw.get("player")) is not int or raw.get("player") != expected_player:
                raise SetupTransactionError("invalid_players", "Players must be ordered as P1 or P1 then P2.")
            profile_id = raw.get("profile_id")
            device_id = raw.get("device_id")
            mappings = raw.get("mappings")
            calibration = raw.get("calibration")
            deadzone = raw.get("deadzone")
            if not isinstance(profile_id, str) or not profile_id.strip():
                raise SetupTransactionError("invalid_players", "Each player requires a controller profile.")
            if not isinstance(device_id, str) or not device_id.strip():
                raise SetupTransactionError("live_rebind_required", "Select a current local controller for each player.")
            if device_id.strip() in device_ids:
                raise SetupTransactionError("live_rebind_required", "P1 and P2 must use different live controllers.")
            if not isinstance(mappings, Mapping) or not isinstance(calibration, Mapping):
                raise SetupTransactionError("invalid_players", "Player mappings and calibration must be objects.")
            if isinstance(deadzone, bool) or not isinstance(deadzone, (int, float)) or not 0.0 <= float(deadzone) <= 0.5:
                raise SetupTransactionError("invalid_players", "Player deadzone must be between 0.0 and 0.5.")
            device_ids.add(device_id.strip())
            normalized.append(
                {
                    "player": expected_player,
                    "profile_id": profile_id.strip(),
                    "device_id": device_id.strip(),
                    "mappings": copy.deepcopy(dict(mappings)),
                    "deadzone": float(deadzone),
                    "calibration": copy.deepcopy(dict(calibration)),
                }
            )
        return normalized

    def _resolve_automatic_api_roster_result(
        self,
        user_profile_id: str,
    ) -> Tuple[List[Dict[str, Any]], str]:
        """Resolve the primary roster and retain its internal authority mode."""

        resolver = getattr(self.adapter, "resolve_automatic_live_device_roster", None)
        if not callable(resolver):
            raise SetupTransactionError(
                "controller_ownership_ambiguous",
                "The connected controllers could not be identified automatically.",
            )
        try:
            result = resolver(user_profile_id=user_profile_id)
        except SetupTransactionError as exc:
            if exc.code in {
                "controller_presence_proof_required",
                "live_binding_incomplete",
                "device_ownership_unproven",
                "automatic_roster_invalid",
                "identity_ambiguous",
            }:
                raise SetupTransactionError(
                    "controller_ownership_ambiguous",
                    "The connected controllers need a fresh ownership check.",
                ) from exc
            raise
        except Exception as exc:
            raise SetupTransactionError(
                "controller_ownership_ambiguous",
                "The connected controllers could not be identified automatically.",
            ) from exc
        roster = result.get("players") if isinstance(result, Mapping) else None
        if not isinstance(result, Mapping) or result.get("status") != "ready" or not isinstance(roster, list):
            blockers = result.get("blockers") if isinstance(result, Mapping) else None
            blocker = next(
                (row for row in (blockers or []) if isinstance(row, Mapping)),
                {},
            )
            allowed = {
                "controllers_missing",
                "one_controller_found",
                "controller_ownership_ambiguous",
                "golden_pair_unrecognized",
                "external_controllers_missing",
                "external_controller_count_ambiguous",
                "cabinet_topology_unverified",
                "controller_mapping_not_uniform",
                "live_binding_changed",
                "native_xinput_unavailable",
            }
            code = str(blocker.get("code") or "controller_ownership_ambiguous")
            if code not in allowed:
                code = "controller_ownership_ambiguous"
            raise SetupTransactionError(
                code,
                str(blocker.get("reason") or "The connected controllers are not ready yet."),
            )
        binding_mode = result.get("binding_mode")
        if binding_mode is None:
            binding_mode = "automatic_runtime"
        if binding_mode not in AUTOMATIC_ROSTER_MODES:
            raise SetupTransactionError(
                "controller_ownership_ambiguous",
                "The connected controller assignment is not an automatic roster.",
            )
        # Configure All identity is the controlled P1/P2 physical proof.
        # A slot-projected roster is a boot-time lookup, never an identity.
        if (
            binding_mode != "controlled_presence"
            or result.get("physical_identity_joined") is not True
        ):
            raise SetupTransactionError(
                "controller_ownership_ambiguous",
                "Pair both controllers in the Wizard, then press Configure All once they settle.",
            )
        if len(roster) != 2:
            code = "controllers_missing" if not roster else "one_controller_found"
            raise SetupTransactionError(code, "Two connected external controllers are required.")
        normalized: List[Dict[str, Any]] = []
        occupied_physical_ids: set[str] = set()
        occupied_slots: set[int] = set()
        for expected_player, row in enumerate(roster, start=1):
            device = row.get("live_device") if isinstance(row, Mapping) else None
            physical_id = device.get("physical_device_id") if isinstance(device, Mapping) else None
            if (
                not isinstance(device, Mapping)
                or row.get("player") != expected_player
                or device.get("connected") is not True
                or device.get("source") != "live_device_scan"
                or device.get("xinput") is not True
                or not isinstance(device.get("device_id"), str)
                or not str(device.get("device_id")).strip()
                or device.get("identity_contract") != "controller_identity.v1"
                or not isinstance(physical_id, str)
                or gamepad_prefs.CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_id)
                is None
                or physical_id in occupied_physical_ids
            ):
                raise SetupTransactionError(
                    "controller_ownership_ambiguous",
                    "The automatic controller assignment failed verification.",
                )
            occupied_physical_ids.add(physical_id)
            # Slot is a this-boot lookup after the physical match. It never
            # identifies the controller, but the native writers need one now.
            boot_slot = device.get("joystick_index")
            if type(boot_slot) is not int or boot_slot < 0 or boot_slot in occupied_slots:
                raise SetupTransactionError(
                    "controller_ownership_ambiguous",
                    "A this-boot controller slot is missing after physical match.",
                )
            occupied_slots.add(boot_slot)
            if binding_mode == "slot_projection":
                raise SetupTransactionError(
                    "controller_ownership_ambiguous",
                    "The projected controller roster made an unsupported identity claim.",
                )
            normalized.append(copy.deepcopy(dict(row)))
        if len({row["live_device"]["device_id"] for row in normalized}) != 2:
            raise SetupTransactionError(
                "controller_ownership_ambiguous",
                "The automatic controller assignment did not identify two distinct controllers.",
            )
        return normalized, str(binding_mode)

    def _resolve_automatic_api_roster(self, user_profile_id: str) -> List[Dict[str, Any]]:
        """Compatibility wrapper for legacy callers/tests that need only rows."""

        roster, _mode = self._resolve_automatic_api_roster_result(user_profile_id)
        return roster

    def _resolve_settled_automatic_api_roster_result(
        self,
        user_profile_id: str,
        *,
        deadline: float,
    ) -> Tuple[List[Dict[str, Any]], str]:
        """Wait briefly for two consecutive identical controller scans before setup."""

        settle_deadline = min(
            deadline,
            _monotonic() + AUTOMATIC_ROSTER_SETTLE_SECONDS,
        )
        previous_fingerprint: Optional[str] = None
        last_transient: Optional[SetupTransactionError] = None
        while True:
            try:
                roster, roster_mode = self._resolve_automatic_api_roster_result(
                    user_profile_id
                )
            except SetupTransactionError as exc:
                if exc.code not in _AUTOMATIC_ROSTER_TRANSIENT_CODES:
                    raise
                previous_fingerprint = None
                last_transient = exc
            else:
                fingerprint = _digest(
                    {
                        "schema": "console_wizard_automatic_roster_settle.v1",
                        "roster_mode": roster_mode,
                        "players": roster,
                    }
                )
                if fingerprint == previous_fingerprint:
                    return roster, roster_mode
                previous_fingerprint = fingerprint
                last_transient = None

            now = _monotonic()
            if now >= settle_deadline:
                if last_transient is not None:
                    raise last_transient
                raise SetupTransactionError(
                    "controller_roster_still_settling",
                    "The connected controllers are still settling. Nothing was changed.",
                )
            time.sleep(min(AUTOMATIC_ROSTER_SETTLE_POLL_SECONDS, settle_deadline - now))

    def _build_automatic_api_players(
        self,
        user_profile_id: str,
        resolved_roster: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        builder = getattr(self.adapter, "build_automatic_setup_players", None)
        if not callable(builder):
            raise SetupTransactionError(
                "golden_pair_unrecognized",
                "The connected controller pair does not have a reviewed automatic setup profile.",
            )
        try:
            raw = builder(
                resolved_roster=copy.deepcopy(resolved_roster),
                user_profile_id=user_profile_id,
            )
        except SetupTransactionError:
            raise
        except Exception as exc:
            raise SetupTransactionError(
                "golden_pair_unrecognized",
                "The connected controller pair does not have a reviewed automatic setup profile.",
            ) from exc
        players = raw.get("players") if isinstance(raw, Mapping) else raw
        draft = self._normalize_api_players(players)
        roster_ids = {
            row.get("player"): (row.get("live_device") or {}).get("device_id")
            for row in resolved_roster
            if isinstance(row, Mapping) and isinstance(row.get("live_device"), Mapping)
        }
        if any(roster_ids.get(player["player"]) != player["device_id"] for player in draft):
            raise SetupTransactionError(
                "live_binding_changed",
                "The automatic controller setup no longer matches the live controller roster.",
            )
        return draft

    def _resolve_local_cabinet_id(self) -> str:
        identity = load_cabinet_identity(
            self.drive_root,
            env={"AA_IDENTITY_LOCAL_ONLY": "1"},
        ).device_id
        if is_placeholder_device_id(identity):
            raise SetupTransactionError(
                "cabinet_identity_unprovisioned",
                "This cabinet must establish its local identity before controller setup.",
            )
        return str(identity).strip().lower()

    def _resolve_api_roster(
        self,
        user_profile_id: str,
        players: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        try:
            result = self.adapter.resolve_live_device_roster(
                [
                    {"player": player["player"], "device_id": player["device_id"]}
                    for player in players
                ],
                user_profile_id=user_profile_id,
            )
        except Exception as exc:
            raise SetupTransactionError(
                "live_rebind_required",
                "The current controller roster could not be verified.",
            ) from exc
        roster = result.get("players") if isinstance(result, Mapping) else None
        if not isinstance(result, Mapping) or result.get("status") != "ready" or not isinstance(roster, list):
            raise SetupTransactionError(
                "live_rebind_required",
                "The selected controllers are no longer verified. Refresh and review again.",
            )
        if len(roster) != len(players):
            raise SetupTransactionError("live_rebind_required", "The live controller roster is incomplete.")
        normalized: List[Dict[str, Any]] = []
        for draft, row in zip(players, roster):
            device = row.get("live_device") if isinstance(row, Mapping) else None
            if (
                not isinstance(device, Mapping)
                or row.get("player") != draft["player"]
                or device.get("device_id") != draft["device_id"]
                or device.get("connected") is not True
                or device.get("source") != "live_device_scan"
            ):
                raise SetupTransactionError("live_rebind_required", "The live controller roster failed verification.")
            normalized.append(copy.deepcopy(dict(row)))
        return normalized

    def _has_persisted_physical_pair(self, *, user_profile_id: str) -> bool:
        """Inspect both persisted locations for a complete P1/P2 identity pair."""

        try:
            snapshot = gamepad_prefs.snapshot_gamepad_preference_locations(
                self.drive_root,
                user_profile_id=user_profile_id,
            )
        except Exception:
            return False
        locations = snapshot.get("locations") if isinstance(snapshot, Mapping) else None
        if not isinstance(locations, Mapping):
            return False
        for label in ("global", "user_tendency"):
            record = locations.get(label)
            if not isinstance(record, Mapping) or record.get("exists") is not True:
                continue
            encoded = record.get("content_b64")
            expected_digest = record.get("sha256")
            if not isinstance(encoded, str) or not isinstance(expected_digest, str):
                continue
            try:
                content = base64.b64decode(encoded, validate=True)
                if _sha256(content) != expected_digest:
                    continue
                raw_document = json.loads(content.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
                continue
            if label == "user_tendency":
                panels = raw_document.get("panels") if isinstance(raw_document, Mapping) else None
                panel = (
                    panels.get(gamepad_prefs.CONSOLE_WIZARD_PANEL)
                    if isinstance(panels, Mapping)
                    else None
                )
                raw_document = (
                    panel.get("gamepad_preferences") if isinstance(panel, Mapping) else None
                )
            if not isinstance(raw_document, Mapping):
                continue
            try:
                document = gamepad_prefs.validate_gamepad_preferences_v3(
                    dict(raw_document)
                )
            except (TypeError, ValueError):
                continue
            players = document.get("players")
            if not isinstance(players, list) or len(players) != 2:
                continue
            identities: List[str] = []
            for expected_player, row in enumerate(players, start=1):
                binding = row.get("device_binding") if isinstance(row, Mapping) else None
                physical_id = binding.get("physical_device_id") if isinstance(binding, Mapping) else None
                if (
                    not isinstance(row, Mapping)
                    or row.get("player") != expected_player
                    or not isinstance(physical_id, str)
                    or gamepad_prefs.CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_id)
                    is None
                ):
                    identities = []
                    break
                identities.append(physical_id)
            if len(identities) == 2 and identities[0] != identities[1]:
                return True
        return False

    def _build_api_preferences(
        self,
        *,
        cabinet_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        saved_at: str,
        user_profile_id: Optional[str] = None,
        roster_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        roster = {
            row.get("player"): row.get("live_device")
            for row in resolved_roster
            if isinstance(row, Mapping) and isinstance(row.get("live_device"), Mapping)
        }
        preference_players: List[Dict[str, Any]] = []
        for player in players:
            live = roster.get(player["player"])
            if not isinstance(live, Mapping):
                raise SetupTransactionError("live_rebind_required", "The live controller roster is incomplete.")
            live_device = {
                key: live.get(key)
                for key in ("device_id", "interface", "xinput", "name", "product")
                if key in live
            }
            physical_id = live.get("physical_device_id")
            if (
                not isinstance(physical_id, str)
                or gamepad_prefs.CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_id)
                is None
            ):
                raise SetupTransactionError(
                    "controller_ownership_ambiguous",
                    "The controlled P1/P2 proof is incomplete.",
                )
            live_device["physical_device_id"] = physical_id
            preference_players.append(
                {
                    "player": player["player"],
                    "profile_id": player["profile_id"],
                    "mappings": copy.deepcopy(player["mappings"]),
                    "deadzone": player["deadzone"],
                    "calibration": copy.deepcopy(player["calibration"]),
                    "live_device": live_device,
                }
            )
        try:
            return gamepad_prefs.build_gamepad_preferences_v3(
                cabinet_id=cabinet_id,
                players=preference_players,
                saved_at=saved_at,
            )
        except ValueError as exc:
            raise SetupTransactionError("invalid_players", "The controller preference draft is invalid.") from exc

    @staticmethod
    def _normalize_api_target_domain(value: Any) -> Optional[str]:
        if value is None:
            return None
        if value != "rpcs3":
            raise SetupTransactionError(
                "invalid_request",
                "target_domain must be rpcs3 when a targeted setup is requested.",
            )
        return value

    @staticmethod
    def _expected_api_domains(target_domain: Optional[str] = None) -> List[str]:
        if target_domain == "rpcs3":
            return ["rpcs3"]
        if target_domain is not None:
            raise SetupTransactionError(
                "invalid_request",
                "target_domain must be rpcs3 when a targeted setup is requested.",
            )
        return [
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"],
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["single_player"],
        ]

    def _certified_api_inventory(
        self,
        target_domain: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        reader = getattr(self.adapter, "get_golden_reference_wizard_capabilities", None)
        if not callable(reader):
            raise SetupTransactionError(
                "native_certification_pending",
                "Native controller certification is not complete for the locked Wizard inventory.",
            )
        try:
            raw = reader()
        except Exception as exc:
            raise SetupTransactionError(
                "native_certification_pending",
                "The locked Wizard inventory could not be verified.",
            ) from exc
        if not isinstance(raw, list):
            raise SetupTransactionError("native_certification_pending", "The locked Wizard inventory is incomplete.")
        by_domain = {
            str(row.get("domain_id") or "").strip().lower(): row
            for row in raw
            if isinstance(row, Mapping)
        }
        expected = self._expected_api_domains(target_domain)
        if target_domain is None:
            inventory_valid = len(raw) == len(expected) and set(by_domain) == set(expected)
        else:
            targeted_rows = [
                row
                for row in raw
                if isinstance(row, Mapping)
                and str(row.get("domain_id") or "").strip().lower() in expected
            ]
            inventory_valid = len(targeted_rows) == len(expected) and all(
                domain_id in by_domain for domain_id in expected
            )
        if not inventory_valid:
            raise SetupTransactionError("native_certification_pending", "The locked Wizard inventory is incomplete.")
        normalized: List[Dict[str, Any]] = []
        multiplayer = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        for domain_id in expected:
            row = by_domain[domain_id]
            required = [1, 2] if domain_id in multiplayer else [1]
            contract = "p1_p2" if domain_id in multiplayer else "p1_only_inherent"
            targeted_rpcs3_pending = (
                target_domain == "rpcs3"
                and domain_id == "rpcs3"
                and row.get("certified_external_gamepad_players") == []
                and row.get("certification_status") == "pending_native_proof"
            )
            targeted_rpcs3_canonical = (
                target_domain == "rpcs3"
                and domain_id == "rpcs3"
                and row.get("certified_external_gamepad_players") == required
            )
            if (
                row.get("certification_inventory") != GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION
                or row.get("ownership_lane") != "wizard_console"
                or row.get("installed") is not True
                or row.get("player_contract") != contract
                or row.get("required_external_gamepad_players") != required
                or (
                    target_domain == "rpcs3"
                    and not (targeted_rpcs3_pending or targeted_rpcs3_canonical)
                )
                or (
                    target_domain is None
                    and row.get("certified_external_gamepad_players") != required
                )
                or row.get("binding_mode") != "server_resolved_live"
                or row.get("requires_live_rebind") is not True
                or row.get("clone_safe") is not True
            ):
                raise SetupTransactionError(
                    "native_certification_pending",
                    "Native controller certification is not complete for the locked Wizard inventory.",
                )
            capability = {
                "domain_id": domain_id,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": True,
                "player_contract": contract,
                "required_external_gamepad_players": required,
                "certified_external_gamepad_players": required,
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
            if target_domain == "rpcs3":
                capability["certification_status"] = "targeted_transaction_certified"
            normalized.append(capability)
        return normalized

    def _automatic_api_inventory(self) -> List[Dict[str, Any]]:
        """Prove the full locked inventory while certifying only installed lanes."""

        reader = getattr(self.adapter, "get_golden_reference_wizard_capabilities", None)
        if not callable(reader):
            raise SetupTransactionError(
                "native_certification_pending",
                "Native controller certification is not complete for the locked Wizard inventory.",
            )
        try:
            raw = reader()
        except Exception as exc:
            raise SetupTransactionError(
                "native_certification_pending",
                "The locked Wizard inventory could not be verified.",
            ) from exc
        expected = self._expected_api_domains()
        if not isinstance(raw, list):
            raise SetupTransactionError(
                "native_certification_pending",
                "The locked Wizard inventory is incomplete.",
            )
        by_domain = {
            str(row.get("domain_id") or "").strip().lower(): row
            for row in raw
            if isinstance(row, Mapping)
        }
        if len(raw) != len(expected) or set(by_domain) != set(expected):
            raise SetupTransactionError(
                "native_certification_pending",
                "The locked Wizard inventory is incomplete.",
            )
        multiplayer = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        normalized: List[Dict[str, Any]] = []
        for domain_id in expected:
            row = by_domain[domain_id]
            required = [1, 2] if domain_id in multiplayer else [1]
            contract = "p1_p2" if domain_id in multiplayer else "p1_only_inherent"
            installed = row.get("installed")
            certified = row.get("certified_external_gamepad_players")
            # Redream/Yuzu may still appear in the locked discovery inventory.
            # They are not certified apply lanes; an installed leftover must
            # not block Configure All and must not be compiled.
            if installed is True and domain_id not in AUTOMATIC_STRICT_CERTIFIED_DOMAINS:
                installed = False
            if (
                type(installed) is not bool
                or row.get("certification_inventory")
                != GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION
                or row.get("ownership_lane") != "wizard_console"
                or row.get("player_contract") != contract
                or row.get("required_external_gamepad_players") != required
                or certified not in ([], required)
                or row.get("binding_mode") != "server_resolved_live"
                or row.get("requires_live_rebind") is not True
                or row.get("clone_safe") is not True
            ):
                raise SetupTransactionError(
                    "native_certification_pending",
                    "Native controller certification is not complete for the installed emulator targets.",
                )
            capability = {
                "domain_id": domain_id,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": installed,
                "player_contract": contract,
                "required_external_gamepad_players": required,
                "certified_external_gamepad_players": required if installed else [],
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
            if isinstance(row.get("certification_status"), str):
                capability["certification_status"] = row["certification_status"]
            normalized.append(capability)
        return normalized

    def _compile_api_lanes(
        self,
        *,
        cabinet_id: str,
        user_profile_id: str,
        players: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
        capabilities: List[Dict[str, Any]],
        pending_code: str,
        target_domain: Optional[str] = None,
        roster_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        compiler = getattr(self.adapter, "setup_transaction_compile_api_lanes", None)
        if not callable(compiler):
            raise SetupTransactionError(
                pending_code,
                "Native controller certification is not complete for the locked Wizard inventory.",
            )
        try:
            compiler_kwargs = {
                "cabinet_id": cabinet_id,
                "user_profile_id": user_profile_id,
                "players": copy.deepcopy(players),
                "resolved_roster": copy.deepcopy(resolved_roster),
                "preference_document": copy.deepcopy(preference_document),
                "capabilities": copy.deepcopy(capabilities),
                "inventory_version": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
            }
            if target_domain is not None:
                compiler_kwargs["target_domain"] = target_domain
            if roster_mode is not None:
                compiler_kwargs["roster_mode"] = roster_mode
            compiled = compiler(
                **compiler_kwargs,
            )
        except Exception as exc:
            raise SetupTransactionError(
                pending_code,
                "The locked native controller plans could not be compiled.",
            ) from exc
        if not isinstance(compiled, Mapping) or compiled.get("status") != "ready":
            if roster_mode in AUTOMATIC_ROSTER_MODES and isinstance(compiled, Mapping):
                blocker = next(
                    (
                        row
                        for row in (compiled.get("blockers") or [])
                        if isinstance(row, Mapping)
                        and str(row.get("code") or "").endswith("_process_running")
                    ),
                    None,
                )
                if blocker is not None:
                    raise SetupTransactionError(
                        str(blocker["code"]),
                        str(blocker.get("reason") or "An emulator is running."),
                    )
            raise SetupTransactionError(
                pending_code,
                "Native controller certification is not complete for the locked Wizard inventory.",
            )
        return copy.deepcopy(dict(compiled))

    def _validate_api_lanes(
        self,
        lanes: List[Dict[str, Any]],
        capabilities: List[Dict[str, Any]],
        players: List[Dict[str, Any]],
        *,
        target_domain: Optional[str] = None,
        expected_domains: Optional[List[str]] = None,
    ) -> None:
        domains = expected_domains or self._expected_api_domains(target_domain)
        if [lane.get("domain_id") for lane in lanes] != domains:
            raise SetupTransactionError("native_certification_pending", "The native lane plan is incomplete.")
        selected_players = [player["player"] for player in players]
        capability_by_domain = {row["domain_id"]: row for row in capabilities}
        for lane in lanes:
            capability = capability_by_domain[lane["domain_id"]]
            certified = capability["certified_external_gamepad_players"]
            planned = [player for player in selected_players if player in certified]
            if (
                lane.get("requested_players") != selected_players
                or lane.get("certified_players") != certified
                or lane.get("planned_players") != planned
                or lane.get("players") != planned
            ):
                raise SetupTransactionError("native_certification_pending", "A native lane has an invalid player plan.")

    @staticmethod
    def _normalize_source_digests(value: Any) -> Dict[str, str]:
        if not isinstance(value, Mapping) or not value:
            raise SetupTransactionError("native_certification_pending", "The native lane plan has no source proof.")
        normalized: Dict[str, str] = {}
        for key, digest in sorted(value.items(), key=lambda item: str(item[0])):
            if not isinstance(key, str) or not key.strip() or not isinstance(digest, str):
                raise SetupTransactionError("native_certification_pending", "A native source proof is invalid.")
            candidate = digest.strip().lower()
            if not re.fullmatch(r"[a-f0-9]{64}", candidate):
                raise SetupTransactionError("native_certification_pending", "A native source proof is invalid.")
            normalized[key.strip()] = candidate
        return normalized

    def _target_manifest(self, lanes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        manifest: List[Dict[str, Any]] = []
        claimed = set()
        for lane in lanes:
            entry = lane.get("adapter_entry") or {}
            raw_targets = entry.get("managed_files")
            if raw_targets is None:
                raw_targets = [entry.get("target_file")] if entry.get("target_file") else []
            if not isinstance(raw_targets, list) or not raw_targets:
                raise SetupTransactionError("native_certification_pending", "A native lane has no managed target.")
            files = []
            for raw_path in raw_targets:
                candidate = Path(str(raw_path or ""))
                relative = self._relative_path(candidate) if candidate.is_absolute() else self._safe_relative(str(raw_path or "")).as_posix()
                if relative in claimed:
                    raise SetupTransactionError("native_certification_pending", "Native lanes cannot share a managed target.")
                claimed.add(relative)
                state = self._file_state(self.drive_root / relative)
                files.append({"relative_path": relative, **state})
            manifest.append({"domain_id": lane["domain_id"], "files": sorted(files, key=lambda row: row["relative_path"])})
        return manifest

    @staticmethod
    def _snapshot_target_manifest(snapshots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [
            {
                "domain_id": snapshot.get("domain_id"),
                "files": [
                    {
                        "relative_path": record.get("relative_path"),
                        "exists": record.get("exists"),
                        "sha256": record.get("sha256"),
                    }
                    for record in snapshot.get("files") or []
                ],
            }
            for snapshot in snapshots
        ]

    @staticmethod
    def _api_proof(
        *,
        cabinet_id: str,
        capabilities: List[Dict[str, Any]],
        resolved_roster: List[Dict[str, Any]],
        preference_document: Dict[str, Any],
        lanes: List[Dict[str, Any]],
        source_digests: Dict[str, str],
        target_manifest: List[Dict[str, Any]],
    ) -> Dict[str, str]:
        return {
            "cabinet": _digest({"cabinet_id": cabinet_id}),
            "inventory": _digest(capabilities),
            "roster": _digest(resolved_roster),
            "preference": _digest(preference_document),
            "compiler": _digest(lanes),
            "sources": _digest(source_digests),
            "targets": _digest(target_manifest),
        }

    def _revalidate_api_preview(self, preview: Mapping[str, Any], private: Mapping[str, Any]) -> None:
        stored_proof = private.get("proof")
        if not isinstance(stored_proof, Mapping) or set(stored_proof) != {
            "cabinet",
            "inventory",
            "roster",
            "preference",
            "compiler",
            "sources",
            "targets",
        }:
            raise SetupTransactionError("stale_preview", "The setup preview proof is invalid.")
        roster_mode = private.get("roster_mode")
        if roster_mode not in (None, *AUTOMATIC_ROSTER_MODES):
            raise SetupTransactionError("stale_preview", "The setup preview roster mode is invalid.")
        automatic = roster_mode in AUTOMATIC_ROSTER_MODES
        preserve_existing_preferences = private.get("preserve_existing_preferences")
        if automatic and type(preserve_existing_preferences) is not bool:
            raise SetupTransactionError(
                "stale_preview",
                "The setup preview preference-preservation proof is invalid.",
            )
        target = self._normalize_api_target_domain(private.get("target_domain"))
        saved_at = private.get("saved_at")
        if not isinstance(saved_at, str) or not saved_at:
            raise SetupTransactionError("stale_preview", "The setup preview timestamp is invalid.")
        cabinet_id = self._resolve_local_cabinet_id()
        if _digest({"cabinet_id": cabinet_id}) != stored_proof.get("cabinet"):
            raise SetupTransactionError("cabinet_changed", "The cabinet identity changed after preview.")
        profile = str(preview.get("user_profile_id") or "")
        if automatic:
            roster, current_roster_mode = self._resolve_automatic_api_roster_result(profile)
            if current_roster_mode != roster_mode:
                raise SetupTransactionError(
                    "controller_ownership_ambiguous",
                    "The controlled controller identity changed during setup.",
                )
            if (
                bool(preserve_existing_preferences)
                != (
                    roster_mode == "slot_projection"
                    and self._has_persisted_physical_pair(user_profile_id=profile)
                )
            ):
                raise SetupTransactionError(
                    "source_drift",
                    "Saved controller identity changed during setup.",
                )
            draft = self._build_automatic_api_players(profile, roster)
            capabilities = self._automatic_api_inventory()
            installed_domains = [
                row["domain_id"] for row in capabilities if row.get("installed") is True
            ]
            if not installed_domains:
                raise SetupTransactionError(
                    "no_installed_targets",
                    "No supported emulator targets are installed on this arcade.",
                )
            if installed_domains != private.get("installed_domains"):
                raise SetupTransactionError(
                    "inventory_changed",
                    "The installed emulator targets changed during controller setup.",
                )
        else:
            draft = self._normalize_api_players(private.get("players"))
            roster = self._resolve_api_roster(profile, draft)
            capabilities = self._certified_api_inventory(target)
            installed_domains = None
        if _digest(capabilities) != stored_proof.get("inventory"):
            raise SetupTransactionError("inventory_changed", "The locked Wizard inventory changed after preview.")
        if _digest(roster) != stored_proof.get("roster"):
            raise SetupTransactionError("live_binding_changed", "A selected controller changed after preview.")
        preference_document = self._build_api_preferences(
            cabinet_id=cabinet_id,
            players=draft,
            resolved_roster=roster,
            saved_at=saved_at,
            user_profile_id=profile if automatic else None,
            roster_mode=roster_mode if automatic else None,
        )
        if _digest(preference_document) != stored_proof.get("preference"):
            raise SetupTransactionError("source_drift", "The controller preference draft changed after preview.")
        compiled = self._compile_api_lanes(
            cabinet_id=cabinet_id,
            user_profile_id=str(preview.get("user_profile_id") or ""),
            players=draft,
            resolved_roster=roster,
            preference_document=preference_document,
            capabilities=capabilities,
            pending_code=(
                "native_certification_pending" if automatic else "compiler_changed"
            ),
            target_domain=target,
            roster_mode=roster_mode if automatic else None,
        )
        lanes = self._normalize_lanes(compiled["lanes"])
        try:
            self._validate_api_lanes(
                lanes,
                capabilities,
                draft,
                target_domain=target,
                expected_domains=installed_domains,
            )
            source_digests = self._normalize_source_digests(compiled.get("source_digests"))
        except SetupTransactionError as exc:
            raise SetupTransactionError("compiler_changed", "The native lane compiler changed after preview.") from exc
        target_manifest = self._target_manifest(lanes)
        current_proof = self._api_proof(
            cabinet_id=cabinet_id,
            capabilities=capabilities,
            resolved_roster=roster,
            preference_document=preference_document,
            lanes=lanes,
            source_digests=source_digests,
            target_manifest=target_manifest,
        )
        if (
            current_proof["sources"] != stored_proof.get("sources")
            or source_digests != preview.get("source_digests")
        ):
            raise SetupTransactionError("source_drift", "A native configuration source changed after preview.")
        if current_proof["compiler"] != stored_proof.get("compiler"):
            raise SetupTransactionError("compiler_changed", "The native lane compiler changed after preview.")
        if current_proof["targets"] != stored_proof.get("targets"):
            raise SetupTransactionError("target_drift", "An emulator target changed after preview.")

    def _read_preview(self, preview_id: str) -> Dict[str, Any]:
        path = self.previews / f"{preview_id}.json"
        if not path.exists():
            raise SetupTransactionError("preview_not_found", "The setup preview was not found.")
        return self._read_state_json(path)

    def _read_receipt(self, receipt_id: str) -> Dict[str, Any]:
        path = self.receipts / f"{receipt_id}.json"
        if not path.exists():
            raise SetupTransactionError("receipt_not_found", "The setup receipt was not found.")
        return self._read_state_json(path)

    @staticmethod
    def _preview_content(preview: Mapping[str, Any], *, api: bool) -> Dict[str, Any]:
        keys = [
            "schema",
            "inventory_version",
            "cabinet_id",
            "user_profile_id",
            "players",
            "resolved_roster",
            "preference_document",
            "lanes",
            "source_digests",
            "confirmation_text",
        ]
        if api:
            keys.extend(("api_contract", "api_private"))
        try:
            return {key: copy.deepcopy(preview[key]) for key in keys}
        except KeyError as exc:
            raise SetupTransactionError("stale_preview", "The stored setup preview is incomplete.") from exc

    # ------------------------------------------------------------------
    # Durable state helpers
    # ------------------------------------------------------------------
    @contextmanager
    def _exclusive(self, *, deadline: Optional[float] = None):
        """Serialize all state decisions across threads and backend processes."""

        lock_deadline = _monotonic() + 30.0
        if deadline is not None:
            lock_deadline = min(lock_deadline, deadline)
        remaining = lock_deadline - _monotonic()
        if remaining <= 0 or not self._lock.acquire(timeout=remaining):
            raise SetupTransactionError(
                "transaction_busy",
                "Another Controller Wizard transaction is still active.",
            )
        try:
            self._ensure_state_paths()
            with self.lock_path.open("a+b") as handle:
                if self.lock_path.stat().st_size == 0:
                    handle.write(b"\0")
                    handle.flush()
                handle.seek(0)
                while True:
                    try:
                        if os.name == "nt":
                            import msvcrt

                            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        else:  # pragma: no cover - cabinet runtime is Windows
                            import fcntl

                            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError as exc:
                        now = _monotonic()
                        if now >= lock_deadline:
                            raise SetupTransactionError(
                                "transaction_busy",
                                "Another Controller Wizard transaction is still active.",
                            ) from exc
                        time.sleep(min(0.05, lock_deadline - now))
                try:
                    yield
                finally:
                    handle.seek(0)
                    if os.name == "nt":
                        import msvcrt

                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:  # pragma: no cover - cabinet runtime is Windows
                        import fcntl

                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._lock.release()

    def _assert_unlocked(self) -> None:
        if self.journal_path.exists():
            raise SetupTransactionError(
                "recovery_required",
                "Recovery required. Do not apply another controller setup.",
            )

    def _ensure_state_paths(self) -> None:
        expected_root = self.drive_root / STATE_RELATIVE
        if expected_root.resolve(strict=False) != expected_root:
            raise SetupTransactionError(
                "invalid_state_path",
                "Controller Wizard transaction state cannot use links or aliases.",
            )
        expected_root.mkdir(parents=True, exist_ok=True)
        for directory in (
            self.previews,
            self.receipts,
            self.snapshots,
            self.idempotency,
            self.consumed,
        ):
            if os.path.lexists(directory) and (not directory.is_dir() or directory.resolve() != directory):
                raise SetupTransactionError(
                    "invalid_state_path",
                    "Controller Wizard transaction storage cannot use links or aliases.",
                )
            directory.mkdir(parents=True, exist_ok=True)
            if directory.resolve() != directory:
                raise SetupTransactionError(
                    "invalid_state_path",
                    "Controller Wizard transaction storage cannot use links or aliases.",
                )
        for state_file in (self.lock_path, self.journal_path, self.latest_path):
            if os.path.lexists(state_file) and state_file.resolve(strict=False) != state_file:
                raise SetupTransactionError(
                    "invalid_state_path",
                    "Controller Wizard transaction files cannot use links or aliases.",
                )

    def _read_state_json(self, path: Path) -> Dict[str, Any]:
        resolved = path.resolve(strict=False)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise SetupTransactionError("invalid_state_path", "Transaction state escapes its root.") from exc
        if resolved != path:
            raise SetupTransactionError(
                "invalid_state_path",
                "Controller Wizard transaction files cannot use links or aliases.",
            )
        return _read_json(path)

    def _write_journal(self, journal: Mapping[str, Any]) -> None:
        _atomic_write_json(self.journal_path, journal)

    def _commit_receipt(self, journal: Dict[str, Any], *, status: str) -> Dict[str, Any]:
        receipt = self._receipt_from_journal(journal, status=status)
        receipt_id = str(journal["receipt_id"])
        journal["stage"] = "committing"
        self._write_journal(journal)
        _atomic_write_json(self.receipts / f"{receipt_id}.json", receipt)
        self._write_idempotency(journal, receipt_id)
        self._write_consumed_preview(journal, receipt_id)
        if receipt["undo"]["eligible"]:
            _atomic_write_json(self.latest_path, {"receipt_id": receipt_id})
        journal["stage"] = "committed"
        self._write_journal(journal)
        self.journal_path.unlink(missing_ok=True)
        return receipt

    def _recovery_required(self, journal: Dict[str, Any], reason: str) -> Dict[str, Any]:
        journal["stage"] = "recovery_required"
        journal["recovery_reason"] = reason
        self._write_journal(journal)
        receipt = self._receipt_from_journal(journal, status="recovery_required")
        _atomic_write_json(self.receipts / f"{journal['receipt_id']}.json", receipt)
        self._write_idempotency(journal, str(journal["receipt_id"]))
        return receipt

    def _finalize_committed(self, journal: Mapping[str, Any], receipt: Mapping[str, Any]) -> None:
        self._write_idempotency(journal, str(receipt["receipt_id"]))
        self._write_consumed_preview(journal, str(receipt["receipt_id"]))
        if receipt.get("undo", {}).get("eligible") is True:
            _atomic_write_json(self.latest_path, {"receipt_id": receipt["receipt_id"]})
        self.journal_path.unlink(missing_ok=True)

    def _write_idempotency(self, journal: Mapping[str, Any], receipt_id: str) -> None:
        key_hash = str(journal.get("idempotency_hash") or "")
        if not key_hash:
            return
        record = {
            "preview_digest": journal.get("preview_digest"),
            "receipt_id": receipt_id,
        }
        if journal.get("configure_request_digest") is not None:
            record["configure_request_digest"] = journal.get("configure_request_digest")
            record["installed_domains"] = list(journal.get("automatic_installed_domains") or [])
            if journal.get("configure_reason_code") is not None:
                record["configure_reason_code"] = journal.get("configure_reason_code")
        _atomic_write_json(
            self.idempotency / f"{key_hash}.json",
            record,
        )

    def _write_consumed_preview(self, journal: Mapping[str, Any], receipt_id: str) -> None:
        preview_id = str(journal.get("preview_id") or "")
        if not preview_id:
            preview_id = str((journal.get("preview") or {}).get("preview_id") or "")
        if not re.fullmatch(r"[a-f0-9]{32}", preview_id):
            return
        _atomic_write_json(
            self.consumed / f"{preview_id}.json",
            {
                "preview_digest": journal.get("preview_digest"),
                "receipt_id": receipt_id,
            },
        )

    def _consumed_preview_receipt(
        self,
        preview_id: str,
        preview_digest: str,
        idempotency_hash: str,
    ) -> Optional[Dict[str, Any]]:
        path = self.consumed / f"{preview_id}.json"
        if not path.exists():
            return None
        record = self._read_state_json(path)
        if record.get("preview_digest") != preview_digest:
            raise SetupTransactionError("stale_preview", "The setup preview failed consumption verification.")
        receipt_id = self._opaque_id(str(record.get("receipt_id") or ""), "receipt_id")
        receipt = self._read_state_json(self.receipts / f"{receipt_id}.json")
        _atomic_write_json(
            self.idempotency / f"{idempotency_hash}.json",
            {"preview_digest": preview_digest, "receipt_id": receipt_id},
        )
        return receipt

    def _idempotent_receipt(self, key_hash: str, preview_digest: str) -> Optional[Dict[str, Any]]:
        path = self.idempotency / f"{key_hash}.json"
        if not path.exists():
            return None
        record = self._read_state_json(path)
        if record.get("preview_digest") != preview_digest:
            raise SetupTransactionError(
                "idempotency_conflict",
                "This idempotency key was already used for another setup preview.",
            )
        return self._read_state_json(
            self.receipts / f"{self._opaque_id(str(record.get('receipt_id') or ''), 'receipt_id')}.json"
        )

    def _idempotent_configure_result(
        self,
        key_hash: str,
        request_digest: str,
    ) -> Optional[Dict[str, Any]]:
        path = self.idempotency / f"{key_hash}.json"
        if not path.exists():
            return None
        record = self._read_state_json(path)
        if record.get("configure_request_digest") != request_digest:
            raise SetupTransactionError(
                "idempotency_conflict",
                "This idempotency key was already used for another controller setup request.",
            )
        stored = record.get("configure_result")
        if isinstance(stored, Mapping):
            result = copy.deepcopy(dict(stored))
            if result.get("schema") != CONFIGURE_ALL_RESULT_SCHEMA:
                raise SetupTransactionError(
                    "invalid_state",
                    "The stored controller setup result is invalid.",
                )
            return result
        receipt_id = self._opaque_id(str(record.get("receipt_id") or ""), "receipt_id")
        receipt = self._read_state_json(self.receipts / f"{receipt_id}.json")
        return self._configure_result_from_receipt(
            receipt,
            installed_domains=list(record.get("installed_domains") or []),
            reason_code=str(record.get("configure_reason_code") or "") or None,
        )

    def _persist_configure_result(
        self,
        key_hash: str,
        request_digest: str,
        result: Mapping[str, Any],
    ) -> None:
        path = self.idempotency / f"{key_hash}.json"
        record = self._read_state_json(path)
        if record.get("configure_request_digest") != request_digest:
            raise SetupTransactionError(
                "invalid_state",
                "The controller setup idempotency proof changed during Apply.",
            )
        record["configure_result"] = copy.deepcopy(dict(result))
        _atomic_write_json(path, record)

    @staticmethod
    def _configure_result_from_receipt(
        receipt: Mapping[str, Any],
        *,
        installed_domains: List[str],
        reason_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        lanes = [row for row in (receipt.get("lanes") or []) if isinstance(row, Mapping)]
        configured = [
            str(row.get("domain_id")) for row in lanes if row.get("status") == "applied"
        ]
        unchanged = [
            str(row.get("domain_id")) for row in lanes if row.get("status") == "unchanged"
        ]
        receipt_status = str(receipt.get("status") or "")
        if receipt_status == "nothing_changed" or (
            receipt_status == "completed" and not configured
        ):
            status = "already_ready"
            reason = "already_ready"
        elif receipt_status == "completed":
            status = "ready"
            reason = "configured"
        elif receipt_status == "rolled_back":
            status = "rolled_back"
            reason = reason_code or "verification_failed_rolled_back"
        elif receipt_status == "recovery_required":
            status = "recovery_required"
            reason = "recovery_required"
        else:
            raise SetupTransactionError(
                "invalid_state",
                "The automatic controller setup returned an invalid receipt status.",
            )
        if status in {"rolled_back", "recovery_required"}:
            configured = []
            unchanged = []
        return {
            "schema": CONFIGURE_ALL_RESULT_SCHEMA,
            "status": status,
            "reason_code": reason,
            "installed_domains": list(installed_domains),
            "configured_domains": configured,
            "unchanged_domains": unchanged,
            "receipt_id": receipt.get("receipt_id"),
        }

    # ------------------------------------------------------------------
    # Preference and exact-file snapshot helpers
    # ------------------------------------------------------------------
    def _write_preferences_v3(self, user_profile_id: str, document: Dict[str, Any]) -> None:
        validated = gamepad_prefs.validate_gamepad_preferences_v3(document)
        _atomic_write_json(gamepad_prefs.global_preferences_path(self.drive_root), validated)
        service = TendencyService(profiles_root=gamepad_prefs.tendency_profiles_root(self.drive_root))
        with service.mutation_lock(user_profile_id):
            data = service.load(user_profile_id)
            panels = data.setdefault("panels", {})
            panel = panels.setdefault(gamepad_prefs.CONSOLE_WIZARD_PANEL, {})
            panel["gamepad_preferences"] = copy.deepcopy(validated)
            panel["gamepad_preferences_source"] = "user_tendency"
            panel["gamepad_preferences_updated_at"] = validated["saved_at"]
            service.save(user_profile_id, data)

    def _restore_preferences(self, snapshot: Mapping[str, Any]) -> bool:
        try:
            gamepad_prefs.restore_gamepad_preference_locations(self.drive_root, dict(snapshot))
            return self._preference_hash(
                gamepad_prefs.snapshot_gamepad_preference_locations(
                    self.drive_root,
                    user_profile_id=str(snapshot.get("user_profile_id") or ""),
                )
            ) == self._preference_hash(snapshot)
        except Exception:
            return False

    @staticmethod
    def _preference_hash(snapshot: Mapping[str, Any]) -> Optional[str]:
        locations = snapshot.get("locations") if isinstance(snapshot, Mapping) else None
        if not isinstance(locations, Mapping):
            raise SetupTransactionError("invalid_snapshot", "Preference snapshot is invalid.")
        state = {
            label: {
                "exists": bool((value or {}).get("exists")),
                "sha256": (value or {}).get("sha256"),
            }
            for label, value in sorted(locations.items())
        }
        return None if not any(value["exists"] for value in state.values()) else _digest(state)

    def _capture_lane_snapshots(self, lanes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        snapshots: List[Dict[str, Any]] = []
        for lane in lanes:
            raw = self.adapter.setup_transaction_snapshot_lane(lane)
            if not isinstance(raw, Mapping):
                raise SetupTransactionError("snapshot_failed", "A lane rollback snapshot is invalid.")
            files: List[Dict[str, Any]] = []
            for path, content in sorted(raw.items(), key=lambda item: str(item[0])):
                if not isinstance(path, Path) or (content is not None and not isinstance(content, bytes)):
                    raise SetupTransactionError("snapshot_failed", "A lane rollback snapshot is invalid.")
                relative = self._relative_path(path)
                files.append(
                    {
                        "relative_path": relative,
                        "exists": content is not None,
                        "sha256": _sha256(content) if content is not None else None,
                        "content_b64": base64.b64encode(content).decode("ascii") if content is not None else None,
                    }
                )
            snapshots.append({"domain_id": lane["domain_id"], "files": files})
        return snapshots

    def _require_adapter_preflight(
        self,
        method_name: str,
        payload: Any,
        *,
        default_code: str,
        default_message: str,
    ) -> None:
        preflight = getattr(self.adapter, method_name, None)
        if not callable(preflight):
            return
        try:
            result = preflight(payload)
        except Exception as exc:
            raise SetupTransactionError(default_code, default_message) from exc
        if not isinstance(result, Mapping) or result.get("status") != "ready":
            details = result if isinstance(result, Mapping) else {}
            code = str(details.get("failure_code") or default_code)
            message = str(details.get("reason") or default_message)
            raise SetupTransactionError(code, message)

    def _decode_lane_snapshot(self, snapshot: Mapping[str, Any]) -> Dict[str, Any]:
        if not isinstance(snapshot, Mapping) or set(snapshot) != {"domain_id", "files"}:
            raise SetupTransactionError("invalid_snapshot", "Lane snapshot shape is invalid.")
        domain_id = str(snapshot.get("domain_id") or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", domain_id):
            raise SetupTransactionError("invalid_snapshot", "Lane snapshot domain is invalid.")
        records = snapshot.get("files")
        if not isinstance(records, list) or not records:
            raise SetupTransactionError("invalid_snapshot", "Lane snapshot file proof is invalid.")
        decoded: Dict[Path, Optional[bytes]] = {}
        for record in records:
            if not isinstance(record, Mapping):
                raise SetupTransactionError("invalid_snapshot", "Lane snapshot file proof is invalid.")
            relative = self._safe_relative(str(record.get("relative_path") or ""))
            exists = record.get("exists")
            if not isinstance(exists, bool):
                raise SetupTransactionError("invalid_snapshot", "Lane snapshot existence proof is invalid.")
            content: Optional[bytes] = None
            if exists:
                try:
                    content = base64.b64decode(str(record.get("content_b64") or ""), validate=True)
                except Exception as exc:
                    raise SetupTransactionError("invalid_snapshot", "Lane snapshot bytes are invalid.") from exc
                if _sha256(content) != record.get("sha256"):
                    raise SetupTransactionError("invalid_snapshot", "Lane snapshot digest is invalid.")
            elif record.get("sha256") is not None or record.get("content_b64") is not None:
                raise SetupTransactionError("invalid_snapshot", "Absent lane snapshots cannot contain bytes.")
            path = self.drive_root / relative
            if path in decoded:
                raise SetupTransactionError("invalid_snapshot", "Lane snapshot contains a duplicate target.")
            decoded[path] = content
        return {"domain_id": domain_id, "files": decoded}

    def _preflight_restore_lane(self, snapshot: Mapping[str, Any]) -> None:
        payload = self._decode_lane_snapshot(snapshot)
        method_name = "setup_transaction_preflight_restore_lane"
        method = getattr(self.adapter, method_name, None)
        if callable(method):
            self._require_adapter_preflight(
                method_name,
                payload,
                default_code="restore_preflight_failed",
                default_message="The emulator process state could not be verified before Undo.",
            )
            return
        # Compatibility is limited to non-production adapters that predate the
        # domain-bound hook. ConsoleWizardManager implements the hook above.
        self._require_adapter_preflight(
            "setup_transaction_preflight_restore_lane_snapshot",
            payload["files"],
            default_code="restore_preflight_failed",
            default_message="The emulator process state could not be verified before Undo.",
        )

    def _restore_lane(self, snapshot: Mapping[str, Any]) -> bool:
        try:
            payload = self._decode_lane_snapshot(snapshot)
            restore = getattr(self.adapter, "setup_transaction_restore_lane", None)
            result = (
                restore(payload)
                if callable(restore)
                else self.adapter.setup_transaction_restore_lane_snapshot(payload["files"])
            )
            return bool(isinstance(result, Mapping) and result.get("verified") is True) and self._lane_matches_snapshot(snapshot)
        except Exception:
            return False

    def _restore_all(self, journal: Mapping[str, Any]) -> bool:
        lanes_ok = True
        for snapshot in reversed(list(journal.get("lane_snapshots") or [])):
            # Attempt every exact restore even when an earlier one fails.  The
            # journal remains the lock until all targets verify.
            lanes_ok = self._restore_lane(snapshot) and lanes_ok
        preferences_ok = self._restore_preferences(journal.get("preference_snapshot") or {})
        return lanes_ok and preferences_ok

    def _lane_matches_snapshot(self, snapshot: Mapping[str, Any]) -> bool:
        for record in snapshot.get("files") or []:
            path = self.drive_root / self._safe_relative(str(record.get("relative_path") or ""))
            state = self._file_state(path)
            if state["exists"] != record.get("exists") or state["sha256"] != record.get("sha256"):
                return False
        return True

    def _receipt_lane(self, lane: Mapping[str, Any], snapshot: Mapping[str, Any], status: str) -> Dict[str, Any]:
        targets = []
        for before in snapshot.get("files") or []:
            current = self._file_state(
                self.drive_root / self._safe_relative(str(before["relative_path"]))
            )
            targets.append(
                {
                    "relative_path": before["relative_path"],
                    "before_exists": before["exists"],
                    "before_hash": before["sha256"],
                    "after_exists": current["exists"],
                    "after_hash": current["sha256"],
                }
            )
        return {
            "domain_id": lane["domain_id"],
            "status": status,
            "players": list(lane.get("players") or lane.get("planned_players") or []),
            "target_files": targets,
        }

    def _verify_receipt_after_state(self, receipt: Mapping[str, Any]) -> None:
        preference_snapshot = gamepad_prefs.snapshot_gamepad_preference_locations(
            self.drive_root,
            user_profile_id=str(receipt.get("user_profile_id") or ""),
        )
        if self._preference_hash(preference_snapshot) != receipt.get("preferences", {}).get("after_hash"):
            raise SetupTransactionError("undo_drift", "Controller preferences changed after this receipt. Undo was not run.")
        for lane in receipt.get("lanes") or []:
            for target in lane.get("target_files") or []:
                current = self._file_state(
                    self.drive_root / self._safe_relative(str(target.get("relative_path") or ""))
                )
                if (
                    current["exists"] != target.get("after_exists")
                    or current["sha256"] != target.get("after_hash")
                ):
                    raise SetupTransactionError("undo_drift", "An emulator file changed after this receipt. Undo was not run.")

    # ------------------------------------------------------------------
    # Receipt and validation helpers
    # ------------------------------------------------------------------
    def _receipt_from_journal(self, journal: Mapping[str, Any], *, status: str) -> Dict[str, Any]:
        preview = journal.get("preview") or {}
        preference = copy.deepcopy(journal.get("preference_result") or {})
        if not preference:
            before = self._preference_hash(journal.get("preference_snapshot") or {})
            preference = {
                "status": "rolled_back" if status == "rolled_back" else "recovery_required",
                "before_hash": before,
                "after_hash": before if status == "rolled_back" else None,
                "rollback_ready": status != "recovery_required",
            }
        lanes = copy.deepcopy(journal.get("lane_results") or [])
        known_domains = {lane.get("domain_id") for lane in lanes}
        for lane, snapshot in zip(preview.get("lanes") or [], journal.get("lane_snapshots") or []):
            if lane.get("domain_id") not in known_domains:
                lanes.append(
                    self._receipt_lane(
                        lane,
                        snapshot,
                        "rolled_back" if status == "rolled_back" else "recovery_required",
                    )
                )
        if status == "rolled_back":
            preference["status"] = "rolled_back"
            preference["after_hash"] = preference.get("before_hash")
            preference["rollback_ready"] = True
            for lane in lanes:
                lane["status"] = "rolled_back"
                for target in lane.get("target_files") or []:
                    target["after_exists"] = target.get("before_exists")
                    target["after_hash"] = target.get("before_hash")
        changed = preference.get("status") == "applied" or any(lane.get("status") == "applied" for lane in lanes)
        # completed_with_failures is a retired status: the primary door only
        # ever commits completed, nothing_changed, rolled_back, or
        # recovery_required, and no receipt bearing it is undo-eligible.
        eligible = status == "completed" and changed
        return {
            "schema": RECEIPT_SCHEMA,
            "receipt_id": journal.get("receipt_id"),
            "preview_digest": journal.get("preview_digest"),
            "inventory_version": preview.get("inventory_version"),
            "cabinet_id": preview.get("cabinet_id"),
            "user_profile_id": preview.get("user_profile_id"),
            "created_at": journal.get("created_at") or _utc_now(),
            "status": status,
            "preferences": preference,
            "lanes": lanes,
            "undo": {"eligible": eligible, "latest_receipt_only": True},
            "recovery_required": status == "recovery_required",
        }

    @staticmethod
    def _snapshot_archive(journal: Mapping[str, Any]) -> Dict[str, Any]:
        return {
            "schema": SNAPSHOT_SCHEMA,
            "receipt_id": journal["receipt_id"],
            "preview_digest": journal["preview_digest"],
            "idempotency_hash": journal["idempotency_hash"],
            "previous_latest_receipt_id": journal.get("previous_latest_receipt_id"),
            "preview": copy.deepcopy(journal["preview"]),
            "preference_snapshot": copy.deepcopy(journal["preference_snapshot"]),
            "lane_snapshots": copy.deepcopy(journal["lane_snapshots"]),
        }

    def _current_latest_receipt_id(self) -> Optional[str]:
        if not self.latest_path.exists():
            return None
        record = self._read_state_json(self.latest_path)
        receipt_id = self._opaque_id(str(record.get("receipt_id") or ""), "receipt_id")
        if not (self.receipts / f"{receipt_id}.json").exists():
            raise SetupTransactionError("invalid_state", "The latest setup receipt is missing.")
        return receipt_id

    def _restore_previous_latest(self, journal: Mapping[str, Any]) -> None:
        previous = journal.get("previous_latest_receipt_id")
        if previous in (None, ""):
            self.latest_path.unlink(missing_ok=True)
            return
        receipt_id = self._opaque_id(str(previous), "previous_latest_receipt_id")
        if not (self.receipts / f"{receipt_id}.json").exists():
            raise SetupTransactionError("invalid_state", "The prior setup receipt is missing.")
        _atomic_write_json(self.latest_path, {"receipt_id": receipt_id})

    @staticmethod
    def _recovery_preview(preview: Mapping[str, Any]) -> Dict[str, Any]:
        """Keep recovery metadata, never mappings or native adapter payloads."""

        return {
            "inventory_version": preview.get("inventory_version"),
            "cabinet_id": preview.get("cabinet_id"),
            "user_profile_id": preview.get("user_profile_id"),
            "lanes": [
                {
                    "domain_id": lane.get("domain_id"),
                    "players": list(lane.get("players") or lane.get("planned_players") or []),
                }
                for lane in preview.get("lanes") or []
                if isinstance(lane, Mapping)
            ],
        }

    def _normalize_lanes(self, lanes: Any) -> List[Dict[str, Any]]:
        if not isinstance(lanes, list) or not lanes:
            raise SetupTransactionError("invalid_lanes", "The locked setup inventory has no compiled lanes.")
        normalized: List[Dict[str, Any]] = []
        seen = set()
        for raw in lanes:
            if not isinstance(raw, Mapping):
                raise SetupTransactionError("invalid_lanes", "A compiled setup lane is invalid.")
            domain = self._nonempty(str(raw.get("domain_id") or ""), "domain_id").lower()
            if domain in seen:
                raise SetupTransactionError("invalid_lanes", "The setup preview contains a duplicate lane.")
            seen.add(domain)
            status = str(raw.get("status") or "ready").strip().lower()
            if status not in {"ready", "unchanged"}:
                raise SetupTransactionError("lane_not_ready", f"The {domain} lane is not ready for confirmation.")
            if raw.get("rollback_ready") is not True:
                raise SetupTransactionError("lane_not_ready", f"The {domain} lane has no verified rollback plan.")
            adapter_entry = raw.get("adapter_entry")
            mapping = raw.get("mapping")
            if not isinstance(adapter_entry, Mapping) or not isinstance(mapping, Mapping):
                raise SetupTransactionError("invalid_lanes", f"The {domain} lane has no server-owned adapter plan.")
            normalized.append(
                {
                    "domain_id": domain,
                    "status": status,
                    "players": list(raw.get("players") or raw.get("planned_players") or []),
                    "requested_players": list(raw.get("requested_players") or raw.get("players") or []),
                    "certified_players": list(raw.get("certified_players") or raw.get("players") or []),
                    "planned_players": list(raw.get("planned_players") or raw.get("players") or []),
                    "rollback_ready": raw.get("rollback_ready") is True,
                    "adapter_entry": copy.deepcopy(dict(adapter_entry)),
                    "mapping": copy.deepcopy(dict(mapping)),
                }
            )
        return normalized

    @staticmethod
    def _validate_preference_roster(
        cabinet_id: str,
        preferences: Mapping[str, Any],
        resolved_roster: List[Dict[str, Any]],
    ) -> None:
        roster = {
            row.get("player"): row.get("live_device")
            for row in resolved_roster
            if isinstance(row, Mapping) and isinstance(row.get("live_device"), Mapping)
        }
        preference_players = preferences.get("players") or []
        if set(roster) != {row.get("player") for row in preference_players if isinstance(row, Mapping)}:
            raise SetupTransactionError("live_rebind_required", "Preference players do not match the live roster.")
        for player in preference_players:
            binding = player.get("device_binding") or {}
            device = roster.get(player.get("player")) or {}
            transport_name = device.get("name") or device.get("product")
            physical_id = device.get("physical_device_id")
            expected_fingerprint = gamepad_prefs._v3_device_fingerprint(
                {
                    "physical_device_id": physical_id,
                    "interface": device.get("interface"),
                    "transport_name": transport_name,
                    "xinput": device.get("xinput"),
                }
            )
            if (
                device.get("connected") is not True
                or device.get("source") != "live_device_scan"
                or not isinstance(physical_id, str)
                or gamepad_prefs.CONTROLLER_PHYSICAL_DEVICE_ID_RE.fullmatch(physical_id)
                is None
                or binding.get("cabinet_id") != cabinet_id
                or binding.get("interface") != device.get("interface")
                or binding.get("physical_device_id") != physical_id
                or binding.get("xinput") != device.get("xinput")
                or binding.get("transport_name") != transport_name
                or binding.get("device_fingerprint") != expected_fingerprint
            ):
                raise SetupTransactionError("live_rebind_required", "Preference binding does not match the live roster.")

    def _public_preview(self, record: Mapping[str, Any]) -> Dict[str, Any]:
        public_players = [
            {
                key: player.get(key)
                for key in ("player", "profile_id", "device_id")
                if key in player
            }
            for player in record.get("players") or []
            if isinstance(player, Mapping)
        ]
        public_lanes = []
        for lane in record.get("lanes") or []:
            entry = lane.get("adapter_entry") or {}
            target_files = entry.get("managed_files") or ([entry.get("target_file")] if entry.get("target_file") else [])
            public_lanes.append(
                {
                    "domain_id": lane["domain_id"],
                    "requested_players": lane["requested_players"],
                    "certified_players": lane["certified_players"],
                    "planned_players": lane["planned_players"],
                    "status": lane["status"],
                    "target_files": [
                        self._safe_relative(str(path)).as_posix()
                        for path in target_files
                    ],
                    "rollback_ready": lane["rollback_ready"],
                }
            )
        return {
            "status": "preview_ready",
            "preview_id": record["preview_id"],
            "preview_digest": record["preview_digest"],
            "inventory_version": record["inventory_version"],
            "players": public_players,
            "lanes": public_lanes,
            "confirmation_text": record["confirmation_text"],
        }

    @staticmethod
    def _default_confirmation_text(lanes: List[Dict[str, Any]]) -> str:
        return f"Apply this external-controller setup to {len(lanes)} reviewed emulator lane(s)."

    @staticmethod
    def _nonempty(value: Any, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise SetupTransactionError("invalid_request", f"{label} is required.")
        return value.strip()

    @staticmethod
    def _profile_id(value: Any) -> str:
        profile = ConsoleWizardSetupTransactionService._nonempty(value, "user_profile_id")
        if not _SAFE_PROFILE.fullmatch(profile):
            raise SetupTransactionError("invalid_request", "user_profile_id contains unsupported characters.")
        return profile.lower()

    @staticmethod
    def _opaque_id(value: str, label: str) -> str:
        candidate = ConsoleWizardSetupTransactionService._nonempty(value, label)
        if not re.fullmatch(r"[a-f0-9]{32}", candidate):
            raise SetupTransactionError("invalid_request", f"{label} is invalid.")
        return candidate

    @staticmethod
    def _hex_digest(value: str, label: str) -> str:
        candidate = ConsoleWizardSetupTransactionService._nonempty(value, label).lower()
        if not re.fullmatch(r"[a-f0-9]{64}", candidate):
            raise SetupTransactionError("invalid_request", f"{label} is invalid.")
        return candidate

    @staticmethod
    def _idempotency_hash(value: str) -> str:
        candidate = ConsoleWizardSetupTransactionService._nonempty(value, "idempotency_key")
        try:
            parsed = uuid.UUID(candidate)
        except ValueError as exc:
            raise SetupTransactionError("invalid_request", "idempotency_key must be a UUID.") from exc
        return _sha256(str(parsed).encode("ascii"))

    def _relative_path(self, path: Path) -> str:
        resolved = path.resolve()
        try:
            return resolved.relative_to(self.drive_root).as_posix()
        except ValueError as exc:
            raise SetupTransactionError("invalid_snapshot", "A transaction target is outside the arcade root.") from exc

    def _safe_relative(self, value: str) -> Path:
        candidate = Path(value)
        if not value or candidate.is_absolute() or ".." in candidate.parts:
            raise SetupTransactionError("invalid_state", "A transaction path is invalid.")
        resolved = (self.drive_root / candidate).resolve()
        try:
            relative = resolved.relative_to(self.drive_root)
        except ValueError as exc:
            raise SetupTransactionError("invalid_state", "A transaction path escapes the arcade root.") from exc
        return relative

    @staticmethod
    def _file_state(path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {"exists": False, "sha256": None}
        payload = path.read_bytes()
        return {"exists": True, "sha256": _sha256(payload)}
