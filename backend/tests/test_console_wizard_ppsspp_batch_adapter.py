import copy
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

import pytest

from backend.constants.sanctioned_paths import DEFAULT_SANCTIONED_PATHS
from backend.services import console_wizard_manager as manager_module
from backend.services import gamepad_preferences
from backend.services.console_wizard_domains import (
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    GOLDEN_REFERENCE_WIZARD_LANES_V1,
)
from backend.services.console_wizard_manager import (
    ConsoleWizardManager,
    _ResolvedLiveDevice,
)
from backend.services.console_wizard_setup_transaction import (
    AUTOMATIC_STRICT_CERTIFIED_DOMAINS,
)


PPSSPP_RELATIVE = (
    "LaunchBox/Emulators/PPSSPPGold/memstick/PSP/SYSTEM/controls.ini"
)
FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "wizard_native_configs"
    / "ppsspp_controls_v1_18_1_excerpt.ini"
)
GUIDED_MAPPINGS = {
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
RAW_P1_ID = "PRIVATE-NATIVE-P1-XINPUT-IDENTITY"
RAW_P2_ID = "PRIVATE-NATIVE-P2-XINPUT-IDENTITY"


def _manifest(*, sanctioned=True) -> dict:
    return {
        "sanctioned_paths": list(DEFAULT_SANCTIONED_PATHS) if sanctioned else []
    }


def _manager(root: Path, *, sanctioned=True) -> ConsoleWizardManager:
    return ConsoleWizardManager(root, _manifest(sanctioned=sanctioned))


def _target(root: Path) -> Path:
    return root / PPSSPP_RELATIVE


def _install(
    root: Path,
    *,
    controls: bytes | None = None,
) -> tuple[Path, bytes]:
    target = _target(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(FIXTURE.read_bytes() if controls is None else controls)
    exe = root / ConsoleWizardManager.PPSSPP_SETUP_EXE_RELATIVE
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe_bytes = b"certified-ppsspp-gold-v1.18.1-test-executable"
    exe.write_bytes(exe_bytes)
    return target, exe_bytes


def _certify_test_build(manager: ConsoleWizardManager, exe_bytes: bytes) -> None:
    manager.PPSSPP_CERTIFIED_EXE_SHA256 = hashlib.sha256(exe_bytes).hexdigest()


def _device(player: int, slot: int) -> _ResolvedLiveDevice:
    return _ResolvedLiveDevice(
        {
            "device_id": RAW_P1_ID if player == 1 else RAW_P2_ID,
            "identity_contract": "controller_identity.v1",
            "identity_quality": "stable",
            "physical_device_id": f"controller-physical-v1:{player:032x}",
            "controller_interface_id": f"controller-interface-v1:{player:032x}",
            "product": "8BitDo Ultimate",
            "name": "8BitDo Ultimate",
            "manufacturer": "8BitDo",
            "interface": "xinput",
            "joystick_index": slot,
            "xinput": True,
            "connected": True,
            "source": "live_device_scan",
            "controller_domain": "controller_wizard",
        }
    )


def _binding_evidence(player: int) -> dict:
    return {
        "source": "live_device_scan",
        "ownership_proof": "chuck_topology_exclusion",
        "controller_domain": "controller_wizard",
        "binding_contract": "controller_runtime_slot_binding.v1",
        "binding_digest": ("d" if player == 1 else "e") * 64,
        "roster_contract": "controller_native_slot_roster.v1",
        "roster_method": "stable_bracketed_xinput.v1",
        "roster_digest": "a" * 64,
        "source_policy_digest": "b" * 64,
        "topology_digest": "c" * 64,
        "physical_identity_joined": False,
    }


def _roster(*, p1_slot=1, p2_slot=3) -> list[dict]:
    return [
        {
            "player": player,
            "live_device": _device(player, slot),
            "binding_evidence": _binding_evidence(player),
        }
        for player, slot in ((1, p1_slot), (2, p2_slot))
    ]


def _players(roster: list[dict]) -> list[dict]:
    return [
        {
            "player": player,
            "profile_id": "8bitdo_ultimate",
            "device_id": roster[player - 1]["live_device"]["device_id"],
            "mappings": copy.deepcopy(GUIDED_MAPPINGS),
            "deadzone": 0.15,
            "calibration": {"left_stick": [-1.0, 0.0, 1.0]},
        }
        for player in (1, 2)
    ]


def _preferences(players: list[dict], roster: list[dict]) -> dict:
    preference_players = []
    for player, row in zip(players, roster):
        device = row["live_device"]
        preference_players.append(
            {
                "player": player["player"],
                "profile_id": player["profile_id"],
                "mappings": copy.deepcopy(player["mappings"]),
                "deadzone": player["deadzone"],
                "calibration": copy.deepcopy(player["calibration"]),
                "live_device": {
                    "device_id": device["device_id"],
                    "interface": device["interface"],
                    "joystick_index": device["joystick_index"],
                    "xinput": True,
                    "name": device["name"],
                    "product": device["product"],
                    # The persisted identity is always physical; the slot above
                    # is only the boot-time lookup.
                    "physical_device_id": (
                        f"controller-physical-v1:{player['player']:032x}"
                    ),
                },
            }
        )
    return gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id="cabinet-test",
        players=preference_players,
        saved_at="2026-08-13T12:00:00+00:00",
    )


def _automatic_result(roster: list[dict]) -> dict:
    return {
        "status": "ready",
        "binding_mode": "automatic_runtime",
        "authority_scope": "session_projection",
        "physical_identity_joined": False,
        "players": copy.deepcopy(roster),
        "blockers": [],
    }


def _prepare(
    tmp_path: Path,
    monkeypatch,
    *,
    p1_slot=1,
    controls=None,
    real_launch_gate=False,
):
    target, exe_bytes = _install(tmp_path, controls=controls)
    manager = _manager(tmp_path)
    _certify_test_build(manager, exe_bytes)
    roster = _roster(p1_slot=p1_slot, p2_slot=3 if p1_slot != 3 else 2)
    players = _players(roster)
    monkeypatch.setattr(manager, "_windows_process_state", lambda _images: {"running": False})

    if not real_launch_gate:
        @contextmanager
        def launch_gate(_executable):
            yield manager.PPSSPP_CERTIFIED_EXE_SHA256

        monkeypatch.setattr(manager, "_ppsspp_executable_mutation_gate", launch_gate)
    monkeypatch.setattr(
        manager,
        "resolve_automatic_live_device_roster",
        lambda **_kwargs: _automatic_result(roster),
    )
    return manager, target, players, roster


def _compile(manager, players, roster):
    return manager._setup_transaction_compile_ppsspp_lane(
        user_profile_id="operator",
        players=players,
        resolved_roster=roster,
        preference_document=_preferences(players, roster),
    )


@pytest.mark.parametrize("slot", [0, 1, 2, 3])
def test_compiler_projects_verified_p1_to_each_native_xinput_slot(
    tmp_path,
    monkeypatch,
    slot,
):
    manager, _target_path, players, roster = _prepare(
        tmp_path,
        monkeypatch,
        p1_slot=slot,
    )

    compiled = _compile(manager, players, roster)
    lane = compiled["lane"]
    entry = lane["adapter_entry"]
    native = lane["mapping"]["players"]
    device_id = 20 + slot

    assert lane["domain_id"] == "ppsspp"
    assert lane["requested_players"] == [1, 2]
    assert lane["certified_players"] == [1]
    assert lane["planned_players"] == [1]
    assert lane["players"] == [1]
    assert entry["adapter"] == "ppsspp_controls_ini_xinput_p1.v1"
    assert lane["mapping"]["schema"] == "ppsspp_native_xinput_p1.v1"
    assert set(native[0]) == {"player", "identity_digest"}
    assert native[0]["player"] == 1
    assert len(native[0]["identity_digest"]) == 64
    proposed = manager._ppsspp_render_native_p1_bytes(FIXTURE.read_bytes(), slot)
    assert f"Cross = {device_id}-96".encode() in proposed
    assert f"An.Right = {device_id}-4000".encode() in proposed
    assert b"Pause = 1-111" in proposed
    assert entry["proposed_sha256_by_file"] == {
        PPSSPP_RELATIVE: hashlib.sha256(proposed).hexdigest()
    }
    assert set(compiled["source_digests"]) == {
        "ppsspp:controls.ini:bytes",
        "ppsspp:executable:bytes",
        "ppsspp:player1:profile:8bitdo_ultimate:bytes",
        "ppsspp:player1:profile:8bitdo_ultimate:normalized",
        "ppsspp:player1:automatic_identity",
    }
    serialized = json.dumps(compiled, sort_keys=True)
    assert RAW_P1_ID not in serialized
    assert RAW_P2_ID not in serialized
    assert str(tmp_path) not in serialized
    assert "joystick_index" not in serialized


def test_renderer_owns_all_gameplay_rows_and_preserves_unrelated_bytes(
    tmp_path,
):
    manager = _manager(tmp_path)
    source = b"\xef\xbb\xbf" + FIXTURE.read_bytes().replace(b"\n", b"\r\n")

    rendered = manager._ppsspp_render_native_p1_bytes(source, 2)
    rerendered = manager._ppsspp_render_native_p1_bytes(rendered, 2)

    assert rendered == rerendered
    assert rendered.startswith(b"\xef\xbb\xbf")
    assert b"\n" not in rendered.replace(b"\r\n", b"")
    for key, code in manager.PPSSPP_SETUP_CONTROL_CODES.items():
        assert rendered.count(f"{key} = 22-{code}".encode()) == 1
    assert rendered.count(b"Pause = 1-111") == 1
    for preserved in (
        b"; Sanitized PPSSPP Gold v1.18.1 controls.ini excerpt.",
        b"Analog limiter = 1-60",
        b"RapidFire = 1-43",
        b"Fast-forward = 1-61",
        b"SpeedToggle = 1-59",
        b"Rewind = 1-66",
        b"[SystemParam]",
        b"Language = 1",
    ):
        assert preserved in rendered
    assert b",10-" not in rendered
    assert b"Cross = 1-54" not in rendered
    assert manager._ppsspp_native_readback_matches(rendered, 2) is True


def test_renderer_removes_duplicate_managed_rows(tmp_path):
    manager = _manager(tmp_path)
    source = FIXTURE.read_bytes().replace(
        b"Up = 1-19,20-19,10-19\n",
        b"Up = 1-19,20-19,10-19\nup = 10-999\n",
    )

    rendered = manager._ppsspp_render_native_p1_bytes(source, 0)

    assert rendered.count(b"Up = 20-19") == 1
    assert b"10-999" not in rendered
    assert manager._ppsspp_native_readback_matches(rendered, 0) is True


@pytest.mark.parametrize("tamper", ["plain_dict", "missing_binding", "wrong_roster"])
def test_compiler_requires_server_owned_automatic_native_slot_proof(
    tmp_path,
    monkeypatch,
    tamper,
):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)
    if tamper == "plain_dict":
        roster[0]["live_device"] = dict(roster[0]["live_device"])
    elif tamper == "missing_binding":
        roster[0]["binding_evidence"] = {}
    else:
        roster[0]["binding_evidence"]["roster_method"] = "pygame_index.v1"

    with pytest.raises(ValueError, match="controller_native_slot_roster"):
        _compile(manager, players, roster)


