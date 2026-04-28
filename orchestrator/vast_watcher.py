"""Vast.ai marketplace watcher + fleet state poller."""
from __future__ import annotations

import asyncio
import logging
import subprocess

from .config import VastConfig
from .telemetry import TelemetryDB

log = logging.getLogger("vast_watcher")


class VastWatcher:
    def __init__(self, cfg: VastConfig, db: TelemetryDB) -> None:
        self.cfg = cfg
        self.db = db

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self._poll()
            except Exception:
                log.exception("vast poll failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=120)
            except asyncio.TimeoutError:
                continue

    async def _poll(self) -> None:
        proc = await asyncio.create_subprocess_exec(
            "vastai", "show", "instances", "--raw",
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode != 0:
            log.warning("vastai show instances failed")
            return

        import json
        try:
            instances = json.loads(stdout.decode() or "[]")
        except json.JSONDecodeError:
            log.warning("vastai output not JSON")
            return

        rows = [
            {
                "instance_id": i["id"],
                "gpu": i.get("gpu_name", "unknown"),
                "bid_usd": float(i.get("dph_total", 0)),
                "status": i.get("actual_status", "unknown"),
                "util_pct": float(i.get("gpu_util", 0)) if i.get("gpu_util") else None,
            }
            for i in instances
        ]
        await self.db.record_fleet_state(rows)
        log.debug("fleet: %d instances", len(rows))
