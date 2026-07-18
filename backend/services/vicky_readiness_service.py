"""Read-only Vicky Voice readiness and diagnosis verdicts.

Vicky owns voice entry and active-person state. This service turns local cabinet
truth plus optional browser context into a small, auditable verdict that the
panel and AI can explain without guessing or performing writes.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.services.profile_state_service import (
    active_actor_file,
    consent_file,
    primary_profile_file,
    profile_file,
    resolve_active_actor,
)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _nested(data: Dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


class VickyReadinessService:
    """Build Vicky's read-only voice/profile readiness payload."""

    def build(
        self,
        drive_root: Path,
        *,
        runtime_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        context = runtime_context if isinstance(runtime_context, dict) else {}
        root = Path(drive_root)
        timestamp = _iso_now()

        active_actor = self._active_actor(root)
        consent = _read_json(consent_file(root)) or {}
        primary_profile = _read_json(primary_profile_file(root)) or {}
        legacy_profile = _read_json(profile_file(root)) or {}

        evidence: List[Dict[str, Any]] = [
            self._mic_evidence(context),
            self._stt_evidence(context),
            self._vad_evidence(context),
            self._tts_evidence(context),
            self._active_actor_evidence(active_actor),
            self._consent_evidence(root, consent, active_actor),
            self._profile_broadcast_evidence(root, active_actor, primary_profile, legacy_profile),
            self._recent_voice_error_evidence(context),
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
        next_action = (
            lead_issue["fix"]
            if lead_issue
            else "Vicky can listen, speak, and identify the active cabinet actor from local state."
        )
        owner_panel = lead_issue["owner_panel"] if lead_issue else "Vicky"

        return {
            "status": status,
            "summary": self._summary(status, lead_issue),
            "blockers": blockers,
            "warnings": warnings,
            "evidence": evidence,
            "issues": issues,
            "next_action": next_action,
            "owner_panel": owner_panel,
            "timestamp": timestamp,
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
            "owner_panel": (issue or {}).get("owner_panel") or verdict.get("owner_panel") or "Vicky",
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

    def _mic_evidence(self, context: Dict[str, Any]) -> Dict[str, Any]:
        permission = (
            _nested(context, "microphone", "permission")
            or _nested(context, "speech", "microphonePermission")
            or _nested(context, "tier1", "speech", "microphonePermission")
            or "unknown"
        )
        recording = (
            _nested(context, "speech", "recording")
            if _nested(context, "speech", "recording") is not None
            else _nested(context, "tier1", "speech", "recording")
        )
        status = "unknown"
        summary = "Browser microphone permission has not been reported to the backend."
        if str(permission).lower() in {"denied", "blocked"}:
            status = "error"
            summary = "Browser microphone permission is denied."
        elif str(permission).lower() in {"granted", "allowed"}:
            status = "ok"
            summary = "Browser microphone permission is granted."
        return {
            "id": "voice.microphone",
            "status": status,
            "summary": summary,
            "details": {"permission": permission, "recording": recording},
        }

    def _stt_evidence(self, context: Dict[str, Any]) -> Dict[str, Any]:
        connected = (
            _nested(context, "speech", "websocketConnected")
            if _nested(context, "speech", "websocketConnected") is not None
            else _nested(context, "tier1", "speech", "websocketConnected")
        )
        warning = _nested(context, "speech", "warning") or _nested(context, "tier1", "speech", "warning")
        last_transcript = (
            _nested(context, "speech", "lastTranscript")
            or _nested(context, "tier1", "speech", "lastTranscript")
            or ""
        )
        if warning:
            status = "warning"
            summary = f"Speech transcription reported: {warning}"
        elif connected is False:
            status = "error"
            summary = "Speech transcription socket is not connected."
        elif connected is True:
            status = "ok"
            summary = "Speech transcription socket is connected."
        else:
            status = "unknown"
            summary = "Speech transcription socket state has not been reported."
        return {
            "id": "voice.stt",
            "status": status,
            "summary": summary,
            "details": {
                "websocket_connected": connected,
                "last_transcript": str(last_transcript)[:160],
                "warning": warning,
            },
        }

    def _vad_evidence(self, context: Dict[str, Any]) -> Dict[str, Any]:
        vad = context.get("vad") if isinstance(context.get("vad"), dict) else {}
        auto_stop = (
            vad.get("autoStopEnabled")
            if "autoStopEnabled" in vad
            else _nested(context, "tier1", "speech", "autoStopEnabled")
        )
        return {
            "id": "voice.capture_thresholds",
            "status": "ok",
            "summary": "Voice capture thresholds are visible for diagnosis.",
            "details": {
                "auto_stop_enabled": bool(auto_stop) if auto_stop is not None else None,
                "silence_duration_ms": vad.get("silenceDurationMs", 1500),
                "min_speech_ms": vad.get("minSpeechMs", 500),
                "chunk_interval_ms": vad.get("chunkIntervalMs", 250),
            },
        }

    def _tts_evidence(self, context: Dict[str, Any]) -> Dict[str, Any]:
        frontend_available = _nested(context, "tts", "available")
        if frontend_available is None:
            frontend_available = _nested(context, "tier1", "tts", "available")
        configured = bool(
            os.getenv("SUPABASE_URL")
            and (os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY"))
            and (os.getenv("AA_DEVICE_TOKEN") or os.getenv("AA_SERVICE_TOKEN"))
            and (os.getenv("AA_DEVICE_ID") or os.getenv("AA_CABINET_ID"))
        )
        if frontend_available is False or not configured:
            status = "warning"
            summary = "TTS is not fully configured; Vicky may answer in text only."
        else:
            status = "ok"
            summary = "Vicky TTS profile is available."
        return {
            "id": "voice.tts",
            "status": status,
            "summary": summary,
            "details": {
                "voice_profile": "vicky",
                "backend_configured": configured,
                "frontend_available": frontend_available,
                "voice_id_configured": bool(os.getenv("VICKY_VOICE_ID")),
            },
        }

    def _active_actor_evidence(self, active_actor_result: Dict[str, Any]) -> Dict[str, Any]:
        actor = active_actor_result.get("active_actor") if isinstance(active_actor_result, dict) else None
        if not actor:
            return {
                "id": "profile.active_actor",
                "status": "error",
                "summary": "No local active actor record is available.",
                "details": active_actor_result,
            }
        fallback_used = bool(active_actor_result.get("fallback_used"))
        is_guest = actor.get("profile_id") == "guest" or actor.get("display_name") == "Guest"
        status = "ok"
        summary = f"Active actor is {actor.get('display_name') or 'Guest'}."
        if active_actor_result.get("stale"):
            status = "warning"
            summary = "Stored active actor is stale; Vicky is using fallback identity."
        elif fallback_used or is_guest:
            status = "warning"
            summary = "Vicky is using a fallback or guest active actor."
        return {
            "id": "profile.active_actor",
            "status": status,
            "summary": summary,
            "details": {
                "profile_id": actor.get("profile_id"),
                "display_name": actor.get("display_name"),
                "seat": actor.get("seat"),
                "source": active_actor_result.get("source"),
                "exists": active_actor_result.get("exists"),
                "stale": active_actor_result.get("stale"),
                "fallback_used": fallback_used,
            },
        }

    def _consent_evidence(
        self,
        drive_root: Path,
        consent: Dict[str, Any],
        active_actor_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        actor = active_actor_result.get("active_actor") if isinstance(active_actor_result, dict) else {}
        accepted = bool(consent.get("accepted")) or bool((actor or {}).get("consent"))
        scopes = consent.get("scopes") or (actor or {}).get("consent_scopes") or []
        status = "ok" if accepted else "warning"
        summary = "Voice consent is accepted." if accepted else "Voice consent is not accepted for the current actor."
        return {
            "id": "profile.consent",
            "status": status,
            "summary": summary,
            "details": {
                "accepted": accepted,
                "scopes": scopes if isinstance(scopes, list) else [],
                "consent_file_exists": consent_file(drive_root).exists(),
            },
        }

    def _profile_broadcast_evidence(
        self,
        drive_root: Path,
        active_actor_result: Dict[str, Any],
        primary_profile: Dict[str, Any],
        legacy_profile: Dict[str, Any],
    ) -> Dict[str, Any]:
        actor_exists = active_actor_file(drive_root).exists()
        primary_exists = primary_profile_file(drive_root).exists()
        legacy_exists = profile_file(drive_root).exists()
        if actor_exists and primary_exists and legacy_exists and not active_actor_result.get("fallback_used"):
            status = "ok"
            summary = "Profile bundle and active actor are present."
        else:
            status = "warning"
            summary = "Profile broadcast state is incomplete or using fallback identity."
        return {
            "id": "profile.broadcast",
            "status": status,
            "summary": summary,
            "details": {
                "active_actor_file": actor_exists,
                "primary_profile_file": primary_exists,
                "legacy_profile_file": legacy_exists,
                "primary_profile_name": primary_profile.get("display_name") or primary_profile.get("displayName"),
                "legacy_profile_name": legacy_profile.get("displayName") or legacy_profile.get("display_name"),
                "fallback_used": bool(active_actor_result.get("fallback_used")),
            },
        }

    def _recent_voice_error_evidence(self, context: Dict[str, Any]) -> Dict[str, Any]:
        errors = context.get("recentVoiceErrors")
        if errors is None:
            warning = _nested(context, "tier2", "warning") or context.get("warning")
            errors = [warning] if warning else []
        if not isinstance(errors, list):
            errors = [str(errors)]
        clean_errors = [str(item) for item in errors if str(item).strip()]
        status = "warning" if clean_errors else "ok"
        summary = "Recent voice warnings are present." if clean_errors else "No recent voice command errors were reported."
        return {
            "id": "voice.recent_errors",
            "status": status,
            "summary": summary,
            "details": {"errors": clean_errors[-5:]},
        }

    def _issues_from_evidence(self, item: Dict[str, Any]) -> List[Dict[str, str]]:
        status = item.get("status")
        if status not in {"error", "warning", "unknown"}:
            return []
        severity = "critical" if status == "error" else "warning"
        return [{
            "id": str(item.get("id") or "voice.unknown"),
            "panel": "Vicky",
            "owner_panel": "Vicky",
            "severity": severity,
            "problem": str(item.get("summary") or "Vicky readiness issue detected."),
            "fix": self._next_action_for(str(item.get("id") or "")),
        }]

    def _next_action_for(self, evidence_id: str) -> str:
        return {
            "voice.microphone": "Open Vicky and allow microphone access, then tap Talk again.",
            "voice.stt": "Refresh the Vicky voice connection or restart the gateway speech socket.",
            "voice.tts": "Check Vicky TTS configuration, then run a TTS test sentence.",
            "profile.active_actor": "Open Vicky Profile Management and save the active profile again.",
            "profile.consent": "Open Vicky Privacy settings and confirm consent before saving the profile.",
            "profile.broadcast": "Use Vicky's Save and Broadcast action from the profile panel.",
            "voice.recent_errors": "Review the latest voice warning in Vicky and retry the command once.",
        }.get(evidence_id, "Review Vicky's voice/profile panel for the highlighted evidence.")

    def _summary(self, status: str, lead_issue: Optional[Dict[str, str]]) -> str:
        if status == "ready":
            return "Vicky readiness is ready. Voice, TTS, and active actor evidence show no current blockers."
        if status == "blocked":
            return f"Vicky readiness is blocked. Main issue: {lead_issue['problem']}"
        return f"Vicky readiness is degraded. Main issue: {lead_issue['problem']}"
