from __future__ import annotations

import os
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from backend.constants.drive_root import (
    get_aa_root,
    get_bios_root,
    get_console_roms_root,
    get_drive_root,
    get_manifest_path,
    get_emulators_root,
    get_launchbox_root,
    get_roms_root,
    paths_equivalent,
    relativize_runtime_path,
    resolve_drive_root_input,
    resolve_runtime_path,
)
from backend.models.emulator_config import EmulatorDefinition
from backend.routers.config_ops import log_change
from backend.services.cabinet_overview_service import CabinetOverviewService
from backend.services.controller_shared import reject_voice_write
from backend.services.doc_readiness_service import DocReadinessService
from backend.services.emulator_detector import EmulatorDetector
from backend.services.launchbox_emulator_inventory import (
    classify_emulator_definitions,
    collect_visible_emulator_usage,
)
from backend.services.launchbox_plugin_client import get_plugin_client
from backend.services.prime_time_readiness import PrimeTimeProofLedger
from backend.services.system_health import health_service


def _is_wsl() -> bool:
    try:
        if platform.system().lower() != "linux":
            return False
        with open("/proc/version", "r", encoding="utf-8") as f:
            data = f.read().lower()
            return "microsoft" in data or "wsl" in data
    except Exception:
        return False


def _get_vault_status() -> dict:
    """Report DPAPI vault state without exposing secret values."""
    import os

    tier1_keys = [
        "SUPABASE_URL",
        "SUPABASE_ANON_KEY",
        "AA_PROVISIONING_TOKEN",
        "AA_SERVICE_TOKEN",
    ]
    loaded_keys = [
        k for k in tier1_keys
        if os.environ.get(k) not in (None, "", "VAULT_MANAGED")
    ]
    vault_path = get_aa_root() / "credentials.dat"

    if not vault_path.exists():
        return {
            "status": "env_only" if loaded_keys else "missing_optional",
            "required_for_v1": False,
            "secrets_active": len(loaded_keys),
            "path": str(vault_path),
            "detail": (
                "DPAPI vault is optional on this build; runtime is using .env Tier 1 secrets."
                if loaded_keys
                else "DPAPI vault is optional on this build, but no Tier 1 secrets are currently active."
            ),
        }

    return {
        "status": "loaded" if loaded_keys else "present_not_loaded",
        "required_for_v1": False,
        "secrets_active": len(loaded_keys),
        "path": str(vault_path),
    }


def _require_mutation_headers(request: Request) -> None:
    scope = request.headers.get("x-scope")
    if not scope or scope.lower() != "state":
        raise HTTPException(status_code=400, detail="x-scope=state required for this operation")
    device_id = request.headers.get("x-device-id")
    if not device_id:
        raise HTTPException(status_code=400, detail="x-device-id header required")
    panel = request.headers.get("x-panel")
    if not panel or panel.lower() != "doc":
        raise HTTPException(status_code=403, detail="x-panel must be 'doc' for Doc panel actions")


def _path_exists(path: Optional[Path]) -> bool:
    try:
        return path is not None and "<AA_DRIVE_ROOT" not in str(path) and path.exists()
    except Exception:
        return False


def _path_has_entries(path: Optional[Path]) -> bool:
    if not _path_exists(path):
        return False
    try:
        next(path.iterdir())
        return True
    except StopIteration:
        return False
    except Exception:
        return False


def _status_rank(status: str) -> int:
    return {"ok": 0, "warning": 1, "error": 2}.get((status or "").lower(), 1)


def _merge_status(*statuses: str) -> str:
    if not statuses:
        return "warning"
    ranked = max(_status_rank(status) for status in statuses)
    return {0: "ok", 1: "warning", 2: "error"}[ranked]


def _trim_names(values: List[str], limit: int = 3) -> List[str]:
    trimmed = []
    seen = set()
    for value in values:
        text = str(value or "").strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        trimmed.append(text)
        if len(trimmed) >= limit:
            break
    return trimmed


def _check_payload(status: str, summary: str, detail: Optional[str] = None, **extra: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "status": status,
        "summary": summary,
    }
    if detail:
        payload["detail"] = detail
    payload.update(extra)
    return payload


