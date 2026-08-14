import hashlib
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console, console_wizard
from backend.services import gamepad_preferences
from backend.services import console_wizard_setup_transaction as setup_transactions
from backend.services.console_wizard_domains import (
    GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
    GOLDEN_REFERENCE_WIZARD_LANES_V1,
)
from backend.services.console_wizard_setup_transaction import (
    APPLY_CONFIRMATION,
    ConsoleWizardSetupTransactionService,
    SetupTransactionError,
)
from backend.services.console_wizard_manager import ConsoleWizardManager


class _LifecycleManager:
    def __init__(self) -> None:
        self.writes = 0

    def preview_fingerprint(self, *, context, results):
        return f"fresh:{context}"

    def generate_configs(self, _emulators=None, *, dry_run, **_kwargs):
        if not dry_run:
            self.writes += 1
        return [{"emulator": "yuzu", "status": "preview" if dry_run else "written"}]

    def sync_from_chuck(self, _emulators=None, *, dry_run, **_kwargs):
        if not dry_run:
            self.writes += 1
        return {"results": [{"emulator": "yuzu", "status": "preview" if dry_run else "written"}]}

    def restore_emulator(self, emulator, *, dry_run):
        if not dry_run:
            self.writes += 1
        return {"emulator": emulator, "status": "preview" if dry_run else "restored", "restored": not dry_run}

    def restore_all(self, *, dry_run):
        if not dry_run:
            self.writes += 1
        return [{"emulator": "yuzu", "status": "preview" if dry_run else "restored", "restored": not dry_run}]


def _wizard_client(tmp_path: Path, monkeypatch) -> tuple[TestClient, _LifecycleManager]:
    manager = _LifecycleManager()
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["config/mappings"]}
    app.include_router(console_wizard.router, prefix="/api")
    monkeypatch.setattr(console_wizard, "_manager", lambda _request: manager)
    return TestClient(app), manager


def _console_client(monkeypatch) -> tuple[TestClient, _LifecycleManager]:
    manager = _LifecycleManager()
    app = FastAPI()
    app.include_router(console.router, prefix="/api/local/console")
    monkeypatch.setattr(console, "_console_wizard_manager", lambda _request: manager)
    return TestClient(app), manager


STATE = {"x-scope": "state", "x-panel": "console-wizard", "x-turn-mode": "chat"}
CONFIG = {"x-scope": "config", "x-panel": "console-wizard", "x-turn-mode": "chat"}


def _automatic_manager_scan_result(*, external_pid: str = "3106") -> dict:
    players = []
    private_players = {}
    for player, slot in ((1, 2), (2, 3)):
        device_id = f"controller-interface-v1:{player:032x}"
        players.append(
            {
                "player": player,
                "device_id": device_id,
                "physical_device_id": f"controller-physical-v1:{player:032x}",
                "controller_interface_id": device_id,
                "interface": "xinput_native",
                "joystick_index": slot,
            }
        )
        private_players[player] = {
            "device_id": device_id,
            "interface": "xinput_native",
            "joystick_index": slot,
            "xinput": True,
        }
    digest = "a" * 64
    return {
        "devices": [],
        "automatic_roster": {
            "contract": "controller_native_slot_roster.v1",
            "method": "stable_bracketed_xinput.v1",
            "status": "ready",
            "authority_scope": "session_projection",
            "join_scope": "set_not_pairwise",
            "physical_identity_joined": False,
            "required_players": [1, 2],
            "players": players,
            "roster_digest": digest,
            "external_pnp_set_digest": digest,
            "native_slot_digest": digest,
            "chuck_slot_digest": digest,
            "source_policy_digest": digest,
            "topology_digest": digest,
            "_private": {
                "player_devices": private_players,
                "external_pnp_devices": [
                    {"vid": "2dc8", "pid": external_pid},
                    {"vid": "2dc8", "pid": external_pid},
                ],
            },
        },
    }


def test_manager_automatic_roster_builds_session_only_factory_drafts(tmp_path: Path) -> None:
    manager = ConsoleWizardManager.__new__(ConsoleWizardManager)

    result = manager.resolve_automatic_live_device_roster(
        scan_result=_automatic_manager_scan_result(),
    )

    assert result["status"] == "ready"
    assert result["binding_mode"] == "slot_projection"
    assert result["physical_identity_joined"] is False
    assert [row["live_device"]["joystick_index"] for row in result["players"]] == [2, 3]
    assert all(row["live_device"]["interface"] == "xinput" for row in result["players"])
    assert all(
        row["binding_evidence"]["binding_contract"]
        == "controller_runtime_slot_binding.v1"
        for row in result["players"]
    )

    drafts = manager.build_automatic_setup_players(result["players"])
    assert [row["player"] for row in drafts] == [1, 2]
    assert all(row["profile_id"] == "8bitdo_ultimate" for row in drafts)
    assert all(row["deadzone"] == 0.15 for row in drafts)
    assert drafts[0]["mappings"] == drafts[1]["mappings"]
    assert set(drafts[0]["mappings"]) == {
        "up", "down", "left", "right", "b", "a", "y", "x",
        "l", "r", "zl", "zr", "select", "start", "l3", "r3",
    }


def test_manager_automatic_roster_places_leftover_xbox_spoof_pair_without_name_match(
    tmp_path: Path,
) -> None:
    manager = ConsoleWizardManager.__new__(ConsoleWizardManager)

    result = manager.resolve_automatic_live_device_roster(
        scan_result=_automatic_manager_scan_result(external_pid="028e"),
    )

    assert result["status"] == "ready"
    assert result["binding_mode"] == "slot_projection"
    assert [row["live_device"]["joystick_index"] for row in result["players"]] == [2, 3]


