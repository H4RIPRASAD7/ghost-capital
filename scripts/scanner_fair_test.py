"""Fair test for the scanner robots: compares each setting with the index fund, an equal-weight hold of the
whole list, and the same rules picking companies at random. Usage: python scripts/scanner_fair_test.py us|uk|in
(after scripts/scanner_backtest.py has cached the prices). Results feed scripts/scanner_fair_results.json."""
import json, sys, math
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "backend"))
import numpy as np, pandas as pd
from app.analytics import scanner_bt, backtest, risk
from app.algo import scanner as sc
from app.market.scan_lists import MARKET_OF, scan_symbols
from pathlib import Path
U=str(Path(__file__).resolve().parent)+"/"
PER={"is":("2016-01-01","2022-12-31"),"oos":("2023-01-01","2026-12-22")}
GRID=[{"top_n":n,"lookback":lb,"skip":21,"regime":rg} for n in (3,5,8) for lb in (126,252) for rg in (1,0)]
mk=sys.argv[1]
bars=json.load(open(U+f"scanner_bars_{mk}.json"))
ccy,_r,exch,_h=MARKET_OF[mk]; idx=scan_symbols(mk)[0]; cap=backtest.local_capital(100000, ccy)
orig=sc.factors
def run(p, a, b, seed=None):
    if seed is not None:
        rng=np.random.default_rng(seed)
        def rf(closes, pp):
            mom, elig = orig(closes, pp)
            return pd.DataFrame(rng.random(mom.shape), index=mom.index, columns=mom.columns).where(mom.notna()), elig
        sc.factors=rf
    try:
        return scanner_bt.run(bars, idx, p, a, b, cap, exch, ccy, 0.0025)["stats"]
    finally:
        sc.factors=orig
def ew(a,b):
    f=scanner_bt.frames(bars); c=f["close"]; dates=c[idx].dropna().index; c=c.reindex(dates).ffill()
    w=c[(c.index>=a)&(c.index<=b)].drop(columns=[idx]); w=w.loc[:, w.iloc[0].notna()]
    eq=(w/w.iloc[0]).mean(axis=1)
    yrs=(eq.index[-1]-eq.index[0]).days/365.25
    return {"cagr_pct": (eq.iloc[-1]**(1/yrs)-1)*100, "sharpe": risk.sharpe(eq.pct_change().dropna()), "max_drawdown_pct": risk.max_drawdown(eq), "n": w.shape[1]}
out={"market":mk,"ew":{k:ew(*v) for k,v in PER.items()},"rows":[]}
for g in GRID:
    row={"params":g}
    for k,(a,b) in PER.items(): row[k]=run(g,a,b)
    out["rows"].append(row)
# random-pick control for every config, 8 seeds, both periods
for row in out["rows"]:
    for k,(a,b) in PER.items():
        rs=[run(row["params"],a,b,seed=s) for s in range(8)]
        row[k+"_rand_cagr"]=float(np.mean([r["cagr_pct"] for r in rs])); row[k+"_rand_sharpe"]=float(np.mean([r["sharpe"] or 0 for r in rs]))
    print(mk, row["params"], "IS %.1f%% (rand %.1f) S %.2f (rand %.2f) | OOS %.1f%% (rand %.1f) S %.2f (rand %.2f)"%(
        row["is"]["cagr_pct"],row["is_rand_cagr"],row["is"]["sharpe"],row["is_rand_sharpe"],row["oos"]["cagr_pct"],row["oos_rand_cagr"],row["oos"]["sharpe"],row["oos_rand_sharpe"]), flush=True)
print(mk,"EW list hold", {k:(round(v["cagr_pct"],1), round(v["sharpe"],2), round(v["max_drawdown_pct"],0)) for k,v in out["ew"].items()})
json.dump(out, open(U+f"scanner_fair_{mk}.json","w"), default=float)
