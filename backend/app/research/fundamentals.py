"""Company fundamentals from Yahoo Finance (via yfinance). Every block carries source + period labels."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone

import pandas as pd

log = logging.getLogger(__name__)
SOURCE = "Yahoo Finance (yfinance)"

# Rows we show, in order, with the Yahoo row names that can hold them (names vary by company/version)
INCOME_ROWS = [
    ("Total Revenue", ["Total Revenue", "Operating Revenue"]),
    ("Cost of Revenue", ["Cost Of Revenue"]),
    ("Gross Profit", ["Gross Profit"]),
    ("Operating Expense", ["Operating Expense"]),
    ("Operating Income", ["Operating Income", "Total Operating Income As Reported"]),
    ("Pretax Income", ["Pretax Income"]),
    ("Tax Provision", ["Tax Provision"]),
    ("Net Income", ["Net Income", "Net Income Common Stockholders"]),
    ("EBITDA", ["EBITDA", "Normalized EBITDA"]),
    ("Diluted EPS", ["Diluted EPS"]),
    ("Basic EPS", ["Basic EPS"]),
    ("Diluted Shares", ["Diluted Average Shares"]),
]
BALANCE_ROWS = [
    ("Total Assets", ["Total Assets"]),
    ("Current Assets", ["Current Assets"]),
    ("Cash & Equivalents", ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
    ("Receivables", ["Receivables", "Accounts Receivable"]),
    ("Inventory", ["Inventory"]),
    ("Total Liabilities", ["Total Liabilities Net Minority Interest"]),
    ("Current Liabilities", ["Current Liabilities"]),
    ("Payables", ["Accounts Payable", "Payables"]),
    ("Total Debt", ["Total Debt"]),
    ("Shareholders' Equity", ["Stockholders Equity", "Common Stock Equity"]),
    ("Retained Earnings", ["Retained Earnings"]),
]
CASHFLOW_ROWS = [
    ("Operating Cash Flow", ["Operating Cash Flow"]),
    ("Capital Expenditure", ["Capital Expenditure"]),
    ("Free Cash Flow", ["Free Cash Flow"]),
    ("Dividends Paid", ["Cash Dividends Paid", "Common Stock Dividend Paid"]),
    ("Share Buybacks", ["Repurchase Of Capital Stock", "Common Stock Payments"]),
    ("Investing Cash Flow", ["Investing Cash Flow"]),
    ("Financing Cash Flow", ["Financing Cash Flow"]),
]

INFO_FIELDS = {
    "market_cap": "marketCap", "enterprise_value": "enterpriseValue", "pe": "trailingPE", "forward_pe": "forwardPE",
    "peg": "trailingPegRatio", "price_to_book": "priceToBook", "price_to_sales": "priceToSalesTrailing12Months",
    "ev_to_ebitda": "enterpriseToEbitda", "eps": "trailingEps", "forward_eps": "forwardEps",
    "revenue_growth": "revenueGrowth", "earnings_growth": "earningsGrowth", "gross_margin": "grossMargins",
    "operating_margin": "operatingMargins", "profit_margin": "profitMargins", "roe": "returnOnEquity",
    "roa": "returnOnAssets", "debt_to_equity": "debtToEquity", "current_ratio": "currentRatio",
    "quick_ratio": "quickRatio", "dividend_yield": "dividendYield", "payout_ratio": "payoutRatio",
    "free_cash_flow": "freeCashflow", "beta": "beta", "week52_high": "fiftyTwoWeekHigh", "week52_low": "fiftyTwoWeekLow",
    "avg_volume": "averageVolume", "shares_out": "sharesOutstanding",
    "target_mean": "targetMeanPrice", "target_high": "targetHighPrice", "target_low": "targetLowPrice",
    "recommendation": "recommendationKey", "analyst_count": "numberOfAnalystOpinions",
}


def clean(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else v
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return v if isinstance(v, str) else None


def dividend_yield_pct(info: dict) -> float | None:
    """Yahoo changed the unit of `dividendYield` between versions, so derive it from unambiguous fields."""
    rate, price = clean(info.get("dividendRate")), clean(info.get("currentPrice") or info.get("regularMarketPrice"))
    if rate is not None and price:
        return rate / price * 100
    t = clean(info.get("trailingAnnualDividendYield"))  # always a fraction
    return t * 100 if t is not None else None


def statement(df: pd.DataFrame | None, rows) -> dict:
    """Return {periods: [...], rows: [{label, values: [...], yoy: [...]}]} newest period first."""
    if df is None or df.empty:
        return {"periods": [], "rows": []}
    cols = list(df.columns)[:5]
    periods = [pd.Timestamp(c).date().isoformat() for c in cols]
    out = []
    for label, names in rows:
        name = next((n for n in names if n in df.index), None)
        if name is None:
            continue
        vals = [clean(df.loc[name, c]) for c in cols]
        yoy = []
        for i, v in enumerate(vals):
            prev = vals[i + 1] if i + 1 < len(vals) else None
            yoy.append((v / prev - 1) * 100 if v is not None and prev not in (None, 0) and prev > 0 else None)
        out.append({"label": label, "values": vals, "yoy_pct": yoy})
    return {"periods": periods, "rows": out}


def fetch(symbol: str) -> dict:
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = t.info or {}
    if not info or (info.get("quoteType") is None and info.get("longName") is None):
        raise LookupError(f"no fundamentals returned for {symbol}")

    def safe(fn):
        try:
            return fn()
        except Exception as e:
            log.info("fundamentals %s: %s", symbol, e)
            return None

    ann_inc, q_inc = safe(lambda: t.income_stmt), safe(lambda: t.quarterly_income_stmt)
    ann_bal, ann_cf = safe(lambda: t.balance_sheet), safe(lambda: t.cashflow)
    divs = safe(lambda: t.dividends)
    div_rows = []
    if divs is not None and len(divs):
        for ts, v in divs.tail(40).items():
            div_rows.append({"date": pd.Timestamp(ts).date().isoformat(), "amount": float(v)})
    stats = {k: clean(info.get(v)) for k, v in INFO_FIELDS.items()}
    stats["dividend_yield"] = dividend_yield_pct(info)
    for k in ("revenue_growth", "earnings_growth", "gross_margin", "operating_margin", "profit_margin", "roe", "roa",
              "payout_ratio"):
        if stats.get(k) is not None:
            stats[k] = stats[k] * 100  # Yahoo gives fractions; show percent
    return {
        "symbol": symbol, "source": SOURCE, "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "name": info.get("longName") or info.get("shortName"), "sector": info.get("sector"),
            "industry": info.get("industry"), "country": info.get("country"), "website": info.get("website"),
            "employees": info.get("fullTimeEmployees"), "summary": info.get("longBusinessSummary"),
            "currency": info.get("financialCurrency") or info.get("currency"), "exchange": info.get("exchange"),
            "fiscal_year_end": info.get("lastFiscalYearEnd"),
        },
        "stats": stats,
        "stats_note": "Ratios are Yahoo's trailing-twelve-month figures as of retrieval time.",
        "income_annual": statement(ann_inc, INCOME_ROWS),
        "income_quarterly": statement(q_inc, INCOME_ROWS),
        "balance_annual": statement(ann_bal, BALANCE_ROWS),
        "cashflow_annual": statement(ann_cf, CASHFLOW_ROWS),
        "dividends": div_rows,
    }
