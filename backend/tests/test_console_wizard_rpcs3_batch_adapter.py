import copy
import hashlib
import json
from pathlib import Path

import pytest

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services import device_scanner, gamepad_preferences
from backend.services.console_wizard_manager import ConsoleWizardManager


RPCS3_ACTIVE_RELATIVE = "LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml"
RPCS3_PROFILE_RELATIVE = "LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml"
RPCS3_MAIN_RELATIVE = "LaunchBox/Emulators/rpcs3/config/config.yml"
RPCS3_FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "wizard_native_configs"
    / "rpcs3_global_default_input_excerpt.yml"
)


def _manifest() -> dict:
    return {
        "sanctioned_paths": list(
            dict.fromkeys(
                [
                    "config/mappings",
                    "configs/console_wizard",
                    "state",
                    "state/console_wizard",
                    "backups",
                    "logs",
                    *DEFAULT_SANCTIONED_PATHS,
                ]
            )
        )
    }


def _manager(root: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(root, _manifest())


def _write_file(root: Path, relative_path: str, text: str) -> Path:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_active_profiles(root: Path, profile_name: str = "Default") -> Path:
    return _write_file(root, RPCS3_ACTIVE_RELATIVE, f"Active Profiles:\n  global: {profile_name}\n")


def _profile_text(*, matching: bool = False) -> str:
    cross = "A" if matching else "OLD"
    return (
        "# local comment stays\n"
        "Player 1 Input:\n"
        "  Handler: Null\n"
        "  Device: Keyboard\n"
        "  Config:\n"
        "    Cross: " + cross + "\n"
        "    Circle: OLD\n"
        "    Square: OLD\n"
        "    Triangle: OLD\n"
        "    Start: OLD\n"
        "    Select: OLD\n"
        "    Left: OLD\n"
        "    Right: OLD\n"
        "    Up: OLD\n"
        "    Down: OLD\n"
        "    R1: OLD\n"
        "    R2: OLD\n"
        "    R3: OLD\n"
        "    L1: OLD\n"
        "    L2: OLD\n"
        "    L3: OLD\n"
        "    Pressure Intensity Percent: 50\n"
        "  Buddy Device: \"\"\n"
        "Player 2 Input:\n"
        "  Handler: Null\n"
        "  Config: {}\n"
    )


def _matching_profile_text(manager: ConsoleWizardManager) -> str:
    return manager._patch_rpcs3_profile_text(_profile_text(matching=True))


def _stale_main_config_text() -> str:
    return (
        "Miscellaneous:\n"
        "  Start games in fullscreen mode: true\n"
        "rpcs3_preview:\n"
        "  schema: wizard_snapshot_mapping\n"
        "  live_write_authority: rpcs3\n"
        "pad0:\n"
        "  player: p1\n"
        "  mapping_kind: rpcs3_pad_profile_live_intent\n"
        "  controls:\n"
        "    Cross: '4'\n"
        "pad1:\n"
        "  player: p2\n"
        "  mapping_kind: rpcs3_pad_profile_live_intent\n"
        "  controls:\n"
        "    Cross: '20'\n"
        "Log: {}\n"
    )


def _base() -> dict:
    return {
        "emulator": "rpcs3",
        "display_name": "RPCS3",
        "config_format": "yaml",
        "target_file": RPCS3_PROFILE_RELATIVE,
        "status": "pending",
        "operation": "none",
        "has_changes": False,
        "backup_path": None,
        "validation": None,
    }


def _complete_controls() -> dict:
    controls = {}
    value = 1
    for player in (1, 2):
        for control in (
            "up",
            "down",
            "left",
            "right",
            "button1",
            "button2",
            "button3",
            "button4",
            "start",
            "coin",
        ):
            controls[f"p{player}.{control}"] = {"pin": f"button_{value}", "type": "button"}
            value += 1
    return controls


def _device() -> device_scanner._ScannedDevice:
    physical_id = (
        "controller-physical-v1:"
        + hashlib.sha256(b"rpcs3-configure-all-physical").hexdigest()[:32]
    )
    interface_id = (
        "controller-interface-v1:"
        + hashlib.sha256(b"rpcs3-configure-all-interface").hexdigest()[:32]
    )
    device = device_scanner._ScannedDevice(
        {
            "device_id": interface_id,
            "physical_device_id": physical_id,
            "controller_interface_id": interface_id,
            "identity_contract": "controller_identity.v1",
            "identity_quality": "session_only",
            "product": "8BitDo Ultimate Wireless Controller",
            "manufacturer": "8BitDo",
            "connected": True,
            "source": "live_device_scan",
            "interface": "xinput",
            "joystick_index": 0,
            "controller_domain": "controller_wizard",
            "identity_proven": True,
            "endpoint_awake": True,
            "presence_contract": "controller_hotplug_presence.v1",
            "presence_proof_method": "controlled_endpoint_cycle.v1",
            "presence_proof_player": 1,
            "presence_proof_expires_in_seconds": 1800,
            "num_buttons": 10,
            "num_axes": 4,
            "num_hats": 1,
            "xinput": True,
        }
    )
    device._controller_identity = {
        "fixture_physical_basis": "rpcs3-configure-all-physical",
        "fixture_interface_basis": "rpcs3-configure-all-interface",
        "presence_contract": "controller_hotplug_presence.v1",
        "presence_proof_method": "controlled_endpoint_cycle.v1",
        "presence_proof_player": 1,
        "presence_proof_digest": hashlib.sha256(
            b"rpcs3-configure-all-presence-proof"
        ).hexdigest(),
    }
    device._wizard_sdl_identity = {
        "sdl_guid": "030003f05e0400008e02000000007200",
        "sdl_instance_id": 0,
        "sdl_controller_mapping": {
            "a": "b0",
            "b": "b1",
            "x": "b2",
            "y": "b3",
            "start": "b7",
            "dpup": "h0.1",
            "dpdown": "h0.4",
            "dpleft": "h0.8",
            "dpright": "h0.2",
            "leftx": "a0",
            "lefty": "a1",
            "lefttrigger": "a4",
            "righttrigger": "a5",
        },
    }
    return device


NATIVE_RPC3_MAPPINGS = {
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


def _native_players() -> list[dict]:
    return [
        {
            "player": player,
            "profile_id": "8bitdo_ultimate",
            "mappings": copy.deepcopy(NATIVE_RPC3_MAPPINGS),
            "deadzone": 0.1 * player,
            "calibration": {"left_stick": "verified"},
            # Client/saved indices are evidence only and must be ignored.
            "joystick_index": 90 + player,
        }
        for player in (1, 2)
    ]


def _native_roster(*, slots=(0, 2)) -> list[dict]:
    return [
        {
            "player": player,
            "live_device": {
                "device_id": f"live-rpcs3-pad-{player}",
                "name": f"Live RPCS3 Pad {player}",
                "product": f"Live RPCS3 Pad {player}",
                "interface": "xinput",
                "joystick_index": slots[player - 1],
                "xinput": True,
                "connected": True,
                "source": "live_device_scan",
                "controller_domain": "controller_wizard",
                "identity_contract": "controller_identity.v1",
                "physical_device_id": f"controller-physical-v1:{player:032x}",
            },
            "binding_evidence": {
                "source": "live_device_scan",
                "ownership_proof": "controller_wizard_domain",
                "controller_domain": "controller_wizard",
            },
        }
        for player in (1, 2)
    ]


def _native_preferences(players: list[dict], roster: list[dict]) -> dict:
    roster_by_player = {row["player"]: row for row in roster}
    return gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id="cabinet-test",
        saved_at="2026-08-04T12:00:00+00:00",
        players=[
            {
                "player": row["player"],
                "profile_id": row["profile_id"],
                "mappings": copy.deepcopy(row["mappings"]),
                "deadzone": row["deadzone"],
                "calibration": copy.deepcopy(row["calibration"]),
                "live_device": {
                    **{
                        key: roster_by_player[row["player"]]["live_device"][key]
                        for key in (
                            "device_id",
                            "interface",
                            "joystick_index",
                            "xinput",
                            "name",
                            "product",
                        )
                    },
                    # The persisted identity is always physical; the slot is
                    # only the boot-time lookup.
                    "physical_device_id": (
                        f"controller-physical-v1:{row['player']:032x}"
                    ),
                },
            }
            for row in players
        ],
    )


def _write_native_chain(root: Path, *, profile_bytes: bytes | None = None) -> dict[str, Path]:
    active = _write_active_profiles(root)
    fixture = profile_bytes if profile_bytes is not None else RPCS3_FIXTURE.read_bytes()
    profile = root / RPCS3_PROFILE_RELATIVE
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_bytes(fixture)
    config = _write_file(root, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    return {"profile": profile, "active_profiles": active, "config": config}


def _compile_native(
    manager: ConsoleWizardManager,
    *,
    players: list[dict] | None = None,
    roster: list[dict] | None = None,
    preferences: dict | None = None,
) -> dict:
    players = players or _native_players()
    roster = roster or _native_roster()
    return manager._setup_transaction_compile_rpcs3_lane(
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=preferences or _native_preferences(players, roster),
    )


def test_rpcs3_active_profile_resolution_uses_global_default(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    manager = _manager(tmp_path)

    resolution = manager._rpcs3_active_profile_resolution()

    assert resolution["status"] == "ready"
    assert resolution["target_relative_path"] == RPCS3_PROFILE_RELATIVE
    assert resolution["active_profile_name"] == "Default"


def test_rpcs3_active_profile_resolution_blocks_missing_active_profile(tmp_path):
    manager = _manager(tmp_path)

    resolution = manager._rpcs3_active_profile_resolution()

    assert resolution["status"] == "missing"
    assert "active_profiles.yml is missing" in resolution["reason"]


def test_rpcs3_batch_preview_blocks_malformed_profile_shape(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, "Not Player Input:\n  Config: {}\n")
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_rpcs3_entry(_base(), {})

    assert result["status"] == "blocked"
    failed_keys = {failure["key"] for failure in result["validation"]["failed"]}
    assert "Player 1 Input" in failed_keys


def test_rpcs3_batch_preview_ready_when_profile_or_stale_main_config_needs_work(tmp_path):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    manager = _manager(tmp_path)

    result = manager._build_auto_configure_rpcs3_entry(_base(), {})

    assert result["status"] == "ready"
    assert result["operation"] == "update"
    assert result["has_changes"] is True
    assert result["safety"]["uses_generic_writer"] is False
    assert result["safety"]["uses_generic_cascade"] is False
    assert result["stale_config_keys"] == ["rpcs3_preview", "pad0", "pad1"]


def test_rpcs3_batch_preview_unchanged_when_profile_matches_and_main_config_is_clean(tmp_path):
    _write_active_profiles(tmp_path)
    manager = _manager(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _matching_profile_text(manager))
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, "Miscellaneous:\n  Start games in fullscreen mode: true\n")

    result = manager._build_auto_configure_rpcs3_entry(_base(), {})

    assert result["status"] == "unchanged"
    assert result["has_changes"] is False


def test_rpcs3_batch_apply_creates_backup_patches_profile_and_removes_stale_main_block(tmp_path):
    _write_active_profiles(tmp_path)
    profile_path = _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    main_path = _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_rpcs3_entry(_base(), {})

    result = manager._apply_auto_configure_rpcs3_entry(entry)

    profile_text = profile_path.read_text(encoding="utf-8")
    main_text = main_path.read_text(encoding="utf-8")
    assert result["status"] == "applied"
    assert len(result["backup_paths"]) == 3
    assert result["validation"]["status"] == "pass"
    assert "Handler: XInput" in profile_text
    assert 'Device: "XInput Pad #1"' in profile_text
    assert "Cross: A" in profile_text
    assert "Select: Back" in profile_text
    assert "Pressure Intensity Percent: 50" in profile_text
    assert "rpcs3_preview" not in main_text
    assert "mapping_kind: rpcs3_pad_profile_live_intent" not in main_text
    assert "Miscellaneous:" in main_text
    assert "Log: {}" in main_text


def test_rpcs3_batch_apply_rolls_back_after_readback_failure(tmp_path, monkeypatch):
    _write_active_profiles(tmp_path)
    original_profile = _profile_text()
    profile_path = _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, original_profile)
    main_path = _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    original_main = main_path.read_text(encoding="utf-8")
    manager = _manager(tmp_path)
    entry = manager._build_auto_configure_rpcs3_entry(_base(), {})

    def fake_validation(_target: Path, *, main_config_path: Path | None = None) -> dict:
        return {
            "status": "failed",
            "strategy": "rpcs3_active_profile_readback",
            "verified": [],
            "failed": [{"key": "Player 1 Input/Config/Cross", "expected": "A", "actual": "BROKEN"}],
        }

    monkeypatch.setattr(manager, "_validate_rpcs3_active_profile", fake_validation)

    result = manager._apply_auto_configure_rpcs3_entry(entry)

    assert result["status"] == "failed"
    assert result["backup_path"]
    assert result["write_completed"] is True
    assert profile_path.read_text(encoding="utf-8") == original_profile
    assert main_path.read_text(encoding="utf-8") == original_main


def test_rpcs3_configure_all_route_previews_but_never_applies_the_legacy_batch(tmp_path):
    """Preview stays a dry run; the legacy batch apply door is retired."""

    from fastapi import HTTPException

    _write_active_profiles(tmp_path)
    original_profile = _profile_text()
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, original_profile)
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    redream = tmp_path / "LaunchBox" / "Emulators" / "redream.x86_64-windows-v1.5.0" / "redream.cfg"
    redream.parent.mkdir(parents=True, exist_ok=True)
    redream.write_text("profile0=\ninput0=\n", encoding="utf-8")

    manager = _manager(tmp_path)
    device = _device()
    with pytest.raises(HTTPException) as preview_refusal:
        manager.preview_auto_configure_all(
            device_id=device["device_id"],
            devices=[device],
            controls_override=_complete_controls(),
        )

    assert preview_refusal.value.status_code == 409
    assert preview_refusal.value.detail["code"] == "legacy_batch_disabled"
    assert "rpcs3" in ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS
    assert "redream" not in ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS

    with pytest.raises(HTTPException) as refusal:
        manager.apply_auto_configure_all(
            plan_fingerprint="retired-subset-plan",
            device_id=device["device_id"],
            devices=[device],
            controls_override=_complete_controls(),
        )

    assert refusal.value.status_code == 409
    assert refusal.value.detail["code"] == "legacy_batch_disabled"
    assert (tmp_path / RPCS3_PROFILE_RELATIVE).read_text(encoding="utf-8") == original_profile
    assert redream.read_text(encoding="utf-8") == "profile0=\ninput0=\n"
    assert not (tmp_path / "logs" / "changes.jsonl").exists()


