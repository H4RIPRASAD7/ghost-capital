from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..engine.service import new_account
from ..models import Instrument, User, Watchlist, WatchlistItem
from ..schemas import LoginIn, RegisterIn
from ..security import auth_rate_limit, create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

DEFAULT_WATCHLIST = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "TSLA", "JPM", "BTC-USD", "ETH-USD"]


@router.post("/register", dependencies=[Depends(auth_rate_limit)])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "an account with this email already exists")
    user = User(email=email, password_hash=hash_password(body.password), display_name=body.display_name.strip())
    db.add(user)
    db.flush()
    new_account(db, user.id)
    wl = Watchlist(user_id=user.id, name="Core")
    db.add(wl)
    db.flush()
    insts = {i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(DEFAULT_WATCHLIST)))}
    for n, s in enumerate(DEFAULT_WATCHLIST):
        if s in insts:
            db.add(WatchlistItem(watchlist_id=wl.id, instrument_id=insts[s].id, position=n))
    db.commit()
    return {"token": create_token(user.id), "user": {"id": user.id, "email": user.email,
                                                     "display_name": user.display_name}}


@router.post("/login", dependencies=[Depends(auth_rate_limit)])
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "invalid email or password")
    return {"token": create_token(user.id), "user": {"id": user.id, "email": user.email,
                                                     "display_name": user.display_name}}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "display_name": user.display_name}
