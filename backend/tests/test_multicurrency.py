"""Trading UK (pence) and Indian (rupee) stocks from the USD account."""
from decimal import Decimal as D

import pytest

import app.engine.service as svc
from app.engine import fx


@pytest.fixture()
def open_markets(monkeypatch):
    monkeypatch.setattr(svc, "session_open", lambda *_a, **_k: True)


def order(client, h, **kw):
    r = client.post("/api/orders", json=kw, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def ledger(client, h):
    return client.get("/api/transactions?limit=50", headers=h).json()


def test_uk_buy_converts_pence_to_usd_with_stamp_duty(client, user, prices, open_markets):
    fx.reset_for_tests()
    prices.prices.update({"SHEL.L": D(2500), "GBPUSD=X": D("1.25"), "USDINR=X": D(88)})  # 2500p = £25
    o = order(client, user, symbol="SHEL.L", side="BUY", order_type="MARKET", quantity="100")
    assert o["status"] == "FILLED" and o["currency"] == "GBp"
    px = D(str(o["avg_fill_price"]))  # pence
    rate = D("1.25") / 100  # USD per penny
    tx = {t["type"]: D(str(t["amount"])) for t in ledger(client, user)}
    assert tx["TRADE"] == pytest.approx(-(100 * px * rate), abs=D("0.0001"))
    assert tx["COMMISSION"] == pytest.approx(-D("3.75"), abs=D("0.01"))            # £3 at 1.25
    assert tx["TAX"] == pytest.approx(-(100 * px * D("0.005") * rate), abs=D("0.02"))  # 0.5% stamp duty
    assert tx["FX_FEE"] == pytest.approx(-(100 * px * rate * D("0.0025")), abs=D("0.01"))
    s = client.get("/api/account/summary", headers=user).json()
    pos = s["positions"][0]
    assert pos["currency"] == "GBp" and pos["mark"] == 2500
    assert pos["market_value"] == pytest.approx(100 * 2500 * 0.0125, abs=0.01)  # USD
    assert s["cash"] == pytest.approx(100000 + float(sum(tx.values())), abs=0.01)
    assert s["equity"] == pytest.approx(s["cash"] + pos["market_value"], abs=1e-6)


def test_india_round_trip_pnl_includes_currency_move(client, user, prices, open_markets):
    fx.reset_for_tests()
    prices.prices.update({"TCS.NS": D(4000), "USDINR=X": D(80), "GBPUSD=X": D("1.25")})
    b = order(client, user, symbol="TCS.NS", side="BUY", order_type="MARKET", quantity="10")
    assert b["status"] == "FILLED"
    # price unchanged in rupees, but the rupee strengthens 80 -> 76 per dollar
    prices.prices.update({"TCS.NS": D(4000), "USDINR=X": D(76)})
    s = order(client, user, symbol="TCS.NS", side="SELL", order_type="MARKET", quantity="10")
    closed = client.get("/api/closed-positions", headers=user).json()[0]
    expected = 10 * (s["avg_fill_price"] / 76 - b["avg_fill_price"] / 80)
    assert closed["gross_pnl"] == pytest.approx(expected, abs=0.01) and closed["gross_pnl"] > 0
    assert closed["currency"] == "INR"
    tx = ledger(client, user)
    assert {"TAX", "FX_FEE", "COMMISSION", "TRADE"} <= {t["type"] for t in tx}
    s2 = client.get("/api/account/summary", headers=user).json()
    assert s2["positions"] == [] and s2["total_pnl"] == pytest.approx(s2["equity"] - 100000)


def test_no_fx_rate_means_no_trade(client, user, prices, open_markets):
    fx.reset_for_tests()
    prices.prices.update({"HSBA.L": D(900)})  # no GBPUSD quote available
    r = order(client, user, symbol="HSBA.L", side="BUY", order_type="MARKET", quantity="10")
    assert r["status"] == "REJECTED" and "exchange rate" in r["reject_reason"]


def test_costs_models():
    from app.engine.core import CostModel, trade_costs
    uk_etf = trade_costs("LSE", "etf", "BUY", D(100), D(800), "GBp", CostModel())
    assert uk_etf.taxes == 0  # UK ETFs have no stamp duty
    inr_sell = trade_costs("NSE", "equity", "SELL", D(10), D(1000), "INR", CostModel())
    assert inr_sell.taxes == D("10.00")  # STT 0.1%, no stamp duty on sells
