from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from backend.services.ai_config import GEMINI_MODEL
from backend.services.drive_a_ai_client import (
    PanelConfigNotFound,
    PanelDisabled,
    SecureAIClient,
)

LEGACY_SERVICE_JWT = "eyJservice.payload.signature"
OPAQUE_SERVICE_KEY = "sb_secret_test_key"
SUPABASE_ANON_JWT = "eyJanon.payload.signature"


class FakeQuery:
    def __init__(self, response_data, log):
        self._response_data = response_data
        self._log = log
        self._filters = []

    def select(self, *args, **kwargs):
        return self

    def eq(self, column, value):
        self._filters.append(("eq", column, value))
        return self

    def is_(self, column, value):
        self._filters.append(("is_", column, value))
        return self

    def limit(self, value):
        self._filters.append(("limit", value))
        return self

    def execute(self):
        self._log.append(list(self._filters))
        return SimpleNamespace(data=self._response_data)


class FakeSupabase:
    def __init__(self, responses):
        self._responses = list(responses)
        self.query_log = []

    def table(self, name):
        assert name == "panel_config"
        response_data = self._responses.pop(0)
        return FakeQuery(response_data, self.query_log)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", LEGACY_SERVICE_JWT)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )
    SecureAIClient._panel_config_cache = {}
    return SecureAIClient()


def test_proxy_headers_use_legacy_service_jwt(client):
    headers = client._proxy_headers()

    assert headers["Authorization"] == f"Bearer {LEGACY_SERVICE_JWT}"
    assert headers["apikey"] == LEGACY_SERVICE_JWT
    assert headers["Content-Type"] == "application/json"
    assert headers["x-device-id"] == "cabinet-under-test"


def test_proxy_headers_use_opaque_service_key_with_anon_bearer(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", OPAQUE_SERVICE_KEY)
    monkeypatch.setenv("SUPABASE_ANON_KEY", SUPABASE_ANON_JWT)
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )

    headers = SecureAIClient()._proxy_headers()

    assert headers["Authorization"] == f"Bearer {SUPABASE_ANON_JWT}"
    assert headers["apikey"] == OPAQUE_SERVICE_KEY
    assert headers["Content-Type"] == "application/json"
    assert headers["x-device-id"] == "cabinet-under-test"


