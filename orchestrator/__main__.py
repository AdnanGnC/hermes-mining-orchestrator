"""Entry point: python -m orchestrator"""
from __future__ import annotations

import asyncio
import logging
import signal
from pathlib import Path

from .config import load_config
from .telemetry import TelemetryDB
from .pool_scraper import PoolScraper
from .vast_watcher import VastWatcher
from .agent import StrategyAgent
from .bidder import Bidder
from .watchdog import Watchdog

log = logging.getLogger("orchestrator")


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    )
    cfg = load_config(Path("config.yaml"))
    db = TelemetryDB(cfg.db_path)
    await db.init()

    scraper = PoolScraper(cfg.mining, db)
    vast = VastWatcher(cfg.vast_ai, db)
    bidder = Bidder(cfg.vast_ai, db)
    watchdog = Watchdog(cfg, db)
    agent = StrategyAgent(cfg.agent, db, bidder)

    stop = asyncio.Event()

    def _handle_signal(*_: object) -> None:
        log.info("shutdown requested")
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, _handle_signal)

    tasks = [
        asyncio.create_task(scraper.run(stop)),
        asyncio.create_task(vast.run(stop)),
        asyncio.create_task(watchdog.run(stop)),
        asyncio.create_task(agent.run(stop)),
    ]

    log.info("orchestrator up — fleet target %d, max bid $%.4f/hr",
             cfg.vast_ai.fleet_target, cfg.vast_ai.max_bid_per_hour)

    await stop.wait()
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    log.info("orchestrator stopped cleanly")


if __name__ == "__main__":
    asyncio.run(main())
