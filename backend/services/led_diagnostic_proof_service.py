"""Controller-aware LED proof diagnostics for mapped cabinet LEDs.

Physical pulses require an exact RGB component and an explicit controller.
Operator-confirmed evidence remains readable JSONL.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException

from .blinky_service import BlinkyProcessManager, BlinkyService
from .led_engine.led_channel_mapping_service import LEDChannelBinding, LEDChannelMappingService


VALID_OBSERVED_RESULTS = {"lit", "not_lit", "wrong_led", "dim", "flickering", "unknown"}
RGB_COMPONENTS = ("red", "green", "blue")
PULSE_BLOCK_DETAIL = (
    "LED proof diagnostics require an exact RGB component such as .red, .green, or .blue. "
    "No physical command was issued."
)

LIKELY_CAUSES = {
    "lit": "Mapping and LED circuit visually confirmed.",
    "not_lit": "Command succeeded but the expected LED did not light; likely loose LED wire, failed LED, resistor/common power issue, or failed output channel.",
    "wrong_led": "An LED circuit is alive, but the learned mapping is wrong; stage a remap preview before changing config.",
    "dim": "Circuit appears present but weak; check LED polarity, resistor value, shared power/common, or the LED itself.",
    "flickering": "Likely intermittent wiring, loose terminal, unstable common/ground, or failing LED/output.",
    "unknown": "Visual proof is inconclusive; repeat the pulse or test an adjacent mapped LED.",
}


@dataclass(frozen=True)
class LEDProofTarget:
    logical_button: str
    expected_label: str
    device_id: str
    controller_id: int
    channel: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "logical_button": self.logical_button,
            "expected_label": self.expected_label,
            "device_id": self.device_id,
            "controller_id": self.controller_id,
            "port": self.channel,
            "channel": self.channel,
        }


class LEDDiagnosticProofService:
    """Pulse exact RGB endpoints and record their controller-aware proof results."""

    RELATIVE_LOG_PATH = Path(".aa/diagnostics/ledblinky/led_proof_log.jsonl")

    def __init__(self, drive_root: Path, manifest: Optional[Dict[str, Any]] = None) -> None:
        self.drive_root = Path(drive_root)
        self.manifest = manifest or {}
        self.channel_service = LEDChannelMappingService(self.drive_root, self.manifest)
        self.log_path = self.drive_root / self.RELATIVE_LOG_PATH

    async def pulse(
        self,
        logical_button: str,
        *,
        duration_ms: int = 700,
        intensity: int = 48,
    ) -> Dict[str, Any]:
        """Pulse one exact RGB component through its mapped controller and port."""
        normalized_button = self._normalize_logical_button(logical_button)
        channels = self.channel_service.load_channels()
        rgb_base = self._rgb_base(normalized_button)

        requested_mapping_exists = isinstance(channels.get(normalized_button), dict)
        rgb_mapping_exists = any(
            isinstance(channels.get(f"{rgb_base}.{component}"), dict)
            for component in RGB_COMPONENTS
        )
        exact_rgb_component_requested = rgb_base != normalized_button
        if not exact_rgb_component_requested and (requested_mapping_exists or rgb_mapping_exists):
            raise HTTPException(status_code=409, detail=PULSE_BLOCK_DETAIL)
        if not exact_rgb_component_requested:
            raise HTTPException(
                status_code=404,
                detail=f"No LED channel mapping exists for {normalized_button}. Run LED orientation before proof diagnostics.",
            )

        target = self.resolve_target(normalized_button)
        manager = BlinkyProcessManager.get_instance()
        manager_status = manager.get_status()
        if self._active_game(manager_status):
            raise HTTPException(
                status_code=409,
                detail="A game lighting session is active; stop the game before running LED proof diagnostics.",
            )
        if not manager.is_available:
            raise HTTPException(
                status_code=503,
                detail=f"LEDBlinky.exe not found at {manager.executable_path}",
            )

        safe_intensity = max(0, min(48, int(intensity)))
        safe_duration_ms = max(50, min(5000, int(duration_ms)))
        result = await BlinkyService.flash_port(
            port=target.channel,
            intensity=safe_intensity,
            duration_ms=safe_duration_ms,
            controller_id=target.controller_id,
        )
        command_success = bool(result.get("success"))
        endpoint = {"controller_id": target.controller_id, "port": target.channel}
        proof_id = f"ledproof-{uuid4().hex[:12]}"
        return {
            "status": "pulsed" if command_success else "command_failed",
            "proof_id": proof_id,
            **target.to_dict(),
            "duration_ms": safe_duration_ms,
            "intensity": safe_intensity,
            "command_success": command_success,
            "command_message": result.get("message"),
            "attempted_endpoints": [endpoint],
            "exercised_endpoints": [endpoint] if command_success else [],
            "prompt": (
                f"Pulsing {target.expected_label} on controller {target.controller_id}, "
                f"port {target.channel}. Did it light? Say yes, no, wrong button, dim, "
                "flickering, or not sure."
            ),
        }

    def record_result(
        self,
        *,
        proof_id: str,
        logical_button: str,
        observed_result: str,
        expected_label: Optional[str] = None,
        device_id: Optional[str] = None,
        channel: Optional[int] = None,
        command_success: Optional[bool] = None,
        observed_label: Optional[str] = None,
        spoken_phrase: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Append one operator-confirmed proof result to the evidence log."""
        normalized_result = self._normalize_observed_result(observed_result)
        normalized_button = self._normalize_logical_button(logical_button)
        target: Optional[LEDProofTarget] = None
        if not device_id or channel is None or not expected_label:
            target = self.resolve_target(normalized_button)

        resolved_expected_label = self._first_present(expected_label, target.expected_label if target else "")
        resolved_device_id = self._first_present(device_id, target.device_id if target else "")
        resolved_channel = int(channel if channel is not None else target.channel if target else 0)
        resolved_controller_id = BlinkyProcessManager.normalize_controller_id(resolved_device_id)
        command_was_successful = bool(command_success) if command_success is not None else False
        endpoint = {"controller_id": resolved_controller_id, "port": resolved_channel}
        likely_cause = self._likely_cause(normalized_result, command_was_successful)

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "proof_id": str(proof_id or "").strip() or f"ledproof-{uuid4().hex[:12]}",
            "logical_button": normalized_button,
            "expected_label": resolved_expected_label,
            "device_id": resolved_device_id,
            "controller_id": resolved_controller_id,
            "port": resolved_channel,
            "channel": resolved_channel,
            "command_success": command_was_successful,
            "attempted_endpoints": [endpoint],
            "exercised_endpoints": [endpoint] if command_was_successful else [],
            "observed_result": normalized_result,
            "observed_label": str(observed_label or "").strip(),
            "spoken_phrase": str(spoken_phrase or "").strip(),
            "likely_cause": likely_cause,
            "note": str(note or "").strip(),
        }
        self._append_entry(entry)
        return {
            "status": "recorded",
            "entry": entry,
            "message": self._result_message(entry),
        }

    def history(self, *, logical_button: Optional[str] = None, limit: int = 10) -> Dict[str, Any]:
        """Return recent proof evidence, optionally filtered by logical LED."""
        normalized = self._normalize_logical_button(logical_button, required=False)
        safe_limit = max(1, min(100, int(limit)))
        records = self._read_entries()
        if normalized:
            records = [entry for entry in records if entry.get("logical_button") == normalized]
        return {
            "status": "ok",
            "logical_button": normalized or None,
            "limit": safe_limit,
            "records": records[-safe_limit:],
            "log_path": self._relative_log_path(),
        }

    def resolve_target(self, logical_button: str) -> LEDProofTarget:
        normalized = self._normalize_logical_button(logical_button)
        binding = self.channel_service.resolve(normalized)
        if not isinstance(binding, LEDChannelBinding):
            raise HTTPException(
                status_code=404,
                detail=f"No LED channel mapping exists for {normalized}. Run LED orientation before proof diagnostics.",
            )
        return LEDProofTarget(
            logical_button=binding.logical_button,
            expected_label=self._label_for(binding.logical_button),
            device_id=str(binding.device_id),
            controller_id=BlinkyProcessManager.normalize_controller_id(binding.device_id),
            channel=int(binding.channel),
        )

    def _append_entry(self, entry: Dict[str, Any]) -> None:
        self._ensure_log_path_inside_drive()
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")

    def _read_entries(self) -> List[Dict[str, Any]]:
        self._ensure_log_path_inside_drive()
        if not self.log_path.exists():
            return []
        records: List[Dict[str, Any]] = []
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                records.append(value)
        return records

    def _ensure_log_path_inside_drive(self) -> None:
        try:
            self.log_path.resolve().relative_to(self.drive_root.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="LED proof log path is outside drive root") from exc

    def _relative_log_path(self) -> str:
        return str(self.RELATIVE_LOG_PATH).replace("\\", "/")

    @staticmethod
    def _active_game(manager_status: Dict[str, Any]) -> bool:
        return bool(
            manager_status.get("game_lighting_active")
            or manager_status.get("current_game")
            or manager_status.get("pending_selection")
        )

    @staticmethod
    def _rgb_base(logical_button: str) -> str:
        for component in RGB_COMPONENTS:
            suffix = f".{component}"
            if logical_button.endswith(suffix):
                return logical_button[: -len(suffix)]
        return logical_button

    @staticmethod
    def _normalize_logical_button(value: Optional[str], *, required: bool = True) -> str:
        raw_text = str(value or "").strip().lower()
        if not raw_text and required:
            raise HTTPException(status_code=400, detail="logical_button is required")
        if not raw_text:
            return ""

        dot_style = re.sub(r"\s+", "", raw_text.replace("_", "."))
        if "." in dot_style:
            return dot_style

        label_text = re.sub(r"[\s_-]+", " ", raw_text).strip()
        compact = label_text.replace(" ", "")
        button_match = re.fullmatch(r"p(\d+)(?:button|btn|b)(\d+)", compact)
        if button_match:
            return f"p{button_match.group(1)}.button{button_match.group(2)}"
        simple_match = re.fullmatch(r"p(\d+)(start|coin)", compact)
        if simple_match:
            return f"p{simple_match.group(1)}.{simple_match.group(2)}"
        return raw_text

    @staticmethod
    def _normalize_observed_result(value: str) -> str:
        text = str(value or "").strip().lower()
        if text not in VALID_OBSERVED_RESULTS:
            raise HTTPException(
                status_code=400,
                detail=f"observed_result must be one of: {', '.join(sorted(VALID_OBSERVED_RESULTS))}",
            )
        return text

    @staticmethod
    def _label_for(logical_button: str) -> str:
        pieces = str(logical_button or "").replace("_", " ").split(".")
        if not pieces:
            return logical_button
        label_parts = []
        for piece in pieces:
            if len(piece) >= 2 and piece[0] == "p" and piece[1:].isdigit():
                label_parts.append(f"P{piece[1:]}")
            elif piece.startswith("button") and piece[6:].isdigit():
                label_parts.append(f"Button {piece[6:]}")
            else:
                label_parts.append(piece.title())
        return " ".join(label_parts)

    @staticmethod
    def _first_present(primary: Optional[str], fallback: str) -> str:
        primary_text = str(primary or "").strip()
        return primary_text or str(fallback or "").strip()

    @staticmethod
    def _likely_cause(observed_result: str, command_success: bool) -> str:
        if not command_success:
            return (
                "The LED command did not report success; fix LEDBlinky/runtime control before "
                "treating this as circuit evidence."
            )
        return LIKELY_CAUSES[observed_result]

    @staticmethod
    def _result_message(entry: Dict[str, Any]) -> str:
        label = entry.get("expected_label") or entry.get("logical_button") or "that LED"
        result = entry.get("observed_result")
        cause = entry.get("likely_cause")
        if result == "lit":
            return f"{label} proof recorded: it lit. {cause}"
        if result == "wrong_led":
            return f"{label} proof recorded: the wrong LED lit. {cause}"
        return f"{label} proof recorded: {str(result).replace('_', ' ')}. {cause}"
