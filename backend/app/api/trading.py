from datetime import datetime, time, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..engine import core, fx
from ..engine import service as eng
from ..engine.core import D0, OrderError
from ..market.service import ensure_instrument
from ..models import (Account, Algorithm, AuditLog, ClosedPosition, Execution, Notification, Order, PortfolioSnapshot,
                      Transaction, User)
from ..schemas import AccountSettingsIn, OrderIn, OrderModifyIn
from ..security import current_account, current_user
from .common import account_locks, f, marks_for, order_out

router = APIRouter(prefix="/api", tags=["trading"])


# ---------------- account & portfolio ----------------
@router.get("/account/summary")
async def summary(db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    marks, quotes, insts = await marks_for(db, acct)
    state, priced_ok = eng.account_state(db, acct, marks)
    reserved = eng.reserved_notional(db, acct, marks)
    bp = core.buying_power(state, acct.margin_enabled, reserved)
    pos_rows = eng.positions(db, acct.id)

    unreal = D0
    positions_out = []
    from ..algo.runner import all_algo_net
    algo_net = all_algo_net(db, acct.id)
    by_class: dict[str, Decimal] = {}
    by_sector: dict[str, Decimal] = {}
    for p in pos_rows:
        sym = p.instrument.symbol
        q = quotes.get(sym)
        mark = marks.get(p.instrument_id)  # USD per unit
        cpu = eng.base_cost_per_unit(p)  # USD cost per unit
        rate = fx.try_rate(p.instrument.currency)
        local_mark = q.last if (mark is not None and q) else None
        mv = p.quantity * mark if mark is not None else None
        upl = (mark - cpu) * p.quantity if mark is not None else None
        day = ((q.last - q.prev_close) * p.quantity * rate
               if (mark is not None and q and q.prev_close and rate is not None) else None)
        if upl is not None:
            unreal += upl
        if mv is not None:
            by_class[p.instrument.asset_class] = by_class.get(p.instrument.asset_class, D0) + abs(mv)
            sec = p.instrument.sector or p.instrument.asset_class.title()
            by_sector[sec] = by_sector.get(sec, D0) + abs(mv)
        positions_out.append({
            "symbol": sym, "name": p.instrument.name, "asset_class": p.instrument.asset_class,
            "sector": p.instrument.sector, "quantity": f(p.quantity), "avg_price": f(p.avg_price),
            "currency": p.instrument.currency, "fx_rate": f(rate), "avg_fx": f(p.avg_fx or Decimal(1)),
            "mark": f(local_mark), "mark_usd": f(mark), "market_value": f(mv), "unrealized_pnl": f(upl),
            "unrealized_pct": f((mark / cpu - 1) * 100 * (1 if p.quantity > 0 else -1)) if mark and cpu else None,
            "day_change_value": f(day), "weight_pct": None, "direction": "LONG" if p.quantity > 0 else "SHORT",
            "quote_status": q.status if q else "UNAVAILABLE", "quote_as_of": q.as_of.isoformat() if q and q.as_of else None,
            "opened_at": p.opened_at.isoformat(),
            "algo_quantity": f(algo_net.get(p.instrument_id, D0)),
            "manual_quantity": f(p.quantity - algo_net.get(p.instrument_id, D0)),
        })
    gross = state.gross_exposure
    for row in positions_out:
        if row["market_value"] is not None and gross > 0:
            row["weight_pct"] = abs(row["market_value"]) / float(gross) * 100

    realized_gross = db.scalar(select(func.coalesce(func.sum(ClosedPosition.gross_pnl), 0))
                               .where(ClosedPosition.account_id == acct.id)) or 0
    realized_net = db.scalar(select(func.coalesce(func.sum(ClosedPosition.net_pnl), 0))
                             .where(ClosedPosition.account_id == acct.id)) or 0
    commissions = -(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(
        Transaction.account_id == acct.id, Transaction.tx_type == "COMMISSION")) or 0)

    # Daily P&L: equity now vs the last snapshot before 00:00 UTC today
    start = datetime.combine(datetime.now(timezone.utc).date(), time(0), tzinfo=timezone.utc)
    base = db.scalar(select(PortfolioSnapshot.equity).where(PortfolioSnapshot.account_id == acct.id,
                     PortfolioSnapshot.ts < start).order_by(PortfolioSnapshot.ts.desc()).limit(1))
    if base is None:
        base = acct.starting_cash if eng._aware(acct.created_at) >= start else None
    equity = state.equity
    return {
        "simulated": True, "currency": acct.base_currency, "margin_enabled": acct.margin_enabled,
        "starting_cash": f(acct.starting_cash), "cash": f(acct.cash), "equity": f(equity),
        "long_value": f(state.long_value), "short_value": f(state.short_value), "gross_exposure": f(gross),
        "invested_capital": f(sum((abs(p.quantity) * eng.base_cost_per_unit(p) for p in pos_rows), D0)),
        "fx": fx.snapshot(), "fx_fee_bps": f(acct.fx_fee_bps if acct.fx_fee_bps is not None else Decimal(25)),
        "buying_power": f(bp), "reserved_for_orders": f(reserved),
        "margin_requirement": f(eng.margin_required(state)) if acct.margin_enabled else None,
        "unrealized_pnl": f(unreal), "realized_pnl_gross": float(realized_gross), "realized_pnl_net": float(realized_net),
        "commissions_paid": float(commissions),
        "total_pnl": f(equity - acct.starting_cash), "total_return_pct": f((equity / acct.starting_cash - 1) * 100),
        "daily_pnl": f(equity - base) if base is not None else None,
        "priced_ok": priced_ok, "positions": positions_out,
        "allocation_by_class": {k: f(v) for k, v in by_class.items()},
        "allocation_by_sector": {k: f(v) for k, v in by_sector.items()},
        "settings": {k: f(getattr(acct, k)) for k in ("commission_per_share", "commission_min", "commission_max_pct",
                                                      "crypto_commission_pct", "slippage_bps", "participation_rate")}
        | {"fx_fee_bps": f(acct.fx_fee_bps if acct.fx_fee_bps is not None else Decimal(25))},
    }


