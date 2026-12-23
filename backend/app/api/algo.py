"""Algorithmic trading API. Everything here reuses the existing account, engine, orders and data."""
from __future__ import annotations

import asyncio

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..algo import runner, strategies as strat
from ..analytics import backtest, risk as riskmod
from ..analytics import indicators as ind
from ..db import get_db
from ..engine import limits as lim
from ..engine import service as eng
from ..market.service import ensure_instrument, market
from ..models import Account, AlgoLog, AlgoRun, AlgoSignal, Algorithm, Order, Position, Strategy as LabStrategy, User
from ..security import current_user
from .common import account_locks, f, marks_for, order_out

router = APIRouter(prefix="/api/algo", tags=["algo"])


class AlgoIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    account_id: int | None = None
    strategy: str
    params: dict = Field(default_factory=dict)
    symbols: list[str] = Field(default_factory=list, max_length=150)  # scanners fill this in themselves
    interval: str = "1h"
    direction: str = "long"
    risk: dict = Field(default_factory=dict)


class StopIn(BaseModel):
    cancel_orders: bool = True
    flatten: bool = False


class ScanIn(BaseModel):
    strategy: str
    params: dict = Field(default_factory=dict)
    symbols: list[str] = Field(min_length=1, max_length=60)
    interval: str = "1d"
    direction: str = "both"


class LabIn(BaseModel):
    symbol: str
    strategy: str
    params: dict = Field(default_factory=dict)
    direction: str = "long"
    interval: str = "1d"
    start: date
    end: date
    initial_capital: float = Field(100000, gt=0, le=1e9)
    risk_per_trade_pct: float = Field(1.0, gt=0, le=100)
    sizing_mode: str = "risk_pct"  # risk_pct | pct_equity
    stop_type: str = "atr"
    stop_value: float = Field(2.0, ge=0, le=50)
    target_type: str = "r"
    target_value: float = Field(2.0, ge=0, le=50)
    benchmark: str = "SPY"


# ---------------- helpers ----------------
def _own(db: Session, user: User, aid: int) -> Algorithm:
    a = db.get(Algorithm, aid)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "algorithm not found")
    return a


def _account_for(db: Session, user: User, account_id: int | None) -> Account:
    q = select(Account).where(Account.user_id == user.id)
    acct = db.scalar(q.where(Account.id == account_id)) if account_id else db.scalar(q.order_by(Account.id))
    if not acct:
        raise HTTPException(403, "that paper account does not belong to you")
    return acct


def _algo_out(db: Session, a: Algorithm, marks: dict | None = None) -> dict:
    bk = runner.algo_book(db, a.id)
    unreal, open_n = Decimal(0), 0
    for iid, b in bk["positions"].items():
        if b["qty"] != 0:
            open_n += 1
            if marks and iid in marks:
                unreal += (marks[iid] - b["cpu"]) * b["qty"]
    realized = sum((b["realized"] for b in bk["positions"].values()), Decimal(0))
    used = sum((abs(b["qty"]) * b["cpu"] for b in bk["positions"].values()), Decimal(0))
    budget = None
    if marks is not None and (a.risk or {}).get("budget_pct"):
        acct = db.get(Account, a.account_id)
        budget = eng.account_state(db, acct, marks)[0].equity * Decimal(str(a.risk["budget_pct"])) / 100
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    sig24 = db.scalar(select(func.count(AlgoSignal.id)).where(AlgoSignal.algo_id == a.id, AlgoSignal.created_at >= since))
    return {"id": a.id, "name": a.name, "account_id": a.account_id, "strategy": a.strategy,
            "strategy_name": strat.STRATEGIES[a.strategy].name if a.strategy in strat.STRATEGIES else a.strategy,
            "params": a.params, "symbols": a.symbols, "interval": a.interval, "direction": a.direction, "risk": a.risk,
            "status": a.status, "status_reason": a.status_reason,
            "last_tick_at": a.last_tick_at.isoformat() if a.last_tick_at else None,
            "realized_pnl": f(realized), "unrealized_pnl": f(unreal) if marks is not None else None,
            "open_positions": open_n, "closed_trades": len(bk["closed"]), "signals_24h": sig24,
            "invested_usd": f(used), "budget_usd": f(budget) if budget is not None else None,
            "created_at": a.created_at.isoformat()}


