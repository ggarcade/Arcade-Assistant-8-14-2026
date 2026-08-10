"""Per-cabinet evidence joining Controller Chuck and LED Blinky.

Controller Chuck's ``controls.json`` remains the input authority and the LED
wizard's ``led_channels.json`` remains the output authority.  This service
records the operator-observed relationship between those authorities.  A
binding is evidence only: it must never rewrite either calibration source.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from .cabinet_identity import is_placeholder_device_id, load_cabinet_identity
from .chuck_cabinet_snapshot import required_controls
from .led_transaction import transactional_write_text


class CabinetBindingError(RuntimeError):
    """Raised when cabinet binding evidence is missing, stale, or unsafe."""


STORE_RELATIVE = Path("config") / "mappings" / "cabinet_bindings.json"
CONTROLS_RELATIVE = Path("config") / "mappings" / "controls.json"
LED_CHANNELS_RELATIVE = Path("configs") / "ledblinky" / "led_channels.json"
CALIBRATION_PROOF_RELATIVE = Path(".aa") / "state" / "ledblinky" / "calibration_proof.json"
INPUT_PROOF_RELATIVE = Path("state") / "controller" / "input_proof.json"
INPUT_MAP_RELATIVE = Path("LEDBlinky") / "LEDBlinkyInputMap.xml"
BINDING_VERSION = 3
BINDING_SCHEMA = "cabinet_binding.v3"

PANEL_GEOMETRY = {
    "p1": [["button1", "button2", "button3", "button7"], ["button4", "button5", "button6", "button8"]],
    "p2": [["button1", "button2", "button3", "button7"], ["button4", "button5", "button6", "button8"]],
}

MARRY_SEQUENCE = tuple(
    [f"p{player}.button{button}" for player in (1, 2) for button in range(1, 9)]
    + [f"p{player}.{control}" for player in (1, 2) for control in ("start", "coin")]
    + [f"p{player}.{direction}" for player in (1, 2) for direction in ("up", "down", "left", "right")]
)


def marry_sequence_for_player_mode(player_mode: str) -> tuple[str, ...]:
    """Preserve the proven 2P order and extend it with Chuck's 4P controls."""

    normalized_mode = str(player_mode or "").strip().lower()
    if normalized_mode not in {"2p", "4p"}:
        raise CabinetBindingError(
            f"Cabinet marry requires a proven 2P or 4P topology, not {player_mode!r}"
        )

    expected_controls = tuple(required_controls(normalized_mode))
    expected_set = set(expected_controls)
    two_player_set = set(MARRY_SEQUENCE)
    if not two_player_set.issubset(expected_set):
        raise CabinetBindingError(
            "Controller Chuck's required controls no longer contain the proven 2P marry sequence"
        )

    remaining_controls = (
        control for control in expected_controls if control not in two_player_set
    )
    sequence = MARRY_SEQUENCE + tuple(remaining_controls)
    if len(sequence) != len(expected_set) or set(sequence) != expected_set:
        raise CabinetBindingError(
            f"Controller Chuck returned an invalid {normalized_mode.upper()} control topology"
        )
    return sequence


def panel_geometry_for_player_mode(player_mode: str) -> Dict[str, list[list[str]]]:
    """Return only the player banks physically represented by this cabinet."""

    normalized_mode = str(player_mode or "").strip().lower()
    marry_sequence_for_player_mode(normalized_mode)
    geometry = deepcopy(PANEL_GEOMETRY)
    if normalized_mode == "4p":
        geometry.update({
            "p3": [["button1", "button2"], ["button3", "button4"]],
            "p4": [["button1", "button2"], ["button3", "button4"]],
        })
    return geometry


def _player_mode_from_document(document: Dict[str, Any]) -> str:
    """Read a saved topology while keeping older version-2 2P records valid."""

    saved_mode = str(document.get("player_mode") or "").strip().lower()
    saved_count = document.get("player_count")
    if saved_count is None and not saved_mode:
        return "2p"

    if saved_count is not None:
        try:
            normalized_count = int(saved_count)
        except (TypeError, ValueError) as exc:
            raise CabinetBindingError(
                f"Cabinet binding has an invalid player count: {saved_count!r}"
            ) from exc
        count_mode = {2: "2p", 4: "4p"}.get(normalized_count)
        if count_mode is None:
            raise CabinetBindingError(
                f"Cabinet binding has an unsupported player count: {normalized_count}"
            )
        if saved_mode and saved_mode != count_mode:
            raise CabinetBindingError(
                "Cabinet binding player mode and player count disagree"
            )
        saved_mode = count_mode

    marry_sequence_for_player_mode(saved_mode)
    return saved_mode


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _hash_file(path: Path) -> Optional[str]:
    return _hash_bytes(path.read_bytes()) if path.exists() else None


