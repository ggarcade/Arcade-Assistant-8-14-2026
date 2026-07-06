"""
LoRa chat service.

Routes LoRa AI calls through SecureAIClient using panel=lora.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.drive_root import get_drive_root
from backend.services.drive_a_ai_client import SecureAIClient

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="lora_service")
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 is the proven visible-reply floor.
_LORA_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_LORA_EMPTY_RETRY_MAX_TOKENS = 8192
_LORA_EMPTY_FALLBACK_REPLY = (
    "I'm having trouble reading the LaunchBox shelf right now -- give me a moment and ask again."
)


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "lora.prompt",
        _CANONICAL_DRIVE_ROOT / "prompts" / "lora.prompt",
    ]


def _load_prompt() -> str:
    for candidate in _prompt_candidates():
        if candidate.exists():
            return candidate.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(
        f"panel=lora prompt not found; tried: {_prompt_candidates()}"
    )


_SYSTEM_PROMPT = _load_prompt()


def _build_system_prompt(extra_context: Optional[Dict[str, Any]]) -> str:
    if not extra_context:
        return _SYSTEM_PROMPT

    context_text = json.dumps(extra_context, indent=2, default=str)
    return "\n\n".join(
        [
            _SYSTEM_PROMPT,
            f"--- CURRENT CABINET CONTEXT ---\n{context_text}",
        ]
    )


def _extract_reply(result: Dict[str, Any]) -> str:
    choices = result.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        message = choices[0].get("message")
        if isinstance(message, dict):
            text = message.get("content", "")
            # WHY(LORA-GROK43): xAI Grok uses the OpenAI chat-completions envelope.
            if isinstance(text, str) and text.strip():
                return text.strip()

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


def chat_with_lora(
    *,
    messages: List[Dict[str, str]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"

    logger.info(
        "panel=lora service_start cabinet_id=%s message_turns=%s",
        resolved_cabinet_id,
        len(messages or []),
    )

    normalized_messages: List[Dict[str, str]] = []
    for turn in messages or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            normalized_messages.append({"role": role, "content": content.strip()})

    if not normalized_messages:
        raise ValueError("panel=lora requires at least one non-empty message")

    system_prompt = _build_system_prompt(extra_context)

    result = client.call_ai(
        panel="lora",
        messages=normalized_messages,
        cabinet_id=resolved_cabinet_id,
        system=system_prompt,
        max_tokens=_LORA_CHAT_MAX_TOKENS,
        temperature=0.7,
    )

    reply = _extract_reply(result)
    if not reply:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=lora empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _LORA_CHAT_MAX_TOKENS,
            _LORA_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="lora",
            messages=normalized_messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_LORA_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
        )
        reply = _extract_reply(result)
        if not reply:
            logger.warning(
                "panel=lora empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _LORA_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _LORA_EMPTY_FALLBACK_REPLY

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=lora service_complete cabinet_id=%s provider=%s model=%s",
        resolved_cabinet_id,
        provider,
        model,
    )

    return {
        "reply": reply,
        "provider": provider,
        "model": model,
        "cabinet_id": resolved_cabinet_id,
    }