def test_native_rpcs3_compiler_builds_server_owned_p1_p2_plan(tmp_path):
    _write_native_chain(tmp_path)
    compiled = _compile_native(_manager(tmp_path))
    lane = compiled["lane"]
    entry = lane["adapter_entry"]

    assert lane["domain_id"] == "rpcs3"
    assert lane["players"] == lane["requested_players"] == [1, 2]
    assert lane["certified_players"] == lane["planned_players"] == [1, 2]
    assert lane["mapping"]["schema"] == "rpcs3_native_xinput_p1_p2.v1"
    assert [row["device"] for row in lane["mapping"]["players"]] == [
        "XInput Pad #1",
        "XInput Pad #3",
    ]
    assert entry["adapter"] == "rpcs3_active_profile_p1_p2.v1"
    assert entry["managed_files"] == [
        RPCS3_PROFILE_RELATIVE,
        RPCS3_ACTIVE_RELATIVE,
        RPCS3_MAIN_RELATIVE,
    ]
    assert entry["target_files"] == entry["managed_files"]
    assert set(entry["expected_sha256_by_file"]) == set(entry["managed_files"])
    assert set(entry["proposed_sha256_by_file"]) == set(entry["managed_files"])
    assert sorted(compiled["source_digests"]) == [
        "rpcs3:active_profiles:bytes",
        "rpcs3:config:bytes",
        "rpcs3:player1:profile:8bitdo_ultimate:bytes",
        "rpcs3:player1:profile:8bitdo_ultimate:normalized",
        "rpcs3:player2:profile:8bitdo_ultimate:bytes",
        "rpcs3:player2:profile:8bitdo_ultimate:normalized",
        "rpcs3:profile:bytes",
    ]
    serialized = json.dumps(entry)
    assert "live-rpcs3-pad" not in serialized
    assert "joystick_index" not in serialized


