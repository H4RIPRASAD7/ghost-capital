"""Algorithmic trading: acceptance flow through the existing account, engine, orders and portfolio."""
import asyncio
import time
from decimal import Decimal as D

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select

from app.algo import runner, strategies as strat
from app.analytics import indicators as ind
from app.db import SessionLocal
from app.models import Account, Algorithm, Transaction


def hourly_bars(n=300, breakout=True, seed=7, base=100.0):
    rng = np.random.default_rng(seed)
    end = int(time.time()) - 2 * 3600  # last bar closed an hour ago
    out = []
    for i in range(n):
        c = base + rng.normal(0, 0.3)
        v = 1000.0
        if breakout and i == n - 1:
            c, v = base * 1.15, 5000.0
        out.append({"time": end - (n - 1 - i) * 3600, "open": c - 0.1, "high": c + 0.4, "low": c - 0.4, "close": c, "volume": v})
    return out


ALGO = {"name": "BTC breakout", "strategy": "breakout", "params": {"lookback": 20, "rvol_min": 0},
        "symbols": ["BTC-USD"], "interval": "1h", "direction": "long", "risk": {}}


def test_strategies_never_look_ahead():
    bars = hourly_bars(400, breakout=False, seed=3)
    rng = np.random.default_rng(1)
    for b in bars:  # add a trend so every strategy fires sometimes
        b["close"] += rng.normal(0, 2)
    df = ind.bars_to_frame(bars)
    for key in [k for k in strat.STRATEGIES if k != "custom"]:
        full = strat.compute(key, df, {})
        for k in (150, 250, 399):
            part = strat.compute(key, df.iloc[:k], {})
            cols = ["long_entry", "long_exit", "short_entry", "short_exit"]
            assert (part[cols].iloc[-1] == full[cols].iloc[k - 1]).all(), key  # future bars change nothing


def test_param_validation():
    with pytest.raises(ValueError):
        strat.STRATEGIES["trend"].validate({"fast": 1000})
    assert strat.STRATEGIES["trend"].validate({"fast": 10})["fast"] == 10


def test_acceptance_flow(client, user, prices):
    prices.prices["BTC-USD"] = D("115")
    prices.bars["BTC-USD"] = hourly_bars()
    # 3-5. select strategy, configure, choose instruments
    a = client.post("/api/algo/algos", json=ALGO, headers=user)
    assert a.status_code == 200, a.text
    aid = a.json()["id"]
    # 6. start
    assert client.post(f"/api/algo/algos/{aid}/start", headers=user).json()["status"] == "RUNNING"
    r = client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    assert r.status_code == 200, r.text
    # 7. signals
    sigs = client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json()
    assert len(sigs) == 1 and sigs[0]["action"] == "ENTER_LONG" and sigs[0]["status"] == "EXECUTED", sigs
    # 8-9. order in the EXISTING orders list, tagged as algo
    orders = client.get("/api/orders", headers=user).json()
    algo_orders = [o for o in orders if o["source"] == "ALGO"]
    entry = [o for o in algo_orders if o["parent_id"] is None][0]
    assert entry["status"] == "FILLED" and entry["algo_name"] == "BTC breakout"
    assert {o["order_type"] for o in algo_orders if o["parent_id"]} == {"STOP", "LIMIT"}  # protective bracket
    assert client.get("/api/orders?source=MANUAL", headers=user).json() == []
    # 10-11. position in the EXISTING portfolio; balances and ledger updated
    s = client.get("/api/account/summary", headers=user).json()
    pos = s["positions"][0]
    assert pos["symbol"] == "BTC-USD" and pos["algo_quantity"] == pos["quantity"] and pos["manual_quantity"] == 0
    assert s["cash"] < 100000
    with SessionLocal() as db:
        acct = db.get(Account, db.get(Algorithm, aid).account_id)
        total = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.account_id == acct.id))
        assert acct.cash == acct.starting_cash + total
    # sizing: 1% of equity at risk between entry and a 2xATR stop, capped at 20% of equity
    qty = D(str(entry["quantity"]))
    assert qty * D("115") <= D("20000") * D("1.001")
    # no duplicates: evaluating the same closed bar again does nothing
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    assert len(client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json()) == 1
    assert len([o for o in client.get("/api/orders", headers=user).json() if o["parent_id"] is None]) == 1
    # algo views
    assert client.get("/api/algo/positions", headers=user).json()[0]["quantity"] == float(qty)
    perf = client.get(f"/api/algo/performance?algo_id={aid}", headers=user).json()
    assert perf["algos"][0]["realized_pnl"] < 0  # only costs so far
    # 12. stop + flatten, then review history
    st = client.post(f"/api/algo/algos/{aid}/stop", json={"cancel_orders": True, "flatten": True}, headers=user).json()
    assert st["status"] == "STOPPED"
    s2 = client.get("/api/account/summary", headers=user).json()
    assert s2["positions"] == []
    assert client.get("/api/orders?status=open", headers=user).json() == []
    logs = client.get(f"/api/algo/logs?algo_id={aid}", headers=user).json()
    events = {l["event"] for l in logs}
    assert {"CREATED", "STATUS_RUNNING", "SIGNAL", "ORDER", "STATUS_STOPPED", "FLATTEN"} <= events
    runs = client.get(f"/api/algo/runs?algo_id={aid}", headers=user).json()
    assert runs[0]["ended_at"] is not None


