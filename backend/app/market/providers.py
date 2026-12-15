"""Market data providers. Each returns real data or an explicit UNAVAILABLE quote. Never invents prices."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Protocol

import httpx
import pandas as pd

from .types import DELAYED, LIVE, Quote, dec

log = logging.getLogger(__name__)

# (yahoo interval, yahoo period, resample rule or None)
INTERVALS: dict[str, tuple[str, str, str | None]] = {
    "1m": ("1m", "5d", None),
    "5m": ("5m", "1mo", None),
    "15m": ("15m", "1mo", None),
    "30m": ("30m", "1mo", None),
    "1h": ("60m", "6mo", None),
    "4h": ("60m", "1y", "4h"),
    "1d": ("1d", "5y", None),
    "1w": ("1wk", "10y", None),
    "1M": ("1mo", "max", None),
}


class MarketDataProvider(Protocol):
    name: str

    def quote(self, symbol: str) -> Quote: ...


class YahooProvider:
    """Yahoo Finance via yfinance. Unofficial, personal/educational use, mostly delayed."""

    name = "Yahoo Finance"

    def quote(self, symbol: str) -> Quote:
        import yfinance as yf
        try:
            t = yf.Ticker(symbol)
            bars = t.history(period="1d", interval="5m", auto_adjust=False, prepost=False)
            meta = t.history_metadata or {}
        except Exception as e:  # network, rate limit, parsing
            log.warning("yahoo quote %s failed: %s", symbol, e)
            return Quote.unavailable(symbol, self.name, f"{type(e).__name__}: {e}")
        try:
            return self._parse(symbol, bars, meta)
        except Exception as e:  # unexpected provider format: report, never guess
            log.warning("yahoo quote %s parse failed: %s", symbol, e)
            return Quote.unavailable(symbol, self.name, f"could not read provider data: {e}")

    def _parse(self, symbol: str, bars, meta: dict) -> Quote:
        last = dec(meta.get("regularMarketPrice"))
        if last is None or last <= 0:
            return Quote.unavailable(symbol, self.name, "no price returned")
        as_of = to_utc(meta.get("regularMarketTime"))
        if as_of is None and bars is not None and not bars.empty:
            as_of = to_utc(bars.index[-1])
        day_high = dec(meta.get("regularMarketDayHigh"))
        day_low = dec(meta.get("regularMarketDayLow"))
        volume = dec(meta.get("regularMarketVolume"))
        if bars is not None and not bars.empty:
            day_high = day_high or dec(bars["High"].max())
            day_low = day_low or dec(bars["Low"].min())
            volume = volume or dec(bars["Volume"].sum())
        open_ = dec(bars["Open"].iloc[0]) if bars is not None and not bars.empty else None
        return Quote(
            symbol=symbol, status=DELAYED, source=self.name, last=last,
            prev_close=dec(meta.get("chartPreviousClose") or meta.get("previousClose")),
            open=open_, day_high=day_high, day_low=day_low, volume=volume,
            avg_volume=None, as_of=as_of,
            name=meta.get("longName") or meta.get("shortName"), currency=meta.get("currency"),
            extra={"instrument_type": meta.get("instrumentType"),
                   "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
                   "exchange_tz": meta.get("exchangeTimezoneName")},
        )

    def history(self, symbol: str, interval: str) -> list[dict]:
        import yfinance as yf
        if interval not in INTERVALS:
            raise ValueError(f"unsupported interval {interval}")
        y_int, period, resample = INTERVALS[interval]
        df = yf.Ticker(symbol).history(period=period, interval=y_int, auto_adjust=False)
        if df is None or df.empty:
            return []
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "High", "Low", "Close"])
        if resample:
            df = df.resample(resample, label="left", closed="left").agg(
                {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
        return clean_bars(frame_to_bars(df), symbol)

    def history_range(self, symbol: str, interval: str, start: str, end: str) -> list[dict]:
        import yfinance as yf
        if interval not in INTERVALS:
            raise ValueError(f"unsupported interval {interval}")
        y_int, _period, resample = INTERVALS[interval]
        df = yf.Ticker(symbol).history(start=start, end=end, interval=y_int, auto_adjust=False)
        if df is None or df.empty:
            return []
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "High", "Low", "Close"])
        if resample:
            df = df.resample(resample, label="left", closed="left").agg(
                {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
        return clean_bars(frame_to_bars(df), symbol)

    def profile(self, symbol: str) -> dict:
        import yfinance as yf
        info = yf.Ticker(symbol).info or {}
        return {
            "sector": info.get("sector"), "industry": info.get("industry"),
            "name": info.get("longName") or info.get("shortName"),
            "avg_volume": info.get("averageVolume"), "bid": info.get("bid"), "ask": info.get("ask"),
        }


def clean_bars(bars: list[dict], symbol: str = "") -> list[dict]:
    """Repair known free-data glitches before anything uses the bars.

    1. Glitch patches: up to 5 bars priced ~10x or ~1/10 of the level before them, after which prices return to
       that level (an unadjusted split or a pence/pounds mix-up for a few days), are dropped. Genuine crashes don't
       undo themselves within a week.
    2. Impossible wicks on shares: a low more than 15% under the bar's open/close (or a high 15% over it) while the
       neighbouring bars show nothing similar is clipped to the body. Crypto keeps its wicks (they can be real).
    """
    n = len(bars)
    if n < 3:
        return bars
    drop: set[int] = set()
    i = 1
    while i < n:
        ref = bars[i - 1]["close"]
        c = bars[i]["close"]
        if ref > 0 and c > 0 and (c / ref < 0.35 or c / ref > 2.85):
            # a glitch patch: up to 5 bars at a ~10x different level, after which prices return to `ref`
            for j in range(i + 1, min(i + 6, n)):
                if 0.7 < bars[j]["close"] / ref < 1.43:
                    drop.update(range(i, j))
                    i = j
                    break
        i += 1
    keep = [dict(b) for k, b in enumerate(bars) if k not in drop]
    if not symbol.upper().endswith("-USD"):
        for b in keep:
            lo_body, hi_body = min(b["open"], b["close"]), max(b["open"], b["close"])
            if lo_body > 0 and b["low"] < lo_body * 0.85:
                b["low"] = lo_body
            if lo_body > 0 and b["high"] > hi_body * 1.15:
                b["high"] = hi_body
    return keep


class FinnhubProvider:
    """Finnhub REST quote. Free tier gives real-time US stock quotes (LIVE)."""

    name = "Finnhub"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.Client(base_url="https://finnhub.io/api/v1", timeout=8)

    def quote(self, symbol: str) -> Quote:
        try:
            r = self.client.get("/quote", params={"symbol": symbol, "token": self.api_key})
            r.raise_for_status()
            j = r.json()
        except Exception as e:
            return Quote.unavailable(symbol, self.name, f"{type(e).__name__}: {e}")
        last = dec(j.get("c"))
        if not last or last <= 0 or not j.get("t"):
            return Quote.unavailable(symbol, self.name, "no price returned")
        return Quote(
            symbol=symbol, status=LIVE, source=self.name, last=last, prev_close=dec(j.get("pc")),
            open=dec(j.get("o")), day_high=dec(j.get("h")), day_low=dec(j.get("l")),
            as_of=datetime.fromtimestamp(j["t"], tz=timezone.utc), currency="USD",
        )


def to_utc(ts) -> datetime | None:
    """Accept epoch seconds, datetime, pandas Timestamp or ISO string (yfinance versions differ)."""
    if ts is None or ts == "":
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    t = pd.Timestamp(ts)
    if pd.isna(t):
        return None
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return t.tz_convert("UTC").to_pydatetime()


def frame_to_bars(df: pd.DataFrame) -> list[dict]:
    out = []
    for ts, row in df.iterrows():
        out.append({
            "time": int(pd.Timestamp(ts).timestamp()),
            "open": float(row["Open"]), "high": float(row["High"]),
            "low": float(row["Low"]), "close": float(row["Close"]),
            "volume": float(row.get("Volume", 0) or 0),
        })
    return out