def test_native_rpcs3_compiler_accepts_proof_resolved_native_xinput_slots(tmp_path):
    _write_native_chain(tmp_path)
    roster = _native_roster(slots=(2, 3))
    for row in roster:
        row["live_device"]["interface"] = "xinput_native"

    compiled = _compile_native(_manager(tmp_path), roster=roster)

    assert [row["device"] for row in compiled["lane"]["mapping"]["players"]] == [
        "XInput Pad #3",
        "XInput Pad #4",
    ]


def test_native_xinput_roster_does_not_unlock_dolphin_lane(tmp_path):
    manager = _manager(tmp_path)
    players = _native_players()
    roster = _native_roster(slots=(2, 3))
    for row in roster:
        row["live_device"]["interface"] = "xinput_native"

    with pytest.raises(ValueError, match="Dolphin requires.*server-resolved XInput"):
        manager._setup_transaction_compile_dolphin_lane(
            user_profile_id="owner",
            players=players,
            resolved_roster=roster,
            preference_document=_native_preferences(players, roster),
        )


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda roster: roster[1]["live_device"].update(joystick_index=0), "distinct this-boot XInput slots"),
        (lambda roster: roster[1]["live_device"].update(device_id="live-rpcs3-pad-1"), "distinct live controller identities"),
        (lambda roster: roster[1]["live_device"].update(connected=False), "server-resolved XInput slot"),
        (lambda roster: roster[1]["live_device"].update(source="saved_preferences"), "server-resolved XInput slot"),
        (lambda roster: roster[1]["live_device"].update(joystick_index=4), "slot from 0 through 3"),
    ],
)
def test_native_rpcs3_compiler_rejects_untrusted_or_duplicate_roster(
    tmp_path,
    mutate,
    reason,
):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    players = _native_players()
    roster = _native_roster()
    preferences = _native_preferences(players, roster)
    mutate(roster)

    with pytest.raises(ValueError, match=reason):
        _compile_native(
            manager,
            players=players,
            roster=roster,
            preferences=preferences,
        )


