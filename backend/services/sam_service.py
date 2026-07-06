"""
Sam chat service.

Routes Sam AI calls through SecureAIClient using panel=sam.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.drive_root import get_drive_root
from backend.services.drive_a_ai_client import SecureAIClient

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="sam_service")


def _prompt_json_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "sam.json",
        _CANONICAL_DRIVE_ROOT / "prompts" / "sam.json",
    ]


def _knowledge_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "sam_knowledge.md",
        _CANONICAL_DRIVE_ROOT / "prompts" / "sam_knowledge.md",
    ]


def _load_prompt_config() -> Dict[str, Any]:
    for candidate in _prompt_json_candidates():
        if candidate.exists():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("system_prompt"), str):
                raise ValueError(
                    f"panel=sam prompt config missing string system_prompt: {candidate}"
                )
            return data
    raise FileNotFoundError(
        f"panel=sam prompt config not found; tried: {_prompt_json_candidates()}"
    )


def _load_knowledge() -> str:
    for candidate in _knowledge_candidates():
        if candidate.exists():
            return candidate.read_text(encoding="utf-8").strip()
    raise FileNotFoundError(
        f"panel=sam knowledge file not found; tried: {_knowledge_candidates()}"
    )


_PROMPT_CONFIG = _load_prompt_config()
_KNOWLEDGE_TEXT = _load_knowledge()
SAM_CHAT_HISTORY_LIMIT = 12
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 is the proven visible-reply floor.
_SAM_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_SAM_EMPTY_RETRY_MAX_TOKENS = 8192
_SAM_EMPTY_FALLBACK_REPLY = (
    "Scorekeeper's table went quiet for a second. Ask me again and I'll pick the play back up."
)


def cap_sam_chat_messages(messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Keep only the latest Sam chat messages before model dispatch."""
    return list(messages or [])[-SAM_CHAT_HISTORY_LIMIT:]


def _build_system_prompt(extra_context: Optional[Dict[str, Any]]) -> str:
    sections = [
        _PROMPT_CONFIG["system_prompt"].strip(),
        "Score answers must come only from the provided score context; if that context is miss or unavailable, say so plainly.",
        f"## Knowledge Base\n\n{_KNOWLEDGE_TEXT}",
    ]

    if extra_context:
        context_text = json.dumps(extra_context, indent=2, default=str)
        sections.append(f"--- CURRENT CABINET CONTEXT ---\n{context_text}")

    return "\n\n".join(section.strip() for section in sections if section.strip())


def _extract_reply(result: Dict[str, Any]) -> str:
    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        parts = (candidates[0].get("content") or {}).get("parts", [])
        if isinstance(parts, list) and parts:
            text = parts[0].get("text", "")
            if text:
                return str(text).strip()

    # WHY(SAM-GROK-01): Grok (xAI) replies arrive in the OpenAI chat shape
    # (choices[0].message.content); without this branch a grok-routed panel
    # would silently fall back to the canned reply on every turn.
    choices = result.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()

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


def chat_with_sam(
    *,
    messages: List[Dict[str, str]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"

    logger.info(
        "panel=sam service_start cabinet_id=%s message_turns=%s",
        resolved_cabinet_id,
        len(messages or []),
    )

    normalized_messages: List[Dict[str, str]] = []
    for turn in messages or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            normalized_messages.append({"role": role, "content": content.strip()})
    normalized_messages = cap_sam_chat_messages(normalized_messages)

    if not normalized_messages:
        raise ValueError("panel=sam requires at least one non-empty message")

    system_prompt = _build_system_prompt(extra_context)

    result = client.call_ai(
        panel="sam",
        messages=normalized_messages,
        cabinet_id=resolved_cabinet_id,
        system=system_prompt,
        max_tokens=_SAM_CHAT_MAX_TOKENS,
        temperature=0.7,
    )

    reply = _extract_reply(result)
    if not reply:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=sam empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _SAM_CHAT_MAX_TOKENS,
            _SAM_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="sam",
            messages=normalized_messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_SAM_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
        )
        reply = _extract_reply(result)
        if not reply:
            logger.warning(
                "panel=sam empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _SAM_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _SAM_EMPTY_FALLBACK_REPLY

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=sam service_complete cabinet_id=%s provider=%s model=%s",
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
