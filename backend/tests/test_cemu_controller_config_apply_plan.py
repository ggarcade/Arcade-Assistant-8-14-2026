import ast
import hashlib
import inspect
import json
from pathlib import Path

import backend.services.cemu_controller_config_apply_plan as cemu_apply_plan
from backend.services.cemu_controller_config_apply_plan import plan_cemu_controller_profile_apply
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


def _profile_path(root: Path) -> Path:
    return (
        root
        / "LaunchBox"
        / "Emulators"
        / "Cemu"
        / "controllerProfiles"
        / "controller0.xml"
    )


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
    profile_path: Path,
    backup_schema: str = "cemu_controller_config_backup_v1",
    config_kind: str = "controller_profile_xml",
    environmental_proof_hash: str | None = None,
    sha256_before: str | None = None,
) -> Path:
    if environmental_proof_hash is None:
        environmental_proof_hash = build_cemu_environmental_proof(
            root,
            running_process_names=[],
        )["proof_hash"]
    if sha256_before is None:
        sha256_before = hashlib.sha256(profile_path.read_bytes()).hexdigest()

    path = _metadata_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "backup_schema": backup_schema,
                "emulator": "cemu",
                "config_kind": config_kind,
                "original_path": str(profile_path.resolve()),
                "original_relative_path": profile_path.resolve().relative_to(root).as_posix(),
                "sha256_before": sha256_before,
                "environmental_proof_hash": environmental_proof_hash,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _write_happy_path_fixture(root: Path) -> tuple[Path, Path]:
    profile_path = _write_profile(root)
    metadata_path = _write_metadata(root, profile_path=profile_path)
    return profile_path, metadata_path


def _precondition(result, precondition_id):
    return next(
        precondition
        for precondition in result["preconditions"]
        if precondition["id"] == precondition_id
    )


def _warning_codes(result):
    return {warning["code"] for warning in result["warnings"]}


def _proof_with_running_state(running_state, proof_hash="proof-hash"):
    return {
        "proof_schema_version": "cemu_environmental_proof.v1",
        "proof_hash_algorithm": "sha256",
        "proof_hash": proof_hash,
        "discovery_summary": {
            "cemu_process": {
                "running": running_state,
                "detection_source": "test",
            },
            "conflict_vectors": [],
        },
        "preflight": {
            "ready_for_future_preview": running_state is False,
            "ready_for_future_apply": False,
            "blockers": [],
            "warnings": [],
            "notes": [],
        },
        "operator_rules": {
            "future_apply_requires_cemu_exe_dead": True,
            "future_restore_requires_cemu_exe_dead": True,
            "launchbox_or_bigbox_may_remain_open_if_idle": True,
            "no_visible_game_session_is_not_sufficient": True,
        },
    }