def test_compiler_rejects_preference_or_draft_drift(tmp_path, monkeypatch):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)
    preference = _preferences(players, roster)
    preference["players"][0]["mappings"]["a"] = 99

    with pytest.raises(ValueError, match="changed after automatic preference"):
        manager._setup_transaction_compile_ppsspp_lane(
            user_profile_id="operator",
            players=players,
            resolved_roster=roster,
            preference_document=preference,
        )

    with pytest.raises(ValueError, match="validated preference-v3"):
        manager._setup_transaction_compile_ppsspp_lane(
            user_profile_id="operator",
            players=players,
            resolved_roster=roster,
            preference_document={"schema": "legacy"},
        )


def test_runtime_rejects_wrong_build_or_alternate_executable(tmp_path):
    _target_path, _exe_bytes = _install(tmp_path)
    manager = _manager(tmp_path)
    with pytest.raises(ValueError, match="changed after v1.18.1"):
        manager._ppsspp_setup_resolve_runtime()

    manager.PPSSPP_CERTIFIED_EXE_SHA256 = hashlib.sha256(
        b"certified-ppsspp-gold-v1.18.1-test-executable"
    ).hexdigest()
    alternate = tmp_path / manager.PPSSPP_SETUP_ALTERNATE_EXE_RELATIVE
    alternate.write_bytes(b"alternate")
    with pytest.raises(ValueError, match="exactly the certified"):
        manager._ppsspp_setup_resolve_runtime()


