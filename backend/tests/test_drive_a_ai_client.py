from unittest.mock import Mock

import pytest
import requests

from backend.services import drive_a_ai_client
from backend.services.drive_a_ai_client import (
    PanelConfigNotFound,
    PanelDisabled,
    SecureAIClient,
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "publishable-key")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "scoped-device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )
    SecureAIClient._panel_config_cache = {}
    return SecureAIClient()


def test_proxy_headers_use_scoped_cabinet_auth(client):
    headers = client._proxy_headers()

    assert headers == {
        "Content-Type": "application/json",
        "apikey": "publishable-key",
        "x-device-id": "cabinet-under-test",
        "x-device-token": "scoped-device-token",
    }


def test_query_panel_config_uses_cabinet_api(client, monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {
        "config": {
            "panel": "dewey",
            "cabinet_id": "cabinet-under-test",
            "provider": "gemini",
            "enabled": True,
        }
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", post)

    resolved = client._query_panel_config("dewey", "cabinet-under-test")

    assert resolved["provider"] == "gemini"
    post.assert_called_once_with(
        "https://example.supabase.co/functions/v1/cabinet-api",
        headers=client._proxy_headers(),
        json={"action": "panel_config", "panel": "dewey"},
        timeout=15,
    )


def test_resolver_returns_cabinet_override_when_present(client):
    client._query_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": "cab-1",
            "provider": "openai",
            "enabled": True,
        }
    )

    resolved = client._resolve_panel_config("dewey", "cab-1")

    assert resolved["provider"] == "openai"
    client._query_panel_config.assert_called_once_with("dewey", "cab-1")


def test_resolver_falls_back_to_fleet_default_when_no_override(client):
    client._query_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": None,
            "provider": "gemini",
            "enabled": True,
        }
    )

    resolved = client._resolve_panel_config("dewey", "cab-2")

    assert resolved["provider"] == "gemini"
    client._query_panel_config.assert_called_once_with("dewey", "cab-2")


def test_resolver_raises_panel_config_not_found_when_neither_exists(client):
    client._query_panel_config = Mock(return_value=None)

    with pytest.raises(PanelConfigNotFound):
        client._resolve_panel_config("dewey", "cab-3")

    client._query_panel_config.assert_called_once_with("dewey", "cab-3")


def test_resolver_caches_result(client):
    client._query_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": None,
            "provider": "gemini",
            "enabled": True,
        }
    )

    first = client._resolve_panel_config("dewey", "cab-4")
    second = client._resolve_panel_config("dewey", "cab-4")

    assert first == second
    client._query_panel_config.assert_called_once_with("dewey", "cab-4")


def test_resolver_invalidate_cache_forces_requery(client):
    client._query_panel_config = Mock(
        side_effect=[
            {
                "panel": "dewey",
                "cabinet_id": None,
                "provider": "gemini",
                "enabled": True,
            },
            {
                "panel": "dewey",
                "cabinet_id": None,
                "provider": "openai",
                "enabled": True,
            },
        ]
    )

    first = client._resolve_panel_config("dewey", "cab-5")
    client.invalidate_cache("dewey", None)
    second = client._resolve_panel_config("dewey", "cab-5")

    assert first["provider"] == "gemini"
    assert second["provider"] == "openai"
    assert client._query_panel_config.call_count == 2


def test_call_ai_raises_panel_disabled_when_enabled_false(client):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": "cab-disabled",
            "provider": "gemini",
            "enabled": False,
        }
    )

    with pytest.raises(PanelDisabled):
        client.call_ai(
            panel="dewey",
            messages=[{"role": "user", "content": "hello"}],
            cabinet_id="cab-disabled",
        )


def test_call_ai_passes_resolved_model_to_proxy(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "blinky",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "enabled": True,
        }
    )

    captured = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"provider": "gemini", "model": "gemini-2.5-flash", "text": "ok"}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["json"] = json
        return FakeResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="blinky",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
        temperature=0.7,
    )

    assert captured["url"].endswith("/functions/v1/gemini-proxy")
    assert captured["json"]["model"] == "gemini-2.5-flash"
    assert captured["json"]["temperature"] == 0.7
    assert result["model"] == "gemini-2.5-flash"


def test_call_ai_omits_deprecated_temperature_for_claude_sonnet_5(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "chuck",
            "cabinet_id": "cab-1",
            "provider": "anthropic",
            "model": "claude-sonnet-5",
            "enabled": True,
        }
    )

    captured = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"model": "claude-sonnet-5", "text": "Chuck online."}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["json"] = json
        return FakeResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="chuck",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
        temperature=0.7,
    )

    assert captured["url"].endswith("/functions/v1/anthropic-proxy")
    assert captured["json"]["model"] == "claude-sonnet-5"
    assert "temperature" not in captured["json"]
    assert result["text"] == "Chuck online."