@pytest.mark.parametrize(
    "scanner_code,count,public_code",
    (
        ("external_endpoint_count_mismatch", 0, "controllers_missing"),
        ("native_xinput_slot_count_mismatch", 1, "one_controller_found"),
        ("native_xinput_slot_count_mismatch", 3, "external_controller_count_ambiguous"),
        ("controller_topology_changed", None, "cabinet_topology_unverified"),
    ),
)
def test_manager_automatic_roster_translates_scan_counts_to_plain_status(
    scanner_code: str,
    count: int | None,
    public_code: str,
) -> None:
    manager = ConsoleWizardManager.__new__(ConsoleWizardManager)
    automatic_roster = {"status": "blocked", "code": scanner_code}
    if count is not None:
        automatic_roster["observed_external_controller_count"] = count

    result = manager.resolve_automatic_live_device_roster(
        scan_result={"devices": [], "automatic_roster": automatic_roster},
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == [{"code": public_code}]


def test_manager_windows_process_state_uses_exact_tasklist_image_names(monkeypatch) -> None:
    completed = type(
        "Completed",
        (),
        {
            "returncode": 0,
            "stdout": '"Dolphin.exe","321","Console","1","10,000 K"\n',
        },
    )()
    monkeypatch.setattr(
        "backend.services.console_wizard_manager.subprocess.run",
        lambda *_args, **_kwargs: completed,
    )

    assert ConsoleWizardManager._windows_process_state(("dolphin.exe",)) == {
        "running": True
    }
    assert ConsoleWizardManager._windows_process_state(("retroarch.exe",)) == {
        "running": False
    }


def test_manager_windows_process_state_fails_closed_when_tasklist_is_unavailable(
    monkeypatch,
) -> None:
    def unavailable(*_args, **_kwargs):
        raise OSError("tasklist unavailable")

    monkeypatch.setattr(
        "backend.services.console_wizard_manager.subprocess.run",
        unavailable,
    )

    assert ConsoleWizardManager._windows_process_state(("retroarch.exe",)) == {
        "running": None
    }


@pytest.mark.parametrize(
    "domain_id,running,expected_code",
    (
        ("retroarch", True, "retroarch_process_running"),
        ("retroarch", None, "retroarch_process_state_unverified"),
        ("dolphin", True, "dolphin_process_running"),
        ("dolphin", None, "dolphin_process_state_unverified"),
        ("pcsx2", True, "pcsx2_process_running"),
        ("pcsx2", None, "pcsx2_process_state_unverified"),
        ("cemu", True, "cemu_process_running"),
        ("cemu", None, "cemu_process_state_unverified"),
        ("rpcs3", True, "rpcs3_process_running"),
        ("rpcs3", None, "rpcs3_process_state_unverified"),
        ("duckstation", True, "duckstation_process_running"),
        ("duckstation", None, "duckstation_process_state_unverified"),
    ),
)
def test_manager_setup_apply_preflight_blocks_running_or_unverified_processes(
    tmp_path: Path,
    monkeypatch,
    domain_id: str,
    running: bool | None,
    expected_code: str,
) -> None:
    manager = ConsoleWizardManager.__new__(ConsoleWizardManager)
    manager.drive_root = tmp_path
    manager._windows_process_state = lambda _image_names: {"running": running}
    manager._rpcs3_process_state = lambda: {"running": running}
    manager._duckstation_process_state = lambda: {"running": running}
    monkeypatch.setattr(
        "backend.services.console_wizard_manager.discover_cemu_controller_environment",
        lambda _drive_root: {"cemu_process": {"running": running}},
    )
    adapter_entry = {
        "adapter": (
            manager.RPCS3_SETUP_ADAPTER if domain_id == "rpcs3" else "test"
        )
    }

    result = manager.setup_transaction_preflight_apply(
        [{"domain_id": domain_id, "adapter_entry": adapter_entry}]
    )

    assert result["status"] == "blocked"
    assert result["failure_code"] == expected_code


def test_manager_setup_apply_lane_rechecks_process_before_writer() -> None:
    manager = ConsoleWizardManager.__new__(ConsoleWizardManager)
    calls = []

    def blocked(domain_id, operation):
        calls.append((domain_id, operation))
        return {
            "status": "blocked",
            "failure_code": "dolphin_process_running",
            "reason": "Dolphin is running.",
        }

    manager._setup_transaction_process_preflight = blocked
    result = manager.setup_transaction_apply_lane(
        {
            "domain_id": "dolphin",
            "adapter_entry": {
                "emulator": "dolphin",
                "status": "ready",
            },
            "mapping": {},
        }
    )

    assert calls == [("dolphin", "apply")]
    assert result["failure_code"] == "dolphin_process_running"


def test_manager_compile_dispatcher_preserves_unverified_process_blocker() -> None:
    manager = ConsoleWizardManager.__new__(ConsoleWizardManager)

    def unverified(**_kwargs):
        raise ValueError("RPCS3 process state could not be verified.")

    manager._setup_transaction_compile_rpcs3_lane = unverified
    result = manager.setup_transaction_compile_api_lanes(
        cabinet_id="cabinet",
        user_profile_id="operator",
        players=[],
        resolved_roster=[],
        preference_document={},
        capabilities=[{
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
        }],
        inventory_version="golden_reference_wizard_lanes.v1",
        target_domain="rpcs3",
    )

    assert result["status"] == "native_certification_pending"
    assert result["blockers"] == [{
        "code": "rpcs3_process_state_unverified",
        "reason": "RPCS3 process state could not be verified.",
    }]


def test_generate_configs_rejects_missing_stale_and_voice_confirmation(tmp_path: Path, monkeypatch) -> None:
    client, manager = _wizard_client(tmp_path, monkeypatch)
    preview = client.post(
        "/api/local/console_wizard/generate-configs",
        headers=STATE,
        json={"dry_run": True},
    )
    assert preview.status_code == 200
    assert preview.json()["preview_fingerprint"] == "fresh:configs"

    missing = client.post(
        "/api/local/console_wizard/generate-configs",
        headers=CONFIG,
        json={"dry_run": False},
    )
    stale = client.post(
        "/api/local/console_wizard/generate-configs",
        headers=CONFIG,
        json={"dry_run": False, "confirmed": True, "preview_fingerprint": "stale"},
    )
    voice = client.post(
        "/api/local/console_wizard/generate-configs",
        headers={**CONFIG, "x-turn-mode": "voice"},
        json={"dry_run": False, "confirmed": True, "preview_fingerprint": "fresh:configs"},
    )
    assert missing.status_code == 409
    assert stale.status_code == 409
    assert voice.status_code == 403
    assert manager.writes == 0

    applied = client.post(
        "/api/local/console_wizard/generate-configs",
        headers=CONFIG,
        json={"dry_run": False, "confirmed": True, "preview_fingerprint": "fresh:configs"},
    )
    assert applied.status_code == 200
    assert manager.writes == 1


def test_restore_requires_backend_preview_before_confirmed_write(tmp_path: Path, monkeypatch) -> None:
    client, manager = _wizard_client(tmp_path, monkeypatch)
    preview = client.post(
        "/api/local/console_wizard/restore/yuzu",
        headers=STATE,
        json={"dry_run": True},
    )
    fingerprint = preview.json()["preview_fingerprint"]

    stale = client.post(
        "/api/local/console_wizard/restore/yuzu",
        headers=CONFIG,
        json={"dry_run": False, "confirmed": True, "preview_fingerprint": "stale"},
    )
    assert stale.status_code == 409
    assert manager.writes == 0

    restored = client.post(
        "/api/local/console_wizard/restore/yuzu",
        headers=CONFIG,
        json={"dry_run": False, "confirmed": True, "preview_fingerprint": fingerprint},
    )
    assert restored.status_code == 200
    assert manager.writes == 1


def test_execution_card_apply_fails_loudly_on_stale_or_voice_request(monkeypatch) -> None:
    client, manager = _console_client(monkeypatch)
    payload = {
        "context": "configs",
        "emulator_ids": None,
        "preview_fingerprint": "stale",
        "confirmed": True,
    }
    stale = client.post("/api/local/console/apply-config", headers=CONFIG, json=payload)
    assert stale.status_code == 409
    assert manager.writes == 0

    voice = client.post(
        "/api/local/console/apply-config",
        headers={**CONFIG, "x-turn-mode": "voice"},
        json={**payload, "preview_fingerprint": "fresh:configs"},
    )
    assert voice.status_code == 403
    assert manager.writes == 0

    applied = client.post(
        "/api/local/console/apply-config",
        headers=CONFIG,
        json={**payload, "preview_fingerprint": "fresh:configs"},
    )
    assert applied.status_code == 200
    assert applied.json()["status"] == "applied"
    assert manager.writes == 1


class _RetroArchRuntimeManager:
    def __init__(self) -> None:
        self.writes = 0

    def preview_retroarch_runtime_config(self, mapping, *, device):
        assert mapping["input_player1_a_btn"] == "0"
        assert device["joystick_index"] == 0
        return {
            "status": "preview_ready",
            "preview_fingerprint": "runtime:fresh",
            "target_file": "LaunchBox/Emulators/RetroArch/RetroArch-Controller/retroarch.cfg",
            "runtime_target": "LaunchBox/Emulators/RetroArch/RetroArch-Controller/retroarch.cfg",
            "runtime_alignment_status": "aligned",
            "runtime_repairs": [],
        }

    def apply_retroarch_runtime_config(self, mapping, *, device, preview_fingerprint, operator_id):
        assert preview_fingerprint == "runtime:fresh"
        self.writes += 1
        return {
            "status": "applied",
            "target_file": "LaunchBox/Emulators/RetroArch/RetroArch-Controller/retroarch.cfg",
            "message": "LaunchBox RetroArch runtime config verified.",
        }


def _retroarch_client(monkeypatch) -> tuple[TestClient, _RetroArchRuntimeManager]:
    manager = _RetroArchRuntimeManager()
    app = FastAPI()
    app.include_router(console.router, prefix="/api/local/console")
    monkeypatch.setattr(console, "_console_wizard_manager", lambda _request: manager)
    monkeypatch.setattr(
        console,
        "_generate_retroarch_request",
        lambda _request: (
            'input_player1_a_btn = "0"\n',
            {"input_player1_a_btn": "0"},
            {"profile_id": "xbox"},
        ),
    )
    console._retroarch_previews.clear()
    return TestClient(app), manager


def _retroarch_payload(**overrides):
    payload = {
        "profile_id": "xbox",
        "user_profile_id": "bobby",
        "player": 1,
        "joystick_index": 0,
        "interface": "xinput",
    }
    payload.update(overrides)
    return payload


def test_retroarch_guided_apply_requires_matching_preview_and_rejects_voice(monkeypatch) -> None:
    client, manager = _retroarch_client(monkeypatch)
    preview = client.post(
        "/api/local/console/retroarch/config/preview",
        headers=CONFIG,
        json=_retroarch_payload(),
    )
    assert preview.status_code == 200
    assert preview.json()["runtime_target"].endswith("RetroArch-Controller/retroarch.cfg")
    preview_id = preview.json()["preview_id"]

    missing_confirmation = client.post(
        "/api/local/console/retroarch/config/apply",
        headers=CONFIG,
        json=_retroarch_payload(preview_id=preview_id),
    )
    voice = client.post(
        "/api/local/console/retroarch/config/apply",
        headers={**CONFIG, "x-turn-mode": "voice"},
        json=_retroarch_payload(preview_id=preview_id, confirmed=True),
    )
    mismatch = client.post(
        "/api/local/console/retroarch/config/apply",
        headers=CONFIG,
        json=_retroarch_payload(preview_id=preview_id, confirmed=True, joystick_index=1),
    )
    assert missing_confirmation.status_code == 409
    assert voice.status_code == 403
    assert mismatch.status_code == 409
    assert manager.writes == 0

    applied = client.post(
        "/api/local/console/retroarch/config/apply",
        headers=CONFIG,
        json=_retroarch_payload(preview_id=preview_id, confirmed=True),
    )
    assert applied.status_code == 200
    assert applied.json()["status"] == "applied"
    assert manager.writes == 1


def test_retroarch_guided_preview_expires_before_any_write(monkeypatch) -> None:
    client, manager = _retroarch_client(monkeypatch)
    preview = client.post(
        "/api/local/console/retroarch/config/preview",
        headers=CONFIG,
        json=_retroarch_payload(),
    ).json()
    console._retroarch_previews[preview["preview_id"]]["expires_at"] = 0

    expired = client.post(
        "/api/local/console/retroarch/config/apply",
        headers=CONFIG,
        json=_retroarch_payload(preview_id=preview["preview_id"], confirmed=True),
    )
    assert expired.status_code == 409
    assert "expired" in expired.json()["detail"].lower()
    assert manager.writes == 0


class _SetupTransactionService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.failures: dict[str, tuple[str, str]] = {}
        self.preview = {
            "status": "preview_ready",
            "preview_id": "a" * 32,
            "preview_digest": "b" * 64,
            "inventory_version": "golden_reference_wizard_lanes.v1",
            "players": [{"player": 1, "profile_id": "8bitdo_ultimate"}],
            "lanes": [],
            "confirmation_text": "Review the locked Controller Wizard setup.",
        }
        self.receipt = {
            "schema": "console_wizard_setup_receipt.v1",
            "receipt_id": "c" * 32,
            "preview_digest": "b" * 64,
            "status": "completed",
            "lanes": [],
            "undo": {"eligible": True, "latest_receipt_only": True},
            "recovery_required": False,
        }
        self.configure_all_result = {
            "schema": "console_wizard_configure_all_result.v1",
            "status": "ready",
            "reason_code": "configured",
            "installed_domains": ["retroarch", "dolphin"],
            "configured_domains": ["retroarch", "dolphin"],
            "unchanged_domains": [],
            "recovery_required": False,
        }

    def _record(self, name: str, values: dict):
        self.calls.append((name, values))
        failure = self.failures.get(name)
        if failure:
            raise console_wizard.SetupTransactionError(*failure)

    def preview_api(self, **kwargs):
        self._record("preview", kwargs)
        return self.preview

    def configure_all_api(self, **kwargs):
        self._record("configure_all", kwargs)
        return self.configure_all_result

    def apply_api(self, **kwargs):
        self._record("apply", kwargs)
        return self.receipt

    def undo(self, **kwargs):
        self._record("revert", kwargs)
        return {**self.receipt, "status": "rolled_back"}

    def status(self):
        self._record("status", {})
        return {"status": "ready", "recovery_required": False}

    def recover(self):
        self._record("recover", {})
        return {"status": "nothing_changed", "recovery_required": False}


def _setup_client(tmp_path: Path, monkeypatch) -> tuple[TestClient, _SetupTransactionService]:
    service = _SetupTransactionService()
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["config/mappings", "state"]}
    app.state.writes_allowed = True
    app.include_router(console_wizard.router, prefix="/api")
    monkeypatch.setattr(console_wizard, "_manager", lambda _request: object())
    monkeypatch.setattr(
        console_wizard,
        "ConsoleWizardSetupTransactionService",
        lambda _drive_root, _adapter: service,
    )
    return TestClient(app), service


