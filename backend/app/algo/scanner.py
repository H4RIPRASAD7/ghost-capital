"""Scanner robots: pick the strongest few companies from a whole market list.

Classic cross-sectional momentum, the same code for the live robot and its backtest:

  * Score  = return over the last `lookback` trading days, skipping the most recent `skip` days
             (12-1 momentum: the last month is left out because short-term moves tend to reverse).
  * Only companies trading above their own `sma_n`-day average can be held ("in an uptrend").
  * Market check (`regime`): when the market's index fund is below its own 200-day average, hold nothing.
  * Once a month (first trading day): keep holdings still ranked inside the top `top_n * keep_rank`, then fill
    the empty places with the best-ranked companies. A small buffer stops the robot paying fees to swap
    companies that only slipped a few places.
  * Every day: sell anything that falls below its average, or everything if the market check fails.
  * A wide protective stop (`stop_pct`) sits under every holding for crashes between checks.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

DEFAULTS = {"market": "us", "top_n": 5, "lookback": 252, "skip": 21, "sma_n": 200, "regime": 1,
            "keep_rank": 2.0, "stop_pct": 20.0}
BOUNDS = {"top_n": (1, 20), "lookback": (63, 504), "skip": (0, 63), "sma_n": (50, 300), "regime": (0, 1),
          "keep_rank": (1.0, 4.0), "stop_pct": (5, 50)}
MARKETS = ("us", "uk", "in")


class ScanError(ValueError):
    pass


def validate(params: dict) -> dict:
    p = {**DEFAULTS, **(params or {})}
    if p["market"] not in MARKETS:
        raise ScanError("scanner market must be us, uk or in")
    for k, (lo, hi) in BOUNDS.items():
        v = float(p[k])
        if not lo <= v <= hi:
            raise ScanError(f"{k.replace('_', ' ')} must be between {lo:g} and {hi:g}")
        p[k] = v if k in ("keep_rank", "stop_pct") else int(v)
    if p["skip"] >= p["lookback"]:
        raise ScanError("skip must be shorter than the lookback")
    return p


def min_bars(p: dict) -> int:
    return max(int(p["lookback"]), int(p["sma_n"])) + 2


def factors(closes: pd.DataFrame, p: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """closes: dates x symbols. Returns (momentum score, eligible) frames with no look-ahead.

    Free data has holes (a company or fund missing a day or two). A short hole is filled with the last real close,
    so one missing day can't look like a trend break; a company missing more than 5 days in a row drops out.
    """
    closes = closes.ffill(limit=5)
    mom = closes.shift(int(p["skip"])) / closes.shift(int(p["lookback"])) - 1
    sma = closes.rolling(int(p["sma_n"]), min_periods=int(p["sma_n"])).mean()
    elig = (closes > sma) & mom.notna()
    return mom, elig


def regime_ok(index_close: pd.Series, n: int = 200) -> pd.Series:
    index_close = index_close.ffill(limit=5)
    sma = index_close.rolling(n, min_periods=n).mean()
    return (index_close > sma).fillna(False)


def month_starts(dates: pd.Index) -> pd.Series:
    """True on the first trading day of each month."""
    d = pd.Series(pd.to_datetime(dates), index=dates)
    m = d.dt.year * 12 + d.dt.month
    return (m != m.shift(1)).fillna(True)


@dataclass
class Decision:
    sells: list[tuple[str, str]] = field(default_factory=list)  # (symbol, reason)
    buys: list[str] = field(default_factory=list)
    ranked: list[str] = field(default_factory=list)


def decide(mom_row: pd.Series, elig_row: pd.Series, market_ok: bool, held: set[str], rebalance: bool,
           p: dict, blocked: set[str] | None = None) -> Decision:
    """What to sell and buy after one closed day. `blocked` = names this robot may not buy (held elsewhere)."""
    blocked = blocked or set()
    out = Decision()
    elig = elig_row.fillna(False).astype(bool)
    ranked = mom_row[elig].dropna().sort_values(ascending=False)
    out.ranked = list(ranked.index)
    if p["regime"] and not market_ok:
        out.sells = [(s, "market check failed: the index fund is below its 200-day average") for s in sorted(held)]
        return out
    for s in sorted(held):
        if not bool(elig.get(s, False)):
            out.sells.append((s, f"fell below its {int(p['sma_n'])}-day average"))
    if not rebalance:
        return out
    keep_cut = math.ceil(int(p["top_n"]) * float(p["keep_rank"]))
    pos = {s: i for i, s in enumerate(out.ranked)}
    selling = {s for s, _ in out.sells}
    for s in sorted(held - selling):
        if pos.get(s, 10 ** 9) >= keep_cut:
            out.sells.append((s, f"dropped out of the top {keep_cut}"))
            selling.add(s)
    keep = held - selling
    slots = int(p["top_n"]) - len(keep)
    if slots > 0:
        out.buys = [s for s in out.ranked if s not in keep and s not in selling and s not in blocked][:slots]
    return out
