"""Pool stats scraper for miningcrib (Keryx)."""
from __future__ import annotations

import asyncio
import logging
import re

import httpx

from .config import MiningConfig
from .telemetry import TelemetryDB

log = logging.getLogger("pool_scraper")

STATS_URL = "https://miningcrib.com/api/krx-keryxhash/stats?wallet={wallet}"


class PoolScraper:
    def __init__(self, cfg: MiningConfig, db: TelemetryDB) -> None:
        self.cfg = cfg
        self.db = db

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self._scrape()
            except Exception:
                log.exception("pool scrape failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=60)
            except asyncio.TimeoutError:
                continue

    async def _scrape(self) -> None:
        url = STATS_URL.format(wallet=self.cfg.wallet)
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()

        await self.db.record_pool_stats(
            hashrate=float(data.get("hashrate", 0)),
            pending=float(data.get("balance", 0)),
            paid=float(data.get("paid", 0)),
            workers=int(data.get("workersOnline", 0)),
        )
        log.debug("scraped: %s H/s, %.4f pending, %d workers",
                  data.get("hashrate"), data.get("balance"),
                  data.get("workersOnline"))