def _dependency_path_label(path: Optional[Path | str], drive_root: Optional[Path]) -> Optional[str]:
    """Return clone-safe runtime path labels for Doc dependency payloads."""
    if path is None:
        return None
    target = Path(path)
    if drive_root is None:
        return str(target)
    return str(relativize_runtime_path(target, drive_root))


def _resolved_drive_root(request: Request) -> Optional[Path]:
    state_root = getattr(request.app.state, "drive_root", None)
    if isinstance(state_root, Path) and _path_exists(state_root):
        return state_root
    if state_root is not None:
        try:
            candidate = Path(state_root)
            if _path_exists(candidate):
                return candidate
        except Exception:
            pass

    return resolve_drive_root_input(os.getenv("AA_DRIVE_ROOT", "").strip())


def _resolve_emulator_path(
    emulator: EmulatorDefinition,
    drive_root: Path,
    launchbox_root: Path,
) -> Optional[Path]:
    resolved = resolve_runtime_path(
        emulator.executable_path,
        drive_root=drive_root,
        base=launchbox_root,
    )
    if resolved is not None:
        return resolved

    try:
        return emulator.resolve_path(launchbox_root)
    except Exception:
        return None


def _build_dependency_checks(request: Request) -> Dict[str, Any]:
    # TODO(panel-v2): surface Supabase health here (audit Issue #4). The backend
    # already has backend/routers/supabase_health.py with /api/supabase/health;
    # add a supabase dependency check to this payload so a Supabase outage shows
    # up in Doc's dependency cards instead of only failing downstream personas.
    drive_root_env = os.getenv("AA_DRIVE_ROOT", "").strip()
    drive_root = _resolved_drive_root(request)
    manifest = getattr(request.app.state, "manifest", {}) or {}
    startup_errors = list(getattr(request.app.state, "startup_errors", []) or [])
    write_block_reason = getattr(request.app.state, "write_block_reason", None)

    manifest_path = get_manifest_path() if drive_root is not None else None
    manifest_exists = _path_exists(manifest_path)
    sanctioned_paths = manifest.get("sanctioned_paths") or []
    manifest_drive_root = str(manifest.get("drive_root") or "").strip()

    if not drive_root_env:
        configured_root = _check_payload(
            "error",
            "AA_DRIVE_ROOT is not configured.",
            "Doc cannot validate cabinet storage until a configured root is set.",
        )
    elif not _path_exists(drive_root):
        configured_root = _check_payload(
            "error",
            "Configured cabinet root is unreachable.",
            "Expected cabinet root from AA_DRIVE_ROOT is unreachable.",
            path="AA_DRIVE_ROOT",
        )
    else:
        drive_root_label = _dependency_path_label(drive_root, drive_root)
        configured_root = _check_payload(
            "ok",
            "Configured cabinet root is reachable.",
            drive_root_label,
            path=drive_root_label,
        )

    if not _path_exists(drive_root):
        manifest_check = _check_payload(
            "error",
            "Manifest cannot be validated until the configured root is reachable.",
        )
    elif not manifest_exists:
        manifest_label = _dependency_path_label(manifest_path, drive_root)
        manifest_check = _check_payload(
            "error",
            "Cabinet manifest is missing.",
            f"Expected manifest at {manifest_label}",
            path=manifest_label,
        )
    elif not sanctioned_paths:
        manifest_check = _check_payload(
            "error",
            "Manifest is loaded but sanctioned paths are empty.",
            "Update .aa/manifest.json with the cabinet paths Doc is allowed to validate.",
        )
    elif drive_root_env and manifest_drive_root and not paths_equivalent(manifest_drive_root, drive_root_env):
        manifest_check = _check_payload(
            "error",
            "Manifest drive root does not match AA_DRIVE_ROOT.",
            (
                "Manifest: "
                f"{_dependency_path_label(manifest_drive_root, drive_root)} | Environment: "
                f"{_dependency_path_label(drive_root_env, drive_root)}"
            ),
        )
    else:
        manifest_label = _dependency_path_label(manifest_path, drive_root)
        manifest_check = _check_payload(
            "ok",
            f"Manifest loaded with {len(sanctioned_paths)} sanctioned paths.",
            manifest_label,
            path=manifest_label,
        )

    if not _path_exists(drive_root):
        launchbox_check = _check_payload(
            "error",
            "LaunchBox cannot be validated until the configured root is reachable.",
        )
        launchbox_root = None
    else:
        launchbox_root = get_launchbox_root(drive_root)
        platforms_dir = launchbox_root / "Data" / "Platforms"
        emulators_xml = launchbox_root / "Data" / "Emulators.xml"
        platform_xml_count = len(list(platforms_dir.glob("*.xml"))) if platforms_dir.exists() else 0

        if not launchbox_root.exists():
            launchbox_label = _dependency_path_label(launchbox_root, drive_root)
            launchbox_check = _check_payload(
                "error",
                "LaunchBox folder is missing.",
                launchbox_label,
                path=launchbox_label,
            )
        elif not (launchbox_root / "LaunchBox.exe").exists():
            launchbox_exe_label = _dependency_path_label(launchbox_root / "LaunchBox.exe", drive_root)
            launchbox_check = _check_payload(
                "error",
                "LaunchBox.exe is missing.",
                launchbox_exe_label,
                path=launchbox_exe_label,
            )
        elif not platforms_dir.exists():
            platforms_label = _dependency_path_label(platforms_dir, drive_root)
            launchbox_check = _check_payload(
                "error",
                "LaunchBox platform XMLs are missing.",
                platforms_label,
                path=platforms_label,
            )
        elif not emulators_xml.exists():
            launchbox_label = _dependency_path_label(launchbox_root, drive_root)
            platforms_label = _dependency_path_label(platforms_dir, drive_root)
            launchbox_check = _check_payload(
                "warning",
                "LaunchBox is installed, but Emulators.xml is missing.",
                f"{platform_xml_count} platform XMLs detected in {platforms_label}",
                path=launchbox_label,
            )
        else:
            launchbox_label = _dependency_path_label(launchbox_root, drive_root)
            launchbox_check = _check_payload(
                "ok",
                "LaunchBox installation looks healthy.",
                f"{platform_xml_count} platform XMLs and Emulators.xml detected.",
                path=launchbox_label,
                platform_xml_count=platform_xml_count,
            )

    plugin_detail = None
    try:
        plugin_client = get_plugin_client()
        plugin_available = plugin_client.is_available()
        plugin_url = plugin_client.base_url
    except Exception as exc:
        plugin_available = False
        plugin_url = None
        plugin_detail = str(exc)

    plugin_check = _check_payload(
        "ok",
        (
            "LaunchBox plugin bridge is responding."
            if plugin_available
            else "Optional LaunchBox plugin bridge is offline."
        ),
        plugin_detail or (
            f"Bridge endpoint: {plugin_url}"
            if plugin_available
            else "Core LaunchBox browsing and fallback launch routes remain available; plugin-only features such as native bridge actions stay unavailable."
        ),
        url=plugin_url,
        available=plugin_available,
        required_for_v1=False,
    )

    if not _path_exists(drive_root):
        emulators_check = _check_payload(
            "error",
            "Emulator paths cannot be validated until the configured root is reachable.",
        )
    else:
        launchbox_root = launchbox_root or get_launchbox_root(drive_root)
        emulators_root = get_emulators_root(drive_root)
        emulator_config = EmulatorDetector.get_or_detect_config()
        emulator_defs = list((emulator_config.emulators or {}).values())

        if emulator_defs:
            usage = collect_visible_emulator_usage(launchbox_root / "Data" / "Platforms")
            inventory = classify_emulator_definitions(
                emulator_defs,
                usage,
                lambda emulator: _resolve_emulator_path(emulator, drive_root, launchbox_root),
            )
            valid_count = inventory["active_valid_count"]
            total_count = inventory["active_configured_count"]
            missing_count = inventory["active_missing_count"]
            missing_titles = [item["title"] for item in inventory["active_missing"]]
            unknown_ids = inventory["active_unknown_ids"]
            status = inventory["status"]
            detail_parts = []
            if missing_titles:
                detail_parts.append(f"Missing active paths: {', '.join(_trim_names(missing_titles))}.")
            if unknown_ids:
                detail_parts.append(
                    f"{len(unknown_ids)} active emulator reference(s) have no Emulators.xml definition."
                )
            if inventory["dormant_configured_count"]:
                detail_parts.append(
                    f"{inventory['dormant_configured_count']} dormant donor definitions are tracked separately."
                )
            if not detail_parts:
                detail_parts.append("Every emulator used by a visible, non-broken game resolved successfully.")
            emulators_check = _check_payload(
                status,
                f"{valid_count}/{total_count} active emulator paths validated.",
                " ".join(detail_parts),
                configured_count=total_count,
                valid_count=valid_count,
                missing_count=missing_count,
                missing_examples=_trim_names(missing_titles),
                active_reference_count=inventory["active_reference_count"],
                unknown_active_ids=unknown_ids,
                dormant_configured_count=inventory["dormant_configured_count"],
                dormant_missing_count=inventory["dormant_missing_count"],
                dormant_missing_examples=inventory["dormant_missing_examples"],
                inventory_errors=inventory["inventory_errors"],
                path=_dependency_path_label(emulators_root, drive_root),
                coverage_scope="visible_non_broken_games",
                required_for_v1=True,
            )
        elif emulators_root.exists():
            emulators_check = _check_payload(
                "warning",
                "Emulators root exists, but no configured emulator definitions were detected.",
                "Doc can confirm the folder exists, but it cannot validate per-emulator executables until LaunchBox Emulators.xml or saved emulator_paths.json is available.",
                path=_dependency_path_label(emulators_root, drive_root),
            )
        else:
            emulators_label = _dependency_path_label(emulators_root, drive_root)
            emulators_check = _check_payload(
                "error",
                "Emulators root is missing.",
                emulators_label,
                path=emulators_label,
            )

    if not _path_exists(drive_root):
        roms_check = _check_payload(
            "error",
            "ROM folders cannot be validated until the configured root is reachable.",
        )
    else:
        roms_root = get_roms_root(drive_root)
        console_roms_root = get_console_roms_root(drive_root)
        mame_roms_root = roms_root / "MAME"
        present_labels = [
            label
            for label, path in (
                ("Arcade ROM root", roms_root),
                ("MAME ROM set", mame_roms_root),
                ("Console ROM root", console_roms_root),
            )
            if path.exists()
        ]

        if roms_root.exists() and mame_roms_root.exists() and console_roms_root.exists():
            roms_check = _check_payload(
                "ok",
                "ROM folder structure looks healthy.",
                "Arcade, MAME, and console ROM roots are present.",
                path=_dependency_path_label(roms_root, drive_root),
            )
        elif present_labels:
            roms_check = _check_payload(
                "warning",
                "ROM folder structure is only partially present.",
                f"Present: {', '.join(present_labels)}",
                path=_dependency_path_label(roms_root, drive_root),
            )
        else:
            roms_label = _dependency_path_label(roms_root, drive_root)
            roms_check = _check_payload(
                "error",
                "ROM folders are missing.",
                roms_label,
                path=roms_label,
            )

    if not _path_exists(drive_root):
        bios_check = _check_payload(
            "error",
            "BIOS folders cannot be validated until the configured root is reachable.",
        )
    else:
        bios_root = get_bios_root(drive_root)
        system_bios_root = bios_root / "system"
        bios_has_entries = _path_has_entries(bios_root)
        system_bios_has_entries = _path_has_entries(system_bios_root)

        if system_bios_root.exists() and system_bios_has_entries:
            system_bios_label = _dependency_path_label(system_bios_root, drive_root)
            bios_check = _check_payload(
                "ok",
                "BIOS folder is present.",
                f"System BIOS files detected in {system_bios_label}",
                path=system_bios_label,
            )
        elif bios_root.exists() and bios_has_entries:
            bios_label = _dependency_path_label(bios_root, drive_root)
            system_bios_label = _dependency_path_label(system_bios_root, drive_root)
            bios_check = _check_payload(
                "warning",
                "BIOS files exist, but the expected system BIOS folder is incomplete.",
                f"Expected cabinet BIOS folder: {system_bios_label}",
                path=bios_label,
            )
        elif bios_root.exists():
            bios_label = _dependency_path_label(bios_root, drive_root)
            bios_check = _check_payload(
                "warning",
                "BIOS folder is present but appears empty.",
                bios_label,
                path=bios_label,
            )
        else:
            bios_label = _dependency_path_label(bios_root, drive_root)
            bios_check = _check_payload(
                "error",
                "BIOS folder is missing.",
                bios_label,
                path=bios_label,
            )

    checks = {
        "configured_root": configured_root,
        "manifest": manifest_check,
        "launchbox": launchbox_check,
        "plugin": plugin_check,
        "emulators": emulators_check,
        "roms": roms_check,
        "bios": bios_check,
    }

    overview_status = _merge_status(*(check["status"] for check in checks.values()))
    overview = {
        "status": overview_status,
        "ok_count": sum(1 for check in checks.values() if check["status"] == "ok"),
        "warning_count": sum(1 for check in checks.values() if check["status"] == "warning"),
        "error_count": sum(1 for check in checks.values() if check["status"] == "error"),
        "startup_errors": startup_errors,
        "write_block_reason": write_block_reason,
    }

    return {
        "checks": checks,
        "overview": overview,
    }


