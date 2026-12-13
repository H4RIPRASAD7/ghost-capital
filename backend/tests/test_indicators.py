import numpy as np
import pandas as pd
import pytest

from app.analytics import indicators as ind

# Wilder RSI worked example (StockCharts "RSI" article). Their table shows 70.53 / 66.32 because it
# rounds the averages to 2dp before dividing; unrounded arithmetic gives 70.46 / 66.25.
CLOSES = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61,
          46.28, 46.28, 46.00]


def frame(n=120, seed=1):
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 1, n))
    h = c + rng.uniform(0.1, 1.5, n)
    lo = c - rng.uniform(0.1, 1.5, n)
    o = c + rng.normal(0, 0.3, n)
    v = rng.integers(1_000, 10_000, n).astype(float)
    idx = pd.date_range("2026-01-05", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"open": o, "high": np.maximum.reduce([h, o, c]), "low": np.minimum.reduce([lo, o, c]),
                         "close": c, "volume": v}, index=idx)


def test_rsi_matches_wilder_reference():
    r = ind.rsi(pd.Series(CLOSES), 14)
    d = np.diff(CLOSES)
    ag, al = np.clip(d[:14], 0, None).mean(), -np.clip(d[:14], None, 0).mean()
    assert r.iloc[14] == pytest.approx(100 - 100 / (1 + ag / al))
    assert r.iloc[14] == pytest.approx(70.53, abs=0.1)
    ag, al = (ag * 13 + max(d[14], 0)) / 14, (al * 13 + max(-d[14], 0)) / 14
    assert r.iloc[15] == pytest.approx(100 - 100 / (1 + ag / al))
    assert r.iloc[15] == pytest.approx(66.32, abs=0.1)
    assert r.iloc[:14].isna().all()


def test_sma_and_ema():
    s = pd.Series([1, 2, 3, 4, 5, 6], dtype=float)
    assert ind.sma(s, 3).tolist()[2:] == [2, 3, 4, 5]
    e = ind.ema(s, 3)
    assert e.iloc[2] == 2  # seeded with SMA
    assert e.iloc[3] == pytest.approx(0.5 * 4 + 0.5 * 2)


def test_bollinger_against_numpy():
    df = frame()
    b = ind.bollinger(df["close"], 20, 2)
    w = df["close"].iloc[-20:].to_numpy()
    assert b["middle"].iloc[-1] == pytest.approx(w.mean())
    assert b["upper"].iloc[-1] == pytest.approx(w.mean() + 2 * w.std(ddof=0))


def test_atr_against_loop():
    df = frame()
    tr = [df["high"].iloc[0] - df["low"].iloc[0]]
    for i in range(1, len(df)):
        h, l, pc = df["high"].iloc[i], df["low"].iloc[i], df["close"].iloc[i - 1]
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    a = np.mean(tr[:14])
    for x in tr[14:]:
        a = a + (x - a) / 14
    assert ind.atr(df, 14).iloc[-1] == pytest.approx(a)


def test_macd_identity_and_bounds():
    df = frame()
    m = ind.macd(df["close"])
    diff = ind.ema(df["close"], 12) - ind.ema(df["close"], 26)
    pd.testing.assert_series_equal(m["macd"], diff, check_names=False)
    assert (m["hist"].dropna() == (m["macd"] - m["signal"]).dropna()).all()
    s = ind.stochastic(df).dropna()
    assert ((s >= 0) & (s <= 100)).all().all()
    a = ind.adx(df).dropna()
    assert ((a >= 0) & (a <= 100)).all().all()


def test_obv_and_vwap():
    df = pd.DataFrame({"open": [1, 1, 1], "high": [2, 3, 3], "low": [1, 1, 2], "close": [1.5, 2.5, 2.0],
                       "volume": [100.0, 200.0, 50.0]}, index=pd.date_range("2026-01-05", periods=3, freq="h", tz="UTC"))
    assert ind.obv(df).tolist() == [0, 200, 150]
    tp = (df["high"] + df["low"] + df["close"]) / 3
    assert ind.vwap(df).iloc[-1] == pytest.approx((tp * df["volume"]).sum() / df["volume"].sum())
