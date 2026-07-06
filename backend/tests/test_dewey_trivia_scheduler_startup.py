import logging


def test_dewey_trivia_refresh_env_defaults_on(monkeypatch):
    from backend.services.dewey import trivia_scheduler

    monkeypatch.delenv("DEWEY_TRIVIA_REFRESH_ENABLED", raising=False)
    monkeypatch.delenv("AA_AUTO_TRIVIA", raising=False)

    assert trivia_scheduler._auto_trivia_enabled_from_env() is True


def test_dewey_trivia_refresh_env_primary_disables_over_legacy(monkeypatch):
    from backend.services.dewey import trivia_scheduler

    monkeypatch.setenv("DEWEY_TRIVIA_REFRESH_ENABLED", "0")
    monkeypatch.setenv("AA_AUTO_TRIVIA", "1")

    assert trivia_scheduler._auto_trivia_enabled_from_env() is False


def test_dewey_trivia_refresh_env_uses_legacy_fallback(monkeypatch):
    from backend.services.dewey import trivia_scheduler

    monkeypatch.delenv("DEWEY_TRIVIA_REFRESH_ENABLED", raising=False)
    monkeypatch.setenv("AA_AUTO_TRIVIA", "0")

    assert trivia_scheduler._auto_trivia_enabled_from_env() is False


class _FakeScheduler:
    def __init__(self, *, enabled=True, fail=False):
        self.enabled = enabled
        self.fail = fail
        self.running = False

    def start(self):
        if self.fail:
            raise RuntimeError("scheduler boom")
        if self.enabled:
            self.running = True

    def get_status(self):
        return {"enabled": self.enabled, "running": self.running}


def test_startup_helper_starts_enabled_scheduler(monkeypatch, capsys):
    from backend import app as app_module
    from backend.services.dewey import trivia_scheduler

    fake = _FakeScheduler(enabled=True)
    monkeypatch.setattr(trivia_scheduler, "get_trivia_scheduler", lambda: fake)

    app_module._start_dewey_trivia_scheduler()

    assert fake.running is True
    assert "Trivia auto-update scheduler started" in capsys.readouterr().out


def test_startup_helper_respects_disabled_scheduler(monkeypatch, capsys):
    from backend import app as app_module
    from backend.services.dewey import trivia_scheduler

    fake = _FakeScheduler(enabled=False)
    monkeypatch.setattr(trivia_scheduler, "get_trivia_scheduler", lambda: fake)

    app_module._start_dewey_trivia_scheduler()

    assert fake.running is False
    assert "Trivia auto-update scheduler disabled by env" in capsys.readouterr().out


def test_startup_helper_logs_failure_without_crashing(monkeypatch, capsys, caplog):
    from backend import app as app_module
    from backend.services.dewey import trivia_scheduler

    fake = _FakeScheduler(enabled=True, fail=True)
    monkeypatch.setattr(trivia_scheduler, "get_trivia_scheduler", lambda: fake)
    caplog.set_level(logging.WARNING, logger="aa.startup")

    app_module._start_dewey_trivia_scheduler()

    assert "WARNING: Trivia scheduler not started: scheduler boom" in capsys.readouterr().out
    assert "Trivia scheduler not started; continuing backend startup" in caplog.text
