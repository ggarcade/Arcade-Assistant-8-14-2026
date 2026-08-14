import asyncio
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import led
from backend.services.led_commercial_preferences import CommercialPreferenceError


def _client(tmp_path, *, writes_allowed=True):
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {}
    app.state.writes_allowed = writes_allowed
    app.include_router(led.router, prefix="/api/local/led")
    return TestClient(app), app


def _headers(scope="config", **extra):
    return {
        "x-scope": scope,
        "x-device-id": "cabinet-test",
        **extra,
    }


def _apply_payload():
    return {
        "preview_id": "preview-1",
        "preview_token": "preview-token",
        "preview_digest": "a" * 64,
        "confirmation_token": "confirmation-token",
        "idempotency_key": "apply-1",
    }


class _Coordinator:
    def __init__(self):
        self.calls = []
        self.timeline = []
        self.apply_status = "applied"
        self.applied = False
        self.application_id = "d" * 64
        self.activation_receipt = None
        self.receipt_error = None
        self.ownership_error = None
        self.activation = {
            "scope": {
                "kind": "game",
                "id": "59979116-35d4-4384-95f9-4e07799696e6",
                "label": "Metal Slug",
            },
            "publication_targets": [
                {
                    "lane": "MAME",
                    "rom": "mslug",
                    "title": "Metal Slug",
                    "emulator": "MAME",
                }
            ],
            "compiled_animation": None,
        }
        self.start_result = {
            "status": "no_preference",
            "hardware_action": None,
        }
        self.physical_digest = "f" * 64
        self.physical_verify_error = None
        self.physical_verify_cancel = False

    def catalog(self):
        self.calls.append(("catalog",))
        return {"schema_version": 1, "effects": []}

    def list_preferences(self):
        self.calls.append(("list",))
        return {
            "schema_version": 1,
            "revision": 0,
            "active_preference_id": None,
            "preferences": [],
        }

    def preview(self, proposal, request_id, cabinet_id):
        self.calls.append(("preview", proposal, request_id, cabinet_id))
        return {
            "schema_version": 1,
            "status": "ready",
            "preview_id": "preview-1",
        }

    def apply(
        self,
        preview_id,
        preview_token,
        preview_digest,
        confirmation_token,
        idempotency_key,
        cabinet_id,
    ):
        self.calls.append(
            (
                "apply",
                preview_id,
                preview_token,
                preview_digest,
                confirmation_token,
                idempotency_key,
                cabinet_id,
            )
        )
        status = self.apply_status
        if status == "applied" and self.applied:
            status = "already_applied"
        self.timeline.append(
            "write" if status == "applied" else "idempotent_lookup"
        )
        self.applied = True
        return {
            "schema_version": 1,
            "status": status,
            "application_id": self.application_id,
            "preference_id": "design_game_test",
            "activation": self.activation,
            "activation_receipt": self.activation_receipt,
        }

    def record_activation_stage(
        self,
        *,
        application_id,
        activation,
        stage,
        canonical_process_ids,
        complete=False,
        reset=False,
    ):
        if self.receipt_error is not None:
            raise CommercialPreferenceError(self.receipt_error)
        assert application_id == self.application_id
        assert activation == self.activation
        stages = (
            []
            if reset
            or self.activation_receipt is None
            or self.activation_receipt["canonical_process_ids"]
            != canonical_process_ids
            else list(self.activation_receipt["completed_stages"])
        )
        if stage not in stages:
            stages.append(stage)
        stages = [
            name for name in ("restart", "static", "effect") if name in stages
        ]
        self.activation_receipt = {
            "schema_version": 1,
            "application_id": application_id,
            "activation_digest": "e" * 64,
            "canonical_process_ids": list(canonical_process_ids),
            "completed_stages": stages,
            "complete": complete,
            "updated_at": "2026-07-27T12:00:00+00:00",
        }
        self.calls.append(("receipt", stage, complete, reset))
        self.timeline.append(f"receipt:{stage}")
        return self.activation_receipt

    def resolve_activation_animation(self, activation):
        self.calls.append(("resolve_animation", activation))
        self.timeline.append("verify_effect")
        compiled = activation.get("compiled_animation")
        if compiled is None:
            return None
        return {
            "filename": compiled["filename"],
            "relative_path": (
                f"lwa/ArcadeAssistant/{compiled['filename']}"
            ),
            "sha256": compiled["sha256"],
        }

    def mark_runtime_animation_owned(self, relative_path, sha256):
        self.calls.append(("mark_owned", relative_path, sha256))
        self.timeline.append("mark_owned")
        if self.ownership_error is not None:
            raise CommercialPreferenceError(self.ownership_error)
        return {
            "filename": relative_path.rsplit("/", 1)[-1],
            "relative_path": relative_path,
            "sha256": sha256,
        }

    def runtime_game_start(self, game, system, token):
        self.calls.append(("start", game, system, token))
        return self.start_result

    def runtime_game_quit(self, token):
        self.calls.append(("quit", token))
        return {
            "schema_version": 1,
            "status": "authorized",
            "hardware_action": "stop_managed_preference",
        }

    def prepare_physical_try(self, draft, *, duration_seconds):
        self.calls.append(("physical_prepare", draft, duration_seconds))
        return {
            "payload": b"temporary-lwax",
            "sha256": self.physical_digest,
            "frame_count": 1,
            "duration_ms": 15_000,
            "baseline_revision": 8,
            "baseline_registry_sha256": "a" * 64,
            "baseline_controls_sha256": "b" * 64,
            "baseline_settings_sha256": "c" * 64,
            "controls_mapping_sha256": "d" * 64,
            "channel_mapping_sha256": "e" * 64,
            "source_digests": {},
        }

    def physical_try_asset_identity(self, prepared, *, try_id):
        self.calls.append(("physical_identity", try_id))
        return {
            "relative_path": (
                f"lwa/ArcadeAssistantPreview/"
                f"aa_try_{try_id}_{prepared['sha256'][:16]}.lwax"
            ),
            "sha256": prepared["sha256"],
        }

    def write_physical_try_asset(self, prepared, *, try_id):
        self.calls.append(("physical_write", try_id))
        self.timeline.append("physical_write")
        return self.physical_try_asset_identity(prepared, try_id=try_id)

    def verify_physical_try_sources(
        self,
        prepared,
        *,
        asset_relative_path=None,
    ):
        self.calls.append(("physical_verify", asset_relative_path))
        self.timeline.append("physical_verify")
        if self.physical_verify_cancel:
            raise asyncio.CancelledError
        if self.physical_verify_error is not None:
            raise CommercialPreferenceError(self.physical_verify_error)

    def reserve_physical_try(
        self,
        prepared,
        *,
        acquire_guard,
        guard_fields,
        admission_check=None,
    ):
        self.calls.append(("physical_reserve", guard_fields["try_id"]))
        if admission_check is not None:
            admission_check()
        return acquire_guard(**dict(guard_fields))


