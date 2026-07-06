"""
Secure AI Client for Drive A - Arcade Assistant.

This module routes cabinet-side AI calls through Supabase Edge Function proxies.
"""

import logging
import os
import threading
import time
import warnings
from typing import Any, Dict, List, Optional, Tuple

import requests

from backend.constants.drive_root import get_aa_root, get_drive_root
from backend.services.ai_config import GEMINI_HARDCODED_FALLBACK_MODEL, GEMINI_MODEL

try:
    from supabase import create_client
except ImportError:  # pragma: no cover - exercised only when dependency is missing
    create_client = None


# Import telemetry function (try-except for standalone usage)
try:
    from backend.services.supabase_client import SupabaseClient

    _supabase = SupabaseClient()

    def _send_telemetry(cabinet_id, level, code, message, payload=None, panel="system"):
        try:
            _supabase.send_telemetry(
                cabinet_id,
                level,
                code,
                message,
                payload,
                batch=False,
                panel=panel,
            )
        except Exception:
            pass  # Fire-and-forget
except ImportError:

    def _send_telemetry(*args, **kwargs):
        pass  # No telemetry available


logger = logging.getLogger(__name__)
_ALLOWED_PROVIDERS = {"gemini", "anthropic", "openai", "grok"}
_RETRYABLE_PROXY_STATUSES = {429, 500, 502, 503, 504}
_DEWEY_PANEL_NAME = "dewey"
# Dewey's local fallback mirrors ai_config so a panel_config outage cannot drift to a second Gemini default.
_DEWEY_FALLBACK_MODEL = GEMINI_MODEL
_DEFAULT_DEWEY_PANEL_CONFIG = {
    "provider": "gemini",
    "model": _DEWEY_FALLBACK_MODEL,
    "enabled": True,
}


def _has_configured_value(value: Optional[str]) -> bool:
    normalized = str(value or "").strip()
    return bool(normalized) and normalized.lower() != "placeholder-boot-only"


def _is_jwt_like_key(value: Optional[str]) -> bool:
    token = str(value or "").strip()
    return token.startswith("eyJ") and len(token.split(".")) == 3


def _configured_secret(value: Optional[str]) -> str:
    normalized = str(value or "").strip()
    if not normalized or normalized.lower() == "placeholder-boot-only":
        return ""
    return normalized


