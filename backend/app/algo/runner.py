"""Live algorithm runner.

Algorithms trade the user's EXISTING paper account through the EXISTING order engine
(engine.service.place_order). There is no separate algo account, portfolio or order book: algo
orders are ordinary orders tagged source="ALGO" + algo_id, so they appear in Orders, Portfolio,
the ledger and every analytics page like manual trades.

Pipeline per symbol, once per newly closed bar:
  latest bars -> strategy -> signal -> idempotency key -> risk gates -> position size ->
  place_order() -> engine fills it -> positions / ledger / audit updated.
"""
from __future__ import annotations

import logging
from datetime import datetime, time, timezone
from decimal import Decimal

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..analytics import indicators as ind
from ..api.common import account_locks, marks_for
from ..db import SessionLocal
from ..engine import core, fx, limits
from ..engine import service as eng
from ..market.hours import session_open
from ..market.service import ensure_instrument, market
from ..models import (Account, AlgoLog, AlgoRun, AlgoSignal, Algorithm, Execution, Instrument, Order, Position,
                      Strategy as LabStrategy, utcnow)
from . import scanner as scan
from . import strategies as strat

log = logging.getLogger("algo")
D0 = Decimal(0)

INTERVAL_SECONDS = {"15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400}
LIVE_INTERVALS = list(INTERVAL_SECONDS)  # 1m/5m blocked: free data is ~15 min delayed
POLL_SECONDS = {"15m": 60, "30m": 60, "1h": 120, "4h": 300, "1d": 600}
MIN_BARS = 60
DEFAULT_RISK = {
    "risk_per_trade_pct": 1.0,   # % of account equity risked between entry and stop
    "stop_type": "atr", "stop_value": 3.0,       # atr multiple or pct (3x ATR keeps normal noise from stopping out)
    "target_type": "r", "target_value": 2.0,     # R multiple or pct (0 = no target)
    "max_positions": 5,          # open symbols at once for this algo
    "max_daily_loss_pct": 2.0,   # auto-pause when this algo loses this much of equity today
    "max_order_pct": 20.0,       # cap one order's value at this % of equity
    "budget_pct": 0.0,           # most of the account this algo may have invested at once (% of equity, 0 = no cap)
    "allow_manual_overlap": False,
}


class AlgoError(ValueError):
    pass


# ---------------- logging ----------------
def write_log(db: Session, algo: Algorithm | None, user_id: int, level: str, event: str, message: str,
              symbol: str | None = None, data: dict | None = None):
    db.add(AlgoLog(algo_id=algo.id if algo else None, user_id=user_id, level=level, event=event, symbol=symbol,
                   message=message, data=eng._jsonable(data or {})))


# ---------------- configuration ----------------
def normalise_config(db: Session, user_id: int, cfg: dict) -> dict:
    key = cfg.get("strategy")
    if key == "scanner":
        return _normalise_scanner(db, cfg)
    if key not in strat.STRATEGIES:
        raise AlgoError(f"unknown strategy {key!r}")
    params = strat.STRATEGIES[key].validate(cfg.get("params") or {})
    if key == "custom":
        lab_id = (cfg.get("params") or {}).get("lab_strategy_id") or cfg.get("lab_strategy_id")
        lab = db.get(LabStrategy, int(lab_id)) if lab_id else None
        if not lab or lab.user_id != user_id:
            raise AlgoError("choose one of your saved Strategy Lab strategies for custom rules")
        params["lab_strategy_id"] = lab.id
    interval = cfg.get("interval", "1h")
    if interval not in LIVE_INTERVALS:
        raise AlgoError(f"interval must be one of {', '.join(LIVE_INTERVALS)} (1m/5m are too fast for delayed data)")
    direction = cfg.get("direction", "long")
    if direction not in ("long", "short", "both"):
        raise AlgoError("direction must be long, short or both")
    symbols = [str(s).upper().strip() for s in (cfg.get("symbols") or []) if str(s).strip()]
    if not symbols or len(symbols) > 25:
        raise AlgoError("choose between 1 and 25 instruments")
    for s in symbols:
        inst = db.scalar(select(Instrument).where(Instrument.symbol == s))
        if inst is None:
            raise AlgoError(f"unknown instrument {s}: look it up in the search bar first")
        if not inst.tradable:
            raise AlgoError(f"{s} is view-only and cannot be traded")
    return {"strategy": key, "params": params, "interval": interval, "direction": direction,
            "symbols": symbols, "risk": _check_risk(cfg)}


SCANNER_RISK = {"stop_type": "pct", "target_type": "pct", "target_value": 0.0, "max_order_pct": 100.0}


def _normalise_scanner(db: Session, cfg: dict) -> dict:
    """Scanner robots watch a whole market list, trade once a day and size positions equally."""
    from ..market.scan_lists import scan_symbols
    try:
        params = scan.validate(cfg.get("params") or {})
    except scan.ScanError as e:
        raise AlgoError(str(e)) from e
    symbols = scan_symbols(params["market"])
    for s in symbols:
        inst = db.scalar(select(Instrument).where(Instrument.symbol == s))
        if inst is None or not inst.tradable:
            raise AlgoError(f"{s} is not set up for trading yet: restart the backend so the market lists load")
    risk_in = {**(cfg.get("risk") or {}), **SCANNER_RISK, "stop_value": params["stop_pct"],
               "max_positions": params["top_n"]}
    risk = _check_risk({"risk": risk_in})
    if risk["budget_pct"] <= 0:
        raise AlgoError("give the scanner a budget (the share of your money it may use)")
    return {"strategy": "scanner", "params": params, "interval": "1d", "direction": "long",
            "symbols": symbols, "risk": risk}


def _check_risk(cfg: dict) -> dict:
    risk = {**DEFAULT_RISK, **(cfg.get("risk") or {})}
    bounds = {"risk_per_trade_pct": (0.05, 10), "stop_value": (0.1, 50), "target_value": (0, 50),
              "max_positions": (1, 50), "max_daily_loss_pct": (0.1, 50), "max_order_pct": (1, 100),
              "budget_pct": (0, 100)}
    for k, (lo, hi) in bounds.items():
        v = float(risk[k])
        if not lo <= v <= hi:
            raise AlgoError(f"{k.replace('_', ' ')} must be between {lo:g} and {hi:g}")
        risk[k] = v
    if risk["stop_type"] not in ("atr", "pct") or risk["target_type"] not in ("r", "pct"):
        raise AlgoError("stop type must be atr or pct; target type must be r or pct")
    risk["allow_manual_overlap"] = bool(risk["allow_manual_overlap"])
    return risk


# ---------------- attribution: what each algo holds ----------------
def algo_book(db: Session, algo_id: int) -> dict:
    """Replay this algo's own fills (USD). Returns per-symbol holdings, cost basis and realised P&L."""
    rows = db.execute(select(Execution, Order).join(Order, Order.id == Execution.order_id)
                      .where(Order.algo_id == algo_id).order_by(Execution.id)).all()
    book: dict[int, dict] = {}
    lots: list[dict] = []
    for ex, o in rows:
        b = book.setdefault(ex.instrument_id, {"qty": D0, "cpu": D0, "realized": D0, "costs": D0,
                                               "symbol": ex.instrument.symbol, "currency": ex.currency or "USD",
                                               "opened": None})
        rate = ex.fx_rate or Decimal(1)
        px_usd = ex.price * rate
        cost = (ex.commission or D0) + (ex.taxes or D0) + (ex.fx_fee or D0)
        b["costs"] += cost
        signed = ex.quantity if ex.side == "BUY" else -ex.quantity
        q = b["qty"]
        if q == 0 or (q > 0) == (signed > 0):
            new = q + signed
            b["cpu"] = (abs(q) * b["cpu"] + abs(signed) * px_usd) / abs(new)
            if q == 0:
                b["opened"] = ex.created_at
            b["qty"] = new
            b["realized"] -= cost
        else:
            closed = min(abs(q), abs(signed))
            d = 1 if q > 0 else -1
            pnl = (px_usd - b["cpu"]) * closed * d - cost
            b["realized"] += pnl
            lots.append({"symbol": b["symbol"], "direction": "LONG" if d == 1 else "SHORT", "qty": float(closed),
                         "entry_usd": float(b["cpu"]), "exit_usd": float(px_usd), "pnl": float(pnl),
                         "exit_time": eng._aware(ex.created_at).isoformat(),
                         "entry_time": eng._aware(b["opened"]).isoformat() if b["opened"] else None})
            new = q + signed
            if new == 0:
                b["cpu"], b["opened"] = D0, None
            elif (new > 0) != (q > 0):
                b["cpu"], b["opened"] = px_usd, ex.created_at
            b["qty"] = new
    return {"positions": book, "closed": lots}


def all_algo_net(db: Session, account_id: int) -> dict[int, Decimal]:
    """Net quantity per instrument held by ALL algos on this account (the rest is manual)."""
    rows = db.execute(select(Execution, Order).join(Order, Order.id == Execution.order_id)
                      .where(Order.account_id == account_id, Order.source == "ALGO")).all()
    net: dict[int, Decimal] = {}
    for ex, _o in rows:
        net[ex.instrument_id] = net.get(ex.instrument_id, D0) + (ex.quantity if ex.side == "BUY" else -ex.quantity)
    return net


def algo_today_pnl(db: Session, algo_id: int, marks: dict[int, Decimal]) -> Decimal:
    start = datetime.combine(datetime.now(timezone.utc).date(), time(0), tzinfo=timezone.utc)
    bk = algo_book(db, algo_id)
    realized_today = sum((Decimal(str(l["pnl"])) for l in bk["closed"] if l["exit_time"] >= start.isoformat()), D0)
    unreal = D0
    for iid, b in bk["positions"].items():
        if b["qty"] != 0 and iid in marks:
            unreal += (marks[iid] - b["cpu"]) * b["qty"]
    return realized_today + unreal


# ---------------- bars ----------------
def closed_frame(bars: list[dict], interval: str, now: datetime) -> pd.DataFrame:
    """Drop the still-forming last bar so signals only ever use completed bars."""
    if not bars:
        return pd.DataFrame()
    secs = INTERVAL_SECONDS[interval]
    ts_now = now.timestamp()
    keep = [b for b in bars if b["time"] + secs <= ts_now]
    return ind.bars_to_frame(keep) if keep else pd.DataFrame()


def compute_signals(db: Session, algo: Algorithm, df: pd.DataFrame) -> pd.DataFrame:
    rules = None
    if algo.strategy == "custom":
        lab = db.get(LabStrategy, int(algo.params.get("lab_strategy_id", 0)))
        rules = lab.rules if lab else None
    sig = strat.compute(algo.strategy, df, algo.params, rules)
    return strat.apply_direction(sig, algo.direction)


# ---------------- controls ----------------
def set_status(db: Session, algo: Algorithm, status: str, reason: str):
    prev = algo.status
    algo.status, algo.status_reason = status, reason
    run = db.scalar(select(AlgoRun).where(AlgoRun.algo_id == algo.id, AlgoRun.ended_at.is_(None)))
    if status == "RUNNING" and run is None:
        db.add(AlgoRun(algo_id=algo.id, started_at=utcnow()))
    if status == "STOPPED" and run is not None:
        run.ended_at, run.end_reason = utcnow(), reason
    write_log(db, algo, algo.user_id, "warn" if status != "RUNNING" else "info", f"STATUS_{status}",
              f"{prev} -> {status}: {reason}")


def cancel_algo_orders(db: Session, algo: Algorithm, reason: str) -> int:
    acct = db.get(Account, algo.account_id)
    n = 0
    for o in db.scalars(select(Order).where(Order.algo_id == algo.id, Order.status.in_(eng.WORKING))):
        eng._close_order(db, acct, o, o.instrument, "CANCELLED", reason)
        n += 1
    return n


async def flatten_algo(db: Session, algo: Algorithm, reason: str) -> list[dict]:
    """Close this algo's own holdings at market through the normal engine."""
    acct = db.get(Account, algo.account_id)
    out = []
    bk = algo_book(db, algo.id)["positions"]
    for iid, b in bk.items():
        if b["qty"] == 0:
            continue
        inst = db.get(Instrument, iid)
        pos = db.scalar(select(Position).where(Position.account_id == acct.id, Position.instrument_id == iid))
        held = pos.quantity if pos else D0
        qty = min(abs(b["qty"]), abs(held)) if (held > 0) == (b["qty"] > 0) else D0
        if qty <= 0:
            continue
        marks, quotes, _ = await marks_for(db, acct, [inst.symbol])
        q = quotes.get(inst.symbol)
        side = "SELL" if b["qty"] > 0 else "BUY"
        req = {"side": side, "order_type": "MARKET", "quantity": str(qty), "time_in_force": "GTC",
               "strategy_tag": algo.name, "source": "ALGO", "algo_id": algo.id}
        if not session_open(inst.market_hours, datetime.now(timezone.utc)) and q is not None and q.last:
            # Market shut: rest a limit order that fills at the next open, unless the price gaps more than 2% against us.
            req["order_type"] = "LIMIT"
            req["limit_price"] = str((q.last * (Decimal("0.98") if side == "SELL" else Decimal("1.02"))).quantize(Decimal("0.01")))
        o = eng.place_order(db, acct, inst, q, req, marks)
        write_log(db, algo, algo.user_id, "warn", "FLATTEN", f"{reason}: {o.side} {qty} {inst.symbol} -> {o.status}"
                  + (f" ({o.reject_reason})" if o.reject_reason else ""), inst.symbol, {"order_id": o.id})
        out.append({"symbol": inst.symbol, "order_id": o.id, "status": o.status, "reason": o.reject_reason})
        db.commit()
    db.commit()
    return out


def pause_on_restart():
    """After a backend restart, intraday algos pause until you resume them. Daily (1d) algos keep running: they
    only act on completed daily bars and each signal can trade once, so a restart cannot make them double-trade."""
    with SessionLocal() as db:
        for a in db.scalars(select(Algorithm).where(Algorithm.status == "RUNNING")):
            if a.interval == "1d":
                write_log(db, a, a.user_id, "info", "RESTART", "backend restarted: daily robot carried on automatically")
            else:
                set_status(db, a, "PAUSED", "backend restarted: resume when you are ready")
        db.commit()


# ---------------- the tick ----------------
async def run_due_algos(now: datetime | None = None, force: bool = False):
    now = now or datetime.now(timezone.utc)
    with SessionLocal() as db:
        algos = [(a.id, a.account_id, a.interval, a.last_tick_at) for a in
                 db.scalars(select(Algorithm).where(Algorithm.status == "RUNNING"))]
    for aid, acct_id, interval, last in algos:
        if not force and last is not None and (now - eng._aware(last)).total_seconds() < POLL_SECONDS[interval]:
            continue
        async with account_locks[acct_id]:
            with SessionLocal() as db:
                algo = db.get(Algorithm, aid)
                if algo is None or algo.status != "RUNNING":
                    continue
                try:
                    await tick(db, algo, now)
                except Exception as e:  # never let one algo break the loop
                    db.rollback()
                    log.exception("algo %s tick failed", aid)
                    algo = db.get(Algorithm, aid)
                    write_log(db, algo, algo.user_id, "error", "ERROR", f"tick failed: {type(e).__name__}: {e}")
                    db.commit()


async def tick(db: Session, algo: Algorithm, now: datetime):
    acct = db.get(Account, algo.account_id)
    if algo.strategy == "scanner":  # only price what it holds; the scan itself runs once a day
        held = [b["symbol"] for b in algo_book(db, algo.id)["positions"].values() if b["qty"] != 0]
        marks, _q, _ = await marks_for(db, acct, held)
    else:
        marks, _q, _ = await marks_for(db, acct, list(algo.symbols))
    algo.last_tick_at = now
    # Per-algo daily loss limit -> auto-pause
    equity = eng.account_state(db, acct, marks)[0].equity
    today = algo_today_pnl(db, algo.id, marks)
    if equity > 0 and today < -equity * Decimal(str(algo.risk["max_daily_loss_pct"])) / 100:
        set_status(db, algo, "PAUSED", f"daily loss limit hit: {today:,.2f} USD today")
        cancel_algo_orders(db, algo, "algo paused: daily loss limit")
        db.commit()
        return
    db.commit()
    if algo.strategy == "scanner":
        return await tick_scanner(db, algo, acct, now)
    for sym in algo.symbols:
        await tick_symbol(db, algo, acct, sym, now)
        db.commit()  # release the write lock before the next symbol fetches prices (SQLite has one writer)


async def tick_symbol(db: Session, algo: Algorithm, acct: Account, sym: str, now: datetime):
    inst = ensure_instrument(db, sym)
    hist = await market.get_history(sym, algo.interval, max_age=60)
    df = closed_frame(hist["bars"], algo.interval, now)
    if len(df) < MIN_BARS:
        return _once(db, algo, sym, "NO_DATA", f"only {len(df)} closed {algo.interval} bars available (need {MIN_BARS})")
    bar_time = int(df["time"].iloc[-1])
    # Ignore data that is older than what this algo has already acted on for the symbol (a provider can
    # occasionally return an out-of-date series), and bars that are simply too old to trade on.
    last_seen = db.scalar(select(func.max(AlgoSignal.bar_time)).where(AlgoSignal.algo_id == algo.id,
                                                                      AlgoSignal.symbol == sym))
    if last_seen is not None and bar_time < last_seen:
        return _once(db, algo, sym, "STALE_DATA", "price data came back older than the last bar already used; ignored")
    age = now.timestamp() - (bar_time + INTERVAL_SECONDS[algo.interval])
    if session_open(inst.market_hours, now) and age > 3 * INTERVAL_SECONDS[algo.interval] + 900:
        # the market is trading but the newest completed bar is hours old: the feed is lagging, so wait
        return _once(db, algo, sym, "STALE_DATA", f"newest completed {algo.interval} bar is {age / 3600:.1f}h old "
                                                   "while the market is open; waiting for fresh data")
    sig = compute_signals(db, algo, df)
    row = sig.iloc[-1]
    held = algo_book(db, algo.id)["positions"].get(inst.id, {}).get("qty", D0)
    action = None
    if held > 0 and row["long_exit"]:
        action = "EXIT_LONG"
    elif held < 0 and row["short_exit"]:
        action = "EXIT_SHORT"
    elif held == 0 and row["long_entry"]:
        action = "ENTER_LONG"
    elif held == 0 and row["short_entry"]:
        action = "ENTER_SHORT"
    if action is None:
        return
    if not session_open(inst.market_hours, now):
        # Wait for the open instead of recording a skipped signal: the same bar is acted on at the next session
        # (daily strategies depend on this - their bars complete after the close).
        return
    # Fetch prices BEFORE writing anything (the price cache writes through its own connection).
    marks, quotes, _ = await marks_for(db, acct, [sym])
    quote = quotes.get(sym)

    # Idempotency: one row per (algo, symbol, bar, action), enforced by a unique key in the database.
    # A second tick on the same bar (or a restart) stops here, so the same signal can never trade twice.
    if db.scalar(select(AlgoSignal.id).where(AlgoSignal.algo_id == algo.id, AlgoSignal.symbol == sym,
                                             AlgoSignal.bar_time == bar_time, AlgoSignal.action == action)):
        return
    s = AlgoSignal(algo_id=algo.id, symbol=sym, bar_time=bar_time, action=action, price=Decimal(str(df["close"].iloc[-1])),
                   status="PENDING", details=strat.snapshot(sig))
    try:
        with db.begin_nested():
            db.add(s)
    except IntegrityError:
        return
    write_log(db, algo, algo.user_id, "info", "SIGNAL", f"{action} {sym} on {algo.interval} bar closing "
              f"{datetime.fromtimestamp(bar_time + INTERVAL_SECONDS[algo.interval], timezone.utc):%Y-%m-%d %H:%M} UTC",
              sym, {"bar_time": bar_time, "close": float(df["close"].iloc[-1])})

    def skip(reason: str):
        s.status, s.reason = "SKIPPED", reason
        write_log(db, algo, algo.user_id, "info", "SKIPPED", f"{action} {sym}: {reason}", sym)

    if not session_open(inst.market_hours, now):
        return skip("market closed")
    reason = eng.quote_usable(quote, now)
    if reason:
        return skip(reason)

    # Never stack orders: one working entry/exit order per algo per symbol.
    working = db.scalar(select(Order.id).where(Order.algo_id == algo.id, Order.instrument_id == inst.id,
                                               Order.parent_id.is_(None), Order.status.in_(eng.WORKING)))
    if working:
        return skip(f"order #{working} for this symbol is still working")

    if action.startswith("EXIT"):
        return await _exit(db, algo, acct, inst, quote, marks, held, s)
    return await _enter(db, algo, acct, inst, quote, marks, sig, action, s, skip)


# ---------------- scanner robots ----------------
async def tick_scanner(db: Session, algo: Algorithm, acct: Account, now: datetime):
    """Once per trading day, at the open: rank the whole list on yesterday's close, then sell and buy.

    Same rules as the backtest (app.algo.scanner): decisions use completed daily bars only and fill at today's
    prices; buys happen on the first trading day of a month, trend and market-check sells on any day.
    """
    p = algo.params
    index_sym = algo.symbols[0]
    index_inst = ensure_instrument(db, index_sym)
    if not session_open(index_inst.market_hours, now):
        return  # decisions wait for the open, like every daily robot
    day = f"{now:%Y-%m-%d}"
    ih = await market.get_history(index_sym, "1d", max_age=3600)
    idf = closed_frame(ih["bars"], "1d", now)
    index_bar = int(idf["time"].iloc[-1]) if len(idf) else 0
    done = db.scalars(select(AlgoLog.data).where(AlgoLog.algo_id == algo.id, AlgoLog.event == "SCAN")
                      .order_by(AlgoLog.id.desc()).limit(1)).first() or {}
    if done.get("day") == day and index_bar <= int(done.get("index_bar", 0)):
        return  # already scanned today and no newer data has arrived since
    need = scan.min_bars(p)
    # Fetch every company's history (cached for an hour) and the index fund's.
    closes, last_bar = {}, 0
    for sym in algo.symbols:
        h = await market.get_history(sym, "1d", max_age=3600)
        f = closed_frame(h["bars"], "1d", now)
        if len(f) >= need:
            closes[sym] = f.set_index(pd.to_datetime(f["time"], unit="s").dt.normalize())["close"]
            last_bar = max(last_bar, int(f["time"].iloc[-1]))
    names = [s_ for s_ in closes if s_ != index_sym]
    if len(names) < max(10, int(p["top_n"]) * 2):
        return _once(db, algo, index_sym, "NO_DATA", f"price history came back for only {len(names)} companies; "
                                                     "trying again later")
    # The clock is the freshest completed bar across the whole list (one fund or company can lag behind).
    age = now.timestamp() - (last_bar + 86400)
    if age > 3 * 86400 + 900:
        return _once(db, algo, index_sym, "STALE_DATA", f"newest daily bar across the list is {age / 3600:.0f}h old; waiting")
    bar_time = last_bar
    wide = pd.DataFrame(closes).sort_index()
    mom, elig = scan.factors(wide[names], p)
    market_ok = bool(scan.regime_ok(wide[index_sym]).iloc[-1]) if index_sym in wide else False
    if p["regime"] and index_sym not in wide:
        return _once(db, algo, index_sym, "NO_DATA", f"no usable history for {index_sym} (needed for the market check)")
    last_day = wide.index[-1]
    # Rebalance once a month: the first scan of each calendar month (normally its first trading day; a new
    # robot's first scan too, so it starts investing straight away instead of waiting for the 1st).
    month_key = f"{now:%Y-%m}"
    rebalance = not any((d or {}).get("rebalance") and (d or {}).get("month") == month_key
                        for d in db.scalars(select(AlgoLog.data).where(AlgoLog.algo_id == algo.id,
                                                                        AlgoLog.event == "SCAN")
                                            .order_by(AlgoLog.id.desc()).limit(40)))
    book = algo_book(db, algo.id)["positions"]
    held = {b["symbol"] for b in book.values() if b["qty"] > 0}
    blocked = _blocked_symbols(db, algo, acct)
    dec = scan.decide(mom.iloc[-1], elig.iloc[-1], market_ok, held, rebalance, p, blocked)
    write_log(db, algo, algo.user_id, "info", "SCAN",
              f"scanned {len(names)} companies on the {last_day:%d %b} close: market check "
              f"{'OK' if market_ok else 'FAILED'}, top {', '.join(dec.ranked[:int(p['top_n'])]) or 'none'}"
              + (" (monthly rebalance)" if rebalance else ""), index_sym,
              {"bar_time": bar_time, "day": day, "index_bar": index_bar, "rebalance": rebalance, "month": month_key, "top": dec.ranked[:10], "sells": dec.sells,
               "buys": dec.buys, "market_ok": market_ok})
    db.commit()
    for sym, why in dec.sells:
        await _scanner_act(db, algo, acct, sym, "EXIT_LONG", bar_time, why, now)
        db.commit()
    for sym in dec.buys:
        await _scanner_act(db, algo, acct, sym, "ENTER_LONG", bar_time, f"ranked #{dec.ranked.index(sym) + 1} "
                           f"of {len(dec.ranked)} in an uptrend", now)
        db.commit()


def _blocked_symbols(db: Session, algo: Algorithm, acct: Account) -> set[str]:
    """Names this robot should not buy: you hold them yourself, or another robot does."""
    if algo.risk.get("allow_manual_overlap"):
        return set()
    own = {iid for iid, b in algo_book(db, algo.id)["positions"].items() if b["qty"] != 0}
    out = set()
    for pos in db.scalars(select(Position).where(Position.account_id == acct.id, Position.quantity != 0)):
        if pos.instrument_id not in own:
            out.add(pos.instrument.symbol)
    for o in db.scalars(select(Order).where(Order.account_id == acct.id, Order.status.in_(eng.WORKING),
                                            Order.parent_id.is_(None))):
        if o.algo_id != algo.id:
            out.add(o.instrument.symbol)
    return out


async def _scanner_act(db, algo, acct, sym, action, bar_time, why, now):
    inst = ensure_instrument(db, sym)
    marks, quotes, _ = await marks_for(db, acct, [sym])
    quote = quotes.get(sym)
    if db.scalar(select(AlgoSignal.id).where(AlgoSignal.algo_id == algo.id, AlgoSignal.symbol == sym,
                                             AlgoSignal.bar_time == bar_time, AlgoSignal.action == action)):
        return
    s = AlgoSignal(algo_id=algo.id, symbol=sym, bar_time=bar_time, action=action,
                   price=quote.last if quote and quote.last else None, status="PENDING", details={"why": why})
    try:
        with db.begin_nested():
            db.add(s)
    except IntegrityError:
        return
    write_log(db, algo, algo.user_id, "info", "SIGNAL", f"{action} {sym}: {why}", sym, {"bar_time": bar_time})

    def skip(reason: str):
        s.status, s.reason = "SKIPPED", reason
        write_log(db, algo, algo.user_id, "info", "SKIPPED", f"{action} {sym}: {reason}", sym)

    reason = eng.quote_usable(quote, now)
    if reason:
        return skip(reason)
    working = db.scalar(select(Order.id).where(Order.algo_id == algo.id, Order.instrument_id == inst.id,
                                               Order.parent_id.is_(None), Order.status.in_(eng.WORKING)))
    if working:
        return skip(f"order #{working} for this symbol is still working")
    if action == "EXIT_LONG":
        held = algo_book(db, algo.id)["positions"].get(inst.id, {}).get("qty", D0)
        return await _exit(db, algo, acct, inst, quote, marks, held, s)
    equity = eng.account_state(db, acct, marks)[0].equity
    size_usd = equity * Decimal(str(algo.risk["budget_pct"])) / 100 / Decimal(int(algo.params["top_n"]))
    return await _enter(db, algo, acct, inst, quote, marks, None, action, s, skip, size_usd=size_usd)


async def _enter(db, algo, acct, inst, quote, marks, sig, action, s, skip, size_usd: Decimal | None = None):
    d = 1 if action == "ENTER_LONG" else -1
    risk = algo.risk
    if d == -1 and not acct.margin_enabled:
        return skip("short entries need a margin account (Settings)")
    pos = db.scalar(select(Position).where(Position.account_id == acct.id, Position.instrument_id == inst.id))
    algo_net = all_algo_net(db, acct.id).get(inst.id, D0)
    manual_qty = (pos.quantity if pos else D0) - algo_net
    manual_orders = db.scalar(select(Order.id).where(Order.account_id == acct.id, Order.instrument_id == inst.id,
                                                     Order.status.in_(eng.WORKING),
                                                     (Order.source.is_(None)) | (Order.source == "MANUAL")))
    if not risk["allow_manual_overlap"] and (manual_qty != 0 or manual_orders):
        return skip("you hold or have a working manual order in this symbol (overlap is off for this algo)")
    if not risk["allow_manual_overlap"] and algo_net != 0:
        return skip("another algorithm already holds this symbol")
    book = algo_book(db, algo.id)["positions"]
    open_syms = sum(1 for b in book.values() if b["qty"] != 0)
    if open_syms >= risk["max_positions"]:
        return skip(f"max positions reached ({int(risk['max_positions'])})")
    breaches = limits.check(db, acct, marks)
    if breaches:
        return skip("portfolio risk limit: " + "; ".join(b["message"] for b in breaches))

    try:
        rate = fx.rate(inst.currency, for_execution=True)
    except fx.FxError as e:
        return skip(str(e))
    px = quote.last
    atr = sig["atr"].iloc[-1] if sig is not None else float("nan")
    if risk["stop_type"] == "atr":
        if pd.isna(atr) or atr <= 0:
            return skip("ATR not available yet")
        dist = Decimal(str(float(atr))) * Decimal(str(risk["stop_value"]))
    else:
        dist = px * Decimal(str(risk["stop_value"])) / 100
    if dist <= 0 or dist >= px:
        return skip("stop distance invalid for this price")
    equity = eng.account_state(db, acct, marks)[0].equity
    risk_usd = equity * Decimal(str(risk["risk_per_trade_pct"])) / 100
    qty = risk_usd / (dist * rate)
    cap = equity * Decimal(str(risk["max_order_pct"])) / 100 / (px * rate)
    if size_usd is not None:  # scanners: equal-weight slices of the budget
        qty, cap = size_usd / (px * rate), size_usd / (px * rate)
    qty = core.round_qty(min(qty, cap), inst.asset_class)
    if qty <= 0:
        return skip("position size rounds to zero (raise risk per trade or max order %)")
    budget_pct = Decimal(str(risk.get("budget_pct") or 0))
    if budget_pct > 0:
        # Budget = the most this robot may have invested (at cost) at once, as a share of the account.
        budget = equity * budget_pct / 100
        used = sum((abs(b["qty"]) * b["cpu"] for b in book.values()), D0)
        room = budget - used
        if qty * px * rate * Decimal("1.01") > room:
            qty = core.round_qty(max(room, D0) / (px * rate * Decimal("1.01")), inst.asset_class)
            if qty <= 0:
                return skip(f"budget used up (${used:,.0f} of ${budget:,.0f} invested)")
    if not acct.margin_enabled:
        state = eng.account_state(db, acct, marks)[0]
        cash_free = core.buying_power(state, False, eng.reserved_notional(db, acct, marks))
        # ~1% headroom covers spread, commission, stamp duty / Indian taxes and the FX fee
        if qty * px * rate * Decimal("1.01") > cash_free:
            return skip(f"not enough free cash (needs ~${qty * px * rate:,.0f}, ${cash_free:,.0f} free)")
    q4 = Decimal("0.0001")
    stop = (px - d * dist).quantize(q4)
    target = None
    if risk["target_value"] > 0:
        target = (px + d * dist * Decimal(str(risk["target_value"]))) if risk["target_type"] == "r" \
            else (px * (1 + d * Decimal(str(risk["target_value"])) / 100))
        target = target.quantize(q4)
    req = {"side": "BUY" if d == 1 else "SELL", "order_type": "MARKET", "quantity": str(qty), "time_in_force": "GTC",
           "stop_loss": str(stop), "take_profit": str(target) if target else None, "strategy_tag": algo.name,
           "source": "ALGO", "algo_id": algo.id}
    o = eng.place_order(db, acct, inst, quote, req, marks)
    s.order_id = o.id
    s.details = {**(s.details or {}), "qty": str(qty), "stop": str(stop), "target": str(target) if target else None,
                 "risk_usd": str(risk_usd.quantize(Decimal('0.01'))), "fx_usd_per_unit": str(rate)}
    if o.status == "REJECTED":
        s.status, s.reason = "REJECTED", o.reject_reason
        write_log(db, algo, algo.user_id, "warn", "REJECTED", f"{req['side']} {qty} {inst.symbol}: {o.reject_reason}",
                  inst.symbol, {"order_id": o.id})
    else:
        s.status = "EXECUTED"
        write_log(db, algo, algo.user_id, "info", "ORDER",
                  f"{req['side']} {qty} {inst.symbol} -> order #{o.id} {o.status}"
                  + (f" @ {o.avg_fill_price:.4f} {inst.currency}" if o.avg_fill_price else "")
                  + f", stop {stop}" + (f", target {target}" if target else ""), inst.symbol, {"order_id": o.id})


async def _exit(db, algo, acct, inst, quote, marks, held, s):
    # cancel this algo's protective legs first so they cannot act on anything else afterwards
    for leg in db.scalars(select(Order).where(Order.algo_id == algo.id, Order.instrument_id == inst.id,
                                              Order.parent_id.is_not(None), Order.status.in_(eng.WORKING))):
        eng._close_order(db, acct, leg, inst, "CANCELLED", "algo exit signal")
    pos = db.scalar(select(Position).where(Position.account_id == acct.id, Position.instrument_id == inst.id))
    acct_qty = pos.quantity if pos else D0
    qty = min(abs(held), abs(acct_qty)) if acct_qty != 0 and (acct_qty > 0) == (held > 0) else D0
    if qty <= 0:
        s.status, s.reason = "SKIPPED", "position already closed"
        return
    req = {"side": "SELL" if held > 0 else "BUY", "order_type": "MARKET", "quantity": str(qty),
           "time_in_force": "GTC", "strategy_tag": algo.name, "source": "ALGO", "algo_id": algo.id}
    o = eng.place_order(db, acct, inst, quote, req, marks)
    s.order_id = o.id
    s.status, s.reason = ("REJECTED", o.reject_reason) if o.status == "REJECTED" else ("EXECUTED", None)
    write_log(db, algo, algo.user_id, "info" if o.status != "REJECTED" else "warn", "ORDER",
              f"exit {req['side']} {qty} {inst.symbol} -> order #{o.id} {o.status}"
              + (f" ({o.reject_reason})" if o.reject_reason else ""), inst.symbol, {"order_id": o.id})


def _once(db, algo, sym, event, message):
    """Log a repeated condition at most once per hour per algo+symbol."""
    from datetime import timedelta
    since = utcnow() - timedelta(hours=1)
    seen = db.scalar(select(AlgoLog.id).where(AlgoLog.algo_id == algo.id, AlgoLog.symbol == sym,
                                              AlgoLog.event == event, AlgoLog.created_at >= since))
    if not seen:
        write_log(db, algo, algo.user_id, "warn", event, message, sym)
