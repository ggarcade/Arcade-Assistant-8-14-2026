import copy
from pathlib import Path

import pytest

from backend.services import pcsx2_controller_config as pcsx2
from backend.services.console_wizard_manager import ConsoleWizardManager


FIXTURE_INI = """[InputSources]
Keyboard = false
Mouse = true
SDL = true
DInput = false
XInput = false

[Hotkeys]
ToggleFullscreen = Keyboard/Alt & Keyboard/Return

[Pad1]
Type = DualShock2
Cross = Keyboard/Z
Circle = Keyboard/X
Start = Keyboard/Space

[Pad2]
Type = DualShock2
Cross = Keyboard/C
"""


def _manifest() -> dict:
    return {
        "sanctioned_paths": [
            "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini",
            ".aa",
        ]
    }


def _target(root: Path) -> Path:
    return root / pcsx2.PCSX2_TARGET_RELATIVE_PATH


def _write_fixture(root: Path, text: str = FIXTURE_INI) -> Path:
    target = _target(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def _apply_from_preview(root: Path, **overrides):
    preview = pcsx2.preview_pcsx2_keyboard_config(
        root,
        manifest=_manifest(),
        process_names=[],
    )
    payload = {
        "preview_hash": preview["fingerprints"]["preview_hash"],
        "expected_target_hash": preview["fingerprints"]["target_hash"],
        "expected_proposed_hash": preview["fingerprints"]["proposed_hash"],
        "expected_diff_hash": preview["fingerprints"]["diff_hash"],
        "correlation_id": "test-apply",
        "operator_id": "pytest",
        "process_names": [],
    }
    payload.update(overrides)
    return pcsx2.apply_pcsx2_keyboard_config(
        root,
        manifest=_manifest(),
        **payload,
    )


def test_preview_uses_exact_root_relative_target_and_current_ini_map(tmp_path):
    _write_fixture(tmp_path)

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest=_manifest(),
        process_names=[],
    )

    assert preview["status"] == "proposed"
    assert preview["target_relative_path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
    assert ":" not in preview["target_relative_path"]
    assert preview["provenance"]["mapping_source"] == "pcsx2_generic_keyboard_plus_sdl0"
    assert preview["provenance"]["uses_chuck_pin_values"] is False
    assert preview["provenance"]["implements_sdl_or_xinput"] is True
    assert preview["proposal"]["pad1_bindings"]["Cross"] == "Keyboard/K"
    assert preview["proposal"]["pad1_sdl_bindings"]["Cross"] == "SDL-0/A"
    assert preview["proposal"]["pad1_binding_values"]["Cross"] == ["Keyboard/K", "SDL-0/A"]
    assert preview["proposal"]["input_source_updates"] == {"Keyboard": "true", "SDL": "true"}


def test_preview_reports_process_lock_without_blocking_read(tmp_path):
    _write_fixture(tmp_path)

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest=_manifest(),
        process_names=["PCSX2.exe"],
    )

    assert preview["status"] == "proposed"
    assert preview["process"]["pcsx2_running"] is True
    assert preview["apply_restore_blocked"] is True
    assert "close PCSX2" in preview["process"]["reason"]


def test_broad_pcsx2_folder_sanction_is_not_enough(tmp_path):
    _write_fixture(tmp_path)

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest={"sanctioned_paths": ["LaunchBox/Emulators/PCSX2", ".aa"]},
        process_names=[],
    )

    assert preview["status"] == "blocked_unsanctioned"
    assert preview["target_relative_path"] == "LaunchBox/Emulators/PCSX2/inis/PCSX2.ini"
    assert "not sanctioned" in preview["warnings"][0]["reason"]


