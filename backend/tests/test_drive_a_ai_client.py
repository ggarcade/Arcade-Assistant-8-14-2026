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
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test_key")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "scoped-device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )
    monkeypatch.setattr("backend.services.drive_a_ai_client._send_telemetry", lambda *args, **kwargs: None)
    SecureAIClient._panel_config_cache = {}
    SecureAIClient._panel_config_cache_expiry = {}
    return SecureAIClient()


def test_proxy_headers_use_publishable_key_and_device_token(client):
    headers = client._proxy_headers()

    assert "Authorization" not in headers
    assert headers["apikey"] == "sb_publishable_test_key"
    assert headers["Content-Type"] == "application/json"
    assert headers["x-device-id"] == "cabinet-under-test"
    assert headers["x-device-token"] == "scoped-device-token"


def test_proxy_headers_accept_legacy_anon_as_publishable_key(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", SUPABASE_ANON_JWT)
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)
    monkeypatch.setenv("AA_SERVICE_TOKEN", "scoped-device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )

    headers = SecureAIClient()._proxy_headers()

    assert "Authorization" not in headers
    assert headers["apikey"] == SUPABASE_ANON_JWT
    assert headers["Content-Type"] == "application/json"
    assert headers["x-device-id"] == "cabinet-under-test"


def test_client_rejects_missing_device_token(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test_key")
    monkeypatch.delenv("AA_SERVICE_TOKEN", raising=False)
    monkeypatch.delenv("AA_DEVICE_TOKEN", raising=False)
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )

    with pytest.raises(ValueError, match="scoped cabinet token"):
        SecureAIClient()


def test_resolver_returns_cabinet_override_when_present(client):
    client._query_panel_config = Mock(
        return_value={"panel": "dewey", "cabinet_id": "cab-1", "provider": "openai", "enabled": True}
    )

    resolved = client._resolve_panel_config("dewey", "cab-1")

    assert resolved["provider"] == "openai"
    client._query_panel_config.assert_called_once_with("dewey", "cab-1")


def test_resolver_falls_back_to_fleet_default_when_no_override(client):
    client._query_panel_config = Mock(
        return_value={"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True}
    )

    resolved = client._resolve_panel_config("dewey", "cab-2")

    assert resolved["provider"] == "gemini"
    client._query_panel_config.assert_called_once_with("dewey", "cab-2")


def test_resolver_uses_dewey_local_fallback_when_neither_exists(client):
    client._query_panel_config = Mock(return_value=None)

    resolved = client._resolve_panel_config("dewey", "cab-3")

    assert resolved == {
        "provider": "gemini",
        "model": GEMINI_MODEL,
        "enabled": True,
    }
    client._query_panel_config.assert_called_once_with("dewey", "cab-3")


def test_resolver_raises_panel_config_not_found_for_non_dewey_panel(client):
    client._query_panel_config = Mock(return_value=None)

    with pytest.raises(PanelConfigNotFound):
        client._resolve_panel_config("wiz", "cab-3")

    client._query_panel_config.assert_called_once_with("wiz", "cab-3")


def test_resolver_caches_result(client):
    client._query_panel_config = Mock(
        return_value={"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True}
    )

    first = client._resolve_panel_config("dewey", "cab-4")
    second = client._resolve_panel_config("dewey", "cab-4")

    assert first == second
    assert client._query_panel_config.call_count == 1


def test_resolver_invalidate_cache_forces_requery(client):
    client._query_panel_config = Mock(
        side_effect=[
            {"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True},
            {"panel": "dewey", "cabinet_id": None, "provider": "openai", "enabled": True},
        ]
    )

    first = client._resolve_panel_config("dewey", "cab-5")
    client.invalidate_cache("dewey", "cab-5")
    second = client._resolve_panel_config("dewey", "cab-5")

    assert first["provider"] == "gemini"
    assert second["provider"] == "openai"
    assert client._query_panel_config.call_count == 2


def test_resolver_requeries_after_ttl_expires(client, monkeypatch):
    client._query_panel_config = Mock(
        side_effect=[
            {"panel": "dewey", "cabinet_id": None, "provider": "gemini", "enabled": True},
            {"panel": "dewey", "cabinet_id": None, "provider": "openai", "enabled": True},
        ]
    )
    now = [100.0]
    monkeypatch.setattr("backend.services.drive_a_ai_client.time.monotonic", lambda: now[0])

    first = client._resolve_panel_config("dewey", "cab-ttl")
    now[0] += client.PANEL_CONFIG_CACHE_TTL_SECONDS + 1
    second = client._resolve_panel_config("dewey", "cab-ttl")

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
    assert "Authorization" not in captured["headers"]
    assert captured["headers"]["apikey"] == "sb_publishable_test_key"
    assert captured["headers"]["x-device-token"] == "scoped-device-token"
    assert captured["json"]["model"] == GEMINI_MODEL
    assert result["model"] == GEMINI_MODEL


def test_call_ai_sends_publishable_key_and_device_token(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test_key")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "scoped-device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")
    monkeypatch.setattr(
        SecureAIClient,
        "_get_cabinet_id",
        lambda self: "cabinet-under-test",
    )
    monkeypatch.setattr("backend.services.drive_a_ai_client._send_telemetry", lambda *args, **kwargs: None)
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
    assert "Authorization" not in captured["headers"]
    assert captured["headers"]["apikey"] == "sb_publishable_test_key"
    assert captured["headers"]["x-device-token"] == "scoped-device-token"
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


def test_call_ai_retries_panel_fallback_on_anthropic_overload(client, monkeypatch):
    client._resolve_panel_config = Mock(
        return_value={
            "panel": "chuck",
            "provider": "anthropic",
            "model": "claude-sonnet-5",
            "fallback_provider": "gemini",
            "fallback_model": GEMINI_MODEL,
            "enabled": True,
        }
    )

    calls = []

    class Response:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self.ok = status_code == 200
            self._payload = payload
            self.text = "overloaded" if status_code == 529 else "ok"

        def json(self):
            return self._payload

        def raise_for_status(self):
            if not self.ok:
                raise requests.HTTPError(str(self.status_code))

    def fake_post(url, headers, json, timeout):
        calls.append(url)
        if url.endswith("/anthropic-proxy"):
            return Response(529, {"error": "overloaded"})
        return Response(200, {"provider": "gemini", "model": GEMINI_MODEL, "text": "ok"})

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client.call_ai(
        panel="chuck",
        messages=[{"role": "user", "content": "hello"}],
        cabinet_id="cab-1",
    )

    assert calls[0].endswith("/anthropic-proxy")
    assert calls[1].endswith("/gemini-proxy")
    assert result["provider"] == "gemini"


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
    monkeypatch.setenv("AA_AI_ANTHROPIC_PROXY_FALLBACK", "1")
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
    monkeypatch.setenv("AA_AI_DIRECT_OPENAI_FALLBACK", "1")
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


def test_local_fallback_uses_cabinet_safe_model_and_bounded_context(client, monkeypatch, tmp_path):
    knowledge_dir = tmp_path / "local-ai" / "knowledge"
    knowledge_dir.mkdir(parents=True)
    (knowledge_dir / "controller_chuck.prompt").write_text("P" * 9000, encoding="utf-8")
    (knowledge_dir / "chuck_knowledge.md").write_text("K" * 9000, encoding="utf-8")
    monkeypatch.setattr(
        "backend.services.drive_a_ai_client.get_drive_root",
        lambda **kwargs: tmp_path,
    )
    monkeypatch.setattr(client, "_local_ai_activation_valid", lambda cabinet_id: True)
    monkeypatch.setenv("AA_OLLAMA_PERSONA_MAX_CHARS", "6000")
    captured = {}

    class LocalResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "message": {"content": "Chuck local fallback is ready."},
                "prompt_eval_count": 100,
                "eval_count": 7,
            }

    def fake_post(url, json, timeout):
        captured.update({"url": url, "json": json, "timeout": timeout})
        return LocalResponse()

    monkeypatch.setattr("backend.services.drive_a_ai_client.requests.post", fake_post)

    result = client._call_ollama_local_fallback(
        panel="chuck",
        cabinet_id="cabinet-under-test",
        payload_messages=[{"role": "user", "content": "Can you help?"}],
        system_text=None,
        max_tokens=1000,
        temperature=0.2,
    )

    assert captured["json"]["model"] == "gemma3:4b"
    assert captured["json"]["options"]["num_ctx"] == 2048
    assert captured["json"]["options"]["num_predict"] == 256
    assert len(captured["json"]["messages"][0]["content"]) <= 6000
    assert captured["timeout"] == 180.0
    assert result["provider"] == "local_ollama"
    assert result["model"] == "local:gemma3:4b"
    assert result["local_fallback"] is True
