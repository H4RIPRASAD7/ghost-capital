import asyncio
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engine import fx
from ..engine.service import WORKING
from ..market.service import market
from ..market.types import UNAVAILABLE, Quote
from ..models import Account, Instrument, Order, Position

account_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


async def marks_for(db: Session, account: Account, extra_symbols: list[str] | None = None
                    ) -> tuple[dict[int, Decimal], dict[str, Quote], dict[str, Instrument]]:
    """Quotes for every instrument the account holds or has working orders in, plus extras."""
    ids = {p.instrument_id for p in db.scalars(select(Position).where(Position.account_id == account.id))}
    ids |= {o.instrument_id for o in db.scalars(select(Order).where(Order.account_id == account.id,
                                                                     Order.status.in_(WORKING)))}
    insts = {i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.id.in_(ids)))} if ids else {}
    for s in extra_symbols or []:
        if s not in insts:
            i = db.scalar(select(Instrument).where(Instrument.symbol == s))
            if i:
                insts[s] = i
    fx_syms = fx.pair_symbols()
    quotes = await market.get_quotes(list(insts) + fx_syms, with_profile=True)
    fx.update_from_quotes(quotes)
    for s in fx_syms:
        if s not in insts:
            quotes.pop(s, None)
    marks = {}  # USD value of one unit, at the latest price and exchange rate
    for s, q in quotes.items():
        if q.status != UNAVAILABLE and q.last and s in insts:
            rate = fx.try_rate(insts[s].currency)
            if rate is not None:
                marks[insts[s].id] = q.last * rate
    return marks, quotes, insts


def f(x):
    return float(x) if x is not None else None


def order_out(o: Order) -> dict:
    return {
        "id": o.id, "symbol": o.instrument.symbol, "side": o.side, "order_type": o.order_type,
        "quantity": f(o.quantity), "filled_quantity": f(o.filled_quantity), "avg_fill_price": f(o.avg_fill_price),
        "limit_price": f(o.limit_price), "stop_price": f(o.stop_price), "trail_amount": f(o.trail_amount),
        "trail_percent": f(o.trail_percent), "triggered": o.triggered, "time_in_force": o.time_in_force,
        "status": o.status, "reject_reason": o.reject_reason, "parent_id": o.parent_id, "oco_group": o.oco_group,
        "stop_loss": f(o.attach_stop_loss), "take_profit": f(o.attach_take_profit),
        "expires_at": o.expires_at.isoformat() if o.expires_at else None,
        "created_at": o.created_at.isoformat(), "updated_at": o.updated_at.isoformat() if o.updated_at else None,
        "currency": o.instrument.currency, "source": o.source or "MANUAL", "algo_id": o.algo_id,
    }