def test_apply_refuses_when_pcsx2_is_running_and_preserves_file(tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()

    result = _apply_from_preview(tmp_path, process_names=["PCSX2.exe"])

    assert result["status"] == "blocked_process_running"
    assert target.read_bytes() == original
    assert result["write_completed"] is False


def test_apply_writes_keyboard_and_sdl_pad1_and_leaves_pad2_untouched(tmp_path):
    target = _write_fixture(tmp_path)

    result = _apply_from_preview(tmp_path)

    assert result["status"] == "applied"
    assert result["backup"]["status"] == "backed_up"
    assert result["validation"]["status"] == "passed"
    text = target.read_text(encoding="utf-8")
    assert "Keyboard = true" in text
    assert "Cross = Keyboard/K" in text
    assert "Cross = SDL-0/A" in text
    assert "LUp = SDL-0/-LeftY" in text
    assert "SmallMotor = SDL-0/SmallMotor" in text
    assert "RLeft = Keyboard/F" in text
    assert "RLeft = SDL-0/-RightX" in text
    assert "[Pad2]\nType = DualShock2\nCross = Keyboard/C" in text


def test_restore_uses_metadata_and_restores_backup_bytes(tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()
    apply_result = _apply_from_preview(tmp_path)
    assert target.read_bytes() != original

    restore_result = pcsx2.restore_pcsx2_keyboard_backup(
        tmp_path,
        manifest=_manifest(),
        backup_metadata_path=apply_result["backup"]["backup_metadata_path"],
        backup_path=apply_result["backup"]["backup_path"],
        target_path=pcsx2.PCSX2_TARGET_RELATIVE_TEXT,
        correlation_id="test-restore",
        operator_id="pytest",
        process_names=[],
    )

    assert restore_result["status"] == "restored"
    assert restore_result["validation"]["status"] == "passed"
    assert target.read_bytes() == original


def test_duplicate_inputsources_or_pad1_sections_fail_validation(tmp_path):
    target = _write_fixture(
        tmp_path,
        """[InputSources]
Keyboard = true

[InputSources]
Keyboard = true

[Pad1]
Cross = Keyboard/K

[Pad1]
Cross = Keyboard/K
""",
    )

    preview = pcsx2.preview_pcsx2_keyboard_config(
        tmp_path,
        manifest=_manifest(),
        process_names=[],
    )
    validation = pcsx2.validate_pcsx2_keyboard_file(target)

    assert preview["status"] == "invalid"
    assert validation["status"] == "failed"
    failed_keys = {entry["key"] for entry in validation["failed"]}
    assert "duplicate_sections/InputSources" in failed_keys
    assert "duplicate_sections/Pad1" in failed_keys


def test_apply_validation_failure_rolls_back_original_bytes(monkeypatch, tmp_path):
    target = _write_fixture(tmp_path)
    original = target.read_bytes()

    def fail_validation(*_args, **_kwargs):
        return {
            "status": "failed",
            "strategy": "forced_failure",
            "verified": [],
            "failed": [{"key": "forced", "expected": "pass", "actual": "fail"}],
        }

    monkeypatch.setattr(pcsx2, "validate_pcsx2_keyboard_file", fail_validation)

    result = _apply_from_preview(tmp_path)

    assert result["status"] == "validation_failed"
    assert result["rollback"]["status"] == "restored"
    assert target.read_bytes() == original


# Native external-gamepad P1/P2 certification ---------------------------------

NATIVE_DEFAULTS = {
    "a": 0,
    "b": 1,
    "x": 2,
    "y": 3,
    "l": 4,
    "r": 5,
    "zl": 6,
    "zr": 7,
    "select": 8,
    "start": 9,
    "l3": 10,
    "r3": 11,
    "up": 12,
    "down": 13,
    "left": 14,
    "right": 15,
}


def _native_mapping(*, p1=None, p2=None, p1_slot=1, p2_slot=2, p1_deadzone=0.15, p2_deadzone=0.2):
    return {
        "schema": pcsx2.PCSX2_NATIVE_MAPPING_SCHEMA,
        "players": [
            pcsx2.build_pcsx2_native_player_mapping(
                player=1,
                mappings={**NATIVE_DEFAULTS, **(p1 or {})},
                deadzone=p1_deadzone,
                joystick_index=p1_slot,
            ),
            pcsx2.build_pcsx2_native_player_mapping(
                player=2,
                mappings={**NATIVE_DEFAULTS, **(p2 or {})},
                deadzone=p2_deadzone,
                joystick_index=p2_slot,
            ),
        ],
    }


def _native_fixture_bytes() -> bytes:
    text = (
        "\ufeff; preserve header\r\n"
        "[InputSources]\r\n"
        "Keyboard = true\r\n"
        "Mouse = true\r\n"
        "SDL = true\r\n"
        "DInput = true\r\n"
        "XInput = false\r\n"
        "\r\n"
        "[Hotkeys]\r\n"
        "ToggleFullscreen = Keyboard/Alt & Keyboard/Return\r\n"
        "\r\n"
        "[Pad1]\r\n"
        "; preserve P1 note\r\n"
        "Type = DualShock2\r\n"
        "Cross = Keyboard/Z\r\n"
        "Cross = Keyboard/V\r\n"
        "Cross = SDL-0/A\r\n"
        "Cross = DInput-0/Button0\r\n"
        "Cross = XInput-3/B\r\n"
        "LUp = SDL-0/-LeftY\r\n"
        "UnownedSetting = preserve-p1\r\n"
        "\r\n"
        "[Pad2]\r\n"
        "; preserve P2 note\r\n"
        "Type = DualShock2\r\n"
        "Cross = Keyboard/C\r\n"
        "Cross = XInput-0/Y\r\n"
        "UnownedSetting = preserve-p2\r\n"
        "\r\n"
        "[Pad3]\r\n"
        "Type = DualShock2\r\n"
        "Cross = XInput-3/A\r\n"
        "Profile = preserve-p3\r\n"
    )
    return text.encode("utf-8")


def _write_native_fixture(root: Path, payload=None) -> Path:
    target = _target(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload if payload is not None else _native_fixture_bytes())
    return target


def _apply_native_from_preview(root: Path, mapping: dict, **overrides):
    preview = pcsx2.preview_pcsx2_native_gamepad_config(
        root,
        mapping=mapping,
        manifest=_manifest(),
        process_names=[],
    )
    payload = {
        "mapping": mapping,
        "manifest": _manifest(),
        "preview_hash": preview["fingerprints"]["preview_hash"],
        "expected_target_hash": preview["fingerprints"]["target_hash"],
        "expected_proposed_hash": preview["fingerprints"]["proposed_hash"],
        "expected_diff_hash": preview["fingerprints"]["diff_hash"],
        "correlation_id": "native-test-apply",
        "operator_id": "pytest",
        "process_names": [],
    }
    payload.update(overrides)
    return preview, pcsx2.apply_pcsx2_native_gamepad_config(root, **payload)


def test_native_builder_emits_exact_p1_p2_xinput_grammar_and_deadzones(tmp_path):
    target = _write_native_fixture(tmp_path)
    mapping = _native_mapping(
        p1={"up": "axis-1-neg", "down": "axis-1-pos", "left": "axis-0-neg", "right": "axis-0-pos"},
        p2={"a": 15, "right": 0},
        p1_slot=0,
        p2_slot=3,
        p1_deadzone=0,
        p2_deadzone=0.5,
    )

    preview = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        process_names=[],
    )

    assert preview["status"] == "proposed"
    assert preview["proposal"]["binding_authority"] == "wizard_external_gamepad_projection"
    assert preview["proposal"]["player_scope"] == "Pad1+Pad2"
    bindings = preview["proposal"]["bindings_by_section"]
    assert bindings["Pad1"]["Cross"] == ["XInput-0/A"]
    assert bindings["Pad1"]["Circle"] == ["XInput-0/B"]
    assert bindings["Pad1"]["Up"] == ["XInput-0/-LeftY"]
    assert bindings["Pad1"]["Right"] == ["XInput-0/+LeftX"]
    assert bindings["Pad1"]["Deadzone"] == ["0"]
    assert bindings["Pad1"]["RLeft"] == ["XInput-0/-RightX"]
    assert bindings["Pad1"]["LargeMotor"] == ["XInput-0/LargeMotor"]
    assert bindings["Pad2"]["Cross"] == ["XInput-3/DPadRight"]
    assert bindings["Pad2"]["Right"] == ["XInput-3/A"]
    assert bindings["Pad2"]["Triangle"] == ["XInput-3/Y"]
    assert bindings["Pad2"]["Deadzone"] == ["0.5"]
    validation = pcsx2.validate_pcsx2_native_gamepad_file(target, mapping=mapping)
    assert validation["status"] == "failed"


@pytest.mark.parametrize(
    "change",
    [
        lambda values: values.pop("a"),
        lambda values: values.update({"guide": 0}),
        lambda values: values.update({"a": 16}),
        lambda values: values.update({"a": -1}),
        lambda values: values.update({"a": True}),
        lambda values: values.update({"a": "axis-0-neg"}),
        lambda values: values.update({"up": "axis-0-neg"}),
        lambda values: values.update({"a": values["b"]}),
    ],
)
def test_native_builder_rejects_incomplete_unsupported_or_ambiguous_mappings(change):
    values = dict(NATIVE_DEFAULTS)
    change(values)
    with pytest.raises(ValueError):
        pcsx2.build_pcsx2_native_player_mapping(
            player=1,
            mappings=values,
            deadzone=0.15,
            joystick_index=1,
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"player": 3},
        {"player": True},
        {"joystick_index": -1},
        {"joystick_index": 4},
        {"joystick_index": True},
        {"deadzone": -0.01},
        {"deadzone": 0.51},
        {"deadzone": float("nan")},
    ],
)
def test_native_builder_rejects_invalid_player_slot_and_deadzone(overrides):
    arguments = {
        "player": 1,
        "mappings": dict(NATIVE_DEFAULTS),
        "deadzone": 0.15,
        "joystick_index": 1,
        **overrides,
    }
    with pytest.raises(ValueError):
        pcsx2.build_pcsx2_native_player_mapping(**arguments)