def test_runtime_rejects_missing_duplicate_unsanctioned_and_reparse_targets(
    tmp_path,
    monkeypatch,
):
    target, exe_bytes = _install(tmp_path)
    manager = _manager(tmp_path)
    _certify_test_build(manager, exe_bytes)
    target.unlink()
    with pytest.raises(ValueError, match="exactly one certified"):
        manager._ppsspp_setup_resolve_runtime()

    target.write_bytes(FIXTURE.read_bytes())
    duplicate = tmp_path / "LaunchBox/Emulators/PPSSPP/controls.ini"
    duplicate.parent.mkdir(parents=True)
    duplicate.write_bytes(FIXTURE.read_bytes())
    monkeypatch.setattr(
        manager,
        "_live_candidate_hints",
        lambda _domain: (
            manager.PPSSPP_SETUP_TARGET_RELATIVE,
            Path("LaunchBox/Emulators/PPSSPP/controls.ini"),
        ),
    )
    with pytest.raises(ValueError, match="exactly one certified"):
        manager._ppsspp_setup_resolve_runtime()

    unsanctioned = _manager(tmp_path)
    unsanctioned.sanctioned_paths = [
        path
        for path in unsanctioned.sanctioned_paths
        if "ppsspp" not in str(path).casefold()
    ]
    _certify_test_build(unsanctioned, exe_bytes)
    with pytest.raises(ValueError, match="sanctioned"):
        unsanctioned._ppsspp_setup_resolve_runtime()

    safe_manager = _manager(tmp_path)
    _certify_test_build(safe_manager, exe_bytes)
    monkeypatch.setattr(
        safe_manager,
        "_live_candidate_hints",
        lambda _domain: (safe_manager.PPSSPP_SETUP_TARGET_RELATIVE,),
    )
    monkeypatch.setattr(
        manager_module,
        "_native_pair_reparse_path_warning",
        lambda *_args, **_kwargs: {"reason": "PPSSPP target crosses a reparse point."},
    )
    with pytest.raises(ValueError, match="reparse"):
        safe_manager._ppsspp_setup_resolve_runtime()


