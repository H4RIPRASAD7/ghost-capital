from decimal import Decimal as D

import pytest

from app.engine import core
from app.engine.core import AccountState, Book, CostModel

CM = CostModel()


def test_open_add_long_weighted_average():
    r = core.apply_fill(D(0), D(0), "BUY", D(10), D(100))
    assert (r.new_qty, r.new_avg, r.cash_delta) == (D(10), D(100), D(-1000))
    r = core.apply_fill(D(10), D(100), "BUY", D(30), D(120))
    assert r.new_qty == 40 and r.new_avg == D(115)  # (10*100 + 30*120) / 40


def test_partial_close_keeps_average_and_realises():
    r = core.apply_fill(D(40), D(115), "SELL", D(15), D(130))
    assert r.new_qty == 25 and r.new_avg == D(115)
    assert r.closed_qty == 15 and r.realized_gross == D(225)  # (130-115)*15
    assert r.cash_delta == D(1950)


def test_full_close_and_flip_to_short():
    r = core.apply_fill(D(10), D(50), "SELL", D(10), D(45))
    assert r.new_qty == 0 and r.realized_gross == D(-50)
    r = core.apply_fill(D(10), D(50), "SELL", D(25), D(60))
    assert r.closed_qty == 10 and r.realized_gross == D(100)
    assert r.new_qty == -15 and r.new_avg == D(60)


def test_short_cover_pnl_sign():
    r = core.apply_fill(D(-20), D(80), "BUY", D(20), D(70))
    assert r.new_qty == 0 and r.realized_gross == D(200)  # short profits when price falls
    r = core.apply_fill(D(-20), D(80), "BUY", D(5), D(90))
    assert r.realized_gross == D(-50) and r.new_qty == -15 and r.new_avg == D(80)


def test_fill_price_buys_ask_sells_bid_with_slippage():
    b = Book(D("99.98"), D("100.02"), False)
    assert core.fill_price("BUY", b, D(10)) == D("100.1200")  # 100.02 * 1.001
    assert core.fill_price("SELL", b, D(10)) == D("99.8800")


def test_limit_never_fills_through_limit():
    b = Book(D("99.98"), D("100.02"), False)
    assert core.fill_price("BUY", b, D(10), limit=D("100.00")) is None  # ask above limit: not marketable
    assert core.fill_price("BUY", b, D(10), limit=D("100.05")) == D("100.05")  # slippage capped at limit
    assert core.fill_price("SELL", b, D(10), limit=D("99.95")) == D("99.95")
    assert core.fill_price("SELL", b, D(10), limit=D("100.00")) is None


def test_modelled_spread_when_feed_has_no_book():
    b = core.effective_book(D(100), None, None, "equity")
    assert b.modelled and b.bid == D("99.98") and b.ask == D("100.02")
    real = core.effective_book(D(100), D("99.9"), D("100.1"), "equity")
    assert not real.modelled and real.bid == D("99.9")
    bad = core.effective_book(D(100), D(90), D(110), "equity")  # 20% spread is not believable
    assert bad.modelled


def test_commission_rules():
    assert core.commission("equity", D(10), D(100), CM) == D("1.00")      # minimum
    assert core.commission("equity", D(1000), D(50), CM) == D("5.00")     # per share
    assert core.commission("equity", D(10000), D("0.05"), CM) == D("5.00")  # capped at 1% of $500
    assert core.commission("crypto", D("0.5"), D(60000), CM) == D("30.00")  # 0.10%


def test_trailing_stop_ratchets_one_way():
    a = core.update_trail_anchor("SELL", None, Book(D(100), D(100.1), True))
    a = core.update_trail_anchor("SELL", a, Book(D(105), D(105.1), True))
    a = core.update_trail_anchor("SELL", a, Book(D(103), D(103.1), True))
    assert a == D(105)
    assert core.trailing_stop_level("SELL", a, D(2), None) == D(103)
    assert core.trailing_stop_level("SELL", a, None, D(10)) == D("94.5")
    assert core.stop_triggered("SELL", D(103), Book(D(103), D("103.1"), True))
    assert not core.stop_triggered("SELL", D(103), Book(D("103.01"), D("103.1"), True))


def test_buying_power_cash_and_margin():
    s = AccountState(cash=D(50000), long_value=D(50000), short_value=D(0))
    assert core.buying_power(s, False, D(10000)) == D(40000)
    # Reg T: excess = 100k equity - 0.5*50k = 75k -> BP 150k
    assert core.buying_power(s, True, D(0)) == D(150000)
    short = AccountState(cash=D(150000), long_value=D(0), short_value=D(50000))
    assert short.equity == D(100000)
    assert core.buying_power(short, True, D(0)) == D(150000)


def test_liquidity_cap_partial_fills():
    # 3.9M shares/day -> 10k/min -> 10% participation = 1000 per tick
    assert core.max_fill_qty(D(5000), D(3900000), "equity", CM) == D(1000)
    assert core.max_fill_qty(D(300), D(3900000), "equity", CM) == D(300)
    assert core.max_fill_qty(D(300), None, "equity", CM) == D(300)