# ---------------- catalogue ----------------
@router.get("/strategies")
def strategies(db: Session = Depends(get_db), user: User = Depends(current_user)):
    labs = [{"id": s.id, "name": s.name} for s in db.scalars(select(LabStrategy).where(LabStrategy.user_id == user.id))]
    return {"strategies": [s.info() for s in strat.STRATEGIES.values()], "lab_strategies": labs,
            "intervals": runner.LIVE_INTERVALS, "risk_defaults": runner.DEFAULT_RISK}


@router.get("/accounts")
def accounts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [{"id": a.id, "name": a.name, "currency": a.base_currency, "margin_enabled": a.margin_enabled,
             "cash": f(a.cash)} for a in db.scalars(select(Account).where(Account.user_id == user.id))]


# ---------------- algorithms ----------------
@router.get("/algos")
async def list_algos(db: Session = Depends(get_db), user: User = Depends(current_user)):
    algos = list(db.scalars(select(Algorithm).where(Algorithm.user_id == user.id).order_by(Algorithm.id)))
    marks = {}
    for acct_id in {a.account_id for a in algos}:
        m, _, _ = await marks_for(db, db.get(Account, acct_id))
        marks.update(m)
    return [_algo_out(db, a, marks) for a in algos]


@router.post("/algos")
def create_algo(body: AlgoIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    acct = _account_for(db, user, body.account_id)
    try:
        cfg = runner.normalise_config(db, user.id, body.model_dump())
    except runner.AlgoError as e:
        raise HTTPException(400, str(e))
    a = Algorithm(user_id=user.id, account_id=acct.id, name=body.name.strip(), status="STOPPED", **cfg)
    db.add(a)
    db.flush()
    runner.write_log(db, a, user.id, "info", "CREATED", f"created {a.name} ({cfg['strategy']}) on {', '.join(cfg['symbols'])}")
    db.commit()
    return _algo_out(db, a)


@router.put("/algos/{aid}")
def update_algo(aid: int, body: AlgoIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _own(db, user, aid)
    if a.status == "RUNNING":
        raise HTTPException(409, "pause or stop the algorithm before changing it")
    acct = _account_for(db, user, body.account_id or a.account_id)
    try:
        cfg = runner.normalise_config(db, user.id, body.model_dump())
    except runner.AlgoError as e:
        raise HTTPException(400, str(e))
    for k, v in cfg.items():
        setattr(a, k, v)
    a.name, a.account_id = body.name.strip(), acct.id
    runner.write_log(db, a, user.id, "info", "UPDATED", "configuration changed", data=cfg)
    db.commit()
    return _algo_out(db, a)


@router.delete("/algos/{aid}")
def delete_algo(aid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _own(db, user, aid)
    if a.status != "STOPPED":
        raise HTTPException(409, "stop the algorithm first")
    if db.scalar(select(Order.id).where(Order.algo_id == a.id).limit(1)):
        raise HTTPException(409, "this algorithm has order history, so it is kept for your records (it stays stopped)")
    for model in (AlgoSignal, AlgoRun):
        for r in db.scalars(select(model).where(model.algo_id == a.id)):
            db.delete(r)
    runner.write_log(db, None, user.id, "info", "DELETED", f"deleted algorithm {a.name}")
    db.delete(a)
    db.commit()
    return {"ok": True}


async def _control(db, user, aid, action: str, body: StopIn | None = None):
    a = _own(db, user, aid)
    async with account_locks[a.account_id]:
        if action == "start":
            if a.status == "RUNNING":
                raise HTTPException(409, "already running")
            try:  # re-validate: instruments or Strategy Lab rules may have changed
                runner.normalise_config(db, user.id, {"strategy": a.strategy, "params": a.params, "symbols": a.symbols,
                                                      "interval": a.interval, "direction": a.direction, "risk": a.risk})
            except runner.AlgoError as e:
                raise HTTPException(400, str(e))
            runner.set_status(db, a, "RUNNING", "started by you")
            a.last_tick_at = None
        elif action == "pause":
            if a.status != "RUNNING":
                raise HTTPException(409, "only a running algorithm can be paused")
            runner.set_status(db, a, "PAUSED", "paused by you (working orders kept)")
        elif action == "resume":
            if a.status != "PAUSED":
                raise HTTPException(409, "only a paused algorithm can be resumed")
            runner.set_status(db, a, "RUNNING", "resumed by you")
            a.last_tick_at = None
        elif action == "stop":
            runner.set_status(db, a, "STOPPED", "stopped by you")
            if body and body.cancel_orders:
                n = runner.cancel_algo_orders(db, a, "algorithm stopped")
                runner.write_log(db, a, user.id, "info", "CANCELLED", f"cancelled {n} working order(s)")
        db.commit()
        if action == "stop" and body and body.flatten:
            await runner.flatten_algo(db, a, "stop and flatten")
    return _algo_out(db, a)


@router.post("/algos/{aid}/start")
async def start(aid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return await _control(db, user, aid, "start")


@router.post("/algos/{aid}/pause")
async def pause(aid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return await _control(db, user, aid, "pause")


@router.post("/algos/{aid}/resume")
async def resume(aid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return await _control(db, user, aid, "resume")


@router.post("/algos/{aid}/stop")
async def stop(aid: int, body: StopIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return await _control(db, user, aid, "stop", body)


@router.post("/algos/{aid}/run-now")
async def run_now(aid: int, wait: bool = False, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Evaluate a running algorithm immediately instead of waiting for its next poll."""
    a = _own(db, user, aid)
    if a.status != "RUNNING":
        raise HTTPException(409, "start the algorithm first")
    a.last_tick_at = None
    db.commit()
    if a.strategy == "scanner" and not wait:
        # A scan fetches ~100 price histories (30-60 s): run it in the background so the request doesn't time out.
        asyncio.create_task(runner.run_due_algos(force=False))
        return {**_algo_out(db, a), "note": "scan started: results appear in its activity within a minute"}
    await runner.run_due_algos(force=False)
    db.refresh(a)
    return _algo_out(db, a)


@router.post("/kill")
async def kill_switch(body: StopIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Emergency stop: every algorithm stops, every algo working order is cancelled, optionally flatten."""
    algos = list(db.scalars(select(Algorithm).where(Algorithm.user_id == user.id)))
    cancelled, flattened = 0, []
    for a in algos:
        async with account_locks[a.account_id]:
            if a.status != "STOPPED":
                runner.set_status(db, a, "STOPPED", "EMERGENCY KILL SWITCH")
            cancelled += runner.cancel_algo_orders(db, a, "emergency kill switch")
            db.commit()
            if body.flatten:
                flattened += await runner.flatten_algo(db, a, "emergency kill switch")
    runner.write_log(db, None, user.id, "error", "KILL_SWITCH",
                     f"kill switch: {len(algos)} algorithm(s) stopped, {cancelled} order(s) cancelled"
                     + (f", {len(flattened)} position(s) closed" if body.flatten else ""))
    db.commit()
    return {"stopped": len(algos), "cancelled_orders": cancelled, "flattened": flattened}


# ---------------- monitoring ----------------
@router.get("/signals")
def signals(algo_id: int | None = None, limit: int = Query(200, le=2000), db: Session = Depends(get_db),
            user: User = Depends(current_user)):
    ids = [a.id for a in db.scalars(select(Algorithm).where(Algorithm.user_id == user.id))]
    if algo_id:
        ids = [i for i in ids if i == algo_id]
    names = {a.id: a.name for a in db.scalars(select(Algorithm).where(Algorithm.id.in_(ids)))}
    rows = db.scalars(select(AlgoSignal).where(AlgoSignal.algo_id.in_(ids)).order_by(AlgoSignal.id.desc()).limit(limit))
    return [{"id": s.id, "algo_id": s.algo_id, "algo": names.get(s.algo_id), "symbol": s.symbol, "action": s.action,
             "bar_time": s.bar_time, "price": f(s.price), "status": s.status, "reason": s.reason, "order_id": s.order_id,
             "details": s.details, "time": s.created_at.isoformat()} for s in rows]


@router.get("/logs")
def logs(algo_id: int | None = None, level: str | None = None, limit: int = Query(300, le=5000),
         db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(AlgoLog).where(AlgoLog.user_id == user.id)
    if algo_id:
        q = q.where(AlgoLog.algo_id == algo_id)
    if level:
        q = q.where(AlgoLog.level == level)
    names = {a.id: a.name for a in db.scalars(select(Algorithm).where(Algorithm.user_id == user.id))}
    return [{"id": l.id, "algo_id": l.algo_id, "algo": names.get(l.algo_id), "level": l.level, "event": l.event,
             "symbol": l.symbol, "message": l.message, "data": l.data, "time": l.created_at.isoformat()}
            for l in db.scalars(q.order_by(AlgoLog.id.desc()).limit(limit))]


@router.get("/runs")
def runs(algo_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = _own(db, user, algo_id)
    return [{"id": r.id, "started_at": r.started_at.isoformat(), "ended_at": r.ended_at.isoformat() if r.ended_at else None,
             "end_reason": r.end_reason} for r in db.scalars(select(AlgoRun).where(AlgoRun.algo_id == a.id).order_by(AlgoRun.id.desc()))]


@router.get("/orders")
def algo_orders(algo_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ids = [a.id for a in db.scalars(select(Algorithm).where(Algorithm.user_id == user.id))]
    q = select(Order).where(Order.algo_id.in_(ids))
    if algo_id:
        q = q.where(Order.algo_id == algo_id)
    return [order_out(o) for o in db.scalars(q.order_by(Order.id.desc()).limit(500))]


@router.get("/positions")
async def algo_positions(db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = []
    for a in db.scalars(select(Algorithm).where(Algorithm.user_id == user.id)):
        acct = db.get(Account, a.account_id)
        bk = runner.algo_book(db, a.id)["positions"]
        if not any(b["qty"] != 0 for b in bk.values()):
            continue
        marks, quotes, insts = await marks_for(db, acct, [b["symbol"] for b in bk.values()])
        for iid, b in bk.items():
            if b["qty"] == 0:
                continue
            m = marks.get(iid)
            pos = db.scalar(select(Position).where(Position.account_id == acct.id, Position.instrument_id == iid))
            q = quotes.get(b["symbol"])
            legs = [order_out(o) for o in db.scalars(select(Order).where(Order.algo_id == a.id, Order.instrument_id == iid,
                                                                       Order.status.in_(eng.WORKING)))]
            out.append({"algo_id": a.id, "algo": a.name, "symbol": b["symbol"], "currency": b["currency"],
                        "quantity": f(b["qty"]), "direction": "LONG" if b["qty"] > 0 else "SHORT",
                        "cost_usd_per_unit": f(b["cpu"]), "mark": f(q.last) if q else None, "mark_usd": f(m),
                        "market_value_usd": f(b["qty"] * m) if m is not None else None,
                        "unrealized_usd": f((m - b["cpu"]) * b["qty"]) if m is not None else None,
                        "account_position_qty": f(pos.quantity) if pos else 0.0,
                        "opened_at": eng._aware(b["opened"]).isoformat() if b["opened"] else None,
                        "protective_orders": legs})
    return out


@router.get("/performance")
async def performance(algo_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    algos = list(db.scalars(select(Algorithm).where(Algorithm.user_id == user.id)))
    if algo_id:
        algos = [a for a in algos if a.id == algo_id]
    rows, all_lots = [], []
    for a in algos:
        acct = db.get(Account, a.account_id)
        bk = runner.algo_book(db, a.id)
        marks, _, _ = await marks_for(db, acct, [b["symbol"] for b in bk["positions"].values()])
        unreal = sum(((marks[i] - b["cpu"]) * b["qty"] for i, b in bk["positions"].items() if b["qty"] != 0 and i in marks), Decimal(0))
        realized = sum((b["realized"] for b in bk["positions"].values()), Decimal(0))
        costs = sum((b["costs"] for b in bk["positions"].values()), Decimal(0))
        lots = sorted(bk["closed"], key=lambda l: l["exit_time"])
        curve, cum = [], 0.0
        for l in lots:
            cum += l["pnl"]
            curve.append({"time": int(datetime.fromisoformat(l["exit_time"]).timestamp()), "value": cum})
        by_sym: dict[str, float] = {}
        for l in lots:
            by_sym[l["symbol"]] = by_sym.get(l["symbol"], 0.0) + l["pnl"]
        rows.append({"algo_id": a.id, "algo": a.name, "strategy": a.strategy, "status": a.status,
                     "realized_pnl": f(realized), "unrealized_pnl": f(unreal), "total_pnl": f(realized + unreal),
                     "costs_paid": f(costs), "stats": riskmod.trade_stats([l["pnl"] for l in lots]),
                     "curve": curve, "by_symbol": by_sym, "closed_trades": lots[-200:][::-1]})
        all_lots += [l | {"algo": a.name} for l in lots]
    return {"algos": rows, "combined": riskmod.trade_stats([l["pnl"] for l in sorted(all_lots, key=lambda l: l["exit_time"])]),
            "note": "P&L in USD from each algorithm's own fills (net of commission, taxes and FX fees). "
                    "Realised includes costs of still-open positions."}


@router.get("/risk")
async def algo_risk(db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = []
    for acct in db.scalars(select(Account).where(Account.user_id == user.id)):
        marks, _, _ = await marks_for(db, acct)
        state, _ = eng.account_state(db, acct, marks)
        rl = lim.get_limits(db, acct)
        per_algo = []
        for a in db.scalars(select(Algorithm).where(Algorithm.account_id == acct.id)):
            bk = runner.algo_book(db, a.id)["positions"]
            expo = sum((abs(b["qty"] * marks.get(i, b["cpu"])) for i, b in bk.items() if b["qty"] != 0), Decimal(0))
            today = runner.algo_today_pnl(db, a.id, marks)
            per_algo.append({"algo_id": a.id, "algo": a.name, "status": a.status, "risk": a.risk,
                             "exposure_usd": f(expo), "exposure_pct": f(expo / state.equity * 100) if state.equity > 0 else None,
                             "today_pnl": f(today),
                             "daily_loss_limit_usd": f(state.equity * Decimal(str(a.risk["max_daily_loss_pct"])) / 100)})
        algo_net = runner.all_algo_net(db, acct.id)
        algo_expo = sum((abs(q * marks.get(i, Decimal(0))) for i, q in algo_net.items()), Decimal(0))
        out.append({"account_id": acct.id, "equity": f(state.equity), "gross_exposure": f(state.gross_exposure),
                    "algo_exposure": f(algo_expo), "manual_exposure": f(state.gross_exposure - algo_expo),
                    "limits": {k: f(getattr(rl, k)) for k in lim.DEFAULTS}, "breaches": lim.check(db, acct, marks),
                    "algos": per_algo})
    return out


# ---------------- scanner ----------------
@router.post("/scan")
async def scan(body: ScanIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.strategy not in strat.STRATEGIES or body.strategy == "custom":
        raise HTTPException(400, "choose one of the built-in strategies to scan with")
    if body.interval not in runner.LIVE_INTERVALS:
        raise HTTPException(400, f"interval must be one of {runner.LIVE_INTERVALS}")
    try:
        strat.STRATEGIES[body.strategy].validate(body.params)
    except ValueError as e:
        raise HTTPException(400, str(e))
    now = datetime.now(timezone.utc)
    rows = []
    for sym in [s.upper() for s in body.symbols]:
        inst = ensure_instrument(db, sym)
        h = await market.get_history(sym, body.interval, max_age=120)
        df = runner.closed_frame(h["bars"], body.interval, now)
        if len(df) < runner.MIN_BARS:
            rows.append({"symbol": sym, "name": inst.name, "status": "NO_DATA", "bars": len(df), "currency": inst.currency})
            continue
        sig = strat.apply_direction(strat.compute(body.strategy, df, body.params), body.direction)
        last = strat.snapshot(sig)
        state = ("LONG ENTRY" if last["long_entry"] else "SHORT ENTRY" if last["short_entry"]
                 else "LONG EXIT" if last["long_exit"] else "SHORT EXIT" if last["short_exit"] else "—")
        recent = [int(df["time"].iloc[i]) for i in range(max(0, len(df) - 10), len(df))
                  if sig["long_entry"].iloc[i] or sig["short_entry"].iloc[i]]
        c = df["close"]
        rows.append({"symbol": sym, "name": inst.name, "currency": inst.currency, "tradable": inst.tradable,
                     "status": "OK", "signal": state, "bar_time": int(df["time"].iloc[-1]), "close": float(c.iloc[-1]),
                     "change_pct": float((c.iloc[-1] / c.iloc[-2] - 1) * 100),
                     "rsi": _last(ind.rsi(c, 14)), "rvol": _last(ind.rel_volume(df, 20)), "atr": _last(sig["atr"]),
                     "entries_last_10_bars": len(recent), "indicators": last, "source": h["source"]})
    return {"interval": body.interval, "strategy": body.strategy, "as_of": now.isoformat(), "rows": rows,
            "note": "Signals use the last CLOSED bar. Prices are delayed for most markets."}


def _last(s):
    v = s.iloc[-1]
    return None if v != v else float(v)


# ---------------- backtesting laboratory (historical, separate from live paper trading) ----------------
WARMUP_DAYS = {"15m": 20, "30m": 30, "1h": 60, "4h": 120, "1d": 400}


@router.post("/backtest")
async def lab_backtest(body: LabIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.strategy not in strat.STRATEGIES:
        raise HTTPException(400, "unknown strategy")
    if body.end <= body.start:
        raise HTTPException(400, "end date must be after start date")
    if body.interval not in runner.LIVE_INTERVALS:
        raise HTTPException(400, f"interval must be one of {runner.LIVE_INTERVALS}")
    sym = body.symbol.upper()
    inst = ensure_instrument(db, sym)
    warm_start = body.start - timedelta(days=WARMUP_DAYS[body.interval])
    h = await market.get_history_range(sym, body.interval, warm_start.isoformat(), (body.end + timedelta(days=1)).isoformat())
    if not h["bars"]:
        raise HTTPException(503, f"no {body.interval} history for {sym} in that range from the data provider"
                                 + (" (Yahoo keeps only ~60 days of 15m/30m bars and ~2 years of 1h bars)"
                                    if body.interval != "1d" else ""))
    df = ind.bars_to_frame(h["bars"])
    start_ts = datetime.combine(body.start, datetime.min.time(), tzinfo=timezone.utc).timestamp()
    start_index = int((df["time"] < start_ts).sum())
    if len(df) - start_index < 20:
        raise HTTPException(400, "fewer than 20 bars inside the chosen range")
    rules = None
    if body.strategy == "custom":
        lab = db.get(LabStrategy, int(body.params.get("lab_strategy_id", 0)))
        if not lab or lab.user_id != user.id:
            raise HTTPException(400, "choose one of your saved Strategy Lab strategies")
        rules = lab.rules
    try:
        sig = strat.apply_direction(strat.compute(body.strategy, df, body.params, rules), body.direction)
    except ValueError as e:
        raise HTTPException(400, str(e))
    acct = db.scalar(select(Account).where(Account.user_id == user.id).order_by(Account.id))
    capital = backtest.local_capital(body.initial_capital, inst.currency)  # USD in, instrument currency out
    cfg = {"initial_capital": capital, "interval": body.interval,
           "sizing": {"mode": body.sizing_mode, "value": body.risk_per_trade_pct if body.sizing_mode == "risk_pct" else 100},
           "stop": {"type": body.stop_type, "value": body.stop_value} if body.stop_value else None,
           "target": {"type": body.target_type, "value": body.target_value} if body.target_value else None,
           "fx_fee_rate": float(eng.fx_fee_rate(acct)) if acct else 0.0}
    res = backtest.simulate(df, sig["long_entry"], sig["long_exit"], sig["short_entry"], sig["short_exit"], cfg,
                            inst.asset_class, eng.cost_model(acct) if acct else None, atr=sig["atr"],
                            market=inst.market_hours, currency=inst.currency, start_index=start_index)
    bench = None
    if body.benchmark and body.benchmark.upper() != sym:
        bh = await market.get_history_range(body.benchmark.upper(), "1d", body.start.isoformat(),
                                            (body.end + timedelta(days=1)).isoformat())
        if bh["bars"]:
            b0 = bh["bars"][0]["close"]
            bench = {"symbol": body.benchmark.upper(),
                     "curve": [{"time": b["time"], "value": capital * b["close"] / b0} for b in bh["bars"]],
                     "return_pct": (bh["bars"][-1]["close"] / b0 - 1) * 100}
    res["benchmark"] = bench
    res["data"] = {"symbol": sym, "interval": body.interval, "source": h["source"], "currency": inst.currency,
                   "from": int(df["time"].iloc[start_index]), "to": int(df["time"].iloc[-1]),
                   "bars": len(df) - start_index, "warmup_bars": start_index}
    res["mode"] = "HISTORICAL BACKTEST: no orders were placed and your paper account was not touched."
    return res