def test_manual_overlap_is_skipped_and_kill_switch(client, user, prices):
    prices.prices["ETH-USD"] = D("115")
    prices.bars["ETH-USD"] = hourly_bars(seed=9)
    client.post("/api/orders", json={"symbol": "ETH-USD", "side": "BUY", "order_type": "MARKET", "quantity": "1"}, headers=user)
    a = client.post("/api/algo/algos", json=ALGO | {"name": "ETH bo", "symbols": ["ETH-USD"]}, headers=user).json()
    client.post(f"/api/algo/algos/{a['id']}/start", headers=user)
    client.post(f"/api/algo/algos/{a['id']}/run-now", headers=user)
    sig = client.get(f"/api/algo/signals?algo_id={a['id']}", headers=user).json()[0]
    assert sig["status"] == "SKIPPED" and "manual" in sig["reason"]
    k = client.post("/api/algo/kill", json={"flatten": True}, headers=user).json()
    assert k["stopped"] >= 1
    assert client.get("/api/algo/algos", headers=user).json()[0]["status"] == "STOPPED"
    # manual position untouched by the kill switch
    assert client.get("/api/account/summary", headers=user).json()["positions"][0]["manual_quantity"] == 1


def test_controls_validation_and_restart(client, user, prices):
    bad = client.post("/api/algo/algos", json=ALGO | {"interval": "1m"}, headers=user)
    assert bad.status_code == 400 and "1m" in bad.text
    bad = client.post("/api/algo/algos", json=ALGO | {"symbols": ["^GSPC"]}, headers=user)
    assert bad.status_code == 400 and "view-only" in bad.text
    a = client.post("/api/algo/algos", json=ALGO | {"name": "ctl"}, headers=user).json()
    aid = a["id"]
    assert client.post(f"/api/algo/algos/{aid}/pause", headers=user).status_code == 409
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    assert client.put(f"/api/algo/algos/{aid}", json=ALGO, headers=user).status_code == 409  # running: locked
    assert client.post(f"/api/algo/algos/{aid}/pause", headers=user).json()["status"] == "PAUSED"
    assert client.post(f"/api/algo/algos/{aid}/resume", headers=user).json()["status"] == "RUNNING"
    runner.pause_on_restart()
    assert [x for x in client.get("/api/algo/algos", headers=user).json() if x["id"] == aid][0]["status"] == "PAUSED"


