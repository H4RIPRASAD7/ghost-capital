"""Engine service: applies core maths to persistent state. Every public function commits atomically."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..market.hours import NYSE_HOLIDAYS, SESSIONS, session_open
from ..market.types import UNAVAILABLE, Quote
from ..models import (Account, AuditLog, ClosedPosition, Execution, Instrument, Notification, Order,
                      PortfolioSnapshot, Position, Transaction, utcnow)
from . import core, fx
from .core import D0, INITIAL_MARGIN, AccountState, CostModel, OrderError

WORKING = ("WORKING", "PARTIALLY_FILLED")
ORDER_TYPES = ("MARKET", "LIMIT", "STOP", "STOP_LIMIT", "TRAILING_STOP")


BPS = Decimal("0.0001")


def fx_fee_rate(a: Account) -> Decimal:
    return (a.fx_fee_bps if a.fx_fee_bps is not None else Decimal(25)) * BPS


def base_cost_per_unit(p: Position) -> Decimal:
    """USD cost of one unit at the position's average price."""
    return p.avg_price * (p.avg_fx if p.avg_fx is not None else Decimal(1))


def cost_model(a: Account) -> CostModel:
    return CostModel(a.commission_per_share, a.commission_min, a.commission_max_pct,
                     a.crypto_commission_pct, a.slippage_bps, a.participation_rate)


def new_account(db: Session, user_id: int) -> Account:
    a = Account(user_id=user_id, starting_cash=settings.starting_cash, cash=settings.starting_cash,
                commission_per_share=settings.commission_per_share, commission_min=settings.commission_min,
                commission_max_pct=settings.commission_max_pct, crypto_commission_pct=settings.crypto_commission_pct,
                slippage_bps=settings.slippage_bps, participation_rate=settings.participation_rate,
                fx_fee_bps=Decimal(25))
    db.add(a)
    db.flush()
    audit(db, a.id, "account", a.id, "OPENED", {"starting_cash": str(a.starting_cash)})
    return a


# ---------------- helpers ----------------
def audit(db: Session, account_id: int | None, entity: str, entity_id: int | None, action: str, payload: dict):
    db.add(AuditLog(account_id=account_id, entity=entity, entity_id=entity_id, action=action,
                    payload=_jsonable(payload)))


def _jsonable(v):
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, (Decimal, datetime)):
        return str(v)
    return v


def notify(db: Session, account: Account, level: str, title: str, body: str = ""):
    db.add(Notification(user_id=account.user_id, level=level, title=title, body=body))


def quote_usable(q: Quote | None, now: datetime, allow_old: bool = False) -> str | None:
    """Return a reason string if the quote cannot be used for execution, else None.
    allow_old: the market is closed and the order only rests until the open, so the last close is an
    acceptable reference for validation. Fills still require a fresh quote (see evaluate_order)."""
    if q is None or q.status == UNAVAILABLE or q.last is None or q.last <= 0:
        return "no market data available for this instrument"
    if q.extra.get("stored"):
        return "no market data available right now (provider failed; only an older stored quote exists)"
    age = q.age_seconds(now)
    if age is None:
        return "quote has no timestamp"
    if not allow_old and age > settings.max_quote_age_minutes * 60:
        return f"latest quote is {int(age // 60)} minutes old (limit {settings.max_quote_age_minutes})"
    return None


def compute_expiry(inst: Instrument, now: datetime) -> datetime:
    if inst.market_hours not in SESSIONS:
        return now + timedelta(hours=24)
    tzname, _open, close_t, with_holidays = SESSIONS[inst.market_hours]
    tz = ZoneInfo(tzname)
    local = now.astimezone(tz)
    for i in range(0, 10):
        d = (local + timedelta(days=i)).date()
        if d.weekday() >= 5 or (with_holidays and d in NYSE_HOLIDAYS):
            continue
        close = datetime(d.year, d.month, d.day, close_t.hour, close_t.minute, tzinfo=tz)
        if close > now:
            return close.astimezone(timezone.utc)
    return now + timedelta(days=1)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def positions(db: Session, account_id: int) -> list[Position]:
    return list(db.scalars(select(Position).where(Position.account_id == account_id)))


