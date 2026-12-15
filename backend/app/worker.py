"""Background loop: evaluates working orders and records equity snapshots."""
import asyncio
import logging
import time

from sqlalchemy import select

from .api.common import account_locks, marks_for
from .config import settings
from .db import SessionLocal
from .engine import service as eng
from .models import Account, Order


async def run_due_algos():
    from .algo.runner import run_due_algos as _run
    await _run()

log = logging.getLogger("worker")


async def tick_orders():
    with SessionLocal() as db:
        acct_ids = set(db.scalars(select(Order.account_id).where(Order.status.in_(eng.WORKING))).all())
    for aid in acct_ids:
        async with account_locks[aid]:
            with SessionLocal() as db:
                acct = db.get(Account, aid)
                marks, quotes, insts = await marks_for(db, acct)
                for o in eng.working_orders(db, aid):
                    q = quotes.get(o.instrument.symbol)
                    try:
                        if q is not None:
                            eng.evaluate_order(db, acct, o, o.instrument, q, marks)
                        elif o.expires_at:
                            eng.evaluate_order(db, acct, o, o.instrument, None, marks)
                    except Exception:
                        db.rollback()
                        log.exception("evaluate order %s failed", o.id)


async def take_snapshots():
    with SessionLocal() as db:
        ids = list(db.scalars(select(Account.id)))
    for aid in ids:
        async with account_locks[aid]:
            with SessionLocal() as db:
                acct = db.get(Account, aid)
                marks, _, _ = await marks_for(db, acct)
                eng.snapshot(db, acct, marks)


async def check_risk_limits():
    from .engine import limits
    with SessionLocal() as db:
        ids = list(db.scalars(select(Account.id)))
    for aid in ids:
        with SessionLocal() as db:
            acct = db.get(Account, aid)
            marks, _, _ = await marks_for(db, acct)
            limits.notify_new(db, acct, limits.check(db, acct, marks))


async def run_forever():
    from .algo.runner import pause_on_restart
    from .api.research import refresh_screener
    from .db import daily_backup
    pause_on_restart()
    from .models import ScreenerRow
    last_snap = 0.0
    with SessionLocal() as db:
        empty = db.scalar(select(ScreenerRow.id).limit(1)) is None
    # first screener build ~1 minute after start if empty, then every 6 hours
    next_screen = time.monotonic() + (60 if empty else 6 * 3600)
    next_backup = time.monotonic() + 30
    while True:
        try:
            await tick_orders()
            await run_due_algos()
            if time.monotonic() - last_snap > settings.snapshot_interval_seconds:
                await take_snapshots()
                await check_risk_limits()
                last_snap = time.monotonic()
            if time.monotonic() > next_backup:
                await asyncio.to_thread(daily_backup, 14, log)  # no-op if today's copy exists
                next_backup = time.monotonic() + 3600
            if time.monotonic() > next_screen:
                asyncio.create_task(refresh_screener())
                next_screen = time.monotonic() + 6 * 3600
        except Exception:
            log.exception("worker tick failed")
        await asyncio.sleep(settings.engine_interval_seconds)