def test_native_apply_replaces_only_gamepad_rows_and_preserves_ini_structure(tmp_path):
    target = _write_native_fixture(tmp_path)
    original = target.read_bytes()
    mapping = _native_mapping()

    preview, result = _apply_native_from_preview(tmp_path, mapping)

    assert preview["has_changes"] is True
    assert result["status"] == "applied"
    assert result["validation"]["status"] == "passed"
    after = target.read_bytes()
    assert after != original
    assert after.startswith(b"\xef\xbb\xbf")
    assert after.count(b"\n") == after.count(b"\r\n")
    text = after.decode("utf-8-sig")
    assert "Keyboard = true" in text and "Mouse = true" in text and "XInput = true" in text
    assert "Cross = Keyboard/Z" in text and "Cross = Keyboard/V" in text
    assert "Cross = SDL-0/A" not in text
    assert "Cross = DInput-0/Button0" not in text
    assert "Cross = XInput-3/B" not in text
    assert "Cross = XInput-1/A" in text
    assert "[Pad2]" in text and "Cross = XInput-2/A" in text
    assert "; preserve P1 note" in text and "; preserve P2 note" in text
    assert "UnownedSetting = preserve-p1" in text and "UnownedSetting = preserve-p2" in text
    assert "[Pad3]\r\nType = DualShock2\r\nCross = XInput-3/A\r\nProfile = preserve-p3" in text
    assert "ToggleFullscreen = Keyboard/Alt & Keyboard/Return" in text