def test_call_ai_omits_temperature_for_dated_claude_sonnet_5_variant(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "chuck",
            "cabinet_id": "cab-1",
            "provider": "anthropic",
            "model": "claude-sonnet-5-20260115",
            "enabled": True,
        }
    )

    captured = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"model": "claude-sonnet-5-20260115", "text": "Chuck online."}

    def fake_post(url, headers, json, timeout):
        captured["json"] = json
        return FakeResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    client.call_ai(
        panel="chuck",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
        temperature=0.7,
    )

    assert captured["json"]["model"] == "claude-sonnet-5-20260115"
    assert "temperature" not in captured["json"]


def test_call_ai_keeps_temperature_for_other_anthropic_models(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "chuck",
            "cabinet_id": "cab-1",
            "provider": "anthropic",
            "model": "claude-3-5-haiku-20241022",
            "enabled": True,
        }
    )

    captured = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"model": "claude-3-5-haiku-20241022", "text": "ok"}

    def fake_post(url, headers, json, timeout):
        captured["json"] = json
        return FakeResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    client.call_ai(
        panel="chuck",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
        temperature=0.7,
    )

    assert captured["json"]["temperature"] == 0.7


def test_telemetry_uses_current_supabase_client_signature(monkeypatch):
    supabase = Mock()
    monkeypatch.setattr(drive_a_ai_client, "_supabase", supabase)

    drive_a_ai_client._send_telemetry(
        "cab-1",
        "INFO",
        "AI_CALL",
        "anthropic claude-sonnet-5: 20ms",
        {"panel": "chuck"},
        "chuck",
    )

    supabase.send_telemetry.assert_called_once_with(
        "cab-1",
        "INFO",
        "AI_CALL",
        "anthropic claude-sonnet-5: 20ms",
        {"panel": "chuck"},
    )


def test_call_ai_retries_fallback_provider_on_rate_limit(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "blinky",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": "gemini-2.0-flash",
            "fallback_provider": "anthropic",
            "fallback_model": "claude-3-5-haiku-20241022",
            "enabled": True,
        }
    )

    calls = []

    class RateLimitedResponse:
        status_code = 429
        ok = False
        text = "rate limited"

        def json(self):
            return {"error": "rate_limited"}

        def raise_for_status(self):
            raise requests.HTTPError("429 rate limited")

    class FallbackSuccessResponse:
        status_code = 200
        ok = True

        def json(self):
            return {
                "provider": "anthropic",
                "model": "claude-3-5-haiku-20241022",
                "text": "fallback ok",
            }

    def fake_post(url, headers, json, timeout):
        calls.append((url, json))
        if url.endswith("/functions/v1/gemini-proxy"):
            return RateLimitedResponse()
        return FallbackSuccessResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="blinky",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
    )

    assert len(calls) == 2
    assert calls[0][0].endswith("/functions/v1/gemini-proxy")
    assert calls[0][1]["model"] == "gemini-2.0-flash"
    assert calls[1][0].endswith("/functions/v1/anthropic-proxy")
    assert calls[1][1]["model"] == "claude-3-5-haiku-20241022"
    assert result["provider"] == "anthropic"
    assert result["model"] == "claude-3-5-haiku-20241022"


def test_call_ai_omits_noncanonical_fallback_model_label(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "blinky",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": "gemini-2.0-flash",
            "fallback_provider": "anthropic",
            "fallback_model": "Haiku 3.5",
            "enabled": True,
        }
    )

    calls = []

    class RateLimitedResponse:
        status_code = 429
        ok = False
        text = "rate limited"

        def json(self):
            return {"error": "rate_limited"}

        def raise_for_status(self):
            raise requests.HTTPError("429 rate limited")

    class FallbackSuccessResponse:
        status_code = 200
        ok = True

        def json(self):
            return {
                "provider": "anthropic",
                "model": "claude-3-5-sonnet-20241022",
                "text": "fallback ok",
            }

    def fake_post(url, headers, json, timeout):
        calls.append((url, json))
        if url.endswith("/functions/v1/gemini-proxy"):
            return RateLimitedResponse()
        return FallbackSuccessResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="blinky",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
    )

    assert len(calls) == 2
    assert calls[1][0].endswith("/functions/v1/anthropic-proxy")
    assert "model" not in calls[1][1]
    assert result["provider"] == "anthropic"
    assert result["model"] == "claude-3-5-sonnet-20241022"
