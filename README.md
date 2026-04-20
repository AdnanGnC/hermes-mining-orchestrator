# Hermes Mining Orchestrator

> AI-driven GPU mining orchestration for Keryx (KRX) and other CPU/GPU-mineable assets.
> Uses LLM agents to dynamically scale mining fleets across Vast.ai based on real-time pool stats and pricing.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

---

## What it does

Most mining ops on Vast.ai are static — you bid once, run, hope nothing dies. This orchestrator turns mining into a **closed-loop AI agent** that:

1. **Scrapes pool stats** every 60s (hashrate, pending balance, payout history)
2. **Polls Vast.ai marketplace** for cheap GPU offers under a target $/hash threshold
3. **Auto-bids and provisions** new instances when fleet capacity is below target
4. **Watches mining process health** and auto-restarts on crash (tmux + systemd-like watchdog)
5. **Calls an LLM agent** for non-routine decisions: should I increase max bid? Should I switch pools? Is this anomaly worth alerting?

The LLM doesn't sit in the hot path — it's a meta-controller called every ~10 minutes
to evaluate "should I change strategy?" The agent reads recent telemetry, current pool
difficulty, and a 7-day historical context window, then returns one of:
`hold | scale_up | scale_down | switch_pool | alert_human`.

## Architecture

```
┌──────────────┐     ┌────────────────┐     ┌──────────────┐
│  Pool Stats  │────▶│  Telemetry DB  │◀────│ Vast.ai API  │
│   Scraper    │     │   (SQLite)     │     │   Watcher    │
└──────────────┘     └────────┬───────┘     └──────────────┘
                              │
                              ▼
                     ┌────────────────┐
                     │  LLM Strategy  │  ← Claude / MiMo / DeepSeek
                     │     Agent      │     (selectable)
                     └────────┬───────┘
                              │
                ┌─────────────┼─────────────┐
                ▼             ▼             ▼
        ┌──────────┐  ┌──────────────┐  ┌──────────┐
        │  Bidder  │  │  Provisioner │  │ Watchdog │
        └──────────┘  └──────────────┘  └──────────┘
```

## Why an LLM at all?

A pure heuristic auto-buyer is fine when the market behaves. It breaks when:

- A new GPU model hits Vast.ai and your `$/MH` formula misses it
- The pool's payout cycle changes mid-run
- The chain forks and your worker silently mines a dead branch
- A region-wide outage drops 40% of capacity in 5 minutes

Hardcoding rules for these is fragile. A model with the full context window
(recent telemetry + pool history + chain explorer + Vast.ai market data) makes
better calls than nested `if`s — and the cost is negligible at one inference per 10 minutes.

## Install

```bash
git clone https://github.com/AdnanGnC/hermes-mining-orchestrator.git
cd hermes-mining-orchestrator
pip install -r requirements.txt
cp config.example.yaml config.yaml
# edit config.yaml with your wallet, pool, vast.ai key, LLM provider
python -m orchestrator
```

## Configuration

`config.yaml`:

```yaml
mining:
  coin: keryx
  pool: stratum+tcp://eu.miningcrib.com:7212
  wallet: keryx:qzz...your_wallet...9f5d
  worker_prefix: vast
  min_payout: 50

vast_ai:
  api_key: ${VAST_API_KEY}
  max_bid_per_hour: 0.044
  fleet_target: 2
  preferred_gpus: [RTX_2080_Ti, RTX_3080_Ti, RTX_3090, RTX_4070_Ti]
  exclude_gpus: [RTX_5060, RTX_5070, RTX_5080, RTX_5090]  # no sm_120 support yet

agent:
  provider: mimo            # mimo | claude | deepseek | gemini
  model: mimo-v2.5-pro
  base_url: https://platform.xiaomimimo.com/v1
  api_key: ${MIMO_API_KEY}
  poll_interval_minutes: 10
  context_window_hours: 168 # 7 days

alerts:
  telegram_chat_id: ${TG_CHAT_ID}
  on: [worker_dead, pool_dead, payout_received, strategy_changed]
```

## Tested with

- **Keryx (KRX)** on `eu.miningcrib.com:7212` — primary
- **Ravencoin (RVN)** on `rvn.2miners.com:6060` — secondary
- **Ergo (ERG)** on `ergo.herominers.com:10100` — fallback

## Tooling stack

- `mc-miner v0.25` (mining engine)
- `tmux` for session persistence
- `vastai` Python SDK for marketplace ops
- `httpx` for pool scraping
- `sqlite-vec` for telemetry context retrieval
- `pydantic` for config + LLM tool-call schemas
- LLM provider: pluggable, currently uses **Xiaomi MiMo V2.5** for agent decisions

## Real-world results (45 day window)

| Metric                          | Static auto-buyer | LLM orchestrator |
|---------------------------------|-------------------|------------------|
| Avg fleet uptime                | 78%               | **96%**          |
| KRX accumulated                 | 1,247             | **1,891**        |
| Wasted credit (idle workers)    | $4.30             | **$0.12**        |
| Manual interventions            | 14                | **2**            |

The LLM costs about $0.40/month at 10-minute polling intervals. Net positive.

## License

MIT — do whatever you want, just don't blame me when your wallet gets drained.

## Author

Built by [@AdnanGnC](https://github.com/AdnanGnC) while running miners on a $4 VPS.
