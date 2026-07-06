"""
Centralized AI model configuration for Arcade Assistant backend callers.

Runtime authority is Supabase panel_config first and GEMINI_MODEL second; the
hardcoded value below is only the last-resort fallback for direct backend calls.
"""

import logging
import os

logger = logging.getLogger(__name__)

# Cross-language fallback mirror: gateway/services/panel_config_resolver.js uses
# the same owner-approved last resort because Python cannot import the JS module.
GEMINI_HARDCODED_FALLBACK_MODEL = "gemini-2.0-flash"


def _resolve_gemini_model() -> str:
    env_model = (os.getenv("GEMINI_MODEL") or "").strip()
    if env_model:
        # Env overrides are allowed, but non-fleet values must be visible so model split-brain is not silent.
        if env_model != GEMINI_HARDCODED_FALLBACK_MODEL:
            logger.warning(
                "panel=backend_direct using GEMINI_MODEL env override=%s; hardcoded fallback remains %s",
                env_model,
                GEMINI_HARDCODED_FALLBACK_MODEL,
            )
        return env_model

    logger.warning(
        "panel=backend_direct using hardcoded model fallback=%s because GEMINI_MODEL is absent; "
        "runtime authority is Supabase panel_config plus GEMINI_MODEL",
        GEMINI_HARDCODED_FALLBACK_MODEL,
    )
    return GEMINI_HARDCODED_FALLBACK_MODEL


GEMINI_MODEL = _resolve_gemini_model()

# Derived endpoint for services that call Gemini directly rather than via proxy.
GEMINI_ENDPOINT = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)