@pytest.mark.parametrize(
    "fixture",
    [
        "[InputSources]\nXInput = true\n[InputSources]\nXInput = true\n[Pad1]\nCross = XInput-1/A\n[Pad2]\nCross = XInput-2/A\n",
        "[InputSources]\nXInput = true\n[Pad1]\nCross = XInput-1/A\n[Pad1]\nCross = XInput-1/A\n[Pad2]\nCross = XInput-2/A\n",
        "[InputSources]\nXInput = true\n[Pad1]\nCross = Keyboard/Z & XInput-1/A\n[Pad2]\nCross = XInput-2/A\n",
    ],
)
def test_native_duplicate_sections_and_compound_gamepad_rows_fail_without_mutation(tmp_path, fixture):
    target = _write_native_fixture(tmp_path, fixture.encode("utf-8"))
    before = target.read_bytes()
    preview = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=_native_mapping(),
        manifest=_manifest(),
        process_names=[],
    )
    assert preview["status"] == "invalid"
    assert target.read_bytes() == before


def test_native_process_sanction_and_fingerprint_guards_are_zero_mutation(tmp_path):
    target = _write_native_fixture(tmp_path)
    original = target.read_bytes()
    mapping = _native_mapping()

    running = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        process_names=["pcsx2-qt.exe"],
    )
    assert running["apply_restore_blocked"] is True
    blocked = pcsx2.apply_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        preview_hash=running["fingerprints"]["preview_hash"],
        expected_target_hash=running["fingerprints"]["target_hash"],
        expected_proposed_hash=running["fingerprints"]["proposed_hash"],
        expected_diff_hash=running["fingerprints"]["diff_hash"],
        process_names=["pcsx2-qt.exe"],
    )
    assert blocked["status"] == "blocked_process_running"
    assert target.read_bytes() == original

    unsanctioned = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest={"sanctioned_paths": ["LaunchBox/Emulators/PCSX2", ".aa"]},
        process_names=[],
    )
    assert unsanctioned["status"] == "blocked_unsanctioned"
    assert target.read_bytes() == original

    preview = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        process_names=[],
    )
    target.write_bytes(original + b"; external drift\r\n")
    drifted = target.read_bytes()
    result = pcsx2.apply_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        preview_hash=preview["fingerprints"]["preview_hash"],
        expected_target_hash=preview["fingerprints"]["target_hash"],
        expected_proposed_hash=preview["fingerprints"]["proposed_hash"],
        expected_diff_hash=preview["fingerprints"]["diff_hash"],
        process_names=[],
    )
    assert result["status"] == "fingerprint_mismatch"
    assert target.read_bytes() == drifted