def working_orders(db: Session, account_id: int) -> list[Order]:
    return list(db.scalars(select(Order).where(Order.account_id == account_id, Order.status.in_(WORKING))))


def account_state(db: Session, account: Account, marks: dict[int, Decimal]) -> tuple[AccountState, bool]:
    long_v, short_v, ok = D0, D0, True
    for p in positions(db, account.id):
        m = marks.get(p.instrument_id)  # marks are in USD
        if m is None:
            m, ok = base_cost_per_unit(p), False  # flagged: marked at cost because no price was available
        mv = p.quantity * m
        if mv >= 0:
            long_v += mv
        else:
            short_v += -mv
    return AccountState(account.cash, long_v, short_v), ok


def reserved_notional(db: Session, account: Account, marks: dict[int, Decimal], exclude_id: int | None = None) -> Decimal:
    """Cash/margin held back for working entry orders so the same money can't be spent twice."""
    total = D0
    for o in working_orders(db, account.id):
        if o.id == exclude_id or o.parent_id is not None:
            continue
        if not account.margin_enabled and o.side != "BUY":
            continue
        ref_local = o.limit_price or o.stop_price
        rate = fx.try_rate(o.instrument.currency)
        ref = ref_local * rate if (ref_local and rate is not None) else (marks.get(o.instrument_id) or D0)
        total += (o.quantity - o.filled_quantity) * ref
    return total


def _pending_sell_qty(db: Session, account_id: int, instrument_id: int, exclude_id: int | None = None) -> Decimal:
    """Working sell quantity, counting each OCO bracket once (only one leg can fill)."""
    by_group: dict[str, Decimal] = {}
    total = D0
    for o in working_orders(db, account_id):
        if o.instrument_id != instrument_id or o.side != "SELL" or o.id == exclude_id:
            continue
        rem = o.quantity - o.filled_quantity
        if o.oco_group:
            by_group[o.oco_group] = max(by_group.get(o.oco_group, D0), rem)
        else:
            total += rem
    return total + sum(by_group.values(), D0)


# ---------------- placing ----------------
def place_order(db: Session, account: Account, inst: Instrument, quote: Quote | None, req: dict,
                marks: dict[int, Decimal], now: datetime | None = None) -> Order:
    """Validate and persist an order. Rejections are persisted too (status REJECTED) for the audit trail."""
    now = now or utcnow()
    side = req["side"].upper()
    otype = req["order_type"].upper()
    o = Order(account_id=account.id, instrument_id=inst.id, side=side, order_type=otype,
              quantity=Decimal(str(req["quantity"])), limit_price=_d(req.get("limit_price")),
              stop_price=_d(req.get("stop_price")), trail_amount=_d(req.get("trail_amount")),
              trail_percent=_d(req.get("trail_percent")), time_in_force=req.get("time_in_force", "GTC").upper(),
              attach_stop_loss=_d(req.get("stop_loss")), attach_take_profit=_d(req.get("take_profit")),
              strategy_tag=req.get("strategy_tag"), status="WORKING", filled_quantity=D0,
              source=req.get("source") or "MANUAL", algo_id=req.get("algo_id"))
    db.add(o)
    db.flush()
    try:
        _validate_new(db, account, inst, quote, o, marks, now)
    except OrderError as e:
        o.status, o.reject_reason = "REJECTED", str(e)
        audit(db, account.id, "order", o.id, "REJECTED", {"reason": str(e), **_order_payload(o, inst)})
        notify(db, account, "error", f"Order rejected: {side} {o.quantity} {inst.symbol}", str(e))
        db.commit()
        return o
    if o.time_in_force == "DAY":
        o.expires_at = compute_expiry(inst, now)
    audit(db, account.id, "order", o.id, "SUBMITTED", _order_payload(o, inst))
    db.commit()
    if session_open(inst.market_hours, now) and quote_usable(quote, now) is None:
        evaluate_order(db, account, o, inst, quote, marks, now)
    return o


