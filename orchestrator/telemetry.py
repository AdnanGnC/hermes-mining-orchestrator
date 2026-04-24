"""SQLite telemetry store — fleet state, pool stats, decisions."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS pool_stats (
    ts          TEXT NOT NULL,
    hashrate    REAL NOT NULL,
    pending     REAL NOT NULL,
    paid        REAL NOT NULL,
    workers     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pool_stats_ts ON pool_stats(ts);

CREATE TABLE IF NOT EXISTS fleet_state (
    ts          TEXT NOT NULL,
    instance_id INTEGER NOT NULL,
    gpu         TEXT NOT NULL,
    bid_usd     REAL NOT NULL,
    status      TEXT NOT NULL,
    util_pct    REAL
);

CREATE TABLE IF NOT EXISTS decisions (
    ts          TEXT NOT NULL,
    decision    TEXT NOT NULL,
    reason      TEXT NOT NULL,
    confidence  REAL NOT NULL,
    payload     TEXT
);
"""


class TelemetryDB:
    def __init__(self, path: Path) -> None:
        self.path = path

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA)
            await db.commit()

    async def record_pool_stats(self, hashrate: float, pending: float,
                                 paid: float, workers: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO pool_stats VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(),
                 hashrate, pending, paid, workers),
            )
            await db.commit()

    async def record_fleet_state(self, rows: list[dict[str, Any]]) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.path) as db:
            await db.executemany(
                "INSERT INTO fleet_state VALUES (?, ?, ?, ?, ?, ?)",
                [(ts, r["instance_id"], r["gpu"], r["bid_usd"],
                  r["status"], r.get("util_pct")) for r in rows],
            )
            await db.commit()

    async def record_decision(self, payload: dict[str, Any]) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO decisions VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(),
                 payload["decision"], payload["reason"],
                 payload["confidence"], json.dumps(payload)),
            )
            await db.commit()

    async def recent_context(self, hours: int) -> dict[str, Any]:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            pool = await (await db.execute(
                "SELECT * FROM pool_stats WHERE ts > ? ORDER BY ts DESC LIMIT 100",
                (cutoff,),
            )).fetchall()
            fleet = await (await db.execute(
                "SELECT * FROM fleet_state WHERE ts > ? ORDER BY ts DESC LIMIT 100",
                (cutoff,),
            )).fetchall()
            decisions = await (await db.execute(
                "SELECT * FROM decisions WHERE ts > ? ORDER BY ts DESC LIMIT 20",
                (cutoff,),
            )).fetchall()
        return {
            "pool_stats": [dict(r) for r in pool],
            "fleet_state": [dict(r) for r in fleet],
            "recent_decisions": [dict(r) for r in decisions],
        }