def test_native_rpcs3_compiler_rejects_preference_drift_and_bad_mapping(tmp_path):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    players = _native_players()
    roster = _native_roster()
    preferences = _native_preferences(players, roster)
    players[0]["deadzone"] = 0.33
    with pytest.raises(ValueError, match="changed after preference-v3"):
        _compile_native(manager, players=players, roster=roster, preferences=preferences)

    players = _native_players()
    preferences = _native_preferences(players, roster)
    players[0]["mappings"]["a"] = players[0]["mappings"]["b"]
    preferences["players"][0]["mappings"]["a"] = preferences["players"][0]["mappings"]["b"]
    with pytest.raises(ValueError, match="cannot assign one physical input twice"):
        _compile_native(manager, players=players, roster=roster, preferences=preferences)

    players = _native_players()
    players[0]["mappings"]["up"] = "axis-1-pos"
    preferences = _native_preferences(players, roster)
    with pytest.raises(ValueError, match="mapping 'up' is invalid"):
        _compile_native(manager, players=players, roster=roster, preferences=preferences)


def test_native_rpcs3_renderer_preserves_bom_crlf_comments_and_player3(tmp_path):
    original = RPCS3_FIXTURE.read_text(encoding="utf-8")
    original += "\n# preserve before P3\nPlayer 3 Input:\n  Handler: Null\n  Device: Null\n  Config: {}\n"
    original = original.replace("\n", "\r\n")
    paths = _write_native_chain(tmp_path, profile_bytes=b"\xef\xbb\xbf" + original.encode("utf-8"))
    manager = _manager(tmp_path)
    compiled = _compile_native(manager)
    lane = compiled["lane"]
    monkey_players = lane["mapping"]["players"]

    rendered = manager._rpcs3_render_native_pair_bytes(paths["profile"].read_bytes(), monkey_players)

    assert rendered.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in rendered and b"\n" not in rendered.replace(b"\r\n", b"")
    text = rendered.decode("utf-8-sig")
    assert "# preserve before P3" in text
    assert "Player 3 Input:\r\n  Handler: Null" in text
    assert "Pressure Intensity Percent: 50" in text
    assert 'Player 1 Input:\r\n  Handler: XInput\r\n  Device: "XInput Pad #1"' in text
    assert 'Player 2 Input:\r\n  Handler: XInput\r\n  Device: "XInput Pad #3"' in text
    assert "Left Stick Deadzone: 3277" in text
    assert "Right Stick Deadzone: 6553" in text