def test_happy_path_all_preconditions_met(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "ready"
    assert result["ready_to_apply"] is True
    assert result["blockers"] == []
    assert all(precondition["satisfied"] is True for precondition in result["preconditions"])
    assert result["proposed_sha256"] == hashlib.sha256(PROPOSED_XML.encode("utf-8")).hexdigest()
    assert result["proposed_bytes_count"] == len(PROPOSED_XML.encode("utf-8"))
    assert result["environmental_proof"]["proof_hash"]
    assert result["proposed_parse"]["parse_success"] is True


def test_happy_path_accepts_native_emulated_controller_root(tmp_path):
    profile_path = _write_profile(tmp_path, EMULATED_CONTROLLER_XML)
    metadata_path = _write_metadata(tmp_path, profile_path=profile_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_EMULATED_CONTROLLER_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "ready"
    assert result["ready_to_apply"] is True
    assert result["blockers"] == []
    assert _precondition(result, "proposed_text_root_is_supported_cemu_profile")["satisfied"] is True
    assert result["proposed_parse"]["root_tag"] == "emulated_controller"


def test_refuses_without_operator_consent(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=False,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "operator_consent")["satisfied"] is False
    assert any(blocker["id"] == "operator_consent" for blocker in result["blockers"])


def test_refuses_when_cemu_exe_is_running(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=["Cemu.exe"],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "cemu_process_dead")["satisfied"] is False
    assert "PID is fully dead" in _precondition(result, "cemu_process_dead")["reason"]


def test_refuses_when_cemu_process_state_is_unknown(tmp_path, monkeypatch):
    profile_path = _write_profile(tmp_path)
    metadata_path = _write_metadata(
        tmp_path,
        profile_path=profile_path,
        environmental_proof_hash="proof-hash",
    )
    monkeypatch.setattr(
        cemu_apply_plan,
        "build_cemu_environmental_proof",
        lambda *args, **kwargs: _proof_with_running_state(None, proof_hash="proof-hash"),
    )

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "cemu_process_dead")["satisfied"] is False
    assert "could not be verified" in _precondition(result, "cemu_process_dead")["reason"]


def test_refuses_when_environmental_proof_hash_differs(tmp_path):
    profile_path = _write_profile(tmp_path)
    metadata_path = _write_metadata(
        tmp_path,
        profile_path=profile_path,
        environmental_proof_hash="old-proof-hash",
    )

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "env_proof_unchanged")["satisfied"] is False


def test_refuses_when_target_file_changed_after_backup_metadata(tmp_path):
    profile_path, metadata_path = _write_happy_path_fixture(tmp_path)
    profile_path.write_text(PROFILE_XML.replace("button_0", "changed"), encoding="utf-8")

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "target_unchanged")["satisfied"] is False


def test_refuses_when_proposed_xml_is_malformed(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text="<controllerProfile><button></controllerProfile>",
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "proposed_text_parses_clean")["satisfied"] is False
    assert result["proposed_parse"]["parse_success"] is False


def test_refuses_when_proposed_xml_root_is_wrong(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text="<settings />",
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "proposed_text_root_is_supported_cemu_profile")["satisfied"] is False
    assert result["proposed_parse"]["root_tag"] == "settings"


def test_refuses_when_proposed_xml_exceeds_size_cap(tmp_path, monkeypatch):
    _, metadata_path = _write_happy_path_fixture(tmp_path)
    monkeypatch.setattr(cemu_apply_plan, "RELEVANT_TEXT_CONFIG_HASH_SIZE_CAP_BYTES", 4)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert _precondition(result, "proposed_text_within_size_cap")["satisfied"] is False


