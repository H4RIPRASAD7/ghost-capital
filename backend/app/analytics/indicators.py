"""Technical indicators. Standard textbook definitions; Wilder smoothing where the original uses it.

Every function takes a DataFrame with columns open/high/low/close/volume (float) and returns
Series/DataFrames aligned to the input index. Leading values without enough history are NaN.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(close: pd.Series, n: int = 20) -> pd.Series:
    return close.rolling(n, min_periods=n).mean()


def ema(close: pd.Series, n: int = 20) -> pd.Series:
    # Seeded with the SMA of the first n values, then alpha = 2/(n+1)
    alpha = 2 / (n + 1)
    out = pd.Series(np.nan, index=close.index, dtype=float)
    vals = close.to_numpy(dtype=float)
    if len(vals) < n:
        return out
    prev = vals[:n].mean()
    out.iloc[n - 1] = prev
    for i in range(n, len(vals)):
        prev = alpha * vals[i] + (1 - alpha) * prev
        out.iloc[i] = prev
    return out


def _wilder(series: pd.Series, n: int) -> pd.Series:
    """Wilder's smoothing: first value = simple mean of n, then prev + (x - prev)/n."""
    vals = series.to_numpy(dtype=float)
    out = np.full(len(vals), np.nan)
    valid = np.where(~np.isnan(vals))[0]
    if len(valid) < n:
        return pd.Series(out, index=series.index)
    start = valid[0]
    if start + n > len(vals):
        return pd.Series(out, index=series.index)
    prev = vals[start:start + n].mean()
    out[start + n - 1] = prev
    for i in range(start + n, len(vals)):
        prev = prev + (vals[i] - prev) / n
        out[i] = prev
    return pd.Series(out, index=series.index)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    gain = d.clip(lower=0)
    loss = -d.clip(upper=0)
    ag = _wilder(gain.iloc[1:], n).reindex(close.index)
    al = _wilder(loss.iloc[1:], n).reindex(close.index)
    rs = ag / al
    out = 100 - 100 / (1 + rs)
    out[(al == 0) & ag.notna()] = 100.0
    return out


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line.dropna(), signal).reindex(close.index)
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)  # population std, as in Bollinger's definition
    return pd.DataFrame({"upper": mid + k * sd, "middle": mid, "lower": mid - k * sd})


def true_range(df: pd.DataFrame) -> pd.Series:
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    tr.iloc[0] = df["high"].iloc[0] - df["low"].iloc[0]
    return tr


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return _wilder(true_range(df), n)


def stochastic(df: pd.DataFrame, k: int = 14, d: int = 3, smooth: int = 3) -> pd.DataFrame:
    ll = df["low"].rolling(k, min_periods=k).min()
    hh = df["high"].rolling(k, min_periods=k).max()
    raw = 100 * (df["close"] - ll) / (hh - ll).replace(0, np.nan)
    k_line = raw.rolling(smooth, min_periods=smooth).mean()  # slow %K
    return pd.DataFrame({"k": k_line, "d": k_line.rolling(d, min_periods=d).mean()})


def adx(df: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    tr = true_range(df)
    atr_ = _wilder(tr.iloc[1:], n).reindex(df.index)
    pdi = 100 * _wilder(plus_dm.iloc[1:], n).reindex(df.index) / atr_
    mdi = 100 * _wilder(minus_dm.iloc[1:], n).reindex(df.index) / atr_
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return pd.DataFrame({"adx": _wilder(dx, n), "plus_di": pdi, "minus_di": mdi})


def obv(df: pd.DataFrame) -> pd.Series:
    sign = np.sign(df["close"].diff()).fillna(0)
    return (sign * df["volume"]).cumsum()


def rel_volume(df: pd.DataFrame, n: int = 20) -> pd.Series:
    """Volume divided by the average volume of the previous n bars (excludes the current bar)."""
    avg = df["volume"].shift(1).rolling(n, min_periods=n).mean()
    return df["volume"] / avg.replace(0, np.nan)


def roc(close: pd.Series, n: int = 10) -> pd.Series:
    """Rate of change in percent over n bars."""
    return (close / close.shift(n) - 1) * 100


def vwap(df: pd.DataFrame, session_reset: bool = True) -> pd.Series:
    """VWAP with typical price. Resets each calendar day (UTC) for intraday bars."""
    tp = (df["high"] + df["low"] + df["close"]) / 3
    pv = tp * df["volume"]
    if session_reset and isinstance(df.index, pd.DatetimeIndex):
        key = df.index.normalize()
        return pv.groupby(key).cumsum() / df["volume"].groupby(key).cumsum().replace(0, np.nan)
    return pv.cumsum() / df["volume"].cumsum().replace(0, np.nan)


REGISTRY = {
    "SMA": {"pane": "price", "params": {"n": 20}},
    "EMA": {"pane": "price", "params": {"n": 50}},
    "BB": {"pane": "price", "params": {"n": 20, "k": 2}},
    "VWAP": {"pane": "price", "params": {}},
    "RSI": {"pane": "sub", "params": {"n": 14}},
    "MACD": {"pane": "sub", "params": {"fast": 12, "slow": 26, "signal": 9}},
    "ATR": {"pane": "sub", "params": {"n": 14}},
    "STOCH": {"pane": "sub", "params": {"k": 14, "d": 3, "smooth": 3}},
    "ADX": {"pane": "sub", "params": {"n": 14}},
    "OBV": {"pane": "sub", "params": {}},
    "RVOL": {"pane": "sub", "params": {"n": 20}},
}


def compute(name: str, df: pd.DataFrame, params: dict | None = None) -> dict[str, pd.Series]:
    p = {**REGISTRY[name]["params"], **(params or {})}
    c = df["close"]
    if name == "SMA":
        return {f"SMA {int(p['n'])}": sma(c, int(p["n"]))}
    if name == "EMA":
        return {f"EMA {int(p['n'])}": ema(c, int(p["n"]))}
    if name == "BB":
        b = bollinger(c, int(p["n"]), float(p["k"]))
        return {"BB upper": b["upper"], "BB mid": b["middle"], "BB lower": b["lower"]}
    if name == "VWAP":
        return {"VWAP": vwap(df)}
    if name == "RSI":
        return {"RSI": rsi(c, int(p["n"]))}
    if name == "MACD":
        m = macd(c, int(p["fast"]), int(p["slow"]), int(p["signal"]))
        return {"MACD": m["macd"], "Signal": m["signal"], "Hist": m["hist"]}
    if name == "ATR":
        return {"ATR": atr(df, int(p["n"]))}
    if name == "STOCH":
        s = stochastic(df, int(p["k"]), int(p["d"]), int(p["smooth"]))
        return {"%K": s["k"], "%D": s["d"]}
    if name == "ADX":
        a = adx(df, int(p["n"]))
        return {"ADX": a["adx"], "+DI": a["plus_di"], "-DI": a["minus_di"]}
    if name == "OBV":
        return {"OBV": obv(df)}
    if name == "RVOL":
        return {"RVOL": rel_volume(df, int(p["n"]))}
    raise KeyError(name)


def bars_to_frame(bars: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(bars)
    df.index = pd.to_datetime(df["time"], unit="s", utc=True)
    return df[["time", "open", "high", "low", "close", "volume"]].astype(float)
