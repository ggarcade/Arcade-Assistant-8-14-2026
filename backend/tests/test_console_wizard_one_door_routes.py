from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard
from backend.services import encoder_declaration as encoder_declaration_store


CONFIG_HEADERS = {
    "x-scope": "config",
    "x-panel": "console-wizard",
    "x-turn-mode": "chat",
}


def _client(tmp_path: Path, monkeypatch) -> TestClient:
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["config/mappings", "state"]}
    app.state.writes_allowed = True
    app.include_router(console_wizard.router, prefix="/api")
    return TestClient(app)


def test_legacy_auto_configure_all_fails_closed_before_any_manager_or_transaction_call(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client = _client(tmp_path, monkeypatch)

    def forbidden_manager(_request):
        raise AssertionError("the retired route must not create a manager")

    def forbidden_transaction(*_args, **_kwargs):
        raise AssertionError("the retired route must not create a transaction")

    monkeypatch.setattr(console_wizard, "_manager", forbidden_manager)
    monkeypatch.setattr(
        console_wizard,
        "ConsoleWizardSetupTransactionService",
        forbidden_transaction,
    )

    # This was the former write-shaped request that could bypass a primary
    # transaction recovery lock. It must now be blocked before either owner
    # can be consulted.
    responses = [
        client.post("/api/local/console_wizard/auto-configure-all"),
        client.post(
            "/api/local/console_wizard/auto-configure-all",
            headers=CONFIG_HEADERS,
            json={
                "dry_run": False,
                "device_id": "caller-selected-device",
                "user_profile_id": "bobby",
                "confirmation": "APPLY AUTO-CONFIGURE ALL",
                "plan_fingerprint": "stale-or-recovery-locked-plan",
            },
        ),
    ]

    for response in responses:
        assert response.status_code == 409
        assert response.json() == {
            "status": "blocked",
            "code": "legacy_batch_disabled",
            "message": "Use Configure All Wizard Targets instead.",
        }


def test_primary_configure_all_remains_delegated_to_the_atomic_transaction(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client = _client(tmp_path, monkeypatch)

    class AtomicTransaction:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        def configure_all_api(self, **kwargs):
            self.calls.append(kwargs)
            return {
                "schema": "console_wizard_configure_all_result.v1",
                "status": "ready",
                "reason_code": "configured",
                "installed_domains": ["retroarch"],
                "configured_domains": ["retroarch"],
                "unchanged_domains": [],
                "recovery_required": False,
            }

    service = AtomicTransaction()
    constructed_with = []

    def transaction_factory(drive_root, adapter):
        constructed_with.append((drive_root, adapter))
        return service

    async def immediate_threadpool(function, *args, **kwargs):
        return function(*args, **kwargs)

    adapter = object()
    monkeypatch.setattr(console_wizard, "_manager", lambda _request: adapter)
    monkeypatch.setattr(
        console_wizard,
        "ConsoleWizardSetupTransactionService",
        transaction_factory,
    )
    monkeypatch.setattr(console_wizard, "run_in_threadpool", immediate_threadpool)

    response = client.post(
        "/api/local/console_wizard/setup/configure-all",
        headers=CONFIG_HEADERS,
        json={
            "user_profile_id": "bobby",
            "idempotency_key": "d9428888-122b-11e1-b85c-61cd3cbb3210",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert constructed_with == [(tmp_path, adapter)]
    assert service.calls == [
        {
            "user_profile_id": "bobby",
            "idempotency_key": "d9428888-122b-11e1-b85c-61cd3cbb3210",
        }
    ]


STATE_HEADERS = {
    "x-scope": "state",
    "x-panel": "console-wizard",
}


def test_encoder_declaration_is_declare_once_same_model_idempotent_and_reverts_on_mismatch(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client = _client(tmp_path, monkeypatch)
    path = encoder_declaration_store.declaration_path(tmp_path)

    unread = client.get(
        "/api/local/console_wizard/encoder-declaration",
        headers=STATE_HEADERS,
    )
    assert unread.status_code == 200
    assert unread.json() == {"declared": False, "declaration": None}

    monkeypatch.setattr(
        console_wizard,
        "scan_devices_with_automatic_roster",
        lambda: {
            "automatic_roster": {
                "status": "ready",
                "code": None,
                "declared_cabinet_endpoints": 2,
                "observed_cabinet_endpoints": 2,
            }
        },
    )
    declared = client.post(
        "/api/local/console_wizard/encoder-declaration",
        headers=CONFIG_HEADERS,
        json={"board_model": "pacto_2000t"},
    )
    assert declared.status_code == 200
    body = declared.json()
    assert body["status"] == "declared"
    assert body["declaration"]["board_model"] == "pacto_2000t"
    assert body["declaration"]["players"] == 2
    assert path.is_file()

    again = client.post(
        "/api/local/console_wizard/encoder-declaration",
        headers=CONFIG_HEADERS,
        json={"board_model": "pacto_2000t"},
    )
    assert again.status_code == 200
    assert again.json()["status"] == "unchanged"
    assert again.json()["declaration"]["board_model"] == "pacto_2000t"

    four_player = client.post(
        "/api/local/console_wizard/encoder-declaration",
        headers=CONFIG_HEADERS,
        json={"board_model": "pacto_4000t"},
    )
    assert four_player.status_code == 409
    assert four_player.json()["detail"]["code"] == "already_declared"
    assert encoder_declaration_store.load_encoder_declaration(tmp_path)["board_model"] == "pacto_2000t"

    cleared = client.delete(
        "/api/local/console_wizard/encoder-declaration",
        headers=CONFIG_HEADERS,
    )
    assert cleared.status_code == 200
    assert cleared.json()["status"] == "cleared"
    assert encoder_declaration_store.load_encoder_declaration(tmp_path) is None

    monkeypatch.setattr(
        console_wizard,
        "scan_devices_with_automatic_roster",
        lambda: {
            "automatic_roster": {
                "status": "blocked",
                "code": "cabinet_topology_unverified",
                "declared_cabinet_endpoints": 2,
                "observed_cabinet_endpoints": 4,
            }
        },
    )
    rejected = client.post(
        "/api/local/console_wizard/encoder-declaration",
        headers=CONFIG_HEADERS,
        json={"board_model": "pacto_2000t"},
    )
    assert rejected.status_code == 409
    assert rejected.json()["detail"]["code"] == "cabinet_topology_unverified"
    assert encoder_declaration_store.load_encoder_declaration(tmp_path) is None