def _validate_new(db, account, inst, quote, o: Order, marks, now):
    if not inst.tradable:
        raise OrderError(f"{inst.symbol} is view-only (indices and FX pairs can be charted but not traded)")
    if inst.currency not in fx.SUPPORTED:
        raise OrderError(f"{inst.symbol} is quoted in {inst.currency}; this account trades USD, GBP and INR instruments")
    if o.side not in ("BUY", "SELL"):
        raise OrderError("side must be BUY or SELL")
    if o.order_type not in ORDER_TYPES:
        raise OrderError(f"order type must be one of {', '.join(ORDER_TYPES)}")
    if o.time_in_force not in ("DAY", "GTC"):
        raise OrderError("time in force must be DAY or GTC")
    if o.quantity <= 0:
        raise OrderError("quantity must be positive")
    if core.round_qty(o.quantity, inst.asset_class) != o.quantity:
        raise OrderError("equities and ETFs trade in whole shares" if inst.asset_class != "crypto"
                         else "crypto quantity supports up to 8 decimals")
    # A limit/stop order placed while its market is closed only rests until the open, so it can be checked
    # against the last close. It cannot fill until a fresh quote arrives during the session.
    if o.order_type == "MARKET" and not session_open(inst.market_hours, now):
        raise OrderError("market is closed: use a limit or stop order, which will wait for the open")
    resting_closed = o.order_type != "MARKET" and not session_open(inst.market_hours, now)
    reason = quote_usable(quote, now, allow_old=resting_closed)
    if reason:
        raise OrderError(f"cannot price order: {reason}")
    last = quote.last
    core.validate_prices(o.order_type, o.side, last, o.limit_price, o.stop_price, o.trail_amount, o.trail_percent)

    # Bracket sanity
    ref = o.limit_price or o.stop_price or last
    if o.attach_stop_loss is not None or o.attach_take_profit is not None:
        sl, tp = o.attach_stop_loss, o.attach_take_profit
        if o.side == "BUY" and ((sl is not None and sl >= ref) or (tp is not None and tp <= ref)):
            raise OrderError("for a buy, stop-loss must be below and take-profit above the entry price")
        if o.side == "SELL" and ((sl is not None and sl <= ref) or (tp is not None and tp >= ref)):
            raise OrderError("for a short sale, stop-loss must be above and take-profit below the entry price")

    pos = db.scalar(select(Position).where(Position.account_id == account.id, Position.instrument_id == inst.id))
    pos_qty = pos.quantity if pos else D0
    state, _ = account_state(db, account, marks)
    reserved = reserved_notional(db, account, marks, exclude_id=o.id)
    try:
        rate = fx.rate(inst.currency, for_execution=not resting_closed, now=now)
    except fx.FxError as e:
        raise OrderError(f"cannot convert {inst.currency} to USD: {e}")
    book = core.effective_book(last, quote.bid, quote.ask, inst.asset_class)
    est_px = max(ref, book.ask) if o.side == "BUY" else ref
    costs = core.trade_costs(inst.market_hours, inst.asset_class, o.side, o.quantity, est_px, inst.currency,
                             cost_model(account))
    fee = fx_fee_rate(account) if inst.currency != fx.BASE else D0
    est_cost = (o.quantity * est_px + costs.commission + costs.taxes) * rate * (1 + fee)  # USD

    if not account.margin_enabled:
        if o.side == "SELL":
            available = pos_qty - _pending_sell_qty(db, account.id, inst.id, exclude_id=o.id)
            if o.quantity > available:
                raise OrderError(f"cash account cannot short: you can sell at most {max(available, D0)} "
                                 "(enable margin in Settings to short)")
        else:
            bp = core.buying_power(state, False, reserved)
            if est_cost > bp:
                raise OrderError(f"insufficient buying power: need ~${est_cost:,.2f}, have ${bp:,.2f}")
    else:
        signed = o.quantity if o.side == "BUY" else -o.quantity
        added = max(abs(pos_qty + signed) - abs(pos_qty), D0) * est_px * rate
        bp = core.buying_power(state, True, reserved)
        if added > bp:
            raise OrderError(f"insufficient buying power: order adds ${added:,.2f} exposure, "
                             f"buying power ${bp:,.2f}")


