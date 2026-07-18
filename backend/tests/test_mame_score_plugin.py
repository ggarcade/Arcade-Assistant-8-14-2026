from pathlib import Path

from backend.services.mame_score_plugin import (
    audit_mame_score_plugins,
    ensure_mame_score_plugins,
)


def _make_mame(root: Path, name: str) -> Path:
    mame = root / "Emulators" / name
    mame.mkdir(parents=True)
    (mame / "mame.exe").write_bytes(b"")
    (mame / "mame.ini").write_text("plugins                   1\n", encoding="utf-8")
    return mame


def test_audit_reports_missing_plugin_for_both_mame_variants(tmp_path):
    _make_mame(tmp_path, "MAME")
    _make_mame(tmp_path, "MAME Gamepad")

    status = audit_mame_score_plugins(tmp_path)

    assert status["status"] == "degraded"
    assert status["installation_count"] == 2
    assert status["ready_count"] == 0
    assert status["all_ready"] is False


def test_ensure_installs_current_output_path_in_both_mame_variants(tmp_path):
    _make_mame(tmp_path, "MAME")
    _make_mame(tmp_path, "MAME Gamepad")

    status = ensure_mame_score_plugins(tmp_path)

    assert status["status"] == "ready"
    assert status["all_ready"] is True
    assert status["ready_count"] == 2
    root_posix = str(tmp_path).replace("\\", "/")
    expected = f"{root_posix}/.aa/state/scorekeeper/mame_scores.json"
    for installation in status["installations"]:
        init_path = Path(installation["path"]) / "plugins" / "arcade_assistant_scores" / "init.lua"
        assert expected in init_path.read_text(encoding="utf-8")
        assert installation["source_current"] is True
        assert installation["stale_files"] == []


def test_ensure_refreshes_stale_plugin_source(tmp_path):
    mame = _make_mame(tmp_path, "MAME")
    initial = ensure_mame_score_plugins(tmp_path)
    assert initial["all_ready"] is True

    installed_init = mame / "plugins" / "arcade_assistant_scores" / "init.lua"
    installed_init.write_text(
        installed_init.read_text(encoding="utf-8") + "\n-- stale copy\n",
        encoding="utf-8",
    )

    stale = audit_mame_score_plugins(tmp_path)
    assert stale["all_ready"] is False
    assert stale["installations"][0]["source_current"] is False
    assert stale["installations"][0]["stale_files"] == ["init.lua"]

    refreshed = ensure_mame_score_plugins(tmp_path)
    assert refreshed["all_ready"] is True
    assert refreshed["actions"][0]["action"] == "installed"
    assert "-- stale copy" not in installed_init.read_text(encoding="utf-8")
