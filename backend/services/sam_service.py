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


def _build_system_prompt(extra_context: Optional[Dict[str, Any]]) -> str:
    sections = [
        _PROMPT_CONFIG["system_prompt"].strip(),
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

    if not normalized_messages:
        raise ValueError("panel=sam requires at least one non-empty message")

    result = client.call_ai(
        panel="sam",
        messages=normalized_messages,
        cabinet_id=resolved_cabinet_id,
        system=_build_system_prompt(extra_context),
        max_tokens=1024,
        temperature=0.7,
    )

    reply = _extract_reply(result)
    if not reply:
        raise ValueError("panel=sam SecureAIClient returned an empty response")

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