# ---------------- evaluating ----------------
def evaluate_order(db: Session, account: Account, o: Order, inst: Instrument, quote: Quote,
                   marks: dict[int, Decimal], now: datetime | None = None) -> bool:
    """Try to trigger/fill one working order against a quote. Returns True if anything changed."""
    now = now or utcnow()
    if o.status not in WORKING:
        return False
    if o.expires_at and now >= _aware(o.expires_at):
        _close_order(db, account, o, inst, "EXPIRED", "day order expired at market close")
        db.commit()
        return True
    if not session_open(inst.market_hours, now) or quote_usable(quote, now):
        return False

    try:
        rate = fx.rate(inst.currency, for_execution=True, now=now)
    except fx.FxError:
        return False  # no usable exchange rate: the order keeps working until one is available
    cm = cost_model(account)
    book = core.effective_book(quote.last, quote.bid, quote.ask, inst.asset_class)
    changed = False

    if o.order_type == "TRAILING_STOP" and not o.triggered:
        o.trail_anchor = core.update_trail_anchor(o.side, o.trail_anchor, book)
        level = core.trailing_stop_level(o.side, o.trail_anchor, o.trail_amount, o.trail_percent)
        if o.stop_price != level:
            o.stop_price, changed = level, True
    if o.order_type in ("STOP", "STOP_LIMIT", "TRAILING_STOP") and not o.triggered:
        if core.stop_triggered(o.side, o.stop_price, book):
            o.triggered, changed = True, True
            audit(db, account.id, "order", o.id, "TRIGGERED", {"stop": o.stop_price, "bid": book.bid, "ask": book.ask})
        else:
            if changed:
                db.commit()
            return changed

    limit = o.limit_price if o.order_type in ("LIMIT", "STOP_LIMIT") else None
    remaining = o.quantity - o.filled_quantity
    qty = core.max_fill_qty(remaining, quote.avg_volume, inst.asset_class, cm)

    pos = db.scalar(select(Position).where(Position.account_id == account.id, Position.instrument_id == inst.id))
    pos_qty = pos.quantity if pos else D0

    # Bracket legs are reduce-only: never open a new position.
    if o.parent_id is not None:
        closable = pos_qty if o.side == "SELL" else -pos_qty
        if closable <= 0:
            _close_order(db, account, o, inst, "CANCELLED", "position already closed")
            db.commit()
            return True
        qty = min(qty, closable)

    slip = core.slippage_bps(qty, quote.avg_volume, inst.asset_class, cm)
    px = core.fill_price(o.side, book, slip, limit)
    if px is None:
        if changed:
            db.commit()
        return changed

    # Final affordability check at the actual fill price.
    if o.parent_id is None:
        state, _ = account_state(db, account, marks)
        if not account.margin_enabled:
            if o.side == "SELL":
                qty = min(qty, max(pos_qty, D0))
            else:
                # USD per unit with headroom for commission, taxes and the FX conversion fee
                per_unit = px * rate * (1 + Decimal("0.012") + fx_fee_rate(account))
                affordable = core.round_qty(account.cash / per_unit, inst.asset_class)
                qty = min(qty, affordable)
        else:
            signed = qty if o.side == "BUY" else -qty
            added = max(abs(pos_qty + signed) - abs(pos_qty), D0) * px * rate
            if added > core.buying_power(state, True, D0):
                qty = D0
        if qty <= 0:
            status = "REJECTED" if o.filled_quantity == 0 else "CANCELLED"
            _close_order(db, account, o, inst, status, "insufficient buying power at fill time")
            db.commit()
            return True

    _execute(db, account, o, inst, quote, book, qty, px, slip, cm, pos, now, rate)
    db.commit()
    return True


