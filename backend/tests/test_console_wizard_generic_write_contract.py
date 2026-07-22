from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import console_wizard


class _PreviewManager:
    def __init__(self, path: str = "qt-config.ini") -> None:
        self.path = path

    def get_controller_config_preview(self, emulator: str):
        return {
            "emulator": emulator,
            "status": "ready",
            "path": self.path,
            "entries": [{"key": "player_0_a", "value": "old"}],
            "write_support": True,
        }


def _client(tmp_path: Path, monkeypatch) -> tuple[TestClient, Path]:
    target = tmp_path / "qt-config.ini"
    target.write_bytes(b"[Controls]\r\nplayer_0_a = old\r\n")
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": ["qt-config.ini"]}
    app.include_router(console_wizard.router, prefix="/api")
    monkeypatch.setattr(console_wizard, "_manager", lambda _request: _PreviewManager())
    return TestClient(app), target


STATE_HEADERS = {
    "x-scope": "state",
    "x-panel": "console-wizard",
    "x-wiz-mode": "chat",
}
CONFIG_HEADERS = {
    "x-scope": "config",
    "x-panel": "console-wizard",
    "x-wiz-mode": "chat",
}


def _preview(client: TestClient, emulator: str = "yuzu") -> str:
    response = client.get(
        f"/api/local/console_wizard/controller-config-preview/{emulator}",
        headers=STATE_HEADERS,
    )
    assert response.status_code == 200
    token = response.json().get("preview_id")
    assert token
    return token


def test_generic_apply_requires_explicit_confirmation_and_fresh_preview(tmp_path: Path, monkeypatch) -> None:
    client, target = _client(tmp_path, monkeypatch)
    token = _preview(client)

    unconfirmed = client.post(
        "/api/local/console_wizard/controller-config-apply/yuzu",
        headers=CONFIG_HEADERS,
        json={"patch": {"player_0_a": "new"}, "preview_id": token},
    )
    assert unconfirmed.status_code == 400

    target.write_bytes(b"[Controls]\r\nplayer_0_a = changed-elsewhere\r\n")
    stale = client.post(
        "/api/local/console_wizard/controller-config-apply/yuzu",
        headers=CONFIG_HEADERS,
        json={"patch": {"player_0_a": "new"}, "preview_id": token, "confirmed": True},
    )
    assert stale.status_code == 409
    assert "changed after preview" in stale.json()["detail"]


def test_generic_apply_and_restore_use_single_use_hash_bound_tokens(tmp_path: Path, monkeypatch) -> None:
    client, target = _client(tmp_path, monkeypatch)
    original = target.read_bytes()
    token = _preview(client)

    applied = client.post(
        "/api/local/console_wizard/controller-config-apply/yuzu",
        headers=CONFIG_HEADERS,
        json={"patch": {"player_0_a": "new"}, "preview_id": token, "confirmed": True},
    )
    assert applied.status_code == 200
    payload = applied.json()
    assert payload["status"] == "applied"
    assert payload["transactional"] is True
    restore_token = payload.get("restore_preview_id")
    assert restore_token

    replay = client.post(
        "/api/local/console_wizard/controller-config-apply/yuzu",
        headers=CONFIG_HEADERS,
        json={"patch": {"player_0_a": "again"}, "preview_id": token, "confirmed": True},
    )
    assert replay.status_code == 409

    restored = client.post(
        "/api/local/console_wizard/controller-config-restore/yuzu",
        headers=CONFIG_HEADERS,
        json={"preview_id": restore_token, "confirmed": True},
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "restored"
    assert target.read_bytes() == original


def test_generic_voice_write_fails_before_preview_lookup(tmp_path: Path, monkeypatch) -> None:
    client, target = _client(tmp_path, monkeypatch)
    original = target.read_bytes()
    headers = {**CONFIG_HEADERS, "x-turn-mode": "voice"}

    response = client.post(
        "/api/local/console_wizard/controller-config-apply/yuzu",
        headers=headers,
        json={"patch": {"player_0_a": "new"}, "preview_id": "not-a-token", "confirmed": True},
    )

    assert response.status_code == 403
    assert target.read_bytes() == original


def test_generic_preview_rejects_expired_and_mismatched_tokens(tmp_path: Path, monkeypatch) -> None:
    client, _target = _client(tmp_path, monkeypatch)
    expired_token = _preview(client)
    console_wizard._generic_preview_tokens[expired_token]["expires_at"] = 0

    expired = client.post(
        "/api/local/console_wizard/controller-config-apply/yuzu",
        headers=CONFIG_HEADERS,
        json={"patch": {"player_0_a": "new"}, "preview_id": expired_token, "confirmed": True},
    )
    assert expired.status_code == 409
    assert "expired" in expired.json()["detail"].lower()

    mismatched_token = _preview(client)
    mismatched = client.post(
        "/api/local/console_wizard/controller-config-apply/rpcs3",
        headers=CONFIG_HEADERS,
        json={"patch": {"player_0_a": "new"}, "preview_id": mismatched_token, "confirmed": True},
    )
    assert mismatched.status_code == 409
    assert "does not match" in mismatched.json()["detail"]
