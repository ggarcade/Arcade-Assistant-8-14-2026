from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_run_backend_writes_to_operator_backend_log() -> None:
    """The minimized backend launcher must leave a durable crash trail."""
    wrapper = (REPO_ROOT / "scripts" / "run-backend.bat").read_text(encoding="utf-8")
    launcher = (REPO_ROOT / "start_backend.ps1").read_text(encoding="utf-8")

    assert 'set "AA_BACKEND_EXIT_MARKER=%AA_DRIVE_ROOT%.aa\\logs\\backend.exit"' in wrapper
    assert 'start_backend.ps1"' in wrapper
    assert '$BackendLogDir = Join-Path $env:AA_DRIVE_ROOT ".aa\\logs"' in launcher
    assert '$BackendLog = Join-Path $BackendLogDir "backend.log"' in launcher
    assert "Start-Transcript -Path $BackendLog -Append" in launcher
    assert "Stop-Transcript" in launcher