def test_scanner_and_lab_backtest(client, user, prices):
    daily = []
    rng = np.random.default_rng(5)
    p = 100.0
    t0 = int(pd.Timestamp("2024-01-02", tz="UTC").timestamp())
    for i in range(700):
        p *= 1 + rng.normal(0.0005, 0.015)
        daily.append({"time": t0 + i * 86400, "open": p, "high": p * 1.01, "low": p * 0.99, "close": p, "volume": 1e6 * (1 + rng.random())})
    prices.bars.update({"AAPL": daily, "SPY": daily})
    sc = client.post("/api/algo/scan", json={"strategy": "trend", "symbols": ["AAPL"], "interval": "1d"}, headers=user)
    assert sc.status_code == 200 and sc.json()["rows"][0]["status"] == "OK"
    lab = client.post("/api/algo/backtest", json={"symbol": "AAPL", "strategy": "trend", "interval": "1d",
                                                  "start": "2024-12-01", "end": "2025-11-30", "benchmark": "SPY"}, headers=user)
    assert lab.status_code == 200, lab.text
    res = lab.json()
    assert res["data"]["warmup_bars"] > 0 and "HISTORICAL" in res["mode"]
    assert res["stats"]["bars"] == res["data"]["bars"] and res["benchmark"]["symbol"] == "SPY"
    assert res["equity_curve"][0]["value"] == pytest.approx(100000)


def test_not_enough_cash_is_skipped_without_an_order(client, user, prices):
    """A signal the account can't afford is skipped quietly: no rejected order row is created."""
    prices.prices["BTC-USD"] = D("115")
    prices.bars["BTC-USD"] = hourly_bars()
    # an order sized at 100% of equity can't be paid for once fees are added
    cfg = {**ALGO, "risk": {"risk_per_trade_pct": 10, "stop_type": "pct", "stop_value": 0.5, "max_order_pct": 100}}
    aid = client.post("/api/algo/algos", json=cfg, headers=user).json()["id"]
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    sig = client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json()[0]
    assert sig["status"] == "SKIPPED" and "not enough free cash" in sig["reason"], sig["reason"]
    assert [o for o in client.get("/api/orders", headers=user).json() if o["source"] == "ALGO"] == []


def test_out_of_date_series_is_ignored(client, user, prices):
    """If the feed returns a series older than a bar the algo already acted on, nothing happens."""
    prices.prices["BTC-USD"] = D("115")
    prices.bars["BTC-USD"] = hourly_bars()
    aid = client.post("/api/algo/algos", json=ALGO, headers=user).json()["id"]
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    assert len(client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json()) == 1
    # the provider now serves a stale copy that ends 3 days earlier, with a different "signal" on its last bar
    old = hourly_bars(seed=11)
    for b in old:
        b["time"] -= 3 * 86400
    prices.bars["BTC-USD"] = old
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    assert len(client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json()) == 1


def test_signal_waits_for_the_open_instead_of_being_lost(client, user, prices, monkeypatch):
    """A bar that completes while the market is shut must still trade at the next open (daily strategies rely on it)."""
    prices.prices["BTC-USD"] = D("115")
    prices.bars["BTC-USD"] = hourly_bars()
    aid = client.post("/api/algo/algos", json=ALGO, headers=user).json()["id"]
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    monkeypatch.setattr(runner, "session_open", lambda *_a, **_k: False)
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    assert client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json() == []  # nothing recorded while shut
    monkeypatch.setattr(runner, "session_open", lambda *_a, **_k: True)
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    sigs = client.get(f"/api/algo/signals?algo_id={aid}", headers=user).json()
    assert len(sigs) == 1 and sigs[0]["status"] == "EXECUTED"


