"""Read-only Gunner readiness and diagnosis verdicts."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.services.gunner_config import gunner_config
from backend.services.gunner_detection import (
    get_recent_gunner_errors,
    scan_gunner_devices,
)
from backend.services.profile_state_service import resolve_active_actor


STALE_CALIBRATION_DAYS = 90


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


class GunnerReadinessService:
    """Build Gunner's local-first light-gun readiness payload."""

    def build(
        self,
        drive_root: Path,
        *,
        runtime_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        context = runtime_context if isinstance(runtime_context, dict) else {}
        scan = scan_gunner_devices()
        actor_result = self._active_actor(drive_root)
        evidence = [
            self._detector_evidence(scan),
            self._retro_shooter_evidence(scan),
            self._player_assignment_evidence(scan),
            self._profile_store_evidence(),
            self._calibration_freshness_evidence(),
            self._active_actor_evidence(actor_result),
            self._recent_errors_evidence(scan, context),
        ]
        issues = sorted(
            [issue for item in evidence for issue in self._issues_from_evidence(item)],
            key=lambda issue: {"critical": 0, "warning": 1}.get(issue["severity"], 2),
        )
        blockers = [issue["problem"] for issue in issues if issue["severity"] == "critical"]
        warnings = [issue["problem"] for issue in issues if issue["severity"] == "warning"]
        status = "ready"
        if blockers:
            status = "blocked"
        elif warnings:
            status = "degraded"
        lead_issue = issues[0] if issues else None
        return {
            "status": status,
            "summary": self._summary(status, lead_issue),
            "blockers": blockers,
            "warnings": warnings,
            "evidence": evidence,
            "issues": issues,
            "next_action": (
                lead_issue["fix"]
                if lead_issue
                else "Gunner can see Retro Shooter hardware and local calibration storage is available."
            ),
            "owner_panel": lead_issue["owner_panel"] if lead_issue else "Gunner",
            "timestamp": _iso_now(),
        }

    def diagnose(
        self,
        drive_root: Path,
        *,
        runtime_context: Optional[Dict[str, Any]] = None,
        readiness: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        verdict = readiness if isinstance(readiness, dict) else self.build(
            drive_root,
            runtime_context=runtime_context,
        )
        issues = list(verdict.get("issues") or [])
        issue = issues[0] if issues else None
        return {
            "status": verdict.get("status") or "ready",
            "issue": issue,
            "issue_count": len(issues),
            "evidence": verdict.get("evidence") or [],
            "owner_panel": (issue or {}).get("owner_panel") or verdict.get("owner_panel") or "Gunner",
            "next_action": (issue or {}).get("fix") or verdict.get("next_action"),
            "summary": (issue or {}).get("problem") or verdict.get("summary"),
            "readiness": verdict,
            "timestamp": verdict.get("timestamp") or _iso_now(),
        }

    def _active_actor(self, drive_root: Path) -> Dict[str, Any]:
        try:
            return resolve_active_actor(drive_root)
        except Exception as exc:
            return {
                "active_actor": None,
                "source": "unavailable",
                "exists": False,
                "stale": False,
                "fallback_used": True,
                "error": type(exc).__name__,
            }

    def _detector_evidence(self, scan: Dict[str, Any]) -> Dict[str, Any]:
        status = scan.get("detector_status") or {}
        last_scan = scan.get("last_scan") or {}
        if last_scan.get("error"):
            state = "error"
            summary = f"Gunner device scan failed: {last_scan['error']}"
        elif status.get("registry_usb_available") is False:
            state = "error"
            summary = "Registry USB support is unavailable; Gunner cannot prove live hardware."
        elif scan.get("mock_mode"):
            state = "warning"
            summary = "Gunner is seeing mock light-gun data."
        else:
            state = "ok"
            summary = "Registry-backed Gunner scan is available."
        return {
            "id": "gunner.detector",
            "status": state,
            "summary": summary,
            "details": {
                "detector_status": status,
                "last_scan": last_scan,
                "device_count": scan.get("count", 0),
            },
        }

    def _retro_shooter_evidence(self, scan: Dict[str, Any]) -> Dict[str, Any]:
        devices = scan.get("devices") or []
        retro = [device for device in devices if device.get("retro_shooter_match")]
        secondary = [
            device for device in devices
            if device.get("device_family") in {"sinden", "aimtrak", "gun4ir"}
        ]
        if retro:
            status = "ok"
            summary = f"Retro Shooter hardware detected ({len(retro)} device{'s' if len(retro) != 1 else ''})."
        elif secondary:
            status = "warning"
            summary = "A secondary light-gun family is detected, but Retro Shooter is the recommended V1 hardware."
        else:
            status = "error"
            summary = "No Retro Shooter light gun is detected."
        return {
            "id": "gunner.retro_shooter",
            "status": status,
            "summary": summary,
            "details": {
                "recommended_hardware": "Retro Shooter",
                "retro_shooter_count": len(retro),
                "secondary_count": len(secondary),
                "devices": devices,
            },
        }

    def _player_assignment_evidence(self, scan: Dict[str, Any]) -> Dict[str, Any]:
        devices = scan.get("devices") or []
        players = sorted({
            str(device.get("player") or "")
            for device in devices
            if device.get("retro_shooter_match") and str(device.get("player") or "").startswith("P")
        })
        if "P1" in players:
            status = "ok"
            summary = "Retro Shooter player assignment includes P1."
        elif players:
            status = "warning"
            summary = "Retro Shooter hardware is present, but P1 is not assigned."
        else:
            status = "warning"
            summary = "No Retro Shooter P1/P2 assignment is available."
        return {
            "id": "gunner.player_assignment",
            "status": status,
            "summary": summary,
            "details": {
                "players": players,
                "v1_ui_players": ["P1", "P2"],
            },
        }

    def _profile_store_evidence(self) -> Dict[str, Any]:
        path = Path(gunner_config.local_storage_path)
        legacy = Path(getattr(gunner_config, "legacy_storage_path", path))
        try:
            available = path.exists() and path.is_dir()
            inspection_root = path if available else next(
                (parent for parent in path.parents if parent.exists()),
                None,
            )
            writable = bool(
                inspection_root
                and inspection_root.is_dir()
                and os.access(inspection_root, os.W_OK)
            )
            profile_count = len(list(path.glob("*.json"))) if available else 0
            legacy_count = len(list(legacy.glob("*.json"))) if legacy.exists() else 0
        except Exception as exc:
            return {
                "id": "gunner.profile_store",
                "status": "error",
                "summary": f"Gunner calibration profile store is not writable: {exc}",
                "details": {"path": str(path), "legacy_path": str(legacy)},
            }
        return {
            "id": "gunner.profile_store",
            "status": "ok" if writable else "error",
            "summary": (
                "Gunner canonical calibration profile store is available."
                if available
                else "Gunner profile store is not initialized; its existing parent is available."
                if writable
                else "Gunner profile store is unavailable."
            ),
            "details": {
                "path": str(path),
                "exists": available,
                "profile_count": profile_count,
                "legacy_path": str(legacy),
                "legacy_profile_count": legacy_count,
            },
        }

    def _calibration_freshness_evidence(self) -> Dict[str, Any]:
        newest = self._newest_profile_timestamp(Path(gunner_config.local_storage_path))
        legacy_path = getattr(gunner_config, "legacy_storage_path", None)
        legacy_newest = self._newest_profile_timestamp(Path(legacy_path)) if legacy_path else None
        if legacy_newest and (newest is None or legacy_newest > newest):
            newest = legacy_newest
        if newest is None:
            return {
                "id": "gunner.calibration_freshness",
                "status": "warning",
                "summary": "No saved Gunner calibration profile was found.",
                "details": {"stale_after_days": STALE_CALIBRATION_DAYS},
            }
        age_days = (datetime.now() - newest).days
        stale = newest < datetime.now() - timedelta(days=STALE_CALIBRATION_DAYS)
        return {
            "id": "gunner.calibration_freshness",
            "status": "warning" if stale else "ok",
            "summary": (
                f"Newest Gunner calibration is {age_days} days old."
                if stale else "A recent Gunner calibration profile is available."
            ),
            "details": {
                "newest_profile_at": newest.isoformat(),
                "age_days": age_days,
                "stale_after_days": STALE_CALIBRATION_DAYS,
            },
        }

    def _newest_profile_timestamp(self, path: Path) -> Optional[datetime]:
        if not path or not path.exists():
            return None
        newest: Optional[datetime] = None
        for profile_path in path.glob("*.json"):
            try:
                data = json.loads(profile_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            timestamp = _parse_datetime(
                data.get("updated_at")
                or data.get("created_at")
                or data.get("createdAt")
            )
            if timestamp and (newest is None or timestamp > newest):
                newest = timestamp
        return newest

    def _active_actor_evidence(self, actor_result: Dict[str, Any]) -> Dict[str, Any]:
        actor = actor_result.get("active_actor") if isinstance(actor_result, dict) else None
        if not actor:
            return {
                "id": "gunner.active_actor",
                "status": "warning",
                "summary": "No active Vicky actor is available for calibration ownership.",
                "details": actor_result,
            }
        return {
            "id": "gunner.active_actor",
            "status": "warning" if actor_result.get("fallback_used") else "ok",
            "summary": f"Active calibration actor is {actor.get('display_name') or 'Guest'}.",
            "details": {
                "profile_id": actor.get("profile_id"),
                "display_name": actor.get("display_name"),
                "seat": actor.get("seat"),
                "source": actor_result.get("source"),
                "fallback_used": bool(actor_result.get("fallback_used")),
            },
        }

    def _recent_errors_evidence(self, scan: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        errors = get_recent_gunner_errors()
        context_errors = context.get("recentErrors") if isinstance(context.get("recentErrors"), list) else []
        all_errors = [*errors, *context_errors]
        if (scan.get("last_scan") or {}).get("error"):
            all_errors.append({"source": "last_scan", "message": scan["last_scan"]["error"]})
        return {
            "id": "gunner.recent_errors",
            "status": "warning" if all_errors else "ok",
            "summary": "Recent Gunner errors are present." if all_errors else "No recent Gunner errors were reported.",
            "details": {"errors": all_errors[-5:]},
        }

    def _issues_from_evidence(self, item: Dict[str, Any]) -> List[Dict[str, str]]:
        status = item.get("status")
        if status not in {"error", "warning"}:
            return []
        severity = "critical" if status == "error" else "warning"
        return [{
            "id": str(item.get("id") or "gunner.unknown"),
            "panel": "Gunner",
            "owner_panel": "Gunner",
            "severity": severity,
            "problem": str(item.get("summary") or "Gunner readiness issue detected."),
            "fix": self._next_action_for(str(item.get("id") or "")),
        }]

    def _next_action_for(self, evidence_id: str) -> str:
        return {
            "gunner.detector": "Check HID/USB support and reconnect the Retro Shooter receiver, then scan again.",
            "gunner.retro_shooter": "Connect the Retro Shooter gun or receiver, then press Scan Hardware.",
            "gunner.player_assignment": "Reconnect the P1 Retro Shooter receiver first, then rescan.",
            "gunner.profile_store": "Check the Gunner state folder permissions under .aa/state/gunner.",
            "gunner.calibration_freshness": "Run the guided 9-point calibration and save a local profile.",
            "gunner.active_actor": "Open Vicky and confirm the active cabinet profile before saving calibration.",
            "gunner.recent_errors": "Review the latest Gunner warning, then retry the scan once.",
        }.get(evidence_id, "Review the highlighted Gunner readiness evidence.")

    def _summary(self, status: str, lead_issue: Optional[Dict[str, str]]) -> str:
        if status == "ready":
            return "Gunner readiness is ready. Retro Shooter hardware and local calibration storage are available."
        if status == "blocked":
            return f"Gunner readiness is blocked. Main issue: {lead_issue['problem']}"
        return f"Gunner readiness is degraded. Main issue: {lead_issue['problem']}"
