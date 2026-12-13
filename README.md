# Ghost Capital - practice trading terminal

Ghost Capital is a paper trading platform for US, UK and Indian equities and crypto. It runs on real
(labelled) market data and a realistic execution engine that models spreads, slippage, commissions,
UK stamp duty, Indian transaction taxes and live currency conversion, all in one multi-currency account.

**Built for every level of experience.** A Simple / Pro mode switch sits at the top of every page.
Simple mode is designed for people with no trading background: plain-English pages, one-tap buying
and selling by amount, a clear summary of what you own and how it is performing, and ready-made
trading robots you can start in four steps. Pro mode opens the full workstation: multi-pane charts
with 10 tested indicators, a screener, fundamentals, news, risk analytics, backtesting, a trade journal
and an algorithmic trading engine whose orders run through the same account as manual trades.

> **SIMULATED ENVIRONMENT.** No brokerage connection. No real money. Prices are labelled
> `LIVE`, `DLY` (delayed) or `N/A`. The app never makes up a price.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the design, data provider choice, schema, engine rules and roadmap.

## Run it

You need **Python 3.11+** and **Node.js 20+**.

- **Windows:** double-click `start.bat`
- **Mac/Linux:** `./start.sh`

Then open <http://localhost:3000> and create an account. You start with $100,000 of paper money.

The first run installs dependencies, which takes a few minutes. Your data is saved in
`backend/paper_terminal.db`. Refreshing or restarting won't lose anything.

### Optional: live US quotes
Get a free key from finnhub.io and put it in `backend/.env` as `FINNHUB_API_KEY=...`.
US stocks and ETFs then show as `LIVE`. Everything else stays on Yahoo Finance (delayed).

## What's in it

| Area | What's there |
|---|---|
| Dashboard | Global indices, gold/silver/crude, crypto, FX, sector performance, heatmap, breadth |
| Markets / Watchlists | Quote tables by asset class, multiple watchlists, any Yahoo symbol |
| Trading Terminal / Technical Analysis | Candles/OHLC/line/area, 1m to monthly, 10 indicators, S/R levels, trendlines, entry/exit marks, compare, saved layouts, your fills on the chart |
| Trading engine | Market, limit, stop, stop-limit, trailing stop, DAY/GTC, long/short (margin), brackets, partial fills, modify/cancel, spreads, slippage, commissions, market hours |
| Portfolio | Equity, cash, buying power, P&L (realised/unrealised/daily), allocation, weights, equity curve vs SPY/QQQ/FTSE/NIFTY |
| Orders & Trades | Orders, executions with the quote used, closed trades, cash ledger, audit trail |
| Market Screener | Fundamental + technical filters, presets, saved screens |
| Fundamental Analysis | Profile, income/balance/cash flow (annual + quarterly, YoY), ratios, valuation, dividends, analyst estimates |
| News & Research | Headlines by topic/symbol, optional sentiment (labelled), FRED inflation/jobs/rates/GDP, Fed decisions, earnings calendar |
| Strategy Lab | Rule builder (price/indicator/number, crosses), stops/targets, sizing, backtests with costs, equity/drawdown, trade list, saved strategies to compare |
| Risk Analytics | Sharpe, Sortino, volatility, drawdown, VaR/expected shortfall, trade stats, exposure, configurable limits with warnings |
| Trading Journal | Auto-recorded round trips, notes, rating, tags, screenshots, weekly/monthly reports |
| Multi-currency | Trade US, UK (LSE) and Indian (NSE) stocks/ETFs from the USD account; live FX conversion, stamp duty / STT, FX fee; view totals in USD, GBP or INR |
| Algorithmic Trading | Overview, strategy library, builder, scanner, signals, backtesting lab, active positions, risk management, performance, execution logs. Algos trade your existing account through the same engine; orders are tagged ALGO; kill switch |

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q     # Windows: .venv\Scripts\python -m pytest -q
```
54 tests cover position accounting, fills, brackets, trailing stops, margin, rejections, the cash-ledger
invariant, every indicator, risk statistics, VaR, the backtester (including a no-look-ahead check), the screener,
the journal, schema migration, multi-currency fills and the full algorithmic trading acceptance flow.

## Run with Docker (optional)
Put `SECRET_KEY=...` in a `.env` next to `docker-compose.yml`, then `docker compose up --build`. This uses Postgres.

## Known limits
- Yahoo Finance is unofficial and for personal use. It can rate-limit you, in which case prices show `N/A` until it recovers.
- The account is held in USD; GBP and INR trades convert at the live rate. EUR and other currencies are chart-only.
- Algorithms run only while the app is running, and come back paused after a restart.
- NSE and LSE holidays are not modelled.
- NYSE holidays are hard-coded for 2026-2027.

## License

MIT - see [LICENSE](LICENSE). Copyright (c) 2026 Hariprasad Deshmukh.
