"""Market playbook research: backtest every candidate strategy on each market's basket with real daily data.

Run from the project root with the backend's Python:
    backend/.venv/Scripts/python scripts/playbook_backtest.py      (Windows)
Writes scripts/playbook_results.json. Uses the same strategy code, simulator, costs (commission, stamp duty, STT,
FX fee) and data cleaning as the app. Selection: rank on 2016-2022, then check on 2023-2026.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pandas as pd  # noqa: E402

from app.algo import strategies as strat  # noqa: E402
from app.analytics import backtest, indicators as ind  # noqa: E402
from app.engine import core  # noqa: E402
from app.market.providers import YahooProvider  # noqa: E402
from app.market.universe import UNIVERSE  # noqa: E402

CANDIDATES = {
    "tf200": ("trend_filter", {}, 4), "tf100": ("trend_filter", {"sma_n": 100}, 4), "gc": ("golden_cross", {}, 4),
    "rsi2": ("rsi2", {}, 4), "ibs": ("ibs", {}, 4), "tsm6": ("ts_momentum", {}, 4),
    "tsm12": ("ts_momentum", {"lookback": 252, "confirm": 0}, 4), "sq": ("squeeze", {}, 3), "hi52": ("near_high", {}, 4),
    "turtle": ("breakout", {"lookback": 55, "exit_lookback": 20, "atr_buffer": 0, "rvol_min": 0}, 4),
    "don20": ("breakout", {"lookback": 20, "exit_lookback": 10, "atr_buffer": 0, "rvol_min": 0}, 3),
    "ema": ("trend", {"fast": 20, "slow": 50, "adx_min": 0}, 4), "mr": ("mean_reversion", {}, 3), "mom": ("momentum", {}, 3),
    "hold": ("buy_hold", {}, 8),
}
MARKETS = {
    "us": ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM"],
    "uk": ["ISF.L", "SHEL.L", "AZN.L", "HSBA.L", "ULVR.L", "BP.L", "GSK.L", "RIO.L"],
    "in": ["NIFTYBEES.NS", "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS"],
    "crypto": ["BTC-USD", "ETH-USD", "SOL-USD"],
}
PERIODS = {"is": ("2016-01-01", "2022-12-31"), "oos": ("2023-01-01", "2026-12-14")}
FX_FEE = 0.0025  # 25 bps, the app's default conversion fee
META = {u[0]: {"asset_class": u[2], "currency": u[4], "market": u[6]} for u in UNIVERSE}


def ts(d: str) -> float:
    return datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()


def main():
    yahoo = YahooProvider()
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "periods": PERIODS, "rows": []}
    for mk, syms in MARKETS.items():
        for sy in syms:
            m = META[sy]
            for attempt in range(3):
                try:
                    bars = yahoo.history_range(sy, "1d", "2015-01-01", "2026-12-15")
                    break
                except Exception as e:  # noqa: BLE001
                    print("retry", sy, e, flush=True)
                    time.sleep(3)
            else:
                continue
            df_all = ind.bars_to_frame(bars)
            print(mk, sy, len(df_all), "bars", flush=True)
            for ck, (key, params, stop) in CANDIDATES.items():
                sig_all = strat.compute(key, df_all, params)
                for pk, (a, b) in PERIODS.items():
                    keep = df_all["time"] <= ts(b) + 86400
                    df, sig = df_all[keep], sig_all[keep]
                    start = int((df["time"] < ts(a)).sum())
                    if len(df) - start < 120:
                        continue
                    cfg = {"initial_capital": backtest.local_capital(100000, m["currency"]), "interval": "1d",
                           "sizing": {"mode": "pct_equity", "value": 100}, "stop": {"type": "atr", "value": stop},
                           "target": None, "fx_fee_rate": FX_FEE}
                    r = backtest.simulate(df, sig["long_entry"], sig["long_exit"], sig["short_entry"] & False,
                                          sig["short_exit"] & False, cfg, m["asset_class"], core.CostModel(),
                                          atr=sig["atr"], market=m["market"], currency=m["currency"], start_index=start)
                    s = r["stats"]
                    years = (df["time"].iloc[-1] - df["time"].iloc[start]) / 86400 / 365.25
                    bh = s.get("buy_hold_return_pct") or 0
                    out["rows"].append({"mk": mk, "sy": sy, "ck": ck, "pk": pk, "years": round(years, 2),
                                        "ret": s.get("total_return_pct"), "cagr": s.get("cagr_pct"),
                                        "bh": bh, "bh_cagr": ((1 + bh / 100) ** (1 / years) - 1) * 100 if years > 0.5 else None,
                                        "dd": s.get("max_drawdown_pct"), "sh": s.get("sharpe"), "n": s.get("trades"),
                                        "w": s.get("win_rate"), "tim": s.get("time_in_market_pct")})
    path = ROOT / "scripts" / "playbook_results.json"
    path.write_text(json.dumps(out))
    print("DONE", len(out["rows"]), "rows ->", path, flush=True)


if __name__ == "__main__":
    main()