def _execute(db, account, o, inst, quote, book, qty, px, slip, cm, pos, now, rate=Decimal(1)):
    """Fill `qty` at `px` (instrument currency). Cash, costs and P&L are booked in USD at `rate`."""
    costs = core.trade_costs(inst.market_hours, inst.asset_class, o.side, qty, px, inst.currency, cm)
    cent = Decimal("0.01")
    comm = (costs.commission * rate).quantize(cent)
    taxes = (costs.taxes * rate).quantize(cent)
    old_qty = pos.quantity if pos else D0
    old_avg = pos.avg_price if pos else D0
    old_cpu = base_cost_per_unit(pos) if pos else D0  # USD per unit
    fr = core.apply_fill(old_qty, old_avg, o.side, qty, px)
    trade_usd = fr.cash_delta * rate
    fx_fee = (abs(trade_usd) * fx_fee_rate(account)).quantize(cent) if inst.currency != fx.BASE else D0
    all_costs = comm + taxes + fx_fee
    realized = D0
    if fr.closed_qty > 0:
        direction = 1 if old_qty > 0 else -1
        realized = (px * rate - old_cpu) * fr.closed_qty * direction  # includes the currency move
    ref_px = book.ask if o.side == "BUY" else book.bid
    slip_cost = abs(px - ref_px) * qty * rate

    ex = Execution(order_id=o.id, account_id=account.id, instrument_id=inst.id, side=o.side, quantity=qty,
                   price=px, commission=comm, slippage_cost=slip_cost, realized_pnl=realized,
                   currency=inst.currency, fx_rate=rate, taxes=taxes, fx_fee=fx_fee,
                   quote_snapshot={"last": str(quote.last), "bid": str(book.bid), "ask": str(book.ask),
                                   "spread_modelled": book.modelled, "status": quote.status,
                                   "source": quote.source, "as_of": quote.as_of.isoformat() if quote.as_of else None,
                                   "slippage_bps": str(slip), "currency": inst.currency, "fx_usd_per_unit": str(rate),
                                   "costs_local": costs.detail})
    db.add(ex)
    db.flush()

    # Cash ledger (USD)
    local = f" ({inst.currency} {abs(fr.cash_delta):,.2f} @ {rate:.6f})" if inst.currency != fx.BASE else ""
    account.cash = account.cash + trade_usd
    db.add(Transaction(account_id=account.id, tx_type="TRADE", amount=trade_usd, balance_after=account.cash,
                       description=f"{o.side} {qty} {inst.symbol} @ {px}{local}", execution_id=ex.id))
    for tx_type, amt, label in (("COMMISSION", comm, "Commission"), ("TAX", taxes, "Stamp duty / transaction tax"),
                                ("FX_FEE", fx_fee, f"Currency conversion fee {inst.currency}/USD")):
        if amt > 0 or tx_type == "COMMISSION":
            account.cash = account.cash - amt
            db.add(Transaction(account_id=account.id, tx_type=tx_type, amount=-amt, balance_after=account.cash,
                               description=f"{label} {inst.symbol}", execution_id=ex.id))

    # Closed lot (P&L in USD)
    if fr.closed_qty > 0 and pos is not None:
        entry_comm = pos.entry_commission * fr.closed_qty / abs(old_qty)
        exit_comm = all_costs * fr.closed_qty / qty
        db.add(ClosedPosition(account_id=account.id, instrument_id=inst.id,
                              direction="LONG" if old_qty > 0 else "SHORT", quantity=fr.closed_qty,
                              entry_price=old_avg, exit_price=px, entry_time=_aware(pos.opened_at), exit_time=now,
                              gross_pnl=realized, commissions=entry_comm + exit_comm,
                              net_pnl=realized - entry_comm - exit_comm, exit_order_id=o.id,
                              strategy_tag=pos.strategy_tag or o.strategy_tag, currency=inst.currency))
        pos.entry_commission -= entry_comm

    opened = qty - fr.closed_qty
    if fr.new_qty == 0:
        if pos is not None:
            db.delete(pos)
    else:
        if pos is None:
            pos = Position(account_id=account.id, instrument_id=inst.id, quantity=D0, avg_price=D0,
                           opened_at=now, entry_commission=D0, currency=inst.currency, avg_fx=rate)
            db.add(pos)
        flipped = old_qty != 0 and (old_qty > 0) != (fr.new_qty > 0)
        if flipped:
            pos.opened_at, pos.entry_commission, pos.strategy_tag = now, D0, None
        if opened > 0 and o.strategy_tag and not pos.strategy_tag:
            pos.strategy_tag = o.strategy_tag
        if old_qty == 0 or flipped:
            new_cpu = px * rate
        elif fr.closed_qty == 0:  # adding: blend the USD cost per unit
            new_cpu = (abs(old_qty) * old_cpu + qty * px * rate) / abs(fr.new_qty)
        else:  # partial close keeps the original cost basis
            new_cpu = old_cpu
        pos.quantity, pos.avg_price = fr.new_qty, fr.new_avg
        pos.currency = inst.currency
        pos.avg_fx = new_cpu / fr.new_avg if fr.new_avg else rate
        if opened > 0:
            pos.entry_commission += all_costs * opened / qty

    # Order state
    prev_filled = o.filled_quantity
    o.filled_quantity = prev_filled + qty
    o.avg_fill_price = px if not o.avg_fill_price else (o.avg_fill_price * prev_filled + px * qty) / o.filled_quantity
    o.status = "FILLED" if o.filled_quantity >= o.quantity else "PARTIALLY_FILLED"
    audit(db, account.id, "order", o.id, "FILL", {"qty": qty, "price": px, "currency": inst.currency,
                                                  "fx_usd_per_unit": rate, "commission_usd": comm,
                                                  "taxes_usd": taxes, "fx_fee_usd": fx_fee,
                                                  "realized_usd": realized, "status": o.status,
                                                  "source": o.source or "MANUAL", "algo_id": o.algo_id})
    notify(db, account, "info", f"{'Filled' if o.status == 'FILLED' else 'Partial fill'}: {o.side} {qty} "
                                f"{inst.symbol} @ {px:,.4f} {inst.currency}", f"Costs ${all_costs}")

    # Brackets: entry fills grow the protective legs; a leg fill shrinks or cancels its sibling.
    if o.parent_id is None and (o.attach_stop_loss is not None or o.attach_take_profit is not None):
        _grow_bracket(db, account, o, inst, qty)
    if o.oco_group and o.parent_id is not None:
        for sib in db.scalars(select(Order).where(Order.oco_group == o.oco_group, Order.id != o.id,
                                                  Order.status.in_(WORKING))):
            if o.status == "FILLED":
                _close_order(db, account, sib, inst, "CANCELLED", "OCO: other leg filled")
            else:
                sib.quantity = max(sib.quantity - qty, sib.filled_quantity)


