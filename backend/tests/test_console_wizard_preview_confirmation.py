from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console, console_wizard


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
