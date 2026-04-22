"""Config loading + validation via pydantic."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import List, Literal

import yaml
from pydantic import BaseModel, Field, field_validator


_ENV_RE = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)\}")


def _expand(value: str) -> str:
    return _ENV_RE.sub(lambda m: os.environ.get(m.group(1), ""), value)


class MiningConfig(BaseModel):
    coin: str
    pool: str
    wallet: str
    worker_prefix: str = "vast"
    min_payout: int = 50


class VastConfig(BaseModel):
    api_key: str
    max_bid_per_hour: float = 0.044
    fleet_target: int = 2
    preferred_gpus: List[str] = Field(default_factory=list)
    exclude_gpus: List[str] = Field(default_factory=list)


class AgentConfig(BaseModel):
    provider: Literal["mimo", "claude", "deepseek", "gemini", "openai"]
    model: str
    base_url: str
    api_key: str
    poll_interval_minutes: int = 10
    context_window_hours: int = 168


class AlertsConfig(BaseModel):
    telegram_chat_id: str | None = None
    on: List[str] = Field(default_factory=list)


class Config(BaseModel):
    mining: MiningConfig
    vast_ai: VastConfig
    agent: AgentConfig
    alerts: AlertsConfig = AlertsConfig()
    db_path: Path = Path("orchestrator.sqlite3")

    @field_validator("vast_ai", mode="before")
    @classmethod
    def _expand_vast(cls, v: dict) -> dict:
        if isinstance(v, dict) and isinstance(v.get("api_key"), str):
            v["api_key"] = _expand(v["api_key"])
        return v

    @field_validator("agent", mode="before")
    @classmethod
    def _expand_agent(cls, v: dict) -> dict:
        if isinstance(v, dict) and isinstance(v.get("api_key"), str):
            v["api_key"] = _expand(v["api_key"])
        return v


def load_config(path: Path) -> Config:
    raw = yaml.safe_load(path.read_text())
    return Config.model_validate(raw)