def _setup_player(**overrides):
    value = {
        "player": 1,
        "profile_id": "8bitdo_ultimate",
        "device_id": "live-device-p1",
        "mappings": {"a": "south"},
        "deadzone": 0.15,
        "calibration": {"left_stick": {"center_x": 0.0}},
    }
    value.update(overrides)
    return value


def _setup_apply_payload(**overrides):
    value = {
        "preview_id": "a" * 32,
        "preview_digest": "b" * 64,
        "idempotency_key": "d9428888-122b-11e1-b85c-61cd3cbb3210",
        "confirmation": "APPLY CONSOLE CONTROLLER SETUP",
    }
    value.update(overrides)
    return value


def _setup_configure_all_payload(**overrides):
    value = {
        "user_profile_id": "bobby",
        "idempotency_key": "d9428888-122b-11e1-b85c-61cd3cbb3210",
    }
    value.update(overrides)
    return value


def test_setup_routes_delegate_exact_public_contracts(tmp_path: Path, monkeypatch) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)

    preview = client.post(
        "/api/local/console_wizard/setup/preview",
        headers=STATE,
        json={"user_profile_id": "bobby", "players": [_setup_player()]},
    )
    applied = client.post(
        "/api/local/console_wizard/setup/apply",
        headers=CONFIG,
        json=_setup_apply_payload(),
    )
    reverted = client.post(
        "/api/local/console_wizard/setup/revert",
        headers=CONFIG,
        json={"receipt_id": "c" * 32},
    )
    status = client.get("/api/local/console_wizard/setup/status", headers=STATE)
    recovered = client.post(
        "/api/local/console_wizard/setup/recover",
        headers=CONFIG,
    )

    assert preview.status_code == applied.status_code == reverted.status_code == 200
    assert status.status_code == recovered.status_code == 200
    assert preview.json() == service.preview
    assert applied.json() == service.receipt
    assert reverted.json()["status"] == "rolled_back"
    assert status.json() == {"status": "ready", "recovery_required": False}
    assert recovered.json() == {"status": "nothing_changed", "recovery_required": False}
    assert service.calls == [
        (
            "preview",
            {
                "user_profile_id": "bobby",
                "players": [_setup_player()],
            },
        ),
        ("apply", _setup_apply_payload()),
        ("revert", {"receipt_id": "c" * 32}),
        ("status", {}),
        ("recover", {}),
    ]
    response_text = " ".join(
        response.text for response in (preview, applied, reverted, status, recovered)
    ).lower()
    for private_term in ("device_fingerprint", "adapter_entry", "snapshot", str(tmp_path).lower()):
        assert private_term not in response_text


