"""Cabinet-bound proof for LEDBlinky calibration readiness."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable

from backend.services.led_transaction import transactional_write_text


class LEDCalibrationProofService:
    """Trust a mapping only after this cabinet visibly passes a roll call."""

    RELATIVE_PATH = Path(".aa/state/ledblinky/calibration_proof.json")
    MAPPING_PATH = Path("configs/ledblinky/led_channels.json")
    INPUT_MAP_PATH = Path("LEDBlinky/LEDBlinkyInputMap.xml")

    def __init__(self, drive_root: Path, device_id: str) -> None:
        self.drive_root = Path(drive_root).resolve()
        self.device_id = str(device_id or "").strip()
        self.proof_path = self.drive_root / self.RELATIVE_PATH

    @staticmethod
    def _sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""

    @staticmethod
    def _board_inventory(boards: Iterable[Dict[str, Any]]) -> list[Dict[str, Any]]:
        normalized = []
        for board in boards:
            normalized.append({
                "unit": int(board.get("unit") or 0),
                "vid_pid": str(board.get("vid_pid") or "").upper(),
                "serial_number": str(board.get("serial_number") or ""),
            })
        return sorted(normalized, key=lambda item: (item["unit"], item["vid_pid"], item["serial_number"]))

    def _fingerprint(self, boards: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        mapping_path = self.drive_root / self.MAPPING_PATH
        input_map_path = self.drive_root / self.INPUT_MAP_PATH
        return {
            "device_id": self.device_id,
            "boards": self._board_inventory(boards),
            "mapping_sha256": self._sha256(mapping_path),
            "input_map_sha256": self._sha256(input_map_path),
        }

    def status(self, boards: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        current = self._fingerprint(boards)
        proof: Dict[str, Any] = {}
        if self.proof_path.exists():
            try:
                payload = json.loads(self.proof_path.read_text(encoding="utf-8"))
                proof = payload if isinstance(payload, dict) else {}
            except (OSError, json.JSONDecodeError):
                proof = {}

        reasons = []
        if not self.device_id or self.device_id.lower() in {"unknown", "unknown-cabinet"}:
            reasons.append("AA_DEVICE_ID is not provisioned for this cabinet.")
        if not current["boards"]:
            reasons.append("No physical LED-Wiz board inventory is available.")
        if not current["mapping_sha256"]:
            reasons.append("The canonical LED channel mapping is missing.")
        if not current["input_map_sha256"]:
            reasons.append("LEDBlinkyInputMap.xml is missing.")
        if not proof:
            reasons.append("This cabinet has no operator-confirmed LED calibration proof.")
        elif proof.get("fingerprint") != current:
            reasons.append("The cabinet identity, board inventory, or mapping changed after proof.")

        ready = not reasons
        return {
            "ready": ready,
            "status": "ready" if ready else "calibration_required",
            "physical_validation_status": "operator_confirmed" if ready else "operator_confirmation_required",
            "proof_path": str(self.RELATIVE_PATH).replace("\\", "/"),
            "fingerprint": current,
            "confirmed_at": proof.get("confirmed_at"),
            "reasons": reasons,
            "next_action": None if ready else reasons[0],
        }

    def confirm(self, boards: Iterable[Dict[str, Any]], *, observed: bool, operator_note: str = "") -> Dict[str, Any]:
        if not observed:
            raise ValueError("Visible LED output was not confirmed; calibration proof was not recorded.")
        before = self.status(boards)
        blocking_inputs = [
            reason for reason in before["reasons"]
            if "no operator-confirmed" not in reason.lower() and "changed after proof" not in reason.lower()
        ]
        if blocking_inputs:
            raise ValueError(blocking_inputs[0])

        document = {
            "version": 1,
            "confirmed_at": datetime.now(timezone.utc).isoformat(),
            "operator_observed_visible_output": True,
            "operator_note": str(operator_note or "").strip(),
            "fingerprint": self._fingerprint(boards),
        }
        transaction = transactional_write_text(
            drive_root=self.drive_root,
            target_path=self.proof_path,
            text=json.dumps(document, indent=2, sort_keys=True) + "\n",
            audit_entry={
                "scope": "led_calibration_proof",
                "action": "led_calibration_proof_confirm",
                "device_id": self.device_id,
                "board_count": len(document["fingerprint"]["boards"]),
            },
        )
        return {**self.status(boards), "transaction": transaction}