def test_native_rpcs3_renderer_supports_valid_direction_axes_and_rejects_duplicates(tmp_path):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    mappings = dict(NATIVE_RPC3_MAPPINGS)
    mappings.update({
        "up": "axis-1-neg",
        "down": "axis-1-pos",
        "left": "axis-0-neg",
        "right": "axis-0-pos",
    })
    config = manager._rpcs3_native_player_config(mappings, 0.15)
    assert {key: config[key] for key in ("Up", "Down", "Left", "Right")} == {
        "Up": "LS Y+",
        "Down": "LS Y-",
        "Left": "LS X-",
        "Right": "LS X+",
    }
    assert config["Left Stick Deadzone"] == config["Right Stick Deadzone"] == 4915
    assert config["PS Button"] == "Guide"

    duplicate = RPCS3_FIXTURE.read_text(encoding="utf-8").replace(
        "    Cross: A\n",
        "    Cross: A\n    Cross: B\n",
        1,
    ).encode("utf-8")
    with pytest.raises(ValueError, match="duplicate managed key 'Cross'"):
        manager._rpcs3_render_native_pair_bytes(
            duplicate,
            _compile_native(manager)["lane"]["mapping"]["players"],
        )


def test_native_rpcs3_snapshot_apply_and_exact_restore(tmp_path, monkeypatch):
    paths = _write_native_chain(tmp_path)
    before = {name: path.read_bytes() for name, path in paths.items()}
    manager = _manager(tmp_path)
    lane = _compile_native(manager)["lane"]
    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: {"running": False})

    snapshot = manager.setup_transaction_snapshot_lane(lane)
    result = manager.setup_transaction_apply_lane(lane)

    assert snapshot == {paths[name].resolve(): before[name] for name in ("profile", "active_profiles", "config")}
    assert result["status"] == "applied"
    assert result["validation"]["status"] == "pass"
    assert paths["active_profiles"].read_bytes() == before["active_profiles"]
    profile = paths["profile"].read_text(encoding="utf-8")
    assert 'Device: "XInput Pad #1"' in profile
    assert 'Device: "XInput Pad #3"' in profile
    assert profile.count("Cross: A") == 2
    assert profile.count("Circle: B") == 2
    assert profile.count("PS Button: Guide") == 2
    assert "rpcs3_preview" not in paths["config"].read_text(encoding="utf-8")
    assert "Miscellaneous:" in paths["config"].read_text(encoding="utf-8")
    assert "Log: {}" in paths["config"].read_text(encoding="utf-8")

    restored = manager.setup_transaction_restore_lane_snapshot(snapshot)
    assert restored == {"verified": True, "errors": []}
    assert {name: path.read_bytes() for name, path in paths.items()} == before


