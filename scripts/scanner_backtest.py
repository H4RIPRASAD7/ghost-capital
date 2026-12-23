"""Scanner robot research: backtest the scanner on each market's full list with real daily data.

Run from the project root with the backend's Python (or double-click scripts\\run_scanner_backtest.bat):
    backend/.venv/Scripts/python scripts/scanner_backtest.py
Writes scripts/scanner_results.json and scripts/scanner_bars_*.json (cached prices, so a re-run is quick).
Grid: holdings 3/5/8 x lookback 6 or 12 months x market check on/off. Ranked on 2016-2022, checked on 2023-2026.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.analytics import backtest, scanner_bt  # noqa: E402
from app.market.providers import YahooProvider  # noqa: E402
from app.market.scan_lists import MARKET_OF, scan_symbols  # noqa: E402

PERIODS = {"is": ("2016-01-01", "2022-12-31"), "oos": ("2023-01-01", "2026-12-22")}
GRID = [{"top_n": n, "lookback": lb, "skip": 21, "regime": rg}
        for n in (3, 5, 8) for lb in (126, 252) for rg in (1, 0)]
FX_FEE = 0.0025


def load(mk: str) -> dict:
    cache = ROOT / "scripts" / f"scanner_bars_{mk}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    yahoo, out = YahooProvider(), {}
    for sym in scan_symbols(mk):
        for attempt in range(3):
            try:
                out[sym] = yahoo.history_range(sym, "1d", "2014-06-01", "2026-12-23")
                break
            except Exception as e:  # noqa: BLE001
                print("retry", sym, e, flush=True)
                time.sleep(3)
        print(mk, sym, len(out.get(sym, [])), "bars", flush=True)
        time.sleep(0.2)
    cache.write_text(json.dumps(out))
    return out


def main():
    res = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "periods": PERIODS, "markets": {}}
    for mk in ("us", "uk", "in"):
        bars = load(mk)
        ccy, _region, exch, _hours = MARKET_OF[mk]
        index = scan_symbols(mk)[0]
        missing = [s for s, b in bars.items() if len(b) < 260]
        rows = []
        for g in GRID:
            row = {"params": g}
            for pk, (a, b) in PERIODS.items():
                try:
                    r = scanner_bt.run(bars, index, g, a, b, backtest.local_capital(100000, ccy), exch, ccy, FX_FEE)
                    row[pk] = r["stats"]
                    if pk == "oos":
                        row["holding_now"] = r["holding_now"]
                        row["recent_trades"] = r["trades"][-8:]
                except Exception as e:  # noqa: BLE001
                    row[pk] = {"error": str(e)}
            rows.append(row)
            print(mk, g, {k: (row[k].get("cagr_pct"), row[k].get("sharpe")) for k in PERIODS}, flush=True)
        res["markets"][mk] = {"index": index, "symbols": len(bars), "short_history": missing, "rows": rows}
    (ROOT / "scripts" / "scanner_results.json").write_text(json.dumps(res, indent=1, default=float))
    print("done", flush=True)


if __name__ == "__main__":
    main()
