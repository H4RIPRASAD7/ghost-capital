"""Pure trading maths. No database, no I/O, all Decimal. Everything here is unit tested.

Conventions
- Position quantity is signed: positive long, negative short.
- Average price excludes commissions (as brokers report it). Commissions are tracked separately.
- Buys pay the ask, sells hit the bid, then slippage moves the price against the trader.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

D0 = Decimal(0)
BPS = Decimal("0.0001")
CENT = Decimal("0.01")

# Total modelled spread (bps of price) when the feed does not give a usable bid/ask
DEFAULT_SPREAD_BPS = {"equity": Decimal(4), "etf": Decimal(2), "crypto": Decimal(10)}
MAX_IMPACT_BPS = Decimal(50)
MINUTES_PER_SESSION = {"equity": Decimal(390), "etf": Decimal(390), "crypto": Decimal(1440)}
FAT_FINGER = Decimal("0.5")  # limit/stop must be within ±50% of last
INITIAL_MARGIN = Decimal("0.5")


@dataclass(frozen=True)
class CostModel:
    commission_per_share: Decimal = Decimal("0.005")
    commission_min: Decimal = Decimal("1.00")
    commission_max_pct: Decimal = Decimal("0.01")
    crypto_commission_pct: Decimal = Decimal("0.001")
    slippage_bps: Decimal = Decimal("2")
    participation_rate: Decimal = Decimal("0.10")


@dataclass(frozen=True)
class Book:
    bid: Decimal
    ask: Decimal
    modelled: bool


class OrderError(ValueError):
    pass


# ---------------- prices ----------------
def effective_book(last: Decimal, bid: Decimal | None, ask: Decimal | None, asset_class: str) -> Book:
    """Use the feed's bid/ask when coherent, otherwise model a symmetric spread around last."""
    if bid is not None and ask is not None and D0 < bid <= ask and (ask - bid) / last < Decimal("0.05"):
        return Book(bid, ask, False)
    half = last * DEFAULT_SPREAD_BPS.get(asset_class, Decimal(5)) * BPS / 2
    return Book(last - half, last + half, True)


def slippage_bps(qty: Decimal, avg_daily_volume: Decimal | None, asset_class: str, cm: CostModel) -> Decimal:
    """Base slippage plus a square-root market-impact term when volume is known."""
    base = cm.slippage_bps
    if not avg_daily_volume or avg_daily_volume <= 0:
        return base
    per_min = avg_daily_volume / MINUTES_PER_SESSION.get(asset_class, Decimal(390))
    impact = Decimal(10) * (qty / per_min).sqrt()
    return base + min(impact, MAX_IMPACT_BPS)


def fill_price(side: str, book: Book, slip_bps: Decimal, limit: Decimal | None = None) -> Decimal | None:
    """Execution price for a marketable order, or None if a limit is not marketable.

    Limit orders never fill through their limit: slippage is capped at the limit price.
    """
    if side == "BUY":
        if limit is not None and book.ask > limit:
            return None
        px = book.ask * (1 + slip_bps * BPS)
        if limit is not None:
            px = min(px, limit)
    else:
        if limit is not None and book.bid < limit:
            return None
        px = book.bid * (1 - slip_bps * BPS)
        if limit is not None:
            px = max(px, limit)
    return px.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def commission(asset_class: str, qty: Decimal, price: Decimal, cm: CostModel) -> Decimal:
    notional = qty * price
    if asset_class == "crypto":
        c = notional * cm.crypto_commission_pct
    else:
        c = max(qty * cm.commission_per_share, cm.commission_min)
        c = min(c, notional * cm.commission_max_pct) if notional > 0 else c
    return c.quantize(CENT, rounding=ROUND_HALF_UP)


# ---------------- triggers ----------------
def update_trail_anchor(side: str, anchor: Decimal | None, book: Book) -> Decimal:
    """Sell trailing stops track the highest bid; buy trailing stops track the lowest ask."""
    if side == "SELL":
        return book.bid if anchor is None else max(anchor, book.bid)
    return book.ask if anchor is None else min(anchor, book.ask)


def trailing_stop_level(side: str, anchor: Decimal, amount: Decimal | None, percent: Decimal | None) -> Decimal:
    off = amount if amount is not None else anchor * percent / 100
    return anchor - off if side == "SELL" else anchor + off


def stop_triggered(side: str, stop: Decimal, book: Book) -> bool:
    return book.ask >= stop if side == "BUY" else book.bid <= stop


# ---------------- sizing ----------------
def round_qty(qty: Decimal, asset_class: str) -> Decimal:
    if asset_class == "crypto":
        return qty.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
    return qty.quantize(Decimal(1), rounding=ROUND_DOWN)


def max_fill_qty(remaining: Decimal, avg_daily_volume: Decimal | None, asset_class: str, cm: CostModel) -> Decimal:
    """Liquidity cap per evaluation tick: participation_rate x average volume per minute."""
    if not avg_daily_volume or avg_daily_volume <= 0:
        return remaining
    per_min = avg_daily_volume / MINUTES_PER_SESSION.get(asset_class, Decimal(390))
    cap = round_qty(per_min * cm.participation_rate, asset_class)
    if cap <= 0:
        cap = Decimal(1) if asset_class != "crypto" else remaining
    return min(remaining, cap)


# ---------------- position accounting ----------------
@dataclass
class FillResult:
    new_qty: Decimal
    new_avg: Decimal
    closed_qty: Decimal  # absolute quantity closed against the existing position
    realized_gross: Decimal
    cash_delta: Decimal  # excluding commission


