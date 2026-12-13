import math

import numpy as np
import pandas as pd
import pytest

from app.analytics import backtest, risk
from app.research import news, screener
from app.research.fundamentals import dividend_yield_pct, statement


# ---------------- risk ----------------
def test_drawdown_and_ratios():
    eq = pd.Series([100, 110, 99, 120, 90, 130.0])
    assert risk.max_drawdown(eq) == pytest.approx((90 / 120 - 1) * 100)
    r = pd.Series([0.01, -0.02, 0.015, 0.0, 0.005])
    assert risk.sharpe(r) == pytest.approx(r.mean() / r.std(ddof=1) * math.sqrt(252))
    down = np.sqrt((np.minimum(r, 0) ** 2).mean())
    assert risk.sortino(r) == pytest.approx(r.mean() / down * math.sqrt(252))


def test_trade_stats():
    s = risk.trade_stats([100, -50, 200, -50, -25, 75])
    assert s["trades"] == 6 and s["wins"] == 3 and s["win_rate"] == pytest.approx(50)
    assert s["profit_factor"] == pytest.approx(375 / 125)
    assert s["expectancy"] == pytest.approx(250 / 6)
    assert s["payoff_ratio"] == pytest.approx(125 / (125 / 3))
    assert s["max_consecutive_losses"] == 2 and s["max_consecutive_wins"] == 1


def test_var_historical_and_parametric():
    rng = np.random.default_rng(0)
    pnl = pd.Series(rng.normal(0, 1000, 5000))
    v = risk.value_at_risk(pnl, 0.95)
    assert v["historical_var"] == pytest.approx(1645, rel=0.05)
    assert v["parametric_var"] == pytest.approx(1645, rel=0.05)
    assert v["expected_shortfall"] > v["historical_var"]


def test_portfolio_pnl_series():
    r = pd.DataFrame({"A": [0.01, -0.02], "B": [0.0, 0.05]})
    assert risk.portfolio_pnl_series({"A": 1000, "B": -500}, r).tolist() == pytest.approx([10, -45])


# ---------------- backtest ----------------
def bars_from_closes(closes, opens=None):
    t0 = 1_700_000_000
    opens = opens or closes
    return [{"time": t0 + i * 86400, "open": o, "high": max(o, c) + 0.5, "low": min(o, c) - 0.5, "close": c,
             "volume": 1e6} for i, (o, c) in enumerate(zip(opens, closes))]


def test_backtest_fills_next_open_no_lookahead():
    closes = [100.0] * 40 + [110.0] + [111.0] * 10
    opens = [100.0] * 41 + [120.0] + [111.0] * 9  # bar 41 opens at 120: entry must pay that, not the 110 close
    rules = {"direction": "long", "entry": {"conditions": [{"left": {"price": "close"}, "op": ">", "right": {"value": 105}}]},
             "exit": {"conditions": []}, "sizing": {"mode": "fixed_qty", "value": 10}, "initial_capital": 10000}
    res = backtest.run(bars_from_closes(closes, opens), rules)
    op = res["open_position"]
    assert op is not None
    assert op["entry_time"] == 1_700_000_000 + 41 * 86400
    assert op["entry_price"] == pytest.approx(120 * (1 + (2 + 2) / 10000))  # half of 4bps spread + 2bps slippage


def test_backtest_stop_loss_and_costs():
    closes = [100.0] * 35 + [101.0, 102.0, 90.0, 90.0, 90.0]
    rules = {"entry": {"conditions": [{"left": {"price": "close"}, "op": "crosses_above", "right": {"value": 100.5}}]},
             "stop_loss_pct": 5, "sizing": {"mode": "fixed_qty", "value": 10}, "initial_capital": 10000}
    res = backtest.run(bars_from_closes(closes), rules)
    assert res["stats"]["trades"] == 1
    tr = res["trades"][0]
    assert tr["exit_reason"] == "stop-loss" and tr["pnl"] < 0
    # equity reconciles: capital + sum(pnl) == final equity when flat
    assert res["stats"]["final_equity"] == pytest.approx(10000 + tr["pnl"])


