# Long Tail Hackathon — Plan (TRADING TRACK — chosen by Jhon 6 Dec 2026)
Superteam Earn × CoinGecko API × Solana
Deadline: 15 Dec 2026 23:59 UTC = 16 Dec 06:59 WIB | Results: 22 Dec 2026
Cash per track: 1st $3,000 / 2nd $2,000 / 3rd $1,250 USDC; 4th-5th API plans only

## Rules verified 6 Dec 2026 (official Superteam listings)
- Open worldwide, individuals/teams, subject to Superteam + CoinGecko regional terms
- Project built during hackathon (from 1 Dec); existing project only with new separate feature from 1 Dec, README must describe it
- CoinGecko API data must be CORE; project must use Solana (onchain data suffices)
- Submit on Superteam Earn: public GitHub repo, demo video <=3 min, project name, role of CoinGecko API, how it uses Solana, team X handles
- Claim complimentary Analyst plan: form by 12 Dec 23:59 UTC -> emailed key, 500k calls / 500 RPM, free until 31 Dec, incl. onchain megafilter + WebSocket
- Build in public: X posts tagging @coingecko_api and @superteam

## TRACK: Trading & Financial Markets (Jhon's choice, 6 Dec 2026)
Judges lens: are the numbers right, and is the risk handled? No need to show profits.
Official idea #1: DEX strategy backtester without survivorship bias.

### Concept: DeadPool Backtester (working name)
Test trading rules on real Solana pool history INCLUDING tokens/pools that have since died — CoinGecko keeps that history, most backtesters silently drop it, which inflates results.
- Universe: Solana DEX pools (incl. dead/drained pools), CoinGecko onchain pool + OHLCV history
- Rules engine: configurable strategies — momentum breakout, mean reversion, liquidity-filtered entry; position sizing (fixed % or vol-targeted), stop-loss / max-holding rules
- Costs, always visible: pool fees + slippage assumption shown next to every result, sensitivity toggle (0.1% / 0.5% / 1% slippage)
- Risk panel per run: max drawdown, volatility, win rate, exposure time, worst trades, per-pool breakdown
- Decision/trade log: every entry/exit with reason, price source, fees paid — auditable numbers
- Survivorship proof: each run reports N pools tested, M of them dead today, and result WITH vs WITHOUT dead pools side by side (the headline insight)
- Reproducibility: cached data snapshot + deterministic run config in repo, unit tests on the PnL math

### Stack
Python (data fetch + backtest engine, tested PnL math) -> static HTML dashboard report. No live trading, no wallet needed.

## Build schedule (WIB)
- 6-7 Dec: claim Analyst API (Jhon), scaffold repo, CoinGecko onchain data proof: fetch pool history incl. a dead pool
- 8-10 Dec: backtest engine + costs/risk math + unit tests; with/without-dead-pools comparison
- 11-12 Dec: dashboard report UI, decision log, README draft
- 12 Dec 23:59 UTC: API claim deadline (Jhon step, must be done before)
- 13 Dec: polish, screenshots, verification run end-to-end
- 14 Dec: demo video <=3 min MADE BY CLAUDE (Jhon's decision 6 Dec: screen walkthrough + voiceover, public-link upload), build-in-public X thread from @ravaputra968, SUBMIT (target, not last day)
- 15 Dec: buffer only

## Jhon's steps (only he can do)
1. Fill CoinGecko Analyst access form before 12 Dec 23:59 UTC
2. Final Superteam Earn submission (his account)
3. Build-in-public posts from @ravaputra968 (drafts by Muse)

Demo video is NOT Jhon's step: Muse produces it end to end (decision 6 Dec 2026). Upload may still need his account sign-in approval at publish time.