class _Manager:
    def __init__(self):
        self.calls = []
        self.timeline = []
        self.status = {}
        self.restart_success = True
        self.static_success = True
        self.play_success = True
        self.play_command_dispatched = True
        self.play_cancel = False
        self.guard = None

    async def external_mutation_allowed(self):
        if self.guard is not None:
            return False, "LEDBlinky command refused while a physical Try is active"
        return True, "OK"

    def get_status(self):
        self.calls.append(("status",))
        return self.status

    async def restart_configuration(self):
        self.calls.append(("restart",))
        self.timeline.append("restart")
        if self.restart_success:
            self.status = {
                "canonical_processes": [
                    {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
                ]
            }
        return {
            "success": self.restart_success,
            "new_pids": [9001] if self.restart_success else [],
        }

    async def show_game_controls(self, rom, emulator, selection=None):
        self.calls.append(("show", rom, emulator, selection))
        self.timeline.append("static")
        return {"success": self.static_success}

    async def play_animation(self, path, **options):
        self.calls.append(("play", path, options))
        self.timeline.append("play")
        if self.play_cancel:
            raise asyncio.CancelledError
        return {
            "success": self.play_success,
            "command_dispatched": self.play_command_dispatched,
        }

    async def stop_animation(self, **options):
        self.calls.append(("stop", options))
        self.timeline.append("stop")
        return {"success": True}

    def acquire_physical_try_guard(self, **guard):
        if self.guard is not None:
            raise RuntimeError("Another physical Try already owns LEDBlinky")
        for field in ("started_at", "expires_at"):
            if hasattr(guard.get(field), "isoformat"):
                guard[field] = guard[field].isoformat()
        self.guard = {
            "schema_version": 1,
            "status": "preparing",
            **guard,
        }
        return dict(self.guard)

    def update_physical_try_guard(self, *, try_id, owner_token, **changes):
        if (
            self.guard is None
            or self.guard["try_id"] != try_id
            or self.guard["owner_token"] != owner_token
        ):
            raise RuntimeError("Physical Try ownership changed")
        self.guard.update(changes)
        return dict(self.guard)

    def read_physical_try_guard(self, *, include_owner=False):
        if self.guard is None:
            return None
        result = dict(self.guard)
        if not include_owner:
            result.pop("owner_token", None)
        return result

    def abandon_physical_try_preparation(self, *, try_id, owner_token):
        assert self.guard["try_id"] == try_id
        assert self.guard["owner_token"] == owner_token
        self.guard = None

    async def restore_physical_try(self, *, try_id, owner_token, reason):
        if self.guard is not None:
            assert self.guard["try_id"] == try_id
            assert self.guard["owner_token"] == owner_token
            expires_at = self.guard["expires_at"]
            self.guard = None
        else:
            expires_at = None
        self.calls.append(("physical_restore", try_id, reason))
        return {
            "success": True,
            "try_id": try_id,
            "status": "restored",
            "expires_at": expires_at,
            "remaining_seconds": 0,
            "restore_message": "Intent-equivalent DEFAULT restore.",
        }


def _patch_services(monkeypatch, coordinator, manager):
    timeline = []
    coordinator.timeline = timeline
    manager.timeline = timeline
    monkeypatch.setattr(led, "_commercial_coordinator", lambda _request: coordinator)
    monkeypatch.setattr(
        led,
        "_ground_commercial_proposal",
        lambda _root, proposal: proposal,
    )
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        classmethod(lambda _cls: manager),
    )


