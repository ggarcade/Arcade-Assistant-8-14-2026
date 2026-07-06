import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

from backend.services.mapping_recovery import MappingRecoveryService


@pytest.fixture
def recovery_env(tmp_path: Path) -> Tuple[Path, Dict[str, List[str]]]:
    """Set up a minimal mapping recovery environment."""
    mapping_dir = tmp_path / "config" / "mappings"
    mapping_dir.mkdir(parents=True)
    state_dir = tmp_path / "state" / "controller"
    state_dir.mkdir(parents=True)
    manifest = {"sanctioned_paths": ["config/mappings"]}
    return tmp_path, manifest


def _service(
    root: Path,
    manifest: Dict[str, List[str]],
    device_id: str = "encoder-1",
) -> MappingRecoveryService:
    return MappingRecoveryService(device_id=device_id, drive_root=root, manifest=manifest)


def _write_controls(root: Path, mappings: Dict[str, Dict[str, Any]]) -> Path:
    controls_path = root / "config" / "mappings" / "controls.json"
    controls_path.parent.mkdir(parents=True, exist_ok=True)
    controls_path.write_text(json.dumps({"mappings": mappings}), encoding="utf-8")
    return controls_path


def _read_controls(root: Path) -> Dict[str, Any]:
    controls_path = root / "config" / "mappings" / "controls.json"
    return json.loads(controls_path.read_text(encoding="utf-8"))


def _write_teach_events(root: Path, events: List[Dict[str, Any]]) -> Path:
    events_path = root / "state" / "controller" / "teach_events.jsonl"
    events_path.parent.mkdir(parents=True, exist_ok=True)
    payload = "\n".join(json.dumps(event) for event in events)
    events_path.write_text(payload + "\n", encoding="utf-8")
    return events_path


def _event(control_key: str, pin: int, control_type: str = "button") -> Dict[str, Any]:
    return {
        "control_key": control_key,
        "pin": pin,
        "keycode": f"PIN_{pin}",
        "control_type": control_type,
    }


def test_check_drift_no_events(recovery_env: Tuple[Path, Dict[str, List[str]]]) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})

    comparison = _service(root, manifest).check_drift()

    assert comparison.mismatches == []
    assert comparison.unmapped_logical == []
    assert comparison.unmapped_physical == []


def test_check_drift_matching_pins(recovery_env: Tuple[Path, Dict[str, List[str]]]) -> None:
    root, manifest = recovery_env
    _write_controls(
        root,
        {
            "btn_a": {"pin": 5, "type": "button"},
            "btn_b": {"pin": 7, "type": "button"},
        },
    )
    _write_teach_events(root, [_event("btn_a", 5), _event("btn_b", 7)])

    comparison = _service(root, manifest).check_drift()

    assert comparison.mismatches == []
    assert comparison.unmapped_logical == []
    assert comparison.unmapped_physical == []


def test_check_drift_mismatched_pin(
    recovery_env: Tuple[Path, Dict[str, List[str]]],
) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    _write_teach_events(root, [_event("btn_a", 7)])

    comparison = _service(root, manifest).check_drift()

    assert comparison.mismatches == [
        {"control_key": "btn_a", "expected_pin": 5, "detected_pin": 7}
    ]
    assert comparison.unmapped_logical == []
    assert comparison.unmapped_physical == []


def test_generate_drift_report_clean(
    recovery_env: Tuple[Path, Dict[str, List[str]]],
) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    _write_teach_events(root, [_event("btn_a", 5)])

    report = _service(root, manifest, device_id="panel-a").generate_drift_report()

    assert report["has_drift"] is False
    assert report["device_id"] == "panel-a"
    assert "all mappings match" in report["summary"]
    assert report["mismatches"] == []
    assert report["unmapped_controls"] == []
    assert report["new_controls"] == []
    assert report["checked_at"]


def test_generate_drift_report_with_mismatches(
    recovery_env: Tuple[Path, Dict[str, List[str]]],
) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    _write_teach_events(root, [_event("btn_a", 7)])

    report = _service(root, manifest).generate_drift_report()

    assert report["has_drift"] is True
    assert "1 pin(s) drifted" in report["summary"]
    assert report["mismatches"][0]["control_key"] == "btn_a"


def test_generate_drift_report_unmapped_logical(
    recovery_env: Tuple[Path, Dict[str, List[str]]],
) -> None:
    root, manifest = recovery_env
    _write_controls(
        root,
        {
            "btn_a": {"pin": 5, "type": "button"},
            "btn_b": {"pin": 7, "type": "button"},
        },
    )
    _write_teach_events(root, [_event("btn_a", 5)])

    report = _service(root, manifest).generate_drift_report()

    assert report["has_drift"] is True
    assert report["unmapped_controls"] == ["btn_b"]
    assert "1 expected control(s) not detected" in report["summary"]


def test_auto_heal_no_drift(recovery_env: Tuple[Path, Dict[str, List[str]]]) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    _write_teach_events(root, [_event("btn_a", 5)])

    result = _service(root, manifest).auto_heal()

    assert result["action"] == "no_drift"
    assert result["drift_report"]["has_drift"] is False
    assert result["apply_report"] is None


def test_auto_heal_dry_run(recovery_env: Tuple[Path, Dict[str, List[str]]]) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    _write_teach_events(root, [_event("btn_a", 7)])

    result = _service(root, manifest).auto_heal(dry_run=True)

    assert result["action"] == "preview"
    assert result["drift_report"]["has_drift"] is True
    assert result["apply_report"]["dry_run"] is True
    assert result["apply_report"]["changes_count"] > 0
    assert _read_controls(root)["mappings"]["btn_a"]["pin"] == 5


def test_auto_heal_apply(recovery_env: Tuple[Path, Dict[str, List[str]]]) -> None:
    root, manifest = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    _write_teach_events(root, [_event("btn_a", 7)])

    result = _service(root, manifest).auto_heal(dry_run=False)

    assert result["action"] == "healed"
    assert result["apply_report"]["success"] is True
    assert result["apply_report"]["changes_count"] == 1
    assert _read_controls(root)["mappings"]["btn_a"] == {"pin": 7, "type": "button"}


def test_apply_mapping_refuses_unsanctioned_path(
    recovery_env: Tuple[Path, Dict[str, List[str]]],
) -> None:
    root, _ = recovery_env
    _write_controls(root, {"btn_a": {"pin": 5, "type": "button"}})
    service = _service(root, {"sanctioned_paths": ["state/controller"]})

    report, preview = service.apply_mapping(
        {"mappings": {"btn_a": {"pin": 7, "type": "button"}}},
        dry_run=False,
    )

    assert report.success is False
    assert report.changes_count == 0
    assert report.errors == [
        "Target mapping file is not in sanctioned paths; refusing to write."
    ]
    assert preview["changes_count"] == 0
    assert _read_controls(root)["mappings"]["btn_a"]["pin"] == 5