def test_setup_configure_all_delegates_only_profile_and_idempotency_in_threadpool(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    threadpool_calls = []

    async def run_in_test_threadpool(function, *args, **kwargs):
        threadpool_calls.append((function, args, kwargs))
        return function(*args, **kwargs)

    monkeypatch.setattr(console_wizard, "run_in_threadpool", run_in_test_threadpool)
    payload = _setup_configure_all_payload()

    response = client.post(
        "/api/local/console_wizard/setup/configure-all",
        headers=CONFIG,
        json=payload,
    )

    assert response.status_code == 200
    assert response.json() == service.configure_all_result
    assert service.calls == [("configure_all", payload)]
    assert threadpool_calls == [(service.configure_all_api, (), payload)]


@pytest.mark.parametrize(
    "payload",
    (
        {**_setup_configure_all_payload(), "players": [_setup_player()]},
        {**_setup_configure_all_payload(), "device_id": "caller-selected"},
        {**_setup_configure_all_payload(), "confirmation": "caller-confirmed"},
        _setup_configure_all_payload(user_profile_id=123),
        _setup_configure_all_payload(idempotency_key=123),
    ),
)
def test_setup_configure_all_rejects_extra_fields_and_non_string_values(
    tmp_path: Path,
    monkeypatch,
    payload: dict,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)

    response = client.post(
        "/api/local/console_wizard/setup/configure-all",
        headers=CONFIG,
        json=payload,
    )

    assert response.status_code == 422
    assert service.calls == []


@pytest.mark.parametrize("mode_header", ("x-turn-mode", "x-wiz-mode", "x-wiz-turn-mode", "x-mode"))
def test_setup_configure_all_rejects_every_voice_alias(
    tmp_path: Path,
    monkeypatch,
    mode_header: str,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)

    response = client.post(
        "/api/local/console_wizard/setup/configure-all",
        headers={**CONFIG, mode_header: "voice"},
        json=_setup_configure_all_payload(),
    )

    assert response.status_code == 403
    assert service.calls == []


def test_setup_configure_all_rejects_diagnostic_and_disabled_writes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    path = "/api/local/console_wizard/setup/configure-all"
    payload = _setup_configure_all_payload()

    diagnostic = client.post(
        path,
        headers={**CONFIG, "x-diagnostic-mode": "true"},
        json=payload,
    )
    client.app.state.writes_allowed = False
    write_blocked = client.post(path, headers=CONFIG, json=payload)

    assert diagnostic.status_code == 403
    assert write_blocked.status_code == 503
    assert service.calls == []


@pytest.mark.parametrize(
    "code,reason_code,system_name,recovery_required",
    (
        ("controllers_missing", "controllers_missing", None, False),
        ("device_scan_failed", "controllers_missing", None, False),
        ("native_xinput_slot_count_mismatch", "controllers_missing", None, False),
        ("one_controller_found", "one_controller_found", None, False),
        ("golden_pair_unrecognized", "golden_pair_unrecognized", None, False),
        (
            "chuck_native_slot_authority_conflict",
            "controller_ownership_ambiguous",
            None,
            False,
        ),
        ("controller_topology_changed", "controller_ownership_ambiguous", None, False),
        ("live_binding_changed", "controller_ownership_ambiguous", None, False),
        ("native_certification_pending", "game_system_setup_pending", None, False),
        ("compiler_changed", "game_system_setup_pending", None, False),
        ("inventory_changed", "game_system_setup_pending", None, False),
        ("lane_not_ready", "game_system_setup_pending", None, False),
        ("source_drift", "game_system_setup_pending", None, False),
        ("target_drift", "game_system_setup_pending", None, False),
        ("no_installed_targets", "no_installed_targets", None, False),
        ("rpcs3_process_running", "emulator_running", "RPCS3", False),
        ("transaction_busy", "setup_in_progress", None, False),
        ("setup_timed_out", "setup_timed_out", None, False),
        ("recovery_required", "recovery_required", None, True),
        ("unexpected_private_failure", "setup_needs_attention", None, False),
    ),
)
def test_setup_configure_all_returns_plain_http_200_for_operational_failures(
    tmp_path: Path,
    monkeypatch,
    code: str,
    reason_code: str,
    system_name: str | None,
    recovery_required: bool,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    private_message = rf"PRIVATE device details at {tmp_path}\controller-secret.json"
    service.failures["configure_all"] = (code, private_message)

    response = client.post(
        "/api/local/console_wizard/setup/configure-all",
        headers=CONFIG,
        json=_setup_configure_all_payload(),
    )

    assert response.status_code == 200
    expected = {
        "schema": "console_wizard_configure_all_result.v1",
        "status": "recovery_required" if recovery_required else "needs_attention",
        "reason_code": reason_code,
        "installed_domains": [],
        "configured_domains": [],
        "unchanged_domains": [],
        "recovery_required": recovery_required,
    }
    if system_name is not None:
        expected["system_name"] = system_name
    assert response.json() == expected
    assert private_message not in response.text
    if code != reason_code:
        assert code not in response.text
    assert "message" not in response.json()


def test_setup_preview_route_allows_only_the_rpcs3_target_without_changing_apply(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)

    targeted = client.post(
        "/api/local/console_wizard/setup/preview",
        headers=STATE,
        json={
            "user_profile_id": "bobby",
            "players": [_setup_player()],
            "target_domain": "rpcs3",
        },
    )
    rejected = client.post(
        "/api/local/console_wizard/setup/preview",
        headers=STATE,
        json={
            "user_profile_id": "bobby",
            "players": [_setup_player()],
            "target_domain": "redream",
        },
    )

    assert targeted.status_code == 200
    assert rejected.status_code == 422
    assert service.calls == [
        (
            "preview",
            {
                "user_profile_id": "bobby",
                "players": [_setup_player()],
                "target_domain": "rpcs3",
            },
        )
    ]


def test_presence_capture_reset_requires_exact_config_confirmation_and_rejects_voice(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client, _service = _setup_client(tmp_path, monkeypatch)
    calls = []

    def reset():
        calls.append("reset")
        return {
            "contract": "controller_hotplug_presence.v1",
            "status": "reset",
            "cleared_active_capture": True,
            "cleared_proof_count": 2,
            "identity_proven_count": 0,
            "proofs": [],
            "active_capture": None,
        }

    monkeypatch.setattr(console_wizard, "reset_controller_presence_capture", reset)
    path = "/api/local/console_wizard/devices/presence-capture/reset"
    payload = {"confirmation": "RESET CONTROLLER IDENTITY CAPTURE"}

    wrong = client.post(path, headers=CONFIG, json={"confirmation": "reset"})
    voice = client.post(path, headers={**CONFIG, "x-turn-mode": "voice"}, json=payload)
    accepted = client.post(path, headers=CONFIG, json=payload)

    assert wrong.status_code == 422
    assert voice.status_code == 403
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "reset"
    assert accepted.json()["proofs"] == []
    assert calls == ["reset"]


@pytest.mark.parametrize(
    "forbidden_field",
    (
        "cabinet_id",
        "joystick_index",
        "interface",
        "guid",
        "emulators",
        "target_path",
        "controller_domain",
        "certified_players",
    ),
)
def test_setup_preview_rejects_forbidden_player_fields_without_service_call(
    tmp_path: Path,
    monkeypatch,
    forbidden_field: str,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    response = client.post(
        "/api/local/console_wizard/setup/preview",
        headers=STATE,
        json={
            "user_profile_id": "bobby",
            "players": [_setup_player(**{forbidden_field: "caller-owned"})],
        },
    )

    assert response.status_code == 422
    assert service.calls == []


@pytest.mark.parametrize(
    "forbidden_field",
    ("cabinet_id", "emulators", "target_path", "lanes", "source_digests", "mappings"),
)
def test_setup_preview_rejects_forbidden_top_level_fields_without_service_call(
    tmp_path: Path,
    monkeypatch,
    forbidden_field: str,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    response = client.post(
        "/api/local/console_wizard/setup/preview",
        headers=STATE,
        json={
            "user_profile_id": "bobby",
            "players": [_setup_player()],
            forbidden_field: {},
        },
    )

    assert response.status_code == 422
    assert service.calls == []


@pytest.mark.parametrize(
    "path,payload",
    (
        ("apply", {**_setup_apply_payload(), "mappings": {"a": "south"}}),
        ("apply", {**_setup_apply_payload(), "target_domain": "rpcs3"}),
        ("revert", {"receipt_id": "c" * 32, "snapshot_path": "caller-owned"}),
        ("recover", {"receipt_id": "c" * 32}),
    ),
)
def test_setup_mutations_reject_extra_fields_without_service_call(
    tmp_path: Path,
    monkeypatch,
    path: str,
    payload: dict,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    response = client.post(
        f"/api/local/console_wizard/setup/{path}",
        headers=CONFIG,
        json=payload,
    )

    assert response.status_code == 422
    assert service.calls == []


@pytest.mark.parametrize("mode_header", ("x-turn-mode", "x-wiz-mode", "x-wiz-turn-mode", "x-mode"))
@pytest.mark.parametrize(
    "path,payload",
    (
        ("apply", _setup_apply_payload()),
        ("revert", {"receipt_id": "c" * 32}),
        ("recover", {}),
    ),
)
def test_setup_mutations_reject_every_voice_mode_alias(
    tmp_path: Path,
    monkeypatch,
    mode_header: str,
    path: str,
    payload: dict,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    response = client.post(
        f"/api/local/console_wizard/setup/{path}",
        headers={**CONFIG, mode_header: "voice"},
        json=payload,
    )

    assert response.status_code == 403
    assert service.calls == []


def test_setup_routes_enforce_scope_panel_and_drive_write_gate(tmp_path: Path, monkeypatch) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)

    wrong_scope = client.post(
        "/api/local/console_wizard/setup/preview",
        headers=CONFIG,
        json={"user_profile_id": "bobby", "players": [_setup_player()]},
    )
    wrong_panel = client.get(
        "/api/local/console_wizard/setup/status",
        headers={**STATE, "x-panel": "controller"},
    )
    client.app.state.writes_allowed = False
    write_blocked = client.post(
        "/api/local/console_wizard/setup/apply",
        headers=CONFIG,
        json=_setup_apply_payload(),
    )

    assert wrong_scope.status_code == 400
    assert wrong_panel.status_code == 403
    assert write_blocked.status_code == 503
    assert service.calls == []


@pytest.mark.parametrize(
    "method,code,expected_status",
    (
        ("preview", "native_certification_pending", 409),
        ("apply", "preview_not_found", 404),
        ("revert", "receipt_not_found", 404),
        ("preview", "invalid_request", 422),
        ("status", "invalid_state", 500),
        ("apply", "target_drift", 409),
        ("recover", "recovery_required", 409),
    ),
)
def test_setup_transaction_errors_have_stable_public_envelopes(
    tmp_path: Path,
    monkeypatch,
    method: str,
    code: str,
    expected_status: int,
) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    service.failures[method] = (code, "Safe public message.")
    requests = {
        "preview": lambda: client.post(
            "/api/local/console_wizard/setup/preview",
            headers=STATE,
            json={"user_profile_id": "bobby", "players": [_setup_player()]},
        ),
        "apply": lambda: client.post(
            "/api/local/console_wizard/setup/apply", headers=CONFIG, json=_setup_apply_payload()
        ),
        "revert": lambda: client.post(
            "/api/local/console_wizard/setup/revert",
            headers=CONFIG,
            json={"receipt_id": "c" * 32},
        ),
        "status": lambda: client.get("/api/local/console_wizard/setup/status", headers=STATE),
        "recover": lambda: client.post(
            "/api/local/console_wizard/setup/recover", headers=CONFIG, json={}
        ),
    }

    response = requests[method]()

    assert response.status_code == expected_status
    assert response.json() == {"code": code, "message": "Safe public message."}


def test_setup_apply_preserves_idempotent_service_replay(tmp_path: Path, monkeypatch) -> None:
    client, service = _setup_client(tmp_path, monkeypatch)
    first = client.post(
        "/api/local/console_wizard/setup/apply",
        headers=CONFIG,
        json=_setup_apply_payload(),
    )
    second = client.post(
        "/api/local/console_wizard/setup/apply",
        headers=CONFIG,
        json=_setup_apply_payload(),
    )

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() == service.receipt
    assert service.calls == [
        ("apply", _setup_apply_payload()),
        ("apply", _setup_apply_payload()),
    ]


class _CertifiedSetupApiAdapter:
    """Nine-lane fake that exposes only the manager hooks used by the API service."""

    def __init__(self, drive_root: Path) -> None:
        self.drive_root = drive_root
        self.roster_calls = 0
        self.compile_calls = 0
        self.compile_targets: list[str | None] = []
        self.apply_calls = 0
        self.roster_revision = 1
        self.source_revision = 1
        self.pending_rpcs3_native_proof = False
        self.apply_preflight_result = {"status": "ready"}
        self.restore_preflight_result = {"status": "ready"}
        self.restore_calls = 0
        self.restore_write_calls = 0

    @staticmethod
    def _domains() -> list[str]:
        return [
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"],
            *GOLDEN_REFERENCE_WIZARD_LANES_V1["single_player"],
        ]

    def get_golden_reference_wizard_capabilities(self):
        multiplayer = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        capabilities = []
        for domain in self._domains():
            capability = {
                "domain_id": domain,
                "certification_inventory": GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION,
                "ownership_lane": "wizard_console",
                "installed": True,
                "player_contract": "p1_p2" if domain in multiplayer else "p1_only_inherent",
                "required_external_gamepad_players": [1, 2] if domain in multiplayer else [1],
                "certified_external_gamepad_players": [1, 2] if domain in multiplayer else [1],
                "binding_mode": "server_resolved_live",
                "requires_live_rebind": True,
                "clone_safe": True,
            }
            if domain == "rpcs3" and self.pending_rpcs3_native_proof:
                capability["certified_external_gamepad_players"] = []
                capability["certification_status"] = "pending_native_proof"
            capabilities.append(capability)
        return capabilities

    def resolve_live_device_roster(self, selections, *, user_profile_id=None):
        self.roster_calls += 1
        assert user_profile_id == "owner"
        rows = []
        for selection in selections:
            player = selection["player"]
            device_id = selection["device_id"]
            rows.append(
                {
                    "player": player,
                    "live_device": {
                        "device_id": device_id,
                        "name": f"Private Gamepad {player}",
                        "product": f"Private Gamepad {player}",
                        "interface": "xinput",
                        "joystick_index": player + self.roster_revision - 1,
                        "xinput": True,
                        "connected": True,
                        "source": "live_device_scan",
                        "controller_domain": "controller_wizard",
                    },
                    "binding_evidence": {
                        "source": "live_device_scan",
                        "ownership_proof": "chuck_topology_exclusion",
                        "controller_domain": "controller_wizard",
                        "private_registry_row": "must-not-leak",
                    },
                }
            )
        return {"status": "ready", "players": rows, "blockers": []}

    def setup_transaction_compile_api_lanes(
        self,
        *,
        players,
        inventory_version,
        target_domain=None,
        **_kwargs,
    ):
        self.compile_calls += 1
        self.compile_targets.append(target_domain)
        assert inventory_version == GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION
        selected = [player["player"] for player in players]
        multiplayer = set(GOLDEN_REFERENCE_WIZARD_LANES_V1["multiplayer"])
        lanes = []
        sources = {}
        domains = [target_domain] if target_domain else self._domains()
        for domain in domains:
            certified = [1, 2] if domain in multiplayer else [1]
            planned = [player for player in selected if player in certified]
            relatives = (
                [
                    "Emulators/rpcs3/config/input_configs/active_profiles.yml",
                    "Emulators/rpcs3/config/input_configs/global/Default.yml",
                    "Emulators/rpcs3/config/config.yml",
                ]
                if domain == "rpcs3"
                else [f"configs/wizard/{domain}.cfg"]
            )
            private_render = f"private-native:{domain}:{players[0]['mappings']}"
            lanes.append(
                {
                    "domain_id": domain,
                    "status": "ready",
                    "players": planned,
                    "requested_players": selected,
                    "certified_players": certified,
                    "planned_players": planned,
                    "rollback_ready": True,
                    "adapter_entry": {
                        "emulator": domain,
                        "status": "ready",
                        "target_file": relatives[0],
                        "managed_files": relatives,
                        "rendered_text": private_render,
                    },
                    "mapping": {
                        "private_mapping": players[0]["mappings"],
                        "private_calibration": players[0]["calibration"],
                    },
                }
            )
            sources[f"{domain}_source"] = hashlib.sha256(
                f"{domain}:{self.source_revision}".encode()
            ).hexdigest()
        return {
            "status": "ready",
            "lanes": lanes,
            "source_digests": sources,
            "confirmation_text": (
                "Apply the reviewed external-controller setup to RPCS3 only."
                if target_domain == "rpcs3"
                else "Apply the locked nine-lane setup."
            ),
        }

    def setup_transaction_snapshot_lane(self, lane):
        return {
            self.drive_root / relative: (
                (self.drive_root / relative).read_bytes()
                if (self.drive_root / relative).exists()
                else None
            )
            for relative in lane["adapter_entry"]["managed_files"]
        }

    def setup_transaction_preflight_apply(self, lanes):
        assert isinstance(lanes, list) and lanes
        return dict(self.apply_preflight_result)

    def setup_transaction_preflight_restore_lane_snapshot(self, snapshot):
        assert isinstance(snapshot, dict) and snapshot
        return dict(self.restore_preflight_result)

    def setup_transaction_apply_lane(self, lane):
        self.apply_calls += 1
        for relative in lane["adapter_entry"]["managed_files"]:
            target = self.drive_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(lane["adapter_entry"]["rendered_text"], encoding="utf-8")
        return {"status": "applied", "domain_id": lane["domain_id"]}

    def setup_transaction_restore_lane_snapshot(self, snapshot):
        self.restore_calls += 1
        pending = {
            target: content
            for target, content in snapshot.items()
            if (target.read_bytes() if target.exists() else None) != content
        }
        if not pending:
            return {"verified": True, "errors": []}
        if self.restore_preflight_result.get("status") != "ready":
            return {
                "verified": False,
                "failure_code": self.restore_preflight_result.get("failure_code"),
                "errors": [self.restore_preflight_result.get("reason") or "restore blocked"],
            }
        self.restore_write_calls += 1
        for target, content in pending.items():
            if content is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
        return {"verified": True, "errors": []}


_TEST_CABINET_ID = "f5b14b54-e3f0-4e74-8711-a03405342d0d"
_PRIVATE_MAPPING_VALUE = "private-button-17"


def _direct_setup_service(tmp_path: Path):
    identity = tmp_path / ".aa" / "device_id.txt"
    identity.parent.mkdir(parents=True, exist_ok=True)
    identity.write_text(_TEST_CABINET_ID + "\n", encoding="utf-8")
    adapter = _CertifiedSetupApiAdapter(tmp_path)
    return ConsoleWizardSetupTransactionService(tmp_path, adapter), adapter


def _direct_rpcs3_target_paths(tmp_path: Path) -> list[Path]:
    return [
        tmp_path / "Emulators/rpcs3/config/input_configs/active_profiles.yml",
        tmp_path / "Emulators/rpcs3/config/input_configs/global/Default.yml",
        tmp_path / "Emulators/rpcs3/config/config.yml",
    ]


def _seed_direct_rpcs3_targets(tmp_path: Path) -> dict[Path, bytes]:
    seeded = {}
    for index, path in enumerate(_direct_rpcs3_target_paths(tmp_path), start=1):
        path.parent.mkdir(parents=True, exist_ok=True)
        content = f"original-rpcs3-{index}\n".encode()
        path.write_bytes(content)
        seeded[path] = content
    return seeded


def _direct_setup_players():
    return [
        {
            "player": 1,
            "profile_id": "8bitdo_ultimate",
            "device_id": "live-device-p1",
            "mappings": {"a": _PRIVATE_MAPPING_VALUE},
            "deadzone": 0.15,
            "calibration": {"private_axis_evidence": [0.01, 0.99]},
        }
    ]


def _direct_setup_players_two():
    return [
        {
            "player": player,
            "profile_id": "8bitdo_ultimate",
            "device_id": f"live-device-p{player}",
            "mappings": {"a": _PRIVATE_MAPPING_VALUE},
            "deadzone": 0.15,
            "calibration": {"private_axis_evidence": [0.01, 0.99]},
        }
        for player in (1, 2)
    ]


def test_setup_api_service_stages_exact_redacted_preview_once_and_missing_compiler_stages_nothing(
    tmp_path: Path,
) -> None:
    service, adapter = _direct_setup_service(tmp_path / "certified")
    preview = service.preview_api(user_profile_id="owner", players=_direct_setup_players())

    assert set(preview) == {
        "status",
        "preview_id",
        "preview_digest",
        "inventory_version",
        "players",
        "lanes",
        "confirmation_text",
    }
    assert preview["status"] == "preview_ready"
    assert preview["inventory_version"] == GOLDEN_REFERENCE_WIZARD_INVENTORY_VERSION
    assert [lane["domain_id"] for lane in preview["lanes"]] == adapter._domains()
    assert adapter.roster_calls == adapter.compile_calls == 1
    assert len(list(service.previews.glob("*.json"))) == 1
    serialized = json.dumps(preview, sort_keys=True)
    for private_value in (
        _PRIVATE_MAPPING_VALUE,
        "private_axis_evidence",
        "private_registry_row",
        "device_fingerprint",
        "joystick_index",
        "resolved_roster",
        "adapter_entry",
        str(tmp_path.resolve()),
    ):
        assert private_value not in serialized

    pending, pending_adapter = _direct_setup_service(tmp_path / "pending")
    pending_adapter.setup_transaction_compile_api_lanes = None
    with pytest.raises(SetupTransactionError) as failure:
        pending.preview_api(user_profile_id="owner", players=_direct_setup_players())
    assert failure.value.code == "native_certification_pending"
    assert pending_adapter.roster_calls == 1
    assert pending_adapter.compile_calls == pending_adapter.apply_calls == 0
    assert list(pending.previews.glob("*.json")) == []


@pytest.mark.parametrize("pending_native_proof", (True, False))
def test_setup_api_rpcs3_target_is_private_single_lane_and_does_not_open_all_nine(
    tmp_path: Path,
    pending_native_proof: bool,
) -> None:
    service, adapter = _direct_setup_service(tmp_path)
    adapter.pending_rpcs3_native_proof = pending_native_proof

    if pending_native_proof:
        with pytest.raises(SetupTransactionError) as full_failure:
            service.preview_api(
                user_profile_id="owner",
                players=_direct_setup_players_two(),
            )
        assert full_failure.value.code == "native_certification_pending"
        assert list(service.previews.glob("*.json")) == []

    preview = service.preview_api(
        user_profile_id="owner",
        players=_direct_setup_players_two(),
        target_domain="rpcs3",
    )

    assert preview["confirmation_text"] == (
        "Apply the reviewed external-controller setup to RPCS3 only."
    )
    assert preview["lanes"] == [
        {
            "domain_id": "rpcs3",
            "requested_players": [1, 2],
            "certified_players": [1, 2],
            "planned_players": [1, 2],
            "status": "ready",
            "target_files": [
                "Emulators/rpcs3/config/input_configs/active_profiles.yml",
                "Emulators/rpcs3/config/input_configs/global/Default.yml",
                "Emulators/rpcs3/config/config.yml",
            ],
            "rollback_ready": True,
        }
    ]
    assert adapter.compile_targets == ["rpcs3"]
    stored = json.loads(
        (service.previews / f"{preview['preview_id']}.json").read_text(encoding="utf-8")
    )
    assert stored["api_private"]["target_domain"] == "rpcs3"
    assert "target_domain" not in preview

    receipt = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="1ca29c1f-c262-4e56-9826-21fe472a91e3",
        confirmation=APPLY_CONFIRMATION,
    )

    assert adapter.compile_targets == ["rpcs3", "rpcs3"]
    assert adapter.apply_calls == 1
    assert [lane["domain_id"] for lane in receipt["lanes"]] == ["rpcs3"]
    assert len(receipt["lanes"][0]["target_files"]) == 3
    assert receipt["undo"] == {"eligible": True, "latest_receipt_only": True}


def test_setup_api_rpcs3_apply_preflight_blocks_before_any_durable_write(
    tmp_path: Path,
) -> None:
    original_targets = _seed_direct_rpcs3_targets(tmp_path)
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(
        user_profile_id="owner",
        players=_direct_setup_players_two(),
        target_domain="rpcs3",
    )
    preferences_before = gamepad_preferences.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="owner",
    )
    adapter.apply_preflight_result = {
        "status": "blocked",
        "failure_code": "rpcs3_process_running",
        "reason": "RPCS3 is running.",
    }

    with pytest.raises(SetupTransactionError) as failure:
        service.apply_api(
            preview_id=preview["preview_id"],
            preview_digest=preview["preview_digest"],
            idempotency_key="31fd7885-0a69-4a1d-a58f-e8dd266e2a6b",
            confirmation=APPLY_CONFIRMATION,
        )

    assert failure.value.code == "rpcs3_process_running"
    assert adapter.apply_calls == 0
    assert not service.journal_path.exists()
    assert list(service.snapshots.glob("*.json")) == []
    assert gamepad_preferences.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="owner",
    ) == preferences_before
    assert {path: path.read_bytes() for path in original_targets} == original_targets


def test_setup_api_rpcs3_lane_failure_restores_preferences_and_all_three_files(
    tmp_path: Path,
) -> None:
    original_targets = _seed_direct_rpcs3_targets(tmp_path)
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(
        user_profile_id="owner",
        players=_direct_setup_players_two(),
        target_domain="rpcs3",
    )
    preferences_before = gamepad_preferences.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="owner",
    )
    apply_lane = adapter.setup_transaction_apply_lane

    def fail_after_native_write(lane):
        apply_lane(lane)
        return {"status": "failed", "failure_code": "forced_readback_failure"}

    adapter.setup_transaction_apply_lane = fail_after_native_write

    receipt = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="43fcb5c5-f292-4c90-8c81-bc59eeb96b62",
        confirmation=APPLY_CONFIRMATION,
    )

    assert receipt["status"] == "rolled_back"
    assert receipt["preferences"]["status"] == "rolled_back"
    assert receipt["lanes"] == [
        {
            **receipt["lanes"][0],
            "status": "rolled_back",
        }
    ]
    assert receipt["undo"] == {"eligible": False, "latest_receipt_only": True}
    assert receipt["recovery_required"] is False
    assert not service.journal_path.exists()
    assert gamepad_preferences.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="owner",
    ) == preferences_before
    assert {path: path.read_bytes() for path in original_targets} == original_targets


