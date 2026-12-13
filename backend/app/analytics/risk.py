"""Risk and performance statistics. Pure functions on pandas/numpy, unit tested.

Conventions: returns are simple daily returns; annualisation uses 252 trading days; the risk-free
rate defaults to 0 (configurable). VaR is reported as a positive loss amount.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

TRADING_DAYS = 252
Z = {0.95: 1.6448536269514722, 0.99: 2.3263478740408408}


def _f(x):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1


def max_drawdown(equity: pd.Series) -> float | None:
    if len(equity) < 2:
        return None
    return _f(drawdown(equity).min() * 100)


def sharpe(returns: pd.Series, rf_annual: float = 0.0) -> float | None:
    r = returns.dropna()
    if len(r) < 2 or r.std(ddof=1) == 0:
        return None
    ex = r - rf_annual / TRADING_DAYS
    return _f(ex.mean() / r.std(ddof=1) * math.sqrt(TRADING_DAYS))


def sortino(returns: pd.Series, rf_annual: float = 0.0) -> float | None:
    r = returns.dropna()
    if len(r) < 2:
        return None
    ex = r - rf_annual / TRADING_DAYS
    downside = np.sqrt((np.minimum(ex, 0) ** 2).mean())
    if downside == 0:
        return None
    return _f(ex.mean() / downside * math.sqrt(TRADING_DAYS))


def volatility(returns: pd.Series) -> float | None:
    r = returns.dropna()
    return _f(r.std(ddof=1) * math.sqrt(TRADING_DAYS) * 100) if len(r) > 1 else None


def trade_stats(pnls: list[float]) -> dict:
    p = np.array(pnls, dtype=float)
    if len(p) == 0:
        return {"trades": 0}
    wins, losses = p[p > 0], p[p < 0]
    gross_win, gross_loss = wins.sum(), -losses.sum()
    avg_win = wins.mean() if len(wins) else None
    avg_loss = losses.mean() if len(losses) else None
    streak_w = streak_l = cur_w = cur_l = 0
    for x in p:
        if x > 0:
            cur_w, cur_l = cur_w + 1, 0
        elif x < 0:
            cur_l, cur_w = cur_l + 1, 0
        else:
            cur_w = cur_l = 0
        streak_w, streak_l = max(streak_w, cur_w), max(streak_l, cur_l)
    return {
        "trades": int(len(p)), "wins": int(len(wins)), "losses": int(len(losses)),
        "win_rate": _f(len(wins) / len(p) * 100),
        "avg_win": _f(avg_win), "avg_loss": _f(avg_loss),
        "largest_win": _f(p.max()), "largest_loss": _f(p.min()),
        "profit_factor": _f(gross_win / gross_loss) if gross_loss > 0 else None,
        "payoff_ratio": _f(avg_win / -avg_loss) if avg_win is not None and avg_loss else None,
        "expectancy": _f(p.mean()), "net_pnl": _f(p.sum()),
        "max_consecutive_wins": streak_w, "max_consecutive_losses": streak_l,
    }


def value_at_risk(pnl: pd.Series, confidence: float = 0.95) -> dict:
    """Historical and parametric (normal) one-day VaR and expected shortfall, as positive losses."""
    x = pnl.dropna()
    if len(x) < 20:
        return {"confidence": confidence, "observations": int(len(x))}
    q = x.quantile(1 - confidence)
    tail = x[x <= q]
    return {
        "confidence": confidence, "observations": int(len(x)),
        "historical_var": _f(-q), "expected_shortfall": _f(-tail.mean()) if len(tail) else None,
        "parametric_var": _f(-(x.mean() - Z[confidence] * x.std(ddof=1))),
    }


def portfolio_pnl_series(values: dict[str, float], returns: pd.DataFrame) -> pd.Series:
    """Daily P&L of today's holdings replayed over history: sum_i market_value_i * r_i,t."""
    cols = [s for s in values if s in returns.columns]
    if not cols:
        return pd.Series(dtype=float)
    r = returns[cols].dropna(how="any")
    w = pd.Series({s: values[s] for s in cols})
    return r.mul(w, axis=1).sum(axis=1)


def daily_equity(snapshots: list[tuple[pd.Timestamp, float]]) -> pd.Series:
    if not snapshots:
        return pd.Series(dtype=float)
    s = pd.Series([v for _, v in snapshots], index=pd.DatetimeIndex([t for t, _ in snapshots]))
    return s.sort_index().resample("1D").last().dropna()