def test_native_readback_failure_restores_exact_original_bytes(monkeypatch, tmp_path):
    target = _write_native_fixture(tmp_path)
    original = target.read_bytes()
    mapping = _native_mapping()
    preview = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        process_names=[],
    )

    monkeypatch.setattr(
        pcsx2,
        "validate_pcsx2_native_gamepad_file",
        lambda *_args, **_kwargs: {
            "status": "failed",
            "strategy": "forced_native_failure",
            "verified": [],
            "failed": [{"key": "forced", "expected": "pass", "actual": "fail"}],
        },
    )
    result = pcsx2.apply_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        preview_hash=preview["fingerprints"]["preview_hash"],
        expected_target_hash=preview["fingerprints"]["target_hash"],
        expected_proposed_hash=preview["fingerprints"]["proposed_hash"],
        expected_diff_hash=preview["fingerprints"]["diff_hash"],
        process_names=[],
    )

    assert result["status"] == "validation_failed"
    assert result["rollback"]["status"] == "restored"
    assert target.read_bytes() == original


def test_native_no_change_readback_failure_fails_closed_without_writing(monkeypatch, tmp_path):
    target = _write_native_fixture(tmp_path)
    mapping = _native_mapping()
    _preview, applied = _apply_native_from_preview(tmp_path, mapping)
    assert applied["status"] == "applied"

    matching_bytes = target.read_bytes()
    preview = pcsx2.preview_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        process_names=[],
    )
    assert preview["status"] == "no_changes"

    monkeypatch.setattr(
        pcsx2,
        "validate_pcsx2_native_gamepad_file",
        lambda *_args, **_kwargs: {
            "status": "failed",
            "strategy": "forced_native_failure",
            "verified": [],
            "failed": [{"key": "forced", "expected": "pass", "actual": "fail"}],
        },
    )
    result = pcsx2.apply_pcsx2_native_gamepad_config(
        tmp_path,
        mapping=mapping,
        manifest=_manifest(),
        preview_hash=preview["fingerprints"]["preview_hash"],
        expected_target_hash=preview["fingerprints"]["target_hash"],
        expected_proposed_hash=preview["fingerprints"]["proposed_hash"],
        expected_diff_hash=preview["fingerprints"]["diff_hash"],
        process_names=[],
    )

    assert result["status"] == "validation_failed"
    assert result["write_completed"] is False
    assert target.read_bytes() == matching_bytes


