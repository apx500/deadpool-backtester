"""Static HTML dashboard report.

Renders a RunResult as a single self-contained HTML page: headline
with-vs-without dead pools comparison, risk panel, per-pool breakdown
and the full decision/trade log. No external assets, so the page can be
opened from disk or attached to the submission as-is.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone

from .engine.backtest import RunResult

_CSS = """
body { font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
       margin: 2rem auto; max-width: 1080px; padding: 0 1rem; color: #14213d;
       background: #f7f8fa; }
h1 { font-size: 1.7rem; margin-bottom: .2rem; }
h2 { margin-top: 2.2rem; font-size: 1.15rem; border-bottom: 2px solid #14213d;
     padding-bottom: .3rem; }
.sub { color: #555; margin-top: 0; }
table { border-collapse: collapse; width: 100%; background: #fff; }
th, td { border: 1px solid #d5dae3; padding: .45rem .6rem; text-align: right;
         font-size: .9rem; }
th:first-child, td:first-child { text-align: left; }
thead th { background: #14213d; color: #fff; }
.gap { background: #fff3cd; border: 1px solid #e6c34a; border-radius: 8px;
       padding: 1rem 1.2rem; font-size: 1.05rem; }
.dead { color: #b00020; font-weight: 700; }
.neg { color: #b00020; } .pos { color: #0b6e2d; }
.small { font-size: .8rem; color: #555; }
td.l, th.l { text-align: left; }
"""


def _pct(x: float) -> str:
    cls = "pos" if x >= 0 else "neg"
    return f'<span class="{cls}">{x * 100:+.2f}%</span>'


def _date(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _summary_table(result: RunResult) -> str:
    a, w = result.summary["all"], result.summary["without_dead"]
    rows = [
        ("Pools tested", f'{a["pools_tested"]}', f'{w["pools_tested"]}'),
        ("Pools traded", f'{a["pools_traded"]}', f'{w["pools_traded"]}'),
        ("Trades", f'{a["trades"]}', f'{w["trades"]}'),
        ("Win rate", f'{a["win_rate"] * 100:.1f}%', f'{w["win_rate"] * 100:.1f}%'),
        ("Mean PnL per trade", _pct(a["mean_pnl_pct"]), _pct(w["mean_pnl_pct"])),
        ("Mean pool return", _pct(a["mean_pool_return_pct"]), _pct(w["mean_pool_return_pct"])),
        ("Mean max drawdown", f'{a["mean_max_drawdown_pct"] * 100:.1f}%',
         f'{w["mean_max_drawdown_pct"] * 100:.1f}%'),
        ("Best trade", _pct(a["best_trade_pct"]), _pct(w["best_trade_pct"])),
        ("Worst trade", _pct(a["worst_trade_pct"]), _pct(w["worst_trade_pct"])),
    ]
    body = "\n".join(f"<tr><td>{k}</td><td>{x}</td><td>{y}</td></tr>" for k, x, y in rows)
    return (
        "<table><thead><tr><th>Metric</th><th>All pools (honest)</th>"
        "<th>Survivors only (biased)</th></tr></thead>"
        f"<tbody>{body}</tbody></table>"
    )


def render_report(
    result: RunResult,
    pools_meta: dict[str, dict],
    *,
    generated_at: str,
    universe_note: str = "",
) -> str:
    a, w = result.summary["all"], result.summary["without_dead"]
    gap_ret = (w["mean_pool_return_pct"] - a["mean_pool_return_pct"]) * 100
    gap_win = (w["win_rate"] - a["win_rate"]) * 100
    cfg, costs = result.strategy, result.costs

    # Per-pool rows, worst return first so the dead weight is visible.
    pool_rows = []
    for addr, pr in sorted(result.per_pool.items(), key=lambda kv: kv[1].total_return_pct):
        meta = pools_meta.get(addr, {})
        name = html.escape(str(meta.get("name", addr)))
        status = (
            f'<span class="dead">DEAD</span> <span class="small">{html.escape(str(meta.get("dead_basis", "")))}</span>'
            if pr.dead else "live"
        )
        if pr.skipped_liquidity:
            stats = '<td colspan="3" class="l">skipped by liquidity filter</td>'
        else:
            stats = (f"<td>{len(pr.trades)}</td><td>{_pct(pr.total_return_pct)}</td>"
                     f"<td>{pr.max_drawdown_pct * 100:.1f}%</td>")
        pool_rows.append(
            f'<tr><td class="l">{name}<br><span class="small">{addr[:10]}…</span></td>'
            f'<td class="l">{status}</td>{stats}</tr>'
        )

    worst_trades = sorted(result.trades, key=lambda t: t.pnl_pct)[:5]
    risk_rows = []
    for t in worst_trades:
        meta = pools_meta.get(t.pool_address, {})
        risk_rows.append(
            f'<tr><td class="l">{html.escape(str(meta.get("name", t.pool_address[:10])))}</td>'
            f"<td>{_date(t.entry_ts)}</td><td>{_date(t.exit_ts)}</td>"
            f"<td>{_pct(t.pnl_pct)}</td><td class='l'>{html.escape(t.reason_exit)}</td></tr>"
        )

    trade_rows = []
    for t in sorted(result.trades, key=lambda t: (t.entry_ts, t.pool_address)):
        meta = pools_meta.get(t.pool_address, {})
        dead_mark = ' <span class="dead">(dead pool)</span>' if meta.get("dead") else ""
        trade_rows.append(
            f'<tr><td class="l">{html.escape(str(meta.get("name", t.pool_address[:10])))}{dead_mark}</td>'
            f"<td>{_date(t.entry_ts)}</td><td>{t.entry_price:.6g}</td>"
            f"<td>{_date(t.exit_ts)}</td><td>{t.exit_price:.6g}</td>"
            f"<td>{_pct(t.pnl_pct)}</td>"
            f'<td class="l">{html.escape(t.reason_entry)}</td>'
            f'<td class="l">{html.escape(t.reason_exit)}</td></tr>'
        )

    note = f'<p class="small">{html.escape(universe_note)}</p>' if universe_note else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>DeadPool Backtester — run report</title><style>{_CSS}</style></head>
<body>
<h1>DeadPool Backtester — run report</h1>
<p class="sub">Solana DEX strategy backtest <b>without survivorship bias</b> ·
data: CoinGecko Onchain API · generated {html.escape(generated_at)}</p>

<div class="gap"><b>Survivorship gap:</b> dropping the {result.pools_dead} dead pools
inflates mean pool return by <b>{gap_ret:+.2f} pts</b>
({a["mean_pool_return_pct"] * 100:+.2f}% honest vs {w["mean_pool_return_pct"] * 100:+.2f}% survivors-only)
and win rate by <b>{gap_win:+.2f} pts</b>. That difference is the bias most backtesters hide.</div>

<h2>Run configuration (all assumptions visible)</h2>
<p>Strategy: <b>{html.escape(cfg.name)}</b> · lookback {cfg.lookback} candles ·
stop-loss {cfg.stop_loss_pct * 100:.0f}% · max holding {cfg.max_holding_days} days ·
liquidity filter: {"off" if cfg.min_reserve_usd == 0 else f"reserve ≥ ${cfg.min_reserve_usd:,.0f}"}<br>
Costs: pool fee {costs.pool_fee_pct * 100:.2f}% + slippage {costs.slippage_pct * 100:.2f}% per side
(round trip ≈ {costs.round_trip_pct * 100:.2f}%), charged on every entry and exit.<br>
Universe: {result.pools_tested} pools, {result.pools_dead} of them dead today.</p>
{note}

<h2>Headline: with vs without dead pools</h2>
{_summary_table(result)}

<h2>Risk panel — five worst trades</h2>
<table><thead><tr><th class="l">Pool</th><th>Entry</th><th>Exit</th><th>PnL</th>
<th class="l">Exit reason</th></tr></thead>
<tbody>{''.join(risk_rows)}</tbody></table>

<h2>Per-pool breakdown (worst first)</h2>
<table><thead><tr><th class="l">Pool</th><th class="l">Status today</th>
<th>Trades</th><th>Total return</th><th>Max drawdown</th></tr></thead>
<tbody>{''.join(pool_rows)}</tbody></table>

<h2>Decision / trade log ({len(result.trades)} trades)</h2>
<table><thead><tr><th class="l">Pool</th><th>Entry</th><th>Entry price</th>
<th>Exit</th><th>Exit price</th><th>PnL</th><th class="l">Why in</th>
<th class="l">Why out</th></tr></thead>
<tbody>{''.join(trade_rows)}</tbody></table>

<p class="small">DeadPool Backtester — Superteam Long Tail Hackathon
(CoinGecko × Solana), Trading &amp; Financial Markets track.
Backtests run on a cached CoinGecko snapshot; re-running on the same
snapshot reproduces these numbers exactly. Past pool performance is not
a promise of future returns; this tool exists to measure bias, not to
sell a strategy.</p>
</body></html>"""