def _grow_bracket(db, account, parent: Order, inst, qty):
    legs = list(db.scalars(select(Order).where(Order.parent_id == parent.id, Order.status.in_(WORKING))))
    if legs:
        for leg in legs:
            leg.quantity += qty
        return
    group = f"oco-{uuid.uuid4().hex[:12]}"
    exit_side = "SELL" if parent.side == "BUY" else "BUY"
    if parent.attach_stop_loss is not None:
        db.add(Order(account_id=account.id, instrument_id=inst.id, side=exit_side, order_type="STOP",
                     quantity=qty, stop_price=parent.attach_stop_loss, status="WORKING", parent_id=parent.id,
                     oco_group=group, time_in_force="GTC", filled_quantity=D0, strategy_tag=parent.strategy_tag,
                     source=parent.source, algo_id=parent.algo_id))
    if parent.attach_take_profit is not None:
        db.add(Order(account_id=account.id, instrument_id=inst.id, side=exit_side, order_type="LIMIT",
                     quantity=qty, limit_price=parent.attach_take_profit, status="WORKING", parent_id=parent.id,
                     oco_group=group, time_in_force="GTC", filled_quantity=D0, strategy_tag=parent.strategy_tag,
                     source=parent.source, algo_id=parent.algo_id))
    db.flush()
    audit(db, account.id, "order", parent.id, "BRACKET_CREATED",
          {"oco_group": group, "stop_loss": parent.attach_stop_loss, "take_profit": parent.attach_take_profit})


