from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_run_backend_writes_to_operator_backend_log() -> None:
    """The minimized backend launcher must leave a durable crash trail."""
    script = (REPO_ROOT / "scripts" / "run-backend.bat").read_text(encoding="utf-8")

    assert 'set "AA_BACKEND_LOG_DIR=%AA_IDENTITY_ROOT%\\.aa\\logs"' in script
    assert 'set "AA_BACKEND_LOG=%AA_BACKEND_LOG_DIR%\\backend.log"' in script
    assert '>>"%AA_BACKEND_LOG%" echo [%DATE% %TIME%] Starting backend' in script
    assert 'start_backend.ps1" >>"%AA_BACKEND_LOG%" 2>&1' in script
    assert "Backend exited with code" in script