@pytest.mark.parametrize(
    "controls",
    [
        b"[General]\nFirstRun = False\n",
        FIXTURE.read_bytes() + b"\n[ControlMapping]\nCross = 20-96\n",
    ],
)
def test_runtime_rejects_missing_or_duplicate_controlmapping_section(
    tmp_path,
    controls,
):
    _target_path, exe_bytes = _install(tmp_path, controls=controls)
    manager = _manager(tmp_path)
    _certify_test_build(manager, exe_bytes)

    with pytest.raises(ValueError, match="exactly one"):
        manager._ppsspp_setup_resolve_runtime()


def test_snapshot_revalidates_exact_source_and_build(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    compiled = _compile(manager, players, roster)
    lane = compiled["lane"]
    original = target.read_bytes()

    assert manager.setup_transaction_snapshot_lane(lane) == {target: original}
    target.write_bytes(original + b"\n; drift")
    with pytest.raises(ValueError, match="changed after preview"):
        manager.setup_transaction_snapshot_lane(lane)


def test_apply_reproves_identity_writes_atomically_and_returns_sanitized_result(
    tmp_path,
    monkeypatch,
):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]
    before = target.read_bytes()

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "applied"
    assert result["players"] == [1]
    assert result["target_files"] == [PPSSPP_RELATIVE]
    assert target.read_bytes() != before
    assert manager._ppsspp_native_readback_matches(target.read_bytes(), 1)
    serialized = json.dumps(result, sort_keys=True)
    assert RAW_P1_ID not in serialized
    assert RAW_P2_ID not in serialized
    assert str(tmp_path) not in serialized


