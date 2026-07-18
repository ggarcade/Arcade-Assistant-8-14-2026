"""Cabinet-wide read-only readiness overview.

Doc owns the drone-shot view of Arcade Assistant. This service does not repair
or mutate anything; it gathers deterministic readiness from panel-owned sources,
labels missing adapters honestly, and reports clone/security warnings that an
operator can act on in the owning panel.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from backend.services.chuck_readiness_service import build_chuck_readiness
from backend.services.gunner_readiness_service import GunnerReadinessService
from backend.services.profile_state_service import resolve_active_actor
from backend.services.sam_mame_readiness import build_sam_mame_readiness
from backend.services.vicky_readiness_service import VickyReadinessService


PanelAdapter = Callable[[], Any]

PANEL_ORDER: List[Dict[str, str]] = [
    {"id": "doc", "name": "Doc", "owner_panel": "Doc", "agent": "health"},
    {"id": "chuck", "name": "Chuck", "owner_panel": "Chuck", "agent": "controller-chuck"},
    {"id": "wiz", "name": "Wiz", "owner_panel": "Wiz", "agent": "controller-wizard"},
    {"id": "lora", "name": "LoRa", "owner_panel": "LoRa", "agent": "launchbox"},
    {"id": "blinky", "name": "Blinky", "owner_panel": "Blinky", "agent": "led"},
    {"id": "dewey", "name": "Dewey", "owner_panel": "Dewey", "agent": "dewey"},
    {"id": "sam", "name": "SAM", "owner_panel": "SAM", "agent": "scorekeeper"},
    {"id": "vicky", "name": "Vicky", "owner_panel": "Vicky", "agent": "voice"},
    {"id": "gunner", "name": "Gunner", "owner_panel": "Gunner", "agent": "gunner"},
]

NOT_WIRED_PANELS: set[str] = set()
VALIDATION_STATUSES = {
    "software_verified",
    "dry_run_verified",
    "physical_validation_unknown",
    "physical_verified",
}
PHYSICAL_CLONE_DEPENDENT_PANELS = {
    "chuck",
    "wiz",
    "lora",
    "blinky",
    "dewey",
    "sam",
    "vicky",
    "gunner",
}
DRY_RUN_VERIFIED_PANELS = {
    "doc",
    "chuck",
    "dewey",
    "sam",
    "vicky",
}
REQUIRED_SAFETY_HEADERS = {
    "x-scope",
    "x-turn-mode",
    "x-device-id",
    "x-panel",
    "x-corr-id",
    "x-user-profile",
    "x-user-name",
}


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: Any, fallback: str = "") -> str:
    text = str(value or "").strip()
    return text or fallback


def _status_rank(status: str) -> int:
    normalized = _text(status).lower()
    return {
        "ready": 0,
        "ok": 0,
        "healthy": 0,
        "degraded": 1,
        "warning": 1,
        "needs_repair": 1,
        "unavailable": 1,
        "needs_setup": 2,
        "blocked": 3,
        "not_wired": 3,
        "error": 3,
        "critical": 3,
    }.get(normalized, 1)


def _panel_status(status: Any) -> str:
    normalized = _text(status).lower()
    if normalized in {"ready", "ok", "healthy"}:
        return "ready"
    if normalized in {"blocked", "error", "critical"}:
        return "blocked"
    if normalized in {"not_wired"}:
        return "blocked"
    if normalized in {"needs_setup"}:
        return "degraded"
    if normalized in {"unavailable"}:
        return "degraded"
    return "degraded"


def _as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _warning(kind: str, summary: str, *, owner_panel: str = "Doc", evidence: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = {
        "kind": kind,
        "summary": summary,
        "owner_panel": owner_panel,
    }
    if evidence:
        payload["evidence"] = evidence
    return payload


class CabinetOverviewService:
    """Build the read-only nine-panel cabinet overview."""

    def __init__(self, *, panel_timeout_seconds: float = 10.0):
        self.panel_timeout_seconds = panel_timeout_seconds

    async def build(
        self,
        drive_root: Path,
        *,
        doc_readiness: Optional[Dict[str, Any]] = None,
        app_state: Optional[Any] = None,
    ) -> Dict[str, Any]:
        root = Path(drive_root)
        adapters = self._adapters(root, doc_readiness)
        panel_results = await asyncio.gather(
            *[
                self._run_panel(panel, adapters.get(panel["id"]))
                for panel in PANEL_ORDER
            ]
        )

        active_actor = self._active_actor(root)
        cross_panel_warnings = self._cross_panel_warnings(panel_results, active_actor)
        security_warnings = self._security_warnings(app_state)
        golden_drive_warnings = self._golden_drive_warnings(root, active_actor, app_state)
        status = self._overall_status(
            panel_results,
            cross_panel_warnings,
            security_warnings,
            golden_drive_warnings,
        )
        next_issue = self._highest_impact_issue(
            panel_results,
            cross_panel_warnings,
            security_warnings,
            golden_drive_warnings,
        )

        return {
            "status": status,
            "summary": self._summary(status, panel_results, next_issue),
            "panels": panel_results,
            "validation_summary": self._validation_summary(panel_results),
            "cross_panel_warnings": cross_panel_warnings,
            "security_warnings": security_warnings,
            "golden_drive_warnings": golden_drive_warnings,
            "next_action": (
                next_issue.get("next_action")
                if next_issue
                else "Continue normal operation; no cabinet-wide issue is visible."
            ),
            "owner_panel": next_issue.get("owner_panel") if next_issue else "Doc",
            "active_actor": active_actor,
            "timestamp": _iso_now(),
        }

    def _adapters(self, drive_root: Path, doc_readiness: Optional[Dict[str, Any]]) -> Dict[str, PanelAdapter]:
        return {
            "doc": lambda: doc_readiness or self._not_wired_payload("Doc", "Doc readiness was not supplied."),
            "chuck": lambda: build_chuck_readiness(drive_root),
            "wiz": lambda: self._build_wiz_readiness(drive_root),
            "lora": lambda: self._build_lora_readiness(drive_root),
            "blinky": lambda: self._build_blinky_readiness_sync(drive_root),
            "dewey": lambda: self._build_dewey_readiness(drive_root),
            "sam": lambda: build_sam_mame_readiness(drive_root),
            "vicky": lambda: VickyReadinessService().build(drive_root),
            "gunner": lambda: GunnerReadinessService().build(drive_root),
        }

    def _identity_root(self, drive_root: Path) -> Path:
        configured = drive_root
        raw = str(os.environ.get("AA_IDENTITY_ROOT") or "").strip()
        if raw:
            configured = Path(raw)
        elif (drive_root / "Arcade Assistant Local").exists():
            configured = drive_root / "Arcade Assistant Local"
        else:
            configured = drive_root
        return configured

    def _evidence_path(self, owner_panel: str, evidence_id: str, path: Path, summary: str) -> Dict[str, Any]:
        exists = path.exists()
        return {
            "id": evidence_id,
            "status": "ok" if exists else "missing",
            "summary": summary,
            "path": str(path),
            "exists": exists,
            "owner_panel": owner_panel,
        }

    def _build_lora_readiness(self, drive_root: Path) -> Dict[str, Any]:
        launchbox_root = drive_root / "LaunchBox"
        data_root = launchbox_root / "Data"
        platform_root = data_root / "Platforms"
        launchbox_xml = data_root / "LaunchBox.xml"
        evidence = [
            self._evidence_path("LoRa", "lora.launchbox_root", launchbox_root, "LaunchBox root is present."),
            self._evidence_path("LoRa", "lora.platform_data", platform_root, "LaunchBox platform data is present."),
            self._evidence_path("LoRa", "lora.launchbox_xml", launchbox_xml, "LaunchBox XML library is present."),
        ]
        blockers = []
        warnings = []
        if not launchbox_root.exists():
            blockers.append("LaunchBox root is missing.")
        if not platform_root.exists() and not launchbox_xml.exists():
            blockers.append("No LaunchBox platform data or LaunchBox.xml library was found.")
        if not (drive_root / "LaunchBox" / "LaunchBox.exe").exists():
            warnings.append("LaunchBox.exe was not found; direct emulator fallback may be required.")

        status = "blocked" if blockers else ("degraded" if warnings else "ready")
        return {
            "status": status,
            "summary": "LoRa LaunchBox readiness is based on local library and launcher evidence.",
            "blockers": blockers,
            "warnings": warnings,
            "evidence": evidence,
            "next_action": "Open LoRa and run the launch matrix before clearing physical validation.",
            "owner_panel": "LoRa",
        }

    def _build_dewey_readiness(self, drive_root: Path) -> Dict[str, Any]:
        images_root = drive_root / "LaunchBox" / "Images"
        videos_root = drive_root / "LaunchBox" / "Videos"
        identity_root = self._identity_root(drive_root)
        dewey_panel = identity_root / "frontend" / "src" / "panels" / "dewey" / "DeweyPanel.jsx"
        evidence = [
            self._evidence_path("Dewey", "dewey.launchbox_images", images_root, "LaunchBox images are present for Dewey media lookup."),
            self._evidence_path("Dewey", "dewey.launchbox_videos", videos_root, "LaunchBox videos are present for Dewey media playback."),
            self._evidence_path("Dewey", "dewey.panel_source", dewey_panel, "Dewey panel source is present."),
        ]
        blockers = []
        warnings = []
        if not images_root.exists() and not videos_root.exists():
            blockers.append("No LaunchBox image or video media folders were found.")
        if not videos_root.exists():
            warnings.append("LaunchBox video media is missing; Dewey gameplay playback will be degraded.")
        if not dewey_panel.exists():
            warnings.append("Dewey panel source was not found under the identity root.")

        status = "blocked" if blockers else ("degraded" if warnings else "ready")
        return {
            "status": status,
            "summary": "Dewey readiness is based on local media and panel source evidence.",
            "blockers": blockers,
            "warnings": warnings,
            "evidence": evidence,
            "next_action": "Open Dewey and prove media playback/TTS on cabinet display and audio.",
            "owner_panel": "Dewey",
        }

    def _build_wiz_readiness(self, drive_root: Path) -> Dict[str, Any]:
        identity_root = self._identity_root(drive_root)
        canonical_configs = identity_root / ".aa" / "state" / "wiz" / "canonical_configs"
        console_wizard_state = identity_root / ".aa" / "state" / "console_wizard"
        emulators_root = drive_root / "LaunchBox" / "Emulators"
        evidence = [
            self._evidence_path("Wiz", "wiz.canonical_configs", canonical_configs, "Wiz canonical config directory is present."),
            self._evidence_path("Wiz", "wiz.console_wizard_state", console_wizard_state, "Console Wizard state directory is present."),
            self._evidence_path("Wiz", "wiz.emulators_root", emulators_root, "LaunchBox emulator directory is present."),
        ]
        blockers = []
        warnings = []
        if not emulators_root.exists():
            blockers.append("LaunchBox emulator directory is missing.")
        if not canonical_configs.exists():
            warnings.append("Wiz canonical config directory is missing; config proof is incomplete.")
        if not console_wizard_state.exists():
            warnings.append("Console Wizard state directory is missing; restore/proof history is incomplete.")

        status = "blocked" if blockers else ("degraded" if warnings else "ready")
        return {
            "status": status,
            "summary": "Wiz readiness is based on emulator root, canonical config, and state evidence.",
            "blockers": blockers,
            "warnings": warnings,
            "evidence": evidence,
            "next_action": "Open Wiz and run preview/apply/restore proof for target emulators.",
            "owner_panel": "Wiz",
        }

    def _not_wired_payload(self, owner_panel: str, summary: str) -> Dict[str, Any]:
        return {
            "status": "blocked",
            "summary": summary,
            "blockers": [summary],
            "warnings": [],
            "evidence": [
                {
                    "id": f"{owner_panel.lower()}.cabinet_overview_adapter",
                    "status": "blocked",
                    "summary": summary,
                    "owner_panel": owner_panel,
                }
            ],
            "next_action": f"Open {owner_panel} for specialist status until a cabinet overview adapter is added.",
            "owner_panel": owner_panel,
            "source": "adapter_missing",
        }

    async def _run_panel(self, panel: Dict[str, str], adapter: Optional[PanelAdapter]) -> Dict[str, Any]:
        if adapter is None:
            return self._normalize_panel(panel, self._not_wired_payload(panel["owner_panel"], "No panel adapter is registered."))
        try:
            payload = await self._call_adapter(adapter)
            return self._normalize_panel(panel, payload)
        except asyncio.TimeoutError:
            return self._adapter_failure(panel, "Readiness adapter timed out.")
        except Exception as exc:
            return self._adapter_failure(panel, f"Readiness adapter failed: {type(exc).__name__}")

    async def _call_adapter(self, adapter: PanelAdapter) -> Dict[str, Any]:
        if inspect.iscoroutinefunction(adapter):
            result = await asyncio.wait_for(adapter(), timeout=self.panel_timeout_seconds)
        else:
            result = await asyncio.wait_for(asyncio.to_thread(adapter), timeout=self.panel_timeout_seconds)
        if not isinstance(result, dict):
            raise TypeError("Panel adapter returned a non-object payload.")
        return result

    def _adapter_failure(self, panel: Dict[str, str], summary: str) -> Dict[str, Any]:
        return {
            "id": panel["id"],
            "name": panel["name"],
            "status": "degraded",
            "summary": summary,
            "blockers": [],
            "warnings": [summary],
            "evidence": [
                {
                    "id": f"{panel['id']}.adapter",
                    "status": "error",
                    "summary": summary,
                    "owner_panel": panel["owner_panel"],
                }
            ],
            "next_action": f"Open {panel['owner_panel']} and refresh its specialist diagnostic panel.",
            "owner_panel": panel["owner_panel"],
            "agent": panel["agent"],
            "route": f"/assistants?agent={panel['agent']}",
            "source": "adapter_error",
            "validation_statuses": ["physical_validation_unknown"],
            "validation_notes": [
                "Software adapter failed; cloned-cabinet physical validation remains unknown.",
            ],
        }

    def _normalize_panel(self, panel: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
        status = _panel_status(payload.get("status"))
        warnings = [str(item) for item in _as_list(payload.get("warnings")) if str(item).strip()]
        blockers = [str(item) for item in _as_list(payload.get("blockers")) if str(item).strip()]
        summary = _text(payload.get("summary"), f"{panel['name']} readiness is {status}.")
        validation_statuses = self._validation_statuses(panel, payload, status)
        return {
            "id": panel["id"],
            "name": panel["name"],
            "status": status,
            "raw_status": payload.get("status"),
            "summary": summary,
            "blockers": blockers,
            "warnings": warnings,
            "evidence": _as_list(payload.get("evidence")),
            "next_action": payload.get("next_action") or f"Open {panel['owner_panel']} for details.",
            "owner_panel": payload.get("owner_panel") or panel["owner_panel"],
            "agent": panel["agent"],
            "route": f"/assistants?agent={panel['agent']}",
            "source": payload.get("source") or (
                "readiness" if panel["id"] not in NOT_WIRED_PANELS else "adapter_missing"
            ),
            "validation_statuses": validation_statuses,
            "validation_notes": self._validation_notes(panel, validation_statuses),
        }

    def _validation_statuses(self, panel: Dict[str, str], payload: Dict[str, Any], status: str) -> List[str]:
        explicit = [
            str(item)
            for item in _as_list(payload.get("validation_statuses"))
            if str(item) in VALIDATION_STATUSES
        ]
        if explicit:
            return explicit

        statuses: List[str] = []
        if status != "blocked":
            statuses.append("software_verified")
        if panel["id"] in DRY_RUN_VERIFIED_PANELS and status != "blocked":
            statuses.append("dry_run_verified")
        if panel["id"] in PHYSICAL_CLONE_DEPENDENT_PANELS:
            statuses.append("physical_validation_unknown")
        if not statuses:
            statuses.append("physical_validation_unknown")
        return statuses

    def _validation_notes(self, panel: Dict[str, str], statuses: List[str]) -> List[str]:
        notes: List[str] = []
        if "software_verified" in statuses:
            notes.append("Deterministic software readiness evidence is available.")
        if "dry_run_verified" in statuses:
            notes.append("Dry-run or local office-style checks can cover this panel before clone testing.")
        if "physical_validation_unknown" in statuses:
            notes.append(
                "Physical cloned-cabinet validation is deferred until the W drive is cloned and tested."
            )
        if "physical_verified" in statuses:
            notes.append("Physical cloned-cabinet validation has been recorded.")
        return notes

    def _validation_summary(self, panels: List[Dict[str, Any]]) -> Dict[str, Any]:
        counts = {status: 0 for status in sorted(VALIDATION_STATUSES)}
        physical_unknown_panels: List[str] = []
        for panel in panels:
            statuses = [
                status for status in panel.get("validation_statuses", [])
                if status in VALIDATION_STATUSES
            ]
            for status in statuses:
                counts[status] += 1
            if "physical_validation_unknown" in statuses:
                physical_unknown_panels.append(panel["name"])
        return {
            "counts": counts,
            "physical_validation_unknown_panels": physical_unknown_panels,
            "physical_validation_policy": (
                "Physical validation is intentionally deferred until cloned-drive cabinet testing."
            ),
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

    def _cross_panel_warnings(self, panels: List[Dict[str, Any]], active_actor: Dict[str, Any]) -> List[Dict[str, Any]]:
        warnings: List[Dict[str, Any]] = []
        missing = [panel["name"] for panel in panels if panel.get("source") == "adapter_missing"]
        if missing:
            warnings.append(
                _warning(
                    "readiness_adapter_missing",
                    f"Cabinet overview adapters are not wired for: {', '.join(missing)}.",
                    owner_panel="Doc",
                    evidence={"panels": missing},
                )
            )
        if active_actor.get("fallback_used"):
            warnings.append(
                _warning(
                    "active_actor_fallback",
                    "The active cabinet actor came from fallback state; Vicky should confirm who is using the cabinet.",
                    owner_panel="Vicky",
                    evidence={
                        "source": active_actor.get("source"),
                        "stale": bool(active_actor.get("stale")),
                    },
                )
            )
        return warnings

    def _security_warnings(self, app_state: Optional[Any]) -> List[Dict[str, Any]]:
        if app_state is None:
            return []
        forwarded_headers = {
            str(header).lower()
            for header in getattr(app_state, "cabinet_forwarded_headers", []) or []
        }
        if forwarded_headers and not REQUIRED_SAFETY_HEADERS.issubset(forwarded_headers):
            missing = sorted(REQUIRED_SAFETY_HEADERS - forwarded_headers)
            return [
                _warning(
                    "safety_header_gap",
                    f"Cabinet safety header forwarding is missing: {', '.join(missing)}.",
                    owner_panel="Doc",
                    evidence={"missing_headers": missing},
                )
            ]
        return []

    def _golden_drive_warnings(
        self,
        drive_root: Path,
        active_actor: Dict[str, Any],
        app_state: Optional[Any],
    ) -> List[Dict[str, Any]]:
        warnings: List[Dict[str, Any]] = []
        actor = active_actor.get("active_actor") if isinstance(active_actor, dict) else None
        if isinstance(actor, dict) and actor.get("profile_id") not in {None, "", "guest"}:
            warnings.append(
                _warning(
                    "local_active_actor",
                    "Active actor state is local cabinet state; let Vicky regenerate it after cloning a golden drive.",
                    owner_panel="Vicky",
                    evidence={
                        "profile_id": actor.get("profile_id"),
                        "source": active_actor.get("source"),
                        "expires_at": actor.get("expires_at"),
                    },
                )
            )
        if active_actor.get("stale"):
            warnings.append(
                _warning(
                    "stale_active_actor",
                    "A stale active actor file exists and should not be treated as clone-ready identity.",
                    owner_panel="Vicky",
                    evidence={"source": active_actor.get("source")},
                )
            )

        for path in self._cabinet_identity_files(drive_root):
            if path.exists():
                warnings.append(
                    _warning(
                        "local_cabinet_identity",
                        f"Local cabinet identity file exists and should be regenerated per clone: {self._safe_relative(path, drive_root)}.",
                        owner_panel="Doc",
                    )
                )

        for path in (drive_root / ".env", drive_root / ".aa" / "credentials.dat"):
            if path.exists():
                warnings.append(
                    _warning(
                        "local_secret_material",
                        f"Local secret material exists at {self._safe_relative(path, drive_root)}; verify it before cloning.",
                        owner_panel="Doc",
                    )
                )

        warnings.extend(self._manifest_path_warnings(drive_root, app_state))
        return warnings

    def _cabinet_identity_files(self, drive_root: Path) -> Iterable[Path]:
        return (
            drive_root / ".aa" / "device.json",
            drive_root / ".aa" / "cabinet.json",
            drive_root / ".aa" / "state" / "device.json",
            drive_root / ".aa" / "state" / "cabinet_id.json",
        )

    def _manifest_path_warnings(self, drive_root: Path, app_state: Optional[Any]) -> List[Dict[str, Any]]:
        manifest = getattr(app_state, "manifest", None) if app_state is not None else None
        if not isinstance(manifest, dict):
            return []
        raw_paths = []
        if manifest.get("drive_root"):
            raw_paths.append(str(manifest.get("drive_root")))
        raw_paths.extend(str(item) for item in manifest.get("sanctioned_paths") or [])
        clone_hostile = [
            value
            for value in raw_paths
            if self._is_absolute_drive_path(value) and not self._is_under_drive_root(value, drive_root)
        ]
        if not clone_hostile:
            return []
        return [
            _warning(
                "clone_hostile_absolute_path",
                "Manifest contains absolute drive-letter paths outside the current drive root.",
                owner_panel="Doc",
                evidence={"paths": clone_hostile[:5]},
            )
        ]

    def _is_absolute_drive_path(self, value: str) -> bool:
        return bool(re.match(r"^[A-Za-z]:[\\/]", value or ""))

    def _is_under_drive_root(self, value: str, drive_root: Path) -> bool:
        try:
            candidate = Path(value).resolve()
            root = drive_root.resolve()
            return candidate == root or root in candidate.parents
        except Exception:
            return False

    def _safe_relative(self, path: Path, drive_root: Path) -> str:
        try:
            return str(path.relative_to(drive_root)).replace("\\", "/")
        except Exception:
            return str(path)

    def _overall_status(
        self,
        panels: List[Dict[str, Any]],
        cross_panel_warnings: List[Dict[str, Any]],
        security_warnings: List[Dict[str, Any]],
        golden_drive_warnings: List[Dict[str, Any]],
    ) -> str:
        if any(panel.get("status") == "blocked" for panel in panels):
            return "blocked"
        if (
            any(panel.get("status") == "degraded" for panel in panels)
            or cross_panel_warnings
            or security_warnings
        ):
            return "degraded"
        return "ready"

    def _highest_impact_issue(
        self,
        panels: List[Dict[str, Any]],
        cross_panel_warnings: List[Dict[str, Any]],
        security_warnings: List[Dict[str, Any]],
        golden_drive_warnings: List[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        panel_issues = []
        for panel in panels:
            if panel.get("status") == "ready":
                continue
            first_blocker = next(iter(panel.get("blockers") or []), None)
            first_warning = next(iter(panel.get("warnings") or []), None)
            panel_issues.append(
                {
                    "status": panel.get("status"),
                    "rank": _status_rank(panel.get("status")),
                    "summary": first_blocker or first_warning or panel.get("summary"),
                    "owner_panel": panel.get("owner_panel"),
                    "next_action": panel.get("next_action"),
                    "route": panel.get("route"),
                }
            )
        warning_issues = [
            {
                "status": "degraded",
                "rank": 1,
                "summary": warning.get("summary"),
                "owner_panel": warning.get("owner_panel") or "Doc",
                "next_action": self._next_action_for_warning(warning),
            }
            for warning in [*security_warnings, *cross_panel_warnings]
        ]
        issues = [*panel_issues, *warning_issues]
        if not issues:
            return None
        return sorted(issues, key=lambda item: item["rank"], reverse=True)[0]

    def _next_action_for_warning(self, warning: Dict[str, Any]) -> str:
        owner = warning.get("owner_panel") or "Doc"
        if owner == "Vicky":
            return "Open Vicky to confirm the active actor and profile broadcast state."
        return f"Open {owner} to review the cabinet overview warning."

    def _summary(self, status: str, panels: List[Dict[str, Any]], next_issue: Optional[Dict[str, Any]]) -> str:
        counts = {
            "ready": sum(1 for panel in panels if panel.get("status") == "ready"),
            "degraded": sum(1 for panel in panels if panel.get("status") == "degraded"),
            "blocked": sum(1 for panel in panels if panel.get("status") == "blocked"),
        }
        if status == "ready":
            return "All nine cabinet panels report ready from the cabinet overview."
        if next_issue:
            return (
                f"Cabinet overview is {status}; highest-impact issue belongs to "
                f"{next_issue.get('owner_panel')}: {next_issue.get('summary')}"
            )
        return (
            f"Cabinet overview is {status}; ready={counts['ready']}, "
            f"degraded={counts['degraded']}, blocked={counts['blocked']}."
        )

    def _build_blinky_readiness_sync(self, drive_root: Path) -> Dict[str, Any]:
        return asyncio.run(self._build_blinky_readiness(drive_root))

    async def _build_blinky_readiness(self, drive_root: Path) -> Dict[str, Any]:
        from backend.services.led_blinky_translator import LEDBlinkyTranslator
        from backend.services.led_device_doctor_service import LEDDeviceDoctorService

        doctor_status = await LEDDeviceDoctorService(Path(drive_root)).status()
        export_status = LEDBlinkyTranslator.get_status(drive_root=drive_root)
        export_validation = LEDBlinkyTranslator.validate_xml(drive_root=drive_root)
        board_count = len(doctor_status.get("detected_boards") or [])
        blockers: List[str] = []
        warnings: List[str] = []
        if board_count <= 0:
            blockers.append("No LED-Wiz board is visible to Windows or Arcade Assistant.")
        if doctor_status.get("repair_available"):
            warnings.append("Device Doctor repair is available.")
        if not export_status.get("json_exists"):
            warnings.append("configs/ledblinky/led_channels.json is missing.")
        if not export_status.get("xml_exists"):
            warnings.append("LEDBlinkyInputMap.xml is missing.")
        elif not export_validation.get("valid"):
            warnings.append("LEDBlinkyInputMap.xml exists but does not validate.")
        elif int(export_validation.get("controller_count") or 0) < board_count:
            warnings.append(
                "LEDBlinkyInputMap.xml does not cover every detected LED-Wiz board; "
                "run the board-aware calibration wizard."
            )

        status = "ready"
        if blockers:
            status = "blocked"
        elif warnings:
            status = "degraded"

        return {
            "status": status,
            "summary": (
                f"LED-Wiz boards detected: {board_count}; "
                f"Device Doctor: {doctor_status.get('status')}; "
                f"LEDBlinky XML valid: {bool(export_validation.get('valid'))}."
            ),
            "blockers": blockers,
            "warnings": warnings,
            "evidence": [
                {
                    "id": "blinky.device_doctor",
                    "status": doctor_status.get("status"),
                    "summary": doctor_status.get("summary"),
                    "owner_panel": "Blinky",
                },
                {
                    "id": "blinky.export",
                    "status": "ok" if export_status.get("xml_exists") else "warning",
                    "summary": "LEDBlinky export files are visible." if export_status.get("xml_exists") else "LEDBlinky export files are incomplete.",
                    "owner_panel": "Blinky",
                },
            ],
            "next_action": blockers[0] if blockers else warnings[0] if warnings else "Run Roll Call or continue with LED orientation.",
            "owner_panel": "Blinky",
        }


def load_json_file(path: Path) -> Optional[Dict[str, Any]]:
    """Small test-friendly JSON reader used by clone-readiness checks."""
    try:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None
