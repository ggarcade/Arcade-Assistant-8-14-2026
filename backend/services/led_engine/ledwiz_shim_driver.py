from __future__ import annotations
import logging
from typing import Sequence
from .ledwiz_shim_client import get_shim_client

logger = logging.getLogger("led_engine.shim_driver")

class LEDWizShimDriver:
    """Driver that communicates via the C++ Shim Daemon."""

    DEVICE_SEMANTICS = "logical_ledwiz_addresses"
    LOGICAL_UNIT_COUNT = 16
    CHANNEL_COUNT = 32

    def __init__(self, device_id: str, ledwiz_id: int):
        self.device_id = device_id
        self.ledwiz_id = ledwiz_id # 1-based
        self.device_semantics = self.DEVICE_SEMANTICS
        self.channel_count = self.CHANNEL_COUNT
        self._client = get_shim_client()

    @classmethod
    async def discover(cls) -> list["LEDWizShimDriver"]:
        """
        In the shim model, discovery is handled by the daemon.
        We return 16 potential drivers (the maximum supported units).
        The daemon will only send data to units it actually finds.
        """
        client = get_shim_client()
        if not client.ensure_daemon_running():
            logger.info("LED-Wiz shim daemon unavailable; skipping logical shim driver registration")
            return []

        drivers = []
        for i in range(1, cls.LOGICAL_UNIT_COUNT + 1):
            pid = 0x00EF + i
            device_id = f"fafa:{pid:04x}"
            drivers.append(cls(device_id=device_id, ledwiz_id=i))

        # Tell the shim to rediscover hardware
        client.discover()

        return drivers

    @classmethod
    def shim_status(cls) -> dict[str, object]:
        return get_shim_client().status()

    async def set_channels(self, frame: Sequence[int]) -> None:
        """Write a full brightness frame via the shim."""
        # Intelligence (Cinema Calibration) is now in the client
        self._client.set_channels(self.ledwiz_id, frame)

    async def close(self) -> None:
        pass
