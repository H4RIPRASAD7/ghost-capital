"""Rule-based backtester.

No look-ahead: signals are evaluated on a bar's CLOSE using only data up to that bar, and orders
execute at the NEXT bar's OPEN. Stops and targets are checked against each later bar's high/low;
a gap through the level fills at the open (worse price); if a bar touches both, the stop is assumed
to fill first (conservative). Costs use the same commission, spread and slippage models as the
paper-trading engine.

Survivorship bias: Yahoo's history only covers instruments that still trade, so results for a
universe of today's names will flatter past performance. Every report says so.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

import numpy as np
import pandas as pd

from ..engine import core
from . import indicators as ind
from . import risk

PRICE_FIELDS = ("open", "high", "low", "close", "volume")
COMPARE = (">", "<", ">=", "<=", "crosses_above", "crosses_below")


class RuleError(ValueError):
    pass


def operand(df: pd.DataFrame, spec: dict, cache: dict) -> pd.Series:
    if "value" in spec:
        return pd.Series(float(spec["value"]), index=df.index)
    if "price" in spec:
        if spec["price"] not in PRICE_FIELDS:
            raise RuleError(f"unknown price field {spec['price']}")
        return df[spec["price"]]
    if "ind" in spec:
        name = spec["ind"].upper()
        if name not in ind.REGISTRY:
            raise RuleError(f"unknown indicator {name}")
        params = {k: float(v) for k, v in (spec.get("params") or {}).items()}
        key = (name, tuple(sorted(params.items())))
        if key not in cache:
            cache[key] = ind.compute(name, df, params)
        lines = cache[key]
        line = spec.get("line")
        if line is None:
            return next(iter(lines.values()))
        if line not in lines:
            raise RuleError(f"{name} has no line '{line}' (has {', '.join(lines)})")
        return lines[line]
    raise RuleError("operand needs one of value, price or ind")


def condition(df, cond: dict, cache) -> pd.Series:
    a, b, op = operand(df, cond["left"], cache), operand(df, cond["right"], cache), cond["op"]
    if op not in COMPARE:
        raise RuleError(f"unknown operator {op}")
    if op == ">":
        out = a > b
    elif op == "<":
        out = a < b
    elif op == ">=":
        out = a >= b
    elif op == "<=":
        out = a <= b
    elif op == "crosses_above":
        out = (a > b) & (a.shift(1) <= b.shift(1))
    else:
        out = (a < b) & (a.shift(1) >= b.shift(1))
    return out & a.notna() & b.notna()


def signal(df, block: dict | None, cache) -> pd.Series:
    conds = (block or {}).get("conditions") or []
    if not conds:
        return pd.Series(False, index=df.index)
    parts = [condition(df, c, cache) for c in conds]
    res = parts[0]
    for p in parts[1:]:
        res = (res | p) if (block or {}).get("logic") == "any" else (res & p)
    return res.fillna(False)


@dataclass
class Trade:
    direction: str
    entry_time: int
    entry_price: float
    qty: float
    entry_comm: float
    exit_time: int | None = None
    exit_price: float | None = None
    exit_reason: str | None = None
    pnl: float | None = None


_FALLBACK_USD_PER_UNIT = {"GBp": 0.0127, "GBP": 1.27, "INR": 0.0118, "EUR": 1.08}


def local_capital(capital_usd: float, currency: str | None) -> float:
    """Starting capital is entered in US dollars; simulations run in the instrument's own currency (pence for
    London shares, rupees for NSE), so convert it first. Without this, $100,000 became 100,000 pence (£1,000) and
    fixed commissions looked 75x too large."""
    if not currency or currency == "USD":
        return float(capital_usd)
    from ..engine import fx
    r = fx.try_rate(currency)
    per = float(r) if r else _FALLBACK_USD_PER_UNIT.get(currency)
    return float(capital_usd) / per if per else float(capital_usd)


def run(bars: list[dict], rules: dict, asset_class: str = "equity", cm: core.CostModel | None = None,
        market: str = "NYSE", currency: str = "USD") -> dict:
    """Strategy Lab entry point: rules -> signals -> simulate."""
    if len(bars) < 30:
        raise RuleError("not enough price history to backtest (need at least 30 bars)")
    df = ind.bars_to_frame(bars)
    cache: dict = {}
    entry_sig = signal(df, rules.get("entry"), cache)
    exit_sig = signal(df, rules.get("exit"), cache)
    if not rules.get("entry", {}).get("conditions"):
        raise RuleError("add at least one entry condition")
    none = pd.Series(False, index=df.index)
    long_ = rules.get("direction", "long") == "long"
    cfg = {
        "initial_capital": local_capital(rules.get("initial_capital", 100000), currency), "interval": rules.get("interval", "1d"),
        "sizing": rules.get("sizing") or {"mode": "pct_equity", "value": 100},
        "stop": {"type": "pct", "value": rules["stop_loss_pct"]} if rules.get("stop_loss_pct") else None,
        "target": {"type": "pct", "value": rules["take_profit_pct"]} if rules.get("take_profit_pct") else None,
    }
    return simulate(df, entry_sig if long_ else none, exit_sig if long_ else none,
                    none if long_ else entry_sig, none if long_ else exit_sig, cfg, asset_class, cm,
                    market=market, currency=currency)


def simulate(df: pd.DataFrame, long_entry, long_exit, short_entry, short_exit, cfg: dict,
             asset_class: str = "equity", cm: core.CostModel | None = None, atr: pd.Series | None = None,
             market: str = "NYSE", currency: str = "USD", start_index: int = 0) -> dict:
    """Event loop shared by the Strategy Lab and the Algorithmic Trading backtesting laboratory.

    Prices, cash and P&L are in the instrument's currency. Signals are read on bar i's close and
    executed at bar i+1's open. `start_index` lets indicators warm up on earlier bars without trading.
    """
    cm = cm or core.CostModel()
    le, lx = np.asarray(long_entry, bool), np.asarray(long_exit, bool)
    se, sx = np.asarray(short_entry, bool), np.asarray(short_exit, bool)
    atr_a = np.asarray(atr, float) if atr is not None else None
    sizing = cfg.get("sizing") or {"mode": "pct_equity", "value": 100}
    stop_cfg, tgt_cfg = cfg.get("stop"), cfg.get("target")
    capital = float(cfg.get("initial_capital", 100000))
    slip = float(cm.slippage_bps)
    half_spread = float(core.DEFAULT_SPREAD_BPS.get(asset_class, Decimal(5))) / 2
    o, h, l, c, t = (df[k].to_numpy() for k in ("open", "high", "low", "close", "time"))
    n = len(df)
    cash, pos, trade = capital, 0.0, None
    stop = tgt = None
    trades: list[Trade] = []
    equity = np.full(n, capital)
    pending: tuple | None = None  # ("enter", dir, signal_bar) or ("exit",)

    def exec_px(side: str, ref: float) -> float:
        adj = (half_spread + slip) / 10000
        return ref * (1 + adj) if side == "BUY" else ref * (1 - adj)

    fx_fee = float(cfg.get("fx_fee_rate", 0)) if currency != "USD" else 0.0  # currency conversion on each fill

    def costs(side: str, qty: float, px: float) -> float:
        cst = core.trade_costs(market, asset_class, side, Decimal(str(qty)), Decimal(str(px)), currency, cm)
        return float(cst.commission + cst.taxes) + qty * px * fx_fee

    def close_trade(i: int, ref: float, reason: str):
        nonlocal cash, pos, trade, stop, tgt
        d = 1 if trade.direction == "long" else -1
        side = "SELL" if d == 1 else "BUY"
        px = exec_px(side, ref)
        cm_ = costs(side, trade.qty, px)
        cash += d * trade.qty * px - cm_
        trade.exit_time, trade.exit_price, trade.exit_reason = int(t[i]), px, reason
        trade.pnl = (px - trade.entry_price) * d * trade.qty - trade.entry_comm - cm_
        trades.append(trade)
        pos, trade, stop, tgt = 0.0, None, None, None

    for i in range(start_index, n):
        if pending and pending[0] == "enter" and pos == 0:
            d, sb = pending[1], pending[2]
            side = "BUY" if d == 1 else "SELL"
            px = exec_px(side, o[i])
            eq = cash
            st = None
            if stop_cfg and stop_cfg.get("value"):
                if stop_cfg.get("type") == "atr" and atr_a is not None and not np.isnan(atr_a[sb]):
                    st = px - d * float(stop_cfg["value"]) * atr_a[sb]
                elif stop_cfg.get("type") == "pct":
                    st = px * (1 - d * float(stop_cfg["value"]) / 100)
            mode = sizing.get("mode")
            if mode == "fixed_qty":
                qty = float(sizing["value"])
            elif mode == "risk_pct" and st is not None and abs(px - st) > 0:
                qty = eq * float(sizing["value"]) / 100 / abs(px - st)
            else:
                qty = eq * float(sizing.get("value", 100) if mode == "pct_equity" else 100) / 100 / px
            qty = min(qty, eq / (px * 1.012))  # never more than the cash allows (no leverage in backtests)
            qty = math.floor(qty * 1e8) / 1e8 if asset_class == "crypto" else math.floor(qty)
            if qty > 0:
                cm_ = costs(side, qty, px)
                cash -= d * qty * px + cm_
                pos = d * qty
                trade = Trade("long" if d == 1 else "short", int(t[i]), px, qty, cm_)
                stop = st
                tg = None
                if tgt_cfg and tgt_cfg.get("value"):
                    if tgt_cfg.get("type") == "r" and st is not None:
                        tg = px + d * float(tgt_cfg["value"]) * abs(px - st)
                    elif tgt_cfg.get("type") == "pct":
                        tg = px * (1 + d * float(tgt_cfg["value"]) / 100)
                tgt = tg
        elif pending and pending[0] == "exit" and pos != 0:
            close_trade(i, o[i], "exit signal")
        pending = None

        if trade is not None:
            d = 1 if trade.direction == "long" else -1
            if stop is not None and ((d == 1 and l[i] <= stop) or (d == -1 and h[i] >= stop)):
                gap = (d == 1 and o[i] < stop) or (d == -1 and o[i] > stop)
                close_trade(i, o[i] if gap else stop, "stop-loss")
            elif tgt is not None and ((d == 1 and h[i] >= tgt) or (d == -1 and l[i] <= tgt)):
                gap = (d == 1 and o[i] > tgt) or (d == -1 and o[i] < tgt)
                close_trade(i, o[i] if gap else tgt, "take-profit")

        if i < n - 1:
            if pos == 0:
                if le[i]:
                    pending = ("enter", 1, i)
                elif se[i]:
                    pending = ("enter", -1, i)
            elif (pos > 0 and lx[i]) or (pos < 0 and sx[i]):
                pending = ("exit",)
        equity[i] = cash + pos * c[i]

    open_at_end = None
    if trade is not None:
        d = 1 if trade.direction == "long" else -1
        open_at_end = {"direction": trade.direction, "entry_time": trade.entry_time, "entry_price": trade.entry_price,
                       "qty": trade.qty, "mark": float(c[-1]), "unrealized": (float(c[-1]) - trade.entry_price) * d * trade.qty}

    eq = pd.Series(equity[start_index:], index=df.index[start_index:])
    tt = t[start_index:]
    cc = c[start_index:]
    rets = eq.pct_change().dropna()
    years = max((df.index[-1] - df.index[start_index]).days / 365.25, 1e-9)
    total = eq.iloc[-1] / capital - 1
    in_mkt = sum(((tr.exit_time or tt[-1]) - tr.entry_time) for tr in trades) / max(tt[-1] - tt[0], 1)
    if open_at_end:
        in_mkt += (tt[-1] - open_at_end["entry_time"]) / max(tt[-1] - tt[0], 1)
    bh = cc[-1] / cc[0] - 1
    daily = cfg.get("interval", "1d") == "1d"
    stats = {
        "initial_capital": capital, "final_equity": float(eq.iloc[-1]), "total_return_pct": float(total * 100),
        "cagr_pct": float(((1 + total) ** (1 / years) - 1) * 100) if total > -1 else None,
        "buy_hold_return_pct": float(bh * 100), "max_drawdown_pct": risk.max_drawdown(eq),
        "sharpe": risk.sharpe(rets) if daily else _intraday_sharpe(eq, risk),
        "sortino": risk.sortino(rets) if daily else None,
        "time_in_market_pct": float(min(in_mkt, 1) * 100), "bars": int(len(eq)), "currency": currency,
        **risk.trade_stats([tr.pnl for tr in trades]),
    }
    dd = risk.drawdown(eq) * 100
    return {
        "stats": stats,
        "equity_curve": [{"time": int(ts), "value": float(v)} for ts, v in zip(tt, eq.to_numpy())],
        "buy_hold_curve": [{"time": int(ts), "value": float(capital * x / cc[0])} for ts, x in zip(tt, cc)],
        "drawdown": [{"time": int(ts), "value": float(v)} for ts, v in zip(tt, dd.to_numpy())],
        "trades": [tr.__dict__ for tr in trades], "open_position": open_at_end,
        "assumptions": [
            "Signals use bar closes; orders fill at the next bar's open (no look-ahead).",
            f"Costs: modelled spread {half_spread * 2:.0f} bps, slippage {slip:.1f} bps, plus the {market} commission/tax model of the paper engine.",
            "Stops/targets fill at the level, or at the open if price gapped through; stop assumed first if both hit in one bar.",
            "No leverage in backtests: position size is capped by available cash.",
            "Survivorship bias: the data provider only has instruments that still trade.",
            "Sharpe uses daily equity (resampled for intraday bars); rf = 0.",
        ],
    }


def _intraday_sharpe(eq: pd.Series, risk_mod) -> float | None:
    daily = eq.resample("1D").last().dropna()
    return risk_mod.sharpe(daily.pct_change().dropna()) if len(daily) > 2 else None
