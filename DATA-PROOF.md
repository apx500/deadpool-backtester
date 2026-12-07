# CoinGecko data proof — DeadPool Backtester (checked 6 Dec 2026, ~18:56–18:57 WIB)

## What was verified live (keyless, no API key used)
- Base: `https://api.geckoterminal.com/api/v2` (GeckoTerminal public API, no auth).
- OHLCV works keyless: `GET /networks/solana/pools/7XawhbbxtsRcQA8KTkHT9f9nc6d69UwqCDh6U5EEbEmX/ohlcv/day?aggregate=1&limit=5`
  returned 5 daily candles (SOL/USDT pool), most recent candle starting 1796515200 (= 6 Dec 2026),
  each `[timestamp, open, high, low, close, volume_usd]`. Candle format matches the docs.
- New-pools discovery works keyless: `GET /networks/solana/new_pools?page=1` returned live
  pump.fun / pumpswap Solana pools created minutes earlier, with `reserve_in_usd`, `volume_usd`,
  `transactions`, `fdv_usd`, `pool_created_at` and dex id — usable for universe discovery.
- Documented rate limit for the keyless API: 30 calls/min (per third-party guides; not re-tested).

## The limit that matters: history depth is 180 days keyless
- `GET .../ohlcv/day?aggregate=1&limit=5&before_timestamp=1750000000`
  (before_timestamp = 15 Jun 2025 UTC, ~540 days back) was rejected:
  `{"errors":[{"status":"401","title":"You can only access data from the past 180 days
  with Public API. To access data beyond 180 days, please upgrade to the Analyst plan
  or above."}]}`
- Consequence for the build: **without the Analyst key, backtests can only reach back
  ~180 days (pools/data from ~9 Jun 2026 onward)**. Any dead pool that died before that,
  or any backtest window longer than 6 months, needs the Analyst key Jhon is claiming
  (form due 12 Dec 2026 23:59 UTC = 13 Dec 06:59 WIB). The Analyst plan also lifts
  throughput to 500k calls / 500 RPM, which matters when fetching OHLCV for many pools
  at the keyless 30 calls/min.
- 180 days of daily candles is still enough to start the scaffold and the engine with
  recent pools — the build does not have to wait for the key.

## Still open (for the build phase, 6–7 Dec)
- ~~A specific dead/drained pool's OHLCV was not yet fetched~~ — **CLOSED 6 Dec 2026 ~19:58 WIB (keyless, no API key used).**
  - Dead pool found via `new_pools` page 10: **BTCTO / SOL, `EKspd4m9e3YTR8LiABNyvFPmRnd4pPGfj4rbnFqTkCFJ`**, created 2026-12-06T12:47:49Z, `reserve_in_usd` = **0.0** at check time (fdv $42,816.73, 24h volume $783.15, 31 trades: 19 buys / 12 sells).
  - `GET .../pools/EKspd.../ohlcv/day?aggregate=1&limit=10` returned **1 daily candle** (timestamp 1796515200 = 6 Dec 2026): open 0.00003057, high 0.00004282, low 0.00000591, close 0.00004282, volume $783.31. No error.
  - **Conclusion: the concept's core assumption holds — a pool drained to $0 reserve still returns OHLCV history**, so dead pools can be included in backtests. Raw responses saved in `data-proof/pool_ohlcv_dead_BTCTO_EKspd4m9.json` and `data-proof/pool_dead_BTCTO_EKspd4m9.json`.
  - Limitation: this pool is hours old, so only 1 candle exists. Multi-day dead-pool history (pools dead for weeks/months) still needs the Analyst key or deeper pagination — keyless `new_pools` caps at page 10, all recent.
- The `before_timestamp` pagination (max 6 months per call, max 1000 candles) is
  documented, not yet exercised end-to-end.

## Sources
- Live GeckoTerminal responses, 6 Dec 2026 18:56–18:57 WIB (see checks above).
- CoinGecko API docs via web search the same evening: OHLCV endpoint, 6-month max range,
  paid plans access data back to Sep 2021.
- Plan: `PLAN.md` in this folder (Analyst claim deadline 12 Dec 23:59 UTC).
