"""
Chuck chat service.

Routes Chuck AI calls through SecureAIClient using panel=chuck.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from backend.constants.drive_root import get_drive_root
from backend.services.chuck_constitution import (
    capability_registry_for_prompt,
    detect_direct_template,
    normalize_mode,
    normalize_session_audience,
    route_for_text,
)
from backend.services.chuck_readiness_service import build_chuck_readiness
from backend.services.chuck_cabinet_snapshot import build_chuck_cabinet_snapshot
from backend.services.drive_a_ai_client import SecureAIClient
from backend.services.usb_detector import detect_arcade_boards

logger = logging.getLogger(__name__)

_CANONICAL_DRIVE_ROOT = get_drive_root(context="chuck_service")
_PROMPT_CACHE: Dict[str, str] = {}
# Gemini 2.5 Pro spends hidden reasoning tokens; 4096 avoids empty visible replies.
_CHUCK_CHAT_MAX_TOKENS = 4096
# One retry gets extra headroom before falling back for the cabinet user.
_CHUCK_EMPTY_RETRY_MAX_TOKENS = 8192
_CHUCK_EMPTY_FALLBACK_REPLY = (
    "I'm having trouble with that one -- give me a second and ask again."
)

_LIVE_BOARD_CONTEXT_FIELDS = (
    "name",
    "vid",
    "pid",
    "vid_pid",
    "vendor",
    "manufacturer",
    "board_type",
    "board_class",
    "players",
    "xinput_interfaces",
    "xinput_nodes",
    "confidence",
    "registry_id",
    "authority_status",
    "requires_operator_declaration",
    "source",
    "detection_source",
)


def _compact_live_board(board: Dict[str, Any]) -> Dict[str, Any]:
    return {
        field: board.get(field)
        for field in _LIVE_BOARD_CONTEXT_FIELDS
        if board.get(field) is not None
    }


def _build_live_hardware_context() -> Dict[str, Any]:
    """Return concise canonical hardware truth for every non-routed Chuck turn."""
    try:
        boards = [
            board
            for board in detect_arcade_boards()
            if isinstance(board, dict) and board.get("detected", True)
        ]
    except Exception as exc:
        logger.warning("panel=chuck live_hardware_context_unavailable error=%s", type(exc).__name__)
        return {
            "status": "unavailable",
            "connected_board": None,
            "source": "canonical_board_lane",
        }

    primary = next(
        (
            board
            for board in boards
            if board.get("authority_status") == "cabinet_authoritative"
        ),
        None,
    )
    if primary is None:
        primary = next(
            (board for board in boards if board.get("board_class") == "cabinet_encoder"),
            boards[0] if boards else None,
        )

    try:
        cabinet_snapshot = build_chuck_cabinet_snapshot(
            _CANONICAL_DRIVE_ROOT,
            live_boards=boards,
        )
    except Exception as exc:
        logger.warning("panel=chuck cabinet_snapshot_unavailable error=%s", type(exc).__name__)
        cabinet_snapshot = {
            "ready": False,
            "blockers": [{"code": "snapshot_unavailable", "detail": str(exc)}],
        }

    return {
        "status": "connected" if primary else "not_detected",
        "connected_board": _compact_live_board(primary) if primary else None,
        "detected_boards": [_compact_live_board(board) for board in boards],
        "source": "canonical_board_lane",
        "cabinet_snapshot": cabinet_snapshot,
        "truth_note": (
            "Live canonical detection is authoritative for what is physically connected; "
            "saved controls.json board identity is configuration history, not live proof."
        ),
    }


def _prompt_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "controller_chuck.prompt",
        _CANONICAL_DRIVE_ROOT / "prompts" / "controller_chuck.prompt",
    ]


def _knowledge_candidates() -> List[Path]:
    project_root = Path(__file__).resolve().parents[2]
    return [
        project_root / "prompts" / "chuck_knowledge.md",
        _CANONICAL_DRIVE_ROOT / "prompts" / "chuck_knowledge.md",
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
            f"panel=chuck prompt file not found; tried: {_prompt_candidates()}"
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
    turn_mode: str,
    session_audience: str,
) -> str:
    variants = _load_prompt_variants()
    prompt = variants["diagnosis"] if is_diagnosis_mode else variants["chat"]
    constitution_context = {
        "conversationMode": turn_mode,
        "sessionAudience": session_audience,
        "chuckConstitution": capability_registry_for_prompt(),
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
    # Gemini can echo Chuck's internal routing tag; strip it before UI/TTS sees it.
    return re.sub(r"(?i)\[mode=[^\];]*;\s*audience=[^\]]*\]\s*", "", reply).strip()


def _provider_failure_fallback_reply(
    *,
    provider_error: Exception,
) -> str:
    """Return a truthful local answer when cloud AI is exhausted or rate-limited."""
    try:
        readiness = build_chuck_readiness(_CANONICAL_DRIVE_ROOT)
        status = str(readiness.get("status") or "unknown").replace("_", " ")
        summary = str(readiness.get("summary") or "Chuck readiness is unavailable.")
        next_action = str(readiness.get("next_action") or "").strip()
    except Exception as exc:
        logger.warning(
            "panel=chuck provider_failure_readiness_unavailable provider_error=%s readiness_error=%s",
            type(provider_error).__name__,
            type(exc).__name__,
        )
        status = "degraded"
        summary = "Chuck can answer locally, but arcade-control readiness could not be rebuilt for this turn."
        next_action = "Open Chuck readiness and run Test controls again."

    parts = [
        f"Chuck's AI provider is unavailable right now, so I'm using local readiness. Status: {status}.",
        summary,
    ]
    if next_action:
        parts.append(f"Next action: {next_action}")
    return " ".join(parts)


def chat_with_chuck(
    *,
    message: str,
    history: List[Dict[str, Any]],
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
        "panel=chuck service_start cabinet_id=%s requested_diagnosis_mode=%s mode=%s audience=%s history_turns=%s",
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
            "model": "chuck_constitution",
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
            "model": "chuck_constitution",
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
    messages.append({"role": "user", "content": f"[mode={mode}; audience={audience}] {message.strip()}"})

    cabinet_context = dict(extra_context or {})
    # Backend-owned hardware evidence deliberately overrides any browser-supplied
    # value carrying the same key; the AI must not trust stale UI state here.
    cabinet_context["live_hardware"] = _build_live_hardware_context()

    system_prompt = _build_system_prompt(
        extra_context=cabinet_context,
        is_diagnosis_mode=is_diagnosis_mode,
        turn_mode=mode,
        session_audience=audience,
    )

    try:
        result = client.call_ai(
            panel="chuck",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_CHUCK_CHAT_MAX_TOKENS,
            temperature=0.7,
        )
    except (requests.HTTPError, requests.RequestException) as exc:
        logger.warning(
            "panel=chuck provider_failure_local_fallback cabinet_id=%s error=%s",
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
            "panel=chuck empty_response_retry cabinet_id=%s provider=%s model=%s stop_reason=%s max_tokens=%s retry_max_tokens=%s",
            resolved_cabinet_id,
            result.get("provider", "unknown"),
            result.get("model", "unknown"),
            first_stop_reason,
            _CHUCK_CHAT_MAX_TOKENS,
            _CHUCK_EMPTY_RETRY_MAX_TOKENS,
        )
        result = client.call_ai(
            panel="chuck",
            messages=messages,
            cabinet_id=resolved_cabinet_id,
            system=system_prompt,
            max_tokens=_CHUCK_EMPTY_RETRY_MAX_TOKENS,
            temperature=0.7,
        )
        reply = _strip_turn_context_tag(_extract_reply(result))
        if not reply:
            logger.warning(
                "panel=chuck empty_response_fallback cabinet_id=%s provider=%s model=%s first_stop_reason=%s retry_stop_reason=%s retry_max_tokens=%s",
                resolved_cabinet_id,
                result.get("provider", "unknown"),
                result.get("model", "unknown"),
                first_stop_reason,
                _extract_stop_reason(result),
                _CHUCK_EMPTY_RETRY_MAX_TOKENS,
            )
            # Keep the cabinet user out of a hard 422 while logs retain the model failure trail.
            reply = _CHUCK_EMPTY_FALLBACK_REPLY

    provider = result.get("provider", "unknown")
    model = result.get("model", "unknown")
    logger.info(
        "panel=chuck service_complete cabinet_id=%s provider=%s model=%s",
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
