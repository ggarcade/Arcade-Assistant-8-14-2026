"""
Doc chat service.

Routes Doc AI calls through SecureAIClient using panel=doc.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.constants.drive_root import get_drive_root_or_none
from backend.services.doc_constitution import capability_registry_for_prompt
from backend.services.drive_a_ai_client import SecureAIClient

logger = logging.getLogger(__name__)

_PROMPT_CACHE: Optional[str] = None
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 is the proven visible-reply floor.
_DOC_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_DOC_EMPTY_RETRY_MAX_TOKENS = 8192
_DOC_EMPTY_FALLBACK_REPLY = (
    "I'm having trouble reading the system right now -- give me a moment and ask again."
)


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    candidates = [project_root / "prompts" / "doc.prompt"]
    drive_root = get_drive_root_or_none()
    if drive_root is not None:
        # WHY: first-boot clones may not have AA_DRIVE_ROOT yet; Doc chat must
        # still import and load the repo prompt before identity provisioning.
        candidates.append(drive_root / "prompts" / "doc.prompt")
    return candidates


def _load_prompt() -> str:
    global _PROMPT_CACHE
    if _PROMPT_CACHE is not None:
        return _PROMPT_CACHE

    for candidate in _prompt_candidates():
        if candidate.exists():
            _PROMPT_CACHE = candidate.read_text(encoding="utf-8").strip()
            return _PROMPT_CACHE

    raise FileNotFoundError(f"panel=doc prompt file not found; tried: {_prompt_candidates()}")


def _build_system_prompt(extra_context: Optional[Dict[str, Any]]) -> str:
    prompt = _load_prompt()
    merged_context: Dict[str, Any] = {
        "docConstitution": capability_registry_for_prompt(),
    }
    if extra_context:
        merged_context["cabinet"] = extra_context

    context_text = json.dumps(merged_context, indent=2, default=str)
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


def chat_with_doc(
    *,
    message: str,
    history: List[Dict[str, str]],
    cabinet_id: Optional[str],
    extra_context: Optional[Dict[str, Any]] = None,
    is_diagnosis_mode: bool = False,
) -> Dict[str, Any]:
    client = SecureAIClient()
    resolved_cabinet_id = cabinet_id or client.cabinet_id or "unknown-cabinet"
    effective_diagnosis_mode = True

    logger.info(
        "panel=doc service_start cabinet_id=%s requested_diagnosis_mode=%s effective_diagnosis_mode=%s history_turns=%s",
        resolved_cabinet_id,
        is_diagnosis_mode,
        effective_diagnosis_mode,
        len(history or []),
    )

    messages: List[Dict[str, str]] = []
    for turn in history or []:
        role = turn.get("role")
        content = turn.get("content")
        if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content.strip()})
    messages.append({"role": "user", "content": message.strip()})

    system_prompt = _build_system_prompt(extra_context)

    result = client.call_ai(
        panel="doc",
        messages=messages,
        cabinet_id=resolved_cabinet_id,
        system=system_prompt,
        max_tokens=_DOC_CHAT_MAX_TOKENS,
        temperature=0.4,
    )

    reply = _extract_reply(result)
    if not reply:
        first_stop_reason = _extract_stop_reason(result)
        logger.warning(
            "panel=doc empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _DOC_CHAT_MAX_TOKENS,
            _DOC_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="doc",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_DOC_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.4,
        )
        reply = _extract_reply(result)
        if not reply:
            logger.warning(
                "panel=doc empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _DOC_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _DOC_EMPTY_FALLBACK_REPLY

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=doc service_complete cabinet_id=%s provider=%s model=%s",
        resolved_cabinet_id,
        provider,
        model,
    )

    return {
        "reply": reply,
        "provider": provider,
        "model": model,
        "cabinet_id": resolved_cabinet_id,
        "isDiagnosisMode": effective_diagnosis_mode,
    }
