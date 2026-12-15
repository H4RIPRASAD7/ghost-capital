"""Phase 4: risk analytics, risk limits, strategy lab, trading journal."""
import asyncio
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics import backtest, risk
from ..analytics.indicators import bars_to_frame
from ..db import get_db
from ..engine import limits as lim
from ..engine import service as eng
from ..market.service import ensure_instrument, market
from ..models import (Account, BacktestResult, ClosedPosition, JournalEntry, PortfolioSnapshot, Strategy, User)
from ..security import current_account, current_user
from .common import f, marks_for

router = APIRouter(prefix="/api", tags=["analytics"])
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"


# ---------------- risk ----------------
@router.get("/risk/summary")
async def risk_summary(rf: float = 0.0, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    marks, quotes, insts = await marks_for(db, acct)
    snaps = db.scalars(select(PortfolioSnapshot).where(PortfolioSnapshot.account_id == acct.id)
                       .order_by(PortfolioSnapshot.ts)).all()
    eq = risk.daily_equity([(pd.Timestamp(eng._aware(s.ts)), float(s.equity)) for s in snaps])
    state, _ = eng.account_state(db, acct, marks)
    rets = eq.pct_change().dropna()
    closed = db.scalars(select(ClosedPosition).where(ClosedPosition.account_id == acct.id)
                        .order_by(ClosedPosition.exit_time)).all()
    trades = risk.trade_stats([float(c.net_pnl) for c in closed])

    # Exposure and VaR on current holdings
    values, exposure = {}, []
    equity = float(state.equity)
    for p in eng.positions(db, acct.id):
        m = marks.get(p.instrument_id)
        mv = float(p.quantity * (m if m is not None else eng.base_cost_per_unit(p)))
        values[p.instrument.symbol] = mv
        exposure.append({"symbol": p.instrument.symbol, "market_value": mv, "direction": "LONG" if mv > 0 else "SHORT",
                         "pct_of_equity": mv / equity * 100 if equity else None, "priced": m is not None})
    var = {}
    if values:
        hist = await asyncio.gather(*(market.get_history(s, "1d") for s in values))
        cols = {}
        for s, h in zip(values, hist):
            if h["bars"]:
                df = bars_to_frame(h["bars"])
                cols[s] = df["close"].iloc[-253:].pct_change()
        if cols:
            r = pd.DataFrame(cols)
            r.index = r.index.normalize()
            r = r.groupby(level=0).last()
            pnl = risk.portfolio_pnl_series(values, r)
            var = {"var95": risk.value_at_risk(pnl, 0.95), "var99": risk.value_at_risk(pnl, 0.99),
                   "portfolio_vol_pct": (float(pnl.std(ddof=1) * (252 ** 0.5)) / equity * 100) if len(pnl) > 1 and equity else None,
                   "missing_history": [s for s in values if s not in cols],
                   "method": "Today's holdings replayed over the last year of daily returns (assets with full overlap)."}

    warnings = lim.check(db, acct, marks)
    rl = lim.get_limits(db, acct)
    return {
        "performance": {
            "days": int(len(eq)), "sharpe": risk.sharpe(rets, rf), "sortino": risk.sortino(rets, rf),
            "volatility_pct": risk.volatility(rets), "max_drawdown_pct": risk.max_drawdown(eq),
            "current_drawdown_pct": float(risk.drawdown(eq).iloc[-1] * 100) if len(eq) else None,
            "rf_annual": rf,
            "note": "Needs at least a few days of equity snapshots; snapshots are taken every 5 minutes while the backend runs.",
        },
        "equity": [{"time": int(t.timestamp()), "value": float(v)} for t, v in eq.items()],
        "drawdown": [{"time": int(t.timestamp()), "value": float(v * 100)} for t, v in risk.drawdown(eq).items()] if len(eq) else [],
        "trades": trades, "exposure": exposure, "var": var, "warnings": warnings,
        "limits": {k: f(getattr(rl, k)) for k in lim.DEFAULTS},
    }


class LimitsIn(BaseModel):
    max_position_pct: Decimal | None = Field(default=None, gt=0, le=10)
    max_daily_loss_pct: Decimal | None = Field(default=None, gt=0, le=1)
    max_gross_exposure_pct: Decimal | None = Field(default=None, gt=0, le=10)
    max_open_positions: int | None = Field(default=None, gt=0, le=500)
    max_drawdown_pct: Decimal | None = Field(default=None, gt=0, le=1)


@router.put("/risk/limits")
def set_limits(body: LimitsIn, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    rl = lim.get_limits(db, acct)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(rl, k, v)
    eng.audit(db, acct.id, "risk_limits", rl.id, "UPDATED", body.model_dump(exclude_none=True))
    db.commit()
    return {"ok": True}


# ---------------- strategy lab ----------------
class StrategyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    rules: dict


class BacktestIn(BaseModel):
    rules: dict
    strategy_id: int | None = None


def _own_strategy(db, user, sid) -> Strategy:
    s = db.get(Strategy, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "strategy not found")
    return s


@router.get("/strategies")
def list_strategies(db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = []
    for s in db.scalars(select(Strategy).where(Strategy.user_id == user.id).order_by(Strategy.id)):
        last = db.scalar(select(BacktestResult).where(BacktestResult.strategy_id == s.id).order_by(BacktestResult.id.desc()).limit(1))
        out.append({"id": s.id, "name": s.name, "rules": s.rules, "last_stats": last.stats if last else None,
                    "last_run": last.created_at.isoformat() if last else None})
    return out


@router.post("/strategies")
def create_strategy(body: StrategyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = Strategy(user_id=user.id, name=body.name.strip(), rules=body.rules)
    db.add(s)
    db.commit()
    return {"id": s.id, "name": s.name, "rules": s.rules}


@router.put("/strategies/{sid}")
def update_strategy(sid: int, body: StrategyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = _own_strategy(db, user, sid)
    s.name, s.rules = body.name.strip(), body.rules
    db.commit()
    return {"id": s.id, "name": s.name, "rules": s.rules}


@router.delete("/strategies/{sid}")
def delete_strategy(sid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = _own_strategy(db, user, sid)
    for r in db.scalars(select(BacktestResult).where(BacktestResult.strategy_id == s.id)):
        db.delete(r)
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.post("/backtest")
async def run_backtest(body: BacktestIn, db: Session = Depends(get_db), user: User = Depends(current_user),
                       acct: Account = Depends(current_account)):
    rules = body.rules
    sym = str(rules.get("symbol", "")).upper()
    interval = rules.get("interval", "1d")
    if not sym:
        raise HTTPException(400, "choose a symbol")
    inst = ensure_instrument(db, sym)
    h = await market.get_history(sym, interval)
    if not h["bars"]:
        raise HTTPException(503, f"no price history for {sym} at {interval} from the data provider")
    try:
        res = await asyncio.to_thread(backtest.run, h["bars"], rules, inst.asset_class, eng.cost_model(acct),
                                      inst.market_hours, inst.currency)
    except backtest.RuleError as e:
        raise HTTPException(400, str(e))
    res["data"] = {"symbol": sym, "interval": interval, "source": h["source"], "bars": len(h["bars"]), "currency": inst.currency,
                   "from": h["bars"][0]["time"], "to": h["bars"][-1]["time"]}
    if body.strategy_id:
        s = _own_strategy(db, user, body.strategy_id)
        db.add(BacktestResult(strategy_id=s.id, params=rules, stats=res["stats"], equity_curve=res["equity_curve"][-2000:]))
        db.commit()
    return res


# ---------------- journal ----------------
class JournalIn(BaseModel):
    rationale: str = Field(default="", max_length=5000)
    entry_conditions: str = Field(default="", max_length=5000)
    exit_reasoning: str = Field(default="", max_length=5000)
    mistakes: str = Field(default="", max_length=5000)
    lessons: str = Field(default="", max_length=5000)
    setup: str | None = Field(default=None, max_length=80)
    rating: int | None = Field(default=None, ge=1, le=5)
    tags: list[str] | None = Field(default=None, max_length=20)


def _entry_out(c: ClosedPosition, j: JournalEntry | None) -> dict:
    return {
        "closed_position_id": c.id, "symbol": c.instrument.symbol, "direction": c.direction, "quantity": f(c.quantity),
        "entry_price": f(c.entry_price), "exit_price": f(c.exit_price), "entry_time": c.entry_time.isoformat(),
        "exit_time": c.exit_time.isoformat(), "gross_pnl": f(c.gross_pnl), "net_pnl": f(c.net_pnl),
        "commissions": f(c.commissions), "strategy": c.strategy_tag,
        "return_pct": f((c.exit_price / c.entry_price - 1) * 100 * (1 if c.direction == "LONG" else -1)),
        "journal": None if j is None else {
            "id": j.id, "rationale": j.rationale, "entry_conditions": j.entry_conditions, "exit_reasoning": j.exit_reasoning,
            "mistakes": j.mistakes, "lessons": j.lessons, "setup": j.setup, "rating": j.rating, "tags": j.tags or [],
            "screenshots": j.screenshots or []},
    }


@router.get("/journal")
def journal(db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    closed = db.scalars(select(ClosedPosition).where(ClosedPosition.account_id == acct.id)
                        .order_by(ClosedPosition.exit_time.desc())).all()
    js = {j.closed_position_id: j for j in db.scalars(select(JournalEntry).where(JournalEntry.account_id == acct.id))}
    return [_entry_out(c, js.get(c.id)) for c in closed]


def _get_or_create_entry(db, acct, cid) -> JournalEntry:
    c = db.get(ClosedPosition, cid)
    if not c or c.account_id != acct.id:
        raise HTTPException(404, "trade not found")
    j = db.scalar(select(JournalEntry).where(JournalEntry.account_id == acct.id, JournalEntry.closed_position_id == cid))
    if j is None:
        j = JournalEntry(account_id=acct.id, closed_position_id=cid, screenshots=[])
        db.add(j)
    return j


@router.put("/journal/{cid}")
def save_journal(cid: int, body: JournalIn, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    j = _get_or_create_entry(db, acct, cid)
    for k, v in body.model_dump().items():
        setattr(j, k, v)
    db.commit()
    return {"ok": True}


ALLOWED = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}
MAX_UPLOAD = 5 * 1024 * 1024


@router.post("/journal/{cid}/screenshots")
async def upload_screenshot(cid: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                            acct: Account = Depends(current_account)):
    if file.content_type not in ALLOWED:
        raise HTTPException(415, "only PNG, JPEG, WebP or GIF images")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "image larger than 5 MB")
    sigs = (b"\x89PNG", b"\xff\xd8\xff", b"RIFF", b"GIF8")
    if not data.startswith(sigs):
        raise HTTPException(415, "file content is not a supported image")
    j = _get_or_create_entry(db, acct, cid)
    UPLOAD_DIR.mkdir(exist_ok=True)
    name = f"{acct.id}_{uuid.uuid4().hex}{ALLOWED[file.content_type]}"
    (UPLOAD_DIR / name).write_bytes(data)
    j.screenshots = [*(j.screenshots or []), name]
    db.commit()
    return {"screenshots": j.screenshots}


@router.get("/journal/screenshots/{name}")
def get_screenshot(name: str, acct: Account = Depends(current_account)):
    if "/" in name or "\\" in name or not name.startswith(f"{acct.id}_"):
        raise HTTPException(404, "not found")
    path = UPLOAD_DIR / name
    if not path.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(path)


@router.delete("/journal/{cid}/screenshots/{name}")
def delete_screenshot(cid: int, name: str, db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    j = _get_or_create_entry(db, acct, cid)
    if name in (j.screenshots or []):
        j.screenshots = [s for s in j.screenshots if s != name]
        p = UPLOAD_DIR / name
        if p.is_file() and name.startswith(f"{acct.id}_"):
            p.unlink()
        db.commit()
    return {"screenshots": j.screenshots}


@router.get("/journal/report")
def journal_report(period: str = "week", db: Session = Depends(get_db), acct: Account = Depends(current_account)):
    if period not in ("week", "month"):
        raise HTTPException(400, "period must be week or month")
    closed = db.scalars(select(ClosedPosition).where(ClosedPosition.account_id == acct.id)
                        .order_by(ClosedPosition.exit_time)).all()
    groups: dict[str, list] = defaultdict(list)
    for c in closed:
        t = eng._aware(c.exit_time)
        key = f"{t.isocalendar().year}-W{t.isocalendar().week:02d}" if period == "week" else t.strftime("%Y-%m")
        groups[key].append(c)
    out = []
    for key, cs in sorted(groups.items(), reverse=True):
        stats = risk.trade_stats([float(c.net_pnl) for c in cs])
        by_sym: dict[str, float] = defaultdict(float)
        by_strat: dict[str, float] = defaultdict(float)
        for c in cs:
            by_sym[c.instrument.symbol] += float(c.net_pnl)
            by_strat[c.strategy_tag or "untagged"] += float(c.net_pnl)
        best = max(by_sym.items(), key=lambda x: x[1]) if by_sym else None
        worst = min(by_sym.items(), key=lambda x: x[1]) if by_sym else None
        out.append({"period": key, **stats, "commissions": sum(float(c.commissions) for c in cs),
                    "best_symbol": best, "worst_symbol": worst, "by_strategy": dict(by_strat)})
    return {"period": period, "rows": out, "generated_at": datetime.now(timezone.utc).isoformat()}
