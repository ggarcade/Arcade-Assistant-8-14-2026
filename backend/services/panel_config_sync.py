"""
Realtime invalidation for SecureAIClient panel_config cache.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Optional

from backend.services.drive_a_ai_client import SecureAIClient

try:
    from realtime.types import (
        RealtimePostgresChangesListenEvent,
        RealtimeSubscribeStates,
    )
    from supabase import create_async_client
except ImportError:  # pragma: no cover - exercised only when dependency is missing
    RealtimePostgresChangesListenEvent = None
    RealtimeSubscribeStates = None
    create_async_client = None


logger = logging.getLogger(__name__)


def _looks_like_jwt(value: Optional[str]) -> bool:
    token = str(value or "").strip()
    return token.startswith("eyJ") and len(token.split(".")) == 3


class PanelConfigSync:
    def __init__(self, client: SecureAIClient):
        self.client = client
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            logger.info("panel_config sync listener already running")
            return True
        if create_async_client is None or RealtimePostgresChangesListenEvent is None:
            logger.warning(
                "panel_config sync listener unavailable; Supabase Realtime dependency missing"
            )
            return False

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_thread,
            name="panel-config-sync",
            daemon=True,
        )
        self._thread.start()
        logger.info("panel_config sync listener started")
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        logger.info("panel_config sync listener stopped")

    def _run_thread(self) -> None:
        try:
            asyncio.run(self._run_forever())
        except Exception:  # pragma: no cover - defensive logging
            logger.exception("panel_config sync terminated unexpectedly")

    async def _run_forever(self) -> None:
        realtime_key = getattr(self.client, "supabase_realtime_key", None)
        if not self.client.supabase_url or not _looks_like_jwt(realtime_key):
            logger.warning(
                "panel_config sync listener unavailable; Supabase Realtime requires SUPABASE_ANON_KEY JWT"
            )
            return

        backoff = 1
        while not self._stop_event.is_set():
            try:
                await self._subscribe_once()
                backoff = 1
            except ConnectionError as exc:
                if self._stop_event.is_set():
                    break
                logger.warning(
                    "%s; retrying in %ss",
                    exc,
                    backoff,
                )
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
            except Exception:
                if self._stop_event.is_set():
                    break
                logger.exception(
                    "panel_config Realtime connection dropped; retrying in %ss",
                    backoff,
                )
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)

    async def _subscribe_once(self) -> None:
        async_client = await create_async_client(
            self.client.supabase_url,
            self.client.supabase_realtime_key,
        )
        disconnect_event = asyncio.Event()

        def on_change(payload: Any) -> None:
            self._invalidate_from_payload(payload)

        def on_subscribe(status: Any, error: Optional[Exception]) -> None:
            if status in {
                RealtimeSubscribeStates.CHANNEL_ERROR,
                RealtimeSubscribeStates.CLOSED,
                RealtimeSubscribeStates.TIMED_OUT,
            }:
                if error:
                    logger.warning("panel_config Realtime status=%s error=%s", status, error)
                else:
                    logger.warning("panel_config Realtime status=%s", status)
                disconnect_event.set()

        channel = async_client.channel("panel-config-sync")
        channel.on_postgres_changes(
            RealtimePostgresChangesListenEvent.All,
            on_change,
            table="panel_config",
            schema="public",
        )
        await channel.subscribe(on_subscribe)

        try:
            while not self._stop_event.is_set() and not disconnect_event.is_set():
                await asyncio.sleep(0.5)
        finally:
            try:
                await channel.unsubscribe()
            except Exception:
                logger.debug("panel_config channel unsubscribe failed", exc_info=True)
            try:
                await async_client.remove_channel(channel)
            except Exception:
                logger.debug("panel_config channel removal failed", exc_info=True)

        if disconnect_event.is_set():
            raise ConnectionError("panel_config Realtime channel disconnected")

    def _invalidate_from_payload(self, payload: Any) -> None:
        data = getattr(payload, "data", payload) or {}
        record = data.get("record") or data.get("new") or {}
        old_record = data.get("old_record") or data.get("old") or {}
        row = record or old_record
        panel = row.get("panel")
        if not panel:
            logger.debug("panel_config change ignored because panel is missing")
            return

        cabinet_id = row.get("cabinet_id")
        self.client.invalidate_cache(panel, cabinet_id)
        logger.info(
            "panel_config cache invalidated panel=%s cabinet_id=%s",
            panel,
            cabinet_id if cabinet_id is not None else "default",
        )

        if cabinet_id is not None:
            self.client.invalidate_cache(panel, None)
            logger.info(
                "panel_config fleet-default cache invalidated due to cabinet override change panel=%s cabinet_id=%s",
                panel,
                cabinet_id,
            )
