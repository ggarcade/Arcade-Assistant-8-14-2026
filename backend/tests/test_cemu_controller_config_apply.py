import ast
from datetime import datetime, timezone
import hashlib
import inspect
import json
import os
from pathlib import Path

import backend.services.cemu_controller_config_apply as cemu_apply
from backend.services.cemu_controller_config_apply import (
    REQUIRED_CONFIRMATION_PHRASE,
    apply_cemu_controller_profile,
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
