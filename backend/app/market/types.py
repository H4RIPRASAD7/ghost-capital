from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

LIVE = "LIVE"
DELAYED = "DELAYED"
UNAVAILABLE = "UNAVAILABLE"


@dataclass
class Quote:
    symbol: str
    status: str  # LIVE | DELAYED | UNAVAILABLE
    source: str
    last: Decimal | None = None
    bid: Decimal | None = None
    ask: Decimal | None = None
    prev_close: Decimal | None = None
    open: Decimal | None = None
    day_high: Decimal | None = None
    day_low: Decimal | None = None
    volume: Decimal | None = None
    avg_volume: Decimal | None = None
    as_of: datetime | None = None
    name: str | None = None
    currency: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def change(self) -> Decimal | None:
        if self.last is None or self.prev_close in (None, 0):
            return None
        return self.last - self.prev_close

    @property
    def change_pct(self) -> Decimal | None:
        if self.change is None:
            return None
        return self.change / self.prev_close * 100

    def age_seconds(self, now: datetime | None = None) -> float | None:
        if self.as_of is None:
            return None
        now = now or datetime.now(timezone.utc)
        return (now - self.as_of).total_seconds()

    def to_dict(self) -> dict:
        d = asdict(self)
        for k, v in list(d.items()):
            if isinstance(v, Decimal):
                d[k] = float(v)
            elif isinstance(v, datetime):
                d[k] = v.isoformat()
        d["change"] = float(self.change) if self.change is not None else None
        d["change_pct"] = float(self.change_pct) if self.change_pct is not None else None
        return d

    @classmethod
    def unavailable(cls, symbol: str, source: str, error: str) -> Quote:
        return cls(symbol=symbol, status=UNAVAILABLE, source=source, error=error)


def dec(x) -> Decimal | None:
    """Convert provider numbers to Decimal, treating NaN/None/<=0 prices as missing."""
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return Decimal(str(f))
