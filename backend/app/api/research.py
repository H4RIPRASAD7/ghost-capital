"""Phase 3: fundamentals, screener, news, macro and earnings."""
import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal, get_db
from ..market.service import TTLCache, market
from ..models import Instrument, SavedScreen, ScreenerRow, User
from ..research import fundamentals, macro, news, screener
from ..security import current_user

router = APIRouter(prefix="/api/research", tags=["research"])
log = logging.getLogger(__name__)
cache = TTLCache()
_sem = asyncio.Semaphore(4)
_refresh = {"running": False, "done": 0, "total": 0, "started_at": None, "finished_at": None, "errors": 0}


async def _cached(key: str, ttl: int, fn, *args):
    hit = cache.get(key, ttl)
    if hit is not None:
        return hit
    async with _sem:
        val = await asyncio.to_thread(fn, *args)
    cache.set(key, val)
    return val


# ---------------- fundamentals ----------------
@router.get("/fundamentals/{symbol}")
async def get_fundamentals(symbol: str, _: User = Depends(current_user)):
    try:
        return await _cached(f"fund:{symbol.upper()}", 6 * 3600, fundamentals.fetch, symbol.upper())
    except Exception as e:
        raise HTTPException(503, f"fundamentals unavailable for {symbol.upper()}: {e}")


# ---------------- screener ----------------
class Filter(BaseModel):
    field: str
    op: str = ">"
    value: str | float | bool


class ScreenIn(BaseModel):
    filters: list[Filter] = Field(default_factory=list, max_length=20)
    sort: str | None = "market_cap"
    descending: bool = True


class SaveScreenIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    filters: list[Filter] = Field(max_length=20)


def _universe(db: Session) -> list[Instrument]:
    return list(db.scalars(select(Instrument).where(Instrument.asset_class.in_(("equity", "etf")),
                                                    Instrument.region == "US")))


def _info(sym: str) -> dict:
    import yfinance as yf
    return yf.Ticker(sym).info or {}


async def refresh_screener():
    """Rebuild every screener row. Runs in the background; safe to call repeatedly."""
    if _refresh["running"]:
        return
    with SessionLocal() as db:
        insts = [(i.symbol, i.name, i.asset_class, i.sector) for i in _universe(db)]
    _refresh.update(running=True, done=0, total=len(insts), errors=0,
                    started_at=datetime.now(timezone.utc).isoformat(), finished_at=None)
    try:
        for sym, name, cls, sector in insts:
            try:
                hist = await market.get_history(sym, "1d")
                row = {"symbol": sym, "name": name, "asset_class": cls, "sector": sector}
                row.update(screener.technicals(hist["bars"]))
                if cls == "equity":
                    try:  # fundamentals are optional: a row with technicals only is still useful
                        async with _sem:
                            info = await asyncio.to_thread(_info, sym)
                        f = screener.fundamentals_row(info)
                        row.update({k: v for k, v in f.items() if v is not None or k not in row})
                    except Exception as e:
                        log.info("screener fundamentals %s unavailable: %s", sym, e)
                row["data_source"] = "Yahoo Finance (yfinance)"
                if "price" not in row:
                    raise ValueError("no price history")
                with SessionLocal() as db:
                    rec = db.scalar(select(ScreenerRow).where(ScreenerRow.symbol == sym))
                    if rec is None:
                        db.add(ScreenerRow(symbol=sym, data=row, updated_at=datetime.now(timezone.utc)))
                    else:
                        rec.data, rec.updated_at = row, datetime.now(timezone.utc)
                    db.commit()
            except Exception as e:
                _refresh["errors"] += 1
                log.info("screener %s failed: %s", sym, e)
            _refresh["done"] += 1
            await asyncio.sleep(0.2)  # gentle on the free data provider
    finally:
        _refresh.update(running=False, finished_at=datetime.now(timezone.utc).isoformat())


@router.get("/screener/fields")
def screener_fields(_: User = Depends(current_user)):
    return {"fields": [{"key": k, "label": v[0], "group": v[1], "unit": v[2]} for k, v in screener.FIELDS.items()],
            "ops": list(screener.OPS)}


