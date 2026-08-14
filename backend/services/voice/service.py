"""Voice service with non-mutating lighting intent processing."""

import asyncio
from typing import AsyncGenerator, Dict, Any, Optional
from datetime import datetime
import structlog

from .models import LightingIntent, LightingCommand
from .parser import get_parser
from .command_buffer import get_command_buffer

logger = structlog.get_logger(__name__)


class VoiceService:
    """
    Voice service orchestrating STT, TTS, and lighting proposals.

    Voice may interpret and stage a lighting request, but only an on-screen
    confirmation flow may hand an approved mutation to the commercial owner.
    """

    def __init__(self, led_service=None, supabase_client=None):
        """Initialize VoiceService.

        Args:
            led_service: Deprecated compatibility argument. Physical LED
                         services are deliberately ignored.
            supabase_client: Supabase client for command logging.
                             If None, commands are not logged remotely.
        """
        if led_service is not None:
            logger.warning("voice_physical_service_ignored")
        self.led_service = None
        self.supabase = supabase_client
        self.parser = get_parser()
        self.buffer = get_command_buffer()

    async def process_lighting_command(
        self,
        transcript: str,
        user_id: Optional[str] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Parse and stage a lighting proposal from a voice transcript.

        Yields progress updates without changing cabinet output.
        """
        logger.info("processing_lighting_command",
                   transcript=transcript,
                   user_id=user_id)

        yield {"status": "parsing", "transcript": transcript}

        try:
            intent = await self.parser.parse(transcript)

            if not intent:
                yield {
                    "status": "error",
                    "error": "Could not understand lighting command",
                    "suggestion": "Try 'light P1 red' or 'dim all lights'"
                }
                return

            yield {
                "status": "parsed",
                "intent": intent.dict(),
                "confidence": intent.confidence
            }

            if intent.confidence < 0.7:
                yield {
                    "status": "low_confidence",
                    "intent": intent.dict(),
                    "message": "Did you mean this?",
                    "requires_confirmation": True
                }
                await asyncio.sleep(0.5)

            if user_id:
                enqueued = await self.buffer.enqueue(intent, user_id)
                if not enqueued:
                    yield {
                        "status": "error",
                        "error": "Too many commands. Slow down!",
                        "rate_limit": True
                    }
                    return

            yield {
                "status": "preview_ready",
                "target": intent.target,
                "requires_confirmation": True,
            }
            logger.info("voice_lighting_proposal_ready", intent=intent.dict())
            success = True

            if self.supabase:
                await self._log_command(transcript, intent, user_id, applied=False)

            yield {
                "status": "complete",
                "success": success,
                "applied": False,
                "requires_confirmation": True,
                "intent": intent.dict(),
                "tts_response": self._generate_tts_response(intent, success)
            }

        except Exception as e:
            logger.error("lighting_command_failed", error=str(e), transcript=transcript)
            yield {
                "status": "error",
                "error": str(e),
                "transcript": transcript
            }

    def _hex_to_rgb(self, hex_color: str) -> tuple:
        """Convert hex color to RGB tuple."""
        hex_color = hex_color.lstrip('#')
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

    def _target_to_led_ids(self, target: str) -> int:
        """Convert target to LED IDs."""
        mapping = {
            'p1': 0,
            'p2': 4,
            'p3': 8,
            'p4': 12,
            'all': list(range(16))
        }

        return mapping.get(target, 0)

    async def _log_command(
        self,
        transcript: str,
        intent: LightingIntent,
        user_id: Optional[str],
        applied: bool
    ):
        """Log command to Supabase."""
        if not self.supabase:
            return []
        try:
            command = LightingCommand(
                transcript=transcript,
                intent=intent,
                user_id=user_id,
                timestamp=datetime.utcnow().isoformat(),
                applied=applied
            )

            await asyncio.to_thread(
                self.supabase.table('voice_commands')
                .insert(command.dict())
                .execute
            )

            logger.info("command_logged", transcript=transcript, applied=applied)
            return []

        except Exception as e:
            logger.warning("command_log_skipped", error=str(e))
            return []

    def _generate_tts_response(self, intent: LightingIntent, success: bool) -> str:
        """Generate a spoken proposal acknowledgement."""
        if not success:
            return "Sorry, I couldn't prepare that lighting request."

        responses = {
            'color': f"Color preview ready for {intent.target}",
            'dim': f"Dim preview ready for {intent.target}",
            'flash': f"Flash preview ready for {intent.target}",
            'off': f"Lights-off preview ready for {intent.target}",
            'pattern': f"{intent.pattern} pattern preview ready"
        }

        return responses.get(intent.action, "Lighting preview ready")