@pytest.mark.skipif(os.name != "nt", reason="requires the real Windows exclusive file gate")
def test_real_windows_exclusive_gate_applies_without_reopening_locked_executable(
    tmp_path,
    monkeypatch,
):
    manager, target, players, roster = _prepare(
        tmp_path,
        monkeypatch,
        real_launch_gate=True,
    )
    lane = _compile(manager, players, roster)["lane"]
    before = target.read_bytes()

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "applied"
    assert result["validation"]["status"] == "pass"
    assert target.read_bytes() != before
    assert manager._ppsspp_native_readback_matches(target.read_bytes(), 1)


@pytest.mark.skipif(os.name != "nt", reason="requires the real Windows exclusive file gate")
def test_real_windows_gate_rejects_build_drift_between_plan_and_lock(
    tmp_path,
    monkeypatch,
):
    manager, target, players, roster = _prepare(
        tmp_path,
        monkeypatch,
        real_launch_gate=True,
    )
    lane = _compile(manager, players, roster)["lane"]
    original_config = target.read_bytes()
    executable = tmp_path / manager.PPSSPP_SETUP_EXE_RELATIVE
    reproduce = manager._ppsspp_reproduce_apply_plan
    calls = 0

    def drift_after_unlocked_plan(*args, **kwargs):
        nonlocal calls
        result = reproduce(*args, **kwargs)
        calls += 1
        if calls == 1:
            executable.write_bytes(b"changed-between-unlocked-plan-and-exclusive-gate")
        return result

    monkeypatch.setattr(
        manager,
        "_ppsspp_reproduce_apply_plan",
        drift_after_unlocked_plan,
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "blocked"
    assert result["failure_code"] == "ppsspp_p1_source_drift"
    assert "executable changed" in result["reason"].casefold()
    assert target.read_bytes() == original_config


def test_apply_blocks_identity_source_and_proposal_drift_without_writing(
    tmp_path,
    monkeypatch,
):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]
    original = target.read_bytes()

    drifted = _roster(p1_slot=2, p2_slot=3)
    monkeypatch.setattr(
        manager,
        "resolve_automatic_live_device_roster",
        lambda **_kwargs: _automatic_result(drifted),
    )
    result = manager.setup_transaction_apply_lane(lane)
    assert result["failure_code"] == "ppsspp_p1_source_drift"
    assert target.read_bytes() == original

    monkeypatch.setattr(
        manager,
        "resolve_automatic_live_device_roster",
        lambda **_kwargs: _automatic_result(roster),
    )
    target.write_bytes(original + b"\n; source drift")
    result = manager.setup_transaction_apply_lane(lane)
    assert result["failure_code"] == "ppsspp_p1_source_drift"
    assert target.read_bytes() == original + b"\n; source drift"

    target.write_bytes(original)
    lane["adapter_entry"]["proposed_sha256_by_file"][PPSSPP_RELATIVE] = "0" * 64
    result = manager.setup_transaction_apply_lane(lane)
    assert result["failure_code"] == "ppsspp_p1_source_drift"
    assert target.read_bytes() == original


@pytest.mark.parametrize(
    ("running", "suffix"),
    [(True, "process_running"), (None, "process_state_unverified")],
)
def test_process_guard_blocks_compile_preflight_apply_and_restore_without_writes(
    tmp_path,
    monkeypatch,
    running,
    suffix,
):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]
    original = target.read_bytes()
    monkeypatch.setattr(manager, "_windows_process_state", lambda _images: {"running": running})

    with pytest.raises(ValueError, match="running|could not be verified"):
        _compile(manager, players, roster)
    preflight = manager.setup_transaction_preflight_apply([lane])
    assert preflight["failure_code"] == f"ppsspp_{suffix}"
    assert manager.setup_transaction_apply_lane(lane)["failure_code"] == f"ppsspp_{suffix}"
    assert target.read_bytes() == original

    target.write_bytes(b"changed but never restored")
    restore = manager.setup_transaction_restore_lane(
        {"domain_id": "ppsspp", "files": {target: original}}
    )
    assert restore["failure_code"] == f"ppsspp_{suffix}"
    assert target.read_bytes() == b"changed but never restored"