def test_proxy_headers_reject_opaque_service_key_without_anon_jwt(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", OPAQUE_SERVICE_KEY)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )

    with pytest.raises(ValueError, match="opaque service keys require SUPABASE_ANON_KEY"):
        SecureAIClient()._proxy_headers()


def test_resolver_returns_cabinet_override_when_present(client):
    fake_supabase = FakeSupabase(
        [[{"panel": "dewey", "cabinet_id": "cab-1", "provider": "openai", "enabled": True}]]
    )
    client._supabase_client = fake_supabase

    resolved = client._resolve_panel_config("dewey", "cab-1")

    assert resolved["provider"] == "openai"
    assert len(fake_supabase.query_log) == 1
    assert ("eq", "cabinet_id", "cab-1") in fake_supabase.query_log[0]


def test_resolver_falls_back_to_fleet_default_when_no_override(client):
    fake_supabase = FakeSupabase(
        [
            [],
            [{"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True}],
        ]
    )
    client._supabase_client = fake_supabase

    resolved = client._resolve_panel_config("dewey", "cab-2")

    assert resolved["provider"] == "gemini"
    assert len(fake_supabase.query_log) == 2
    assert ("is_", "cabinet_id", "null") in fake_supabase.query_log[1]


def test_resolver_uses_dewey_local_fallback_when_neither_exists(client):
    fake_supabase = FakeSupabase([[], []])
    client._supabase_client = fake_supabase

    resolved = client._resolve_panel_config("dewey", "cab-3")

    assert resolved == {
        "provider": "gemini",
        "model": GEMINI_MODEL,
        "enabled": True,
    }
    assert len(fake_supabase.query_log) == 2


def test_resolver_raises_panel_config_not_found_for_non_dewey_panel(client):
    fake_supabase = FakeSupabase([[], []])
    client._supabase_client = fake_supabase

    with pytest.raises(PanelConfigNotFound):
        client._resolve_panel_config("wiz", "cab-3")

    assert len(fake_supabase.query_log) == 2


def test_resolver_caches_result(client):
    fake_supabase = FakeSupabase(
        [
            [],
            [{"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True}],
        ]
    )
    client._supabase_client = fake_supabase

    first = client._resolve_panel_config("dewey", "cab-4")
    second = client._resolve_panel_config("dewey", "cab-4")

    assert first == second
    assert len(fake_supabase.query_log) == 2


def test_resolver_invalidate_cache_forces_requery(client):
    fake_supabase = FakeSupabase(
        [
            [],
            [{"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True}],
            [],
            [{"panel": "dewey", "cabinet_id": None, "provider": "openai", "enabled": True}],
        ]
    )
    client._supabase_client = fake_supabase

    first = client._resolve_panel_config("dewey", "cab-5")
    client.invalidate_cache("dewey", None)
    second = client._resolve_panel_config("dewey", "cab-5")

    assert first["provider"] == "gemini"
    assert second["provider"] == "openai"
    assert len(fake_supabase.query_log) == 4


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
            "model": GEMINI_MODEL,
            "enabled": True,
        }
    )

    captured = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"provider": "gemini", "model": GEMINI_MODEL, "text": "ok"}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return FakeResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="blinky",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
    )

    assert captured["url"].endswith("/functions/v1/gemini-proxy")
    assert captured["headers"]["Authorization"] == f"Bearer {LEGACY_SERVICE_JWT}"
    assert captured["headers"]["apikey"] == LEGACY_SERVICE_JWT
    assert captured["json"]["model"] == GEMINI_MODEL
    assert result["model"] == GEMINI_MODEL


def test_call_ai_sends_opaque_service_key_as_apikey(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", OPAQUE_SERVICE_KEY)
    monkeypatch.setenv("SUPABASE_ANON_KEY", SUPABASE_ANON_JWT)
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )
    client = SecureAIClient()
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": GEMINI_MODEL,
            "enabled": True,
        }
    )

    captured = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"provider": "gemini", "model": GEMINI_MODEL, "text": "ok"}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        return FakeResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="dewey",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
    )

    assert captured["url"].endswith("/functions/v1/gemini-proxy")
    assert captured["headers"]["Authorization"] == f"Bearer {SUPABASE_ANON_JWT}"
    assert captured["headers"]["apikey"] == OPAQUE_SERVICE_KEY
    assert result["model"] == GEMINI_MODEL


def test_call_ai_retries_fallback_provider_on_rate_limit(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "blinky",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": GEMINI_MODEL,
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
    assert calls[0][1]["model"] == GEMINI_MODEL
    assert calls[1][0].endswith("/functions/v1/anthropic-proxy")
    assert calls[1][1]["model"] == "claude-3-5-haiku-20241022"
    assert result["provider"] == "anthropic"
    assert result["model"] == "claude-3-5-haiku-20241022"


def test_call_ai_retries_anthropic_without_deprecated_temperature(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "chuck",
            "cabinet_id": "cab-1",
            "provider": "anthropic",
            "model": "claude-sonnet-5",
            "enabled": True,
        }
    )

    calls = []

    class DeprecatedTemperatureResponse:
        status_code = 400
        ok = False
        text = '{"error":{"message":"`temperature` is deprecated for this model."}}'

        def json(self):
            return {"error": {"message": "`temperature` is deprecated for this model."}}

        def raise_for_status(self):
            raise requests.HTTPError("400 temperature deprecated")

    class AnthropicSuccessResponse:
        status_code = 200
        ok = True

        def json(self):
            return {
                "provider": "anthropic",
                "model": "claude-sonnet-5",
                "text": "Chuck is online.",
            }

    def fake_post(url, headers, json, timeout):
        calls.append((url, dict(json)))
        if len(calls) == 1:
            return DeprecatedTemperatureResponse()
        return AnthropicSuccessResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="chuck",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
        temperature=0.4,
    )

    assert len(calls) == 2
    assert calls[0][0].endswith("/functions/v1/anthropic-proxy")
    assert calls[1][0].endswith("/functions/v1/anthropic-proxy")
    assert calls[0][1]["temperature"] == 0.4
    assert "temperature" not in calls[1][1]
    assert result["provider"] == "anthropic"
    assert result["model"] == "claude-sonnet-5"