def _native_manager(tmp_path, monkeypatch):
    target = _write_native_fixture(tmp_path)
    original = target.read_bytes()
    manager = ConsoleWizardManager(
        tmp_path,
        {
            "sanctioned_paths": [
                pcsx2.PCSX2_TARGET_RELATIVE_TEXT,
                ".aa",
                "backups",
                "config/mappings",
            ]
        },
    )
    monkeypatch.setattr(
        manager,
        "_domain_for_preview",
        lambda domain_id: {
            "id": domain_id,
            "display_name": "PCSX2",
            "classification": "live",
            "config_format": "ini",
            "capability": {"lane_status": "live", "config_path": pcsx2.PCSX2_TARGET_RELATIVE_TEXT},
        },
    )
    monkeypatch.setattr(pcsx2, "is_pcsx2_running", lambda *_args, **_kwargs: False)
    return manager, target, original


def _native_players():
    return [
        {
            "player": player,
            "profile_id": "8bitdo_ultimate",
            "mappings": dict(NATIVE_DEFAULTS),
            "deadzone": 0.1 * player,
            "calibration": {"left_stick": "centered"},
            "joystick_index": 90 + player,
        }
        for player in (1, 2)
    ]


def _native_preferences(players):
    return {
        "schema": "console_wizard_gamepad_preferences.v3",
        "version": 3,
        "players": [
            {
                **{
                    key: copy.deepcopy(value)
                    for key, value in player.items()
                    if key in {"player", "profile_id", "mappings", "deadzone", "calibration"}
                },
                "device_binding": {
                    "physical_device_id": f"controller-physical-v1:{player['player']:032x}",
                },
            }
            for player in players
        ],
    }


def _native_roster(*, slots=(1, 2), interface="xinput", connected=True, source="live_device_scan"):
    return [
        {
            "player": player,
            "live_device": {
                "device_id": f"live-pad-{player}",
                "joystick_index": slots[player - 1],
                "interface": interface,
                "xinput": interface == "xinput",
                "connected": connected,
                "source": source,
                "identity_contract": "controller_identity.v1",
                "physical_device_id": f"controller-physical-v1:{player:032x}",
            },
        }
        for player in (1, 2)
    ]


def _compile_native(manager, *, players=None, roster=None, preferences=None):
    players = players or _native_players()
    return manager._setup_transaction_compile_pcsx2_lane(
        user_profile_id="profile",
        players=players,
        resolved_roster=roster or _native_roster(),
        preference_document=preferences or _native_preferences(players),
    )


def test_manager_compiler_uses_distinct_server_slots_and_ignores_draft_spoof(tmp_path, monkeypatch):
    manager, _target_path, _original = _native_manager(tmp_path, monkeypatch)
    compiled = _compile_native(manager)
    lane = compiled["lane"]

    assert lane["domain_id"] == "pcsx2"
    assert lane["players"] == [1, 2]
    assert lane["certified_players"] == [1, 2]
    assert lane["adapter_entry"]["pcsx2_projection_mode"] == "native_xinput_p1_p2"
    assert lane["adapter_entry"]["managed_files"] == [pcsx2.PCSX2_TARGET_RELATIVE_TEXT]
    assert [row["joystick_index"] for row in lane["mapping"]["players"]] == [1, 2]
    assert [row["joystick_index"] for row in lane["mapping"]["players"]] != [91, 92]
    assert sorted(compiled["source_digests"]) == [
        "pcsx2:player1:profile:8bitdo_ultimate:bytes",
        "pcsx2:player1:profile:8bitdo_ultimate:normalized",
        "pcsx2:player2:profile:8bitdo_ultimate:bytes",
        "pcsx2:player2:profile:8bitdo_ultimate:normalized",
    ]


