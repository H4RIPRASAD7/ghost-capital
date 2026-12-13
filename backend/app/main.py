import asyncio
import contextlib
import logging

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from . import models  # noqa: F401  (register tables)
from .api import algo, analytics, auth, market as market_api, research, trading, watchlists
from .config import settings
from .db import Base, SessionLocal, add_missing_columns, backup_if_schema_changes, engine
from .market.service import market
from .market.universe import UNIVERSE
from .models import Instrument
from .security import decode_token, limiter
from .worker import run_forever

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


def init_db():
    backup_if_schema_changes(log)
    Base.metadata.create_all(engine)
    add_missing_columns(log)
    with SessionLocal() as db:
        existing = {i.symbol: i for i in db.scalars(select(Instrument))}
        for sym, name, cls, exch, ccy, region, hours, tradable, sector in UNIVERSE:
            if sym not in existing:
                db.add(Instrument(symbol=sym, name=name, asset_class=cls, exchange=exch, currency=ccy,
                                  region=region, market_hours=hours, tradable=tradable, sector=sector))
            else:  # keep seeded reference data current (e.g. UK/India became tradable)
                i = existing[sym]
                i.currency, i.market_hours, i.tradable, i.region = ccy, hours, tradable, region
        db.commit()


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.secret_key == "change-me-in-backend-env":
        log.warning("SECRET_KEY is the default. Set SECRET_KEY in backend/.env before sharing this app.")
    init_db()
    task = asyncio.create_task(run_forever()) if settings.engine_interval_seconds > 0 else None
    yield
    if task:
        task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan,
              description="SIMULATED paper trading. No brokerage connection. No real money.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


MAX_BODY = 6 * 1024 * 1024  # screenshots are capped at 5 MB


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        try:
            limiter.check(f"api:{request.client.host if request.client else 'x'}", 600)
        except Exception as e:  # HTTPException from limiter
            return JSONResponse({"detail": getattr(e, "detail", "rate limited")}, status_code=429)
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_BODY:
            return JSONResponse({"detail": "request too large"}, status_code=413)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "internal error - the action was not completed"}, status_code=500)


for r in (auth.router, market_api.router, trading.router, watchlists.router, research.router, analytics.router, algo.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True, "simulated": True}


@app.websocket("/ws/quotes")
async def ws_quotes(ws: WebSocket):
    """Push quotes for subscribed symbols every few seconds. Client sends {"subscribe": [...]}."""
    if not decode_token(ws.query_params.get("token", "")):
        await ws.close(code=4401)
        return
    await ws.accept()
    symbols: list[str] = []

    async def reader():
        nonlocal symbols
        while True:
            msg = await ws.receive_json()
            if isinstance(msg.get("subscribe"), list):
                symbols = [str(s).upper() for s in msg["subscribe"]][:60]

    rtask = asyncio.create_task(reader())
    try:
        while not rtask.done():
            if symbols:
                qs = await market.get_quotes(symbols)
                await ws.send_json({"type": "quotes", "data": {s: q.to_dict() for s, q in qs.items()}})
            await asyncio.sleep(max(settings.quote_cache_seconds / 2, 3))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        rtask.cancel()