@pytest.mark.parametrize(
    "state",
    [
        {"running": True},
        {"running": None, "reason": "unavailable"},
    ],
)
def test_native_rpcs3_compile_blocks_running_or_unknown_process(
    tmp_path,
    monkeypatch,
    state,
):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: state)

    with pytest.raises(ValueError, match="RPCS3"):
        _compile_native(manager)


def test_native_rpcs3_partial_write_is_exactly_recoverable_by_outer_snapshot(
    tmp_path,
    monkeypatch,
):
    paths = _write_native_chain(tmp_path)
    before = {name: path.read_bytes() for name, path in paths.items()}
    manager = _manager(tmp_path)
    lane = _compile_native(manager)["lane"]
    snapshot = manager.setup_transaction_snapshot_lane(lane)
    original_atomic = manager._atomic_replace_and_verify
    calls = []

    def fail_second_write(path, payload):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("forced config readback failure")
        original_atomic(path, payload)

    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: {"running": False})
    monkeypatch.setattr(manager, "_atomic_replace_and_verify", fail_second_write)
    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "failed"
    assert result["failure_code"] == "rpcs3_pair_apply_failed"
    assert paths["profile"].read_bytes() != before["profile"]
    assert manager.setup_transaction_restore_lane_snapshot(snapshot) == {
        "verified": True,
        "errors": [],
    }
    assert {name: path.read_bytes() for name, path in paths.items()} == before


@pytest.mark.parametrize(
    ("state", "code"),
    [
        ({"running": True}, "rpcs3_process_running"),
        (
            {"running": None, "reason": "unavailable"},
            "rpcs3_process_state_unverified",
        ),
    ],
)
def test_native_rpcs3_apply_blocks_running_or_unknown_process(tmp_path, monkeypatch, state, code):
    paths = _write_native_chain(tmp_path)
    before = {name: path.read_bytes() for name, path in paths.items()}
    manager = _manager(tmp_path)
    lane = _compile_native(manager)["lane"]
    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: state)

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert result["failure_code"] == code
    assert {name: path.read_bytes() for name, path in paths.items()} == before


@pytest.mark.parametrize(
    ("state", "code"),
    [
        ({"running": True}, "rpcs3_process_running"),
        ({"running": None, "reason": "unavailable"}, "rpcs3_process_unknown"),
    ],
)
def test_native_rpcs3_restore_blocks_process_when_bytes_would_change(
    tmp_path,
    monkeypatch,
    state,
    code,
):
    paths = _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    snapshot = {path.resolve(): path.read_bytes() for path in paths.values()}
    paths["profile"].write_bytes(b"external-change")
    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: state)

    preflight = manager.setup_transaction_preflight_restore_lane_snapshot(snapshot)
    result = manager.setup_transaction_restore_lane_snapshot(snapshot)

    assert preflight["status"] == "blocked"
    assert preflight["failure_code"] == code
    assert result["verified"] is False
    assert result["failure_code"] == code
    assert paths["profile"].read_bytes() == b"external-change"