def test_setup_api_rpcs3_undo_preflight_blocks_before_journal_or_mutation(
    tmp_path: Path,
) -> None:
    _seed_direct_rpcs3_targets(tmp_path)
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(
        user_profile_id="owner",
        players=_direct_setup_players_two(),
        target_domain="rpcs3",
    )
    receipt = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="fcfcfb4c-4f80-493c-9461-2849fd1b22ad",
        confirmation=APPLY_CONFIRMATION,
    )
    targets_after_apply = {
        path: path.read_bytes() for path in _direct_rpcs3_target_paths(tmp_path)
    }
    preferences_after_apply = gamepad_preferences.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="owner",
    )
    adapter.restore_preflight_result = {
        "status": "blocked",
        "failure_code": "rpcs3_process_unknown",
        "reason": "RPCS3 process state is unknown.",
    }

    with pytest.raises(SetupTransactionError) as failure:
        service.undo(receipt_id=receipt["receipt_id"])

    assert failure.value.code == "rpcs3_process_unknown"
    assert not service.journal_path.exists()
    assert adapter.restore_calls == 0
    assert service._read_receipt(receipt["receipt_id"])["status"] == "completed"
    assert gamepad_preferences.snapshot_gamepad_preference_locations(
        tmp_path,
        user_profile_id="owner",
    ) == preferences_after_apply
    assert {
        path: path.read_bytes() for path in _direct_rpcs3_target_paths(tmp_path)
    } == targets_after_apply


