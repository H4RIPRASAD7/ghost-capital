import asyncio

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..analytics import indicators as ind
from ..config import settings
from ..db import get_db
from ..market.hours import global_status
from ..market.providers import INTERVALS
from ..market.service import market
from ..market.types import UNAVAILABLE
from ..market.universe import DASHBOARD_GROUPS, SECTOR_ETFS, TICKER_BAR
from ..models import ChartLayout, Instrument, User
from ..schemas import ChartLayoutIn, IndicatorsIn, SymbolIn
from ..security import current_user

router = APIRouter(prefix="/api/market", tags=["market"])


def inst_out(i: Instrument) -> dict:
    return {"symbol": i.symbol, "name": i.name, "asset_class": i.asset_class, "exchange": i.exchange,
            "currency": i.currency, "sector": i.sector, "region": i.region, "tradable": i.tradable,
            "market_hours": i.market_hours}


@router.get("/status")
def status():
    return {
        "sessions": global_status(),
        "providers": [{"name": "Yahoo Finance (yfinance)", "status": "DELAYED",
                       "note": "Unofficial, personal/educational use. Delay varies by exchange."}]
        + ([{"name": "Finnhub", "status": "LIVE", "note": "Real-time US equities/ETFs"}]
           if settings.finnhub_api_key else []),
        "simulated": True,
    }


@router.get("/instruments")
def search(q: str = "", limit: int = Query(20, le=100), db: Session = Depends(get_db), _: User = Depends(current_user)):
    stmt = select(Instrument)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Instrument.symbol.ilike(like), Instrument.name.ilike(like)))
    rows = db.scalars(stmt.order_by(Instrument.symbol).limit(limit)).all()
    return [inst_out(i) for i in rows]


@router.post("/instruments/resolve")
async def resolve(body: SymbolIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Look up a symbol outside the seed universe with the data provider and register it."""
    sym = body.symbol.upper().strip()
    inst = db.scalar(select(Instrument).where(Instrument.symbol == sym))
    if inst:
        return inst_out(inst)
    q = await asyncio.to_thread(market.yahoo.quote, sym)
    if q.status == UNAVAILABLE:
        raise HTTPException(404, f"symbol {sym} not found at data provider ({q.error})")
    itype = (q.extra.get("instrument_type") or "").upper()
    tz = q.extra.get("exchange_tz") or ""
    ccy = q.currency or ""
    asset = {"EQUITY": "equity", "ETF": "etf", "CRYPTOCURRENCY": "crypto", "INDEX": "index",
             "CURRENCY": "fx", "FUTURE": "commodity"}.get(itype, "equity")
    if tz == "America/New_York" and ccy == "USD":
        region, hours = "US", "NYSE"
    elif tz == "Europe/London" and ccy in ("GBp", "GBP"):
        region, hours = "UK", "LSE"
    elif tz == "Asia/Kolkata" and ccy == "INR":
        region, hours = "IN", "NSE"
    elif asset == "crypto":
        region, hours = "GLOBAL", "24x7"
    else:
        region, hours = "OTHER", "NONE"
    tradable = (asset in ("equity", "etf") and region in ("US", "UK", "IN")) or (asset == "crypto" and ccy == "USD")
    inst = Instrument(symbol=sym, name=q.name or sym, asset_class=asset, exchange=q.extra.get("exchange") or "",
                      currency=ccy, region=region, market_hours=hours, tradable=tradable)
    db.add(inst)
    db.commit()
    return inst_out(inst)


@router.get("/quotes")
async def quotes(symbols: str, _: User = Depends(current_user)):
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()][:60]
    qs = await market.get_quotes(syms)
    return {s: qs[s].to_dict() for s in syms}


@router.get("/overview")
async def overview(db: Session = Depends(get_db), _: User = Depends(current_user)):
    equities = db.scalars(select(Instrument).where(Instrument.asset_class == "equity", Instrument.region == "US")).all()
    syms = sorted({s for g in DASHBOARD_GROUPS.values() for s in g} | set(SECTOR_ETFS) | {i.symbol for i in equities})
    qs = await market.get_quotes(syms)
    names = {i.symbol: i.name for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(syms)))}

    def row(s):
        d = qs[s].to_dict()
        d["name"] = names.get(s, s)
        return d

    heat = []
    for i in equities:
        q = qs[i.symbol]
        heat.append({"symbol": i.symbol, "name": i.name, "sector": i.sector,
                     "change_pct": float(q.change_pct) if q.change_pct is not None else None, "status": q.status})
    priced = [h for h in heat if h["change_pct"] is not None]
    adv = sum(1 for h in priced if h["change_pct"] > 0)
    dec = sum(1 for h in priced if h["change_pct"] < 0)
    sectors = []
    sector_names = {i.symbol: i.sector for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(SECTOR_ETFS)))}
    for s in SECTOR_ETFS:
        q = qs[s]
        sectors.append({"symbol": s, "sector": sector_names.get(s), "status": q.status,
                        "change_pct": float(q.change_pct) if q.change_pct is not None else None})
    return {
        "groups": {g: [row(s) for s in syms_] for g, syms_ in DASHBOARD_GROUPS.items()},
        "sectors": sectors,
        "heatmap": heat,
        "breadth": {"universe": f"{len(equities)} tracked US large caps", "priced": len(priced),
                    "advancers": adv, "decliners": dec, "unchanged": len(priced) - adv - dec},
    }


@router.get("/ticker")
async def ticker(_: User = Depends(current_user)):
    qs = await market.get_quotes(TICKER_BAR)
    return [qs[s].to_dict() for s in TICKER_BAR]


@router.get("/history")
async def history(symbol: str, interval: str = "1d", _: User = Depends(current_user)):
    if interval not in INTERVALS:
        raise HTTPException(400, f"interval must be one of {list(INTERVALS)}")
    return await market.get_history(symbol.upper(), interval)


@router.post("/indicators")
async def indicators(body: IndicatorsIn, _: User = Depends(current_user)):
    h = await market.get_history(body.symbol.upper(), body.interval)
    if not h["bars"]:
        return {"status": UNAVAILABLE, "series": {}}
    df = ind.bars_to_frame(h["bars"])
    out = {}
    for req in body.indicators:
        try:
            series = ind.compute(req.name, df, req.params)
        except (KeyError, ValueError) as e:
            raise HTTPException(400, f"bad indicator {req.name}: {e}")
        key = req.name + ("" if not req.params else ":" + ",".join(f"{k}={v:g}" for k, v in req.params.items()))
        out[key] = {"pane": ind.REGISTRY[req.name]["pane"], "lines": {
            name: [{"time": int(t), "value": float(v)} for t, v in zip(df["time"], s) if pd.notna(v)]
            for name, s in series.items()}}
    return {"status": h["status"], "source": h["source"], "series": out}


@router.get("/layouts/{symbol}")
def get_layout(symbol: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.scalar(select(ChartLayout).where(ChartLayout.user_id == user.id, ChartLayout.symbol == symbol.upper()))
    return {"config": row.config if row else None}


@router.put("/layouts/{symbol}")
def put_layout(symbol: str, body: ChartLayoutIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if len(str(body.config)) > 50_000:
        raise HTTPException(413, "layout too large")
    row = db.scalar(select(ChartLayout).where(ChartLayout.user_id == user.id, ChartLayout.symbol == symbol.upper()))
    if row is None:
        row = ChartLayout(user_id=user.id, symbol=symbol.upper(), config=body.config)
        db.add(row)
    else:
        row.config = body.config
    db.commit()
    return {"ok": True}
