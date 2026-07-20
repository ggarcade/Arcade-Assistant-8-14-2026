"""Manage LaunchBox to LED profile bindings."""

from __future__ import annotations

from copy import deepcopy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from .led_transaction import transactional_write_text
from .policies import is_allowed_file


class LEDGameProfileStore:
    """JSON-backed, profile-scoped game and platform lighting assignments."""

    STORE_RELATIVE = Path("configs/ledblinky/game_profiles.json")

    def __init__(self, drive_root: Path, manifest: Optional[Dict[str, Any]] = None) -> None:
        self.drive_root = drive_root
        self.manifest = manifest or {}

    def _store_path(self) -> Path:
        return self.drive_root / self.STORE_RELATIVE

    @property
    def store_path(self) -> Path:
        return self._store_path()

    def _ensure_allowed(self, path: Path) -> None:
        sanctioned = self.manifest.get("sanctioned_paths", [])
        if not sanctioned or not is_allowed_file(path, self.drive_root, sanctioned):
            relative = path.relative_to(self.drive_root)
            raise HTTPException(
                status_code=403,
                detail=f"LED game profile store not sanctioned: {relative}",
            )

    def _read_document(self) -> Dict[str, Any]:
        path = self._store_path()
        if not path.exists():
            return {"version": 1, "bindings": []}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"LED game profile store is invalid JSON: {exc}",
            ) from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=500, detail="LED game profile store must be an object")
        return payload

    def read_document(self) -> Dict[str, Any]:
        """Return a detached document without upgrading or writing it."""
        return deepcopy(self._read_document())

    @staticmethod
    def document_text(document: Dict[str, Any]) -> str:
        return json.dumps(document, indent=2, sort_keys=True) + "\n"

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _write_document(
        self,
        payload: Dict[str, Any],
        *,
        action: str,
        game_id: str,
        updated_by: Optional[str],
    ) -> Optional[str]:
        path = self._store_path()
        self._ensure_allowed(path)
        transaction = transactional_write_text(
            drive_root=self.drive_root,
            target_path=path,
            text=self.document_text(payload),
            audit_entry={
                "scope": "led_game_profile",
                "action": action,
                "game_id": game_id,
                "updated_by": updated_by or "unknown",
            },
        )
        return transaction.get("backup_path")

    def list_bindings(self, user_profile_id: Optional[str] = None) -> List[Dict[str, Any]]:
        bindings = self._read_document().get("bindings")
        if not isinstance(bindings, list):
            return []
        normalized: List[Dict[str, Any]] = []
        for entry in bindings:
            if not isinstance(entry, dict):
                continue
            record = dict(entry)
            record.update(
                {
                    "game_id": str(entry.get("game_id") or ""),
                    "platform": entry.get("platform"),
                    "title": entry.get("title") or "",
                    "profile_name": entry.get("profile_name") or "",
                }
            )
            if user_profile_id is None or record.get("user_profile_id") in {None, user_profile_id}:
                normalized.append(record)
        return normalized

    def get_binding(
        self,
        game_id: str,
        user_profile_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if not game_id:
            return None
        matches = [entry for entry in self.list_bindings() if entry.get("game_id") == game_id]
        if user_profile_id is not None:
            for entry in matches:
                if entry.get("user_profile_id") == user_profile_id:
                    return entry
            for entry in matches:
                if not entry.get("user_profile_id"):
                    legacy = dict(entry)
                    legacy["legacy_fallback"] = True
                    return legacy
            return None
        return matches[0] if matches else None

    @classmethod
    def upsert_binding_document(
        cls,
        document: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        next_document = deepcopy(document)
        bindings = next_document.get("bindings")
        if not isinstance(bindings, list):
            bindings = []
        profile_id = payload.get("user_profile_id")
        replaced = False
        for index, entry in enumerate(bindings):
            if not isinstance(entry, dict) or entry.get("game_id") != payload.get("game_id"):
                continue
            if profile_id:
                if entry.get("user_profile_id") != profile_id:
                    continue
            elif entry.get("user_profile_id"):
                continue
            bindings[index] = deepcopy(payload)
            replaced = True
            break
        if not replaced:
            bindings.append(deepcopy(payload))
        next_document.update(
            {
                "version": 2,
                "bindings": bindings,
                "platform_schemes": next_document.get("platform_schemes") or [],
                "published_groups": next_document.get("published_groups") or {},
                "updated_at": cls._now(),
            }
        )
        return next_document

    @classmethod
    def remove_binding_document(
        cls,
        document: Dict[str, Any],
        *,
        game_id: str,
        user_profile_id: Optional[str],
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        next_document = deepcopy(document)
        bindings = next_document.get("bindings")
        if not isinstance(bindings, list):
            raise HTTPException(status_code=404, detail="No game profile bindings recorded")
        removed: Optional[Dict[str, Any]] = None
        retained: List[Dict[str, Any]] = []
        for entry in bindings:
            matches = isinstance(entry, dict) and entry.get("game_id") == game_id
            if matches and user_profile_id is not None:
                matches = entry.get("user_profile_id") == user_profile_id
            if matches and removed is None:
                removed = dict(entry)
            else:
                retained.append(entry)
        if removed is None:
            raise HTTPException(status_code=404, detail=f"No LED profile binding found for {game_id}")
        next_document.update(
            {
                "version": 2,
                "bindings": retained,
                "platform_schemes": next_document.get("platform_schemes") or [],
                "published_groups": next_document.get("published_groups") or {},
                "updated_at": cls._now(),
            }
        )
        return next_document, removed

    def set_binding(
        self,
        *,
        game_id: str,
        platform: str,
        title: str,
        profile_name: str,
        user_profile_id: Optional[str] = None,
        user_profile_name: Optional[str] = None,
        rom: Optional[str] = None,
        vendor_lane: Optional[str] = None,
        managed_group: Optional[str] = None,
        publication_state: Optional[str] = None,
        updated_by: Optional[str] = None,
        audit_action: str = "bind_game_profile",
    ) -> Dict[str, Any]:
        if not game_id or not profile_name:
            raise HTTPException(status_code=400, detail="game_id and profile_name are required for bindings")
        payload: Dict[str, Any] = {
            "game_id": game_id,
            "platform": platform,
            "title": title,
            "profile_name": profile_name,
            "updated_at": self._now(),
            "updated_by": updated_by or "unknown",
        }
        optional = {
            "user_profile_id": user_profile_id,
            "user_profile_name": user_profile_name,
            "rom": rom,
            "vendor_lane": vendor_lane,
            "managed_group": managed_group,
            "publication_state": publication_state,
        }
        payload.update({key: value for key, value in optional.items() if value is not None})
        document = self.upsert_binding_document(self._read_document(), payload)
        backup_path = self._write_document(
            document,
            action=audit_action,
            game_id=game_id,
            updated_by=updated_by,
        )
        result = dict(payload)
        if backup_path:
            result["backup_path"] = backup_path
        return result

    def delete_binding(
        self,
        game_id: str,
        user_profile_id: Optional[str] = None,
    ) -> Optional[str]:
        document, _removed = self.remove_binding_document(
            self._read_document(),
            game_id=game_id,
            user_profile_id=user_profile_id,
        )
        return self._write_document(
            document,
            action="unbind_game_profile",
            game_id=game_id,
            updated_by="unknown",
        )
