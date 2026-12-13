from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Instrument, User, Watchlist, WatchlistItem
from ..schemas import SymbolIn, WatchlistIn
from ..security import current_user

router = APIRouter(prefix="/api/watchlists", tags=["watchlists"])


def out(w: Watchlist) -> dict:
    return {"id": w.id, "name": w.name, "items": [
        {"symbol": i.instrument.symbol, "name": i.instrument.name, "asset_class": i.instrument.asset_class,
         "tradable": i.instrument.tradable} for i in w.items]}


def _own(db, user, wid) -> Watchlist:
    w = db.get(Watchlist, wid)
    if not w or w.user_id != user.id:
        raise HTTPException(404, "watchlist not found")
    return w


@router.get("")
def list_(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [out(w) for w in db.scalars(select(Watchlist).where(Watchlist.user_id == user.id).order_by(Watchlist.id))]


@router.post("")
def create(body: WatchlistIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = Watchlist(user_id=user.id, name=body.name.strip())
    db.add(w)
    db.commit()
    return out(w)


@router.patch("/{wid}")
def rename(wid: int, body: WatchlistIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = _own(db, user, wid)
    w.name = body.name.strip()
    db.commit()
    return out(w)


@router.delete("/{wid}")
def delete(wid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.delete(_own(db, user, wid))
    db.commit()
    return {"ok": True}


@router.post("/{wid}/items")
def add_item(wid: int, body: SymbolIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = _own(db, user, wid)
    inst = db.scalar(select(Instrument).where(Instrument.symbol == body.symbol.upper().strip()))
    if not inst:
        raise HTTPException(404, "unknown symbol: look it up with search first")
    if any(i.instrument_id == inst.id for i in w.items):
        return out(w)
    pos = (db.scalar(select(func.max(WatchlistItem.position)).where(WatchlistItem.watchlist_id == w.id)) or 0) + 1
    db.add(WatchlistItem(watchlist_id=w.id, instrument_id=inst.id, position=pos))
    db.commit()
    db.refresh(w)
    return out(w)


@router.delete("/{wid}/items/{symbol}")
def remove_item(wid: int, symbol: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    w = _own(db, user, wid)
    for i in list(w.items):
        if i.instrument.symbol == symbol.upper():
            db.delete(i)
    db.commit()
    db.refresh(w)
    return out(w)
