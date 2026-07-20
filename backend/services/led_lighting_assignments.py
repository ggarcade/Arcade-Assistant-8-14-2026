"""Preview/confirm orchestration for profile-scoped LEDBlinky permanence."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PureWindowsPath
import time
from typing import Any, Dict, Optional
from uuid import uuid4
import xml.etree.ElementTree as ET

from .led_game_profiles import LEDGameProfileStore
from .led_mapping_service import LEDMappingService, LEDPreviewResult
from .led_transaction import LEDTransactionError, transactional_write_set
from .led_vendor_control_groups import (
    LEDVendorControlGroupBridge,
    LEDVendorControlGroupError,
)


PREVIEW_TTL_SECONDS = 600
_PREVIEWS: Dict[str, Dict[str, Any]] = {}


class LEDLightingAssignmentError(RuntimeError):
    """Raised for fail-loud permanence contract violations."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _profile_id(value: Optional[str]) -> str:
    normalized = str(value or "").strip()
    return normalized or "default"


def _rom_from_path(value: Any) -> str:
    text = str(value or "").strip().strip('"').strip("'")
    if not text:
        return ""
    path = PureWindowsPath(text.replace("/", "\\"))
    return (path.stem if path.suffix else path.name).strip()


class LEDLightingAssignmentService:
    """Build atomic game/platform assignment previews and commit them once."""

    def __init__(self, drive_root: Path, manifest: Dict[str, Any]) -> None:
        self.drive_root = Path(drive_root)
        self.manifest = manifest or {}
        self.store = LEDGameProfileStore(self.drive_root, self.manifest)
        self.mapping = LEDMappingService(self.drive_root, self.manifest)
        self.vendor = LEDVendorControlGroupBridge(self.drive_root)

    @staticmethod
    def lane_for_game(game: Dict[str, Any]) -> str:
        platform = str(game.get("platform") or "").strip().lower()
        emulator = str(game.get("emulator") or "").strip().lower()
        if "mame" in platform or platform == "arcade" or emulator == "mame":
            return "MAME"
        return "OTHER"

    def _state_before(self) -> tuple[Optional[bytes], Dict[str, Any]]:
        self.store._ensure_allowed(self.store.store_path)
        before = self.store.store_path.read_bytes() if self.store.store_path.exists() else None
        return before, self.store.read_document()

    @staticmethod
    def _write(target: Path, before: Optional[bytes], after: bytes) -> Optional[Dict[str, Any]]:
        if before == after:
            return None
        return {"target_path": target, "expected_before": before, "payload": after}

    @staticmethod
    def _public_writes(writes: list[Dict[str, Any]], root: Path) -> list[Dict[str, Any]]:
        result = []
        for write in writes:
            target = Path(write["target_path"])
            result.append(
                {
                    "target": str(target.relative_to(root)).replace("\\", "/"),
                    "before_sha256": hashlib.sha256(write["expected_before"] or b"").hexdigest(),
                    "after_sha256": hashlib.sha256(write["payload"]).hexdigest(),
                }
            )
        return result

    def _cache_preview(
        self,
        *,
        kind: str,
        operation: str,
        writes: list[Dict[str, Any]],
        response: Dict[str, Any],
        identity: Dict[str, Any],
        blockers: Optional[list[str]] = None,
    ) -> Dict[str, Any]:
        blockers = sorted(set(blockers or []))
        preview_id = uuid4().hex
        public_writes = self._public_writes(writes, self.drive_root)
        _PREVIEWS[preview_id] = {
            "created_at": time.time(),
            "kind": kind,
            "operation": operation,
            "writes": writes,
            "identity": identity,
            "blockers": blockers,
        }
        return {
            **response,
            "preview_id": preview_id,
            "operation": operation,
            "ready": not blockers and bool(writes),
            "blockers": blockers,
            "writes": public_writes,
            "expires_in_seconds": PREVIEW_TTL_SECONDS,
        }

    def create_game_preview(
        self,
        *,
        game: Dict[str, Any],
        profile_name: Optional[str],
        user_profile_id: Optional[str],
        user_profile_name: Optional[str],
        operation: str = "apply",
        profile_preview: Optional[LEDPreviewResult] = None,
    ) -> Dict[str, Any]:
        operation = str(operation or "apply").lower()
        if operation not in {"apply", "remove"}:
            raise LEDLightingAssignmentError("Game lighting operation must be apply or remove")
        game_id = str(game.get("id") or "").strip()
        rom = str(game.get("rom") or "").strip()
        if not game_id or not rom:
            raise LEDLightingAssignmentError("Game identity must include LaunchBox id and ROM")
        lane = self.lane_for_game(game)
        actor_id = _profile_id(user_profile_id)
        state_before, state = self._state_before()
        vendor_before, vendor_text = self.vendor.read_controls()
        writes: list[Dict[str, Any]] = []
        conversions: list[Dict[str, Any]] = []

        if operation == "apply":
            if profile_preview is not None:
                profile_document = profile_preview.document
                resolved_profile_name = profile_preview.response["profile_name"]
                profile_before = (
                    profile_preview.target_path.read_bytes()
                    if profile_preview.target_path.exists()
                    else None
                )
                profile_after = (profile_preview.document_text + "\n").encode("utf-8")
                profile_write = self._write(profile_preview.target_path, profile_before, profile_after)
                if profile_write:
                    writes.append(profile_write)
            else:
                if not profile_name:
                    raise LEDLightingAssignmentError("profile_name is required")
                loaded = self.mapping.load_profile_document(profile_name)
                profile_document = loaded["document"]
                resolved_profile_name = str(profile_name)
            rendered = self.vendor.render_group(
                rom=rom,
                title=str(game.get("title") or rom),
                lane=lane,
                buttons=profile_document.get("buttons") or {},
            )
            conversions = rendered["conversions"]
            vendor_after_text, next_state = self.vendor.publish(
                text=vendor_text,
                state=state,
                lane=lane,
                rom=rom,
                group=rendered["group"],
                owner_type="game",
                owner_profile_id=actor_id,
                owner_key=game_id,
            )
            publication = next_state["published_groups"][self.vendor.publication_key(lane, rom)]
            binding = {
                "game_id": game_id,
                "title": str(game.get("title") or rom),
                "platform": str(game.get("platform") or "Unknown"),
                "rom": rom,
                "profile_name": resolved_profile_name,
                "stored_profile": deepcopy(profile_document),
                "user_profile_id": actor_id,
                "user_profile_name": str(user_profile_name or actor_id),
                "vendor_lane": lane,
                "managed_group": publication["group_xml"],
                "publication_state": "published",
                "updated_at": _now(),
                "updated_by": "pending-confirmation",
            }
            next_state = self.store.upsert_binding_document(next_state, binding)
            message = (
                f"Ready to publish {resolved_profile_name} for {game.get('title') or rom} "
                f"to commercial LEDBlinky under {lane}."
            )
        else:
            next_state, removed = self.store.remove_binding_document(
                state,
                game_id=game_id,
                user_profile_id=actor_id,
            )
            resolved_profile_name = str(removed.get("profile_name") or profile_name or "")
            key = self.vendor.publication_key(lane, rom)
            publication = (state.get("published_groups") or {}).get(key)
            vendor_after_text = vendor_text
            if (
                isinstance(publication, dict)
                and publication.get("owner_type") == "game"
                and publication.get("owner_profile_id") == actor_id
                and publication.get("owner_key") == game_id
            ):
                vendor_after_text, publication_state = self.vendor.remove_published(
                    text=vendor_text,
                    state=state,
                    lane=lane,
                    rom=rom,
                )
                next_state["published_groups"] = publication_state.get("published_groups") or {}
            message = (
                f"Ready to remove {resolved_profile_name or 'the saved lighting'} from "
                f"{game.get('title') or rom} and restore the next lower lighting layer."
            )

        vendor_write = self._write(
            self.vendor.controls_path,
            vendor_before,
            vendor_after_text.encode("utf-8"),
        )
        if vendor_write:
            writes.append(vendor_write)
        state_write = self._write(
            self.store.store_path,
            state_before,
            self.store.document_text(next_state).encode("utf-8"),
        )
        if state_write:
            writes.append(state_write)
        return self._cache_preview(
            kind="game",
            operation=operation,
            writes=writes,
            response={
                "status": "preview",
                "message": message,
                "game": game,
                "profile_name": resolved_profile_name,
                "user_profile_id": actor_id,
                "vendor_lane": lane,
                "conversions": conversions,
            },
            identity={
                "game_id": game_id,
                "user_profile_id": actor_id,
                "audit_action": (
                    "remember_game_design_binding"
                    if profile_preview is not None
                    else f"game_profile_{operation}"
                ),
            },
        )

    def list_platform_schemes(self, user_profile_id: Optional[str]) -> Dict[str, Any]:
        actor_id = _profile_id(user_profile_id)
        schemes = self.store.read_document().get("platform_schemes") or []
        selected = [item for item in schemes if isinstance(item, dict) and item.get("user_profile_id") == actor_id]
        return {"schemes": selected, "count": len(selected), "user_profile_id": actor_id}

    def _platform_games(self, platform: str) -> list[Dict[str, Any]]:
        normalized = str(platform or "").strip()
        lowered = normalized.lower()
        if not normalized:
            raise LEDLightingAssignmentError("platform is required")
        if "neo geo" in lowered or lowered in {"arcade", "arcade mame", "mame"}:
            raise LEDLightingAssignmentError("Platform schemes support console games on OTHER only")
        directory = self.drive_root / "LaunchBox" / "Data" / "Platforms"
        matches = [path for path in directory.glob("*.xml") if path.stem.lower() == lowered]
        if not matches:
            raise LEDLightingAssignmentError(f"LaunchBox platform XML not found: {normalized}")
        try:
            root = ET.parse(matches[0]).getroot()
        except (OSError, ET.ParseError) as exc:
            raise LEDLightingAssignmentError(f"LaunchBox platform XML is invalid: {exc}") from exc
        games = []
        for element in root.findall("Game"):
            rom = _rom_from_path(element.findtext("ApplicationPath"))
            if not rom:
                continue
            games.append(
                {
                    "id": str(element.findtext("ID") or element.findtext("DatabaseID") or rom),
                    "title": str(element.findtext("Title") or rom),
                    "platform": normalized,
                    "rom": rom,
                }
            )
        if not games:
            raise LEDLightingAssignmentError(f"{normalized} has no games with ROM identities")
        return games

    def create_platform_preview(
        self,
        *,
        platform: str,
        profile_name: Optional[str],
        user_profile_id: Optional[str],
        user_profile_name: Optional[str],
        operation: str,
    ) -> Dict[str, Any]:
        operation = str(operation or "apply").lower()
        if operation not in {"apply", "remove"}:
            raise LEDLightingAssignmentError("Platform lighting operation must be apply or remove")
        actor_id = _profile_id(user_profile_id)
        state_before, state = self._state_before()
        vendor_before, original_text = self.vendor.read_controls()
        vendor_text = original_text
        games = self._platform_games(platform)
        schemes = [item for item in (state.get("platform_schemes") or []) if isinstance(item, dict)]
        existing = next(
            (
                item for item in schemes
                if item.get("user_profile_id") == actor_id
                and str(item.get("platform") or "").lower() == platform.lower()
            ),
            None,
        )
        blockers: list[str] = []
        skipped: list[Dict[str, Any]] = []
        conversions: list[Dict[str, Any]] = []

        if operation == "apply":
            if not profile_name:
                raise LEDLightingAssignmentError("profile_name is required for platform apply")
            profile = self.mapping.load_profile_document(profile_name)["document"]
            active_bindings = {
                entry.get("game_id")
                for entry in (state.get("bindings") or [])
                if isinstance(entry, dict) and entry.get("user_profile_id") == actor_id
            }
            published_games = []
            working_state = deepcopy(state)
            for game in games:
                if game["id"] in active_bindings:
                    skipped.append({**game, "reason": "profile-specific game override"})
                    continue
                try:
                    rendered = self.vendor.render_group(
                        rom=game["rom"],
                        title=game["title"],
                        lane="OTHER",
                        buttons=profile.get("buttons") or {},
                    )
                    vendor_text, working_state = self.vendor.publish(
                        text=vendor_text,
                        state=working_state,
                        lane="OTHER",
                        rom=game["rom"],
                        group=rendered["group"],
                        owner_type="platform",
                        owner_profile_id=actor_id,
                        owner_key=platform,
                    )
                    conversions.extend({**item, "rom": game["rom"]} for item in rendered["conversions"])
                    published_games.append(game)
                except LEDVendorControlGroupError as exc:
                    blockers.append(str(exc))
            next_state = working_state
            next_schemes = [item for item in schemes if item is not existing]
            next_schemes.append(
                {
                    "platform": platform,
                    "profile_name": profile_name,
                    "user_profile_id": actor_id,
                    "user_profile_name": str(user_profile_name or actor_id),
                    "vendor_lane": "OTHER",
                    "games": published_games,
                    "updated_at": _now(),
                }
            )
            next_state["platform_schemes"] = next_schemes
            message = f"Ready to publish {profile_name} to {len(published_games)} {platform} games."
        else:
            if not existing:
                raise LEDLightingAssignmentError(f"No {platform} platform scheme exists for {actor_id}")
            next_state = deepcopy(state)
            for game in existing.get("games") or []:
                key = self.vendor.publication_key("OTHER", str(game.get("rom") or ""))
                publication = (next_state.get("published_groups") or {}).get(key)
                try:
                    if (
                        isinstance(publication, dict)
                        and publication.get("owner_type") == "platform"
                        and publication.get("owner_profile_id") == actor_id
                        and publication.get("owner_key") == platform
                    ):
                        vendor_text, next_state = self.vendor.remove_published(
                            text=vendor_text,
                            state=next_state,
                            lane="OTHER",
                            rom=str(game.get("rom") or ""),
                        )
                    elif isinstance(publication, dict):
                        lower = publication.get("lower_publication")
                        if (
                            isinstance(lower, dict)
                            and lower.get("owner_type") == "platform"
                            and lower.get("owner_profile_id") == actor_id
                            and lower.get("owner_key") == platform
                        ):
                            publication.pop("lower_publication", None)
                except LEDVendorControlGroupError as exc:
                    blockers.append(str(exc))
            next_state["platform_schemes"] = [item for item in schemes if item is not existing]
            message = f"Ready to remove the {platform} platform lighting scheme."

        next_state["version"] = 2
        next_state["updated_at"] = _now()
        writes: list[Dict[str, Any]] = []
        if not blockers:
            vendor_write = self._write(
                self.vendor.controls_path,
                vendor_before,
                vendor_text.encode("utf-8"),
            )
            if vendor_write:
                writes.append(vendor_write)
            state_write = self._write(
                self.store.store_path,
                state_before,
                self.store.document_text(next_state).encode("utf-8"),
            )
            if state_write:
                writes.append(state_write)
        return self._cache_preview(
            kind="platform",
            operation=operation,
            writes=writes,
            response={
                "status": "preview",
                "message": message,
                "platform": platform,
                "profile_name": profile_name or existing.get("profile_name"),
                "user_profile_id": actor_id,
                "vendor_lane": "OTHER",
                "games_requested": len(games),
                "games_changed": len(games) - len(skipped),
                "skipped": skipped,
                "conversions": conversions,
            },
            identity={"platform": platform.lower(), "user_profile_id": actor_id},
            blockers=blockers,
        )

    def apply_preview(
        self,
        *,
        preview_id: str,
        confirmed: bool,
        updated_by: str,
        expected_kind: str,
        expected_identity: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        preview = _PREVIEWS.get(str(preview_id or ""))
        if not preview or time.time() - float(preview.get("created_at") or 0) > PREVIEW_TTL_SECONDS:
            raise LEDLightingAssignmentError("Lighting preview is missing or expired")
        if preview.get("kind") != expected_kind:
            raise LEDLightingAssignmentError("Lighting preview does not match this apply route")
        if expected_identity:
            actual_identity = preview.get("identity") or {}
            for key, expected in expected_identity.items():
                if expected is None:
                    continue
                actual = actual_identity.get(key)
                if str(actual or "").lower() != str(expected or "").lower():
                    raise LEDLightingAssignmentError(
                        f"Lighting preview identity mismatch for {key}"
                    )
        if not confirmed:
            raise LEDLightingAssignmentError("Operator confirmation is required")
        if preview.get("blockers"):
            raise LEDLightingAssignmentError("Lighting apply is blocked: " + "; ".join(preview["blockers"]))
        if not preview.get("writes"):
            raise LEDLightingAssignmentError("Lighting preview contains no file changes")
        try:
            result = transactional_write_set(
                drive_root=self.drive_root,
                writes=preview["writes"],
                audit_entry={
                    "scope": "led_lighting_assignment",
                    "action": (
                        (preview.get("identity") or {}).get("audit_action")
                        or f"{expected_kind}_{preview['operation']}"
                    ),
                    "updated_by": updated_by or "unknown",
                    "identity": preview.get("identity"),
                },
            )
        except LEDTransactionError as exc:
            raise LEDLightingAssignmentError(str(exc)) from exc
        _PREVIEWS.pop(preview_id, None)
        verb = "published" if preview["operation"] == "apply" else "removed"
        return {
            "status": verb,
            "message": f"Commercial LEDBlinky lighting was {verb} and verified with one atomic transaction.",
            "operation": preview["operation"],
            **result,
        }