def _build_summary_payload(request: Request, hardware_status: Dict[str, Any], timestamp: str) -> Dict[str, Any]:
    drive_root: Path = request.app.state.drive_root
    manifest = request.app.state.manifest or {}
    policies = request.app.state.policies or {}
    manifest_path = get_manifest_path()
    policies_path = get_aa_root() / "policies.json"
    sanctioned_paths = manifest.get("sanctioned_paths", [])
    active_policy_contract = bool(manifest_path.exists() and sanctioned_paths)
    dependency_snapshot = _build_dependency_checks(request)
    stt_provider = _resolve_stt_provider()
    return {
        "status": "ok",
        "timestamp": timestamp,
        "drive_root": str(drive_root),
        "manifest_exists": manifest_path.exists(),
        "policies_exists": active_policy_contract,
        "policy_contract": {
            "status": "ok" if active_policy_contract else "error",
            "active_source": "manifest_sanctioned_paths",
            "legacy_config_policies_exists": policies_path.exists(),
            "legacy_config_policies_required_for_runtime": False,
            "sanctioned_paths_ready": bool(sanctioned_paths),
            "detail": (
                "Active runtime write policy is enforced by .aa/manifest.json sanctioned_paths."
                if active_policy_contract
                else "Active runtime write policy is not ready because .aa/manifest.json sanctioned_paths is empty or missing."
            ),
        },
        "sanctioned_paths": sanctioned_paths,
        "sanctioned_paths_count": len(sanctioned_paths),
        "emulators": list(policies.keys()),
        "backup_on_write": request.app.state.backup_on_write,
        "dry_run_default": request.app.state.dry_run_default,
        "platform": platform.system(),
        "wsl": _is_wsl(),
        "usb_backend": hardware_status.get("usb_backend"),
        "hardware_status": hardware_status,
        "vault_status": _get_vault_status(),
        "writes_allowed": bool(getattr(request.app.state, "writes_allowed", False)),
        "write_block_reason": getattr(request.app.state, "write_block_reason", None),
        "startup_errors": list(getattr(request.app.state, "startup_errors", []) or []),
        "dependencies": dependency_snapshot["checks"],
        "dependency_overview": dependency_snapshot["overview"],
        "stt_configured": stt_provider != "unconfigured",
        "stt_provider": stt_provider,
        "stt_model": os.getenv("STT_MODEL") or os.getenv("WHISPER_MODEL") or "whisper-1",
        "tts_usage": None,
        "llm_provider": "gemini",
    }