@pytest.mark.parametrize(
    ("roster", "reason"),
    [
        (_native_roster(connected=False), "server-resolved XInput slot"),
        (_native_roster(interface="dinput"), "server-resolved XInput slot"),
        (_native_roster(slots=(1, 1)), "distinct this-boot XInput slots"),
        (_native_roster(slots=(1, 4)), "from 0 through 3"),
        (_native_roster(source="saved_preferences"), "server-resolved XInput slot"),
    ],
)
def test_manager_compiler_rejects_offline_non_xinput_duplicate_range_and_missing_proof(
    tmp_path,
    monkeypatch,
    roster,
    reason,
):
    manager, *_rest = _native_manager(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match=reason):
        _compile_native(manager, roster=roster)


def test_manager_compiler_rejects_profile_drift_and_missing_profile_proof(tmp_path, monkeypatch):
    manager, *_rest = _native_manager(tmp_path, monkeypatch)
    players = _native_players()
    drifted = _native_preferences(players)
    drifted["players"][1]["deadzone"] = 0.3
    with pytest.raises(ValueError, match="changed after preference-v3 compilation"):
        _compile_native(manager, players=players, preferences=drifted)

    monkeypatch.setattr(
        "backend.services.console_wizard_manager.get_profile_details",
        lambda _profile_id: None,
    )
    with pytest.raises(ValueError, match="profile is not installed"):
        _compile_native(manager, players=players)


def test_manager_native_apply_readback_and_exact_bytes_presence_restore(tmp_path, monkeypatch):
    manager, target, original = _native_manager(tmp_path, monkeypatch)
    lane = _compile_native(manager)["lane"]
    snapshot = manager.setup_transaction_snapshot_lane(lane)

    result = manager.setup_transaction_apply_lane(lane)
    assert result["status"] == "applied"
    assert result["validation"]["status"] == "pass"
    assert target.read_bytes() != original

    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)
    assert restored["verified"] is True
    assert target.read_bytes() == original

    absent_snapshot = {target: None}
    target.write_bytes(b"created after absent snapshot")
    absent_restore = manager.setup_transaction_restore_lane_snapshot(absent_snapshot)
    assert absent_restore["verified"] is True
    assert not target.exists()


def test_dispatcher_includes_pcsx2_and_leaves_exact_six_pending(tmp_path, monkeypatch):
    manager, *_rest = _native_manager(tmp_path, monkeypatch)
    players = _native_players()
    for domain_id in ("retroarch", "dolphin"):
        monkeypatch.setattr(
            manager,
            f"_setup_transaction_compile_{domain_id}_lane",
            lambda _domain=domain_id, **_kwargs: {
                "lane": {
                    "domain_id": _domain,
                    "status": "ready",
                    "players": [1, 2],
                    "mapping": {f"{_domain}:proof": "ready"},
                },
                "source_digests": {f"{_domain}:test": "digest"},
            },
        )
    capabilities = [{"domain_id": domain_id} for domain_id in manager._setup_transaction_inventory_domains()]
    for capability in capabilities[:3]:
        capability.update(
            {
                "certification_inventory": "golden_reference_wizard_lanes.v1",
                "ownership_lane": "wizard_console",
                "installed": True,
                "player_contract": "p1_p2",
                "required_external_gamepad_players": [1, 2],
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
        )

    compiled = manager.setup_transaction_compile_api_lanes(
        cabinet_id="server-cabinet",
        user_profile_id="profile",
        players=players,
        resolved_roster=_native_roster(),
        preference_document=_native_preferences(players),
        capabilities=capabilities,
        inventory_version="golden_reference_wizard_lanes.v1",
    )

    assert compiled["status"] == "native_certification_pending"
    assert [lane["domain_id"] for lane in compiled["lanes"]] == ["retroarch", "dolphin", "pcsx2"]
    assert compiled["pending_domains"] == ["cemu", "rpcs3", "redream", "duckstation", "yuzu", "ppsspp"]
