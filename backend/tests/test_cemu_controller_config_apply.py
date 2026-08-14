import ast
from datetime import datetime, timezone
import hashlib
import inspect
import json
import os
from pathlib import Path

import backend.services.cemu_controller_config_apply as cemu_apply
import backend.services.cemu_controller_config_backup as cemu_backup
from backend.services.canonical_to_cemu_profile_preview import (
    render_canonical_to_cemu_profile_pair_preview,
)
from backend.services.cemu_controller_config_apply import (
    REQUIRED_CONFIRMATION_PHRASE,
    apply_cemu_controller_profile,
    apply_cemu_native_controller_profile_pair,
)
from backend.services.cemu_environmental_proof import build_cemu_environmental_proof
from backend.services.console_wizard_domains import LIVE_WRITE_DOMAIN_IDS


PROFILE_XML = """<?xml version="1.0" encoding="utf-8"?>
<controllerProfile name="Arcade P1">
  <type>Wii U GamePad</type>
  <api>XInput</api>
  <device>Arcade Encoder</device>
  <mappings>
    <button name="ButtonA">button_0</button>
  </mappings>
</controllerProfile>
"""


PROPOSED_XML = PROFILE_XML.replace("button_0", "button_1")
EMULATED_CONTROLLER_XML = """<?xml version="1.0" encoding="utf-8"?>
<emulated_controller>
  <controller>
    <mappings>
      <entry>
        <mapping>1</mapping>
        <button>0</button>
      </entry>
    </mappings>
  </controller>
</emulated_controller>
"""
PROPOSED_EMULATED_CONTROLLER_XML = EMULATED_CONTROLLER_XML.replace(
    "<button>0</button>",
    "<button>1</button>",
)
FIXED_NOW = datetime(2026, 5, 18, 15, 30, 12, 123456, tzinfo=timezone.utc)
FIXED_STAMP = "20260518T153012123456Z"


def _profile_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )


def _settings_path(root: Path) -> Path:
    return root / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"


def _write_settings_with_legacy_wizard_nodes(root: Path) -> tuple[Path, bytes, bytes]:
    path = _settings_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    original = (
        b'<?xml version="1.0" encoding="utf-8"?>\r\n'
        b'<content><keep value="operator" />'
        b'<cemu_preview>preserve nothing wizard_snapshot_mapping</cemu_preview>'
        b'<controller0>legacy cemu_controller_profile_live_intent</controller0>'
        b'<keep2>unchanged</keep2></content>\r\n'
    )
    expected = (
        b'<?xml version="1.0" encoding="utf-8"?>\r\n'
        b'<content><keep value="operator" />'
        b'<keep2>unchanged</keep2></content>\r\n'
    )
    path.write_bytes(original)
    return path, original, expected


def _metadata_path(root: Path) -> Path:
    return (
        root
        / ".aa"
        / "backups"
        / "cemu"
        / "controller_profile_xml"
        / "20260518"
        / "controller0.xml.bak.metadata.json"
    )


def _write_profile(root: Path, text: str = PROFILE_XML) -> Path:
    path = _profile_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_metadata(
    root: Path,
    *,
    target_path: Path,
    config_kind: str = "controller_profile_xml",
    backup_schema: str = "cemu_controller_config_backup_v1",
    proof_hash: str | None = None,
    sha256_before: str | None = None,
) -> Path:
    if proof_hash is None:
        proof_hash = build_cemu_environmental_proof(root, running_process_names=[])["proof_hash"]
    if sha256_before is None:
        sha256_before = hashlib.sha256(target_path.read_bytes()).hexdigest()

    path = _metadata_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "backup_schema": backup_schema,
        "emulator": "cemu",
        "config_kind": config_kind,
        "original_path": str(target_path.resolve()),
        "original_relative_path": target_path.resolve().relative_to(root).as_posix(),
        "sha256_before": sha256_before,
        "environmental_proof_hash": proof_hash,
    }
    path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _write_happy_path_fixture(root: Path) -> tuple[Path, Path]:
    target_path = _write_profile(root)
    metadata_path = _write_metadata(root, target_path=target_path)
    return target_path, metadata_path


def _apply(root: Path, metadata_path: Path, proposed_xml_text: str = PROPOSED_XML, **kwargs):
    return apply_cemu_controller_profile(
        root,
        backup_metadata_path=metadata_path,
        proposed_xml_text=proposed_xml_text,
        operator_consent=kwargs.pop("operator_consent", True),
        operator_confirmation_phrase=kwargs.pop("operator_confirmation_phrase", REQUIRED_CONFIRMATION_PHRASE),
        running_process_names=kwargs.pop("running_process_names", []),
        **kwargs,
    )


def _audit_log_path(root: Path) -> Path:
    return root / ".aa" / "audit" / "cemu" / "apply_log.jsonl"


