"""Modular strategy framework.

Each strategy turns a bar DataFrame (closed bars only) into four boolean signal columns
(long_entry, long_exit, short_entry, short_exit) plus ATR for stop sizing. The SAME code runs in
live trading and in the backtesting laboratory, so a backtest reflects what the live algo does.
Signals at bar i use only data up to and including bar i.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..analytics import backtest
from ..analytics import indicators as ind


@dataclass
class Param:
    key: str
    label: str
    default: float
    min: float
    max: float
    step: float = 1
    help: str = ""


class Strategy:
    key = ""
    name = ""
    summary = ""
    entry_rules = ""
    exit_rules = ""
    params: list[Param] = []
    indicators: list[str] = []

    def defaults(self) -> dict:
        return {p.key: p.default for p in self.params}

    def validate(self, params: dict) -> dict:
        out = self.defaults()
        for p in self.params:
            if p.key in params and params[p.key] is not None:
                v = float(params[p.key])
                if not (p.min <= v <= p.max):
                    raise ValueError(f"{self.name}: {p.label} must be between {p.min:g} and {p.max:g}")
                out[p.key] = v
        return out

    def compute(self, df: pd.DataFrame, p: dict) -> pd.DataFrame:  # pragma: no cover - interface
        raise NotImplementedError

    def info(self) -> dict:
        return {"key": self.key, "name": self.name, "summary": self.summary, "entry_rules": self.entry_rules,
                "exit_rules": self.exit_rules, "indicators": self.indicators,
                "params": [asdict(p) for p in self.params]}


def _cross_up(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a > b) & (a.shift(1) <= b.shift(1))


def _cross_down(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a < b) & (a.shift(1) >= b.shift(1))


def _frame(df, le, lx, se, sx, atr, extra: dict) -> pd.DataFrame:
    out = pd.DataFrame({"long_entry": le, "long_exit": lx, "short_entry": se, "short_exit": sx, "atr": atr},
                       index=df.index)
    for k, v in extra.items():
        out[k] = v
    for k in ("long_entry", "long_exit", "short_entry", "short_exit"):
        out[k] = out[k].fillna(False).astype(bool)
    return out


class TrendFollowing(Strategy):
    key = "trend"
    name = "Trend Following"
    summary = "Rides established trends: fast/slow moving-average crossover, filtered by trend strength (ADX)."
    entry_rules = "Long when fast EMA crosses above slow EMA and ADX ≥ min. Short is the mirror image."
    exit_rules = "Exit when the fast EMA crosses back through the slow EMA (or stop/target)."
    indicators = ["EMA", "ADX", "ATR"]
    params = [
        Param("fast", "Fast EMA", 20, 2, 200, 1), Param("slow", "Slow EMA", 50, 5, 400, 1),
        Param("adx_min", "Min ADX (0 = off)", 20, 0, 60, 1, "Only trade when the trend is strong enough"),
        Param("atr_n", "ATR period", 14, 2, 100, 1),
    ]

    def compute(self, df, p):
        c = df["close"]
        f, s = ind.ema(c, int(p["fast"])), ind.ema(c, int(p["slow"]))
        adx = ind.adx(df, 14)["adx"]
        strong = (adx >= p["adx_min"]) if p["adx_min"] > 0 else pd.Series(True, index=df.index)
        return _frame(df, _cross_up(f, s) & strong, _cross_down(f, s), _cross_down(f, s) & strong, _cross_up(f, s),
                      ind.atr(df, int(p["atr_n"])), {"fast_ema": f, "slow_ema": s, "adx": adx})


class Momentum(Strategy):
    key = "momentum"
    name = "Momentum Trading"
    summary = "Buys strength confirmed by volume: positive rate of change, healthy RSI, above-average volume, above trend."
    entry_rules = ("Long when ROC(n) ≥ min %, RSI between low and high, relative volume ≥ min and close > SMA(trend). "
                   "Short mirrors it.")
    exit_rules = "Exit long when RSI falls below the exit level or close drops under the exit EMA (mirror for shorts)."
    indicators = ["ROC", "RSI", "RVOL", "SMA", "EMA", "ATR"]
    params = [
        Param("roc_n", "ROC period", 10, 2, 100, 1), Param("roc_min", "Min ROC %", 3, 0, 50, 0.5),
        Param("rsi_low", "RSI low", 55, 30, 70, 1), Param("rsi_high", "RSI high", 80, 60, 95, 1),
        Param("rvol_min", "Min relative volume (0 = off)", 1.2, 0, 10, 0.1),
        Param("trend_sma", "Trend SMA", 50, 5, 400, 1), Param("exit_rsi", "Exit when RSI below", 50, 20, 70, 1),
        Param("exit_ema", "Exit EMA", 20, 2, 200, 1), Param("atr_n", "ATR period", 14, 2, 100, 1),
    ]

    def compute(self, df, p):
        c = df["close"]
        roc, r = ind.roc(c, int(p["roc_n"])), ind.rsi(c, 14)
        rv = ind.rel_volume(df, 20)
        vol_ok = (rv >= p["rvol_min"]) if p["rvol_min"] > 0 else pd.Series(True, index=df.index)
        trend, ex = ind.sma(c, int(p["trend_sma"])), ind.ema(c, int(p["exit_ema"]))
        le = (roc >= p["roc_min"]) & r.between(p["rsi_low"], p["rsi_high"]) & vol_ok & (c > trend)
        se = (roc <= -p["roc_min"]) & r.between(100 - p["rsi_high"], 100 - p["rsi_low"]) & vol_ok & (c < trend)
        lx = (r < p["exit_rsi"]) | (c < ex)
        sx = (r > 100 - p["exit_rsi"]) | (c > ex)
        return _frame(df, le, lx, se, sx, ind.atr(df, int(p["atr_n"])), {"roc": roc, "rsi": r, "rvol": rv, "trend_sma": trend})


class MeanReversion(Strategy):
    key = "mean_reversion"
    name = "Mean Reversion"
    summary = "Fades stretched moves: buys closes below the lower Bollinger Band when RSI is oversold, sells the reverse."
    entry_rules = "Long when close < lower band and RSI ≤ oversold. Short when close > upper band and RSI ≥ overbought."
    exit_rules = "Exit when price returns to the middle band (or VWAP if chosen)."
    indicators = ["Bollinger Bands", "RSI", "VWAP", "ATR"]
    params = [
        Param("bb_n", "Bollinger period", 20, 5, 200, 1), Param("bb_k", "Band width (σ)", 2, 0.5, 4, 0.1),
        Param("rsi_n", "RSI period", 14, 2, 50, 1), Param("oversold", "RSI oversold", 30, 5, 50, 1),
        Param("overbought", "RSI overbought", 70, 50, 95, 1),
        Param("exit_vwap", "Exit at VWAP instead of mid band (1 = yes)", 0, 0, 1, 1),
        Param("atr_n", "ATR period", 14, 2, 100, 1),
    ]

    def compute(self, df, p):
        c = df["close"]
        b, r = ind.bollinger(c, int(p["bb_n"]), p["bb_k"]), ind.rsi(c, int(p["rsi_n"]))
        target = ind.vwap(df) if p["exit_vwap"] >= 1 else b["middle"]
        le = (c < b["lower"]) & (r <= p["oversold"])
        se = (c > b["upper"]) & (r >= p["overbought"])
        return _frame(df, le, c >= target, se, c <= target, ind.atr(df, int(p["atr_n"])),
                      {"bb_upper": b["upper"], "bb_mid": b["middle"], "bb_lower": b["lower"], "rsi": r})


class Breakout(Strategy):
    key = "breakout"
    name = "Breakout Trading"
    summary = "Trades range breaks: close above the prior N-bar high (plus an ATR buffer) on strong volume."
    entry_rules = ("Long when close > highest high of the previous N bars + buffer×ATR and relative volume ≥ min. "
                   "Short when close < lowest low − buffer×ATR.")
    exit_rules = "Exit long on a close below the lowest low of the previous M bars (mirror for shorts)."
    indicators = ["Donchian channel", "ATR", "RVOL"]
    params = [
        Param("lookback", "Breakout lookback N", 20, 5, 250, 1), Param("exit_lookback", "Exit lookback M", 10, 2, 250, 1),
        Param("atr_buffer", "ATR buffer", 0.25, 0, 3, 0.05), Param("rvol_min", "Min relative volume (0 = off)", 1.5, 0, 10, 0.1),
        Param("atr_n", "ATR period", 14, 2, 100, 1),
    ]

    def compute(self, df, p):
        c = df["close"]
        atr = ind.atr(df, int(p["atr_n"]))
        hh = df["high"].shift(1).rolling(int(p["lookback"])).max()
        ll = df["low"].shift(1).rolling(int(p["lookback"])).min()
        xl = df["low"].shift(1).rolling(int(p["exit_lookback"])).min()
        xh = df["high"].shift(1).rolling(int(p["exit_lookback"])).max()
        rv = ind.rel_volume(df, 20)
        vol_ok = (rv >= p["rvol_min"]) if p["rvol_min"] > 0 else pd.Series(True, index=df.index)
        le = (c > hh + p["atr_buffer"] * atr) & vol_ok
        se = (c < ll - p["atr_buffer"] * atr) & vol_ok
        return _frame(df, le, c < xl, se, c > xh, atr, {"channel_high": hh, "channel_low": ll, "rvol": rv})


class CustomRules(Strategy):
    """Rules built in the Strategy Lab (any indicator, comparisons and crossovers)."""
    key = "custom"
    name = "Custom rules"
    summary = "Your own entry/exit conditions from the Strategy Lab rule builder."
    entry_rules = "As defined in the selected Strategy Lab rules (long side)."
    exit_rules = "As defined in the selected Strategy Lab rules."
    indicators = ["Any"]
    params = [Param("atr_n", "ATR period", 14, 2, 100, 1)]

    def compute(self, df, p, rules: dict | None = None):
        if not rules or not (rules.get("entry") or {}).get("conditions"):
            raise ValueError("custom strategy needs Strategy Lab rules with at least one entry condition")
        cache: dict = {}
        e, x = backtest.signal(df, rules.get("entry"), cache), backtest.signal(df, rules.get("exit"), cache)
        none = pd.Series(False, index=df.index)
        if rules.get("direction", "long") == "short":
            return _frame(df, none, none, e, x, ind.atr(df, int(p["atr_n"])), {})
        return _frame(df, e, x, none, none, ind.atr(df, int(p["atr_n"])), {})


STRATEGIES: dict[str, Strategy] = {s.key: s for s in (TrendFollowing(), Momentum(), MeanReversion(), Breakout(), CustomRules())}


def compute(strategy_key: str, df: pd.DataFrame, params: dict, rules: dict | None = None) -> pd.DataFrame:
    st = STRATEGIES[strategy_key]
    p = st.validate(params)
    if strategy_key == "custom":
        return st.compute(df, p, rules)
    return st.compute(df, p)


def apply_direction(sig: pd.DataFrame, direction: str) -> pd.DataFrame:
    sig = sig.copy()
    if direction == "long":
        sig["short_entry"] = False
    elif direction == "short":
        sig["long_entry"] = False
    return sig


def snapshot(sig: pd.DataFrame, i: int = -1) -> dict:
    row = sig.iloc[i]
    out = {}
    for k, v in row.items():
        if isinstance(v, (bool, np.bool_)):
            out[k] = bool(v)
        else:
            try:
                f = float(v)
                out[k] = None if np.isnan(f) else round(f, 6)
            except (TypeError, ValueError):
                out[k] = None
    return out
