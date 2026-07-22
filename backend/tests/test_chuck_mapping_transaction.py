import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import controller
from backend.services import chuck_transaction
from backend.services.controller_baseline import ControllerBaselineError


def _client(root):
    app = FastAPI()
    app.state.drive_root = root
    app.state.manifest = {"sanctioned_paths": ["config", ".aa", "state"]}
    app.state.backup_on_write = True
    app.state.writes_allowed = True
    app.include_router(controller.router, prefix="/api/local/controller")
    return TestClient(app)


def _headers(scope="state", mode="chat"):
    return {
        "x-scope": scope,
        "x-panel": "controller-chuck",
        "x-turn-mode": mode,
        "x-device-id": "fixture-cabinet",
    }


def _seed(root):
    mapping = {
        "version": "3.0",
        "schema_version": "controller_chuck.mapping.v3",
        "player_mode": "2p",
        "board": {"vid": "0x045e", "pid": "0x028e", "name": "PactoTech 2000T"},
        "mappings": {
            "p1.button1": {"pin": 1, "type": "button", "keycode": "XINPUT_0_A"},
        },
    }
    path = root / "config" / "mappings" / "controls.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    (path.parent / "factory-default.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    return path


def _request_payload():
    return {
        "mappings": {
            "mappings": {
                "p1.button2": {
                    "pin": 2,
                    "type": "button",
                    "keycode": "XINPUT_0_B",
                    "learned": True,
                }
            },
            "board": {"vid": "0x045e", "pid": "0x028e", "name": "PactoTech 2000T"},
            "player_mode": "2p",
            "schema_version": "controller_chuck.mapping.v3",
        }
    }


def test_mapping_apply_requires_matching_one_time_preview_and_writes_audit(tmp_path, monkeypatch):
    path = _seed(tmp_path)
    original = path.read_bytes()
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    client = _client(tmp_path)
    request = _request_payload()

    preview = client.post("/api/local/controller/mapping/preview", headers=_headers(), json=request)
    assert preview.status_code == 200
    token = preview.json()["preview_id"]

    unconfirmed = client.post(
        "/api/local/controller/mapping/apply",
        headers=_headers("config"),
        json={**request, "preview_id": token},
    )
    assert unconfirmed.status_code == 409
    assert path.read_bytes() == original

    applied = client.post(
        "/api/local/controller/mapping/apply",
        headers=_headers("config"),
        json={**request, "preview_id": token, "confirmed": True},
    )
    assert applied.status_code == 200
    body = applied.json()
    assert body["file_check"]["verified"] is True
    assert body["transaction"]["readback_verified"] is True
    assert json.loads(path.read_text(encoding="utf-8"))["mappings"]["p1.button2"]["keycode"] == "XINPUT_0_B"
    assert list((tmp_path / ".aa" / "backups" / "chuck").glob("*controls.json"))
    assert (tmp_path / ".aa" / "logs" / "audit" / "changes.jsonl").exists()

    replay = client.post(
        "/api/local/controller/mapping/apply",
        headers=_headers("config"),
        json={**request, "preview_id": token, "confirmed": True},
    )
    assert replay.status_code == 409


def test_mapping_stale_preview_and_audit_failure_leave_original_bytes(tmp_path, monkeypatch):
    path = _seed(tmp_path)
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    client = _client(tmp_path)
    request = _request_payload()

    preview = client.post("/api/local/controller/mapping/preview", headers=_headers(), json=request).json()
    external = b'{"external": true}'
    path.write_bytes(external)
    stale = client.post(
        "/api/local/controller/mapping/apply",
        headers=_headers("config"),
        json={**request, "preview_id": preview["preview_id"], "confirmed": True},
    )
    assert stale.status_code == 409
    assert path.read_bytes() == external

    _seed(tmp_path)
    original = path.read_bytes()
    preview = client.post("/api/local/controller/mapping/preview", headers=_headers(), json=request).json()

    def fail_audit(_entry, **_kwargs):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(chuck_transaction.audit_log, "append_strict", fail_audit)
    failed = client.post(
        "/api/local/controller/mapping/apply",
        headers=_headers("config"),
        json={**request, "preview_id": preview["preview_id"], "confirmed": True},
    )
    assert failed.status_code == 409
    assert "rolled back" in failed.json()["detail"]
    assert path.read_bytes() == original


def test_voice_mapping_apply_fails_before_preview_lookup(tmp_path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    response = _client(tmp_path).post(
        "/api/local/controller/mapping/apply",
        headers=_headers("config", "voice"),
        json={**_request_payload(), "preview_id": "missing", "confirmed": True},
    )
    assert response.status_code == 403


def test_mapping_preview_remains_available_when_legacy_baseline_is_missing(tmp_path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))

    def missing_baseline(_drive_root):
        raise ControllerBaselineError("baseline not initialized")

    monkeypatch.setattr(controller, "load_controller_baseline", missing_baseline)
    response = _client(tmp_path).post(
        "/api/local/controller/mapping/preview",
        headers=_headers(),
        json=_request_payload(),
    )

    assert response.status_code == 200
    assert response.json()["cascade_preview"] is None
    assert response.json()["preview_id"].startswith("chuckmap_")