@router.patch("/account/settings")
async def update_settings(body: AccountSettingsIn, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    changes = body.model_dump(exclude_none=True)
    async with account_locks[acct.id]:
        if changes.get("margin_enabled") is False and any(p.quantity < 0 for p in eng.positions(db, acct.id)):
            raise HTTPException(400, "close short positions before disabling margin")
        for k, v in changes.items():
            setattr(acct, k, v)
        eng.audit(db, acct.id, "account", acct.id, "SETTINGS", {k: str(v) for k, v in changes.items()})
        db.commit()
    return {"ok": True}


@router.post("/account/reset")
async def reset(db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    async with account_locks[acct.id]:
        eng.reset_account(db, acct)
    return {"ok": True}


@router.get("/portfolio/equity-curve")
def equity_curve(db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    rows = db.scalars(select(PortfolioSnapshot).where(PortfolioSnapshot.account_id == acct.id)
                      .order_by(PortfolioSnapshot.ts)).all()
    return [{"time": int(eng._aware(r.ts).timestamp()), "equity": float(r.equity), "cash": float(r.cash),
             "priced_ok": r.priced_ok} for r in rows]


# ---------------- orders ----------------
@router.get("/orders")
def list_orders(status: str = Query("all"), limit: int = Query(200, le=1000), source: str = Query("all"),
                db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    stmt = select(Order).where(Order.account_id == acct.id)
    if source == "MANUAL":
        stmt = stmt.where((Order.source.is_(None)) | (Order.source == "MANUAL"))
    elif source == "ALGO":
        stmt = stmt.where(Order.source == "ALGO")
    if status == "open":
        stmt = stmt.where(Order.status.in_(eng.WORKING))
    elif status == "closed":
        stmt = stmt.where(Order.status.not_in(eng.WORKING))
    rows = list(db.scalars(stmt.order_by(Order.id.desc()).limit(limit)))
    names = {a.id: a.name for a in db.scalars(select(Algorithm).where(Algorithm.account_id == acct.id))}
    return [order_out(o) | {"algo_name": names.get(o.algo_id)} for o in rows]


@router.post("/orders")
async def submit(body: OrderIn, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    inst = ensure_instrument(db, body.symbol)
    async with account_locks[acct.id]:
        marks, quotes, _ = await marks_for(db, acct, [inst.symbol])
        db.refresh(acct)
        o = eng.place_order(db, acct, inst, quotes.get(inst.symbol), body.model_dump(), marks)
        warnings = []
        if o.status != "REJECTED":
            from ..engine import limits
            db.refresh(acct)
            warnings = limits.check(db, acct, marks)
            limits.notify_new(db, acct, warnings)
    db.refresh(o)
    return order_out(o) | {"risk_warnings": warnings}


@router.patch("/orders/{order_id}")
async def modify(order_id: int, body: OrderModifyIn, db: Session = Depends(get_db),
                 acct: Account = Depends(current_account)):
    async with account_locks[acct.id]:
        o = _own_order(db, acct, order_id)
        marks, quotes, _ = await marks_for(db, acct, [o.instrument.symbol])
        try:
            eng.modify_order(db, acct, o, body.model_dump(exclude_none=True), quotes.get(o.instrument.symbol), marks)
        except OrderError as e:
            db.rollback()
            raise HTTPException(400, str(e))
    db.refresh(o)
    return order_out(o)


@router.delete("/orders/{order_id}")
async def cancel(order_id: int, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    async with account_locks[acct.id]:
        o = _own_order(db, acct, order_id)
        try:
            eng.cancel_order(db, acct, o)
        except OrderError as e:
            raise HTTPException(400, str(e))
    return order_out(o)


def _own_order(db, acct, order_id) -> Order:
    o = db.get(Order, order_id)
    if not o or o.account_id != acct.id:
        raise HTTPException(404, "order not found")
    return o


# ---------------- history ----------------
@router.get("/executions")
def executions(limit: int = Query(200, le=2000), db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    rows = db.scalars(select(Execution).where(Execution.account_id == acct.id).order_by(Execution.id.desc()).limit(limit))
    return [{"id": e.id, "order_id": e.order_id, "symbol": e.instrument.symbol, "side": e.side,
             "quantity": f(e.quantity), "price": f(e.price), "commission": f(e.commission),
             "slippage_cost": f(e.slippage_cost), "realized_pnl": f(e.realized_pnl),
             "currency": e.currency or "USD", "fx_rate": f(e.fx_rate), "taxes": f(e.taxes), "fx_fee": f(e.fx_fee),
             "quote": e.quote_snapshot, "time": e.created_at.isoformat()} for e in rows]


@router.get("/closed-positions")
def closed(limit: int = Query(500, le=5000), db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    rows = db.scalars(select(ClosedPosition).where(ClosedPosition.account_id == acct.id)
                      .order_by(ClosedPosition.id.desc()).limit(limit))
    return [{"id": c.id, "symbol": c.instrument.symbol, "direction": c.direction, "quantity": f(c.quantity),
             "entry_price": f(c.entry_price), "exit_price": f(c.exit_price), "entry_time": c.entry_time.isoformat(),
             "exit_time": c.exit_time.isoformat(), "gross_pnl": f(c.gross_pnl), "commissions": f(c.commissions),
             "net_pnl": f(c.net_pnl), "strategy": c.strategy_tag, "currency": c.currency or "USD"} for c in rows]


@router.get("/transactions")
def transactions(limit: int = Query(500, le=5000), db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    rows = db.scalars(select(Transaction).where(Transaction.account_id == acct.id).order_by(Transaction.id.desc()).limit(limit))
    return [{"id": t.id, "type": t.tx_type, "amount": f(t.amount), "balance_after": f(t.balance_after),
             "description": t.description, "time": t.created_at.isoformat()} for t in rows]


@router.get("/audit")
def audit_log(limit: int = Query(300, le=5000), db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    rows = db.scalars(select(AuditLog).where(AuditLog.account_id == acct.id).order_by(AuditLog.id.desc()).limit(limit))
    return [{"id": a.id, "entity": a.entity, "entity_id": a.entity_id, "action": a.action, "payload": a.payload,
             "time": a.created_at.isoformat()} for a in rows]


# ---------------- notifications ----------------
@router.get("/notifications")
def notifications(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(50))
    return [{"id": n.id, "level": n.level, "title": n.title, "body": n.body, "read": n.read,
             "time": n.created_at.isoformat()} for n in rows]


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), user: User = Depends(current_user)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read.is_(False))):
        n.read = True
    db.commit()
    return {"ok": True}