def _close_order(db, account, o: Order, inst, status: str, reason: str):
    o.status, o.reject_reason = status, reason
    audit(db, account.id, "order", o.id, status, {"reason": reason})
    if status in ("REJECTED", "EXPIRED"):
        notify(db, account, "warn", f"Order {status.lower()}: {o.side} {o.quantity} {inst.symbol}", reason)


# ---------------- user actions ----------------
def cancel_order(db: Session, account: Account, o: Order) -> Order:
    if o.status not in WORKING:
        raise OrderError(f"order is {o.status}, cannot cancel")
    _close_order(db, account, o, o.instrument, "CANCELLED", "cancelled by user")
    for child in db.scalars(select(Order).where(Order.parent_id == o.id, Order.status.in_(WORKING))):
        if o.filled_quantity == 0:
            _close_order(db, account, child, o.instrument, "CANCELLED", "parent cancelled")
    db.commit()
    return o


def modify_order(db: Session, account: Account, o: Order, changes: dict, quote: Quote | None,
                 marks: dict[int, Decimal], now: datetime | None = None) -> Order:
    now = now or utcnow()
    if o.status not in WORKING:
        raise OrderError(f"order is {o.status}, cannot modify")
    reason = quote_usable(quote, now)
    last = quote.last if not reason else (o.limit_price or o.stop_price)
    new_qty = _d(changes.get("quantity")) or o.quantity
    if new_qty < o.filled_quantity or new_qty <= 0:
        raise OrderError("quantity cannot be below the already-filled amount")
    limit = _d(changes.get("limit_price")) if "limit_price" in changes else o.limit_price
    stop = _d(changes.get("stop_price")) if "stop_price" in changes else o.stop_price
    if o.order_type == "TRAILING_STOP":
        stop = None
    core.validate_prices(o.order_type, o.side, last, limit, stop, o.trail_amount, o.trail_percent)
    before = _order_payload(o, o.instrument)
    o.quantity, o.limit_price = new_qty, limit
    if o.order_type != "TRAILING_STOP":
        o.stop_price = stop
    audit(db, account.id, "order", o.id, "MODIFIED", {"before": before, "after": _order_payload(o, o.instrument)})
    db.commit()
    if not reason:
        evaluate_order(db, account, o, o.instrument, quote, marks, now)
    return o


def snapshot(db: Session, account: Account, marks: dict[int, Decimal], now: datetime | None = None):
    state, ok = account_state(db, account, marks)
    db.add(PortfolioSnapshot(account_id=account.id, ts=now or utcnow(), equity=state.equity, cash=state.cash,
                             long_value=state.long_value, short_value=state.short_value, priced_ok=ok))
    db.commit()


def reset_account(db: Session, account: Account):
    for o in working_orders(db, account.id):
        _close_order(db, account, o, o.instrument, "CANCELLED", "account reset")
    for p in positions(db, account.id):
        db.delete(p)
    adj = account.starting_cash - account.cash
    account.cash = account.starting_cash
    db.add(Transaction(account_id=account.id, tx_type="RESET", amount=adj, balance_after=account.cash,
                       description="Account reset to starting cash"))
    audit(db, account.id, "account", account.id, "RESET", {"cash": account.cash})
    db.commit()


def _order_payload(o: Order, inst: Instrument) -> dict:
    return {"symbol": inst.symbol, "side": o.side, "type": o.order_type, "qty": o.quantity,
            "limit": o.limit_price, "stop": o.stop_price, "trail_amount": o.trail_amount,
            "trail_percent": o.trail_percent, "tif": o.time_in_force,
            "stop_loss": o.attach_stop_loss, "take_profit": o.attach_take_profit}


def _d(x) -> Decimal | None:
    if x is None or x == "":
        return None
    return Decimal(str(x))


def margin_required(state: AccountState) -> Decimal:
    return INITIAL_MARGIN * state.gross_exposure
