import logging


def test_health_probe_access_filter_drops_only_successful_health_checks():
    from backend import app as app_module

    health_200 = logging.makeLogRecord({"msg": '127.0.0.1:1 - "GET /health HTTP/1.1" 200 OK'})
    health_200_bare = logging.makeLogRecord({"msg": '127.0.0.1:1 - "GET /health HTTP/1.1" 200'})
    health_503 = logging.makeLogRecord({"msg": '127.0.0.1:1 - "GET /health HTTP/1.1" 503 Service Unavailable'})
    healthz_204 = logging.makeLogRecord({"msg": '127.0.0.1:1 - "GET /healthz HTTP/1.1" 204 No Content'})
    other_200 = logging.makeLogRecord({"msg": '127.0.0.1:1 - "GET /api/launchbox/games HTTP/1.1" 200 OK'})

    assert app_module._HEALTH_PROBE_ACCESS_FILTER.filter(health_200) is False
    assert app_module._HEALTH_PROBE_ACCESS_FILTER.filter(health_200_bare) is False
    assert app_module._HEALTH_PROBE_ACCESS_FILTER.filter(health_503) is True
    assert app_module._HEALTH_PROBE_ACCESS_FILTER.filter(healthz_204) is False
    assert app_module._HEALTH_PROBE_ACCESS_FILTER.filter(other_200) is True


def test_install_health_probe_access_filter_is_idempotent(monkeypatch):
    from backend import app as app_module

    access_logger = logging.Logger("uvicorn.access")
    handler = logging.StreamHandler()
    access_logger.addHandler(handler)
    original_get_logger = app_module._logging.getLogger

    monkeypatch.setattr(
        app_module._logging,
        "getLogger",
        lambda name=None: access_logger if name == "uvicorn.access" else original_get_logger(name),
    )

    app_module._install_health_probe_access_filter()
    app_module._install_health_probe_access_filter()

    logger_filters = [f for f in access_logger.filters if isinstance(f, app_module._HealthProbeAccessFilter)]
    handler_filters = [f for f in handler.filters if isinstance(f, app_module._HealthProbeAccessFilter)]

    assert len(logger_filters) == 1
    assert len(handler_filters) == 1