def test_setup_api_rpcs3_recovery_stays_locked_while_native_restore_is_unsafe(
    tmp_path: Path,
) -> None:
    original_targets = _seed_direct_rpcs3_targets(tmp_path)
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(
        user_profile_id="owner",
        players=_direct_setup_players_two(),
        target_domain="rpcs3",
    )
    apply_lane = adapter.setup_transaction_apply_lane

    def fail_after_native_write(lane):
        apply_lane(lane)
        return {"status": "failed", "failure_code": "forced_readback_failure"}

    adapter.setup_transaction_apply_lane = fail_after_native_write
    adapter.restore_preflight_result = {
        "status": "blocked",
        "failure_code": "rpcs3_process_running",
        "reason": "RPCS3 is running.",
    }

    failed = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="59630678-c730-49c9-81f8-42d6c3cd9c75",
        confirmation=APPLY_CONFIRMATION,
    )
    native_after_failure = {
        path: path.read_bytes() for path in _direct_rpcs3_target_paths(tmp_path)
    }

    assert failed["status"] == "recovery_required"
    assert service.journal_path.exists()
    still_locked = service.recover()
    assert still_locked["status"] == "recovery_required"
    assert service.journal_path.exists()
    assert {
        path: path.read_bytes() for path in _direct_rpcs3_target_paths(tmp_path)
    } == native_after_failure

    adapter.restore_preflight_result = {"status": "ready"}
    recovered = service.recover()
    assert recovered["status"] == "rolled_back"
    assert not service.journal_path.exists()
    assert {path: path.read_bytes() for path in original_targets} == original_targets


