"""Portfolio backtest for scanner robots (app.algo.scanner).

Same rules as the live robot: decisions on a day's CLOSE, orders at the NEXT day's OPEN, equal-weight positions,
wide protective stop checked against each day's low. Costs use the paper engine's models: spread + slippage,
the market's commission/stamp duty/Indian taxes, and the FX conversion fee for non-USD markets.
"""
from __future__ import annotations

import math
from decimal import Decimal

import numpy as np
import pandas as pd

from ..algo import scanner as sc
from ..engine import core
from . import risk


def frames(bars_by_symbol: dict[str, list[dict]]) -> dict[str, pd.DataFrame]:
    """dates x symbols frames for open/high/low/close (dates = union, NaN where a symbol has no bar)."""
    cols = {}
    for sym, bars in bars_by_symbol.items():
        if not bars:
            continue
        df = pd.DataFrame(bars)
        df["date"] = pd.to_datetime(df["time"], unit="s").dt.normalize()
        cols[sym] = df.drop_duplicates("date", keep="last").set_index("date")
    out = {}
    for k in ("open", "high", "low", "close"):
        out[k] = pd.DataFrame({s: d[k] for s, d in cols.items()}).sort_index()
    return out


def run(bars_by_symbol: dict[str, list[dict]], index_symbol: str, p: dict, start: str, end: str,
        capital_local: float, market: str, currency: str, fx_fee_rate: float = 0.0,
        cm: core.CostModel | None = None) -> dict:
    p = sc.validate(p)
    cm = cm or core.CostModel()
    f = frames(bars_by_symbol)
    if index_symbol not in f["close"]:
        raise ValueError(f"no data for the index fund {index_symbol}")
    dates = f["close"][index_symbol].dropna().index  # trade on the index fund's trading days
    o, h, l, c = (f[k].reindex(dates) for k in ("open", "high", "low", "close"))
    names = [s for s in c.columns if s != index_symbol]
    mom, elig = sc.factors(c[names], p)
    mkt = sc.regime_ok(c[index_symbol])
    reb = sc.month_starts(dates)
    t0, t1 = pd.Timestamp(start), pd.Timestamp(end)
    idx = [i for i, d in enumerate(dates) if t0 <= d <= t1]
    if len(idx) < 60:
        raise ValueError("not enough days in the test window")
    slip = float(cm.slippage_bps)
    half_spread = float(core.DEFAULT_SPREAD_BPS.get("equity", Decimal(5))) / 2
    adj = (half_spread + slip) / 10000
    fx_fee = fx_fee_rate if currency != "USD" else 0.0

    def costs(side: str, qty: float, px: float) -> float:
        cst = core.trade_costs(market, "equity", side, Decimal(str(qty)), Decimal(str(px)), currency, cm)
        return float(cst.commission + cst.taxes) + qty * px * fx_fee

    cash = float(capital_local)
    pos: dict[str, dict] = {}  # sym -> {qty, entry, stop, t}
    pending_sells: list[tuple[str, str]] = []
    pending_buys: list[str] = []
    equity, trades, fees = [], [], 0.0
    last_close = c.ffill()

    def sell(sym, px_ref, reason, d):
        nonlocal cash, fees
        ps = pos.pop(sym)
        px = px_ref * (1 - adj)
        cst = costs("SELL", ps["qty"], px)
        cash += ps["qty"] * px - cst
        fees += cst
        trades.append({"symbol": sym, "entry_date": ps["t"], "exit_date": str(d.date()), "reason": reason,
                       "pnl": (px - ps["entry"]) * ps["qty"] - ps["fee"] - cst,
                       "ret_pct": (px / ps["entry"] - 1) * 100})

    for k, i in enumerate(idx):
        d = dates[i]
        # 1) yesterday's decisions fill at today's open: sells first, then equal-weight buys
        for sym, why in pending_sells:
            if sym in pos and not math.isnan(o.at[d, sym]):
                sell(sym, float(o.at[d, sym]), why, d)
        pending_sells = []
        if pending_buys:
            eq_now = cash + sum(ps["qty"] * float(last_close.at[d, s]) for s, ps in pos.items()
                                if not math.isnan(last_close.at[d, s]))
            per = eq_now / int(p["top_n"])
            for sym in pending_buys:
                op = o.at[d, sym]
                if sym in pos or math.isnan(op) or op <= 0:
                    continue
                px = float(op) * (1 + adj)
                qty = math.floor(min(per, cash / 1.012) / px)
                if qty <= 0:
                    continue
                cst = costs("BUY", qty, px)
                cash -= qty * px + cst
                fees += cst
                pos[sym] = {"qty": qty, "entry": px, "fee": cst, "t": str(d.date()),
                            "stop": px * (1 - float(p["stop_pct"]) / 100)}
            pending_buys = []
        # 2) protective stops during the day
        for sym in list(pos):
            lo, op = l.at[d, sym], o.at[d, sym]
            if not math.isnan(lo) and lo <= pos[sym]["stop"]:
                ref = float(op) if not math.isnan(op) and op < pos[sym]["stop"] else pos[sym]["stop"]
                sell(sym, ref, "protective stop", d)
        # 3) decide on today's close for tomorrow's open (none on the last day)
        if k < len(idx) - 1:
            dec = sc.decide(mom.iloc[i], elig.iloc[i], bool(mkt.iloc[i]), set(pos), bool(reb.iloc[i + 1]), p)
            pending_sells, pending_buys = dec.sells, dec.buys
        equity.append(cash + sum(ps["qty"] * float(last_close.at[d, s]) for s, ps in pos.items()
                                 if not math.isnan(last_close.at[d, s])))

    eq = pd.Series(equity, index=dates[idx])
    rets = eq.pct_change().dropna()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    total = eq.iloc[-1] / capital_local - 1
    ic = c[index_symbol].reindex(eq.index)
    bh_total = ic.iloc[-1] / ic.iloc[0] - 1
    bh_eq = capital_local * ic / ic.iloc[0]
    wins = [t for t in trades if t["pnl"] > 0]
    return {
        "stats": {
            "cagr_pct": float(((1 + total) ** (1 / years) - 1) * 100) if total > -1 else None,
            "total_return_pct": float(total * 100), "sharpe": risk.sharpe(rets),
            "max_drawdown_pct": risk.max_drawdown(eq), "trades": len(trades),
            "win_rate_pct": len(wins) / len(trades) * 100 if trades else None,
            "fees_pct_of_capital": fees / capital_local * 100,
            "avg_holdings": None,
            "index_cagr_pct": float(((1 + bh_total) ** (1 / years) - 1) * 100),
            "index_sharpe": risk.sharpe(bh_eq.pct_change().dropna()),
            "index_max_drawdown_pct": risk.max_drawdown(bh_eq),
            "years": years,
        },
        "equity_curve": [{"time": int(ts.timestamp()), "value": float(v)} for ts, v in eq.items()],
        "trades": trades,
        "holding_now": sorted(pos),
    }
