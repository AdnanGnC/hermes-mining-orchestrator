"""Health watchdog — restarts dead miner processes inside vast.ai instances."""
from __future__ import annotations

import asyncio
import logging

from .config import Config
from .telemetry import TelemetryDB

log = logging.getLogger("watchdog")


class Watchdog:
    def __init__(self, cfg: Config, db: TelemetryDB) -> None:
        self.cfg = cfg
        self.db = db

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self._tick()
            except Exception:
                log.exception("watchdog tick failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=600)
            except asyncio.TimeoutError:
                continue

    async def _tick(self) -> None:
        # In real deployment: ssh into each instance, check tmux session,
        # if dead restart via /root/run-miner.sh
        log.debug("watchdog tick")
