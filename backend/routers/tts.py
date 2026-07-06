"""
TTS Router — bridges frontend speak() to ElevenLabs via Supabase Edge Function proxy.

POST /api/voice/tts
Body: { text, voice_profile, voice_id, model_id }
Returns: audio/mpeg stream
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["tts"])

# ── Voice Profile → ElevenLabs Voice ID Mapping ──────────────────────────────
# Reads from environment variables first (set in .env), falls back to defaults.
# IDs can be verified at: https://elevenlabs.io/voice-lab
DEFAULT_VOICE = "pFZP5JQG7iQjIQuC4Bku"  # ElevenLabs "Lily" — LoRa default

def _has_value(value: Optional[str]) -> bool:
    normalized = str(value or "").strip()
    return bool(normalized) and normalized.lower() != "placeholder-boot-only"


def _looks_like_jwt(value: Optional[str]) -> bool:
    token = str(value or "").strip()
    return token.startswith("eyJ") and len(token.split(".")) == 3


def _supabase_proxy_headers(device_id: Optional[str] = None) -> dict:
    service_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or os.getenv("SUPABASE_SERVICE_KEY")
        or ""
    )
    anon_key = os.getenv("SUPABASE_ANON_KEY") or ""
    if not _has_value(service_key):
        raise HTTPException(
            status_code=501,
            detail="TTS not configured (missing Supabase service key)",
        )
    bearer_key = service_key if _looks_like_jwt(service_key) else anon_key
    if not _looks_like_jwt(bearer_key):
        raise HTTPException(
            status_code=501,
            detail="TTS not configured (opaque service key requires SUPABASE_ANON_KEY)",
        )
    return {
        "Authorization": f"Bearer {bearer_key}",
        "apikey": service_key,
        "Content-Type": "application/json",
        **(
            {"x-device-id": device_id.strip()}
            if device_id and device_id.strip()
            else {"x-device-id": os.getenv("AA_DEVICE_ID") or "unknown-cabinet"}
        ),
    }


def _get_voice_profiles() -> dict:
    return {
        "dewey":   os.getenv("DEWEY_VOICE_ID",  "t0A4EWIngExKpUqW6AWI"),
        "lora":    os.getenv("LORA_VOICE_ID",    "EXAVITQu4vr4xnSDxMaL"),
        "blinky":  os.getenv("BLINKY_VOICE_ID",  "DTKMou8ccj1ZaWGBiotd"),
        "chuck":   os.getenv("CHUCK_VOICE_ID",   "OBLxU3DhFiBOh33EeRvi"),
        "wiz":     os.getenv("WIZ_VOICE_ID",     "JBFqnCBsd6RMkjVDRZzb"),
        "vicky":   os.getenv("VICKY_VOICE_ID",   "21m00Tcm4TlvDq8ikWAM"),
        "gunner":  os.getenv("GUNNER_VOICE_ID",  "BaM0BNY0ovEPFiJpeus8"),
        "doc":     os.getenv("DOC_VOICE_ID",     "onwK4e9ZLuTAKqWW03F9"),
        "sam":     os.getenv("SAM_VOICE_ID",     "nPczCjzI2devNBz1zQrb"),
    }


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice_profile: Optional[str] = None
    voice_id: Optional[str] = None
    model_id: Optional[str] = None


@router.post("/tts")
async def text_to_speech(request: Request, payload: TTSRequest):
    """
    Convert text to speech via ElevenLabs (proxied through Supabase Edge Function).

    Priority:
    1. Explicit voice_id (direct ElevenLabs ID)
    2. voice_profile mapping (e.g., 'chuck' -> 'OBLxU3DhFiBOh33EeRvi')
    3. Default voice
    """
    supabase_url = os.getenv("SUPABASE_URL")

    if not _has_value(supabase_url):
        logger.warning("SUPABASE_URL or SUPABASE_SERVICE_KEY not set — TTS unavailable")
        raise HTTPException(
            status_code=501,
            detail="TTS not configured (missing Supabase credentials)"
        )

    # Resolve voice ID
    resolved_voice_id = payload.voice_id
    if not resolved_voice_id and payload.voice_profile:
        resolved_voice_id = _get_voice_profiles().get(payload.voice_profile.lower())
        if not resolved_voice_id:
            logger.warning("Unknown voice_profile '%s', using default", payload.voice_profile)

    if not resolved_voice_id:
        resolved_voice_id = DEFAULT_VOICE

    # eleven_turbo_v2 is ~2x faster than eleven_monolingual_v1
    model_id = payload.model_id or "eleven_turbo_v2"

    # Build request to Supabase Edge Function
    proxy_url = f"{supabase_url}/functions/v1/elevenlabs-proxy"

    proxy_payload = {
        "text": payload.text,
        "voice_id": resolved_voice_id,
        "model_id": model_id,
        "optimize_streaming_latency": 3,  # Max latency optimization (0-4)
    }

    try:
        import httpx

        # Use streaming to start sending audio bytes to the frontend immediately
        # instead of buffering the entire response
        client = httpx.AsyncClient(timeout=30.0)

        try:
            req = client.build_request(
                "POST",
                proxy_url,
                json=proxy_payload,
                headers=_supabase_proxy_headers(request.headers.get("x-device-id")),
            )
            response = await client.send(req, stream=True)

            if response.status_code == 429:
                await response.aclose()
                await client.aclose()
                raise HTTPException(status_code=429, detail="ElevenLabs daily quota exceeded")

            if response.status_code != 200:
                body = (await response.aread()).decode("utf-8", errors="replace")[:200]
                await response.aclose()
                await client.aclose()
                logger.error("ElevenLabs proxy error: %s — %s", response.status_code, body)
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"ElevenLabs proxy returned {response.status_code}",
                )

            content_type = response.headers.get("content-type", "audio/mpeg")

            async def audio_stream():
                try:
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        yield chunk
                finally:
                    await response.aclose()
                    await client.aclose()

            return StreamingResponse(
                audio_stream(),
                media_type=content_type,
                headers={"Cache-Control": "no-cache"},
            )

        except Exception:
            await client.aclose()
            raise

    except httpx.HTTPError as exc:
        logger.error("TTS proxy request failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"TTS proxy error: {exc}")
    except ImportError:
        raise HTTPException(status_code=501, detail="httpx not installed — TTS unavailable")