def _openai_direct_fallback_enabled() -> bool:
    raw = str(os.getenv("AA_AI_DIRECT_OPENAI_FALLBACK", "1") or "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _openai_direct_model() -> str:
    return (
        str(os.getenv("AA_AI_DIRECT_OPENAI_MODEL") or "").strip()
        or str(os.getenv("OPENAI_MODEL") or "").strip()
        or "gpt-4o-mini"
    )


def _anthropic_proxy_fallback_enabled() -> bool:
    raw = str(os.getenv("AA_AI_ANTHROPIC_PROXY_FALLBACK", "1") or "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _anthropic_proxy_fallback_model() -> str:
    return (
        str(os.getenv("AA_AI_ANTHROPIC_FALLBACK_MODEL") or "").strip()
        or str(os.getenv("ANTHROPIC_MODEL") or "").strip()
        or "claude-haiku-3.5-20241022"
    )


class PanelConfigNotFound(Exception):
    """Raised when no panel_config row can be resolved for a panel/cabinet pair."""

    def __init__(self, panel: str, cabinet_id: Optional[str] = None):
        self.panel = panel
        self.cabinet_id = cabinet_id
        if cabinet_id:
            message = f"No panel_config found for panel='{panel}' cabinet_id='{cabinet_id}'"
        else:
            message = f"No panel_config found for panel='{panel}'"
        super().__init__(message)


class PanelDisabled(Exception):
    """Raised when panel_config disables AI calls for a panel."""

    def __init__(self, panel: str):
        self.panel = panel
        super().__init__(f"Panel '{panel}' is disabled in panel_config")


class SecureAIClient:
    """
    Unified client for calling AI services through Supabase Edge Functions.
    All API keys are stored securely in Supabase and never exposed to the cabinet.
    """

    _panel_config_cache: Dict[str, Dict[str, Any]] = {}
    _cache_lock = threading.Lock()

    def __init__(self):
        self.supabase_url = os.environ.get("SUPABASE_URL")
        self._service_role_key = (
            os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
            or os.environ.get("SUPABASE_SERVICE_KEY")
        )
        self.anon_key = os.environ.get("SUPABASE_ANON_KEY")
        self.service_key = self._service_role_key or self.anon_key
        self.supabase_client_key = self._service_role_key or self.anon_key
        self.supabase_request_key = self._service_role_key or self.anon_key
        self.supabase_realtime_key = (
            self.supabase_client_key
            if _is_jwt_like_key(self.supabase_client_key)
            else self.anon_key
        )
        self.cabinet_id = self._get_cabinet_id()
        self.tenant_id = os.environ.get("TENANT_ID", "gg_arcade")
        self._supabase_client = None

        if (
            not _has_configured_value(self.supabase_url)
            or not _has_configured_value(self.supabase_client_key)
            or not _has_configured_value(self.supabase_request_key)
        ):
            raise ValueError(
                "SUPABASE_URL and either SUPABASE_SERVICE_ROLE_KEY/SUPABASE_SERVICE_KEY "
                "or SUPABASE_ANON_KEY must be set"
            )

    @classmethod
    def _cache_key(cls, panel: str, cabinet_id: Optional[str]) -> str:
        return f"{panel}:{cabinet_id}" if cabinet_id else f"{panel}:default"

    @classmethod
    def invalidate_cache(cls, panel: str, cabinet_id: Optional[str] = None) -> None:
        cache_key = cls._cache_key(panel, cabinet_id)
        with cls._cache_lock:
            cls._panel_config_cache.pop(cache_key, None)

    def _get_supabase_client(self):
        if self._supabase_client is not None:
            return self._supabase_client
        if create_client is None:
            raise RuntimeError("supabase client is not installed")
        self._supabase_client = create_client(self.supabase_url, self.supabase_client_key)
        return self._supabase_client

    def _proxy_headers(self) -> Dict[str, str]:
        """
        Return Supabase Edge Function headers for both legacy JWT service-role
        keys and newer opaque sb_secret_* service keys.

        Supabase's Edge Function gateway still expects an Authorization bearer
        token. Opaque service keys are not JWTs, so they belong in apikey while
        the public anon JWT satisfies the bearer requirement.
        """
        request_key = str(self.supabase_request_key or "").strip()
        anon_key = str(self.anon_key or "").strip()
        headers = {
            "Content-Type": "application/json",
            "x-device-id": self._get_cabinet_id(),
        }

        if _is_jwt_like_key(request_key):
            headers["Authorization"] = f"Bearer {request_key}"
            headers["apikey"] = request_key
            return headers

        if _has_configured_value(request_key) and _is_jwt_like_key(anon_key):
            headers["Authorization"] = f"Bearer {anon_key}"
            headers["apikey"] = request_key
            return headers

        raise ValueError(
            "Supabase proxy auth is not configured: opaque service keys require SUPABASE_ANON_KEY"
        )

    def _get_cabinet_id(self) -> str:
        """Read cabinet ID from the canonical identity root."""
        device_id_path = os.path.join(str(get_aa_root()), "device_id.txt")
        try:
            with open(device_id_path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except Exception as e:
            print(f"Warning: Could not read cabinet_id from {device_id_path}: {e}")
            return "unknown-cabinet"

    @staticmethod
    def _split_system_messages(
        messages: List[Dict[str, Any]], system: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        if system is not None:
            return [dict(msg) for msg in messages], system

        system_parts: List[str] = []
        filtered_messages: List[Dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            if role == "system":
                if isinstance(content, str) and content:
                    system_parts.append(content)
                continue
            filtered_messages.append(dict(msg))

        merged_system = "\n\n".join(system_parts) if system_parts else None
        return filtered_messages, merged_system

    @staticmethod
    def _proxy_model_name(model: Optional[str]) -> Optional[str]:
        """Return a proxy-safe model name, or None when the value is unusable."""
        if not isinstance(model, str):
            return None
        candidate = model.strip()
        if not candidate or any(ch.isspace() for ch in candidate):
            return None
        return candidate

    @staticmethod
    def _fallback_panel_config(panel: str) -> Optional[Dict[str, Any]]:
        """Return the local Dewey fallback when remote panel_config is unavailable."""
        if panel != _DEWEY_PANEL_NAME:
            return None
        if _DEWEY_FALLBACK_MODEL == GEMINI_HARDCODED_FALLBACK_MODEL and not (
            os.getenv("GEMINI_MODEL") or ""
        ).strip():
            logger.warning(
                "panel=%s using hardcoded model fallback=%s because panel_config and GEMINI_MODEL are unavailable",
                panel,
                _DEWEY_FALLBACK_MODEL,
            )
        return dict(_DEFAULT_DEWEY_PANEL_CONFIG)

    def _query_panel_config(
        self, panel: str, cabinet_id: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        query = self._get_supabase_client().table("panel_config").select("*").eq("panel", panel)
        if cabinet_id is None:
            query = query.is_("cabinet_id", "null")
        else:
            query = query.eq("cabinet_id", cabinet_id)

        response = query.limit(1).execute()
        data = getattr(response, "data", None) or []
        return data[0] if data else None

    def _resolve_panel_config(self, panel: str, cabinet_id: str) -> Dict[str, Any]:
        """Resolve panel_config from Supabase, with a local fallback for Dewey chat."""
        override_key = self._cache_key(panel, cabinet_id)
        default_key = self._cache_key(panel, None)

        with self._cache_lock:
            cached = self._panel_config_cache.get(override_key)
            if cached is not None:
                return dict(cached)
            cached_default = self._panel_config_cache.get(default_key)
            if cached_default is not None:
                return dict(cached_default)

        try:
            override = self._query_panel_config(panel, cabinet_id)
            if override:
                with self._cache_lock:
                    self._panel_config_cache[override_key] = dict(override)
                return dict(override)

            fleet_default = self._query_panel_config(panel, None)
            if fleet_default:
                with self._cache_lock:
                    self._panel_config_cache[default_key] = dict(fleet_default)
                return dict(fleet_default)
        except Exception as exc:
            logger.exception(
                "Failed resolving panel_config for panel=%s cabinet_id=%s",
                panel,
                cabinet_id,
            )
            fallback_config = self._fallback_panel_config(panel)
            if fallback_config is not None:
                logger.warning(
                    "Using local Dewey AI fallback config after panel_config lookup failure"
                )
                return fallback_config
            raise PanelConfigNotFound(panel, cabinet_id) from exc

        fallback_config = self._fallback_panel_config(panel)
        if fallback_config is not None:
            logger.warning("Using local Dewey AI fallback config because no panel_config row was found")
            return fallback_config

        raise PanelConfigNotFound(panel, cabinet_id)

    @staticmethod
    def _openai_message_content(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: List[str] = []
            for block in content:
                if isinstance(block, dict):
                    text = block.get("text") or block.get("content")
                    if isinstance(text, str) and text.strip():
                        parts.append(text.strip())
                elif isinstance(block, str) and block.strip():
                    parts.append(block.strip())
            return "\n".join(parts)
        return str(content or "")

    def _call_openai_direct_fallback(
        self,
        *,
        panel: str,
        cabinet_id: str,
        payload_messages: List[Dict[str, Any]],
        system_text: Optional[str],
        max_tokens: Optional[int],
        temperature: Optional[float],
        tools: Optional[List[Dict[str, Any]]],
    ) -> Tuple[Dict[str, Any], int]:
        api_key = _configured_secret(os.getenv("OPENAI_API_KEY"))
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured for direct fallback")

        messages: List[Dict[str, str]] = []
        if system_text:
            messages.append({"role": "system", "content": system_text})
        for msg in payload_messages:
            role = str(msg.get("role") or "user").strip()
            if role not in {"system", "user", "assistant", "tool"}:
                role = "user"
            content = self._openai_message_content(msg.get("content"))
            if content.strip():
                messages.append({"role": role, "content": content})

        if not messages:
            raise ValueError("direct OpenAI fallback has no non-empty messages")

        direct_payload: Dict[str, Any] = {
            "model": _openai_direct_model(),
            "messages": messages,
        }
        if max_tokens is not None:
            direct_payload["max_tokens"] = max_tokens
        if temperature is not None:
            direct_payload["temperature"] = temperature
        if tools:
            logger.warning(
                "panel=%s direct OpenAI fallback omits tool declarations; proxy path already failed",
                panel,
            )

        start_time = time.time()
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=direct_payload,
            timeout=60,
        )
        latency_ms = int((time.time() - start_time) * 1000)
        if not response.ok:
            logger.error(
                "panel=%s direct OpenAI fallback failed status=%s body=%s",
                panel,
                response.status_code,
                response.text,
            )
            response.raise_for_status()

        data = response.json()
        text = ""
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict):
                text = str(message.get("content") or "").strip()

        model = str(data.get("model") or direct_payload["model"]).strip()
        logger.warning(
            "panel=%s used direct OpenAI fallback model=%s after configured proxy failure",
            panel,
            model,
        )
        return (
            {
                "provider": "openai",
                "model": model,
                "text": text,
                "response": text,
                "usage": data.get("usage") or {},
                "direct_fallback": True,
                "panel": panel,
                "cabinet_id": cabinet_id,
            },
            latency_ms,
        )

    def call_ai(
        self,
        panel: str,
        messages: List[Dict[str, Any]],
        cabinet_id: str,
        *,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        grounding: bool = False,
    ) -> Dict[str, Any]:
        """
        Unified AI call that routes to the correct provider based on panel_config.
        """
        if not panel:
            raise ValueError("panel is required")
        if not cabinet_id:
            raise ValueError("cabinet_id is required")
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list")

        resolved = self._resolve_panel_config(panel, cabinet_id)
        if resolved.get("enabled") is False:
            raise PanelDisabled(panel)

        provider = resolved.get("provider")
        if provider not in _ALLOWED_PROVIDERS:
            raise PanelConfigNotFound(panel, cabinet_id)
        model = resolved.get("model")
        fallback_provider = resolved.get("fallback_provider")
        fallback_model = resolved.get("fallback_model")
        requested_model = self._proxy_model_name(model)
        requested_fallback_model = self._proxy_model_name(fallback_model)

        payload_messages, system_text = self._split_system_messages(messages, system)
        payload: Dict[str, Any] = {
            "panel": panel,
            "cabinet_id": cabinet_id,
            "messages": payload_messages,
        }
        if requested_model:
            payload["model"] = requested_model
        if system_text is not None:
            payload["system"] = system_text
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if temperature is not None:
            payload["temperature"] = temperature
        if tools is not None:
            payload["tools"] = tools
        if grounding:
            payload["grounding"] = True

        def _post_to_proxy(target_provider: str, target_payload: Dict[str, Any]) -> Tuple[requests.Response, int]:
            url = f"{self.supabase_url}/functions/v1/{target_provider}-proxy"
            start_time = time.time()
            response = requests.post(
                url,
                headers=self._proxy_headers(),
                json=target_payload,
                timeout=60,
            )
            latency_ms = int((time.time() - start_time) * 1000)
            return response, latency_ms

        def _anthropic_temperature_deprecated(response: requests.Response) -> bool:
            body = (response.text or "").lower()
            return (
                response.status_code == 400
                and "temperature" in body
                and "deprecated for this model" in body
            )

        def _retry_anthropic_without_temperature(
            target_payload: Dict[str, Any],
            target_response: requests.Response,
            target_latency_ms: int,
        ) -> Tuple[requests.Response, int, Dict[str, Any]]:
            if "temperature" not in target_payload:
                return target_response, target_latency_ms, target_payload
            if not _anthropic_temperature_deprecated(target_response):
                return target_response, target_latency_ms, target_payload

            retry_payload = dict(target_payload)
            retry_payload.pop("temperature", None)
            logger.warning(
                "Anthropic proxy rejected temperature for panel=%s model=%s; retrying once without temperature",
                panel,
                retry_payload.get("model") or "default",
            )
            # Sonnet 5 rejects temperature today; retrying once keeps Chuck online
            # without hiding any other proxy failure or changing the configured model.
            retry_response, retry_latency_ms = _post_to_proxy("anthropic", retry_payload)
            return retry_response, retry_latency_ms, retry_payload

        active_provider = provider
        active_model = requested_model
        response, latency_ms = _post_to_proxy(active_provider, payload)
        if active_provider == "anthropic":
            response, latency_ms, payload = _retry_anthropic_without_temperature(
                payload,
                response,
                latency_ms,
            )

        if response.status_code == 404:
            try:
                error_body = response.json()
            except ValueError:
                error_body = None
            if isinstance(error_body, dict) and error_body.get("code") == "PANEL_CONFIG_NOT_FOUND":
                logger.error(
                    "Edge Function reported PANEL_CONFIG_NOT_FOUND for panel=%s cabinet_id=%s",
                    panel,
                    cabinet_id,
                )
                raise PanelConfigNotFound(panel, cabinet_id)

        if (
            not response.ok
            and response.status_code in _RETRYABLE_PROXY_STATUSES
            and fallback_provider in _ALLOWED_PROVIDERS
        ):
            fallback_payload = dict(payload)
            if requested_fallback_model:
                fallback_payload["model"] = requested_fallback_model
            else:
                fallback_payload.pop("model", None)

            logger.warning(
                "AI proxy primary failed for panel=%s provider=%s model=%s status=%s; retrying fallback provider=%s model=%s",
                panel,
                provider,
                model,
                response.status_code,
                fallback_provider,
                requested_fallback_model or "default",
            )
            fallback_response, fallback_latency_ms = _post_to_proxy(
                fallback_provider, fallback_payload
            )
            if fallback_provider == "anthropic":
                fallback_response, fallback_latency_ms, fallback_payload = (
                    _retry_anthropic_without_temperature(
                        fallback_payload,
                        fallback_response,
                        fallback_latency_ms,
                    )
                )
            if fallback_response.ok:
                response = fallback_response
                latency_ms = fallback_latency_ms
                active_provider = fallback_provider
                active_model = requested_fallback_model
            else:
                logger.error(
                    "AI proxy fallback failed for panel=%s provider=%s status=%s body=%s",
                    panel,
                    fallback_provider,
                    fallback_response.status_code,
                    fallback_response.text,
                )

        if (
            not response.ok
            and response.status_code in _RETRYABLE_PROXY_STATUSES
            and active_provider != "anthropic"
            and _anthropic_proxy_fallback_enabled()
        ):
            emergency_payload = dict(payload)
            emergency_payload["model"] = _anthropic_proxy_fallback_model()
            logger.warning(
                "AI proxy exhausted for panel=%s provider=%s status=%s; trying emergency Anthropic proxy model=%s",
                panel,
                active_provider,
                response.status_code,
                emergency_payload["model"],
            )
            emergency_response, emergency_latency_ms = _post_to_proxy(
                "anthropic",
                emergency_payload,
            )
            emergency_response, emergency_latency_ms, emergency_payload = (
                _retry_anthropic_without_temperature(
                    emergency_payload,
                    emergency_response,
                    emergency_latency_ms,
                )
            )
            if emergency_response.ok:
                response = emergency_response
                latency_ms = emergency_latency_ms
                active_provider = "anthropic"
                active_model = emergency_payload["model"]
            else:
                logger.error(
                    "AI emergency Anthropic proxy fallback failed for panel=%s status=%s body=%s",
                    panel,
                    emergency_response.status_code,
                    emergency_response.text,
                )

        if (
            not response.ok
            and response.status_code in _RETRYABLE_PROXY_STATUSES
            and active_provider != "openai"
            and _openai_direct_fallback_enabled()
            and _configured_secret(os.getenv("OPENAI_API_KEY"))
        ):
            logger.warning(
                "AI proxy exhausted for panel=%s provider=%s status=%s; trying direct OpenAI fallback",
                panel,
                active_provider,
                response.status_code,
            )
            result, latency_ms = self._call_openai_direct_fallback(
                panel=panel,
                cabinet_id=cabinet_id,
                payload_messages=payload_messages,
                system_text=system_text,
                max_tokens=max_tokens,
                temperature=temperature,
                tools=tools,
            )
            _send_telemetry(
                cabinet_id,
                "WARN",
                "AI_DIRECT_FALLBACK",
                f"openai {result.get('model', 'unknown')}: {latency_ms}ms",
                {
                    "provider": "openai",
                    "model": result.get("model", "unknown"),
                    "panel": panel,
                    "latency_ms": latency_ms,
                    "reason": f"{active_provider}_proxy_status_{response.status_code}",
                },
                panel,
            )
            return result

        if not response.ok:
            logger.error(
                "AI proxy request failed for panel=%s provider=%s status=%s body=%s",
                panel,
                active_provider,
                response.status_code,
                response.text,
            )
            response.raise_for_status()

        result = response.json()
        if result.get("disabled") is True:
            raise PanelDisabled(panel)

        usage = result.get("usage", {}) or {}
        result_provider = result.get("provider", active_provider)
        result_model = result.get("model")
        if not isinstance(result_model, str) or not result_model.strip():
            logger.warning(
                "AI proxy response missing model for panel=%s provider=%s; telemetry reports model=unknown",
                panel,
                result_provider,
            )
            result_model = "unknown"
        else:
            result_model = result_model.strip()
        _send_telemetry(
            cabinet_id,
            "INFO",
            "AI_CALL",
            f"{result_provider} {result_model}: {latency_ms}ms",
            {
                "provider": result_provider,
                "model": result_model,
                "panel": panel,
                "latency_ms": latency_ms,
                "input_tokens": usage.get("input_tokens") or usage.get("prompt_tokens"),
                "output_tokens": usage.get("output_tokens")
                or usage.get("completion_tokens"),
            },
            panel,
        )

        return result

    def call_anthropic(
        self,
        messages: List[Dict[str, str]],
        model: str = "claude-3-5-sonnet-20241022",
        max_tokens: int = 4096,
        temperature: float = 1.0,
        panel: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        DEPRECATED: use call_ai(panel=...) instead.

        The model parameter is ignored. panel_config determines the provider/model.
        """
        warnings.warn(
            "call_anthropic is deprecated, use call_ai(panel=...) instead",
            DeprecationWarning,
            stacklevel=2,
        )
        cabinet_id = os.environ.get("AA_DEVICE_ID") or self.cabinet_id or "unknown"
        return self.call_ai(
            panel=panel or "wiz",
            messages=list(messages),
            cabinet_id=cabinet_id,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    def call_gemini(
        self,
        messages: List[Dict[str, str]],
        model: str = GEMINI_MODEL,
        max_tokens: int = 4096,
        temperature: float = 0.4,
        panel: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        DEPRECATED: use call_ai(panel=...) instead.

        The model parameter is ignored. panel_config determines the provider/model.
        """
        warnings.warn(
            "call_gemini is deprecated, use call_ai(panel=...) instead",
            DeprecationWarning,
            stacklevel=2,
        )
        cabinet_id = os.environ.get("AA_DEVICE_ID") or self.cabinet_id or "unknown"
        return self.call_ai(
            panel=panel or "dewey",
            messages=list(messages),
            cabinet_id=cabinet_id,
            max_tokens=max_tokens,
            temperature=temperature,
            tools=tools,
        )

    def call_openai(
        self,
        messages: List[Dict[str, str]],
        model: str = "gpt-4",
        max_tokens: Optional[int] = None,
        temperature: float = 1.0,
        panel: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        DEPRECATED: use call_ai(panel=...) instead.

        The model parameter is ignored. panel_config determines the provider/model.
        """
        warnings.warn(
            "call_openai is deprecated, use call_ai(panel=...) instead",
            DeprecationWarning,
            stacklevel=2,
        )
        cabinet_id = os.environ.get("AA_DEVICE_ID") or self.cabinet_id or "unknown"
        return self.call_ai(
            panel=panel or "vicky",
            messages=list(messages),
            cabinet_id=cabinet_id,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    def call_elevenlabs(
        self,
        text: str,
        voice_id: str = "EXAVITQu4vr4xnSDxMaL",
        model_id: str = "eleven_monolingual_v1",
        voice_settings: Optional[Dict[str, float]] = None,
        panel: Optional[str] = None,
    ) -> bytes:
        """
        Call ElevenLabs API through Supabase Edge Function.
        """
        url = f"{self.supabase_url}/functions/v1/elevenlabs-proxy"

        payload = {
            "text": text,
            "voice_id": voice_id,
            "model_id": model_id,
            "cabinet_id": self.cabinet_id,
            "tenant_id": self.tenant_id,
            "panel": panel,
        }

        if voice_settings:
            payload["voice_settings"] = voice_settings

        response = requests.post(
            url,
            headers=self._proxy_headers(),
            json=payload,
            timeout=60,
        )

        response.raise_for_status()
        return response.content


if __name__ == "__main__":
    print("Testing Secure AI Client...")

    try:
        client = SecureAIClient()

        print("\n1. Testing Anthropic...")
        response = client.call_anthropic(
            messages=[{"role": "user", "content": "Say hello in 5 words"}],
            panel="test",
        )
        print(f"Claude says: {response['content'][0]['text']}")

        print("\n2. Testing OpenAI...")
        response = client.call_openai(
            messages=[{"role": "user", "content": "Say hello in 5 words"}],
            model="gpt-4",
            panel="test",
        )
        print(f"GPT says: {response['choices'][0]['message']['content']}")

        print("\n3. Testing ElevenLabs...")
        audio_data = client.call_elevenlabs(
            text="Welcome to the arcade!",
            panel="test",
        )
        output_path = os.path.join(
            str(
                get_drive_root(
                    allow_cwd_fallback=True,
                    context="drive_a_ai_client TTS output",
                )
            ),
            "state",
            "audio",
            "welcome.mp3",
        )
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(audio_data)
        print(f"Audio saved to: {output_path}")

        print("\nAll tests passed!")

    except Exception as e:
        print(f"\nError: {e}")
