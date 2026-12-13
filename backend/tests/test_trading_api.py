"""End-to-end engine tests through the HTTP API. Crypto (24x7) is used so tests don't depend on the clock."""
import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Account, AuditLog, Transaction
from app.worker import tick_orders


def order(client, h, **kw):
    r = client.post("/api/orders", json=kw, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def summary(client, h):
    return client.get("/api/account/summary", headers=h).json()


def ledger_ok(client, h):
    """cash == starting cash + sum(ledger), and equity == cash + positions."""
    s = summary(client, h)
    with SessionLocal() as db:
        acct = db.scalars(select(Account).order_by(Account.id.desc())).first()
        total = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.account_id == acct.id))
        assert acct.cash == acct.starting_cash + total
    mv = sum(p["market_value"] for p in s["positions"])
    assert s["equity"] == pytest.approx(s["cash"] + mv, abs=1e-6)
    return s


def test_market_buy_then_partial_sell(client, user, prices):
    prices.prices["BTC-USD"] = D(60000)
    o = order(client, user, symbol="BTC-USD", side="BUY", order_type="MARKET", quantity="0.5")
    assert o["status"] == "FILLED"
    # modelled crypto spread 10bps -> ask 60030, +2bps slippage
    assert o["avg_fill_price"] == pytest.approx(60030 * 1.0002, abs=0.01)
    s = ledger_ok(client, user)
    assert s["positions"][0]["quantity"] == 0.5
    commission = round(0.5 * o["avg_fill_price"] * 0.001, 2)
    assert s["cash"] == pytest.approx(100000 - 0.5 * o["avg_fill_price"] - commission, abs=0.01)

    prices.prices["BTC-USD"] = D(62000)
    sell = order(client, user, symbol="BTC-USD", side="SELL", order_type="MARKET", quantity="0.2")
    assert sell["status"] == "FILLED"
    closed = client.get("/api/closed-positions", headers=user).json()
    assert len(closed) == 1
    gross = (sell["avg_fill_price"] - o["avg_fill_price"]) * 0.2
    assert closed[0]["gross_pnl"] == pytest.approx(gross, abs=0.01)
    assert closed[0]["net_pnl"] < closed[0]["gross_pnl"]
    s = ledger_ok(client, user)
    assert s["positions"][0]["quantity"] == pytest.approx(0.3)
    assert s["total_pnl"] == pytest.approx(s["equity"] - 100000)


def test_limit_waits_then_fills_never_through_limit(client, user, prices):
    prices.prices["ETH-USD"] = D(3000)
    o = order(client, user, symbol="ETH-USD", side="BUY", order_type="LIMIT", quantity="2", limit_price="2950")
    assert o["status"] == "WORKING"
    asyncio.run(tick_orders())
    assert client.get("/api/orders?status=open", headers=user).json()[0]["status"] == "WORKING"
    prices.prices["ETH-USD"] = D(2940)
    asyncio.run(tick_orders())
    filled = [x for x in client.get("/api/orders", headers=user).json() if x["id"] == o["id"]][0]
    assert filled["status"] == "FILLED" and filled["avg_fill_price"] <= 2950
    ledger_ok(client, user)


def test_bracket_oco(client, user, prices):
    prices.prices["SOL-USD"] = D(200)
    order(client, user, symbol="SOL-USD", side="BUY", order_type="MARKET", quantity="10",
          stop_loss="190", take_profit="220")
    legs = client.get("/api/orders?status=open", headers=user).json()
    assert {l["order_type"] for l in legs} == {"STOP", "LIMIT"} and all(l["quantity"] == 10 for l in legs)
    prices.prices["SOL-USD"] = D(225)
    asyncio.run(tick_orders())
    allo = client.get("/api/orders", headers=user).json()
    tp = [x for x in allo if x["order_type"] == "LIMIT" and x["parent_id"]][0]
    sl = [x for x in allo if x["order_type"] == "STOP" and x["parent_id"]][0]
    assert tp["status"] == "FILLED" and sl["status"] == "CANCELLED"
    assert summary(client, user)["positions"] == []
    ledger_ok(client, user)


def test_trailing_stop(client, user, prices):
    prices.prices["BTC-USD"] = D(50000)
    order(client, user, symbol="BTC-USD", side="BUY", order_type="MARKET", quantity="0.1")
    t = order(client, user, symbol="BTC-USD", side="SELL", order_type="TRAILING_STOP", quantity="0.1",
              trail_percent="5")
    for p in (52000, 55000, 53000):
        prices.prices["BTC-USD"] = D(p)
        asyncio.run(tick_orders())
    cur = [x for x in client.get("/api/orders", headers=user).json() if x["id"] == t["id"]][0]
    assert cur["status"] == "WORKING"
    assert cur["stop_price"] == pytest.approx(55000 * 0.9995 * 0.95, rel=1e-6)  # anchored to highest bid
    prices.prices["BTC-USD"] = D(52000)
    asyncio.run(tick_orders())
    cur = [x for x in client.get("/api/orders", headers=user).json() if x["id"] == t["id"]][0]
    assert cur["status"] == "FILLED"