def test_setup_api_rpcs3_recovery_allows_exact_native_noop_without_restore_write(
    tmp_path: Path,
) -> None:
    original_targets = _seed_direct_rpcs3_targets(tmp_path)
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(
        user_profile_id="owner",
        players=_direct_setup_players_two(),
        target_domain="rpcs3",
    )
    apply_lane = adapter.setup_transaction_apply_lane

    def fail_after_native_write(lane):
        apply_lane(lane)
        return {"status": "failed", "failure_code": "forced_readback_failure"}

    adapter.setup_transaction_apply_lane = fail_after_native_write
    adapter.restore_preflight_result = {
        "status": "blocked",
        "failure_code": "rpcs3_process_unknown",
        "reason": "RPCS3 process state is unknown.",
    }
    failed = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="f937c73a-340a-4a05-b157-c1f8bdf19584",
        confirmation=APPLY_CONFIRMATION,
    )
    assert failed["status"] == "recovery_required"
    for path, content in original_targets.items():
        path.write_bytes(content)
    writes_before_recover = adapter.restore_write_calls

    recovered = service.recover()

    assert recovered["status"] == "rolled_back"
    assert not service.journal_path.exists()
    assert adapter.restore_write_calls == writes_before_recover
    assert {path: path.read_bytes() for path in original_targets} == original_targets