def test_refuses_when_backup_metadata_path_is_missing(tmp_path):
    _write_profile(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=tmp_path / ".aa" / "missing.metadata.json",
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert "metadata_missing" in _warning_codes(result)
    assert _precondition(result, "backup_metadata_valid")["satisfied"] is False


def test_refuses_when_backup_metadata_path_is_outside_drive_root(tmp_path):
    outside = tmp_path.parent / "outside-cemu-plan.metadata.json"
    outside.write_text("{}\n", encoding="utf-8")

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=outside,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert "metadata_outside_drive_root" in _warning_codes(result)
    assert result["backup_metadata"] is None


def test_refuses_when_backup_metadata_is_for_settings_xml(tmp_path):
    settings_path = tmp_path / "LaunchBox" / "Emulators" / "Cemu" / "settings.xml"
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text("<settings />\n", encoding="utf-8")
    metadata_path = _write_metadata(
        tmp_path,
        profile_path=settings_path,
        config_kind="cemu_settings",
        sha256_before=hashlib.sha256(settings_path.read_bytes()).hexdigest(),
    )

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert "settings_apply_out_of_scope" in _warning_codes(result)
    assert _precondition(result, "backup_metadata_valid")["satisfied"] is False


def test_refuses_when_backup_schema_is_wrong(tmp_path):
    profile_path = _write_profile(tmp_path)
    metadata_path = _write_metadata(
        tmp_path,
        profile_path=profile_path,
        backup_schema="wrong_schema",
    )

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "not_ready"
    assert "backup_schema_mismatch" in _warning_codes(result)
    assert _precondition(result, "backup_metadata_valid")["satisfied"] is False


def test_runtime_guard_proves_planner_does_not_write(tmp_path, monkeypatch):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    def fail_if_write_create_or_delete_is_attempted(*args, **kwargs):
        raise AssertionError("Apply planner must not write, create, or delete files")

    monkeypatch.setattr(Path, "write_text", fail_if_write_create_or_delete_is_attempted)
    monkeypatch.setattr(Path, "write_bytes", fail_if_write_create_or_delete_is_attempted)
    monkeypatch.setattr(Path, "mkdir", fail_if_write_create_or_delete_is_attempted)
    monkeypatch.setattr(Path, "unlink", fail_if_write_create_or_delete_is_attempted)
    monkeypatch.setattr(Path, "rmdir", fail_if_write_create_or_delete_is_attempted)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["status"] == "ready"
    assert result["safety"]["writes_files"] is False
    assert result["safety"]["creates_directories"] is False
    assert result["safety"]["deletes_files"] is False


def test_source_guard_proves_no_forbidden_coupling_or_write_symbols():
    source = inspect.getsource(cemu_apply_plan)
    tree = ast.parse(source)
    imported_modules = set()
    class_names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
        elif isinstance(node, ast.ClassDef):
            class_names.append(node.name)

    assert imported_modules == {
        "__future__",
        "backend.services.cemu_controller_config_parser",
        "backend.services.cemu_environmental_proof",
        "hashlib",
        "json",
        "pathlib",
        "typing",
    }
    assert class_names == []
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
    assert ".write_text" not in source
    assert ".write_bytes" not in source
    assert ".mkdir" not in source
    assert ".unlink" not in source
    assert ".rmdir" not in source
    assert "apply_cemu" not in source
    assert "restore_cemu" not in source
    assert "os.replace" not in source
    assert "Popen" not in source


def test_live_write_domains_remain_retroarch_only(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    # Blast-radius ratified - 9 Wizard console/handheld emulators.
    # (flycast_dreamcast excluded: audit-only fallback, Redream is primary)
    assert LIVE_WRITE_DOMAIN_IDS == {
        "retroarch", "dolphin", "cemu", "pcsx2", "duckstation", "ppsspp",
        "rpcs3", "yuzu", "redream",
    }
    assert result["safety"]["live_write_authority"] == "none"
    assert result["provenance"]["live_write_authority"] == "none"


def test_all_warnings_use_source_code_reason_shape(tmp_path):
    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=tmp_path / ".aa" / "missing.metadata.json",
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["warnings"]
    assert all(set(warning) == {"source", "code", "reason"} for warning in result["warnings"])


def test_safety_and_provenance_match_read_only_planning_contract(tmp_path):
    _, metadata_path = _write_happy_path_fixture(tmp_path)

    result = plan_cemu_controller_profile_apply(
        tmp_path,
        backup_metadata_path=metadata_path,
        proposed_xml_text=PROPOSED_XML,
        running_process_names=[],
        operator_consent=True,
    )

    assert result["safety"] == {
        "read_only": True,
        "reads_files": True,
        "writes_files": False,
        "creates_directories": False,
        "deletes_files": False,
        "creates_backups": False,
        "mutates_xml": False,
        "writes_live_config": False,
        "applies_config": False,
        "restores_config": False,
        "live_write_authority": "none",
    }
    assert result["provenance"] == {
        "generated_by": "cemu_controller_config_apply_plan_v1",
        "plan_scope": "read_only_apply_planning",
        "backup_source": "cemu_controller_config_backup_v1",
        "parser_source": "cemu_controller_config_parser_v1",
        "environmental_proof_source": "cemu_environmental_proof_v1",
        "live_write_authority": "none",
    }