def test_cash_account_cannot_short_but_margin_can(client, user, prices):
    prices.prices["ETH-USD"] = D(3000)
    r = order(client, user, symbol="ETH-USD", side="SELL", order_type="MARKET", quantity="1")
    assert r["status"] == "REJECTED" and "short" in r["reject_reason"]
    client.patch("/api/account/settings", json={"margin_enabled": True}, headers=user)
    r = order(client, user, symbol="ETH-USD", side="SELL", order_type="MARKET", quantity="1")
    assert r["status"] == "FILLED"
    s = ledger_ok(client, user)
    assert s["positions"][0]["direction"] == "SHORT" and s["short_value"] > 0


def test_rejections(client, user, prices):
    prices.prices["BTC-USD"] = D(60000)
    r = order(client, user, symbol="BTC-USD", side="BUY", order_type="MARKET", quantity="5")
    assert r["status"] == "REJECTED" and "buying power" in r["reject_reason"]
    r = order(client, user, symbol="^GSPC", side="BUY", order_type="MARKET", quantity="1")
    assert r["status"] == "REJECTED" and "view-only" in r["reject_reason"]
    r = order(client, user, symbol="SOL-USD", side="BUY", order_type="MARKET", quantity="1")
    assert r["status"] == "REJECTED" and "no market data" in r["reject_reason"]  # never invents a price
    prices.as_of = datetime.now(timezone.utc) - timedelta(hours=2)
    r = order(client, user, symbol="BTC-USD", side="BUY", order_type="MARKET", quantity="0.01")
    assert r["status"] == "REJECTED" and "minutes old" in r["reject_reason"]
    prices.as_of = None
    r = order(client, user, symbol="BTC-USD", side="BUY", order_type="LIMIT", quantity="0.01", limit_price="6000")
    assert r["status"] == "REJECTED" and "50%" in r["reject_reason"]


def test_modify_cancel_and_audit(client, user, prices):
    prices.prices["ETH-USD"] = D(3000)
    o = order(client, user, symbol="ETH-USD", side="BUY", order_type="LIMIT", quantity="1", limit_price="2800")
    r = client.patch(f"/api/orders/{o['id']}", json={"limit_price": "2850", "quantity": "2"}, headers=user)
    assert r.status_code == 200 and r.json()["limit_price"] == 2850 and r.json()["quantity"] == 2
    r = client.delete(f"/api/orders/{o['id']}", headers=user)
    assert r.json()["status"] == "CANCELLED"
    with SessionLocal() as db:
        actions = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity_id == o["id"],
                                                                         AuditLog.entity == "order"))]
    assert actions == ["SUBMITTED", "MODIFIED", "CANCELLED"]


def test_market_order_rejected_when_closed(client, user, prices, monkeypatch):
    prices.prices["AAPL"] = D(200)
    import app.engine.service as svc
    monkeypatch.setattr(svc, "session_open", lambda *_a, **_k: False)
    r = order(client, user, symbol="AAPL", side="BUY", order_type="MARKET", quantity="1")
    assert r["status"] == "REJECTED" and "closed" in r["reject_reason"]
    r = order(client, user, symbol="AAPL", side="BUY", order_type="LIMIT", quantity="1", limit_price="199")
    assert r["status"] == "WORKING"
    r = order(client, user, symbol="AAPL", side="BUY", order_type="LIMIT", quantity="1.5", limit_price="199")
    assert r["status"] == "REJECTED" and "whole shares" in r["reject_reason"]


def test_auth_required(client):
    assert client.get("/api/account/summary").status_code == 401
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongpass1"})
    assert r.status_code == 401


def test_weekend_limit_order_rests_on_last_close_but_cannot_fill(client, user, prices, monkeypatch):
    """Markets shut: a limit order may rest using Friday's close, but no fill happens on that old price."""
    import app.engine.service as svc
    prices.prices["AAPL"] = D(200)
    prices.as_of = datetime.now(timezone.utc) - timedelta(hours=40)
    monkeypatch.setattr(svc, "session_open", lambda *_a, **_k: False)
    r = order(client, user, symbol="AAPL", side="BUY", order_type="MARKET", quantity="1")
    assert r["status"] == "REJECTED" and "closed" in r["reject_reason"]
    r = order(client, user, symbol="AAPL", side="BUY", order_type="LIMIT", quantity="1", limit_price="204")
    assert r["status"] == "WORKING"
    # market opens but the quote is still old: the order must not fill
    monkeypatch.setattr(svc, "session_open", lambda *_a, **_k: True)
    import asyncio
    from app.worker import tick_orders
    asyncio.run(tick_orders())
    o = client.get("/api/orders?status=open", headers=user).json()
    assert [x["id"] for x in o] == [r["id"]]
    # fresh quote at the open: it fills
    prices.as_of = None
    asyncio.run(tick_orders())
    assert client.get(f"/api/orders?status=closed", headers=user).json()[0]["status"] in ("FILLED", "REJECTED")
    filled = [x for x in client.get("/api/orders", headers=user).json() if x["id"] == r["id"]][0]
    assert filled["status"] == "FILLED"
