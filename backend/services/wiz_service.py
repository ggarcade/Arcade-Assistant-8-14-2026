"""
Wiz chat service.

Routes Wiz AI calls through SecureAIClient using panel=wiz.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.drive_root import get_drive_root
from backend.services.drive_a_ai_client import SecureAIClient
from backend.services.wiz_constitution import (
    detect_direct_template,
    normalize_mode,
    normalize_session_audience,
    route_for_text,
)

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="wiz_service")
_PROMPT_CACHE: Dict[str, str] = {}
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 avoids empty visible replies.
_WIZ_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_WIZ_EMPTY_RETRY_MAX_TOKENS = 8192
_WIZ_EMPTY_FALLBACK_REPLY = (
    "I'm having trouble with that one -- give me a second and ask again."
)


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "controller_wizard.prompt",
        _CANONICAL_DRIVE_ROOT / "prompts" / "controller_wizard.prompt",
    ]


def _knowledge_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "wiz_knowledge.md",
        _CANONICAL_DRIVE_ROOT / "prompts" / "wiz_knowledge.md",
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
            f"panel=wiz prompt file not found; tried: {_prompt_candidates()}"
        )

    if "---DIAGNOSIS---" in prompt_text:
        chat_prompt, diagnosis_prompt = prompt_text.split("---DIAGNOSIS---", 1)
        _PROMPT_CACHE["chat"] = chat_prompt.strip()
        _PROMPT_CACHE["diagnosis"] = diagnosis_prompt.strip()
    else:
        cleaned = prompt_text.strip()
        _PROMPT_CACHE["chat"] = cleaned
        _PROMPT_CACHE["diagnosis"] = cleaned

    knowledge_text = ""
    for candidate in _knowledge_candidates():
        if candidate.exists():
            knowledge_text = candidate.read_text(encoding="utf-8").strip()
            break

    if knowledge_text:
        _PROMPT_CACHE["chat"] = f'{_PROMPT_CACHE["chat"]}\n\n--- KNOWLEDGE BASE ---\n{knowledge_text}'
        _PROMPT_CACHE["diagnosis"] = (
            f'{_PROMPT_CACHE["diagnosis"]}\n\n--- KNOWLEDGE BASE ---\n{knowledge_text}'
        )

    return _PROMPT_CACHE


def _build_system_prompt(
    *,
    extra_context: Optional[Dict[str, Any]],
    is_diagnosis_mode: bool,
) -> str:
    variants = _load_prompt_variants()
    prompt = variants["diagnosis"] if is_diagnosis_mode else variants["chat"]
    if not extra_context:
        return prompt

    context_text = json.dumps(extra_context, indent=2, default=str)
    return f"{prompt}\n\n--- CURRENT CABINET CONTEXT ---\n{context_text}"


def _format_mode_tagged_content(
    *,
    content: str,
    mode: Optional[str] = None,
    session_audience: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> str:
    tags: List[str] = []
    if mode:
        tags.append(f"mode={normalize_mode(mode)}")
    if session_audience:
        tags.append(f"sessionAudience={normalize_session_audience(session_audience)}")
    if timestamp:
        tags.append(f"timestamp={timestamp}")
    if not tags:
        return content.strip()
    return f"[{'; '.join(tags)}]\n{content.strip()}"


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


def _strip_turn_context_tag(reply: str) -> str:
    # Gemini can echo Wiz's internal routing tag; strip it before UI/TTS sees it.
    return re.sub(
        r"(?i)\[mode=[^\];]*;\s*(?:session)?audience=[^\]]*\]\s*",
        "",
        reply,
    ).strip()


def chat_with_wiz(
    *,
    message: str,
    history: List[Dict[str, Any]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
    is_diagnosis_mode: bool = False,
    turn_mode: Optional[str] = None,
    session_audience: Optional[str] = None,
) -> Dict[str, Any]:
    resolved_cabinet_id = cabinet_id or "unknown-cabinet"
    resolved_mode = normalize_mode(turn_mode, diagnosis_mode=is_diagnosis_mode)
    resolved_audience = normalize_session_audience(
        session_audience
        or (extra_context or {}).get("sessionAudience")
        or ((extra_context or {}).get("conversation") or {}).get("sessionAudience")
    )

    logger.info(
        "panel=wiz service_start cabinet_id=%s requested_diagnosis_mode=%s mode=%s session_audience=%s history_turns=%s",
        resolved_cabinet_id,
        is_diagnosis_mode,
        resolved_mode,
        resolved_audience,
        len(history or []),
    )

    routed = route_for_text(
        message,
        mode=resolved_mode,
        session_audience=resolved_audience,
    )
    if routed:
        logger.info(
            "panel=wiz deterministic_route target=%s reason=%s mode=%s session_audience=%s",
            routed["targetGem"],
            routed["reason"],
            resolved_mode,
            resolved_audience,
        )
        return {
            "reply": routed["message"],
            "provider": "deterministic",
            "model": "wiz_constitution",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
        }

    direct = detect_direct_template(
        message,
        mode=resolved_mode,
        session_audience=resolved_audience,
        has_prior_turns=bool(history),
    )
    if direct:
        logger.info(
            "panel=wiz deterministic_template situation=%s mode=%s session_audience=%s",
            direct["situation"],
            resolved_mode,
            resolved_audience,
        )
        return {
            "reply": direct["message"],
            "provider": "deterministic",
            "model": "wiz_constitution",
            "cabinet_id": resolved_cabinet_id,
            "isDiagnosisMode": bool(is_diagnosis_mode),
        }

    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"

    messages: List[Dict[str, str]] = []
    for turn in history or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append(
                {
                    "role": role,
                    "content": _format_mode_tagged_content(
                        content=content,
                        mode=turn.get("mode"),
                        session_audience=turn.get("sessionAudience"),
                        timestamp=turn.get("timestamp"),
                    ),
                }
            )
    messages.append(
        {
            "role": "user",
            "content": _format_mode_tagged_content(
                content=message,
                mode=resolved_mode,
                session_audience=resolved_audience,
            ),
        }
    )

    system_prompt = _build_system_prompt(
        extra_context=extra_context,
        is_diagnosis_mode=is_diagnosis_mode,
    )

    result = client.call_ai(
        panel="wiz",
        messages=messages,
        cabinet_id=resolved_cabinet_id,
        system=system_prompt,
        max_tokens=_WIZ_CHAT_MAX_TOKENS,
        temperature=0.7,
    )

    reply = _strip_turn_context_tag(_extract_reply(result))
    if not reply:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=wiz empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _WIZ_CHAT_MAX_TOKENS,
            _WIZ_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="wiz",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_WIZ_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
        )
        reply = _strip_turn_context_tag(_extract_reply(result))
        if not reply:
            logger.warning(
                "panel=wiz empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _WIZ_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _WIZ_EMPTY_FALLBACK_REPLY

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=wiz service_complete cabinet_id=%s provider=%s model=%s",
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