async def build_doc_readiness_payload(request: Request) -> Dict[str, Any]:
    performance = health_service.collect_performance_snapshot(request.app.state)
    hardware = health_service.collect_hardware()
    summary = _build_summary_payload(request, hardware, performance["timestamp"])
    drive_root: Path = request.app.state.drive_root
    alerts = health_service.get_active_alerts(drive_root, performance, hardware)
    return DocReadinessService().build(
        summary=summary,
        performance=performance,
        hardware=hardware,
        alerts=alerts,
        timestamp=performance.get("timestamp"),
    )


def _resolve_stt_provider() -> str:
    configured_provider = (os.getenv("STT_PROVIDER") or "").strip().lower()
    if configured_provider in {"whisper", "whisper_openai", "openai_whisper"}:
        configured_provider = "openai"
    if configured_provider:
        if configured_provider == "openai" and _has_openai_stt_credentials():
            return "openai"
        if configured_provider == "deepgram" and os.getenv("DEEPGRAM_API_KEY"):
            return "deepgram"
        if configured_provider == "local" and os.getenv("WHISPER_LOCAL"):
            return "local"
        return "unconfigured"
    if os.getenv("DEEPGRAM_API_KEY"):
        return "deepgram"
    if os.getenv("WHISPER_LOCAL"):
        return "local"
    if _has_openai_stt_credentials():
        return "openai"
    return "unconfigured"