def test_preview_is_read_only_and_does_not_touch_commercial_runtime(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/preview",
        headers=_headers(),
        json={"request_id": "request-1", "proposal": {"schema_version": 2}},
    )

    assert response.status_code == 200
    assert coordinator.calls[0][:3] == (
        "preview",
        {"schema_version": 2},
        "request-1",
    )
    assert coordinator.calls[0][3]
    assert manager.calls == []


def test_physical_try_uses_fixed_ttl_single_loop_and_explicit_stop(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    manager.status = {
        "canonical_processes": [
            {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ],
        "foreign_processes": [],
        "foreign_process_running": False,
        "current_game": "DEFAULT",
        "current_selection": {"rom": "DEFAULT", "emulator": "MAME"},
        "game_lighting_active": False,
        "has_pending_selection": False,
        "pending_selection": None,
        "pending_selection_record": None,
    }
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    started = client.post(
        "/api/local/led/blinky/design/physical-try/start",
        headers=_headers(),
        json={"draft": {"draft_id": "editable"}, "duration_seconds": 15},
    )

    assert started.status_code == 200
    body = started.json()
    assert body["status"] == "running"
    assert body["ttl_seconds"] == 15
    assert body["remaining_seconds"] in {14, 15}
    play = next(call for call in manager.calls if call[0] == "play")
    assert play[2]["single_loop"] is True
    assert len(play[2]["physical_try_owner"]) == 64
    assert play[2]["managed_asset_sha256"] == "f" * 64
    assert "exact pre-Try hardware snapshot" in body["restore_message"]
    assert manager.guard["status"] == "running"
    assert manager.guard["baseline_settings_sha256"] == "c" * 64
    assert manager.timeline[-3:] == [
        "physical_write",
        "physical_verify",
        "play",
    ]

    stopped = client.post(
        "/api/local/led/blinky/design/physical-try/stop",
        headers=_headers(),
        json={"try_id": body["try_id"]},
    )
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "restored"
    assert manager.guard is None
    repeated = client.post(
        "/api/local/led/blinky/design/physical-try/stop",
        headers=_headers(),
        json={"try_id": body["try_id"]},
    )
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "restored"
    assert len(
        [call for call in manager.calls if call[0] == "physical_restore"]
    ) == 1


def test_physical_try_source_change_abandons_before_any_hardware_command(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.physical_verify_error = "authoritative source changed"
    manager = _Manager()
    manager.status = {
        "canonical_processes": [
            {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ],
        "foreign_processes": [],
        "foreign_process_running": False,
        "current_game": "DEFAULT",
        "current_selection": {"rom": "DEFAULT", "emulator": "MAME"},
        "game_lighting_active": False,
        "has_pending_selection": False,
        "pending_selection": None,
        "pending_selection_record": None,
    }
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/physical-try/start",
        headers=_headers(),
        json={"draft": {"draft_id": "editable"}, "duration_seconds": 15},
    )

    assert response.status_code == 503
    assert not any(call[0] == "play" for call in manager.calls)
    assert not any(call[0] == "physical_restore" for call in manager.calls)
    assert manager.guard is None
    assert response.json()["detail"]["cleanup_status"] == "abandoned_before_play"


def test_physical_try_vendor_semantic_failure_restores_without_ttl(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    manager.play_success = False
    manager.status = {
        "canonical_processes": [
            {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ],
        "foreign_processes": [],
        "foreign_process_running": False,
        "current_game": "DEFAULT",
        "current_selection": {"rom": "DEFAULT", "emulator": "MAME"},
        "game_lighting_active": False,
        "has_pending_selection": False,
        "pending_selection": None,
        "pending_selection_record": None,
    }
    _patch_services(monkeypatch, coordinator, manager)
    client, app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/physical-try/start",
        headers=_headers(),
        json={"draft": {"draft_id": "editable"}, "duration_seconds": 15},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["cleanup_status"] == "restored"
    assert manager.guard is None
    assert any(call[0] == "physical_restore" for call in manager.calls)
    assert not hasattr(app.state, "blinky_physical_try_task")


def test_physical_try_failure_before_dispatch_abandons_without_restore(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    manager.play_success = False
    manager.play_command_dispatched = False
    manager.status = {
        "canonical_processes": [
            {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ],
        "foreign_processes": [],
        "foreign_process_running": False,
        "current_game": "DEFAULT",
        "current_selection": {"rom": "DEFAULT", "emulator": "MAME"},
        "game_lighting_active": False,
        "has_pending_selection": False,
        "pending_selection": None,
        "pending_selection_record": None,
    }
    _patch_services(monkeypatch, coordinator, manager)
    client, app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/physical-try/start",
        headers=_headers(),
        json={"draft": {"draft_id": "editable"}, "duration_seconds": 15},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["cleanup_status"] == "abandoned_before_play"
    assert manager.guard is None
    assert not any(call[0] == "physical_restore" for call in manager.calls)
    assert not hasattr(app.state, "blinky_physical_try_task")


@pytest.mark.asyncio
async def test_physical_try_cancellation_before_playback_abandons_and_reraises(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.physical_verify_cancel = True
    manager = _Manager()
    manager.status = {
        "canonical_processes": [
            {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ],
        "foreign_processes": [],
        "foreign_process_running": False,
        "current_game": "DEFAULT",
        "current_selection": {"rom": "DEFAULT", "emulator": "MAME"},
        "game_lighting_active": False,
        "has_pending_selection": False,
        "pending_selection": None,
        "pending_selection_record": None,
    }
    _patch_services(monkeypatch, coordinator, manager)
    request = SimpleNamespace(
        headers=_headers(),
        app=SimpleNamespace(
            state=SimpleNamespace(
                drive_root=tmp_path,
                manifest={},
                writes_allowed=True,
            )
        ),
    )

    with pytest.raises(asyncio.CancelledError):
        await led.start_blinky_physical_try(
            request,
            led.BlinkyPhysicalTryStartPayload(
                draft={"draft_id": "editable"},
                duration_seconds=15,
            ),
        )

    assert manager.guard is None
    assert not any(call[0] == "play" for call in manager.calls)
    assert not any(call[0] == "physical_restore" for call in manager.calls)


@pytest.mark.asyncio
async def test_physical_try_cancellation_during_playback_restores_and_reraises(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    manager.play_cancel = True
    manager.status = {
        "canonical_processes": [
            {"pid": 9001, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ],
        "foreign_processes": [],
        "foreign_process_running": False,
        "current_game": "DEFAULT",
        "current_selection": {"rom": "DEFAULT", "emulator": "MAME"},
        "game_lighting_active": False,
        "has_pending_selection": False,
        "pending_selection": None,
        "pending_selection_record": None,
    }
    _patch_services(monkeypatch, coordinator, manager)
    request = SimpleNamespace(
        headers=_headers(),
        app=SimpleNamespace(
            state=SimpleNamespace(
                drive_root=tmp_path,
                manifest={},
                writes_allowed=True,
            )
        ),
    )

    with pytest.raises(asyncio.CancelledError):
        await led.start_blinky_physical_try(
            request,
            led.BlinkyPhysicalTryStartPayload(
                draft={"draft_id": "editable"},
                duration_seconds=15,
            ),
        )

    assert manager.guard is None
    assert any(call[0] == "play" for call in manager.calls)
    restore_calls = [
        call for call in manager.calls if call[0] == "physical_restore"
    ]
    assert len(restore_calls) == 1
    assert restore_calls[0][2] == "start_cancelled"


def test_physical_try_rejects_any_duration_other_than_fifteen(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/physical-try/start",
        headers=_headers(),
        json={"draft": {}, "duration_seconds": 14},
    )

    assert response.status_code == 422
    assert coordinator.calls == []
    assert manager.calls == []


def test_unknown_physical_try_stop_is_idle_and_claims_no_restore(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/physical-try/stop",
        headers=_headers(),
        json={"try_id": "a" * 32},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "idle"
    assert "No restore command was issued" in response.json()["restore_message"]


def test_publication_is_refused_before_any_write_during_physical_try(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    manager.guard = {"try_id": "a" * 32}
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json=_apply_payload(),
    )

    assert response.status_code == 409
    assert not any(call[0] == "apply" for call in coordinator.calls)


def test_apply_requires_write_authority_and_review_header(tmp_path, monkeypatch):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path, writes_allowed=False)

    blocked = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json=_apply_payload(),
    )
    assert blocked.status_code == 503
    assert coordinator.calls == []

    client, _app = _client(tmp_path)
    unreviewed = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(),
        json=_apply_payload(),
    )
    assert unreviewed.status_code == 409
    assert coordinator.calls == []


def test_apply_rejects_unconfirmed_voice_then_restarts_and_uses_command_15(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)
    base_headers = _headers(**{"x-aa-preview-required": "true"})

    voice = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers={**base_headers, "x-turn-mode": "voice"},
        json=_apply_payload(),
    )
    assert voice.status_code in {400, 403, 409}
    assert coordinator.calls == []

    committed = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=base_headers,
        json=_apply_payload(),
    )
    assert committed.status_code == 200
    body = committed.json()
    assert body["status"] == "applied"
    assert body["physical_verified"] is False
    assert body["activation_target"]["rom"] == "mslug"
    assert coordinator.calls[0][0] == "apply"
    assert manager.calls == [
        ("status",),
        ("status",),
        ("restart",),
        ("status",),
        ("show", "mslug", "MAME", None),
    ]
    assert manager.timeline == [
        "write",
        "idempotent_lookup",
        "restart",
        "receipt:restart",
        "static",
        "receipt:static",
    ]


def test_already_applied_reconciles_static_then_effect_without_another_write(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.apply_status = "already_applied"
    coordinator.activation["compiled_animation"] = {
        "filename": f"aa_{'b' * 24}.lwax",
        "sha256": "b" * 64,
        "frame_count": 2,
        "duration_ms": 40,
        "source_digests": {"forward_sweep": "c" * 64},
    }
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json=_apply_payload(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "already_applied"
    assert body["physical_verified"] is False
    assert manager.calls == [
        ("status",),
        ("status",),
        ("restart",),
        ("status",),
        ("show", "mslug", "MAME", None),
        (
            "play",
            f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax",
            {"no_clear": True, "managed_asset_sha256": "b" * 64},
        ),
    ]
    assert manager.timeline == [
        "idempotent_lookup",
        "idempotent_lookup",
        "restart",
        "receipt:restart",
        "static",
        "receipt:static",
        "verify_effect",
        "play",
        "mark_owned",
        "receipt:effect",
    ]
    assert len([call for call in coordinator.calls if call[0] == "apply"]) == 2
    assert app.state.blinky_managed_runtime_animation == {
        "relative_path": f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax",
        "sha256": "b" * 64,
        "preference_id": "design_game_test",
    }


def test_completed_activation_receipt_makes_retry_hardware_noop(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)
    headers = _headers(**{"x-aa-preview-required": "true"})

    first = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=headers,
        json=_apply_payload(),
    )
    assert first.status_code == 200
    assert first.json()["activation_receipt"]["complete"] is True

    manager.calls.clear()
    second = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=headers,
        json=_apply_payload(),
    )

    assert second.status_code == 200
    body = second.json()
    assert body["status"] == "already_applied"
    assert body["activation_cached"] is True
    assert manager.calls == [("status",), ("status",)]
    assert not any(
        call[0] in {"restart", "show", "play", "stop"}
        for call in manager.calls
    )


@pytest.mark.parametrize("failure", ["static", "effect"])
def test_degraded_retry_resumes_after_last_receipted_stage(
    tmp_path,
    monkeypatch,
    failure,
):
    coordinator = _Coordinator()
    manager = _Manager()
    if failure == "static":
        manager.static_success = False
    else:
        coordinator.activation["compiled_animation"] = {
            "filename": f"aa_{'b' * 24}.lwax",
            "sha256": "b" * 64,
            "frame_count": 2,
            "duration_ms": 40,
            "source_digests": {"forward_sweep": "c" * 64},
        }
        manager.play_success = False
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)
    headers = _headers(**{"x-aa-preview-required": "true"})

    first = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=headers,
        json=_apply_payload(),
    )
    assert first.status_code == 200
    assert first.json()["status"] == "applied_degraded"

    manager.calls.clear()
    manager.static_success = True
    manager.play_success = True
    second = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=headers,
        json=_apply_payload(),
    )

    assert second.status_code == 200
    body = second.json()
    assert body["status"] == "already_applied"
    assert body["activation_receipt"]["complete"] is True
    assert not any(call[0] == "restart" for call in manager.calls)
    if failure == "static":
        assert [call[0] for call in manager.calls] == [
            "status",
            "status",
            "show",
        ]
    else:
        assert [call[0] for call in manager.calls] == [
            "status",
            "status",
            "play",
        ]


def test_completed_receipt_reactivates_after_canonical_process_replacement(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)
    headers = _headers(**{"x-aa-preview-required": "true"})

    first = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=headers,
        json=_apply_payload(),
    )
    assert first.status_code == 200
    manager.status = {
        "canonical_processes": [
            {"pid": 9002, "path": r"W:\LEDBlinky\LEDBlinky.exe"}
        ]
    }
    manager.calls.clear()

    second = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=headers,
        json=_apply_payload(),
    )

    assert second.status_code == 200
    body = second.json()
    assert body["status"] == "already_applied"
    assert body.get("activation_cached") is not True
    assert ("restart",) in manager.calls
    assert ("show", "mslug", "MAME", None) in manager.calls


def test_identical_activation_requests_share_one_serialization_lock():
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))

    first = led._commercial_activation_lock(request, "a" * 64)
    second = led._commercial_activation_lock(request, "a" * 64)
    other = led._commercial_activation_lock(request, "b" * 64)

    assert first is second
    assert first is not other