def test_backtest_indicator_rules_and_errors():
    rng = np.random.default_rng(3)
    closes = list(100 + np.cumsum(rng.normal(0, 1, 300)))
    rules = {"entry": {"conditions": [{"left": {"ind": "SMA", "params": {"n": 10}}, "op": "crosses_above",
                                       "right": {"ind": "SMA", "params": {"n": 30}}}]},
             "exit": {"conditions": [{"left": {"ind": "RSI"}, "op": ">", "right": {"value": 70}}]},
             "take_profit_pct": 8, "stop_loss_pct": 4}
    res = backtest.run(bars_from_closes(closes), rules)
    assert len(res["equity_curve"]) == 300 and res["stats"]["bars"] == 300
    with pytest.raises(backtest.RuleError):
        backtest.run(bars_from_closes(closes), {"entry": {"conditions": [{"left": {"ind": "NOPE"}, "op": ">", "right": {"value": 1}}]}})


# ---------------- research helpers ----------------
def test_screener_filters_and_technicals():
    row = {"pe": 15.0, "roe": 22.0, "above_sma50": True, "macd_cross": "bull"}
    assert screener.passes(row, [{"field": "pe", "op": "<", "value": 20}, {"field": "roe", "op": ">", "value": 15}])
    assert not screener.passes(row, [{"field": "dividend_yield", "op": ">", "value": 1}])  # missing never passes
    assert screener.passes(row, [{"field": "above_sma50", "op": "=", "value": "true"}])
    assert screener.passes(row, [{"field": "macd_cross", "op": "=", "value": "bull"}])
    t = screener.technicals(bars_from_closes(list(np.linspace(50, 100, 260))))
    assert t["above_sma200"] is True and t["pct_from_52w_high"] <= 0 and t["rsi14"] > 50


def test_dividend_yield_units_and_statements():
    assert dividend_yield_pct({"dividendRate": 1.0, "currentPrice": 200}) == pytest.approx(0.5)
    assert dividend_yield_pct({"trailingAnnualDividendYield": 0.02}) == pytest.approx(2.0)
    df = pd.DataFrame({pd.Timestamp("2025-12-31"): [120.0, 12.0], pd.Timestamp("2024-12-31"): [100.0, 10.0]},
                      index=["Total Revenue", "Net Income"])
    s = statement(df, [("Total Revenue", ["Total Revenue"]), ("Net Income", ["Net Income"])])
    assert s["periods"] == ["2025-12-31", "2024-12-31"] and s["rows"][0]["yoy_pct"][0] == pytest.approx(20)


def test_news_normalise_both_shapes():
    new = {"id": "x", "content": {"title": "Apple beats estimates as iPhone sales surge", "pubDate": "2026-12-11T10:00:00Z",
                                  "provider": {"displayName": "Reuters"}, "canonicalUrl": {"url": "https://example.com/a"}}}
    old = {"uuid": "y", "title": "Fed warns of recession risk", "publisher": "AP", "link": "https://example.com/b",
           "providerPublishTime": 1797000000}
    a, b = news.normalise(new), news.normalise(old)
    assert a["sentiment"]["label"] == "positive" and "earnings" not in a["topics"]
    assert b["sentiment"]["label"] == "negative" and "central_bank" in b["topics"]
    assert "model output" in a["sentiment"]["method"]


def test_yahoo_quote_accepts_any_timestamp_format():
    from app.market.providers import YahooProvider
    for ts in (1797000000, pd.Timestamp("2026-12-11 16:00", tz="America/New_York"), "2026-12-11T21:00:00Z"):
        q = YahooProvider()._parse("AAPL", None, {"regularMarketPrice": 250.5, "regularMarketTime": ts, "chartPreviousClose": 248})
        assert q.status == "DELAYED" and q.as_of is not None and q.as_of.tzinfo is not None