def test_setup_api_service_apply_revalidates_once_persists_redacted_receipt_and_replays_idempotently(
    tmp_path: Path,
) -> None:
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(user_profile_id="owner", players=_direct_setup_players())
    key = "86f7065d-81aa-4fe3-bae8-775cad21fe5a"

    receipt = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key=key,
        confirmation=APPLY_CONFIRMATION,
    )

    assert adapter.roster_calls == adapter.compile_calls == 2
    assert adapter.apply_calls == len(adapter._domains())
    assert receipt["status"] == "completed"
    assert set(receipt) == {
        "schema",
        "receipt_id",
        "preview_digest",
        "inventory_version",
        "cabinet_id",
        "user_profile_id",
        "created_at",
        "status",
        "preferences",
        "lanes",
        "undo",
        "recovery_required",
    }
    persisted = json.loads(
        (service.receipts / f"{receipt['receipt_id']}.json").read_text(encoding="utf-8")
    )
    assert persisted == receipt
    serialized = json.dumps(receipt, sort_keys=True)
    for private_value in (
        _PRIVATE_MAPPING_VALUE,
        "private_axis_evidence",
        "private_registry_row",
        "device_fingerprint",
        "joystick_index",
        "resolved_roster",
        "adapter_entry",
        "content_b64",
        str(tmp_path.resolve()),
    ):
        assert private_value not in serialized

    replay = service.apply_api(
        preview_id=preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key=key,
        confirmation=APPLY_CONFIRMATION,
    )
    assert replay == receipt
    assert adapter.roster_calls == adapter.compile_calls == 2
    assert adapter.apply_calls == len(adapter._domains())


@pytest.mark.parametrize(
    "drift,expected_code",
    (
        ("roster", "live_binding_changed"),
        ("source", "source_drift"),
        ("target", "target_drift"),
        ("process", "process_restarted"),
    ),
)
def test_setup_api_service_drift_fails_before_any_durable_write(
    tmp_path: Path,
    monkeypatch,
    drift: str,
    expected_code: str,
) -> None:
    service, adapter = _direct_setup_service(tmp_path)
    preview = service.preview_api(user_profile_id="owner", players=_direct_setup_players())
    if drift == "roster":
        adapter.roster_revision += 1
    elif drift == "source":
        adapter.source_revision += 1
    elif drift == "target":
        target = tmp_path / "configs" / "wizard" / "retroarch.cfg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"external-drift")
    else:
        monkeypatch.setattr(setup_transactions, "_PROCESS_GENERATION", "different-process")

    with pytest.raises(SetupTransactionError) as failure:
        service.apply_api(
            preview_id=preview["preview_id"],
            preview_digest=preview["preview_digest"],
            idempotency_key="e19d3c4e-97c4-41e9-aa45-680609731eaa",
            confirmation=APPLY_CONFIRMATION,
        )

    assert failure.value.code == expected_code
    assert adapter.apply_calls == 0
    assert not gamepad_preferences.global_preferences_path(tmp_path).exists()
    assert not service.journal_path.exists()


def test_setup_api_service_rejects_internal_legacy_preview_without_mutation(tmp_path: Path) -> None:
    service, adapter = _direct_setup_service(tmp_path)
    roster = adapter.resolve_live_device_roster(
        [{"player": 1, "device_id": "live-device-p1"}],
        user_profile_id="owner",
    )["players"]
    players = _direct_setup_players()
    preferences = gamepad_preferences.build_gamepad_preferences_v3(
        cabinet_id=_TEST_CABINET_ID,
        saved_at="2026-08-04T12:00:00+00:00",
        players=[
            {
                "player": 1,
                "profile_id": players[0]["profile_id"],
                "mappings": players[0]["mappings"],
                "deadzone": players[0]["deadzone"],
                "calibration": players[0]["calibration"],
                "live_device": {
                    key: roster[0]["live_device"][key]
                    for key in (
                        "device_id",
                        "interface",
                        "joystick_index",
                        "xinput",
                        "name",
                        "product",
                    )
                },
            }
        ],
    )
    legacy = service.stage_preview(
        cabinet_id=_TEST_CABINET_ID,
        user_profile_id="owner",
        players=players,
        resolved_roster=roster,
        preference_document=preferences,
        lanes=[
            {
                "domain_id": "retroarch",
                "status": "ready",
                "players": [1],
                "requested_players": [1],
                "certified_players": [1, 2],
                "planned_players": [1],
                "rollback_ready": True,
                "adapter_entry": {
                    "emulator": "retroarch",
                    "status": "ready",
                    "target_file": "configs/wizard/retroarch.cfg",
                    "managed_files": ["configs/wizard/retroarch.cfg"],
                },
                "mapping": {"private_mapping": players[0]["mappings"]},
            }
        ],
        source_digests={"legacy": hashlib.sha256(b"legacy").hexdigest()},
    )

    with pytest.raises(SetupTransactionError) as failure:
        service.apply_api(
            preview_id=legacy["preview_id"],
            preview_digest=legacy["preview_digest"],
            idempotency_key="58ec450c-568f-4f23-93ca-3b27d3e6271f",
            confirmation=APPLY_CONFIRMATION,
        )
    assert failure.value.code == "invalid_preview_contract"
    assert adapter.apply_calls == 0
    assert not gamepad_preferences.global_preferences_path(tmp_path).exists()