def _canonical_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _canonical_digest(payload: Any) -> str:
    return _hash_bytes(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )


class CabinetBindingStore:
    def __init__(self, drive_root: Path) -> None:
        self.drive_root = Path(drive_root)
        self.store_path = self.drive_root / STORE_RELATIVE
        self.controls_path = self.drive_root / CONTROLS_RELATIVE
        self.channels_path = self.drive_root / LED_CHANNELS_RELATIVE
        self.calibration_proof_path = self.drive_root / CALIBRATION_PROOF_RELATIVE
        self.input_proof_path = self.drive_root / INPUT_PROOF_RELATIVE
        self.input_map_path = self.drive_root / INPUT_MAP_RELATIVE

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

    def validate_marry_scope(self, player_mode: str) -> tuple[str, ...]:
        """Prove Chuck inputs and wizard RGB outputs before the first cue."""

        sequence = marry_sequence_for_player_mode(player_mode)
        mappings = self._read_json(
            self.controls_path,
            "Controller mapping",
        ).get("mappings") or {}
        missing_input_controls = [
            logical
            for logical in sequence
            if not isinstance(mappings.get(logical), dict)
            or "pin" not in mappings[logical]
        ]
        if missing_input_controls:
            raise CabinetBindingError(
                "Controller Chuck is missing required "
                f"{str(player_mode).upper()} controls: {missing_input_controls}"
            )

        channels = self._read_json(
            self.channels_path,
            "LED channel map",
        ).get("channels") or {}
        from .blinky_service import BlinkyProcessManager

        legend_endpoint_owners: Dict[tuple[int, int], list[str]] = {}
        for channel_key, entry in channels.items():
            component = str(channel_key).rsplit(".", 1)[-1]
            if component not in {"red", "green", "blue"}:
                continue
            if not isinstance(entry, dict) or not entry.get("device_id"):
                continue
            try:
                channel = int(entry.get("channel"))
            except (TypeError, ValueError):
                continue
            if channel < 1:
                continue
            controller_id = BlinkyProcessManager.normalize_controller_id(
                entry["device_id"]
            )
            legend_endpoint_owners.setdefault(
                (controller_id, channel),
                [],
            ).append(str(channel_key))

        incomplete_rgb_controls: list[str] = []
        aliased_endpoints: Dict[str, list[str]] = {}
        for logical in sequence:
            if logical.rsplit(".", 1)[-1] in {"up", "down", "left", "right"}:
                continue
            complete_components: set[str] = set()
            for component in ("red", "green", "blue"):
                channel_key = f"{logical}.{component}"
                entry = channels.get(channel_key)
                if not isinstance(entry, dict):
                    continue
                if not entry.get("device_id"):
                    continue
                try:
                    channel = int(entry.get("channel"))
                except (TypeError, ValueError):
                    continue
                if channel < 1:
                    continue

                complete_components.add(component)
                controller_id = BlinkyProcessManager.normalize_controller_id(
                    entry["device_id"]
                )
                endpoint = (controller_id, channel)
                owners = legend_endpoint_owners.get(endpoint) or []
                if len(owners) > 1:
                    endpoint_label = f"controller_{controller_id}:{channel}"
                    aliased_endpoints[endpoint_label] = sorted(set(owners))
            if complete_components != {"red", "green", "blue"}:
                incomplete_rgb_controls.append(logical)
        if incomplete_rgb_controls:
            raise CabinetBindingError(
                "The authoritative LED legend is missing complete RGB for "
                f"{str(player_mode).upper()} controls: {incomplete_rgb_controls}"
            )
        if aliased_endpoints:
            raise CabinetBindingError(
                "The authoritative LED legend assigns multiple controls to the "
                f"same RGB endpoints: {aliased_endpoints}"
            )
        return sequence

    def targeted_repair_plan(
        self,
        *,
        cabinet_id: Optional[str] = None,
        player_mode: str,
    ) -> Dict[str, Any]:
        """Return only isolated controls that need fresh physical attestation."""

        status = self.status(cabinet_id=cabinet_id)
        if status.get("repair_scope") != "targeted":
            raise CabinetBindingError(
                "Targeted marry repair is available only for isolated control drift"
            )
        saved_mode = str(status.get("player_mode") or "").strip().lower()
        requested_mode = str(player_mode or "").strip().lower()
        if saved_mode != requested_mode:
            raise CabinetBindingError(
                "Targeted marry repair cannot cross a cabinet topology change"
            )
        allowed_codes = {"input_attestation_drift", "led_attestation_drift"}
        unsupported_codes = set(status.get("blocker_codes") or []) - allowed_codes
        if unsupported_codes:
            raise CabinetBindingError(
                "Targeted marry repair cannot repair these proof gates: "
                + ", ".join(sorted(unsupported_codes))
            )
        full_sequence = marry_sequence_for_player_mode(saved_mode)
        changed = set(status.get("changed_controls") or [])
        target_sequence = tuple(
            control for control in full_sequence if control in changed
        )
        if not target_sequence:
            raise CabinetBindingError(
                "Targeted marry repair has no isolated controls to re-attest"
            )
        document = self.load()
        bindings = document.get("bindings") or {}
        captures: Dict[str, Dict[str, Any]] = {}
        for logical in full_sequence:
            if logical in changed:
                continue
            record = bindings.get(logical)
            captured = record.get("input") if isinstance(record, dict) else None
            if not isinstance(captured, dict):
                raise CabinetBindingError(
                    f"Targeted marry repair cannot reuse missing evidence for {logical}"
                )
            captures[logical] = deepcopy(captured)
        return {
            "repair_mode": "targeted",
            "player_mode": saved_mode,
            "control_sequence": target_sequence,
            "prefilled_captures": captures,
            "changed_controls": list(target_sequence),
            "full_control_count": len(full_sequence),
        }

    def cabinet_id(self, requested: Optional[str] = None) -> str:
        explicit = str(requested or "").strip()
        local_identity = load_cabinet_identity(
            self.drive_root,
            # ``load_cabinet_identity`` treats an empty dict as "use
            # os.environ". A non-empty private mapping keeps a donor process
            # identity from authorizing an unprovisioned clone.
            env={"AA_IDENTITY_LOCAL_ONLY": "1"},
        ).device_id
        if is_placeholder_device_id(local_identity):
            raise CabinetBindingError(
                "Cabinet coordination requires a provisioned UUID in "
                ".aa/device_id.txt; board model and VID/PID are not cabinet identity"
            )
        if explicit and (
            is_placeholder_device_id(explicit)
            or explicit.lower() != local_identity.lower()
        ):
            raise CabinetBindingError(
                "Requested cabinet identity does not match the provisioned drive identity"
            )
        return local_identity.lower()

    def _input_proof(self) -> Dict[str, Any]:
        proof = self._read_json(
            self.input_proof_path,
            "Controller Chuck input proof",
        )
        if (
            proof.get("schema_version") != "controller_input_proof.v1"
            or proof.get("status") != "accepted"
        ):
            raise CabinetBindingError(
                "Controller Chuck input proof is not accepted for this cabinet"
            )
        return proof

    def build_document(
        self,
        captures: Dict[str, Dict[str, Any]],
        *,
        cabinet_id: Optional[str] = None,
        calibration_proof: Optional[Dict[str, Any]] = None,
        player_mode: str = "2p",
    ) -> Dict[str, Any]:
        normalized_mode = str(player_mode or "").strip().lower()
        marry_sequence = marry_sequence_for_player_mode(normalized_mode)
        if not isinstance(calibration_proof, dict) or not calibration_proof.get("ready"):
            raise CabinetBindingError(
                "Operator-confirmed LED calibration proof is required before the marry pass can be saved"
            )
        from .led_blinky_translator import LEDBlinkyTranslator

        shared_legend = LEDBlinkyTranslator.shared_legend_status(self.drive_root)
        if not shared_legend.get("ready"):
            raise CabinetBindingError(
                "Shared LEDBlinky/Chuck legend is not ready: "
                + "; ".join(shared_legend.get("blockers") or ["repair required"])
            )
        if not captures:
            raise CabinetBindingError("No marry-pass captures are available")
        controls_document = self._read_json(
            self.controls_path,
            "Controller mapping",
        )
        controls_mappings = (
            controls_document.get("mappings")
            if isinstance(controls_document.get("mappings"), dict)
            else {}
        )
        input_proof = self._input_proof()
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
        for logical in marry_sequence:
            capture = captures.get(logical)
            if not isinstance(capture, dict):
                continue
            led_channels = self.resolve_led_outputs(logical)
            is_direction = logical.rsplit(".", 1)[-1] in {"up", "down", "left", "right"}
            if not is_direction and set(led_channels) != {"red", "green", "blue"}:
                missing_led_controls.append(logical)
            bindings[logical] = {
                "input": deepcopy(capture),
                "input_authority": {
                    "mapping": deepcopy(controls_mappings.get(logical) or {}),
                    "mapping_sha256": _canonical_digest(
                        controls_mappings.get(logical) or {}
                    ),
                },
                "led": {
                    "channels": led_channels,
                    "channels_sha256": _canonical_digest(led_channels),
                },
                "verification": {
                    "status": "matched",
                    "verified_at": _now_iso(),
                },
            }

        missing_inputs = [logical for logical in marry_sequence if logical not in bindings]
        shared_sources = shared_legend.get("sources") or {}

        return {
            "schema_version": BINDING_SCHEMA,
            "version": BINDING_VERSION,
            "cabinet_id": self.cabinet_id(cabinet_id),
            "player_mode": normalized_mode,
            "player_count": 4 if normalized_mode == "4p" else 2,
            "control_count": len(marry_sequence),
            "geometry": panel_geometry_for_player_mode(normalized_mode),
            "updated_at": _now_iso(),
            "sources": {
                "controls_file": CONTROLS_RELATIVE.as_posix(),
                "controls_sha256_at_capture": _hash_file(self.controls_path),
                "controls_schema_version": (
                    controls_document.get("schema_version")
                    or controls_document.get("version")
                ),
                "encoder_inventory": deepcopy(controls_document.get("board") or {}),
                "encoder_inventory_sha256": _canonical_digest(
                    controls_document.get("board") or {}
                ),
                "input_proof": {
                    "proof_file": INPUT_PROOF_RELATIVE.as_posix(),
                    "proof_sha256": _hash_file(self.input_proof_path),
                    "schema_version": input_proof.get("schema_version"),
                    "accepted_at": input_proof.get("accepted_at"),
                    "board_fingerprint": input_proof.get("board_fingerprint"),
                },
                "led_channels_file": LED_CHANNELS_RELATIVE.as_posix(),
                "led_channels_sha256": _hash_file(self.channels_path),
                "calibration_proof": {
                    "proof_file": str(
                        calibration_proof.get("proof_path")
                        or CALIBRATION_PROOF_RELATIVE.as_posix()
                    ),
                    "confirmed_at": calibration_proof.get("confirmed_at"),
                    "fingerprint": deepcopy(calibration_proof.get("fingerprint") or {}),
                },
                "led_inventory": deepcopy(
                    (calibration_proof.get("fingerprint") or {}).get("boards") or []
                ),
                "led_inventory_sha256": _canonical_digest(
                    (calibration_proof.get("fingerprint") or {}).get("boards") or []
                ),
                "shared_legend": {
                    "controller_profile_path": shared_sources.get(
                        "profile_relative_path"
                    ),
                    "controller_profile_sha256": shared_sources.get(
                        "profile_sha256"
                    ),
                    "input_map_semantic_fingerprint": shared_legend.get(
                        "semantic_fingerprint"
                    ),
                },
            },
            "bindings": bindings,
            "verification": {
                "status": "complete" if not missing_inputs and not missing_led_controls else "incomplete",
                "operator_id": self.cabinet_id(cabinet_id),
                "verified_at": _now_iso(),
            },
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

    def _calibration_proof_status(self, expected_cabinet: str) -> Dict[str, Any]:
        blockers: list[str] = []
        proof: Dict[str, Any] = {}
        if self.calibration_proof_path.exists():
            try:
                payload = json.loads(self.calibration_proof_path.read_text(encoding="utf-8"))
                proof = payload if isinstance(payload, dict) else {}
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                proof = {}
        fingerprint = proof.get("fingerprint") if isinstance(proof.get("fingerprint"), dict) else {}
        proof_present = bool(
            proof and proof.get("operator_observed_visible_output") is True
        )
        if not proof_present:
            blockers.append("Operator-confirmed LED calibration proof is missing")
        else:
            if str(fingerprint.get("device_id") or "") != expected_cabinet:
                blockers.append("LED calibration proof belongs to another cabinet")
            if fingerprint.get("mapping_sha256") != _hash_file(self.channels_path):
                blockers.append("LED channel mapping changed after calibration proof")
            if fingerprint.get("input_map_sha256") != _hash_file(self.input_map_path):
                blockers.append("LEDBlinkyInputMap.xml changed after calibration proof")
        return {
            "ready": not blockers,
            "proof_path": CALIBRATION_PROOF_RELATIVE.as_posix(),
            "confirmed_at": proof.get("confirmed_at"),
            "fingerprint": fingerprint,
            "blockers": blockers,
        }

    def status(self, *, cabinet_id: Optional[str] = None) -> Dict[str, Any]:
        try:
            expected_cabinet = self.cabinet_id(cabinet_id)
        except CabinetBindingError as exc:
            return {
                "exists": self.store_path.exists(),
                "ready": False,
                "target_file": STORE_RELATIVE.as_posix(),
                "expected_cabinet_id": None,
                "repair_scope": "full",
                "changed_controls": [],
                "blockers": [str(exc)],
                "blocker_codes": ["cabinet_identity_unprovisioned"],
            }

        document = self.load_optional()
        if document is None:
            calibration = self._calibration_proof_status(expected_cabinet)
            from .led_blinky_translator import LEDBlinkyTranslator

            shared_status = LEDBlinkyTranslator.shared_legend_status(self.drive_root)
            return {
                "exists": False,
                "ready": False,
                "target_file": STORE_RELATIVE.as_posix(),
                "expected_cabinet_id": expected_cabinet,
                "repair_scope": "full",
                "changed_controls": [],
                "blockers": sorted(set([
                    "Cabinet binding record is missing",
                    *calibration.get("blockers", []),
                    *(shared_status.get("blockers") or []),
                ])),
                "blocker_codes": sorted(set([
                    "cabinet_binding_missing",
                    *([] if calibration.get("ready") else [
                        "led_calibration_proof_required"
                    ]),
                    *([] if shared_status.get("ready") else [
                        "shared_legend_not_ready"
                    ]),
                ])),
                "shared_legend": {
                    "ready": bool(shared_status.get("ready")),
                    "provenance_match": False,
                    "status": shared_status,
                    "blockers": shared_status.get("blockers") or [],
                },
                "calibration_proof": calibration,
            }

        bindings = document.get("bindings") if isinstance(document.get("bindings"), dict) else {}
        cabinet_match = document.get("cabinet_id") == expected_cabinet
        sources = document.get("sources") if isinstance(document.get("sources"), dict) else {}
        led_hash_match = sources.get("led_channels_sha256") == _hash_file(self.channels_path)
        controls_document = self._read_json(self.controls_path, "Controller mapping")
        controls = (
            controls_document.get("mappings")
            if isinstance(controls_document.get("mappings"), dict)
            else {}
        )
        input_attestation_mismatches = [
            logical
            for logical, binding in bindings.items()
            if not isinstance(controls.get(logical), dict)
            or controls[logical].get("keycode") != (binding.get("input") or {}).get("keycode")
        ]
        led_attestation_mismatches = [
            logical
            for logical, binding in bindings.items()
            if logical.rsplit(".", 1)[-1] not in {"up", "down", "left", "right"}
            and self.resolve_led_outputs(logical)
            != ((binding.get("led") or {}).get("channels") or {})
        ]

        topology_error: Optional[str] = None
        topology_mode: Optional[str] = None
        topology_sequence: tuple[str, ...] = ()
        geometry_match = False
        control_count_match = False
        unexpected_controls: list[str] = []
        try:
            topology_mode = _player_mode_from_document(document)
            topology_sequence = marry_sequence_for_player_mode(topology_mode)
            expected_geometry = panel_geometry_for_player_mode(topology_mode)
            geometry_match = document.get("geometry") == expected_geometry
            saved_control_count = document.get("control_count")
            control_count_match = (
                saved_control_count is None
                or int(saved_control_count) == len(topology_sequence)
            )
            unexpected_controls = sorted(
                set(bindings).difference(topology_sequence)
            )
        except (CabinetBindingError, TypeError, ValueError) as exc:
            topology_error = str(exc)

        missing = set(document.get("missing_controls") or [])
        if topology_sequence:
            missing.update(
                logical for logical in topology_sequence if logical not in bindings
            )
        missing = sorted(missing)
        version = int(document.get("version") or 1)

        input_proof_error: Optional[str] = None
        try:
            current_input_proof = self._input_proof()
        except CabinetBindingError as exc:
            current_input_proof = {}
            input_proof_error = str(exc)
        captured_input_proof = (
            sources.get("input_proof")
            if isinstance(sources.get("input_proof"), dict)
            else {}
        )
        input_proof_match = bool(
            version >= BINDING_VERSION
            and current_input_proof
            and captured_input_proof.get("proof_sha256")
            == _hash_file(self.input_proof_path)
            and captured_input_proof.get("board_fingerprint")
            == current_input_proof.get("board_fingerprint")
        )
        current_encoder_inventory = controls_document.get("board") or {}
        encoder_inventory_match = bool(
            version >= BINDING_VERSION
            and sources.get("encoder_inventory_sha256")
            == _canonical_digest(current_encoder_inventory)
        )

        calibration = self._calibration_proof_status(expected_cabinet)
        captured_calibration = (
            (sources.get("calibration_proof") or {}).get("fingerprint")
            if isinstance(sources.get("calibration_proof"), dict)
            else None
        )
        calibration_provenance_match = (
            version >= BINDING_VERSION
            and isinstance(captured_calibration, dict)
            and captured_calibration == calibration.get("fingerprint")
        )
        if not calibration_provenance_match:
            calibration = {
                **calibration,
                "ready": False,
                "blockers": [
                    *calibration.get("blockers", []),
                    "Cabinet binding record does not contain the current calibration proof",
                ],
            }
        current_led_inventory = (calibration.get("fingerprint") or {}).get("boards") or []
        led_inventory_match = bool(
            version >= BINDING_VERSION
            and sources.get("led_inventory_sha256")
            == _canonical_digest(current_led_inventory)
        )

        from .led_blinky_translator import LEDBlinkyTranslator

        shared_status = LEDBlinkyTranslator.shared_legend_status(self.drive_root)
        captured_shared = (
            sources.get("shared_legend")
            if version >= BINDING_VERSION
            else None
        )
        current_shared_sources = shared_status.get("sources") or {}
        shared_provenance_match = bool(
            isinstance(captured_shared, dict)
            and captured_shared.get("controller_profile_path")
            == current_shared_sources.get("profile_relative_path")
            and captured_shared.get("controller_profile_sha256")
            == current_shared_sources.get("profile_sha256")
            and captured_shared.get("input_map_semantic_fingerprint")
            == shared_status.get("semantic_fingerprint")
        )
        shared_ready = bool(shared_status.get("ready") and shared_provenance_match)
        shared_blockers = list(shared_status.get("blockers") or [])
        if version < BINDING_VERSION:
            shared_blockers.append(
                "Legacy cabinet binding must be re-attested through the physical marry pass"
            )
        elif not shared_provenance_match:
            shared_blockers.append(
                "Cabinet binding shared-legend provenance does not match the active Chuck/LEDBlinky configuration"
            )

        blockers: list[str] = []
        blocker_codes: list[str] = []
        if version < BINDING_VERSION or document.get("schema_version") != BINDING_SCHEMA:
            blockers.append(
                "Legacy cabinet binding is diagnostic evidence only; run a new physical marry pass"
            )
            blocker_codes.append("binding_upgrade_required")
        if topology_error:
            blockers.append(topology_error)
            blocker_codes.append("cabinet_binding_topology_invalid")
        if topology_sequence and not geometry_match:
            blockers.append("Cabinet binding geometry does not match its player topology")
            blocker_codes.append("cabinet_binding_topology_invalid")
        if topology_sequence and not control_count_match:
            blockers.append("Cabinet binding control count does not match its player topology")
            blocker_codes.append("cabinet_binding_topology_invalid")
        if unexpected_controls:
            blockers.append("Cabinet binding contains controls outside its player topology")
            blocker_codes.append("cabinet_binding_topology_invalid")
        if not cabinet_match:
            blockers.append("Cabinet binding belongs to another cabinet")
            blocker_codes.append("cabinet_identity_mismatch")
        if not input_proof_match:
            blockers.append(
                input_proof_error
                or "Controller Chuck input proof changed after the marry pass"
            )
            blocker_codes.append("input_proof_drift")
        if not encoder_inventory_match:
            blockers.append("Encoder inventory changed after the marry pass")
            blocker_codes.append("encoder_inventory_drift")
        if not led_inventory_match:
            blockers.append("LED controller inventory changed after the marry pass")
            blocker_codes.append("led_inventory_drift")
        if missing:
            blockers.append("Cabinet marry pass is incomplete")
            blocker_codes.append("cabinet_binding_incomplete")
        if input_attestation_mismatches:
            blockers.append(
                "Controller Chuck mapping no longer matches the married physical controls"
            )
            blocker_codes.append("input_attestation_drift")
        if led_attestation_mismatches or not led_hash_match:
            blockers.append(
                "LED channel mapping no longer matches the married physical controls"
            )
            blocker_codes.append("led_attestation_drift")
        if not calibration.get("ready"):
            blockers.extend(calibration.get("blockers") or [])
            blocker_codes.append("led_calibration_proof_required")
        if not shared_ready:
            blockers.extend(shared_blockers)
            blocker_codes.append(
                "shared_legend_refresh_required"
                if version < BINDING_VERSION
                else "shared_legend_not_ready"
            )

        full_invalidation = bool(
            version < BINDING_VERSION
            or topology_error
            or not geometry_match
            or not control_count_match
            or unexpected_controls
            or not cabinet_match
            or not input_proof_match
            or not encoder_inventory_match
            or not led_inventory_match
        )
        changed_controls = sorted(
            set(missing)
            | set(input_attestation_mismatches)
            | set(led_attestation_mismatches)
        )
        repair_scope = (
            "full"
            if full_invalidation
            else "targeted"
            if blockers
            else "none"
        )
        ready = bool(
            version >= BINDING_VERSION
            and document.get("schema_version") == BINDING_SCHEMA
            and not topology_error
            and geometry_match
            and control_count_match
            and not unexpected_controls
            and cabinet_match
            and led_hash_match
            and not missing
            and not input_attestation_mismatches
            and not led_attestation_mismatches
            and input_proof_match
            and encoder_inventory_match
            and led_inventory_match
            and calibration.get("ready")
            and shared_ready
        )
        return {
            "exists": True,
            "version": version,
            "ready": ready,
            "target_file": STORE_RELATIVE.as_posix(),
            "cabinet_id": document.get("cabinet_id"),
            "expected_cabinet_id": expected_cabinet,
            "cabinet_match": cabinet_match,
            "led_hash_match": led_hash_match,
            "input_proof_match": input_proof_match,
            "encoder_inventory_match": encoder_inventory_match,
            "led_inventory_match": led_inventory_match,
            "player_mode": topology_mode,
            "player_count": (
                4 if topology_mode == "4p" else 2 if topology_mode == "2p" else None
            ),
            "expected_control_count": len(topology_sequence),
            "binding_count": len(bindings),
            "missing_controls": missing,
            "unexpected_controls": unexpected_controls,
            "geometry_match": geometry_match,
            "changed_controls": changed_controls,
            "repair_scope": repair_scope,
            "input_attestation_mismatches": sorted(input_attestation_mismatches),
            "led_attestation_mismatches": sorted(led_attestation_mismatches),
            # Compatibility field for older clients. It no longer authorizes a
            # write back into Controller Chuck.
            "unreconciled_controls": sorted(input_attestation_mismatches),
            "calibration_proof": calibration,
            "shared_legend": {
                "ready": shared_ready,
                "provenance_match": shared_provenance_match,
                "status": shared_status,
                "blockers": sorted(set(shared_blockers)),
            },
            "blockers": sorted(set(blockers)),
            "blocker_codes": sorted(set(blocker_codes)),
        }

    def reconciliation_preview(self) -> Dict[str, Any]:
        raise CabinetBindingError(
            "Cabinet binding reconciliation is retired. Bindings verify Controller "
            "Chuck; they never rewrite controls.json."
        )

    def apply_reconciliation(self, preview_id: str, *, updated_by: str) -> Dict[str, Any]:
        del preview_id, updated_by
        raise CabinetBindingError(
            "Cabinet binding reconciliation is retired. Re-run Controller Chuck "
            "calibration for input changes, then re-attest the affected controls."
        )
