"""Currency conversion into the account's base currency (USD).

Rates come from the same market data service as prices (Yahoo FX pairs). If a rate is missing the
trade is refused: we never guess an exchange rate. London stocks quote in pence (GBp), so GBp is
1/100 of the GBP rate.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from ..market.types import UNAVAILABLE

BASE = "USD"
SUPPORTED = ("USD", "GBP", "GBp", "INR")
# currency -> (Yahoo pair, invert?)  rate = USD per 1 unit of currency
PAIRS = {"GBP": ("GBPUSD=X", False), "INR": ("USDINR=X", True)}
MAX_AGE_EXECUTION = 6 * 3600  # FX trades 24/5; older than this means something is wrong


class FxError(ValueError):
    pass


@dataclass
class Rate:
    value: Decimal  # USD per 1 unit
    as_of: datetime | None
    source: str
    stored: bool = False  # provider failed and this is the last stored quote: fine for marking, not for trading


_rates: dict[str, Rate] = {"USD": Rate(Decimal(1), None, "base")}


def update_from_quotes(quotes: dict) -> None:
    for ccy, (sym, invert) in PAIRS.items():
        q = quotes.get(sym)
        if q is None or q.status == UNAVAILABLE or not q.last or q.last <= 0:
            continue
        v = (Decimal(1) / q.last) if invert else q.last
        _rates[ccy] = Rate(v, q.as_of, q.source, bool(q.extra.get("stored")))


def pair_symbols() -> list[str]:
    return [p for p, _ in PAIRS.values()]


def rate(currency: str | None, for_execution: bool = False, now: datetime | None = None) -> Decimal:
    ccy = currency or BASE
    if ccy == BASE:
        return Decimal(1)
    major = "GBP" if ccy == "GBp" else ccy
    r = _rates.get(major)
    if r is None:
        raise FxError(f"no {major}/{BASE} exchange rate available right now")
    if for_execution and r.stored:
        raise FxError(f"no live {major}/{BASE} exchange rate right now (provider unavailable)")
    if for_execution and r.as_of is not None:
        age = ((now or datetime.now(timezone.utc)) - r.as_of).total_seconds()
        if age > MAX_AGE_EXECUTION:
            raise FxError(f"{major}/{BASE} rate is {int(age // 3600)}h old, too stale to convert at")
    return r.value / 100 if ccy == "GBp" else r.value


def try_rate(currency: str | None) -> Decimal | None:
    try:
        return rate(currency)
    except FxError:
        return None


def snapshot() -> dict:
    out = {}
    for ccy in SUPPORTED:
        v = try_rate(ccy)
        r = _rates.get("GBP" if ccy == "GBp" else ccy)
        out[ccy] = {"usd_per_unit": float(v) if v is not None else None,
                    "as_of": r.as_of.isoformat() if r and r.as_of else None, "source": r.source if r else None}
    return out


def reset_for_tests():
    _rates.clear()
    _rates["USD"] = Rate(Decimal(1), None, "base")