def apply_fill(pos_qty: Decimal, pos_avg: Decimal, side: str, qty: Decimal, price: Decimal) -> FillResult:
    if qty <= 0:
        raise OrderError("fill quantity must be positive")
    signed = qty if side == "BUY" else -qty
    cash_delta = -signed * price
    if pos_qty == 0 or (pos_qty > 0) == (signed > 0):
        new_qty = pos_qty + signed
        new_avg = (abs(pos_qty) * pos_avg + qty * price) / abs(new_qty)
        return FillResult(new_qty, new_avg, D0, D0, cash_delta)
    closed = min(abs(pos_qty), qty)
    direction = 1 if pos_qty > 0 else -1
    realized = (price - pos_avg) * closed * direction
    new_qty = pos_qty + signed
    if new_qty == 0:
        new_avg = D0
    elif (new_qty > 0) == (pos_qty > 0):
        new_avg = pos_avg  # partial close keeps the original average
    else:
        new_avg = price  # flipped: the remainder opens at the fill price
    return FillResult(new_qty, new_avg, closed, realized, cash_delta)


# ---------------- account maths ----------------
@dataclass
class AccountState:
    cash: Decimal
    long_value: Decimal
    short_value: Decimal  # positive number: absolute market value of shorts

    @property
    def equity(self) -> Decimal:
        return self.cash + self.long_value - self.short_value

    @property
    def gross_exposure(self) -> Decimal:
        return self.long_value + self.short_value


def buying_power(state: AccountState, margin_enabled: bool, reserved: Decimal) -> Decimal:
    """Cash account: unreserved cash. Margin account (Reg T style): excess equity / initial margin."""
    if not margin_enabled:
        return max(state.cash - reserved, D0)
    excess = state.equity - INITIAL_MARGIN * state.gross_exposure - INITIAL_MARGIN * reserved
    return max(excess / INITIAL_MARGIN, D0)


def validate_prices(order_type: str, side: str, last: Decimal, limit: Decimal | None, stop: Decimal | None,
                    trail_amount: Decimal | None, trail_percent: Decimal | None) -> None:
    need_limit = order_type in ("LIMIT", "STOP_LIMIT")
    need_stop = order_type in ("STOP", "STOP_LIMIT")
    if need_limit and (limit is None or limit <= 0):
        raise OrderError("limit price required")
    if need_stop and (stop is None or stop <= 0):
        raise OrderError("stop price required")
    if order_type == "TRAILING_STOP":
        if (trail_amount is None) == (trail_percent is None):
            raise OrderError("trailing stop needs exactly one of trail amount or trail percent")
        if trail_amount is not None and not (D0 < trail_amount < last):
            raise OrderError("trail amount must be positive and below the current price")
        if trail_percent is not None and not (D0 < trail_percent < 50):
            raise OrderError("trail percent must be between 0 and 50")
    for label, p in (("limit", limit), ("stop", stop)):
        if p is not None and abs(p - last) / last > FAT_FINGER:
            raise OrderError(f"{label} price is more than 50% away from the last price ({last}); check for a typo")


# ---------------- per-market trading costs (local currency) ----------------
# Approximate retail costs, Dec 2026. Labelled as approximations in the UI; adjust here if needed.
UK_COMMISSION_GBP = Decimal("3.00")      # flat per order
UK_STAMP_DUTY = Decimal("0.005")         # 0.5% on purchases of UK shares (ETFs exempt)
IN_BROKERAGE_CAP_INR = Decimal("20")     # discount-broker style: lower of Rs 20 or 0.03%
IN_BROKERAGE_PCT = Decimal("0.0003")
IN_STT = Decimal("0.001")                # securities transaction tax, delivery, both sides
IN_EXCHANGE_TXN = Decimal("0.0000297")   # NSE transaction charge
IN_SEBI = Decimal("0.000001")            # SEBI turnover fee
IN_STAMP = Decimal("0.00015")            # stamp duty on purchases
IN_GST = Decimal("0.18")                 # GST on brokerage + exchange + SEBI fees


@dataclass(frozen=True)
class Costs:
    commission: Decimal  # broker + exchange fees (+GST in India), local currency
    taxes: Decimal       # stamp duty / STT, local currency
    detail: dict


def trade_costs(market: str, asset_class: str, side: str, qty: Decimal, price: Decimal, currency: str,
                cm: CostModel) -> Costs:
    notional = qty * price
    q = lambda x: x.quantize(CENT, rounding=ROUND_HALF_UP)  # noqa: E731
    if asset_class == "crypto" or market not in ("LSE", "NSE"):
        c = commission(asset_class, qty, price, cm)
        return Costs(c, D0, {"commission": str(c)})
    if market == "LSE":
        unit = Decimal(100) if currency == "GBp" else Decimal(1)
        c = UK_COMMISSION_GBP * unit
        stamp = q(notional * UK_STAMP_DUTY) if side == "BUY" and asset_class == "equity" else D0
        return Costs(c, stamp, {"commission": str(c), "stamp_duty": str(stamp)})
    brokerage = min(IN_BROKERAGE_CAP_INR, notional * IN_BROKERAGE_PCT)
    txn, sebi = notional * IN_EXCHANGE_TXN, notional * IN_SEBI
    gst = (brokerage + txn + sebi) * IN_GST
    stt = notional * IN_STT
    stamp = notional * IN_STAMP if side == "BUY" else D0
    return Costs(q(brokerage + txn + sebi + gst), q(stt + stamp),
                 {"brokerage": str(q(brokerage)), "exchange": str(q(txn + sebi)), "gst": str(q(gst)),
                  "stt": str(q(stt)), "stamp_duty": str(q(stamp))})