def _has_openai_stt_credentials() -> bool:
    return bool(
        os.getenv("OPENAI_API_KEY")
        or os.getenv("WHISPER_API_KEY")
        or (
            os.getenv("SUPABASE_URL")
            and (os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY"))
            and (os.getenv("AA_DEVICE_TOKEN") or os.getenv("AA_SERVICE_TOKEN"))
            and (os.getenv("AA_DEVICE_ID") or os.getenv("AA_CABINET_ID"))
        )
    )


def _log_health_action(
    request: Request,
    target_suffix: str,
    payload: Dict[str, Any],
    result: str = "recorded",
) -> None:
    drive_root: Optional[Path] = getattr(request.app.state, "drive_root", None)
    if not drive_root:
        return
    log_change(
        request,
        drive_root,
        f"health/{target_suffix}",
        "state",
        payload,
        backup_path=None,
        result=result,
    )


router = APIRouter()


def _startup_elapsed_s(request: Request) -> Optional[int]:
    started_at = getattr(request.app.state, "startup_started_at", None)
    if not started_at:
        return None
    try:
        return max(0, int(time.time() - float(started_at)))
    except Exception:
        return None


def _startup_warnings(request: Request) -> List[Dict[str, Any]]:
    """Return non-fatal startup warnings safe for the gateway health poll.

    Edge case: older app states and focused tests may not define the attribute,
    so non-list values are treated as no warnings instead of failing /health.
    """
    warnings = getattr(request.app.state, "startup_warnings", [])
    if not isinstance(warnings, list):
        return []
    return warnings


def _startup_library(request: Request) -> Dict[str, Any]:
    """Return the current LaunchBox library readiness without doing I/O."""
    library = getattr(request.app.state, "startup_library", None)
    default = {
        "loaded": False,
        "game_count": 0,
        "platform_count": 0,
        "source": "unknown",
        "cache_source": "unknown",
        "mock_data": False,
    }
    if not isinstance(library, dict):
        return default
    return {**default, **library}


def _startup_services(request: Request) -> Dict[str, str]:
    """Return the latest startup service states as health-safe strings."""
    services = getattr(request.app.state, "startup_services", None)
    if not isinstance(services, dict):
        return {}
    return {str(key): str(value) for key, value in services.items()}


def _startup_health_fields(request: Request) -> Dict[str, Any]:
    """Build the common startup fields included in every /health state."""
    return {
        "warmup_progress": str(
            getattr(request.app.state, "warmup_progress", None)
            or "Starting local services."
        ),
        "library": _startup_library(request),
        "services": _startup_services(request),
        "startup_elapsed_s": _startup_elapsed_s(request),
    }


def _build_lightweight_health_payload(request: Request, timestamp: str) -> Dict[str, Any]:
    """Return fast root /health fields without Doc's deep diagnostics."""
    drive_root = getattr(request.app.state, "drive_root", None)
    manifest = getattr(request.app.state, "manifest", {}) or {}
    policies = getattr(request.app.state, "policies", {}) or {}
    sanctioned_paths = manifest.get("sanctioned_paths", [])
    manifest_path = get_manifest_path()
    policies_path = get_aa_root() / "policies.json"
    active_policy_contract = bool(manifest_path.exists() and sanctioned_paths)
    stt_provider = _resolve_stt_provider()

    return {
        "status": "ok",
        "timestamp": timestamp,
        "drive_root": str(drive_root) if drive_root is not None else str(get_drive_root()),
        "manifest_exists": manifest_path.exists(),
        "policies_exists": active_policy_contract,
        "policy_contract": {
            "status": "ok" if active_policy_contract else "error",
            "active_source": "manifest_sanctioned_paths",
            "legacy_config_policies_exists": policies_path.exists(),
            "legacy_config_policies_required_for_runtime": False,
            "sanctioned_paths_ready": bool(sanctioned_paths),
        },
        "sanctioned_paths_count": len(sanctioned_paths),
        "emulators": list(policies.keys()),
        "backup_on_write": bool(getattr(request.app.state, "backup_on_write", False)),
        "dry_run_default": bool(getattr(request.app.state, "dry_run_default", False)),
        "platform": platform.system(),
        "wsl": _is_wsl(),
        "writes_allowed": bool(getattr(request.app.state, "writes_allowed", False)),
        "write_block_reason": getattr(request.app.state, "write_block_reason", None),
        "startup_errors": list(getattr(request.app.state, "startup_errors", []) or []),
        "stt_configured": stt_provider != "unconfigured",
        "stt_provider": stt_provider,
        "stt_model": os.getenv("STT_MODEL") or os.getenv("WHISPER_MODEL") or "whisper-1",
        "tts_usage": None,
        "llm_provider": "gemini",
    }


@router.get("")
async def health_check(request: Request):
    ready = bool(getattr(request.app.state, "ready", False))
    startup_status = getattr(request.app.state, "startup_status", None)
    startup_error = getattr(request.app.state, "startup_error", None)
    startup_warnings = _startup_warnings(request)
    startup_fields = _startup_health_fields(request)
    timestamp = datetime.now().isoformat()

    if startup_error and not ready:
        return JSONResponse(content={
            "status": "error",
            "ready": False,
            "startup_error": str(startup_error),
            "startup_warnings": startup_warnings,
            **startup_fields,
            "timestamp": timestamp,
        })

    if not ready:
        return JSONResponse(content={
            "status": startup_status or "warming_up",
            "ready": False,
            "startup_warnings": startup_warnings,
            **startup_fields,
            "timestamp": timestamp,
        })

    # WHY: /health is polled by the gateway and StartupGate. Deep Doc
    # diagnostics can take several seconds and made a ready backend look
    # disconnected; keep root health cheap and use /health/summary for detail.
    payload = _build_lightweight_health_payload(request, timestamp)
    payload["ready"] = True
    payload["startup_warnings"] = startup_warnings
    payload.update(startup_fields)
    return JSONResponse(content=payload)


@router.get("/summary")
async def health_summary(request: Request):
    performance = health_service.collect_performance_snapshot(request.app.state)
    hardware = health_service.collect_hardware()
    return _build_summary_payload(request, hardware, performance["timestamp"])


@router.get("/appliance-readiness")
async def health_appliance_readiness(request: Request):
    return await build_doc_readiness_payload(request)


@router.get("/cabinet-overview")
async def health_cabinet_overview(request: Request):
    """Return Doc's read-only nine-panel cabinet overview."""
    drive_root: Path = request.app.state.drive_root
    doc_readiness = await build_doc_readiness_payload(request)
    return await CabinetOverviewService().build(
        drive_root,
        doc_readiness=doc_readiness,
        app_state=request.app.state,
    )


def _prime_time_ledger(request: Request) -> PrimeTimeProofLedger:
    return PrimeTimeProofLedger(get_aa_root().parent, request.app.state.drive_root)


@router.get("/proofs")
async def health_proofs(request: Request):
    ledger = _prime_time_ledger(request)
    return {"context": ledger.context(), **ledger.load(), "path": str(ledger.path)}


@router.post("/proofs")
async def health_record_proof(request: Request, payload: Dict[str, Any] = Body(...)):
    _require_mutation_headers(request)
    if request.headers.get("x-confirm-physical", "").strip().lower() != "true":
        raise HTTPException(status_code=400, detail="x-confirm-physical=true required")
    ledger = _prime_time_ledger(request)
    context = ledger.context()
    if request.headers.get("x-device-id") != context["cabinet_id"]:
        raise HTTPException(status_code=409, detail="x-device-id does not match this cabinet")
    try:
        receipt = ledger.record(
            panel=str(payload.get("panel") or ""),
            test_id=str(payload.get("test_id") or ""),
            passed=payload.get("passed") is True,
            performed_by=str(payload.get("performed_by") or ""),
            notes=str(payload.get("notes") or ""),
            evidence=payload.get("evidence") if isinstance(payload.get("evidence"), dict) else {},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"recorded": True, "receipt": receipt}


@router.get("/release-readiness")
async def health_release_readiness(request: Request):
    drive_root: Path = request.app.state.drive_root
    doc_readiness = await build_doc_readiness_payload(request)
    overview = await CabinetOverviewService().build(
        drive_root,
        doc_readiness=doc_readiness,
        app_state=request.app.state,
    )
    return _prime_time_ledger(request).report(overview)


@router.get("/performance")
async def health_performance(request: Request):
    return health_service.collect_performance_snapshot(request.app.state)


@router.get("/performance/timeseries")
async def health_performance_timeseries(request: Request):
    return {"samples": health_service.get_performance_timeseries(request.app.state)}


@router.get("/processes")
async def health_processes():
    return health_service.collect_processes()


@router.get("/hardware")
async def health_hardware():
    return health_service.collect_hardware()


@router.get("/alerts/active")
async def health_alerts_active(request: Request):
    performance = health_service.collect_performance_snapshot(request.app.state)
    hardware = health_service.collect_hardware()
    drive_root: Path = request.app.state.drive_root
    alerts = health_service.get_active_alerts(drive_root, performance, hardware)
    return {
        "alerts": alerts,
        "timestamp": performance.get("timestamp"),
        "performance": performance,
        "hardware": hardware,
    }


@router.get("/alerts/history")
async def health_alerts_history(request: Request):
    drive_root: Path = request.app.state.drive_root
    return {"alerts": health_service.get_alert_history(drive_root)}


@router.post("/alerts/{alert_id}/dismiss")
async def dismiss_alert(alert_id: str, request: Request, payload: Dict[str, Any] = Body(default_factory=dict)):
    _require_mutation_headers(request)
    reject_voice_write(request, "doc.alert_dismiss")
    drive_root: Path = request.app.state.drive_root
    reason = payload.get("reason")
    result = health_service.dismiss_alert(drive_root, alert_id, reason)
    _log_health_action(request, f"alerts/{alert_id}/dismiss", {"reason": reason}, result="dismissed")
    return result


@router.post("/actions/optimize")
async def optimize_action(request: Request, payload: Dict[str, Any] = Body(default_factory=dict)):
    _require_mutation_headers(request)
    reject_voice_write(request, "doc.optimize")
    action_payload = {"action": "optimize", "parameters": payload or {}}
    _log_health_action(request, "actions/optimize", action_payload, result="queued")
    return {
        "status": "queued",
        "message": "Optimization request recorded",
        "action": action_payload,
    }


@router.get("/diagnose")
async def diagnose_all(request: Request):
    """
    Unified diagnostic endpoint - "What's wrong?".

    The appliance-grade path is backed by DocReadinessService so Doc's
    diagnosis matches the readiness verdict instead of rechecking stale legacy
    config paths.
    """
    readiness = await build_doc_readiness_payload(request)
    return DocReadinessService().diagnosis_from_readiness(readiness)
