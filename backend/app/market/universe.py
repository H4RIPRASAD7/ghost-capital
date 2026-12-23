"""Seed instrument universe. Symbols are Yahoo Finance tickers.

tradable=True for instruments the engine can settle: USD, UK (GBp/GBP) and Indian (INR) stocks/ETFs
and USD crypto. Non-USD trades convert to/from the USD account at the live FX rate.
Indices and FX pairs are view-only (trade SPY/QQQ/ISF.L/NIFTYBEES.NS instead).
"""

# symbol, name, asset_class, exchange, currency, region, market_hours, tradable, sector
UNIVERSE: list[tuple] = [
    # Indices
    ("^GSPC", "S&P 500", "index", "SNP", "USD", "US", "NYSE", False, None),
    ("^IXIC", "NASDAQ Composite", "index", "NASDAQ", "USD", "US", "NYSE", False, None),
    ("^DJI", "Dow Jones Industrial Average", "index", "DJI", "USD", "US", "NYSE", False, None),
    ("^NDX", "NASDAQ 100", "index", "NASDAQ", "USD", "US", "NYSE", False, None),
    ("^FTSE", "FTSE 100", "index", "FTSE", "GBP", "UK", "LSE", False, None),
    ("^GDAXI", "DAX", "index", "XETRA", "EUR", "EU", "XETRA", False, None),
    ("^NSEI", "NIFTY 50", "index", "NSE", "INR", "IN", "NSE", False, None),
    ("^BSESN", "S&P BSE SENSEX", "index", "BSE", "INR", "IN", "NSE", False, None),
    ("^N225", "Nikkei 225", "index", "OSA", "JPY", "JP", "TSE", False, None),
    ("^VIX", "CBOE Volatility Index", "index", "CBOE", "USD", "US", "NYSE", False, None),
    # Commodities (front-month futures)
    ("GC=F", "Gold Futures", "commodity", "COMEX", "USD", "GLOBAL", "FX", False, None),
    ("SI=F", "Silver Futures", "commodity", "COMEX", "USD", "GLOBAL", "FX", False, None),
    ("CL=F", "WTI Crude Oil Futures", "commodity", "NYMEX", "USD", "GLOBAL", "FX", False, None),
    ("BZ=F", "Brent Crude Oil Futures", "commodity", "NYMEX", "USD", "GLOBAL", "FX", False, None),
    # Crypto
    ("BTC-USD", "Bitcoin", "crypto", "CCC", "USD", "GLOBAL", "24x7", True, None),
    ("ETH-USD", "Ethereum", "crypto", "CCC", "USD", "GLOBAL", "24x7", True, None),
    ("SOL-USD", "Solana", "crypto", "CCC", "USD", "GLOBAL", "24x7", True, None),
    # FX
    ("EURUSD=X", "EUR/USD", "fx", "CCY", "USD", "GLOBAL", "FX", False, None),
    ("GBPUSD=X", "GBP/USD", "fx", "CCY", "USD", "GLOBAL", "FX", False, None),
    ("USDJPY=X", "USD/JPY", "fx", "CCY", "JPY", "GLOBAL", "FX", False, None),
    ("USDINR=X", "USD/INR", "fx", "CCY", "INR", "GLOBAL", "FX", False, None),
    ("USDCHF=X", "USD/CHF", "fx", "CCY", "CHF", "GLOBAL", "FX", False, None),
    ("AUDUSD=X", "AUD/USD", "fx", "CCY", "USD", "GLOBAL", "FX", False, None),
    ("USDCAD=X", "USD/CAD", "fx", "CCY", "CAD", "GLOBAL", "FX", False, None),
    # US ETFs (benchmarks + sector SPDRs)
    ("SPY", "SPDR S&P 500 ETF", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Broad Market"),
    ("QQQ", "Invesco QQQ Trust", "etf", "NASDAQ", "USD", "US", "NYSE", True, "Broad Market"),
    ("DIA", "SPDR Dow Jones ETF", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Broad Market"),
    ("IWM", "iShares Russell 2000 ETF", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Broad Market"),
    ("XLK", "Technology Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Technology"),
    ("XLF", "Financial Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Financials"),
    ("XLV", "Health Care Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Health Care"),
    ("XLE", "Energy Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Energy"),
    ("XLY", "Consumer Discretionary SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Consumer Discretionary"),
    ("XLP", "Consumer Staples SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Consumer Staples"),
    ("XLI", "Industrial Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Industrials"),
    ("XLB", "Materials Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Materials"),
    ("XLU", "Utilities Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Utilities"),
    ("XLRE", "Real Estate Select Sector SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Real Estate"),
    ("XLC", "Communication Services SPDR", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Communication Services"),
    ("GLD", "SPDR Gold Shares", "etf", "NYSE Arca", "USD", "US", "NYSE", True, "Commodities"),
    # US large caps (heatmap + breadth universe)
    ("AAPL", "Apple Inc.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Technology"),
    ("MSFT", "Microsoft Corp.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Technology"),
    ("NVDA", "NVIDIA Corp.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Technology"),
    ("AVGO", "Broadcom Inc.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Technology"),
    ("ORCL", "Oracle Corp.", "equity", "NYSE", "USD", "US", "NYSE", True, "Technology"),
    ("AMD", "Advanced Micro Devices", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Technology"),
    ("GOOGL", "Alphabet Inc. Class A", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Communication Services"),
    ("META", "Meta Platforms Inc.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Communication Services"),
    ("NFLX", "Netflix Inc.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Communication Services"),
    ("AMZN", "Amazon.com Inc.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Consumer Discretionary"),
    ("TSLA", "Tesla Inc.", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Consumer Discretionary"),
    ("HD", "Home Depot Inc.", "equity", "NYSE", "USD", "US", "NYSE", True, "Consumer Discretionary"),
    ("JPM", "JPMorgan Chase & Co.", "equity", "NYSE", "USD", "US", "NYSE", True, "Financials"),
    ("V", "Visa Inc.", "equity", "NYSE", "USD", "US", "NYSE", True, "Financials"),
    ("MA", "Mastercard Inc.", "equity", "NYSE", "USD", "US", "NYSE", True, "Financials"),
    ("BAC", "Bank of America Corp.", "equity", "NYSE", "USD", "US", "NYSE", True, "Financials"),
    ("GS", "Goldman Sachs Group", "equity", "NYSE", "USD", "US", "NYSE", True, "Financials"),
    ("LLY", "Eli Lilly and Co.", "equity", "NYSE", "USD", "US", "NYSE", True, "Health Care"),
    ("UNH", "UnitedHealth Group", "equity", "NYSE", "USD", "US", "NYSE", True, "Health Care"),
    ("JNJ", "Johnson & Johnson", "equity", "NYSE", "USD", "US", "NYSE", True, "Health Care"),
    ("XOM", "Exxon Mobil Corp.", "equity", "NYSE", "USD", "US", "NYSE", True, "Energy"),
    ("CVX", "Chevron Corp.", "equity", "NYSE", "USD", "US", "NYSE", True, "Energy"),
    ("WMT", "Walmart Inc.", "equity", "NYSE", "USD", "US", "NYSE", True, "Consumer Staples"),
    ("COST", "Costco Wholesale", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Consumer Staples"),
    ("PG", "Procter & Gamble", "equity", "NYSE", "USD", "US", "NYSE", True, "Consumer Staples"),
    ("KO", "Coca-Cola Co.", "equity", "NYSE", "USD", "US", "NYSE", True, "Consumer Staples"),
    ("CAT", "Caterpillar Inc.", "equity", "NYSE", "USD", "US", "NYSE", True, "Industrials"),
    ("BA", "Boeing Co.", "equity", "NYSE", "USD", "US", "NYSE", True, "Industrials"),
    ("GE", "GE Aerospace", "equity", "NYSE", "USD", "US", "NYSE", True, "Industrials"),
    ("LIN", "Linde plc", "equity", "NASDAQ", "USD", "US", "NYSE", True, "Materials"),
    ("NEE", "NextEra Energy", "equity", "NYSE", "USD", "US", "NYSE", True, "Utilities"),
    ("PLD", "Prologis Inc.", "equity", "NYSE", "USD", "US", "NYSE", True, "Real Estate"),
    # UK (London Stock Exchange, quoted in pence = GBp). Tradable: converted to/from USD at the live rate.
    ("SHEL.L", "Shell plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Energy"),
    ("AZN.L", "AstraZeneca plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Health Care"),
    ("HSBA.L", "HSBC Holdings", "equity", "LSE", "GBp", "UK", "LSE", True, "Financials"),
    ("ULVR.L", "Unilever plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Consumer Staples"),
    ("BP.L", "BP plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Energy"),
    ("GSK.L", "GSK plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Health Care"),
    ("RIO.L", "Rio Tinto plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Materials"),
    ("BARC.L", "Barclays plc", "equity", "LSE", "GBp", "UK", "LSE", True, "Financials"),
    ("LLOY.L", "Lloyds Banking Group", "equity", "LSE", "GBp", "UK", "LSE", True, "Financials"),
    ("VOD.L", "Vodafone Group", "equity", "LSE", "GBp", "UK", "LSE", True, "Communication Services"),
    ("ISF.L", "iShares Core FTSE 100 ETF", "etf", "LSE", "GBp", "UK", "LSE", True, "Broad Market"),
    # India (NSE, rupees)
    ("RELIANCE.NS", "Reliance Industries", "equity", "NSE", "INR", "IN", "NSE", True, "Energy"),
    ("TCS.NS", "Tata Consultancy Services", "equity", "NSE", "INR", "IN", "NSE", True, "Technology"),
    ("INFY.NS", "Infosys Ltd.", "equity", "NSE", "INR", "IN", "NSE", True, "Technology"),
    ("HDFCBANK.NS", "HDFC Bank", "equity", "NSE", "INR", "IN", "NSE", True, "Financials"),
    ("ICICIBANK.NS", "ICICI Bank", "equity", "NSE", "INR", "IN", "NSE", True, "Financials"),
    ("SBIN.NS", "State Bank of India", "equity", "NSE", "INR", "IN", "NSE", True, "Financials"),
    ("ITC.NS", "ITC Ltd.", "equity", "NSE", "INR", "IN", "NSE", True, "Consumer Staples"),
    ("LT.NS", "Larsen & Toubro", "equity", "NSE", "INR", "IN", "NSE", True, "Industrials"),
    ("BHARTIARTL.NS", "Bharti Airtel", "equity", "NSE", "INR", "IN", "NSE", True, "Communication Services"),
    ("NIFTYBEES.NS", "Nippon India Nifty 50 BeES ETF", "etf", "NSE", "INR", "IN", "NSE", True, "Broad Market"),
    # Germany: chart/watch only (EUR not supported for trading)
    ("SAP.DE", "SAP SE", "equity", "XETRA", "EUR", "EU", "XETRA", False, "Technology"),
]

# Add every scanner-list company that is not seeded above (tradable, same market rules as the rest).
def _with_scan_lists(base: list[tuple]) -> list[tuple]:
    from .scan_lists import MARKET_OF, SCAN_LISTS
    have = {row[0] for row in base}
    extra = []
    for mk, rows in SCAN_LISTS.items():
        ccy, region, exch, hours = MARKET_OF[mk]
        for sym, name, sector in rows:
            if sym not in have:
                extra.append((sym, name, "equity", exch, ccy, region, hours, True, sector))
                have.add(sym)
    return base + extra


UNIVERSE = _with_scan_lists(UNIVERSE)

DASHBOARD_GROUPS = {
    "Indices": ["^GSPC", "^IXIC", "^DJI", "^FTSE", "^GDAXI", "^NSEI", "^BSESN", "^N225", "^VIX"],
    "Commodities": ["GC=F", "SI=F", "CL=F", "BZ=F"],
    "Crypto": ["BTC-USD", "ETH-USD", "SOL-USD"],
    "FX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "USDINR=X", "USDCHF=X", "AUDUSD=X", "USDCAD=X"],
}
TICKER_BAR = ["^GSPC", "^IXIC", "^DJI", "^FTSE", "^GDAXI", "^NSEI", "^N225", "GC=F", "CL=F", "BTC-USD", "EURUSD=X"]
SECTOR_ETFS = ["XLK", "XLF", "XLV", "XLE", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE", "XLC"]