def test_call_ai_omits_noncanonical_fallback_model_label(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "blinky",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": GEMINI_MODEL,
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


def test_call_ai_uses_emergency_anthropic_proxy_when_panel_fallback_exhausted(client, monkeypatch):
    monkeypatch.setenv("AA_AI_ANTHROPIC_FALLBACK_MODEL", "claude-sonnet-4-test")
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": GEMINI_MODEL,
            "fallback_provider": "gemini",
            "fallback_model": GEMINI_MODEL,
            "enabled": True,
        }
    )

    calls = []

    class RateLimitedResponse:
        status_code = 429
        ok = False
        text = "quota exhausted"

        def json(self):
            return {"error": "quota_exhausted"}

        def raise_for_status(self):
            raise requests.HTTPError("429 quota exhausted")

    class AnthropicSuccessResponse:
        status_code = 200
        ok = True

        def json(self):
            return {
                "provider": "anthropic",
                "model": "claude-sonnet-4-test",
                "content": [{"type": "text", "text": "anthropic fallback ok"}],
                "usage": {"input_tokens": 4, "output_tokens": 4},
            }

    def fake_post(url, headers, json, timeout):
        calls.append((url, json))
        if url.endswith("/functions/v1/anthropic-proxy"):
            return AnthropicSuccessResponse()
        return RateLimitedResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="dewey",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
    )

    assert len(calls) == 3
    assert calls[0][0].endswith("/functions/v1/gemini-proxy")
    assert calls[1][0].endswith("/functions/v1/gemini-proxy")
    assert calls[2][0].endswith("/functions/v1/anthropic-proxy")
    assert calls[2][1]["model"] == "claude-sonnet-4-test"
    assert result["provider"] == "anthropic"
    assert result["model"] == "claude-sonnet-4-test"


def test_call_ai_uses_direct_openai_fallback_when_proxy_quota_exhausted(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    monkeypatch.setenv("AA_AI_DIRECT_OPENAI_MODEL", "gpt-test-fallback")
    monkeypatch.setenv("AA_AI_ANTHROPIC_PROXY_FALLBACK", "0")
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "dewey",
            "cabinet_id": "cab-1",
            "provider": "gemini",
            "model": GEMINI_MODEL,
            "enabled": True,
        }
    )

    calls = []

    class RateLimitedResponse:
        status_code = 429
        ok = False
        text = "quota exhausted"

        def json(self):
            return {"error": "quota_exhausted"}

        def raise_for_status(self):
            raise requests.HTTPError("429 quota exhausted")

    class OpenAISuccessResponse:
        status_code = 200
        ok = True

        def json(self):
            return {
                "model": "gpt-test-fallback",
                "choices": [{"message": {"content": "direct fallback ok"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 3},
            }

    def fake_post(url, headers, json, timeout):
        calls.append((url, headers, json))
        if url.endswith("/functions/v1/gemini-proxy"):
            return RateLimitedResponse()
        assert url == "https://api.openai.com/v1/chat/completions"
        return OpenAISuccessResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="dewey",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
        system="system prompt",
        max_tokens=24,
        temperature=0.2,
        tools=[{"name": "show_game_media", "input_schema": {"type": "object"}}],
    )

    assert len(calls) == 2
    assert calls[0][0].endswith("/functions/v1/gemini-proxy")
    assert calls[1][0] == "https://api.openai.com/v1/chat/completions"
    assert calls[1][1]["Authorization"] == "Bearer sk-test-openai"
    assert calls[1][2]["model"] == "gpt-test-fallback"
    assert calls[1][2]["messages"][0] == {"role": "system", "content": "system prompt"}
    assert calls[1][2]["messages"][1] == {"role": "user", "content": "hello"}
    assert "tools" not in calls[1][2]
    assert result["provider"] == "openai"
    assert result["model"] == "gpt-test-fallback"
    assert result["text"] == "direct fallback ok"
    assert result["direct_fallback"] is True
