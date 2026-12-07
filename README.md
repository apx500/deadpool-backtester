# DeadPool Backtester

**A Solana DEX strategy backtester without survivorship bias.**

Built for the Superteam Long Tail Hackathon (CoinGecko × Solana), Trading &
Financial Markets track. Project built during the hackathon (from 1 Dec 2026).

## The problem

Most DEX backtesters quietly drop pools that have since died or been drained.
That survivorship bias makes almost every strategy look better than it really
was: the losers are deleted from history before the test even starts.

## What this does

DeadPool Backtester tests configurable trading rules on real Solana pool
history from the CoinGecko API — **including pools that are dead today** —
and shows the result **with vs. without dead pools side by side**, so the size
of the survivorship bias is itself a headline number of every run.

- **Universe:** Solana DEX pools (live and dead/drained), discovered and
  fetched through the CoinGecko Onchain API.
- **Strategies:** momentum breakout, mean reversion, liquidity-filtered
  entry; stop-loss and max-holding rules.
- **Costs, always visible:** pool fees + a slippage assumption are printed
  next to every result, with a sensitivity toggle (0.1% / 0.5% / 1%).
- **Risk panel per run:** max drawdown, volatility, win rate, exposure time,
  worst trades, per-pool breakdown.
- **Decision log:** every entry/exit with its reason, price source and fees
  paid — the numbers are auditable, not just plausible.
- **Reproducibility:** cached data snapshots + a deterministic run config;
  unit tests cover the PnL math. No live trading, no wallet needed.

The judges' lens for this track is *are the numbers right, and is the risk
handled?* — the backtester does not need to show a profit, and it will not
hide a loss.

## Role of the CoinGecko API

CoinGecko data is the core of the product: pool discovery (trending / new
pools), pool metadata, and daily OHLCV history for Solana pools — including
history for pools whose liquidity has since gone to ~zero, which is exactly
the data a survivorship-bias-free backtest needs.

## How it uses Solana

All pools are Solana onchain DEX pools (e.g. pump.fun / pumpswap, Raydium,
Orca). Pool addresses are Solana addresses; prices, reserves and volumes are
Solana onchain data served by CoinGecko.

## Layout

```
src/deadpool/
  data/     CoinGecko fetch layer + snapshot cache
  engine/   strategies, backtest engine, costs, risk metrics
  report.py static HTML dashboard report
tests/      unit tests for the PnL / metrics math
data/       cached snapshots (small samples committed; see .gitignore)
data-proof/ live API proof captured during the build (see PROOF.md)
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then put your CoinGecko Pro API key in .env
```

The API key is read from the environment / `.env` only. **Never commit a
key** — `.env` is git-ignored, and a leaked key disqualifies the entry.

## Status

- [x] Scaffold + live CoinGecko data proof (see `data-proof/PROOF.md`)
- [x] Backtest engine + costs/risk math + unit tests (12 tests pass)
- [x] Dashboard report UI + decision log (`src/deadpool/report.py`,
  `scripts/make_report.py`)
- [x] Dead pools with real history found and verified (7 Dec 2026 — see
  "What counts as dead" below); headline universe runs on the Pro API
- [ ] Demo video (≤ 3 min) + submission — target 14 Dec 2026
  (hackathon deadline 15 Dec 2026 23:59 UTC)

## What counts as "dead" — and a data trap we caught

A pool is labelled dead only when its **candle evidence** says trading
stopped:

- no new daily candle for ≥ 21 days, or
- reserve ≤ $1 **and** last-14-days candle volume < $100.

The basis string is stored per pool in every snapshot, so each label can
be audited. Reserve alone is never trusted: during the build we found
CoinGecko reporting `reserve_in_usd = 0` for some of the most active
pools in our universe (one showed $134M of volume in its last 5
candles). A reserve-only rule would have labelled live pools dead and
corrupted the headline comparison — the exact kind of wrong number this
project exists to expose. Two confirmed dead pools so far: SPC/USDC
(67 daily candles, reserve $0.17, last-14d volume $50) and ANSEM/SOL
(135 candles, reserve $0.35, last-14d volume $4).

## Headline run (7 Dec 2026, universe v4)

62 pools (60 live, sampled with a fixed seed from a 165-pool live
universe, + the 2 confirmed dead pools above), momentum breakout,
lookback 10, stop-loss 20%, max holding 14 days, 0.25% fee + 0.5%
slippage each side, daily candles from the CoinGecko Pro API (history
to 360 candles via `before_timestamp` pagination).

- **With dead pools (honest):** 556 trades, win rate 28.4%, mean pool
  return **−5.68%**, mean max drawdown 35.4%.
- **Survivors only (biased):** 550 trades, win rate 28.7%, mean pool
  return **−4.25%**.
- **Survivorship gap: +1.43 points** of invented performance from just
  2 dead pools out of 62. Full dashboard:
  `reports/universe-2026-12-07-v4-*-report.html` (regenerate any
  snapshot with `scripts/make_report.py`; re-running a snapshot
  reproduces its stored summary exactly — verified).

The strategy loses money on this universe. That is fine: the product is
the measurement, not the strategy.

## First live run (6 Dec 2026 ~21:00 WIB)

`scripts/first_backtest.py` (keyless GeckoTerminal, no API key): 4 pools
with ≥15 daily candles, 17 trades, win rate 52.9%, mean pool return
+21.6%. No dead pool with enough history was in that universe, so the
with/without comparison printed identical numbers; the comparison logic
itself is covered by `test_dead_pool_exclusion_changes_the_comparison`.
Kept for provenance — the v4 run above supersedes it.