def test_native_rpcs3_restore_noop_is_allowed_without_process_probe(tmp_path, monkeypatch):
    paths = _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    snapshot = {path.resolve(): path.read_bytes() for path in paths.values()}
    monkeypatch.setattr(
        manager,
        "_rpcs3_process_state",
        lambda: pytest.fail("an exact no-op restore must not probe RPCS3"),
    )

    preflight = manager.setup_transaction_preflight_restore_lane_snapshot(snapshot)
    result = manager.setup_transaction_restore_lane_snapshot(snapshot)

    assert preflight == {
        "status": "ready",
        "mutation_required": False,
        "rpcs3_mutation_required": False,
    }
    assert result == {"verified": True, "errors": []}


def test_native_rpcs3_source_drift_blocks_before_write(tmp_path, monkeypatch):
    paths = _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    lane = _compile_native(manager)["lane"]
    paths["active_profiles"].write_bytes(paths["active_profiles"].read_bytes() + b"# drift\n")
    after_drift = {name: path.read_bytes() for name, path in paths.items()}
    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: pytest.fail("drift blocks before process/apply"))

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "rpcs3_pair_source_drift"
    assert {name: path.read_bytes() for name, path in paths.items()} == after_drift


def test_native_rpcs3_unchanged_never_dispatches_write(tmp_path, monkeypatch):
    paths = _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    first = _compile_native(manager)["lane"]
    monkeypatch.setattr(manager, "_rpcs3_process_state", lambda: {"running": False})
    assert manager.setup_transaction_apply_lane(first)["status"] == "applied"
    unchanged = _compile_native(manager)["lane"]
    assert unchanged["status"] == "unchanged"
    before = {name: path.read_bytes() for name, path in paths.items()}
    monkeypatch.setattr(
        manager,
        "_atomic_replace_and_verify",
        lambda *_args, **_kwargs: pytest.fail("unchanged RPCS3 lane must not write"),
    )

    snapshot = manager.setup_transaction_snapshot_lane(unchanged)
    result = manager.setup_transaction_apply_lane(unchanged)

    assert unchanged["status"] == "unchanged"
    assert result["status"] == "unchanged"
    assert set(snapshot) == {path.resolve() for path in paths.values()}
    assert {name: path.read_bytes() for name, path in paths.items()} == before


def test_native_rpcs3_blocks_unsafe_or_per_title_profile_chain(tmp_path):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    _write_active_profiles(tmp_path, "../Default")
    with pytest.raises(ValueError, match="safe profile filename"):
        _compile_native(manager)

    _write_file(
        tmp_path,
        RPCS3_ACTIVE_RELATIVE,
        "Active Profiles:\n  global: Default\n  BLUS12345: Custom\n",
    )
    with pytest.raises(ValueError, match="per-title active profile"):
        _compile_native(manager)

    _write_file(
        tmp_path,
        RPCS3_ACTIVE_RELATIVE,
        "Active Profiles:\n  global: Default\nActive Profiles:\n  global: Default\n",
    )
    with pytest.raises(ValueError, match="exactly one Active Profiles block"):
        _compile_native(manager)


def test_native_rpcs3_rejects_inline_or_duplicate_managed_yaml(tmp_path):
    malformed = RPCS3_FIXTURE.read_text(encoding="utf-8").replace(
        "  Config:\n",
        "  Config: {}\n",
        1,
    ).encode("utf-8")
    _write_native_chain(tmp_path, profile_bytes=malformed)
    manager = _manager(tmp_path)
    with pytest.raises(ValueError, match="malformed YAML|readback validation"):
        _compile_native(manager)

    duplicate = RPCS3_FIXTURE.read_text(encoding="utf-8").replace(
        "    Cross: A\n",
        "    Cross: A\n    Cross: B\n",
        1,
    ).encode("utf-8")
    _write_native_chain(tmp_path, profile_bytes=duplicate)
    with pytest.raises(ValueError, match="duplicate managed key 'Cross'"):
        _compile_native(manager)


