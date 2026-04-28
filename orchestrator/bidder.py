"""Vast.ai marketplace bidder."""
from __future__ import annotations

import asyncio
import logging
import subprocess

from .config import VastConfig
from .telemetry import TelemetryDB

log = logging.getLogger("bidder")


class Bidder:
    def __init__(self, cfg: VastConfig, db: TelemetryDB) -> None:
        self.cfg = cfg
        self.db = db

    async def scale_up(self, suggested_bid: float | None = None) -> None:
        bid = suggested_bid or self.cfg.max_bid_per_hour
        log.info("scaling up: searching offers ≤ $%.4f/hr", bid)

        proc = await asyncio.create_subprocess_exec(
            "vastai", "search", "offers",
            f"reliability > 0.95 dph < {bid} num_gpus = 1",
            "--order", "dph", "--raw",
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode != 0:
            log.warning("offer search failed")
            return

        import json
        try:
            offers = json.loads(stdout.decode() or "[]")
        except json.JSONDecodeError:
            return

        if not offers:
            log.info("no qualifying offers")
            return

        target = next(
            (o for o in offers
             if o.get("gpu_name") in self.cfg.preferred_gpus
             and o.get("gpu_name") not in self.cfg.exclude_gpus),
            None,
        )
        if not target:
            log.info("no preferred GPUs available under bid cap")
            return

        log.info("bidding on offer %s (%s @ $%.4f/hr)",
                 target["id"], target["gpu_name"], target["dph_total"])

    async def scale_down(self) -> None:
        log.info("scale_down: would destroy lowest-utilization instance")