@router.get("/screener/status")
def screener_status(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(select(ScreenerRow)).all()
    last = max((r.updated_at for r in rows), default=None)
    return {**_refresh, "rows": len(rows), "last_updated": last.isoformat() if last else None}


@router.post("/screener/refresh")
async def screener_refresh(_: User = Depends(current_user)):
    if not _refresh["running"]:
        asyncio.create_task(refresh_screener())
    return {"started": True}


@router.post("/screener/run")
def screener_run(body: ScreenIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    for f in body.filters:
        if f.field not in screener.FIELDS or f.op not in screener.OPS:
            raise HTTPException(400, f"bad filter {f.field} {f.op}")
    rows = [r.data | {"updated_at": r.updated_at.isoformat()} for r in db.scalars(select(ScreenerRow))]
    hits = [r for r in rows if screener.passes(r, [f.model_dump() for f in body.filters])]
    if body.sort:
        known = [r for r in hits if isinstance(r.get(body.sort), (int, float)) and not isinstance(r.get(body.sort), bool)]
        unknown = [r for r in hits if r not in known]
        hits = sorted(known, key=lambda r: r[body.sort], reverse=body.descending) + unknown  # blanks always last
    return {"universe": len(rows), "matches": len(hits), "rows": hits}


@router.get("/screens")
def list_screens(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [{"id": s.id, "name": s.name, "filters": s.filters}
            for s in db.scalars(select(SavedScreen).where(SavedScreen.user_id == user.id).order_by(SavedScreen.id))]


@router.post("/screens")
def save_screen(body: SaveScreenIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = SavedScreen(user_id=user.id, name=body.name.strip(), filters=[f.model_dump() for f in body.filters])
    db.add(s)
    db.commit()
    return {"id": s.id, "name": s.name, "filters": s.filters}


@router.delete("/screens/{sid}")
def delete_screen(sid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = db.get(SavedScreen, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "not found")
    db.delete(s)
    db.commit()
    return {"ok": True}


# ---------------- news ----------------
@router.get("/news")
async def get_news(symbol: str | None = None, _: User = Depends(current_user)):
    syms = [symbol.upper()] if symbol else ["^GSPC", "SPY", "^FTSE", "^NSEI", "GC=F", "BTC-USD"]
    results, errors = [], []

    async def one(s):
        try:
            return await _cached(f"news:{s}", 900, news.fetch, s)
        except Exception as e:
            errors.append(f"{s}: {e}")
            return []
    for chunk in await asyncio.gather(*(one(s) for s in syms)):
        results += chunk
    seen, out = set(), []
    for n in results:
        if n["id"] in seen:
            continue
        seen.add(n["id"])
        out.append(n)
    out.sort(key=lambda n: n.get("time") or "", reverse=True)
    return {"source": news.SOURCE, "items": out[:80], "errors": errors,
            "sentiment_note": "Sentiment tags are a simple word-count model, not verified analysis."}


# ---------------- macro & calendar ----------------
@router.get("/macro")
async def get_macro(_: User = Depends(current_user)):
    data = cache.get("macro", 6 * 3600)
    if data is None:
        async with _sem:
            data = await asyncio.to_thread(macro.indicators)
        if all(d["status"] == "OK" for d in data):  # don't pin a failure for hours
            cache.set("macro", data)
    try:
        decisions = await _cached("rates", 6 * 3600, macro.rate_decisions)
    except Exception:
        decisions = []
    return {"source": macro.SOURCE, "indicators": data, "rate_decisions": decisions}


@router.get("/earnings")
async def earnings(db: Session = Depends(get_db), _: User = Depends(current_user)):
    syms = [i.symbol for i in db.scalars(select(Instrument).where(Instrument.asset_class == "equity",
                                                                  Instrument.region == "US"))]
    async def one(s):
        try:
            return await _cached(f"earn:{s}", 12 * 3600, macro.earnings_date, s)
        except Exception:
            return None
    rows = [r for r in await asyncio.gather(*(one(s) for s in syms)) if r]
    rows.sort(key=lambda r: r["date"])
    return {"source": "Yahoo Finance (yfinance)", "items": rows}

