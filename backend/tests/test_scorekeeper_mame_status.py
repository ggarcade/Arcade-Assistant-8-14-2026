from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers.scorekeeper import router as scorekeeper_router
from backend.services import hiscore_watcher


def test_mame_status_reports_matrix_backed_rom_status(tmp_path, monkeypatch):
    monkeypatch.setattr(hiscore_watcher, "_watcher", None)
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": [".aa/state"]}
    app.include_router(scorekeeper_router, prefix="/api/local/scorekeeper")

    response = TestClient(app).get("/api/local/scorekeeper/mame/status?rom_name=1942")

    assert response.status_code == 200
    data = response.json()
    assert data["rom_name"] == "1942"
    assert data["manual_scoring"] is True
    assert data["hi2txt_post_game_status"] == "partial"
    assert data["v1_status"] != "proven"
    assert data["proof_date"] is None
    assert data["proof_method"] == "pending cabinet proof"
    assert data["source_of_truth"] == "configs/scorekeeper/mame_supported_games.json"
    assert data["score_count"] == 0


def test_mame_status_defaults_unknown_rom_to_manual_only(tmp_path, monkeypatch):
    monkeypatch.setattr(hiscore_watcher, "_watcher", None)
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": [".aa/state"]}
    app.include_router(scorekeeper_router, prefix="/api/local/scorekeeper")

    response = TestClient(app).get("/api/local/scorekeeper/mame/status?rom_name=notmapped")

    assert response.status_code == 200
    data = response.json()
    assert data["rom_name"] == "notmapped"
    assert data["manual_scoring"] is True
    assert data["hi2txt_post_game_status"] == "unproven"
    assert data["lua_live_status"] == "unproven"
    assert data["v1_status"] == "unsupported"
    assert "automatic capture unsupported" in data["ui_label"].lower()


def test_mame_readiness_consolidates_sam_truth(tmp_path, monkeypatch):
    monkeypatch.setattr(hiscore_watcher, "_watcher", None)
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": [".aa/state"]}
    app.include_router(scorekeeper_router, prefix="/api/local/scorekeeper")

    response = TestClient(app).get("/api/local/scorekeeper/mame/readiness?rom_name=1942")

    assert response.status_code == 200
    data = response.json()
    assert data["runtime"] == "mame"
    assert data["status"] in {"ready", "degraded", "blocked"}
    assert data["manual_fallback"] is True
    assert data["watcher"]["available"] is True
    assert data["hi2txt"]["path"].endswith("hi2txt.exe")
    assert data["matrix"]["source_of_truth"] == "configs/scorekeeper/mame_supported_games.json"
    assert data["matrix"]["requested"]["rom"] == "1942"
    assert len(data["missing_dirs"]) == 4
    assert data["live"]["synced_rom_count"] == 0
    assert data["live"]["fresh"] is False
    assert data["live"]["status"] == "not_installed"
    assert data["plugin"]["all_ready"] is False
    assert data["status"] == "degraded"
    assert any(
        warning.startswith("No automatic MAME capture row")
        for warning in data["warnings"]
    )


def test_mame_status_exposes_missing_hiscore_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(hiscore_watcher, "_watcher", None)
    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": [".aa/state"]}
    app.include_router(scorekeeper_router, prefix="/api/local/scorekeeper")

    response = TestClient(app).get("/api/local/scorekeeper/mame/status")

    assert response.status_code == 200
    data = response.json()
    assert len(data["hiscore_dirs_configured"]) == 4
    assert data["hiscore_dirs"] == []
    assert len(data["hiscore_dirs_missing"]) == 4
