"""Market data service: provider routing, caching, persistence of last good quote.

Routing: US equities/ETFs use Finnhub (LIVE) when a key is configured, else Yahoo (DELAYED).
Everything else uses Yahoo. If every provider fails we return the last stored real quote with its
original timestamp (so staleness is visible), or UNAVAILABLE. We never synthesise a price.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import Instrument, QuoteRecord
from .providers import FinnhubProvider, YahooProvider
from .types import UNAVAILABLE, Quote

log = logging.getLogger(__name__)


STALE_HISTORY_SECONDS = 6 * 3600  # how old fallback bars may be when the provider is down


class TTLCache:
    """In-process cache. Swap for Redis when running more than one backend worker."""

    def __init__(self):
        self._d: dict[str, tuple[float, object]] = {}

    def get(self, key: str, ttl: float):
        hit = self._d.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        return None

    def set(self, key: str, value: object):
        self._d[key] = (time.monotonic(), value)


class MarketService:
    def __init__(self):
        self.cache = TTLCache()
        self.yahoo = YahooProvider()
        self.finnhub = FinnhubProvider(settings.finnhub_api_key) if settings.finnhub_api_key else None
        self._sem = asyncio.Semaphore(8)  # be polite to free providers
        self.profile_ttl = 24 * 3600
        self.retry_delay = 1.5  # seconds before one retry of an empty history fetch

    # ---- routing ----
    def _providers_for(self, inst: Instrument | None):
        if inst is not None and self.finnhub and inst.region == "US" and inst.asset_class in ("equity", "etf"):
            return [self.finnhub, self.yahoo]
        return [self.yahoo]

    def _fetch_quote_sync(self, symbol: str, inst: Instrument | None) -> Quote:
        q: Quote | None = None
        for p in self._providers_for(inst):
            q = p.quote(symbol)
            if q.status != UNAVAILABLE:
                break
        assert q is not None
        return q

    def profile_sync(self, symbol: str, inst: Instrument | None) -> dict:
        if inst is not None and inst.asset_class not in ("equity", "etf"):
            return {}
        key = f"profile:{symbol}"
        cached = self.cache.get(key, self.profile_ttl)
        if cached is not None:
            return cached
        try:
            prof = self.yahoo.profile(symbol)
        except Exception as e:
            log.info("profile %s unavailable: %s", symbol, e)
            prof = {}
        self.cache.set(key, prof)
        return prof

    # ---- public API ----
    async def get_quotes(self, symbols: list[str], with_profile: bool = False) -> dict[str, Quote]:
        """Quotes keyed by symbol. with_profile adds average volume (used by the engine for
        slippage and partial-fill modelling); it costs one extra, day-cached request per symbol."""
        res = await self._get_quotes(symbols)
        if with_profile:
            with SessionLocal() as db:
                insts = {i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))}
            for s, q in res.items():
                if q.status != UNAVAILABLE and q.avg_volume is None:
                    prof = await asyncio.to_thread(self.profile_sync, s, insts.get(s))
                    q.avg_volume = _d(prof.get("avg_volume"))
        return res

    async def _get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        with SessionLocal() as db:
            insts = {i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))}
        results: dict[str, Quote] = {}
        todo = []
        for s in symbols:
            c = self.cache.get(f"q:{s}", settings.quote_cache_seconds)
            if c is not None:
                results[s] = c
            else:
                todo.append(s)

        async def one(sym: str):
            async with self._sem:
                q = await asyncio.to_thread(self._fetch_quote_sync, sym, insts.get(sym))
            if q.status == UNAVAILABLE:
                q = self._last_stored(sym) or q
            else:
                self._store(q, insts.get(sym))
            self.cache.set(f"q:{sym}", q)
            results[sym] = q

        await asyncio.gather(*(one(s) for s in todo))
        return results

    async def get_history_range(self, symbol: str, interval: str, start: str, end: str) -> dict:
        """Bars between two dates (YYYY-MM-DD). Used by the backtesting laboratory."""
        key = f"hr:{symbol}:{interval}:{start}:{end}"
        cached = self.cache.get(key, 3600)
        if cached is not None:
            return cached
        try:
            async with self._sem:
                bars = await asyncio.to_thread(self.yahoo.history_range, symbol, interval, start, end)
            res = {"symbol": symbol, "interval": interval, "source": self.yahoo.name,
                   "status": "DELAYED" if bars else UNAVAILABLE, "bars": bars}
        except Exception as e:
            log.warning("history range %s %s failed: %s", symbol, interval, e)
            res = {"symbol": symbol, "interval": interval, "source": self.yahoo.name, "status": UNAVAILABLE,
                   "bars": [], "error": str(e)}
        if res["bars"]:
            self.cache.set(key, res)
        return res

    async def get_quote(self, symbol: str) -> Quote:
        return (await self.get_quotes([symbol]))[symbol]

    async def get_history(self, symbol: str, interval: str, max_age: int | None = None) -> dict:
        key = f"h:{symbol}:{interval}"
        ttl = 60 if interval in ("1m", "5m") else settings.history_cache_seconds
        if max_age is not None:
            ttl = min(ttl, max_age)
        cached = self.cache.get(key, ttl)
        if cached is not None:
            return cached
        res = await self._fetch_history(symbol, interval)
        if not res["bars"]:
            # Free providers fail in short bursts (rate limits, blips): one quick retry...
            await asyncio.sleep(self.retry_delay)
            res = await self._fetch_history(symbol, interval)
        if res["bars"]:
            self.cache.set(key, res)
            return res
        # ...then fall back to the last real bars we fetched, if they are recent, clearly labelled.
        hit = self.cache._d.get(key)
        if hit and time.monotonic() - hit[0] < STALE_HISTORY_SECONDS:
            age_min = int((time.monotonic() - hit[0]) / 60)
            old = dict(hit[1])
            old["note"] = f"provider unavailable; last good bars from {age_min} min ago"
            old["stale_cache"] = True
            return old
        return res

    async def _fetch_history(self, symbol: str, interval: str) -> dict:
        try:
            async with self._sem:
                bars = await asyncio.to_thread(self.yahoo.history, symbol, interval)
            return {"symbol": symbol, "interval": interval, "source": self.yahoo.name,
                    "status": "DELAYED" if bars else UNAVAILABLE, "bars": bars,
                    "note": "4h bars resampled from 1h" if interval == "4h" else None}
        except Exception as e:
            log.warning("history %s %s failed: %s", symbol, interval, e)
            return {"symbol": symbol, "interval": interval, "source": self.yahoo.name,
                    "status": UNAVAILABLE, "bars": [], "error": str(e)}

    # ---- persistence of last good quote ----
    def _store(self, q: Quote, inst: Instrument | None):
        if inst is None:
            return
        with SessionLocal() as db:
            rec = db.scalar(select(QuoteRecord).where(QuoteRecord.instrument_id == inst.id))
            if rec is None:
                rec = QuoteRecord(instrument_id=inst.id, status=q.status, source=q.source)
                db.add(rec)
            for f in ("last", "bid", "ask", "prev_close", "day_high", "day_low", "volume", "status", "source", "as_of"):
                setattr(rec, f, getattr(q, f))
            if q.name and inst.name == inst.symbol:
                db.get(Instrument, inst.id).name = q.name
            db.commit()

    def _last_stored(self, symbol: str) -> Quote | None:
        with SessionLocal() as db:
            rec = db.scalar(select(QuoteRecord).join(Instrument, Instrument.id == QuoteRecord.instrument_id)
                            .where(Instrument.symbol == symbol))
            if rec is None or rec.last is None:
                return None
            as_of = rec.as_of
            if as_of is not None and as_of.tzinfo is None:
                as_of = as_of.replace(tzinfo=timezone.utc)
            return Quote(symbol=symbol, status=rec.status, source=f"{rec.source} (last stored)", last=rec.last,
                         prev_close=rec.prev_close, day_high=rec.day_high, day_low=rec.day_low,
                         volume=rec.volume, as_of=as_of, extra={"stored": True})


def _d(x):
    from .types import dec
    return dec(x)


market = MarketService()


def ensure_instrument(db: Session, symbol: str) -> Instrument:
    """Return an instrument row, creating a view-only one for symbols outside the seed universe."""
    symbol = symbol.upper().strip()
    inst = db.scalar(select(Instrument).where(Instrument.symbol == symbol))
    if inst:
        return inst
    inst = Instrument(symbol=symbol, name=symbol, asset_class="equity", exchange="", currency="USD",
                      region="US", market_hours="NYSE", tradable=False)
    db.add(inst)
    db.commit()
    return inst


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