def _audit_lines(root: Path):
    return [
        json.loads(line)
        for line in _audit_log_path(root).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _native_pair_profile_xml(profile_type: str, slot: int) -> str:
    entries = "\n".join(
        f"      <entry><mapping>{mapping_id}</mapping><button>99</button></entry>"
        for mapping_id in (*range(1, 11), *range(12, 26))
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<emulated_controller>\n"
        f"  <type>{profile_type}</type>\n"
        "  <controller>\n"
        "    <api>XInput</api>\n"
        f"    <uuid>{slot}</uuid>\n"
        f"    <display_name>Controller {slot + 1}</display_name>\n"
        "    <mappings>\n"
        f"{entries}\n"
        "    </mappings>\n"
        "  </controller>\n"
        "  <futureSetting enabled=\"yes\">preserved</futureSetting>\n"
        "</emulated_controller>\n"
    )


def _native_pair_intent(player: int, slot: int) -> dict:
    button_controls = {
        "south": 0,
        "east": 1,
        "west": 2,
        "north": 3,
        "left_shoulder": 4,
        "right_shoulder": 5,
        "select": 8,
        "start": 9,
        "left_stick_press": 10,
        "right_stick_press": 11,
    }
    return {
        "schema_version": "1.0.0",
        "mapping_kind": "wizard_gamepad",
        "players": [{
            "player_index": player,
            "digital_controls": {
                key: {"input_kind": "button", "button_index": value}
                for key, value in button_controls.items()
            },
            "dpad": {
                f"dpad_{direction}": {
                    "input_kind": "hat",
                    "hat_index": 0,
                    "hat_direction": direction,
                }
                for direction in ("up", "down", "left", "right")
            },
            "analog_controls": {
                "left_stick_x": {"input_kind": "axis", "axis_index": 0},
                "left_stick_y": {"input_kind": "axis", "axis_index": 1},
                "right_stick_x": {"input_kind": "axis", "axis_index": 3},
                "right_stick_y": {"input_kind": "axis", "axis_index": 4},
            },
            "triggers": {
                "left_trigger": {"input_kind": "axis", "axis_index": 2},
                "right_trigger": {"input_kind": "axis", "axis_index": 5},
            },
        }],
        "controller_binding": {
            "api": "XInput",
            "slot": slot,
            "source": "live_device_scan",
            "connected": True,
        },
    }


def _write_native_pair_fixture(root: Path) -> tuple[dict[str, Path], Path]:
    profile_root = root / "LaunchBox" / "Emulators" / "Cemu" / "controllerProfiles"
    profile_root.mkdir(parents=True, exist_ok=True)
    paths = {
        "controller0.xml": profile_root / "controller0.xml",
        "controller1.xml": profile_root / "controller1.xml",
    }
    paths["controller0.xml"].write_text(
        _native_pair_profile_xml("Wii U GamePad", 0),
        encoding="utf-8",
    )
    paths["controller1.xml"].write_text(
        _native_pair_profile_xml("Wii U Pro Controller", 1),
        encoding="utf-8",
    )
    settings_path = profile_root.parent / "settings.xml"
    settings_path.write_text(
        '<content><controller_profile_refs preserved="true" /></content>\n',
        encoding="utf-8",
    )
    return paths, settings_path


def _native_pair_preview(paths: dict[str, Path]) -> dict:
    return render_canonical_to_cemu_profile_pair_preview(
        {
            1: paths["controller0.xml"].read_text(encoding="utf-8"),
            2: paths["controller1.xml"].read_text(encoding="utf-8"),
        },
        {1: _native_pair_intent(1, 0), 2: _native_pair_intent(2, 1)},
    )


def _native_pair_hashes(paths: dict[str, Path]) -> dict[str, str]:
    return {
        profile_id: hashlib.sha256(path.read_bytes()).hexdigest()
        for profile_id, path in paths.items()
    }


def _apply_native_pair(root: Path, paths: dict[str, Path], **kwargs):
    return apply_cemu_native_controller_profile_pair(
        root,
        pair_preview=kwargs.pop("pair_preview", _native_pair_preview(paths)),
        expected_sha256_by_profile=kwargs.pop(
            "expected_sha256_by_profile",
            _native_pair_hashes(paths),
        ),
        setup_transaction_authorized=kwargs.pop("setup_transaction_authorized", True),
        running_process_names=kwargs.pop("running_process_names", []),
        **kwargs,
    )


def _mock_path_as_symlink(monkeypatch, marked_path: Path) -> None:
    original_is_symlink = Path.is_symlink
    marked_key = os.path.abspath(str(marked_path)).casefold()

    def marked_only(path):
        if os.path.abspath(str(path)).casefold() == marked_key:
            return True
        return original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", marked_only)


def test_happy_path_writes_target_audit_log_and_preserves_metadata(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    metadata_before = metadata_path.read_bytes()
    proposed_bytes = PROPOSED_XML.encode("utf-8")

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "applied"
    assert result["apply_succeeded"] is True
    assert target_path.read_bytes() == proposed_bytes
    assert result["sha256_after"] == hashlib.sha256(proposed_bytes).hexdigest()
    assert result["sha256_after"] == result["proposed_sha256"]
    assert result["bytes_written"] == len(proposed_bytes)
    assert result["audit_log_written"] is True
    assert metadata_path.read_bytes() == metadata_before

    audit_line = _audit_lines(tmp_path)[0]
    assert audit_line["status"] == "applied"
    assert audit_line["target_relative_path"] == "LaunchBox/Emulators/Cemu/controllerProfiles/controller0.xml"
    assert audit_line["backup_metadata_relative_path"].startswith(".aa/backups/cemu/")
    assert audit_line["confirmation_phrase_provided"] is True
    assert REQUIRED_CONFIRMATION_PHRASE not in json.dumps(audit_line)


def test_happy_path_writes_native_emulated_controller_root(tmp_path):
    target_path = _write_profile(tmp_path, EMULATED_CONTROLLER_XML)
    metadata_path = _write_metadata(tmp_path, target_path=target_path)
    proposed_bytes = PROPOSED_EMULATED_CONTROLLER_XML.encode("utf-8")

    result = _apply(
        tmp_path,
        metadata_path,
        proposed_xml_text=PROPOSED_EMULATED_CONTROLLER_XML,
    )

    assert result["status"] == "applied"
    assert result["apply_succeeded"] is True
    assert target_path.read_bytes() == proposed_bytes
    assert result["plan"]["proposed_parse"]["root_tag"] == "emulated_controller"
    assert result["sha256_after"] == hashlib.sha256(proposed_bytes).hexdigest()


def test_apply_removes_only_verified_legacy_wizard_settings_nodes_transactionally(tmp_path):
    target_path = _write_profile(tmp_path)
    settings_path, _, expected_settings = _write_settings_with_legacy_wizard_nodes(tmp_path)
    metadata_path = _write_metadata(tmp_path, target_path=target_path)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "applied"
    assert target_path.read_text(encoding="utf-8") == PROPOSED_XML
    assert settings_path.read_bytes() == expected_settings
    assert result["settings_cleanup"]["status"] == "applied"
    assert result["settings_cleanup"]["removed_nodes"] == 2
    assert result["settings_cleanup"]["settings_relative_path"].endswith("/settings.xml")
    assert (tmp_path / result["settings_cleanup"]["backup_relative_path"]).is_file()
    assert (tmp_path / result["settings_cleanup"]["metadata_relative_path"]).is_file()
    assert _audit_lines(tmp_path)[0]["settings_cleanup"]["removed_nodes"] == 2


def test_settings_cleanup_failure_rolls_back_controller_and_settings_bytes(tmp_path, monkeypatch):
    target_path = _write_profile(tmp_path)
    settings_path, original_settings, _ = _write_settings_with_legacy_wizard_nodes(tmp_path)
    metadata_path = _write_metadata(tmp_path, target_path=target_path)
    original_replace = os.replace

    def fail_settings_replace(source, destination):
        if Path(destination).resolve() == settings_path.resolve() and ".tmp." in Path(source).name:
            raise OSError("settings replace denied")
        return original_replace(source, destination)

    monkeypatch.setattr(cemu_apply.os, "replace", fail_settings_replace)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "settings_cleanup_failed_rolled_back"
    assert result["rollback_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML
    assert settings_path.read_bytes() == original_settings
    assert not _audit_log_path(tmp_path).exists()


def test_refuses_when_operator_consent_missing(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    result = _apply(tmp_path, metadata_path, operator_consent=False)

    assert result["status"] == "operator_consent_missing"
    assert result["apply_succeeded"] is False
    assert target_path.read_bytes() == before
    assert not _audit_log_path(tmp_path).exists()


def test_refuses_when_confirmation_phrase_wrong(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    result = _apply(tmp_path, metadata_path, operator_confirmation_phrase="WRONG")

    assert result["status"] == "operator_confirmation_phrase_mismatch"
    assert result["confirmation_phrase_provided"] is True
    assert REQUIRED_CONFIRMATION_PHRASE not in json.dumps(result, default=str)
    assert target_path.read_bytes() == before


def test_refuses_when_confirmation_phrase_empty(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _apply(tmp_path, metadata_path, operator_confirmation_phrase="")

    assert result["status"] == "operator_confirmation_phrase_mismatch"
    assert result["confirmation_phrase_provided"] is False
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML


def test_refuses_when_confirmation_phrase_wrong_case(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _apply(
        tmp_path,
        metadata_path,
        operator_confirmation_phrase=REQUIRED_CONFIRMATION_PHRASE.lower(),
    )

    assert result["status"] == "operator_confirmation_phrase_mismatch"
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML


def test_refuses_when_e_plan_is_not_ready(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    def not_ready_plan(*args, **kwargs):
        return {
            "ready_to_apply": False,
            "blockers": [{"id": "operator_consent", "reason": "blocked for test"}],
            "backup_metadata": None,
            "environmental_proof": None,
        }

    monkeypatch.setattr(cemu_apply, "plan_cemu_controller_profile_apply", not_ready_plan)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "plan_not_ready"
    assert result["warnings"][0]["code"] == "operator_consent"
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML


def test_refuses_when_cemu_exe_is_running(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _apply(tmp_path, metadata_path, running_process_names=["Cemu.exe"])

    assert result["status"] == "plan_not_ready"
    assert any(warning["code"] == "cemu_process_dead" for warning in result["warnings"])
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML


def test_refuses_when_environmental_proof_drifted_after_plan(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    original_build_proof = cemu_apply.build_cemu_environmental_proof

    def changed_proof(*args, **kwargs):
        proof = dict(original_build_proof(*args, **kwargs))
        proof["proof_hash"] = "changed-proof-hash"
        return proof

    monkeypatch.setattr(cemu_apply, "build_cemu_environmental_proof", changed_proof)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "environmental_proof_drifted_between_plan_and_apply"
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML


def test_refuses_when_target_mutates_between_plan_and_apply(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    original_plan = cemu_apply.plan_cemu_controller_profile_apply

    def mutate_after_plan(*args, **kwargs):
        plan = original_plan(*args, **kwargs)
        target_path.write_text(PROFILE_XML.replace("button_0", "button_9"), encoding="utf-8")
        return plan

    monkeypatch.setattr(cemu_apply, "plan_cemu_controller_profile_apply", mutate_after_plan)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "target_drifted_between_plan_and_apply"
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML.replace("button_0", "button_9")


def test_refuses_when_temp_path_already_exists(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    monkeypatch.setattr(cemu_apply, "_utc_now", lambda: FIXED_NOW)
    temp_path = target_path.parent / f"{target_path.name}.tmp.{FIXED_STAMP}"
    temp_path.write_text("occupied\n", encoding="utf-8")

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "temp_path_already_exists"
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML
    assert temp_path.read_text(encoding="utf-8") == "occupied\n"


def test_refuses_when_backup_metadata_is_settings_xml(tmp_path):
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text("<settings />\n", encoding="utf-8")
    metadata_path = _write_metadata(tmp_path, target_path=settings_path, config_kind="cemu_settings")

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "plan_not_ready"
    assert any(warning["code"] == "backup_metadata_valid" for warning in result["warnings"])
    assert settings_path.read_text(encoding="utf-8") == "<settings />\n"


def test_refuses_when_backup_metadata_path_is_outside_drive_root(tmp_path):
    _write_profile(tmp_path)
    outside = tmp_path.parent / "outside-cemu-apply.metadata.json"
    outside.write_text("{}\n", encoding="utf-8")

    result = _apply(tmp_path, outside)

    assert result["status"] == "plan_not_ready"
    assert result["apply_succeeded"] is False


def test_replace_failure_cleans_temp_and_keeps_target_unchanged(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    def fail_replace(*args, **kwargs):
        raise OSError("replace denied")

    monkeypatch.setattr(cemu_apply.os, "replace", fail_replace)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "temp_written_replace_failed"
    assert result["temp_cleanup_attempted"] is True
    assert result["temp_cleanup_succeeded"] is True
    assert not Path(result["temp_path"]).exists()
    assert target_path.read_bytes() == before


def test_fsync_failure_cleans_temp_before_replace_and_keeps_target_unchanged(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    before = target_path.read_bytes()

    def fail_fsync(*args, **kwargs):
        raise OSError("fsync denied")

    monkeypatch.setattr(cemu_apply.os, "fsync", fail_fsync)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "temp_write_failed"
    assert result["temp_cleanup_attempted"] is True
    assert result["temp_cleanup_succeeded"] is True
    assert not Path(result["temp_path"]).exists()
    assert target_path.read_bytes() == before


def test_atomicity_target_changes_only_at_replace(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    old_bytes = target_path.read_bytes()
    proposed_bytes = PROPOSED_XML.encode("utf-8")
    original_replace = os.replace
    observations = []

    def observing_replace(src, dst):
        observations.append(("before", Path(dst).read_bytes()))
        original_replace(src, dst)
        observations.append(("after", Path(dst).read_bytes()))

    monkeypatch.setattr(cemu_apply.os, "replace", observing_replace)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "applied"
    assert observations == [("before", old_bytes), ("after", proposed_bytes)]


def test_backup_metadata_immutable_on_happy_path_and_refusal(tmp_path):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    happy_before = metadata_path.read_bytes()
    happy = _apply(tmp_path, metadata_path)
    happy_after = metadata_path.read_bytes()

    target_path.write_text(PROFILE_XML, encoding="utf-8")
    refusal_metadata = _write_metadata(tmp_path, target_path=target_path)
    refusal_before = refusal_metadata.read_bytes()
    refusal = _apply(tmp_path, refusal_metadata, operator_confirmation_phrase="WRONG")
    refusal_after = refusal_metadata.read_bytes()

    assert happy["status"] == "applied"
    assert happy_after == happy_before
    assert refusal["status"] == "operator_confirmation_phrase_mismatch"
    assert refusal_after == refusal_before


def test_original_target_path_is_never_opened_for_write_directly(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)
    original_open = Path.open

    def fail_if_target_is_opened_for_write(self, mode="r", *args, **kwargs):
        if Path(self).resolve() == target_path.resolve() and any(flag in mode for flag in ("w", "a", "x", "+")):
            raise AssertionError("Target file must not be opened directly for write")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_if_target_is_opened_for_write)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "applied"
    assert target_path.read_text(encoding="utf-8") == PROPOSED_XML


def test_audit_log_line_shape_and_timestamp(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _apply(tmp_path, metadata_path)
    audit_line = _audit_lines(tmp_path)[0]

    assert result["status"] == "applied"
    assert set(audit_line) == {
        "utc_iso",
        "target_relative_path",
        "backup_metadata_relative_path",
        "sha256_before",
        "sha256_after",
        "proposed_sha256",
        "environmental_proof_hash_before",
        "environmental_proof_hash_after",
        "operator_consent",
        "confirmation_phrase_provided",
        "status",
        "apply_schema_version",
        "generated_by",
    }
    assert audit_line["utc_iso"].endswith("Z")
    datetime.fromisoformat(audit_line["utc_iso"].replace("Z", "+00:00"))
    assert isinstance(audit_line["confirmation_phrase_provided"], bool)
    assert REQUIRED_CONFIRMATION_PHRASE not in json.dumps(audit_line)


def test_audit_log_failure_after_replace_reports_truth(tmp_path, monkeypatch):
    target_path, metadata_path = _write_happy_path_fixture(tmp_path)

    def fail_audit(*args, **kwargs):
        raise OSError("audit denied")

    monkeypatch.setattr(cemu_apply, "_append_audit_log_line", fail_audit)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "audit_log_failed_rolled_back"
    assert result["apply_succeeded"] is False
    assert result["rollback_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML
    assert result["audit_log_written"] is False
    assert any("audit denied" in warning["reason"] for warning in result["warnings"])


def test_audit_failure_rolls_back_controller_and_settings_cleanup(tmp_path, monkeypatch):
    target_path = _write_profile(tmp_path)
    settings_path, original_settings, _ = _write_settings_with_legacy_wizard_nodes(tmp_path)
    metadata_path = _write_metadata(tmp_path, target_path=target_path)

    def fail_audit(*args, **kwargs):
        raise OSError("audit denied")

    monkeypatch.setattr(cemu_apply, "_append_audit_log_line", fail_audit)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "audit_log_failed_rolled_back"
    assert result["rollback_succeeded"] is True
    assert target_path.read_text(encoding="utf-8") == PROFILE_XML
    assert settings_path.read_bytes() == original_settings


def test_live_write_domains_remain_retroarch_only(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _apply(tmp_path, metadata_path)

    assert result["status"] == "applied"
    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }


def test_native_pair_apply_stages_both_then_replaces_both_and_audits_privately(
    tmp_path,
    monkeypatch,
):
    paths, settings_path = _write_native_pair_fixture(tmp_path)
    preview = _native_pair_preview(paths)
    original_bytes = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    settings_before = settings_path.read_bytes()
    events = []
    original_write_temp = cemu_apply._write_temp_file
    original_replace = cemu_apply.os.replace

    def observe_stage(path, value):
        if ".aa-pair.tmp" in Path(path).name:
            events.append(f"stage:{Path(path).name}")
        return original_write_temp(path, value)

    def observe_replace(source, destination):
        if Path(destination).name in {"controller0.xml", "controller1.xml"}:
            events.append(f"replace:{Path(destination).name}")
        return original_replace(source, destination)

    monkeypatch.setattr(cemu_apply, "_write_temp_file", observe_stage)
    monkeypatch.setattr(cemu_apply.os, "replace", observe_replace)
    monkeypatch.setattr(
        cemu_apply,
        "_prepare_settings_cleanup",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Pair Apply must not run legacy settings cleanup")
        ),
    )
    monkeypatch.setattr(
        cemu_apply,
        "apply_cemu_controller_profile",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("Pair Apply must not call legacy single-profile Apply")
        ),
    )
    for helper_name in ("_apply_settings_cleanup", "_rollback_settings_cleanup"):
        monkeypatch.setattr(
            cemu_apply,
            helper_name,
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("Pair Apply must not call legacy settings cleanup")
            ),
        )

    result = _apply_native_pair(tmp_path, paths, pair_preview=preview)

    assert result["status"] == "applied"
    assert result["apply_succeeded"] is True
    assert result["live_mutation_started"] is True
    assert [event.split(":", 1)[0] for event in events] == [
        "stage",
        "stage",
        "replace",
        "replace",
    ]
    assert [event for event in events if event.startswith("replace:")] == [
        "replace:controller0.xml",
        "replace:controller1.xml",
    ]
    assert settings_path.read_bytes() == settings_before
    for row in preview["profiles"]:
        profile_id = row["profile_id"]
        assert paths[profile_id].read_bytes() == row["preview"]["proposed_xml_text"].encode("utf-8")
        assert paths[profile_id].read_bytes() != original_bytes[profile_id]

    manifest_path = tmp_path / result["backup"]["manifest_relative_path"]
    manifest_before = manifest_path.read_bytes()
    assert hashlib.sha256(manifest_before).hexdigest() == result["backup"]["manifest_sha256"]
    assert result["audit_log_written"] is True
    audit = _audit_lines(tmp_path)[0]
    assert audit["generated_by"] == "cemu_native_controller_profile_pair_apply_v1"
    assert [target["profile_id"] for target in audit["targets"]] == [
        "controller0.xml",
        "controller1.xml",
    ]
    serialized = json.dumps({"result": result, "audit": audit}, sort_keys=True)
    assert str(tmp_path.resolve()) not in serialized
    assert "proposed_xml_text" not in serialized
    assert "device_fingerprint" not in serialized
    assert manifest_path.read_bytes() == manifest_before


def test_native_pair_no_changes_skips_backup_audit_and_live_write(tmp_path, monkeypatch):
    paths, settings_path = _write_native_pair_fixture(tmp_path)
    first_preview = _native_pair_preview(paths)
    for row in first_preview["profiles"]:
        paths[row["profile_id"]].write_text(
            row["preview"]["proposed_xml_text"],
            encoding="utf-8",
        )
    preview = _native_pair_preview(paths)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    settings_before = settings_path.read_bytes()
    monkeypatch.setattr(
        cemu_apply,
        "backup_cemu_native_controller_profile_pair",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("No-change pair Apply must not create a backup")
        ),
    )

    result = _apply_native_pair(tmp_path, paths, pair_preview=preview)

    assert result["status"] == "unchanged"
    assert result["live_mutation_started"] is False
    assert result["audit_log_written"] is False
    assert not _audit_log_path(tmp_path).exists()
    assert settings_path.read_bytes() == settings_before
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_p2_stage_failure_keeps_both_live_profiles_unchanged(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_write_temp = cemu_apply._write_temp_file

    def fail_p2_stage(path, value):
        if Path(path).name.startswith(".controller1.xml"):
            raise OSError("private stage detail")
        return original_write_temp(path, value)

    monkeypatch.setattr(cemu_apply, "_write_temp_file", fail_p2_stage)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "temp_stage_failed"
    assert result["live_mutation_started"] is False
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert not list(tmp_path.rglob("*.aa-pair.tmp"))
    assert "private stage detail" not in json.dumps(result)


def test_native_pair_second_replace_failure_restores_first_and_verifies_both(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_replace = cemu_apply.os.replace

    def fail_p2_replace(source, destination):
        if Path(destination).name == "controller1.xml" and ".aa-pair.tmp" in Path(source).name:
            raise OSError("private replace detail")
        return original_replace(source, destination)

    monkeypatch.setattr(cemu_apply.os, "replace", fail_p2_replace)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "failed_rolled_back"
    assert result["failure_code"] == "replace_failed"
    assert result["rollback_attempted"] is True
    assert result["rollback_succeeded"] is True
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert all(target["rollback_verified"] for target in result["targets"])
    assert "private replace detail" not in json.dumps(result)


def test_native_pair_first_replace_exception_after_mutation_is_detected_and_rolled_back(
    tmp_path,
    monkeypatch,
):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_replace = cemu_apply.os.replace

    def replace_p1_then_raise(source, destination):
        if Path(destination).name == "controller0.xml" and ".aa-pair.tmp" in Path(source).name:
            original_replace(source, destination)
            raise OSError("replace reported late")
        return original_replace(source, destination)

    monkeypatch.setattr(cemu_apply.os, "replace", replace_p1_then_raise)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "failed_rolled_back"
    assert result["failure_code"] == "replace_failed"
    assert result["live_mutation_started"] is True
    assert result["rollback_succeeded"] is True
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert "replace reported late" not in json.dumps(result)


def test_native_pair_detects_external_p2_drift_between_replaces_without_overwriting_it(
    tmp_path,
    monkeypatch,
):
    paths, _ = _write_native_pair_fixture(tmp_path)
    p1_before = paths["controller0.xml"].read_bytes()
    external_p2 = paths["controller1.xml"].read_bytes().replace(
        b"<button>99</button>",
        b"<button>98</button>",
        1,
    )
    original_guard = cemu_apply._native_pair_runtime_guard
    calls = 0

    def drift_before_between_guard(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            paths["controller1.xml"].write_bytes(external_p2)
        return original_guard(**kwargs)

    monkeypatch.setattr(cemu_apply, "_native_pair_runtime_guard", drift_before_between_guard)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "rollback_failed"
    assert result["failure_code"] == "target_drifted_during_apply"
    assert result["recovery_required"] is True
    assert paths["controller0.xml"].read_bytes() == p1_before
    assert paths["controller1.xml"].read_bytes() == external_p2
    assert result["targets"][1]["replaced"] is False


def test_native_pair_readback_failure_rolls_back_both_profiles(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    monkeypatch.setattr(
        cemu_apply,
        "_native_pair_verify_final_targets",
        lambda _states: cemu_apply._warning(
            "readback", "readback_failed", "Exact pair readback failed."
        ),
    )

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "failed_rolled_back"
    assert result["failure_code"] == "readback_failed"
    assert result["rollback_succeeded"] is True
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_audit_fsync_failure_removes_false_applied_record_and_rolls_back(
    tmp_path,
    monkeypatch,
):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    audit_path = _audit_log_path(tmp_path)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    original_audit = b'{"prior":"preserved"}\n'
    audit_path.write_bytes(original_audit)
    original_sync = cemu_apply._sync_native_pair_audit_file
    calls = 0

    def fail_after_first_sync(audit_file):
        nonlocal calls
        calls += 1
        original_sync(audit_file)
        if calls == 1:
            raise OSError("fsync completion uncertain")

    monkeypatch.setattr(cemu_apply, "_sync_native_pair_audit_file", fail_after_first_sync)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "failed_rolled_back"
    assert result["failure_code"] == "audit_log_failed"
    assert result["rollback_succeeded"] is True
    assert result["recovery_required"] is False
    assert audit_path.read_bytes() == original_audit
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert "fsync completion uncertain" not in json.dumps(result)


def test_native_pair_uncertain_audit_cleanup_requires_recovery_even_when_profiles_restore(
    tmp_path,
    monkeypatch,
):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    calls = 0

    def always_fail_audit_sync(_audit_file):
        nonlocal calls
        calls += 1
        raise OSError("persistent audit storage failure")

    monkeypatch.setattr(cemu_apply, "_sync_native_pair_audit_file", always_fail_audit_sync)

    result = _apply_native_pair(tmp_path, paths)

    assert calls == 2
    assert result["status"] == "rollback_failed"
    assert result["failure_code"] == "audit_log_cleanup_failed"
    assert result["rollback_succeeded"] is False
    assert result["recovery_required"] is True
    assert all(target["rollback_verified"] for target in result["targets"])
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert "persistent audit storage failure" not in json.dumps(result)


def test_native_pair_audit_checkpoint_failure_cannot_bypass_profile_rollback(
    tmp_path,
    monkeypatch,
):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    audit_path = _audit_log_path(tmp_path).resolve()
    original_is_file = Path.is_file

    def fail_audit_checkpoint(path):
        if Path(path).resolve() == audit_path:
            raise OSError("private audit checkpoint path")
        return original_is_file(path)

    monkeypatch.setattr(Path, "is_file", fail_audit_checkpoint)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "rollback_failed"
    assert result["failure_code"] == "audit_log_cleanup_failed"
    assert result["recovery_required"] is True
    assert all(target["rollback_verified"] for target in result["targets"])
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert "private audit checkpoint path" not in json.dumps(result)


def test_native_pair_rollback_failure_is_reported_without_false_success(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    original_replace = cemu_apply.os.replace
    original_rollback = cemu_apply._rollback_native_pair_target

    def fail_p2_replace(source, destination):
        if Path(destination).name == "controller1.xml" and ".aa-pair.tmp" in Path(source).name:
            raise OSError("replace denied")
        return original_replace(source, destination)

    def fail_p1_rollback(root, state):
        if state["profile_id"] == "controller0.xml":
            return False, cemu_apply._warning("rollback", "rollback_failed", "private rollback detail")
        return original_rollback(root, state)

    monkeypatch.setattr(cemu_apply.os, "replace", fail_p2_replace)
    monkeypatch.setattr(cemu_apply, "_rollback_native_pair_target", fail_p1_rollback)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "rollback_failed"
    assert result["rollback_succeeded"] is False
    assert result["apply_succeeded"] is False
    assert "private rollback detail" not in json.dumps(result)


def test_native_pair_tampered_manifest_blocks_before_live_mutation(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_backup = cemu_apply.backup_cemu_native_controller_profile_pair

    def tamper_manifest(*args, **kwargs):
        result = original_backup(*args, **kwargs)
        manifest_path = tmp_path / result["manifest_relative_path"]
        manifest_path.write_bytes(manifest_path.read_bytes() + b" ")
        return result

    monkeypatch.setattr(cemu_apply, "backup_cemu_native_controller_profile_pair", tamper_manifest)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "backup_manifest_invalid"
    assert result["live_mutation_started"] is False
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_tampered_backup_artifact_blocks_before_live_mutation(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_backup = cemu_apply.backup_cemu_native_controller_profile_pair

    def tamper_p2_backup(*args, **kwargs):
        result = original_backup(*args, **kwargs)
        p2_backup = tmp_path / result["targets"][1]["backup_relative_path"]
        p2_backup.write_bytes(b"tampered pair backup")
        return result

    monkeypatch.setattr(cemu_apply, "backup_cemu_native_controller_profile_pair", tamper_p2_backup)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "backup_manifest_invalid"
    assert result["live_mutation_started"] is False
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_oversized_manifest_is_rejected_before_json_parse(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_backup = cemu_apply.backup_cemu_native_controller_profile_pair
    parse_calls = 0
    original_loads = cemu_apply.json.loads

    def oversized_manifest(*args, **kwargs):
        result = original_backup(*args, **kwargs)
        manifest_path = tmp_path / result["manifest_relative_path"]
        oversized = b"{" + (b" " * cemu_apply.NATIVE_PAIR_MANIFEST_MAX_BYTES)
        manifest_path.write_bytes(oversized)
        result["manifest_sha256"] = hashlib.sha256(oversized).hexdigest()
        return result

    def observe_parse(value):
        nonlocal parse_calls
        parse_calls += 1
        return original_loads(value)

    monkeypatch.setattr(cemu_apply, "backup_cemu_native_controller_profile_pair", oversized_manifest)
    monkeypatch.setattr(cemu_apply.json, "loads", observe_parse)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "backup_manifest_invalid"
    assert parse_calls == 0
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_digest_is_recomputed_from_live_checkpoint(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_backup = cemu_apply.backup_cemu_native_controller_profile_pair

    def forge_matching_result_and_manifest_digest(*args, **kwargs):
        result = original_backup(*args, **kwargs)
        manifest_path = tmp_path / result["manifest_relative_path"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        forged_digest = "f" * 64
        manifest["pair_digest"] = forged_digest
        forged_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
        manifest_path.write_bytes(forged_bytes)
        result["pair_digest"] = forged_digest
        result["manifest_sha256"] = hashlib.sha256(forged_bytes).hexdigest()
        return result

    monkeypatch.setattr(
        cemu_apply,
        "backup_cemu_native_controller_profile_pair",
        forge_matching_result_and_manifest_digest,
    )

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "backup_manifest_invalid"
    assert any("authoritative live checkpoint" in warning["reason"] for warning in result["warnings"])
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_live_target_symlink_is_rejected_before_backup(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    preview = _native_pair_preview(paths)
    expected_hashes = _native_pair_hashes(paths)
    _mock_path_as_symlink(monkeypatch, paths["controller0.xml"])

    result = apply_cemu_native_controller_profile_pair(
        tmp_path,
        pair_preview=preview,
        expected_sha256_by_profile=expected_hashes,
        setup_transaction_authorized=True,
        running_process_names=[],
    )

    assert result["status"] == "blocked"
    assert result["failure_code"] == "reparse_point_forbidden"
    assert not (tmp_path / ".aa").exists()
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_backup_root_reparse_point_is_rejected(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    expected_hashes = _native_pair_hashes(paths)
    _mock_path_as_symlink(monkeypatch, tmp_path / ".aa")

    result = cemu_backup.backup_cemu_native_controller_profile_pair(
        tmp_path,
        expected_sha256_by_profile=expected_hashes,
        running_process_names=[],
    )

    assert result["status"] == "reparse_point_forbidden"
    assert not (tmp_path / ".aa").exists()


def test_native_pair_manifest_and_artifact_reparse_points_are_rejected(tmp_path, monkeypatch):
    for marked_kind in ("manifest", "artifact"):
        case_root = tmp_path / marked_kind
        paths, _ = _write_native_pair_fixture(case_root)
        before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
        original_backup = cemu_apply.backup_cemu_native_controller_profile_pair

        def mark_after_backup(*args, **kwargs):
            result = original_backup(*args, **kwargs)
            relative = (
                result["manifest_relative_path"]
                if marked_kind == "manifest"
                else result["targets"][1]["backup_relative_path"]
            )
            _mock_path_as_symlink(monkeypatch, case_root / relative)
            return result

        monkeypatch.setattr(
            cemu_apply,
            "backup_cemu_native_controller_profile_pair",
            mark_after_backup,
        )

        result = _apply_native_pair(case_root, paths)

        assert result["status"] == "blocked"
        assert result["failure_code"] == "reparse_point_forbidden"
        assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
        monkeypatch.undo()


def test_native_pair_temp_and_audit_reparse_points_are_rejected(tmp_path, monkeypatch):
    for marked_kind in ("temp", "audit"):
        case_root = tmp_path / marked_kind
        paths, _ = _write_native_pair_fixture(case_root)
        before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
        if marked_kind == "temp":
            original_is_symlink = Path.is_symlink

            def mark_pair_temp(path):
                if str(path).endswith(".aa-pair.tmp"):
                    return True
                return original_is_symlink(path)

            monkeypatch.setattr(Path, "is_symlink", mark_pair_temp)
        else:
            _mock_path_as_symlink(monkeypatch, _audit_log_path(case_root))

        result = _apply_native_pair(case_root, paths)

        assert result["failure_code"] == "reparse_point_forbidden"
        assert result["status"] == (
            "blocked" if marked_kind == "temp" else "failed_rolled_back"
        )
        assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
        monkeypatch.undo()


def test_native_pair_rollback_temp_reparse_point_requires_recovery(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    original_replace = cemu_apply.os.replace
    original_is_symlink = Path.is_symlink

    def fail_p2_replace(source, destination):
        if Path(destination).name == "controller1.xml" and ".aa-pair.tmp" in Path(source).name:
            raise OSError("force pair rollback")
        return original_replace(source, destination)

    def mark_rollback_temp(path):
        if ".pair-rollback." in Path(path).name:
            return True
        return original_is_symlink(path)

    monkeypatch.setattr(cemu_apply.os, "replace", fail_p2_replace)
    monkeypatch.setattr(Path, "is_symlink", mark_rollback_temp)

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "rollback_failed"
    assert result["recovery_required"] is True
    assert result["targets"][0]["rollback_verified"] is False
    assert paths["controller0.xml"].read_bytes() != before["controller0.xml"]
    assert paths["controller1.xml"].read_bytes() == before["controller1.xml"]


def test_native_pair_reparse_attribute_is_detected_without_symlink_support(tmp_path, monkeypatch):
    target = tmp_path / "target.xml"
    target.write_text("<target />", encoding="utf-8")
    original_lstat = os.lstat

    class ReparseStat:
        st_file_attributes = cemu_backup.WINDOWS_REPARSE_POINT_ATTRIBUTE

    monkeypatch.setattr(Path, "is_symlink", lambda _path: False)
    monkeypatch.setattr(
        cemu_apply.os,
        "lstat",
        lambda path: ReparseStat()
        if os.path.abspath(str(path)).casefold() == os.path.abspath(str(target)).casefold()
        else original_lstat(path),
    )

    apply_warning = cemu_apply._native_pair_reparse_path_warning(
        tmp_path,
        target,
        source="test_target",
        allow_missing_components=False,
    )
    backup_warning = cemu_backup._native_pair_reparse_path_warning(
        tmp_path,
        target,
        source="test_target",
        allow_missing_components=False,
    )

    assert apply_warning["code"] == "reparse_point_forbidden"
    assert backup_warning["code"] == "reparse_point_forbidden"


def test_native_pair_backup_exception_is_structured_and_sanitized(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}
    private_detail = str((tmp_path / "private" / "backup-secret.xml").resolve())
    monkeypatch.setattr(
        cemu_apply,
        "backup_cemu_native_controller_profile_pair",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError(private_detail)),
    )

    result = _apply_native_pair(tmp_path, paths)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "pair_backup_failed"
    assert private_detail not in json.dumps(result)
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before


def test_native_pair_backup_proof_exception_is_structured_and_sanitized(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    private_detail = str((tmp_path / "private" / "proof-secret.xml").resolve())
    monkeypatch.setattr(
        cemu_backup,
        "build_cemu_environmental_proof",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError(private_detail)),
    )

    result = cemu_backup.backup_cemu_native_controller_profile_pair(
        tmp_path,
        expected_sha256_by_profile=_native_pair_hashes(paths),
        running_process_names=[],
    )

    assert result["status"] == "environmental_proof_failed"
    assert private_detail not in json.dumps(result)
    assert not (tmp_path / ".aa").exists()


def test_native_pair_invalid_backup_paths_are_never_echoed_in_result(tmp_path, monkeypatch):
    paths, _ = _write_native_pair_fixture(tmp_path)
    original_backup = cemu_apply.backup_cemu_native_controller_profile_pair
    private_absolute = str((tmp_path.parent / "outside-private-manifest.json").resolve())

    def return_untrusted_paths(*args, **kwargs):
        result = original_backup(*args, **kwargs)
        result["manifest_relative_path"] = private_absolute
        result["transaction_relative_path"] = "../outside-private-transaction"
        return result

    monkeypatch.setattr(
        cemu_apply,
        "backup_cemu_native_controller_profile_pair",
        return_untrusted_paths,
    )

    result = _apply_native_pair(tmp_path, paths)

    serialized = json.dumps(result)
    assert result["status"] == "blocked"
    assert result["failure_code"] == "path_outside_drive_root"
    assert result["backup"]["manifest_relative_path"] is None
    assert result["backup"]["transaction_relative_path"] is None
    assert private_absolute not in serialized
    assert "../outside-private-transaction" not in serialized


def test_native_pair_requires_setup_transaction_authorization(tmp_path):
    paths, _ = _write_native_pair_fixture(tmp_path)
    before = {profile_id: path.read_bytes() for profile_id, path in paths.items()}

    result = _apply_native_pair(
        tmp_path,
        paths,
        setup_transaction_authorized=False,
    )

    assert result["status"] == "blocked"
    assert result["failure_code"] == "setup_transaction_authorization_missing"
    assert {profile_id: path.read_bytes() for profile_id, path in paths.items()} == before
    assert not (tmp_path / ".aa").exists()


def test_native_pair_entrypoint_never_calls_legacy_apply_or_settings_cleanup():
    module_source = inspect.getsource(cemu_apply)
    source = module_source.split(
        "def apply_cemu_native_controller_profile_pair(", 1
    )[1].split("def _target_from_plan(", 1)[0]

    assert "apply_cemu_controller_profile(" not in source
    assert "_prepare_settings_cleanup" not in source
    assert "_apply_settings_cleanup" not in source


def test_source_guard_for_service_only_apply_symbols():
    source = inspect.getsource(cemu_apply)
    tree = ast.parse(source)
    imported_modules = set()
    class_names = []
    forbidden_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
        elif isinstance(node, ast.ClassDef):
            class_names.append(node.name)
        elif isinstance(node, ast.Name) and node.id == "LIVE_WRITE_DOMAIN_IDS":
            forbidden_names.add(node.id)

    assert imported_modules == {
        "__future__",
        "backend.services.canonical_to_cemu_profile_preview",
        "backend.services.cemu_controller_config",
        "backend.services.cemu_controller_config_backup",
        "backend.services.cemu_controller_config_apply_plan",
        "backend.services.cemu_controller_config_parser",
        "backend.services.cemu_environmental_proof",
        "datetime",
        "hashlib",
        "json",
        "os",
        "pathlib",
        "re",
        "typing",
        "xml.etree.ElementTree",
    }
    assert class_names == []
    assert forbidden_names == set()
    assert "Dolphin" not in source
    assert "RetroArch" not in source
    assert "Chuck" not in source
    assert "controls.json" not in source
    assert "gamepad_preferences.json" not in source
    assert "generate-configs" not in source
    assert "generate_configs" not in source
    assert "backend.services.backup" not in source
    assert "backend.routers.config_ops" not in source
    assert "backend.services.adapters" not in source
    assert "APIRouter" not in source
    assert "FastAPI" not in source
    assert "frontend" not in source.casefold()
    assert "subprocess" not in source
    assert "shell=True" not in source
    assert "Popen" not in source
    assert "restore_cemu" not in source
    assert "os.replace" in source
    assert "os.fsync" in source
    assert ".write_text" not in source
    assert ".write_bytes" not in source


def test_safety_and_provenance_strict_contract(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = _apply(tmp_path, metadata_path)

    assert result["safety"] == {
        "read_only": False,
        "reads_files": True,
        "writes_files": True,
        "writes_live_config": True,
        "applies_config": True,
        "restores_config": False,
        "creates_directories": True,
        "creates_backups": True,
        "appends_audit_log": True,
        "mutates_xml": True,
        "deletes_files": True,
        "service_only": True,
        "route_exposed": False,
        "live_write_authority": "cemu_service_only",
    }
    assert result["provenance"] == {
        "generated_by": "cemu_controller_config_apply_v1",
        "apply_scope": "cemu_controller_profile_apply",
        "plan_source": "cemu_controller_config_apply_plan_v1",
        "backup_source": "cemu_controller_config_backup_v1",
        "parser_source": "cemu_controller_config_parser_v1",
        "environmental_proof_source": "cemu_environmental_proof_v1",
        "encoding_policy": "utf8_verbatim_no_bom_no_normalization",
        "live_write_authority": "cemu_service_only",
    }