def test_daily_strategies_produce_signals():
    rng = np.random.default_rng(5)
    px = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, 900)))
    t0 = int(time.time()) - 901 * 86400
    u = rng.uniform(0.001, 0.02, (900, 2))
    bars = [{"time": t0 + i * 86400, "open": p * 0.998, "high": p * (1 + u[i, 0]), "low": p * (1 - u[i, 1]), "close": p,
             "volume": 1e6} for i, p in enumerate(px)]
    df = ind.bars_to_frame(bars)
    for key in ("trend_filter", "golden_cross", "rsi2", "ibs", "ts_momentum", "squeeze", "near_high"):
        sig = strat.compute(key, df, {})
        assert sig["long_entry"].sum() > 0 and sig["long_exit"].sum() > 0, key
        assert not sig["short_entry"].any(), key
    hold = strat.compute("buy_hold", df, {})
    assert hold["long_entry"].all() and not hold["long_exit"].any()


def test_backtest_capital_is_converted_to_the_instrument_currency():
    """$100k must become ~£78k in pence for a London share, not 100,000 pence (£1,000)."""
    from app.analytics import backtest as bt
    gbp = bt.local_capital(100000, "GBp")
    assert 5_000_000 < gbp < 12_000_000          # pence
    assert 5_000_000 < bt.local_capital(100000, "INR") < 12_000_000  # rupees
    assert bt.local_capital(100000, "USD") == 100000


def test_budget_caps_what_a_robot_can_invest(client, user, prices):
    prices.prices["BTC-USD"] = D("115")
    prices.bars["BTC-USD"] = hourly_bars()
    cfg = {**ALGO, "risk": {"risk_per_trade_pct": 5, "stop_type": "pct", "stop_value": 2, "max_order_pct": 50, "budget_pct": 3}}
    aid = client.post("/api/algo/algos", json=cfg, headers=user).json()["id"]
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    a = [x for x in client.get("/api/algo/algos", headers=user).json() if x["id"] == aid][0]
    assert a["open_positions"] == 1
    assert a["invested_usd"] <= 3000 * 1.01          # 3% of a $100k account
    assert a["budget_usd"] is not None and abs(a["budget_usd"] - 3000) < 100


def test_daily_robots_keep_running_after_restart(client, user, prices):
    prices.prices["BTC-USD"] = D("115")
    hourly = client.post("/api/algo/algos", json=ALGO, headers=user).json()["id"]
    daily = client.post("/api/algo/algos", json={**ALGO, "name": "daily", "interval": "1d"}, headers=user).json()["id"]
    for aid in (hourly, daily):
        client.post(f"/api/algo/algos/{aid}/start", headers=user)
    runner.pause_on_restart()
    st = {a["id"]: a["status"] for a in client.get("/api/algo/algos", headers=user).json()}
    assert st[hourly] == "PAUSED" and st[daily] == "RUNNING"


def test_flatten_while_market_closed_waits_for_the_open(client, user, prices, monkeypatch):
    prices.prices["BTC-USD"] = D("115")
    prices.bars["BTC-USD"] = hourly_bars()
    aid = client.post("/api/algo/algos", json=ALGO, headers=user).json()["id"]
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    import app.engine.service as svc
    monkeypatch.setattr(runner, "session_open", lambda *_a, **_k: False)
    monkeypatch.setattr(svc, "session_open", lambda *_a, **_k: False)
    client.post(f"/api/algo/algos/{aid}/stop", json={"cancel_orders": True, "flatten": True}, headers=user)
    open_orders = client.get("/api/orders?status=open", headers=user).json()
    assert len(open_orders) == 1 and open_orders[0]["order_type"] == "LIMIT" and open_orders[0]["side"] == "SELL"
    assert open_orders[0]["source"] == "ALGO"


# ---------------- scanner robots ----------------
def _walk(seed, drift, n=900, start=100.0):
    import numpy as np
    rng = np.random.default_rng(seed)
    px = start * np.cumprod(1 + drift + rng.normal(0, 0.01, n))
    t0 = 1451606400  # 2016-01-01
    return [{"time": t0 + i * 86400, "open": float(p), "high": float(p * 1.005), "low": float(p * 0.995),
             "close": float(p), "volume": 1e6} for i, p in enumerate(px)]


