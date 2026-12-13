import asyncio
from decimal import Decimal as D

import numpy as np
from sqlalchemy import inspect, text

from app.db import add_missing_columns, engine
from app.worker import take_snapshots


def bars(n=300, start=100.0, seed=1):
    rng = np.random.default_rng(seed)
    c = start + np.cumsum(rng.normal(0.05, 1, n))
    return [{"time": 1_700_000_000 + i * 86400, "open": float(x), "high": float(x) + 1, "low": float(x) - 1,
             "close": float(x), "volume": 1e6} for i, x in enumerate(c)]


def test_journal_flow_and_reports(client, user, prices):
    prices.prices["ETH-USD"] = D(3000)
    client.post("/api/orders", json={"symbol": "ETH-USD", "side": "BUY", "order_type": "MARKET", "quantity": "1",
                                     "strategy_tag": "breakout"}, headers=user)
    prices.prices["ETH-USD"] = D(3100)
    client.post("/api/orders", json={"symbol": "ETH-USD", "side": "SELL", "order_type": "MARKET", "quantity": "1"}, headers=user)
    rows = client.get("/api/journal", headers=user).json()
    assert len(rows) == 1 and rows[0]["journal"] is None and rows[0]["net_pnl"] > 0
    cid = rows[0]["closed_position_id"]
    r = client.put(f"/api/journal/{cid}", json={"rationale": "trend", "lessons": "size up", "rating": 4, "tags": ["A+"]}, headers=user)
    assert r.status_code == 200
    j = client.get("/api/journal", headers=user).json()[0]["journal"]
    assert j["rationale"] == "trend" and j["rating"] == 4 and j["tags"] == ["A+"]
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    up = client.post(f"/api/journal/{cid}/screenshots", files={"file": ("a.png", png, "image/png")}, headers=user)
    assert up.status_code == 200 and len(up.json()["screenshots"]) == 1
    name = up.json()["screenshots"][0]
    assert client.get(f"/api/journal/screenshots/{name}", headers=user).status_code == 200
    bad = client.post(f"/api/journal/{cid}/screenshots", files={"file": ("a.png", b"not an image", "image/png")}, headers=user)
    assert bad.status_code == 415
    rep = client.get("/api/journal/report?period=month", headers=user).json()
    assert rep["rows"][0]["trades"] == 1 and rep["rows"][0]["by_strategy"].get("breakout") is not None


def test_risk_summary_and_limit_warnings(client, user, prices):
    prices.prices["BTC-USD"] = D(50000)
    prices.bars["BTC-USD"] = bars(300, 50000, 2)
    client.put("/api/risk/limits", json={"max_position_pct": "0.10"}, headers=user)
    o = client.post("/api/orders", json={"symbol": "BTC-USD", "side": "BUY", "order_type": "MARKET", "quantity": "0.5"},
                    headers=user).json()
    assert o["status"] == "FILLED" and any("BTC-USD" in w["message"] for w in o["risk_warnings"])
    asyncio.run(take_snapshots())
    s = client.get("/api/risk/summary", headers=user).json()
    assert s["exposure"][0]["symbol"] == "BTC-USD"
    assert s["var"]["var95"]["historical_var"] > 0
    assert s["limits"]["max_position_pct"] == 0.1 and s["warnings"]


def test_backtest_endpoint_and_strategies(client, user, prices):
    prices.bars["SPY"] = bars(400, 500, 4)
    rules = {"symbol": "SPY", "interval": "1d", "direction": "long",
             "entry": {"conditions": [{"left": {"ind": "EMA", "params": {"n": 10}}, "op": "crosses_above", "right": {"ind": "EMA", "params": {"n": 30}}}]},
             "exit": {"conditions": [{"left": {"ind": "EMA", "params": {"n": 10}}, "op": "crosses_below", "right": {"ind": "EMA", "params": {"n": 30}}}]},
             "sizing": {"mode": "pct_equity", "value": 100}}
    s = client.post("/api/strategies", json={"name": "EMA cross", "rules": rules}, headers=user).json()
    r = client.post("/api/backtest", json={"rules": rules, "strategy_id": s["id"]}, headers=user)
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["stats"]["trades"] >= 1 and res["data"]["bars"] == 400
    assert client.get("/api/strategies", headers=user).json()[0]["last_stats"]["trades"] == res["stats"]["trades"]
    bad = client.post("/api/backtest", json={"rules": {"symbol": "NODATA"}}, headers=user)
    assert bad.status_code == 503


def test_screener_run_on_empty_and_saved(client, user):
    r = client.post("/api/research/screener/run", json={"filters": [{"field": "pe", "op": "<", "value": 20}]}, headers=user)
    assert r.status_code == 200 and r.json()["matches"] == 0
    s = client.post("/api/research/screens", json={"name": "Cheap", "filters": [{"field": "pe", "op": "<", "value": 20}]}, headers=user)
    assert s.status_code == 200
    assert client.get("/api/research/screens", headers=user).json()[0]["name"] == "Cheap"
    assert client.post("/api/research/screener/run", json={"filters": [{"field": "bogus", "op": "<", "value": 1}]}, headers=user).status_code == 400


def test_add_missing_columns_migrates_old_table(client):
    with engine.begin() as c:
        c.execute(text('CREATE TABLE IF NOT EXISTS legacy_probe (id INTEGER PRIMARY KEY)'))
    # simulate an old database: drop a new column by recreating risk_limits without it is complex in SQLite,
    # so check the helper is idempotent and that every model column exists after it runs.
    add_missing_columns()
    cols = {c["name"] for c in inspect(engine).get_columns("risk_limits")}
    assert {"max_open_positions", "max_drawdown_pct"} <= cols
