# CoinGecko data proof — DeadPool Backtester (connector / Pro API run)

Checked **6 Dec 2026, ~19:14–19:15 WIB** via the registered CoinGecko
connector helper:

```
python3 ~/workspace/custom-connectors/custom.coingecko/bin/cg.py <command>
```

The helper authenticates to `https://pro-api.coingecko.com` with the
hackathon Analyst key held by the connector (header `x-cg-pro-api-key`).
**No API key, surrogate, or credential appears in any file in this
folder** — the raw outputs below were checked for key/surrogate strings
after capture. Raw outputs are the helper's own prints (each truncated
by the helper at 6,000 characters).

## Results

| # | Command | Result |
|---|---------|--------|
| 1 | `ping` | ✅ `{"gecko_says": "(V3) To the Moon!"}` — key accepted by the Pro API |
| 2 | `trending_pools` | ✅ Page 1 of Solana trending pools returned (pool ids, names, creation times, reserve USD, price changes, tx counts, volumes). First pool: `P=NIS / SOL`, address `HDdRBMyVg8BXH8Zwz3EYLhsBfssS3RDncM16xa16bypB`, created 2026-12-05T00:35:16Z |
| 3 | `new_pools` | ✅ Page 1 of Solana new pools returned. First pool: `Cat / SOL`, address `At6uTTBf6AauzT5rBUvVwto54HP2K429VJh5nbz15DA4`, created 2026-12-06T12:14:05Z (minutes before the fetch) |
| 4 | `pool_ohlcv 7XawhbbxtsRcQA8KTkHT9f9nc6d69UwqCDh6U5EEbEmX 30` | ✅ **OHLCV history fetch works.** 30 daily candles returned, 2026-11-07 → 2026-12-06, format `[timestamp, open, high, low, close, volume_usd]` (SOL/USDT pool) |
| 5 | `pool_ohlcv HDdRBMyVg8BXH8Zwz3EYLhsBfssS3RDncM16xa16bypB 30` | ✅ 2 daily candles returned (2026-12-05 → 2026-12-06) — correct for a pool created 2026-12-05; response includes base/quote token metadata (base `p=nis`, quote Wrapped SOL) |

## Files in this folder

- `ping.txt` — raw ping output
- `trending_pools.txt` — raw trending pools output (helper-truncated at 6,000 chars)
- `new_pools.txt` — raw new pools output (helper-truncated at 6,000 chars)
- `pool_ohlcv_SOL-USDT_7Xawhbb.txt` — 30 daily candles, pool `7XawhbbxtsRcQA8KTkHT9f9nc6d69UwqCDh6U5EEbEmX`
- `pool_ohlcv_trending_HDdRBMy.txt` — 2 daily candles, pool `HDdRBMyVg8BXH8Zwz3EYLhsBfssS3RDncM16xa16bypB`

## Honest limitations / still open

- **No dead pool has been OHLCV-fetched yet.** Both pools tested are live.
  The concept's core assumption — that OHLCV history still comes back for a
  pool whose reserve is now ~0 — remains to be proven in the build phase
  (it was also still open in the earlier keyless check, `../DATA-PROOF.md`).
- The earlier keyless GeckoTerminal check (`../DATA-PROOF.md`, 6 Dec
  18:56 WIB) found the public API only serves the past **180 days**; whether
  the Analyst key lifts that depth on this OHLCV endpoint has not yet been
  tested with a `before_timestamp` request older than 180 days.
- Helper output is capped at 6,000 characters per call, so the saved pool
  lists are partial pages, not full pages.
