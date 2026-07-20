"""Per-cabinet physical input and LED binding record.

The LED calibration file remains the output authority and Controller Chuck's
``controls.json`` remains the input authority.  This service records the
operator-observed join between them and provides an explicit Chuck-owned
reconciliation step; it never cascades writes to emulator configs.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from .diffs import compute_diff
from .led_transaction import transactional_write_text


class CabinetBindingError(RuntimeError):
    """Raised when cabinet binding evidence is missing, stale, or unsafe."""


STORE_RELATIVE = Path("config") / "mappings" / "cabinet_bindings.json"
CONTROLS_RELATIVE = Path("config") / "mappings" / "controls.json"
LED_CHANNELS_RELATIVE = Path("configs") / "ledblinky" / "led_channels.json"

PANEL_GEOMETRY = {
    "p1": [["button1", "button2", "button3", "button7"], ["button4", "button5", "button6", "button8"]],
    "p2": [["button1", "button2", "button3", "button7"], ["button4", "button5", "button6", "button8"]],
}

MARRY_SEQUENCE = tuple(
    [f"p{player}.button{button}" for player in (1, 2) for button in range(1, 9)]
    + [f"p{player}.{control}" for player in (1, 2) for control in ("start", "coin")]
    + [f"p{player}.{direction}" for player in (1, 2) for direction in ("up", "down", "left", "right")]
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _hash_file(path: Path) -> Optional[str]:
    return _hash_bytes(path.read_bytes()) if path.exists() else None


def _canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


class CabinetBindingStore:
    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root)
        self.store_path = self.drive_root / STORE_RELATIVE
        self.controls_path = self.drive_root / CONTROLS_RELATIVE
        self.channels_path = self.drive_root / LED_CHANNELS_RELATIVE

    def _read_json(self, path: Path, label: str) -> Dict[str, Any]:
        if not path.exists():
            raise CabinetBindingError(f"{label} is missing: {path}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CabinetBindingError(f"{label} could not be read: {exc}") from exc
        if not isinstance(payload, dict):
            raise CabinetBindingError(f"{label} must contain a JSON object")
        return payload

    def load(self) -> Dict[str, Any]:
        return self._read_json(self.store_path, "Cabinet binding record")

    def load_optional(self) -> Optional[Dict[str, Any]]:
        return self.load() if self.store_path.exists() else None

    def resolve_led_outputs(self, logical_control: str) -> Dict[str, Dict[str, Any]]:
        channels = self._read_json(self.channels_path, "LED channel map").get("channels") or {}
        resolved: Dict[str, Dict[str, Any]] = {}
        for component in ("red", "green", "blue"):
            entry = channels.get(f"{logical_control}.{component}")
            if isinstance(entry, dict) and entry.get("device_id") and entry.get("channel"):
                resolved[component] = {
                    "device_id": str(entry["device_id"]),
                    "channel": int(entry["channel"]),
                }
        return resolved

    def cabinet_id(self, requested: Optional[str] = None) -> str:
        explicit = str(requested or "").strip()
        if explicit:
            return explicit
        controls = self._read_json(self.controls_path, "Controller mapping")
        board = controls.get("board") if isinstance(controls.get("board"), dict) else {}
        identity = {
            "name": board.get("name"),
            "vid": board.get("vid"),
            "pid": board.get("pid"),
        }
        return f"cabinet-{_hash_bytes(json.dumps(identity, sort_keys=True).encode('utf-8'))[:16]}"

    def build_document(
        self,
        captures: Dict[str, Dict[str, Any]],
        *,
        cabinet_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not captures:
            raise CabinetBindingError("No marry-pass captures are available")
        duplicate_codes: Dict[str, list[str]] = {}
        for logical, capture in captures.items():
            code = str(capture.get("keycode") or "").strip()
            if not code:
                raise CabinetBindingError(f"{logical} has no captured input code")
            duplicate_codes.setdefault(code, []).append(logical)
        duplicates = {code: controls for code, controls in duplicate_codes.items() if len(controls) > 1}
        if duplicates:
            raise CabinetBindingError(f"Duplicate physical inputs must be resolved: {duplicates}")

        bindings: Dict[str, Any] = {}
        missing_led_controls: list[str] = []
        for logical in MARRY_SEQUENCE:
            capture = captures.get(logical)
            if not isinstance(capture, dict):
                continue
            led_channels = self.resolve_led_outputs(logical)
            is_direction = logical.rsplit(".", 1)[-1] in {"up", "down", "left", "right"}
            if not is_direction and set(led_channels) != {"red", "green", "blue"}:
                missing_led_controls.append(logical)
            bindings[logical] = {
                "input": deepcopy(capture),
                "led": {"channels": led_channels},
            }

        missing_inputs = [logical for logical in MARRY_SEQUENCE if logical not in bindings]

        return {
            "version": 1,
            "cabinet_id": self.cabinet_id(cabinet_id),
            "geometry": PANEL_GEOMETRY,
            "updated_at": _now_iso(),
            "sources": {
                "controls_file": CONTROLS_RELATIVE.as_posix(),
                "controls_sha256_at_capture": _hash_file(self.controls_path),
                "led_channels_file": LED_CHANNELS_RELATIVE.as_posix(),
                "led_channels_sha256": _hash_file(self.channels_path),
            },
            "bindings": bindings,
            "missing_controls": sorted(set(missing_inputs + missing_led_controls)),
            "missing_led_controls": missing_led_controls,
        }

    def save(self, document: Dict[str, Any], *, updated_by: str) -> Dict[str, Any]:
        result = transactional_write_text(
            drive_root=self.drive_root,
            target_path=self.store_path,
            text=_canonical_json(document),
            audit_entry={
                "scope": "cabinet_bindings",
                "action": "marry_pass_finish",
                "updated_by": updated_by,
                "cabinet_id": document.get("cabinet_id"),
                "binding_count": len(document.get("bindings") or {}),
            },
        )
        return {"status": "saved", "target_file": STORE_RELATIVE.as_posix(), **result, "document": document}

    def status(self, *, cabinet_id: Optional[str] = None) -> Dict[str, Any]:
        document = self.load_optional()
        if document is None:
            return {"exists": False, "ready": False, "target_file": STORE_RELATIVE.as_posix()}
        bindings = document.get("bindings") if isinstance(document.get("bindings"), dict) else {}
        expected_cabinet = self.cabinet_id(cabinet_id)
        cabinet_match = document.get("cabinet_id") == expected_cabinet
        led_hash_match = (document.get("sources") or {}).get("led_channels_sha256") == _hash_file(self.channels_path)
        controls = self._read_json(self.controls_path, "Controller mapping").get("mappings") or {}
        unreconciled = [
            logical
            for logical, binding in bindings.items()
            if not isinstance(controls.get(logical), dict)
            or controls[logical].get("keycode") != (binding.get("input") or {}).get("keycode")
        ]
        missing = list(document.get("missing_controls") or [])
        return {
            "exists": True,
            "ready": cabinet_match and led_hash_match and not missing and not unreconciled,
            "target_file": STORE_RELATIVE.as_posix(),
            "cabinet_id": document.get("cabinet_id"),
            "expected_cabinet_id": expected_cabinet,
            "cabinet_match": cabinet_match,
            "led_hash_match": led_hash_match,
            "binding_count": len(bindings),
            "missing_controls": missing,
            "unreconciled_controls": unreconciled,
        }

    def reconciliation_preview(self) -> Dict[str, Any]:
        document = self.load()
        controls = self._read_json(self.controls_path, "Controller mapping")
        current_text = _canonical_json(controls)
        updated = deepcopy(controls)
        mappings = updated.setdefault("mappings", {})
        blockers: list[str] = []
        changed: list[str] = []

        for logical, binding in (document.get("bindings") or {}).items():
            existing = mappings.get(logical)
            captured = binding.get("input") if isinstance(binding, dict) else None
            if not isinstance(existing, dict) or "pin" not in existing:
                blockers.append(f"{logical} has no existing Chuck pin assignment")
                continue
            if not isinstance(captured, dict) or not captured.get("keycode"):
                blockers.append(f"{logical} has no captured marry-pass input")
                continue
            if captured.get("source_matches_cabinet") is False:
                blockers.append(f"{logical} was captured from a non-authoritative input source")
                continue
            replacement = deepcopy(existing)
            replacement.update({
                "keycode": captured["keycode"],
                "input_mode": captured.get("input_mode") or replacement.get("input_mode"),
                "device_id": captured.get("device_id") or replacement.get("device_id"),
                "raw_input": deepcopy(captured.get("raw_input") or {}),
                "device_identity": deepcopy(captured.get("device_identity") or {}),
                "source_matches_cabinet": captured.get("source_matches_cabinet"),
                "source_warning": captured.get("source_warning"),
                "learned": True,
                "married": True,
            })
            if replacement != existing:
                mappings[logical] = replacement
                changed.append(logical)

        updated["last_modified"] = _now_iso()
        updated["modified_by"] = "cabinet_marry_pass"
        new_text = _canonical_json(updated)
        preview_id = _hash_bytes((current_text + _canonical_json(document)).encode("utf-8"))
        return {
            "preview_id": preview_id,
            "target_file": CONTROLS_RELATIVE.as_posix(),
            "changed_controls": sorted(changed),
            "blockers": blockers,
            "has_changes": current_text != new_text,
            "diff": compute_diff(current_text, new_text, CONTROLS_RELATIVE.as_posix()),
            "document": updated,
        }

    def apply_reconciliation(self, preview_id: str, *, updated_by: str) -> Dict[str, Any]:
        preview = self.reconciliation_preview()
        if preview_id != preview["preview_id"]:
            raise CabinetBindingError("Cabinet binding preview is stale; preview again before applying")
        if preview["blockers"]:
            raise CabinetBindingError("Cabinet binding reconciliation is blocked: " + "; ".join(preview["blockers"]))
        if not preview["has_changes"]:
            return {"status": "no_changes", **preview}
        transaction = transactional_write_text(
            drive_root=self.drive_root,
            target_path=self.controls_path,
            text=_canonical_json(preview["document"]),
            audit_entry={
                "scope": "controller_mapping",
                "action": "cabinet_binding_reconcile",
                "updated_by": updated_by,
                "changed_controls": preview["changed_controls"],
            },
        )
        return {"status": "applied", **transaction, **preview}