def test_simultaneous_identical_retries_run_one_hardware_sequence():
    coordinator = _Coordinator()
    manager = _Manager()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))
    payload = led.BlinkyCommercialApplyPayload(**_apply_payload())
    apply_args = (
        payload.preview_id,
        payload.preview_token,
        payload.preview_digest,
        payload.confirmation_token,
        payload.idempotency_key,
        "cabinet-test",
    )
    first_result = coordinator.apply(*apply_args)
    second_result = coordinator.apply(*apply_args)

    async def reconcile(result):
        return await led._reconcile_blinky_commercial_activation(
            request,
            payload,
            "cabinet-test",
            coordinator,
            manager,
            {},
            result,
        )

    async def run_both():
        return await asyncio.gather(
            reconcile(first_result),
            reconcile(second_result),
        )

    first, second = asyncio.run(run_both())

    assert first["activation_receipt"]["complete"] is True
    assert second["activation_cached"] is True
    assert manager.calls.count(("restart",)) == 1
    assert manager.calls.count(("show", "mslug", "MAME", None)) == 1
    assert not any(call[0] in {"play", "stop"} for call in manager.calls)


@pytest.mark.parametrize(
    ("failure", "failed_stage", "expected_manager_calls"),
    [
        (
            "restart",
            "restart",
            [("status",), ("status",), ("restart",)],
        ),
        (
            "static",
            "static",
            [
                ("status",),
                ("status",),
                ("restart",),
                ("status",),
                ("show", "mslug", "MAME", None),
            ],
        ),
        (
            "effect",
            "effect",
            [
                ("status",),
                ("status",),
                ("restart",),
                ("status",),
                ("show", "mslug", "MAME", None),
                (
                    "play",
                    f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax",
                    {"no_clear": True, "managed_asset_sha256": "b" * 64},
                ),
            ],
        ),
    ],
)
def test_apply_runtime_failures_are_durable_and_actionable(
    tmp_path,
    monkeypatch,
    failure,
    failed_stage,
    expected_manager_calls,
):
    coordinator = _Coordinator()
    manager = _Manager()
    if failure == "restart":
        manager.restart_success = False
    elif failure == "static":
        manager.static_success = False
    else:
        coordinator.activation["compiled_animation"] = {
            "filename": f"aa_{'b' * 24}.lwax",
            "sha256": "b" * 64,
            "frame_count": 2,
            "duration_ms": 40,
            "source_digests": {"forward_sweep": "c" * 64},
        }
        manager.play_success = False
    _patch_services(monkeypatch, coordinator, manager)
    client, app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json=_apply_payload(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "applied_degraded"
    assert body["durable_status"] == "applied"
    assert body["failed_stage"] == failed_stage
    assert body["physical_verified"] is False
    assert "same idempotency key" in body["next_action"]
    assert "will not be written again" in body["next_action"]
    assert manager.calls == expected_manager_calls
    assert not hasattr(app.state, "blinky_managed_runtime_animation")
    assert not any(call[0] in {"all_off", "clear"} for call in manager.calls)
    assert not any(call[0] == "mark_owned" for call in coordinator.calls)


def test_apply_stops_unowned_effect_with_no_clear_when_ownership_fails(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.ownership_error = "runtime state unavailable"
    coordinator.activation["compiled_animation"] = {
        "filename": f"aa_{'b' * 24}.lwax",
        "sha256": "b" * 64,
        "frame_count": 2,
        "duration_ms": 40,
        "source_digests": {"forward_sweep": "c" * 64},
    }
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json=_apply_payload(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "applied_degraded"
    assert body["failed_stage"] == "effect"
    assert body["physical_verified"] is False
    assert body["runtime_ownership"]["success"] is False
    assert body["effect_cleanup"]["success"] is True
    assert manager.calls[-1] == ("stop", {"no_clear": True})
    assert not hasattr(app.state, "blinky_managed_runtime_animation")
    assert not any(call[0] in {"all_off", "clear"} for call in manager.calls)


def test_apply_blocks_foreign_process_before_durable_write(tmp_path, monkeypatch):
    coordinator = _Coordinator()
    manager = _Manager()
    manager.status = {"foreign_process_running": True}
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json=_apply_payload(),
    )

    assert response.status_code == 409
    assert coordinator.calls == []
    assert manager.calls == [("status",)]


def test_apply_payload_rejects_extra_fields(tmp_path, monkeypatch):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    client, _app = _client(tmp_path)

    response = client.post(
        "/api/local/led/blinky/design/publication/apply",
        headers=_headers(**{"x-aa-preview-required": "true"}),
        json={**_apply_payload(), "unexpected": True},
    )

    assert response.status_code == 422
    assert coordinator.calls == []


def test_runtime_static_resolution_has_no_hardware_action(tmp_path, monkeypatch):
    coordinator = _Coordinator()
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    monkeypatch.setattr(led, "_require_commercial_runtime_loopback", lambda _request: None)
    client, _app = _client(tmp_path)

    response = client.get(
        "/api/local/led/blinky/runtime/game-start",
        params={
            "token": "runtime-token-with-enough-entropy",
            "game": "mslug",
            "system": "MAME",
        },
    )

    assert response.status_code == 200
    assert response.json()["hardware_action"] is None
    assert manager.calls == []


def test_runtime_plays_and_stops_only_owned_managed_animation(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.start_result = {
        "schema_version": 1,
        "status": "resolved",
        "preference_id": "design_game_test",
        "animation_relative_path": f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax",
        "animation_sha256": "b" * 64,
        "hardware_action": "play_managed_preference",
    }
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    monkeypatch.setattr(led, "_require_commercial_runtime_loopback", lambda _request: None)
    client, app = _client(tmp_path)
    params = {
        "token": "runtime-token-with-enough-entropy",
        "game": "mslug",
        "system": "MAME",
    }

    started = client.get(
        "/api/local/led/blinky/runtime/game-start",
        params=params,
    )
    assert started.status_code == 200
    assert manager.calls == [
        (
            "play",
            f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax",
            {"no_clear": True, "managed_asset_sha256": "b" * 64},
        )
    ]
    assert app.state.blinky_managed_runtime_animation["preference_id"] == (
        "design_game_test"
    )

    stopped = client.get(
        "/api/local/led/blinky/runtime/game-quit",
        params={"token": params["token"]},
    )
    assert stopped.status_code == 200
    assert manager.calls[-1] == ("stop", {"no_clear": True})

    stopped_again = client.get(
        "/api/local/led/blinky/runtime/game-quit",
        params={"token": params["token"]},
    )
    assert stopped_again.status_code == 200
    assert stopped_again.json()["hardware_action"] is None
    assert manager.calls.count(("stop", {"no_clear": True})) == 1


def test_runtime_start_stops_unowned_effect_when_ownership_persistence_fails(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.ownership_error = "runtime state unavailable"
    coordinator.start_result = {
        "schema_version": 1,
        "status": "resolved",
        "preference_id": "design_game_test",
        "animation_relative_path": (
            f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax"
        ),
        "animation_sha256": "b" * 64,
        "hardware_action": "play_managed_preference",
    }
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    monkeypatch.setattr(
        led,
        "_require_commercial_runtime_loopback",
        lambda _request: None,
    )
    client, app = _client(tmp_path)

    response = client.get(
        "/api/local/led/blinky/runtime/game-start",
        params={
            "token": "runtime-token-with-enough-entropy",
            "game": "mslug",
            "system": "MAME",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"]["cleanup"]["success"] is True
    assert manager.calls == [
        (
            "play",
            f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax",
            {"no_clear": True, "managed_asset_sha256": "b" * 64},
        ),
        ("stop", {"no_clear": True}),
    ]
    assert not hasattr(app.state, "blinky_managed_runtime_animation")
    assert not any(call[0] in {"all_off", "clear"} for call in manager.calls)


def test_runtime_quit_honors_service_owned_animation_after_process_reload(
    tmp_path,
    monkeypatch,
):
    coordinator = _Coordinator()
    coordinator.runtime_game_quit = lambda _token: {
        "schema_version": 1,
        "status": "authorized",
        "animation_relative_path": (
            f"lwa/ArcadeAssistant/aa_{'b' * 24}.lwax"
        ),
        "animation_sha256": "b" * 64,
        "hardware_action": "stop_managed_preference",
    }
    manager = _Manager()
    _patch_services(monkeypatch, coordinator, manager)
    monkeypatch.setattr(led, "_require_commercial_runtime_loopback", lambda _request: None)
    client, _app = _client(tmp_path)

    response = client.get(
        "/api/local/led/blinky/runtime/game-quit",
        params={"token": "runtime-token-with-enough-entropy"},
    )

    assert response.status_code == 200
    assert manager.calls == [("stop", {"no_clear": True})]


def test_activation_target_uses_global_exact_and_current_reviewed_precedence():
    global_activation = {
        "scope": {"kind": "global", "id": "global", "label": "Default"},
        "publication_targets": [
            {
                "lane": "OTHER",
                "rom": "DEFAULT",
                "title": "Default",
                "emulator": "OTHER",
            },
            {
                "lane": "MAME",
                "rom": "DEFAULT",
                "title": "Default",
                "emulator": "MAME",
            },
        ],
    }
    assert led._commercial_activation_target(
        global_activation,
        {"current_game": "ignored"},
    )["lane"] == "MAME"

    family_activation = {
        "scope": {"kind": "family", "id": "neo_geo", "label": "Neo Geo"},
        "publication_targets": [
            {
                "lane": "MAME",
                "rom": "mslug",
                "title": "Metal Slug",
                "emulator": "MAME",
            },
            {
                "lane": "MAME",
                "rom": "kof98",
                "title": "The King of Fighters '98",
                "emulator": "MAME",
            },
        ],
    }
    assert led._commercial_activation_target(
        family_activation,
        {"current_selection": {"rom": "mslug", "emulator": "MAME"}},
    )["rom"] == "mslug"
    assert led._commercial_activation_target(
        family_activation,
        {},
    )["rom"] == "kof98"


def test_game_target_is_grounded_through_launchbox_metadata(tmp_path, monkeypatch):
    game = SimpleNamespace(
        id="59979116-35d4-4384-95f9-4e07799696e6",
        title="Metal Slug",
        platform="Arcade MAME",
        application_path=r"W:\ROMs\MAME\mslug.zip",
        rom_path=r"W:\ROMs\MAME\mslug.zip",
        emulator_id="mame",
    )
    monkeypatch.setattr(
        led.parser,
        "get_game_by_id",
        lambda game_id: game if game_id == game.id else None,
    )

    targets = led._resolve_commercial_publication_targets(
        tmp_path,
        {"kind": "game", "id": game.id, "label": "untrusted"},
    )

    assert targets == [
        {
            "lane": "MAME",
            "rom": "mslug",
            "title": "Metal Slug",
            "emulator": "MAME",
        }
    ]


def test_grounded_scope_rejects_untrusted_id_and_restores_catalog_label(
    tmp_path,
    monkeypatch,
):
    game = SimpleNamespace(
        id="59979116-35d4-4384-95f9-4e07799696e6",
        title="Metal Slug",
    )
    monkeypatch.setattr(
        led.parser,
        "get_game_by_id",
        lambda game_id: game if game_id == game.id else None,
    )
    proposal = {
        "schema_version": 2,
        "preference_id": "design_game_59979116_35d4_4384_95f9_4e07799696e6",
        "scope": {"kind": "game", "id": game.id, "label": "Injected label"},
        "draft_digest": "0" * 64,
        "draft": {},
    }

    grounded = led._ground_commercial_proposal(tmp_path, proposal)

    assert grounded["scope"]["label"] == "Metal Slug"
    assert proposal["scope"]["label"] == "Injected label"
    with pytest.raises(CommercialPreferenceError):
        led._ground_commercial_proposal(
            tmp_path,
            {**proposal, "preference_id": "attacker_selected"},
        )


def test_neo_geo_family_uses_installed_catalog_not_abstract_numbers(
    tmp_path,
    monkeypatch,
):
    class FakeNaturalFit:
        def __init__(self, _root):
            pass

        def _neo_geo_catalog(self):
            return [
                {"rom": "mslug", "title": "Metal Slug"},
                {"rom": "kof98", "title": "The King of Fighters '98"},
            ]

    monkeypatch.setattr(led, "NaturalFitService", FakeNaturalFit)

    targets = led._resolve_commercial_publication_targets(
        tmp_path,
        {"kind": "family", "id": "neo_geo", "label": "Neo Geo games"},
    )

    assert targets == [
        {
            "lane": "MAME",
            "rom": "kof98",
            "title": "The King of Fighters '98",
            "emulator": "MAME",
        },
        {
            "lane": "MAME",
            "rom": "mslug",
            "title": "Metal Slug",
            "emulator": "MAME",
        },
    ]
