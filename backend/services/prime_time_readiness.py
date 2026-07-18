"""Prime-time proof ledger and release gate for the physical cabinet."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional


REQUIRED_PANEL_PROOFS: Dict[str, List[str]] = {
    "doc": [],
    "chuck": ["controller_mame_gameplay"],
    "wiz": ["console_emulator_gameplay"],
    "lora": ["launchbox_artwork_launch"],
    "blinky": ["led_guided_calibration"],
    "dewey": ["knowledge_media_voice"],
    "sam": ["mame_live_score", "tournament_flow"],
    "vicky": ["microphone_stt_tts"],
    "gunner": ["lightgun_gameplay"],
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_parts(parts: Iterable[bytes]) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part)
        digest.update(b"\0")
    return digest.hexdigest()


def _safe_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        return b"<missing>"


def _git_bytes(repo_root: Path, *args: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=repo_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=20,
        )
        return result.stdout if result.returncode == 0 else b""
    except (OSError, subprocess.SubprocessError):
        return b""


def _code_fingerprint(repo_root: Path) -> tuple[str, str]:
    head = _git_bytes(repo_root, "rev-parse", "HEAD").decode("ascii", errors="ignore").strip()
    diff = _git_bytes(repo_root, "diff", "--binary", "HEAD", "--")
    untracked_raw = _git_bytes(repo_root, "ls-files", "--others", "--exclude-standard", "-z")
    parts = [head.encode("ascii", errors="ignore"), diff]
    for raw_name in sorted(item for item in untracked_raw.split(b"\0") if item):
        relative = raw_name.decode("utf-8", errors="surrogateescape")
        parts.extend((raw_name, _safe_bytes(repo_root / relative)))
    if not head and not diff and not untracked_raw:
        parts.extend(_safe_bytes(path) for path in sorted(repo_root.rglob("*.py")))
    return head or "uncommitted", _sha256_parts(parts)


def _cabinet_id(identity_root: Path) -> str:
    configured = str(os.getenv("AA_DEVICE_ID") or os.getenv("AA_CABINET_ID") or "").strip()
    if configured:
        return configured
    candidates = (
        identity_root / ".aa" / "cabinet.json",
        identity_root / ".aa" / "device.json",
        identity_root / ".aa" / "state" / "cabinet_id.json",
    )
    for path in candidates:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        for key in ("cabinet_id", "device_id", "id"):
            value = str(payload.get(key) or "").strip()
            if value:
                return value
    return "unknown"


def current_release_context(identity_root: Path, drive_root: Path) -> Dict[str, str]:
    identity_root = Path(identity_root)
    drive_root = Path(drive_root)
    commit, code_fingerprint = _code_fingerprint(identity_root)
    cabinet_id = _cabinet_id(identity_root)
    config_paths = (
        identity_root / ".aa" / "manifest.json",
        drive_root / "config" / "launchers.json",
        drive_root / "LaunchBox" / "Data" / "Emulators.xml",
        identity_root / ".aa" / "state" / "launchbox_emulator_repair.json",
    )
    config_fingerprint = _sha256_parts(
        part
        for path in config_paths
        for part in (str(path).encode("utf-8"), _safe_bytes(path))
    )
    device_fingerprint = _sha256_parts(
        [cabinet_id.encode("utf-8"), platform.node().lower().encode("utf-8")]
    )
    return {
        "commit": commit,
        "code_fingerprint": code_fingerprint,
        "cabinet_id": cabinet_id,
        "config_fingerprint": config_fingerprint,
        "device_fingerprint": device_fingerprint,
    }


class PrimeTimeProofLedger:
    def __init__(self, identity_root: Path, drive_root: Path):
        self.identity_root = Path(identity_root)
        self.drive_root = Path(drive_root)
        self.path = self.identity_root / ".aa" / "state" / "prime_time" / "proof_ledger.json"

    def context(self) -> Dict[str, str]:
        return current_release_context(self.identity_root, self.drive_root)

    def load(self) -> Dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("receipts"), list):
                return payload
        except (OSError, ValueError, TypeError):
            pass
        return {"version": 1, "receipts": []}

    def record(
        self,
        *,
        panel: str,
        test_id: str,
        passed: bool,
        performed_by: str,
        notes: str,
        evidence: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        normalized_panel = str(panel or "").strip().lower()
        normalized_test = str(test_id or "").strip().lower()
        if normalized_panel not in REQUIRED_PANEL_PROOFS:
            raise ValueError("Unknown cabinet panel")
        if normalized_test not in REQUIRED_PANEL_PROOFS[normalized_panel]:
            raise ValueError("Unknown physical proof for this panel")
        operator = str(performed_by or "").strip()[:128]
        detail = str(notes or "").strip()[:2000]
        if not operator or not detail:
            raise ValueError("performed_by and notes are required")

        context = self.context()
        receipt = {
            "receipt_id": hashlib.sha256(
                f"{normalized_panel}|{normalized_test}|{_now()}".encode("utf-8")
            ).hexdigest()[:24],
            "panel": normalized_panel,
            "test_id": normalized_test,
            "passed": bool(passed),
            "performed_by": operator,
            "notes": detail,
            "evidence": dict(evidence or {}),
            "recorded_at": _now(),
            "context": context,
        }
        ledger = self.load()
        receipts = list(ledger.get("receipts") or [])
        receipts.append(receipt)
        ledger = {"version": 1, "updated_at": _now(), "receipts": receipts[-500:]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
        os.replace(temp_path, self.path)
        return receipt

    def report(self, overview: Mapping[str, Any]) -> Dict[str, Any]:
        context = self.context()
        receipts = list(self.load().get("receipts") or [])
        panel_overview = {
            str(panel.get("id")): panel
            for panel in overview.get("panels", [])
            if isinstance(panel, dict)
        }
        panel_gates = []
        stale_receipt_count = 0
        for panel, required_tests in REQUIRED_PANEL_PROOFS.items():
            status = panel_overview.get(panel, {})
            validation = status.get("validation_statuses") or []
            software_ready = status.get("status") != "blocked" and "software_verified" in validation
            tests = []
            for test_id in required_tests:
                candidates = [
                    receipt for receipt in receipts
                    if receipt.get("panel") == panel and receipt.get("test_id") == test_id
                ]
                current = [receipt for receipt in candidates if receipt.get("context") == context]
                stale_receipt_count += len(candidates) - len(current)
                latest = current[-1] if current else None
                tests.append({
                    "test_id": test_id,
                    "passed": bool(latest and latest.get("passed")),
                    "receipt_id": latest.get("receipt_id") if latest else None,
                    "recorded_at": latest.get("recorded_at") if latest else None,
                })
            physical_ready = all(item["passed"] for item in tests)
            ready = software_ready and physical_ready
            panel_gates.append({
                "panel": panel,
                "ready": ready,
                "software_ready": software_ready,
                "physical_ready": physical_ready,
                "overview_status": status.get("status") or "missing",
                "required_physical_proofs": tests,
            })

        blockers = []
        for gate in panel_gates:
            if not gate["software_ready"]:
                blockers.append(f"{gate['panel']}: software readiness is not verified")
            for proof in gate["required_physical_proofs"]:
                if not proof["passed"]:
                    blockers.append(f"{gate['panel']}: physical proof '{proof['test_id']}' is missing or failed")
        return {
            "status": "ready" if not blockers else "not_ready",
            "release_ready": not blockers,
            "summary": (
                "Prime-time release gate passed for all nine panels."
                if not blockers
                else f"Prime-time release gate has {len(blockers)} blocker(s)."
            ),
            "context": context,
            "panels": panel_gates,
            "blockers": blockers,
            "stale_receipt_count": stale_receipt_count,
            "ledger_path": str(self.path),
            "timestamp": _now(),
        }
