"""Focused durable pairing tests for the one-door Configure All transaction."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from backend.services import gamepad_preferences
from backend.services.console_wizard_domains import (
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    GOLDEN_REFERENCE_WIZARD_LANES_V1,
)
from backend.services.console_wizard_manager import ConsoleWizardManager
from backend.services.console_wizard_setup_transaction import (
    ConsoleWizardSetupTransactionService,
    SetupTransactionError,
)
import backend.services.console_wizard_manager as manager_module


def _physical(value: int) -> str:
    return f"controller-physical-v1:{value:032x}"


def _interface(value: int) -> str:
    return f"controller-interface-v1:{value:032x}"


def _write_pair_preferences(root: Path, pair: tuple[str, str]) -> bytes:
    document = gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id="cabinet-test",
        saved_at="2026-08-14T12:00:00+00:00",
        players=[
            {
                "player": player,
                "profile_id": "8bitdo_ultimate",
                "mappings": {"a": 0},
                "deadzone": 0.15,
                "calibration": {},
                "live_device": {
                    "device_id": f"pad-{player}",
                    "interface": "xinput",
                    "joystick_index": player - 1,
                    "xinput": True,
                    "name": "8BitDo Ultimate",
                    "physical_device_id": pair[player - 1],
                },
            }
            for player in (1, 2)
        ],
    )
    path = gamepad_preferences.global_preferences_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, sort_keys=True), encoding="utf-8")
    return path.read_bytes()


def _write_unclaimed_tendency_preferences(root: Path, user_profile_id: str) -> bytes:
    """Seed a LEGACY effective preference without any physical-pair claim.

    New documents can no longer be written without a physical identity, so
    this mimics a pre-identity document that read-side validation tolerates.
    """

    document = gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id="cabinet-test",
        saved_at="2026-08-14T12:01:00+00:00",
        players=[
            {
                "player": player,
                "profile_id": "8bitdo_ultimate",
                "mappings": {"a": 0},
                "deadzone": 0.15,
                "calibration": {},
                "live_device": {
                    "device_id": f"pad-{player}",
                    "interface": "xinput",
                    "joystick_index": player - 1,
                    "xinput": True,
                    "name": "8BitDo Ultimate",
                    "physical_device_id": _physical(90 + player),
                },
            }
            for player in (1, 2)
        ],
    )
    for row in document["players"]:
        row["device_binding"].pop("physical_device_id")
    document = gamepad_preferences.validate_gamepad_preferences_v3(document)
    path = gamepad_preferences.tendency_path(root, user_profile_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "profile_id": user_profile_id,
                "panels": {
                    gamepad_preferences.CONSOLE_WIZARD_PANEL: {
                        "gamepad_preferences": document,
                        "gamepad_preferences_source": "user_tendency",
                        "gamepad_preferences_updated_at": document["saved_at"],
                    }
                },
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return path.read_bytes()


def _automatic_scan(*, p1_proof: int = 1, p2_proof: int = 2, p1_expiry: int = 60, p2_expiry: int = 60) -> dict:
    digest = "a" * 64
    devices = [
        {
            "device_id": "pad-1",
            "presence_proof_player": p1_proof,
            "presence_proof_expires_in_seconds": p1_expiry,
            "identity_proven": True,
            "endpoint_awake": True,
            "presence_contract": ConsoleWizardManager.CONTROLLER_PRESENCE_CONTRACT,
            "presence_proof_method": ConsoleWizardManager.CONTROLLER_PRESENCE_PROOF_METHOD,
        },
        {
            "device_id": "pad-2",
            "presence_proof_player": p2_proof,
            "presence_proof_expires_in_seconds": p2_expiry,
            "identity_proven": True,
            "endpoint_awake": True,
            "presence_contract": ConsoleWizardManager.CONTROLLER_PRESENCE_CONTRACT,
            "presence_proof_method": ConsoleWizardManager.CONTROLLER_PRESENCE_PROOF_METHOD,
        },
    ]
    return {
        "devices": devices,
        "automatic_roster": {
            "status": "ready",
            "contract": ConsoleWizardManager.AUTOMATIC_ROSTER_CONTRACT,
            "method": ConsoleWizardManager.AUTOMATIC_ROSTER_METHOD,
            "authority_scope": "session_projection",
            "join_scope": "set_not_pairwise",
            "physical_identity_joined": False,
            "required_players": [1, 2],
            "players": [
                {"player": 1, "device_id": "pad-1", "interface": "xinput_native", "joystick_index": 0},
                {"player": 2, "device_id": "pad-2", "interface": "xinput_native", "joystick_index": 1},
            ],
            "_private": {
                "player_devices": {
                    1: {"device_id": "pad-1", "interface": "xinput_native", "joystick_index": 0, "xinput": True},
                    2: {"device_id": "pad-2", "interface": "xinput_native", "joystick_index": 1, "xinput": True},
                },
                "external_pnp_devices": [{"vid": "2dc8", "pid": "0001"}, {"vid": "2dc8", "pid": "0001"}],
            },
            "roster_digest": digest,
            "external_pnp_set_digest": digest,
            "native_slot_digest": digest,
            "chuck_slot_digest": digest,
            "source_policy_digest": digest,
            "topology_digest": digest,
        },
    }


def _controlled_resolution(pair: tuple[str, str]) -> dict:
    # The controlled order deliberately reverses native slots: P1/P2 comes
    # from the pair/wake proof, while the automatic roster still owns slots.
    return {
        "status": "ready",
        "binding_mode": "server_resolved_live",
        "players": [
            {
                "player": 1,
                "live_device": {
                    "device_id": "pad-2",
                    "joystick_index": 1,
                    "identity_contract": "controller_identity.v1",
                    "physical_device_id": pair[0],
                    "controller_interface_id": _interface(2),
                    "identity_quality": "stable",
                },
            },
            {
                "player": 2,
                "live_device": {
                    "device_id": "pad-1",
                    "joystick_index": 0,
                    "identity_contract": "controller_identity.v1",
                    "physical_device_id": pair[1],
                    "controller_interface_id": _interface(1),
                    "identity_quality": "stable",
                },
            },
        ],
        "blockers": [],
    }


def _manager(root: Path) -> ConsoleWizardManager:
    return ConsoleWizardManager(
        root,
        {"sanctioned_paths": ["config/mappings", "configs", "state"]},
    )


def test_controlled_presence_is_preferred_only_for_matching_saved_pair(tmp_path: Path, monkeypatch) -> None:
    matching_pair = (_physical(2), _physical(1))
    _write_pair_preferences(tmp_path, matching_pair)
    manager = _manager(tmp_path)
    monkeypatch.setattr(
        manager_module,
        "get_profile_details",
        lambda _profile: {
            "name": "8BitDo Ultimate",
            "manufacturer": "8BitDo",
            "usb_identifiers": [{"vid": "2dc8", "pid": "0001"}],
        },
    )
    monkeypatch.setattr(
        manager,
        "resolve_live_device_roster",
        lambda *_args, **_kwargs: _controlled_resolution(matching_pair),
    )

    result = manager.resolve_automatic_live_device_roster(
        user_profile_id="owner",
        scan_result=_automatic_scan(p1_proof=2, p2_proof=1),
    )

    assert result["binding_mode"] == "controlled_presence"
    assert result["authority_scope"] == "controlled_presence"
    assert result["physical_identity_joined"] is True
    assert [row["live_device"]["physical_device_id"] for row in result["players"]] == list(matching_pair)
    assert [row["live_device"]["joystick_index"] for row in result["players"]] == [1, 0]


def test_mismatched_or_expired_presence_uses_unclaimed_slot_projection(tmp_path: Path, monkeypatch) -> None:
    saved_pair = (_physical(9), _physical(10))
    _write_pair_preferences(tmp_path, saved_pair)
    # The effective tendency file is deliberately unclaimed, so the manager
    # must still discover the global durable pair before accepting a new proof.
    _write_unclaimed_tendency_preferences(tmp_path, "owner")
    manager = _manager(tmp_path)
    monkeypatch.setattr(
        manager_module,
        "get_profile_details",
        lambda _profile: {
            "name": "8BitDo Ultimate",
            "manufacturer": "8BitDo",
            "usb_identifiers": [{"vid": "2dc8", "pid": "0001"}],
        },
    )
    calls = []

    def controlled(*_args, **_kwargs):
        calls.append(True)
        return _controlled_resolution((_physical(2), _physical(1)))

    monkeypatch.setattr(manager, "resolve_live_device_roster", controlled)
    mismatch = manager.resolve_automatic_live_device_roster(
        user_profile_id="owner",
        scan_result=_automatic_scan(p1_proof=2, p2_proof=1),
    )
    assert mismatch["binding_mode"] == "slot_projection"
    assert mismatch["physical_identity_joined"] is False
    assert all("physical_device_id" not in row["live_device"] for row in mismatch["players"])
    assert calls == [True]

    expired = manager.resolve_automatic_live_device_roster(
        user_profile_id="owner",
        scan_result=_automatic_scan(p1_proof=2, p2_proof=1, p1_expiry=0),
    )
    assert expired["binding_mode"] == "slot_projection"
    assert expired["physical_identity_joined"] is False
    assert calls == [True]

    # Slot order is a boot-time lookup, never a persistable identity: a
    # projection draft without a physical P1/P2 proof can no longer be
    # compiled into a preference document at all.
    transaction = ConsoleWizardSetupTransactionService(tmp_path, object())
    with pytest.raises(SetupTransactionError) as projection_failure:
        transaction._build_api_preferences(
            cabinet_id="cabinet-test",
            user_profile_id="owner",
            roster_mode="slot_projection",
            saved_at="2026-08-14T12:05:00+00:00",
            players=[
                {
                    "player": player,
                    "profile_id": "8bitdo_ultimate",
                    "device_id": f"pad-{player}",
                    "mappings": {"a": 0},
                    "deadzone": 0.15,
                    "calibration": {},
                }
                for player in (1, 2)
            ],
            resolved_roster=expired["players"],
        )
    assert projection_failure.value.code == "controller_ownership_ambiguous"


class _PrimaryPairAdapter:
    """Minimal filesystem adapter for atomic physical-pair persistence tests."""

    def __init__(
        self,
        root: Path,
        *,
        pair: tuple[str, str],
        fail_apply: bool,
        roster_mode: str = "controlled_presence",
    ) -> None:
        self.root = root
        self.pair = pair
        self.fail_apply = fail_apply
        self.roster_mode = roster_mode

    @staticmethod
    def _domains() -> list[str]:
        return [
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"],
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["single_player"],
        ]

    def get_golden_reference_wizard_capabilities(self):
        multiplayer = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        return [
            {
                "domain_id": domain,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": domain == "retroarch",
                "player_contract": "p1_p2" if domain in multiplayer else "p1_only_inherent",
                "required_external_gamepad_players": [1, 2] if domain in multiplayer else [1],
                "certified_external_gamepad_players": [],
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
            for domain in self._domains()
        ]

    def resolve_automatic_live_device_roster(self, *, user_profile_id=None):
        assert user_profile_id == "owner"
        controlled = self.roster_mode == "controlled_presence"
        return {
            "status": "ready",
            "binding_mode": self.roster_mode,
            "authority_scope": "controlled_presence" if controlled else "session_projection",
            "physical_identity_joined": controlled,
            "players": [
                {
                    "player": player,
                    "live_device": {
                        "device_id": f"pad-{player}",
                        "identity_contract": (
                            "controller_identity.v1"
                            if controlled
                            else "controller_session_projection.v1"
                        ),
                        "interface": "xinput",
                        "joystick_index": player - 1,
                        "xinput": True,
                        "name": "8BitDo Ultimate",
                        "product": "8BitDo Ultimate",
                        "connected": True,
                        "source": "live_device_scan",
                        "controller_domain": "controller_wizard",
                        **(
                            {"physical_device_id": self.pair[player - 1]}
                            if controlled
                            else {}
                        ),
                    },
                    "binding_evidence": {"binding_digest": "b" * 64},
                }
                for player in (1, 2)
            ],
            "blockers": [],
        }

    def build_automatic_setup_players(self, *, resolved_roster, user_profile_id=None):
        assert user_profile_id == "owner"
        return [
            {
                "player": row["player"],
                "profile_id": "8bitdo_ultimate",
                "device_id": row["live_device"]["device_id"],
                "mappings": {"a": 0},
                "deadzone": 0.15,
                "calibration": {},
            }
            for row in resolved_roster
        ]

    def setup_transaction_compile_api_lanes(self, *, roster_mode=None, players, capabilities, **_kwargs):
        assert roster_mode == self.roster_mode
        assert [row["domain_id"] for row in capabilities if row["installed"]] == ["retroarch"]
        return {
            "status": "ready",
            "lanes": [
                {
                    "domain_id": "retroarch",
                    "status": "ready",
                    "players": [1, 2],
                    "requested_players": [1, 2],
                    "certified_players": [1, 2],
                    "planned_players": [1, 2],
                    "rollback_ready": True,
                    "adapter_entry": {
                        "target_file": "configs/retroarch.cfg",
                        "managed_files": ["configs/retroarch.cfg"],
                    },
                    "mapping": {"a": 0},
                }
            ],
            "source_digests": {"retroarch": hashlib.sha256(b"retroarch").hexdigest()},
        }

    def setup_transaction_snapshot_lane(self, lane):
        target = self.root / lane["adapter_entry"]["target_file"]
        return {target: target.read_bytes() if target.exists() else None}

    def setup_transaction_apply_lane(self, lane):
        target = self.root / lane["adapter_entry"]["target_file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"mutated")
        return {"status": "failed" if self.fail_apply else "applied"}

    def setup_transaction_restore_lane(self, payload):
        for path, content in payload["files"].items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        return {"verified": True}


def _primary_service(
    root: Path,
    *,
    pair: tuple[str, str],
    fail_apply: bool,
    roster_mode: str = "controlled_presence",
):
    identity = root / ".aa" / "device_id.txt"
    identity.parent.mkdir(parents=True, exist_ok=True)
    identity.write_text("f5b14b54-e3f0-4e74-8711-a03405342d0d\n", encoding="utf-8")
    target = root / "configs" / "retroarch.cfg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"before")
    return ConsoleWizardSetupTransactionService(
        root,
        _PrimaryPairAdapter(
            root,
            pair=pair,
            fail_apply=fail_apply,
            roster_mode=roster_mode,
        ),
    )


def test_primary_commits_controlled_pair_atomically_restores_old_pair_and_keeps_replay_locked(tmp_path: Path) -> None:
    old_pair = (_physical(21), _physical(22))
    new_pair = (_physical(31), _physical(32))
    success_root = tmp_path / "s"
    successful = _primary_service(success_root, pair=new_pair, fail_apply=False)
    result = successful.configure_all_api(
        user_profile_id="owner",
        idempotency_key="0cba1d7d-9790-4d1d-8de5-4cf5ce286659",
    )
    assert result["status"] == "ready"
    stored = json.loads(
        gamepad_preferences.global_preferences_path(success_root).read_text(encoding="utf-8")
    )
    assert [row["device_binding"]["physical_device_id"] for row in stored["players"]] == list(new_pair)

    # A recovery journal blocks even an otherwise valid idempotency replay.
    successful.journal_path.write_text("{}", encoding="utf-8")
    with pytest.raises(SetupTransactionError, match="Recovery required") as locked:
        successful.configure_all_api(
            user_profile_id="owner",
            idempotency_key="0cba1d7d-9790-4d1d-8de5-4cf5ce286659",
        )
    assert locked.value.code == "recovery_required"

    rollback_root = tmp_path / "r"
    original_bytes = _write_pair_preferences(rollback_root, old_pair)
    failing = _primary_service(rollback_root, pair=new_pair, fail_apply=True)
    rolled_back = failing.configure_all_api(
        user_profile_id="owner",
        idempotency_key="4b5c37ee-2d35-4d1d-a067-7ad6641e0e23",
    )
    assert rolled_back["status"] == "rolled_back"
    assert gamepad_preferences.global_preferences_path(rollback_root).read_bytes() == original_bytes
    assert not gamepad_preferences.tendency_path(rollback_root, "owner").exists()

    # A slot projection is never accepted as identity at the primary door:
    # Configure All refuses it with one instruction and leaves every persisted
    # preference document byte-for-byte intact (including verified_at times).
    projection_root = tmp_path / "p"
    projection_original = _write_pair_preferences(projection_root, old_pair)
    projection_tendency_original = _write_unclaimed_tendency_preferences(
        projection_root,
        "owner",
    )
    projected = _primary_service(
        projection_root,
        pair=new_pair,
        fail_apply=False,
        roster_mode="slot_projection",
    )
    with pytest.raises(SetupTransactionError) as projection_rejection:
        projected.configure_all_api(
            user_profile_id="owner",
            idempotency_key="31b863f5-0a7e-4e6d-b9fe-a71c8cb49c25",
        )
    assert projection_rejection.value.code == "controller_ownership_ambiguous"
    assert "Pair both controllers" in str(projection_rejection.value)
    assert gamepad_preferences.global_preferences_path(projection_root).read_bytes() == projection_original
    assert (
        gamepad_preferences.tendency_path(projection_root, "owner").read_bytes()
        == projection_tendency_original
    )
    assert (projection_root / "configs" / "retroarch.cfg").read_bytes() == b"before"
