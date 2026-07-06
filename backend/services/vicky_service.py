"""
Vicky chat service.

Routes Vicky AI calls through SecureAIClient using panel=vicky.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from backend.constants.drive_root import get_drive_root
from backend.services.drive_a_ai_client import SecureAIClient
from backend.services.profile_state_service import resolve_active_actor
from backend.services.vicky_constitution import capability_registry_for_prompt
from backend.services.vicky_readiness_service import VickyReadinessService

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="vicky_service")
_PROMPT_CACHE: Dict[str, str] = {}
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 is the proven visible-reply floor.
_VICKY_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_VICKY_EMPTY_RETRY_MAX_TOKENS = 8192
_VICKY_EMPTY_FALLBACK_REPLY = (
    "Let's reset the mic for a second - ask me again and I'll help get the voice setup sorted."
)


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "vicky.prompt",
        _CANONICAL_DRIVE_ROOT / "prompts" / "vicky.prompt",
    ]


def _load_prompt_variants() -> Dict[str, str]:
    if _PROMPT_CACHE:
        return _PROMPT_CACHE

    prompt_text: Optional[str] = None
    for candidate in _prompt_candidates():
        if candidate.exists():
            prompt_text = candidate.read_text(encoding="utf-8").strip()
            break

    if prompt_text is None:
        raise FileNotFoundError(
            f"panel=vicky prompt file not found; tried: {_prompt_candidates()}"
        )

    if "---DIAGNOSIS---" in prompt_text:
        chat_prompt, diagnosis_prompt = prompt_text.split("---DIAGNOSIS---", 1)
        _PROMPT_CACHE["chat"] = chat_prompt.strip()
        _PROMPT_CACHE["diagnosis"] = diagnosis_prompt.strip()
    else:
        cleaned = prompt_text.strip()
        _PROMPT_CACHE["chat"] = cleaned
        _PROMPT_CACHE["diagnosis"] = cleaned

    return _PROMPT_CACHE


def _build_system_prompt(
    *,
    extra_context: Optional[Dict[str, Any]],
    is_diagnosis_mode: bool,
) -> str:
    variants = _load_prompt_variants()
    prompt = variants["diagnosis"] if is_diagnosis_mode else variants["chat"]

    appliance_context: Dict[str, Any] = {
        "vickyConstitution": capability_registry_for_prompt(),
    }
    try:
        appliance_context["activeActor"] = resolve_active_actor(_CANONICAL_DRIVE_ROOT)
    except Exception as exc:
        appliance_context["activeActor"] = {
            "available": False,
            "error": type(exc).__name__,
        }
    try:
        appliance_context["vickyReadiness"] = VickyReadinessService().build(
            _CANONICAL_DRIVE_ROOT,
            runtime_context=extra_context,
        )
    except Exception as exc:
        appliance_context["vickyReadiness"] = {
            "status": "unavailable",
            "summary": "Vicky readiness could not be loaded for this chat turn.",
            "error": type(exc).__name__,
        }

    if extra_context:
        appliance_context.update(extra_context)

    context_text = json.dumps(appliance_context, indent=2, default=str)
    return f"{prompt}\n\n--- CURRENT CABINET CONTEXT ---\n{context_text}"


def _extract_reply(result: Dict[str, Any]) -> str:
    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        parts = (candidates[0].get("content") or {}).get("parts", [])
        if isinstance(parts, list) and parts:
            text = parts[0].get("text", "")
            if text:
                return str(text).strip()

    text = result.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()

    content = result.get("content")
    if isinstance(content, list):
        text_parts = [
            str(block.get("text", "")).strip()
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        merged = "\n".join(part for part in text_parts if part).strip()
        if merged:
            return merged
    elif isinstance(content, str) and content.strip():
        return content.strip()

    response_text = result.get("response")
    if isinstance(response_text, str) and response_text.strip():
        return response_text.strip()

    return ""


def _extract_stop_reason(result: Dict[str, Any]) -> str:
    stop_reason = result.get("stop_reason") or result.get("finish_reason")
    if isinstance(stop_reason, str) and stop_reason.strip():
        return stop_reason.strip()

    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        candidate_stop_reason = candidates[0].get("finishReason")
        if isinstance(candidate_stop_reason, str) and candidate_stop_reason.strip():
            return candidate_stop_reason.strip()

    return "unknown"


def _provider_failure_fallback_reply(
    *,
    provider_error: Exception,
    extra_context: Optional[Dict[str, Any]],
) -> str:
    """Return a truthful local answer when cloud AI is exhausted or rate-limited."""
    try:
        readiness = VickyReadinessService().build(
            _CANONICAL_DRIVE_ROOT,
            runtime_context=extra_context,
        )
        status = str(readiness.get("status") or "unknown").replace("_", " ")
        summary = str(readiness.get("summary") or "Vicky readiness is unavailable.")
        next_action = str(readiness.get("next_action") or "").strip()
    except Exception as exc:
        logger.warning(
            "panel=vicky provider_failure_readiness_unavailable provider_error=%s readiness_error=%s",
            type(provider_error).__name__,
            type(exc).__name__,
        )
        status = "degraded"
        summary = "Vicky can answer locally, but voice readiness could not be rebuilt for this turn."
        next_action = "Open Vicky readiness and refresh the speech connection."

    parts = [
        f"Vicky's AI provider is unavailable right now, so I'm using local readiness. Status: {status}.",
        summary,
    ]
    if next_action:
        parts.append(f"Next action: {next_action}")
    return " ".join(parts)


def chat_with_vicky(
    *,
    messages: List[Dict[str, str]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
    is_diagnosis_mode: bool = False,
) -> Dict[str, Any]:
    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"

    logger.info(
        "panel=vicky service_start cabinet_id=%s requested_diagnosis_mode=%s message_turns=%s",
        resolved_cabinet_id,
        is_diagnosis_mode,
        len(messages or []),
    )

    normalized_messages: List[Dict[str, str]] = []
    for turn in messages or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            normalized_messages.append({"role": role, "content": content.strip()})

    if not normalized_messages:
        raise ValueError("panel=vicky requires at least one non-empty message")

    system_prompt = _build_system_prompt(
        extra_context=extra_context,
        is_diagnosis_mode=is_diagnosis_mode,
    )

    try:
        result = client.call_ai(
            panel="vicky",
            messages=normalized_messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_VICKY_CHAT_MAX_TOKENS,
            temperature=0.7,
        )
    except (requests.HTTPError, requests.RequestException) as exc:
        logger.warning(
            "panel=vicky provider_failure_local_fallback cabinet_id=%s error=%s",
            resolved_cabinet_id,
            type(exc).__name__,
        )
        return {
            "reply": _provider_failure_fallback_reply(
                provider_error=exc,
                extra_context=extra_context,
            ),
            "provider": "local",
            "model": "provider-unavailable",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
        }

    reply = _extract_reply(result)
    if not reply:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=vicky empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _VICKY_CHAT_MAX_TOKENS,
            _VICKY_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="vicky",
            messages=normalized_messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_VICKY_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
        )
        reply = _extract_reply(result)
        if not reply:
            logger.warning(
                "panel=vicky empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _VICKY_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _VICKY_EMPTY_FALLBACK_REPLY

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=vicky service_complete cabinet_id=%s provider=%s model=%s",
        resolved_cabinet_id,
        provider,
        model,
    )

    return {
        "reply": reply,
        "provider": provider,
        "model": model,
        "cabinet_id": resolved_cabinet_id,
        "isDiagnosisMode": bool(is_diagnosis_mode),
    }