def test_scanner_decide_ranks_keeps_buffer_and_market_check():
    import pandas as pd
    from app.algo import scanner as sc
    p = sc.validate({"top_n": 2, "keep_rank": 2.0})
    mom = pd.Series({"A": 0.5, "B": 0.4, "C": 0.3, "D": 0.2, "E": 0.1})
    elig = pd.Series({"A": True, "B": True, "C": True, "D": True, "E": False})
    d = sc.decide(mom, elig, True, set(), True, p)
    assert d.buys == ["A", "B"] and not d.sells
    # D is 4th: inside the top 2*2 buffer, so it is kept; E fell below its average -> sold; one slot refilled
    d = sc.decide(mom, elig, True, {"D", "E"}, True, p)
    assert ("E", "fell below its 200-day average") in d.sells and d.buys == ["A"]
    # not a rebalance day: only trend exits, no buys
    d = sc.decide(mom, elig, True, {"D", "E"}, False, p)
    assert [s for s, _ in d.sells] == ["E"] and d.buys == []
    # blocked names are skipped and the next one is taken
    d = sc.decide(mom, elig, True, set(), True, p, blocked={"A"})
    assert d.buys == ["B", "C"]
    # market check failed: sell everything, buy nothing
    d = sc.decide(mom, elig, False, {"A", "B"}, True, p)
    assert [s for s, _ in d.sells] == ["A", "B"] and d.buys == []


def test_scanner_backtest_prefers_the_strong_names_and_charges_costs():
    from app.analytics import scanner_bt
    bars = {"IDX": _walk(0, 0.0004)}
    for k in range(6):
        bars[f"UP{k}"] = _walk(10 + k, 0.0012)
        bars[f"DN{k}"] = _walk(20 + k, -0.0006)
    r = scanner_bt.run(bars, "IDX", {"top_n": 3, "regime": 0}, "2017-03-01", "2018-06-01", 100000, "NYSE", "USD")
    held = {t["symbol"] for t in r["trades"]} | set(r["holding_now"])
    assert held and all(s.startswith("UP") for s in held)
    assert r["stats"]["cagr_pct"] > 0 and r["stats"]["fees_pct_of_capital"] > 0
    # London: stamp duty makes the same trades cost more
    uk = scanner_bt.run(bars, "IDX", {"top_n": 3, "regime": 0}, "2017-03-01", "2018-06-01", 100000, "LSE", "GBP")
    assert uk["stats"]["fees_pct_of_capital"] > r["stats"]["fees_pct_of_capital"]


