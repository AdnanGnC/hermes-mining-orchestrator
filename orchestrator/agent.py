"""LLM strategy agent — calls the configured provider every N minutes
to evaluate fleet state and emit a strategy decision."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from .config import AgentConfig
from .telemetry import TelemetryDB
from .bidder import Bidder

log = logging.getLogger("agent")

Decision = Literal["hold", "scale_up", "scale_down", "switch_pool", "alert_human"]


class StrategyResponse(BaseModel):
    decision: Decision
    reason: str = Field(min_length=10, max_length=500)
    confidence: float = Field(ge=0.0, le=1.0)
    suggested_max_bid: float | None = None


SYSTEM_PROMPT = """You are a mining fleet strategy agent.
Given recent telemetry, current pool stats, and Vast.ai market data,
decide whether the operator should hold, scale up, scale down, switch pools,
or alert the human.

Output strictly as JSON matching the StrategyResponse schema:
  decision: hold | scale_up | scale_down | switch_pool | alert_human
  reason:   short justification (10-500 chars)
  confidence: 0.0 - 1.0
  suggested_max_bid: optional new max bid in USD/hour

Optimization goal: maximize *tokens accumulated* per dollar spent.
Do not optimize for fiat ROI — the coin has no listed market price yet."""


class StrategyAgent:
    def __init__(self, cfg: AgentConfig, db: TelemetryDB, bidder: Bidder) -> None:
        self.cfg = cfg
        self.db = db
        self.bidder = bidder

    async def run(self, stop: asyncio.Event) -> None:
        interval = self.cfg.poll_interval_minutes * 60
        while not stop.is_set():
            try:
                await self._step()
            except Exception:
                log.exception("agent step failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue

    async def _step(self) -> None:
        ctx = await self.db.recent_context(self.cfg.context_window_hours)
        prompt = json.dumps(ctx, default=str)

        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{self.cfg.base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.cfg.api_key}"},
                json={
                    "model": self.cfg.model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

        decision = StrategyResponse.model_validate_json(content)
        log.info("decision=%s conf=%.2f reason=%s",
                 decision.decision, decision.confidence, decision.reason)
        await self.db.record_decision(decision.model_dump())

        if decision.confidence < 0.5:
            log.info("low confidence — holding regardless of suggestion")
            return

        await self._apply(decision)

    async def _apply(self, d: StrategyResponse) -> None:
        match d.decision:
            case "hold":
                pass
            case "scale_up":
                await self.bidder.scale_up(suggested_bid=d.suggested_max_bid)
            case "scale_down":
                await self.bidder.scale_down()
            case "switch_pool":
                log.warning("switch_pool not implemented — alerting instead")
            case "alert_human":
                log.warning("agent requested human attention: %s", d.reason)