def test_legacy_rpcs3_configure_all_cannot_invoke_private_pair_path(tmp_path, monkeypatch):
    _write_active_profiles(tmp_path)
    _write_file(tmp_path, RPCS3_PROFILE_RELATIVE, _profile_text())
    _write_file(tmp_path, RPCS3_MAIN_RELATIVE, _stale_main_config_text())
    manager = _manager(tmp_path)
    monkeypatch.setattr(
        manager,
        "_rpcs3_render_native_pair_bytes",
        lambda *_args, **_kwargs: pytest.fail("legacy Configure-All must not invoke private P1/P2 rendering"),
    )

    entry = manager._build_auto_configure_rpcs3_entry(_base(), {})
    result = manager._apply_auto_configure_rpcs3_entry(entry)

    assert result["status"] == "applied"
    assert "Cross: A" in (tmp_path / RPCS3_PROFILE_RELATIVE).read_text(encoding="utf-8")


def test_native_rpcs3_dispatcher_adds_fifth_lane_with_four_remaining(tmp_path, monkeypatch):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    players = _native_players()
    roster = _native_roster()
    for domain_id in ("retroarch", "dolphin", "pcsx2", "cemu"):
        monkeypatch.setattr(
            manager,
            f"_setup_transaction_compile_{domain_id}_lane",
            lambda _domain=domain_id, **_kwargs: {
                "lane": {
                    "domain_id": _domain,
                    "status": "ready",
                    "players": [1, 2],
                    "mapping": {"schema": f"{_domain}.test"},
                },
                "source_digests": {f"{_domain}:test": "a" * 64},
            },
        )
    capabilities = [
        {"domain_id": domain_id}
        for domain_id in manager._setup_transaction_inventory_domains()
    ]
    for capability in capabilities[:5]:
        capability.update({
            "certification_inventory": "golden_reference_wizard_lanes.v1",
            "ownership_lane": "wizard_console",
            "installed": True,
            "player_contract": "p1_p2",
            "required_external_gamepad_players": [1, 2],
            "binding_mode": "server_resolved_live",
            "requires_live_rebind": True,
            "clone_safe": True,
        })

    compiled = manager.setup_transaction_compile_api_lanes(
        cabinet_id="cabinet-test",
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=_native_preferences(players, roster),
        capabilities=capabilities,
        inventory_version="golden_reference_wizard_lanes.v1",
    )

    assert [lane["domain_id"] for lane in compiled["lanes"]] == [
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
    ]
    assert compiled["pending_domains"] == ["redream", "duckstation", "yuzu", "ppsspp"]


def test_targeted_rpcs3_dispatcher_invokes_only_the_native_pair_lane(tmp_path, monkeypatch):
    _write_native_chain(tmp_path)
    manager = _manager(tmp_path)
    players = _native_players()
    roster = _native_roster()
    for domain_id in ("retroarch", "dolphin", "pcsx2", "cemu", "duckstation"):
        monkeypatch.setattr(
            manager,
            f"_setup_transaction_compile_{domain_id}_lane",
            lambda **_kwargs: pytest.fail(
                "an RPCS3-only transaction must not compile another emulator lane"
            ),
        )
    monkeypatch.setattr(
        manager,
        "_build_auto_configure_rpcs3_entry",
        lambda *_args, **_kwargs: pytest.fail(
            "an RPCS3-only transaction must not use legacy Configure All"
        ),
    )
    capability = {
        "domain_id": "rpcs3",
        "certification_inventory": "golden_reference_wizard_lanes.v1",
        "ownership_lane": "wizard_console",
        "installed": True,
        "player_contract": "p1_p2",
        "required_external_gamepad_players": [1, 2],
        "certified_external_gamepad_players": [1, 2],
        "certification_status": "targeted_transaction_certified",
        "binding_mode": "server_resolved_live",
        "requires_live_rebind": True,
        "clone_safe": True,
    }

    compiled = manager.setup_transaction_compile_api_lanes(
        cabinet_id="cabinet-test",
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=_native_preferences(players, roster),
        capabilities=[capability],
        inventory_version="golden_reference_wizard_lanes.v1",
        target_domain="rpcs3",
    )

    assert compiled["status"] == "ready"
    assert compiled["pending_domains"] == []
    assert compiled["blockers"] == []
    assert compiled["confirmation_text"] == (
        "Apply the reviewed external-controller setup to RPCS3 only."
    )
    assert [lane["domain_id"] for lane in compiled["lanes"]] == ["rpcs3"]
    assert compiled["lanes"][0]["requested_players"] == [1, 2]
    assert compiled["lanes"][0]["planned_players"] == [1, 2]
    assert len(compiled["lanes"][0]["adapter_entry"]["managed_files"]) == 3
