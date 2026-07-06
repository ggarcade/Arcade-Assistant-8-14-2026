"""
Blinky chat service.

Routes Blinky AI calls through SecureAIClient using panel=blinky. The
blinky_constitution module owns mode/audience normalization, deterministic
routing, direct templates (capability discovery, V1 cabinet-wide boundary),
and the writable-vs-ephemeral access table that the prompt references.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from backend.constants.drive_root import get_drive_root
from backend.services.blinky_constitution import (
    capability_registry_for_prompt,
    detect_direct_template,
    normalize_mode,
    normalize_session_audience,
    route_for_text,
)
from backend.services.drive_a_ai_client import SecureAIClient

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="blinky_chat_service")
_PROMPT_CACHE: Dict[str, str] = {}
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 is the proven visible-reply floor.
_BLINKY_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_BLINKY_EMPTY_RETRY_MAX_TOKENS = 8192
_BLINKY_EMPTY_FALLBACK_REPLY = (
    "Lights flickered on my end. Ask me again and I'll get the cabinet colors back in line."
)


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "blinky.prompt",
        _CANONICAL_DRIVE_ROOT / "prompts" / "blinky.prompt",
    ]


def _knowledge_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "blinky_knowledge.md",
        _CANONICAL_DRIVE_ROOT / "prompts" / "blinky_knowledge.md",
    ]


def _load_optional_knowledge_pack() -> str:
    for candidate in _knowledge_candidates():
        if candidate.exists():
            return candidate.read_text(encoding="utf-8").strip()
    return ""


def _append_knowledge_pack(prompt: str, knowledge_text: str) -> str:
    if not knowledge_text:
        return prompt
    return (
        f"{prompt}\n\n"
        "--- BLINKY DIAGNOSTIC KNOWLEDGE PACK ---\n"
        f"{knowledge_text}"
    )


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
            f"panel=blinky prompt file not found; tried: {_prompt_candidates()}"
        )

    knowledge_text = _load_optional_knowledge_pack()

    if "---DIAGNOSIS---" in prompt_text:
        chat_prompt, diagnosis_prompt = prompt_text.split("---DIAGNOSIS---", 1)
        _PROMPT_CACHE["chat"] = _append_knowledge_pack(
            chat_prompt.strip(),
            knowledge_text,
        )
        _PROMPT_CACHE["diagnosis"] = _append_knowledge_pack(
            diagnosis_prompt.strip(),
            knowledge_text,
        )
    else:
        cleaned = prompt_text.strip()
        _PROMPT_CACHE["chat"] = _append_knowledge_pack(cleaned, knowledge_text)
        _PROMPT_CACHE["diagnosis"] = _append_knowledge_pack(cleaned, knowledge_text)

    return _PROMPT_CACHE


def _build_system_prompt(
    *,
    extra_context: Optional[Dict[str, Any]],
    is_diagnosis_mode: bool,
    turn_mode: Optional[str] = None,
    session_audience: Optional[str] = None,
) -> str:
    variants = _load_prompt_variants()
    prompt = variants["diagnosis"] if is_diagnosis_mode else variants["chat"]

    mode = normalize_mode(turn_mode, diagnosis_mode=is_diagnosis_mode)
    audience = normalize_session_audience(session_audience)
    constitution_context = {
        "conversationMode": mode,
        "sessionAudience": audience,
        "blinkyConstitution": capability_registry_for_prompt(),
    }
    merged_context: Dict[str, Any] = {"constitution": constitution_context}
    if extra_context:
        merged_context["cabinet"] = extra_context

    context_text = json.dumps(merged_context, indent=2, default=str)
    return f"{prompt}\n\n--- CURRENT CABINET CONTEXT ---\n{context_text}"


def _extract_reply(result: Dict[str, Any]) -> str:
    candidates = result.get("candidates")
    if isinstance(candidates, list) and candidates:
        parts = (candidates[0].get("content") or {}).get("parts", [])
        if isinstance(parts, list) and parts:
            text_parts = [
                str(part.get("text", "")).strip()
                for part in parts
                if isinstance(part, dict) and part.get("text")
            ]
            merged = "\n".join(part for part in text_parts if part).strip()
            if merged:
                return merged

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


def _strip_turn_context_tag(reply: str) -> str:
    # Gemini can echo Blinky's internal routing tag; strip it before UI/TTS sees it.
    return re.sub(r"(?i)\[mode=[^\];]*;\s*audience=[^\]]*\]\s*", "", reply).strip()


def _provider_failure_fallback_reply(*, provider_error: Exception) -> str:
    """Return a truthful local answer when cloud AI is exhausted or rate-limited."""
    logger.warning(
        "panel=blinky provider_failure_readiness_local_summary provider_error=%s",
        type(provider_error).__name__,
    )
    return (
        "Blinky's AI provider is unavailable right now, so I'm using local readiness. "
        "Status: degraded. LEDBlinky software checks can continue, but physical LED proof "
        "still requires the cabinet LED output, channel map, and native LEDBlinky/LED-Wiz "
        "proof. Next action: open the LED panel and run Device Doctor or roll-call before "
        "claiming cabinet lighting is ready."
    )


def chat_with_blinky(
    *,
    message: str,
    history: List[Dict[str, str]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
    is_diagnosis_mode: bool = False,
    turn_mode: Optional[str] = None,
    session_audience: Optional[str] = None,
) -> Dict[str, Any]:
    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"
    mode = normalize_mode(turn_mode, diagnosis_mode=is_diagnosis_mode)
    audience = normalize_session_audience(session_audience)

    logger.info(
        "panel=blinky service_start cabinet_id=%s requested_diagnosis_mode=%s mode=%s audience=%s history_turns=%s",
        resolved_cabinet_id,
        is_diagnosis_mode,
        mode,
        audience,
        len(history or []),
    )

    routed = route_for_text(message, mode=mode, session_audience=audience)
    if routed:
        return {
            "reply": routed["message"],
            "provider": "deterministic",
            "model": "blinky_constitution",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "routed": routed,
        }

    direct = detect_direct_template(
        message,
        mode=mode,
        session_audience=audience,
        has_prior_turns=bool(history),
    )
    if direct:
        return {
            "reply": direct["message"],
            "provider": "deterministic",
            "model": "blinky_constitution",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
            "directTemplate": direct["situation"],
        }

    messages: List[Dict[str, str]] = []
    for turn in history or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            turn_mode_tag = normalize_mode(turn.get("mode"), diagnosis_mode=is_diagnosis_mode)
            turn_audience = normalize_session_audience(turn.get("sessionAudience"))
            tagged_content = (
                f"[mode={turn_mode_tag}; audience={turn_audience}] "
                f"{content.strip()}"
            )
            messages.append({"role": role, "content": tagged_content})
    messages.append(
        {
            "role": "user",
            "content": f"[mode={mode}; audience={audience}] {message.strip()}",
        }
    )

    system_prompt = _build_system_prompt(
        extra_context=extra_context,
        is_diagnosis_mode=is_diagnosis_mode,
        turn_mode=mode,
        session_audience=audience,
    )

    try:
        result = client.call_ai(
            panel="blinky",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_BLINKY_CHAT_MAX_TOKENS,
            temperature=0.7,
        )
    except (requests.HTTPError, requests.RequestException) as exc:
        logger.warning(
            "panel=blinky provider_failure_local_fallback cabinet_id=%s error=%s",
            resolved_cabinet_id,
            type(exc).__name__,
        )
        return {
            "reply": _provider_failure_fallback_reply(provider_error=exc),
            "provider": "local",
            "model": "provider-unavailable",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
            "turnMode": mode,
            "sessionAudience": audience,
        }

    reply = _strip_turn_context_tag(_extract_reply(result))
    if not reply:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=blinky empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _BLINKY_CHAT_MAX_TOKENS,
            _BLINKY_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="blinky",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_BLINKY_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
        )
        reply = _strip_turn_context_tag(_extract_reply(result))
        if not reply:
            logger.warning(
                "panel=blinky empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _BLINKY_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _strip_turn_context_tag(_BLINKY_EMPTY_FALLBACK_REPLY)

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=blinky service_complete cabinet_id=%s provider=%s model=%s",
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
        "turnMode": mode,
        "sessionAudience": audience,
    }
