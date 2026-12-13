"""Macro data from FRED (Federal Reserve Bank of St. Louis), public CSV endpoint, no key needed.

Values are official published series. Each row carries its FRED series id so it can be checked.
"""
from __future__ import annotations

import io
import logging

import httpx
import pandas as pd

log = logging.getLogger(__name__)
SOURCE = "FRED, Federal Reserve Bank of St. Louis"
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"

# id, label, category, transform, unit
SERIES = [
    ("CPIAUCSL", "US CPI inflation (YoY)", "Inflation", "yoy", "%"),
    ("CPILFESL", "US core CPI (YoY)", "Inflation", "yoy", "%"),
    ("PCEPILFE", "US core PCE (YoY)", "Inflation", "yoy", "%"),
    ("UNRATE", "US unemployment rate", "Employment", "level", "%"),
    ("PAYEMS", "US nonfarm payrolls (monthly change)", "Employment", "diff", "k jobs"),
    ("ICSA", "US initial jobless claims", "Employment", "level", "claims"),
    ("DFEDTARU", "Fed funds target (upper bound)", "Interest rates", "level", "%"),
    ("DGS10", "US 10-year Treasury yield", "Interest rates", "level", "%"),
    ("DGS2", "US 2-year Treasury yield", "Interest rates", "level", "%"),
    ("A191RL1Q225SBEA", "US real GDP growth (QoQ annualised)", "Growth", "level", "%"),
]


def _get(series_id: str) -> pd.Series:
    r = httpx.get(URL, params={"id": series_id}, timeout=15, follow_redirects=True,
                  headers={"User-Agent": "paper-terminal/1.0"})
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    date_col = df.columns[0]
    s = pd.to_numeric(df[series_id], errors="coerce")
    s.index = pd.to_datetime(df[date_col])
    return s.dropna()


def transform(s: pd.Series, how: str) -> pd.Series:
    if how == "yoy":
        # monthly series: 12 observations back
        return (s / s.shift(12) - 1) * 100
    if how == "diff":
        return s.diff()
    return s


def indicators() -> list[dict]:
    out = []
    for sid, label, cat, how, unit in SERIES:
        try:
            s = transform(_get(sid), how).dropna()
            if s.empty:
                raise ValueError("empty series")
            hist = s.tail(24)
            out.append({"id": sid, "label": label, "category": cat, "unit": unit,
                        "latest": float(s.iloc[-1]), "latest_date": s.index[-1].date().isoformat(),
                        "previous": float(s.iloc[-2]) if len(s) > 1 else None,
                        "previous_date": s.index[-2].date().isoformat() if len(s) > 1 else None,
                        "history": [{"date": d.date().isoformat(), "value": float(v)} for d, v in hist.items()],
                        "source": SOURCE, "status": "OK"})
        except Exception as e:
            log.warning("FRED %s failed: %s", sid, e)
            out.append({"id": sid, "label": label, "category": cat, "unit": unit, "status": "UNAVAILABLE",
                        "error": str(e), "source": SOURCE})
    return out


def rate_decisions(limit: int = 12) -> list[dict]:
    """Fed target-range changes, derived from the daily upper-bound series."""
    s = _get("DFEDTARU")
    ch = s[s.diff().fillna(0) != 0]
    rows = []
    for d, v in ch.tail(limit).items():
        prev = s[s.index < d].iloc[-1] if (s.index < d).any() else None
        rows.append({"date": d.date().isoformat(), "bank": "US Federal Reserve", "upper_bound": float(v),
                     "change_bp": round((float(v) - float(prev)) * 100) if prev is not None else None})
    return list(reversed(rows))


def earnings_date(symbol: str) -> dict | None:
    import yfinance as yf
    cal = yf.Ticker(symbol).calendar
    if not cal:
        return None
    dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
    if not dates:
        return None
    d = dates[0] if isinstance(dates, list) else dates
    return {"symbol": symbol, "date": str(d), "eps_estimate": cal.get("Earnings Average"),
            "revenue_estimate": cal.get("Revenue Average")}
