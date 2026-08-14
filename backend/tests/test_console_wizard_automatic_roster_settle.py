"""Focused stable-roster tests for the one-door Configure All transaction."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from backend.services import console_wizard_setup_transaction as transaction_module
from backend.services.console_wizard_setup_transaction import (
    ConsoleWizardSetupTransactionService,
    SetupTransactionError,
)


def _physical_id(seed: int) -> str:
    return f"controller-physical-v1:{seed:032x}"


def _ready_roster(p1_slot: int = 0, p2_slot: int = 1) -> dict[str, Any]:
    return {
        "status": "ready",
        "binding_mode": "controlled_presence",
        "physical_identity_joined": True,
        "players": [
            {
                "player": 1,
                "live_device": {
                    "device_id": f"session-pad-{p1_slot}",
                    "name": "8BitDo Ultimate",
                    "product": "8BitDo Ultimate",
                    "interface": "xinput",
                    "joystick_index": p1_slot,
                    "xinput": True,
                    "connected": True,
                    "source": "live_device_scan",
                    "identity_contract": "controller_identity.v1",
                    "physical_device_id": _physical_id(p1_slot + 1),
                },
            },
            {
                "player": 2,
                "live_device": {
                    "device_id": f"session-pad-{p2_slot}",
                    "name": "8BitDo Ultimate",
                    "product": "8BitDo Ultimate",
                    "interface": "xinput",
                    "joystick_index": p2_slot,
                    "xinput": True,
                    "connected": True,
                    "source": "live_device_scan",
                    "identity_contract": "controller_identity.v1",
                    "physical_device_id": _physical_id(p2_slot + 1),
                },
            },
        ],
        "blockers": [],
    }


def _slot_projection_roster(p1_slot: int = 0, p2_slot: int = 1) -> dict[str, Any]:
    """A ready roster that never proved physical P1/P2 ownership."""
    roster = _ready_roster(p1_slot, p2_slot)
    roster["binding_mode"] = "slot_projection"
    roster["physical_identity_joined"] = False
    for row in roster["players"]:
        row["live_device"].pop("identity_contract")
        row["live_device"].pop("physical_device_id")
    return roster


def _blocked(code: str) -> dict[str, Any]:
    return {
        "status": "blocked",
        "binding_mode": "slot_projection",
        "players": [],
        "blockers": [{"code": code, "reason": code}],
    }


class _RosterAdapter:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = responses
        self.calls = 0

    def resolve_automatic_live_device_roster(self, *, user_profile_id: str) -> dict[str, Any]:
        assert user_profile_id == "owner"
        self.calls += 1
        response = self.responses[min(self.calls - 1, len(self.responses) - 1)]
        if callable(response):
            response = response(self.calls)
        if isinstance(response, BaseException):
            raise response
        return copy.deepcopy(response)


def _service(tmp_path, responses: list[Any]) -> tuple[ConsoleWizardSetupTransactionService, _RosterAdapter]:
    adapter = _RosterAdapter(responses)
    return ConsoleWizardSetupTransactionService(tmp_path, adapter), adapter


def _install_clock(monkeypatch):
    clock = {"now": 0.0}
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(transaction_module, "_monotonic", lambda: clock["now"])
    monkeypatch.setattr(transaction_module.time, "sleep", sleep)
    return sleeps


def test_settle_retries_a_transient_scan_then_requires_two_matching_rosters(tmp_path, monkeypatch):
    service, adapter = _service(
        tmp_path,
        [_blocked("controllers_missing"), _ready_roster(), _ready_roster()],
    )
    sleeps = _install_clock(monkeypatch)

    roster, mode = service._resolve_settled_automatic_api_roster_result(
        "owner",
        deadline=60.0,
    )

    assert mode == "controlled_presence"
    assert [row["live_device"]["joystick_index"] for row in roster] == [0, 1]
    assert adapter.calls == 3
    assert sleeps == [0.5, 0.5]


def test_settle_restarts_when_the_roster_changes_before_a_matching_second_sample(tmp_path, monkeypatch):
    service, adapter = _service(
        tmp_path,
        [_ready_roster(0, 1), _ready_roster(1, 2), _ready_roster(1, 2)],
    )
    sleeps = _install_clock(monkeypatch)

    roster, mode = service._resolve_settled_automatic_api_roster_result(
        "owner",
        deadline=60.0,
    )

    assert mode == "controlled_presence"
    assert [row["live_device"]["joystick_index"] for row in roster] == [1, 2]
    assert adapter.calls == 3
    assert sleeps == [0.5, 0.5]


def test_settle_fails_immediately_for_an_identity_problem(tmp_path, monkeypatch):
    service, adapter = _service(tmp_path, [_blocked("controller_ownership_ambiguous")])
    sleeps = _install_clock(monkeypatch)

    with pytest.raises(SetupTransactionError) as failure:
        service._resolve_settled_automatic_api_roster_result("owner", deadline=60.0)

    assert failure.value.code == "controller_ownership_ambiguous"
    assert adapter.calls == 1
    assert sleeps == []


def test_settle_rejects_a_roster_that_is_only_slot_projection(tmp_path, monkeypatch):
    """Slot order is a boot-time lookup; it is never accepted as identity."""
    service, adapter = _service(tmp_path, [_slot_projection_roster()])
    sleeps = _install_clock(monkeypatch)

    with pytest.raises(SetupTransactionError) as failure:
        service._resolve_settled_automatic_api_roster_result("owner", deadline=60.0)

    assert failure.value.code == "controller_ownership_ambiguous"
    assert "Pair both controllers" in str(failure.value)
    assert adapter.calls == 1
    assert sleeps == []


def test_settle_has_a_fifteen_second_cap_for_flapping_ready_rosters(tmp_path, monkeypatch):
    service, adapter = _service(
        tmp_path,
        [
            lambda call: _ready_roster(0, 1)
            if call % 2
            else _ready_roster(1, 2)
        ],
    )
    sleeps = _install_clock(monkeypatch)

    with pytest.raises(SetupTransactionError) as failure:
        service._resolve_settled_automatic_api_roster_result("owner", deadline=60.0)

    assert failure.value.code == "controller_roster_still_settling"
    assert sum(sleeps) == pytest.approx(15.0)
    assert all(0 < delay <= 0.5 for delay in sleeps)
    assert adapter.calls == 31
