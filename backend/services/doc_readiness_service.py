"""Doc appliance-readiness verdict builder.

Doc is the cabinet-level diagnostician. This service turns already-collected
health telemetry into a small, operator-facing readiness verdict without
owning repairs for other panels.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


DEPENDENCY_OWNERS = {
    "configured_root": "Doc",
    "manifest": "Doc",
    "launchbox": "LoRa",
    "plugin": "LoRa",
    "emulators": "Wiz",
    "roms": "LoRa",
    "bios": "Wiz",
}

DEPENDENCY_NEXT_ACTIONS = {
    "configured_root": "Set AA_DRIVE_ROOT to the cabinet root and restart Arcade Assistant.",
    "manifest": "Repair the cabinet manifest sanctioned paths before allowing writes.",
    "launchbox": "Open LoRa to validate LaunchBox library and launch routing.",
    "plugin": "Open LoRa if plugin-only LaunchBox bridge actions are needed.",
    "emulators": "Review the LaunchBox emulator inventory (Emulators.xml) and ensure each configured executable path points at an installed emulator.",
    "roms": "Open LoRa to review game library and ROM folder paths.",
    "bios": "Open Wiz to verify required BIOS files under LaunchBox\\Emulators\\bios before launching affected systems.",
}

SOURCE_OWNERS = {
    "performance": "Doc",
    "hardware": "Chuck",
    "system": "Doc",
    "dependency": "Doc",
    "led": "Blinky",
    "launchbox": "LoRa",
    "emulator": "Wiz",
    "voice": "Vicky",
    "score": "Sam",
    "gunner": "Gunner",
    "dewey": "Dewey",
}

SEVERITY_RANK = {
    "info": 0,
    "warning": 1,
    "warn": 1,
    "degraded": 1,
    "error": 2,
    "critical": 3,
    "blocked": 3,
}


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: Any, fallback: str = "") -> str:
    result = str(value or "").strip()
    return result or fallback


def _status_tier(status: Any) -> str:
    normalized = _text(status).lower()
    if normalized in {"ok", "ready", "healthy", "connected"}:
        return "ok"
    if normalized in {"warning", "warn", "degraded", "needs_repair", "attention"}:
        return "warning"
    if normalized in {"error", "critical", "blocked", "missing", "unavailable"}:
        return "error"
    return "warning" if normalized else "ok"


def _issue_severity(status: str) -> str:
    return "critical" if status == "error" else "warning"


def _severity_rank(value: Any) -> int:
    return SEVERITY_RANK.get(_text(value).lower(), 0)


def _owner_from_alert(alert: Dict[str, Any]) -> str:
    source = _text(alert.get("source")).lower()
    message = f"{alert.get('title', '')} {alert.get('message', '')}".lower()
    if "led" in message or source == "led":
        return "Blinky"
    if "launchbox" in message or source == "launchbox":
        return "LoRa"
    if "emulator" in message or "bios" in message or source == "emulator":
        return "Wiz"
    if "controller" in message or "usb" in message or "hardware" in source:
        return "Chuck"
    return SOURCE_OWNERS.get(source, "Doc")


class DocReadinessService:
    """Build Doc's read-only cabinet readiness payload."""

    def build(
        self,
        *,
        summary: Optional[Dict[str, Any]] = None,
        performance: Optional[Dict[str, Any]] = None,
        hardware: Optional[Dict[str, Any]] = None,
        alerts: Optional[List[Dict[str, Any]]] = None,
        gateway: Optional[Dict[str, Any]] = None,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        summary = summary or {}
        performance = performance or {}
        hardware = hardware or {}
        alerts = list(alerts or [])
        timestamp = timestamp or performance.get("timestamp") or summary.get("timestamp") or _iso_now()

        evidence: List[Dict[str, Any]] = []
        issues: List[Dict[str, Any]] = []

        evidence.append(
            {
                "id": "runtime.backend",
                "label": "Backend",
                "source": "runtime",
                "status": "ok",
                "summary": "FastAPI health route produced this readiness verdict.",
                "owner_panel": "Doc",
            }
        )
        if gateway:
            gateway_status = "ok" if gateway.get("fastapi", {}).get("connected") else _status_tier(gateway.get("status"))
            evidence.append(
                {
                    "id": "runtime.gateway",
                    "label": "Gateway",
                    "source": "runtime",
                    "status": gateway_status,
                    "summary": gateway.get("summary") or "Gateway state was supplied by the caller.",
                    "owner_panel": "Doc",
                }
            )

        self._add_dependency_evidence(summary, evidence, issues)
        self._add_performance_evidence(performance, evidence, issues)
        self._add_hardware_evidence(hardware, evidence, issues)
        self._add_alert_evidence(alerts, evidence, issues)

        issues.sort(key=lambda item: (-_severity_rank(item.get("severity")), item.get("owner_panel") or ""))
        blockers = [issue["problem"] for issue in issues if _severity_rank(issue.get("severity")) >= 2]
        warnings = [issue["problem"] for issue in issues if _severity_rank(issue.get("severity")) == 1]

        if blockers:
            status = "blocked"
        elif warnings:
            status = "degraded"
        else:
            status = "ready"

        primary_issue = issues[0] if issues else None
        owner_panel = primary_issue.get("owner_panel") if primary_issue else "Doc"
        next_action = (
            primary_issue.get("fix")
            if primary_issue
            else "Continue normal operation; no cabinet-level blockers are visible."
        )
        summary_text = self._build_summary(status, primary_issue, blockers, warnings)

        return {
            "status": status,
            "summary": summary_text,
            "blockers": blockers,
            "warnings": warnings,
            "evidence": evidence,
            "issues": issues,
            "next_action": next_action,
            "owner_panel": owner_panel or "Doc",
            "timestamp": timestamp,
        }

    def diagnosis_from_readiness(self, readiness: Dict[str, Any]) -> Dict[str, Any]:
        issues = list(readiness.get("issues") or [])
        status = readiness.get("status") or "ready"
        if status == "ready":
            legacy_status = "ok"
        elif status == "blocked":
            legacy_status = "critical"
        else:
            legacy_status = "degraded"

        panels: Dict[str, Dict[str, Any]] = {}
        for issue in issues:
            owner = issue.get("owner_panel") or "Doc"
            current = panels.setdefault(owner, {"status": "ok", "issues": 0})
            current["issues"] += 1
            if _severity_rank(issue.get("severity")) >= 2:
                current["status"] = "critical"
            elif current["status"] == "ok":
                current["status"] = "degraded"

        return {
            "status": legacy_status,
            "summary": readiness.get("summary"),
            "issues": issues,
            "issue_count": len(issues),
            "panels": panels,
            "readiness": readiness,
            "timestamp": readiness.get("timestamp") or _iso_now(),
        }

    def _add_dependency_evidence(
        self,
        summary: Dict[str, Any],
        evidence: List[Dict[str, Any]],
        issues: List[Dict[str, Any]],
    ) -> None:
        dependencies = summary.get("dependencies") or {}
        for key, check in dependencies.items():
            if not isinstance(check, dict):
                continue
            status = _status_tier(check.get("status"))
            owner = DEPENDENCY_OWNERS.get(key, "Doc")
            label = key.replace("_", " ").title()
            item = {
                "id": f"dependency.{key}",
                "label": label,
                "source": "dependency",
                "status": status,
                "summary": check.get("summary") or f"{label} status is {status}.",
                "detail": check.get("detail"),
                "owner_panel": owner,
            }
            evidence.append(item)
            if status in {"warning", "error"}:
                issues.append(
                    {
                        "id": item["id"],
                        "panel": owner,
                        "owner_panel": owner,
                        "severity": _issue_severity(status),
                        "problem": item["summary"],
                        "fix": DEPENDENCY_NEXT_ACTIONS.get(key, "Review this dependency in Doc."),
                        "evidence_id": item["id"],
                    }
                )

    def _add_performance_evidence(
        self,
        performance: Dict[str, Any],
        evidence: List[Dict[str, Any]],
        issues: List[Dict[str, Any]],
    ) -> None:
        cpu = performance.get("cpu", {}).get("percent")
        memory = performance.get("memory", {}).get("percent")
        disk = performance.get("disk", {}).get("percent")
        status = "ok"
        problem = None
        if isinstance(cpu, (int, float)) and cpu >= 95:
            status = "error"
            problem = f"CPU utilization is critically high at {cpu:.1f}%."
        elif isinstance(memory, (int, float)) and memory >= 95:
            status = "error"
            problem = f"Memory usage is critically high at {memory:.1f}%."
        elif isinstance(disk, (int, float)) and disk >= 95:
            status = "error"
            problem = f"Cabinet drive usage is critically high at {disk:.1f}%."
        elif isinstance(cpu, (int, float)) and cpu >= 85:
            status = "warning"
            problem = f"CPU utilization is high at {cpu:.1f}%."
        elif isinstance(memory, (int, float)) and memory >= 90:
            status = "warning"
            problem = f"Memory usage is high at {memory:.1f}%."
        elif isinstance(disk, (int, float)) and disk >= 90:
            status = "warning"
            problem = f"Cabinet drive usage is high at {disk:.1f}%."

        summary = "Performance telemetry is within appliance thresholds."
        if problem:
            summary = problem

        evidence.append(
            {
                "id": "system.performance",
                "label": "Performance",
                "source": "performance",
                "status": status,
                "summary": summary,
                "owner_panel": "Doc",
                "metrics": {"cpu_percent": cpu, "memory_percent": memory, "disk_percent": disk},
            }
        )
        if problem:
            issues.append(
                {
                    "id": "system.performance",
                    "panel": "Doc",
                    "owner_panel": "Doc",
                    "severity": _issue_severity(status),
                    "problem": problem,
                    "fix": "Review the Processes tab and close or restart the heavy workload.",
                    "evidence_id": "system.performance",
                }
            )

    def _add_hardware_evidence(
        self,
        hardware: Dict[str, Any],
        evidence: List[Dict[str, Any]],
        issues: List[Dict[str, Any]],
    ) -> None:
        status = _status_tier(hardware.get("status"))
        error = hardware.get("error")
        summary = error or "Hardware inventory is readable."
        evidence.append(
            {
                "id": "system.hardware",
                "label": "Hardware",
                "source": "hardware",
                "status": status,
                "summary": summary,
                "owner_panel": "Chuck" if status != "ok" else "Doc",
                "usb_backend": hardware.get("usb_backend"),
            }
        )
        if status != "ok":
            issues.append(
                {
                    "id": "system.hardware",
                    "panel": "Chuck",
                    "owner_panel": "Chuck",
                    "severity": _issue_severity(status),
                    "problem": summary,
                    "fix": "Open Chuck for cabinet input hardware triage, or check Windows USB state.",
                    "evidence_id": "system.hardware",
                }
            )

    def _add_alert_evidence(
        self,
        alerts: List[Dict[str, Any]],
        evidence: List[Dict[str, Any]],
        issues: List[Dict[str, Any]],
    ) -> None:
        evidence.append(
            {
                "id": "system.alerts",
                "label": "Active Alerts",
                "source": "alerts",
                "status": "warning" if alerts else "ok",
                "summary": f"{len(alerts)} active alert{'s' if len(alerts) != 1 else ''}.",
                "owner_panel": "Doc",
            }
        )
        for alert in alerts:
            severity = _text(alert.get("severity"), "warning").lower()
            owner = _owner_from_alert(alert)
            problem = alert.get("message") or alert.get("title") or "Active health alert"
            issues.append(
                {
                    "id": f"alert.{alert.get('id') or len(issues)}",
                    "panel": owner,
                    "owner_panel": owner,
                    "severity": "critical" if severity in {"critical", "error"} else "warning",
                    "problem": problem,
                    "fix": alert.get("action") or "Open Doc's Alerts tab for evidence and dismissal options.",
                    "evidence_id": "system.alerts",
                }
            )

    def _build_summary(
        self,
        status: str,
        primary_issue: Optional[Dict[str, Any]],
        blockers: List[str],
        warnings: List[str],
    ) -> str:
        if status == "ready":
            return "Cabinet readiness is ready. No cabinet-level blockers or warnings are visible in current telemetry."
        if status == "blocked":
            return (
                "Cabinet readiness is blocked. "
                f"Main issue: {primary_issue.get('problem') if primary_issue else blockers[0]}. "
                f"{len(blockers)} blocker{'s' if len(blockers) != 1 else ''} require attention."
            )
        return (
            "Cabinet readiness is degraded. "
            f"Main issue: {primary_issue.get('problem') if primary_issue else warnings[0]}. "
            f"{len(warnings)} warning{'s' if len(warnings) != 1 else ''} need review."
        )