def test_unchanged_plan_proves_bytes_without_calling_writer(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch, p1_slot=1)
    target.write_bytes(manager._ppsspp_render_native_p1_bytes(target.read_bytes(), 1))
    lane = _compile(manager, players, roster)["lane"]
    assert lane["status"] == "unchanged"
    monkeypatch.setattr(
        manager,
        "_atomic_replace_and_verify",
        lambda *_args: pytest.fail("unchanged plan attempted a write"),
    )

    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "unchanged"
    assert result["target_files"] == [PPSSPP_RELATIVE]


def test_apply_fails_closed_on_exact_readback_mismatch(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]

    def corrupt_readback(path, payload):
        path.write_bytes(payload + b"\n; corrupt readback")

    monkeypatch.setattr(manager, "_atomic_replace_and_verify", corrupt_readback)
    result = manager.setup_transaction_apply_lane(lane)

    assert result["status"] == "failed"
    assert result["failure_code"] == "ppsspp_p1_apply_failed"


def test_restore_replays_exact_bytes_and_prior_absence(tmp_path, monkeypatch):
    manager, target, players, roster = _prepare(tmp_path, monkeypatch)
    lane = _compile(manager, players, roster)["lane"]
    snapshot = manager.setup_transaction_snapshot_lane(lane)
    original = target.read_bytes()
    target.write_bytes(b"changed")

    restored = manager.setup_transaction_restore_lane(
        {"domain_id": "ppsspp", "files": snapshot}
    )
    assert restored == {"verified": True, "errors": []}
    assert target.read_bytes() == original

    absent = manager.setup_transaction_restore_lane(
        {"domain_id": "ppsspp", "files": {target: None}}
    )
    assert absent == {"verified": True, "errors": []}
    assert not target.exists()


def test_dispatcher_registers_ppsspp_while_redream_and_yuzu_remain_pending(
    tmp_path,
    monkeypatch,
):
    manager, _target_path, players, roster = _prepare(tmp_path, monkeypatch)
    domains = [
        *GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"],
        *GOLDEN_REFERENCE_WIZARD_LANES_V1["single_player"],
    ]
    capabilities = []
    for domain in domains:
        installed = domain in {"redream", "yuzu", "ppsspp"}
        multiplayer = domain in GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"]
        required = [1, 2] if multiplayer else [1]
        capabilities.append(
            {
                "domain_id": domain,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": installed,
                "player_contract": "p1_p2" if multiplayer else "p1_only_inherent",
                "required_external_gamepad_players": required,
                "certified_external_gamepad_players": required,
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
        )

    result = manager.setup_transaction_compile_api_lanes(
        cabinet_id="cabinet-test",
        user_profile_id="operator",
        players=players,
        resolved_roster=roster,
        preference_document=_preferences(players, roster),
        capabilities=capabilities,
        inventory_version=GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
        roster_mode="automatic_runtime",
    )

    assert result["installed_domains"] == ["ppsspp"]
    assert result["pending_domains"] == []
    assert [lane["domain_id"] for lane in result["lanes"]] == ["ppsspp"]
    assert "redream" not in result["installed_domains"]
    assert "yuzu" not in result["installed_domains"]


def test_ppsspp_contract_is_a_certified_configure_all_lane():
    assert ConsoleWizardManager.SETUP_TRANSACTION_CERTIFIED_APPLY_CONTRACTS["ppsspp"] == (
        "ppsspp_controls_ini_xinput_p1.v1",
        "ppsspp_native_xinput_p1.v1",
    )
    assert AUTOMATIC_STRICT_CERTIFIED_DOMAINS == {
        "retroarch",
        "dolphin",
        "pcsx2",
        "cemu",
        "rpcs3",
        "duckstation",
        "ppsspp",
    }
    assert "redream" not in AUTOMATIC_STRICT_CERTIFIED_DOMAINS
    assert "yuzu" not in AUTOMATIC_STRICT_CERTIFIED_DOMAINS
