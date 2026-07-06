import logging
from unittest.mock import Mock

from backend.services.launchbox_plugin_client import LaunchBoxPluginClient, LaunchBoxPluginError


class _JsonResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _expire_health_cache(client: LaunchBoxPluginClient) -> None:
    client._health_cache_time = 0


def test_health_check_logs_first_offline_then_debug(caplog):
    client = LaunchBoxPluginClient(base_url="http://plugin.test", timeout=1)
    client._request_with_retry = Mock(side_effect=LaunchBoxPluginError("offline"))

    caplog.set_level(logging.DEBUG, logger="backend.services.launchbox_plugin_client")

    assert client.health_check() is False
    _expire_health_cache(client)
    assert client.health_check() is False

    messages = [record.getMessage() for record in caplog.records]
    assert sum("Plugin offline (this is normal when LaunchBox is closed)" in msg for msg in messages) == 1
    assert any("Plugin still offline" in msg for msg in messages)
    assert not any("Plugin health check failed" in msg for msg in messages)


def test_health_check_logs_recovery_and_resets_offline_state(caplog):
    client = LaunchBoxPluginClient(base_url="http://plugin.test", timeout=1)
    client._request_with_retry = Mock(side_effect=[
        LaunchBoxPluginError("offline"),
        _JsonResponse({"available": True, "version": "1.2.3"}),
    ])

    caplog.set_level(logging.INFO, logger="backend.services.launchbox_plugin_client")

    assert client.health_check() is False
    assert client._offline_logged is True

    _expire_health_cache(client)
    assert client.health_check() is True

    messages = [record.getMessage() for record in caplog.records]
    assert any("Plugin is back online" in msg for msg in messages)
    assert client._offline_logged is False