def _daily(drift, n=400, seed=0, start=100.0, crash_last=False):
    rng = np.random.default_rng(seed)
    px = start * np.cumprod(1 + drift + rng.normal(0, 0.004, n))
    if crash_last:
        px[-1] = px[-1] * 0.5  # one bad day takes it under its 200-day average
    day = 86400
    last = (int(time.time()) // day - 2) * day  # the newest completed bar is from two days ago
    return [{"time": last - (n - 1 - i) * day, "open": float(p), "high": float(p * 1.003), "low": float(p * 0.997),
             "close": float(p), "volume": 1e6} for i, p in enumerate(px)]


def test_scanner_robot_buys_the_leaders_equal_weight_once_and_sells_on_trend_break(client, user, prices, monkeypatch):
    from app.engine import service as svc
    from app.market.service import market
    monkeypatch.setattr(runner, "session_open", lambda *_a, **_k: True)
    monkeypatch.setattr(svc, "session_open", lambda *_a, **_k: True)
    monkeypatch.setattr(market, "retry_delay", 0)
    ups, downs = ["NVDA", "AVGO", "LLY", "COST", "JPM"], ["PFE", "INTC", "NKE", "BA", "MMM", "VZ", "T", "KO"]
    downs = [d for d in downs if d != "NKE"]
    drifts = {"SPY": 0.0005, **{s: 0.0010 + 0.0004 * k for k, s in enumerate(ups)}, **{s: -0.0008 for s in downs}}
    for k, (s, dr) in enumerate(drifts.items()):
        bars = _daily(dr, seed=k)
        prices.bars[s] = bars[:-1]  # day 1: the last bar isn't out yet
        prices.prices[s] = D(str(round(bars[-2]["close"], 2)))
    body = {"name": "US Scanner", "strategy": "scanner", "params": {"market": "us", "top_n": 3},
            "symbols": [], "risk": {"budget_pct": 30, "max_daily_loss_pct": 50}}
    a = client.post("/api/algo/algos", json=body, headers=user)
    assert a.status_code == 200, a.text
    aid = a.json()["id"]
    assert a.json()["interval"] == "1d" and a.json()["symbols"][0] == "SPY" and len(a.json()["symbols"]) == 101
    client.post(f"/api/algo/algos/{aid}/start", headers=user)
    monkeypatch.setattr("app.api.algo.asyncio.create_task", lambda coro: coro.close())
    r = client.post(f"/api/algo/algos/{aid}/run-now", headers=user)
    assert r.status_code == 200 and "scan started" in r.json()["note"]  # returns at once; the scan runs in the background
    assert client.post(f"/api/algo/algos/{aid}/run-now?wait=1", headers=user).status_code == 200
    orders = [o for o in client.get("/api/orders", headers=user).json() if o["source"] == "ALGO"]
    entries = [o for o in orders if o["parent_id"] is None]
    assert {o["symbol"] for o in entries} == {"JPM", "COST", "LLY"}, entries  # the three strongest
    assert all(o["status"] == "FILLED" for o in entries)
    stops = [o for o in orders if o["parent_id"] and o["order_type"] == "STOP"]
    assert len(stops) == 3 and not [o for o in orders if o["parent_id"] and o["order_type"] == "LIMIT"]
    summ = client.get("/api/account/summary", headers=user).json()
    for p in summ["positions"]:  # each ~10% of the account (30% budget / 3)
        assert 8.5 <= p["market_value"] / summ["equity"] * 100 <= 10.5, p
    # run again on the same day: nothing new
    client.post(f"/api/algo/algos/{aid}/run-now?wait=1", headers=user)
    assert len([o for o in client.get("/api/orders", headers=user).json() if o["source"] == "ALGO"]) == len(orders)
    # next day: JPM crashes under its average -> sold; no new buys mid-month
    for k, (s, dr) in enumerate(drifts.items()):
        bars = _daily(dr, seed=k, crash_last=(s == "JPM"))
        prices.bars[s] = bars
        prices.prices[s] = D(str(round(bars[-1]["close"], 2)))
    from app.market.service import market
    market.cache = type(market.cache)()
    client.post(f"/api/algo/algos/{aid}/run-now?wait=1", headers=user)
    held = {p["symbol"] for p in client.get("/api/account/summary", headers=user).json()["positions"]}
    _logs = client.get(f"/api/algo/logs?algo_id={aid}", headers=user).json()
    assert held == {"COST", "LLY"}, [(l["event"], l["message"]) for l in (_logs if isinstance(_logs, list) else _logs["items"])][:12]
    logs = client.get(f"/api/algo/logs?algo_id={aid}", headers=user).json()
    logs = logs if isinstance(logs, list) else logs["items"]
    assert any(l["event"] == "SCAN" for l in logs) and any("fell below" in (l["message"] or "") for l in logs)


def test_scanner_fills_short_data_holes_instead_of_selling():
    import pandas as pd
    from app.algo import scanner as sc
    idx = pd.date_range("2025-01-01", periods=300, freq="B")
    c = pd.DataFrame({"A": [100 + i * 0.5 for i in range(300)], "B": [100 + i * 0.3 for i in range(300)]}, index=idx)
    c.iloc[-2:, 0] = float("nan")  # A is missing its last two days
    _mom, elig = sc.factors(c, sc.validate({}))
    assert bool(elig["A"].iloc[-1])  # still in its uptrend, not a fake trend break
    c.iloc[-8:, 0] = float("nan")  # a long hole: A drops out
    _mom, elig = sc.factors(c, sc.validate({}))
    assert not bool(elig["A"].iloc[-1])
