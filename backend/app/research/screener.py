"""Screener: one snapshot row per instrument, rebuilt from provider data, then filtered in memory.

Fundamental fields come from Yahoo's quote summary; technical fields are computed from one year of
daily bars with the same tested indicator code the charts use. A missing value never passes a filter.
"""
from __future__ import annotations

import logging
import math
import operator

import numpy as np
import pandas as pd

from ..analytics import indicators as ind
from .fundamentals import INFO_FIELDS, clean, dividend_yield_pct

log = logging.getLogger(__name__)

PCT_FIELDS = {"revenue_growth", "earnings_growth", "roe", "roa", "profit_margin", "operating_margin", "gross_margin"}

FIELDS = {
    # key: (label, group, unit)
    "market_cap": ("Market cap", "Fundamental", "$"),
    "pe": ("P/E (ttm)", "Fundamental", "x"),
    "forward_pe": ("Forward P/E", "Fundamental", "x"),
    "eps": ("EPS (ttm)", "Fundamental", "$"),
    "revenue_growth": ("Revenue growth (yoy)", "Fundamental", "%"),
    "earnings_growth": ("Earnings growth (yoy)", "Fundamental", "%"),
    "debt_to_equity": ("Debt / equity", "Fundamental", "%"),
    "roe": ("Return on equity", "Fundamental", "%"),
    "roa": ("Return on assets", "Fundamental", "%"),
    "dividend_yield": ("Dividend yield", "Fundamental", "%"),
    "price_to_book": ("Price / book", "Fundamental", "x"),
    "free_cash_flow": ("Free cash flow", "Fundamental", "$"),
    "price": ("Price", "Technical", "$"),
    "change_1d": ("Change 1D", "Technical", "%"),
    "rsi14": ("RSI (14)", "Technical", ""),
    "macd_cross": ("MACD crossover (last 5 bars)", "Technical", "bull/bear/none"),
    "ma_cross": ("50/200 MA crossover (last 10 bars)", "Technical", "golden/death/none"),
    "rel_volume": ("Relative volume (vs 20d avg)", "Technical", "x"),
    "pct_from_52w_high": ("% from 52-week high", "Technical", "%"),
    "pct_from_52w_low": ("% above 52-week low", "Technical", "%"),
    "above_sma20": ("Price above SMA 20", "Technical", "bool"),
    "above_sma50": ("Price above SMA 50", "Technical", "bool"),
    "above_sma200": ("Price above SMA 200", "Technical", "bool"),
}

OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "=": operator.eq, "!=": operator.ne}


def technicals(bars: list[dict]) -> dict:
    if len(bars) < 30:
        return {}
    df = ind.bars_to_frame(bars)
    c, v = df["close"], df["volume"]
    out: dict = {"price": float(c.iloc[-1]), "change_1d": float((c.iloc[-1] / c.iloc[-2] - 1) * 100)}
    out["rsi14"] = _f(ind.rsi(c, 14).iloc[-1])
    m = ind.macd(c)
    diff = (m["macd"] - m["signal"]).dropna()
    out["macd_cross"] = _cross(diff, 5, "bull", "bear")
    s50, s200 = ind.sma(c, 50), ind.sma(c, 200)
    out["ma_cross"] = _cross((s50 - s200).dropna(), 10, "golden", "death")
    for n in (20, 50, 200):
        s = ind.sma(c, n).iloc[-1]
        out[f"above_sma{n}"] = None if pd.isna(s) else bool(c.iloc[-1] > s)
    avg20 = v.iloc[-21:-1].mean()
    out["rel_volume"] = _f(v.iloc[-1] / avg20) if avg20 else None
    window = df.iloc[-252:]
    hi, lo = window["high"].max(), window["low"].min()
    out["pct_from_52w_high"] = _f((c.iloc[-1] / hi - 1) * 100)
    out["pct_from_52w_low"] = _f((c.iloc[-1] / lo - 1) * 100)
    return out


def fundamentals_row(info: dict) -> dict:
    row = {k: clean(info.get(INFO_FIELDS[k])) for k in FIELDS if k in INFO_FIELDS}
    row["dividend_yield"] = dividend_yield_pct(info)
    for k in PCT_FIELDS:
        if row.get(k) is not None:
            row[k] = row[k] * 100
    row["sector"] = info.get("sector")
    row["name"] = info.get("longName") or info.get("shortName")
    return row


def _cross(series: pd.Series, lookback: int, up: str, down: str) -> str:
    s = np.sign(series.iloc[-(lookback + 1):])
    for i in range(len(s) - 1, 0, -1):
        if s.iloc[i] > 0 and s.iloc[i - 1] <= 0:
            return up
        if s.iloc[i] < 0 and s.iloc[i - 1] >= 0:
            return down
    return "none"


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def passes(row: dict, filters: list[dict]) -> bool:
    for flt in filters:
        field, op, val = flt["field"], flt["op"], flt["value"]
        x = row.get(field)
        if x is None:
            return False
        if FIELDS.get(field, ("", "", ""))[2] in ("bool",):
            if bool(x) != (str(val).lower() in ("true", "1", "yes")):
                return False
            continue
        if isinstance(x, str):
            if not OPS.get(op, operator.eq)(x, str(val)):
                return False
            continue
        try:
            if not OPS[op](float(x), float(val)):
                return False
        except (KeyError, ValueError):
            return False
    return True