def test_slippage_grows_with_size_and_caps():
    small = core.slippage_bps(D(10), D(3900000), "equity", CM)
    big = core.slippage_bps(D(100000), D(3900000), "equity", CM)
    assert small < big <= CM.slippage_bps + core.MAX_IMPACT_BPS


def test_price_validation():
    with pytest.raises(core.OrderError):
        core.validate_prices("LIMIT", "BUY", D(100), None, None, None, None)
    with pytest.raises(core.OrderError):
        core.validate_prices("LIMIT", "BUY", D(100), D(10), None, None, None)  # fat finger
    with pytest.raises(core.OrderError):
        core.validate_prices("TRAILING_STOP", "SELL", D(100), None, None, D(1), D(1))
    core.validate_prices("STOP_LIMIT", "SELL", D(100), D(94), D(95), None, None)


def test_clean_bars_repairs_free_data_glitches():
    from app.market.providers import clean_bars
    bars = [{"time": i, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1} for i in range(6)]
    bars[2] = {"time": 2, "open": 10.0, "high": 10.2, "low": 9.9, "close": 10.1, "volume": 1}  # unadjusted split, one day
    bars[4] = {"time": 4, "open": 100.0, "high": 101.0, "low": 70.0, "close": 100.5, "volume": 1}  # impossible wick
    out = clean_bars(bars, "NIFTYBEES.NS")
    assert [b["time"] for b in out] == [0, 1, 3, 4, 5]
    assert out[3]["low"] == 100.0
    crypto = clean_bars(bars, "BTC-USD")
    assert next(b for b in crypto if b["time"] == 4)["low"] == 70.0  # crypto wicks are kept
    patch = [dict(b) for b in bars[:2]] + [dict(b, close=12.0, open=12.0, high=12.5, low=11.5) for b in bars[2:5]] \
        + [dict(bars[5], time=t) for t in (5, 6)]
    assert [b["time"] for b in clean_bars(patch, "NIFTYBEES.NS")] == [0, 1, 5, 6]  # a 3-day glitch patch
    # a genuine, lasting drop is left alone
    real = [dict(b, close=100.0) for b in bars[:3]] + [dict(b, close=60.0, open=60.0, high=61.0, low=59.0) for b in bars[3:]]
    assert len(clean_bars(real, "X")) == 6


def test_daily_backup_keeps_the_newest_copies(tmp_path, monkeypatch):
    import sqlite3
    from app import db as dbmod
    src = tmp_path / "paper_terminal.db"
    sqlite3.connect(src).execute("create table t (x int)")
    from sqlalchemy import create_engine
    monkeypatch.setattr(dbmod, "engine", create_engine(f"sqlite:///{src}"))
    monkeypatch.setattr(dbmod.settings, "database_url", f"sqlite:///{src}")
    folder = tmp_path / "backups"
    folder.mkdir()
    for d in range(1, 20):  # 19 older copies
        (folder / f"paper_terminal-2026-01-{d:02d}.db").write_text("x")
    out = dbmod.daily_backup(keep=14)
    assert out and out.endswith(".db")
    assert len(list(folder.glob("paper_terminal-*.db"))) == 14
    assert dbmod.daily_backup(keep=14) is None  # already done today


def test_next_market_open_and_close():
    from datetime import datetime, timezone
    from app.market.hours import next_change
    # Saturday 12:00 UTC -> London next opens Monday 08:00 (UTC in winter)
    sat = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    assert next_change("LSE", sat) == datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
    # Tuesday 15:00 UTC: New York is open (10:00 ET) -> closes 21:00 UTC
    tue = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)
    assert next_change("NYSE", tue) == datetime(2026, 12, 15, 21, 0, tzinfo=timezone.utc)
    # Christmas Day is skipped for New York
    thu = datetime(2026, 12, 24, 22, 0, tzinfo=timezone.utc)
    assert next_change("NYSE", thu) == datetime(2026, 12, 28, 14, 30, tzinfo=timezone.utc)


def test_history_retries_then_falls_back_to_recent_real_bars():
    import asyncio
    from app.market.service import MarketService
    ms = MarketService()
    ms.retry_delay = 0
    good = [{"time": 1, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    calls = {"n": 0}
    seq = [good, [], [], [], good]
    def fake(symbol, interval):
        calls["n"] += 1
        return seq.pop(0)
    ms.yahoo.history = fake
    r1 = asyncio.run(ms.get_history("X", "1d", max_age=0))
    assert r1["bars"] == good and not r1.get("stale_cache")
    # provider now fails twice: the retry is used, then the last good bars come back labelled
    r2 = asyncio.run(ms.get_history("X", "1d", max_age=0))
    assert r2["bars"] == good and r2["stale_cache"] and "provider unavailable" in r2["note"]
    assert calls["n"] == 3
    # one failure then success on the retry: fresh bars, no label
    r3 = asyncio.run(ms.get_history("X", "1d", max_age=0))
    assert r3["bars"] == good and not r3.get("stale_cache")
    assert calls["n"] == 5
