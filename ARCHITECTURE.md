# Paper Trading Terminal - Architecture & Roadmap

SIMULATED TRADING ENVIRONMENT. No brokerage connection. No real money. Ever.

This document answers the "First Task" section of the brief: requirements analysis, architecture,
data provider choice, database schema, trading engine logic, frontend structure, limitations and
costs, and the roadmap.

---

## 1. Requirements analysis (what actually matters)

The brief is 14 modules. They are not equal. The dependency chain is:

```
market data  ->  charts / dashboard / watchlists
     |
     v
trading engine  ->  orders, positions, cash ledger  ->  portfolio, P&L
                                                          |
                                                          v
                                       risk analytics, journal, strategy lab
```

Everything downstream depends on two things being correct: **prices we can trust** and **an engine
whose accounting always balances**. So those are built first and tested hardest. Screener,
fundamentals, news and backtesting are mostly data-plumbing on top.

Hard rules taken from the brief and enforced in code:

| Rule | How it is enforced |
|---|---|
| Never fabricate prices | Provider layer returns `UNAVAILABLE` instead of guessing. No fallback to random/demo data anywhere in the app. Tests use a fixture provider that only exists in the test suite. |
| Label live / delayed / simulated | Every quote carries `status` (`LIVE`, `DELAYED`, `UNAVAILABLE`), `source` and `as_of`. The UI shows a badge on every price. Modelled values (e.g. a spread when the feed has no bid/ask) are flagged `spread_modelled=true`. |
| No impossible fills | Fills are only priced off a fresh quote, bounded by bid/ask plus configured slippage, never through a limit price, and rejected if the quote is stale or the market is closed. |
| Persistence | Every state change is a DB transaction. Refreshing the browser loses nothing. |
| Audit trail | Append-only `audit_log` row for every order event. |
| No API keys in frontend | The browser only talks to our backend (proxied through Next.js). Keys live in `backend/.env`. |

---

## 2. Architecture

```
Browser (Next.js / React / TS / Tailwind / Lightweight Charts)
   |  REST  /api/*          WebSocket /ws/quotes
   v
FastAPI backend (Python 3.11+)
   |-- auth          bcrypt password hashing, JWT bearer tokens
   |-- market        provider abstraction -> Yahoo (yfinance) | Finnhub
   |                 TTL cache, staleness checks, status labelling
   |-- analytics     indicators (pandas/numpy), validated by unit tests
   |-- engine        pure order/fill/position/margin maths (Decimal)
   |                 + service layer that persists via SQLAlchemy
   |-- worker        asyncio loop: evaluates working orders, snapshots equity
   v
SQLite (default, zero setup)  or  PostgreSQL (set DATABASE_URL)
```

Decisions and why:

- **Monolith backend, modular packages.** One FastAPI process is enough for a single user or a
  small class. Packages are split so the engine or market layer can be pulled out later.
- **SQLite by default, Postgres-ready.** A finance student should be able to run this without
  installing a database server. Models use portable SQLAlchemy types (`Numeric` for money), and
  `docker-compose.yml` brings up Postgres when you want it.
- **Redis deferred.** For one process an in-memory TTL cache does the job. Redis becomes worth
  it once there are multiple backend workers (Phase 5). The cache sits behind one interface so the
  swap is a single file.
- **Decimal for money.** Cash, prices, commissions and P&L use `Decimal` in the engine. Floats are
  only used in analytics (indicators, statistics), where they belong.
- **Indicators on the backend.** One tested Python implementation feeds the charts now and the
  screener and backtester later, so the numbers always agree.

---

## 3. Market data provider recommendation

Checked against public information in December 2026. Always re-check pricing before paying.

| Provider | Free tier | Coverage relevant to the brief | Verdict |
|---|---|---|---|
| Yahoo Finance via `yfinance` | No key. Unofficial, undocumented rate limits, personal/educational use only per its README | Everything on the dashboard list: US/UK/DE/IN/JP indices, futures (gold, silver, crude), crypto, FX, global equities, fundamentals | **Default for local, personal use.** Mostly delayed (exchange dependent). Can break or rate-limit without warning, so it is cached hard. |
| Finnhub | ~60 calls/min, real-time US quotes, WebSocket for US stocks | US equities real-time, international delayed, forex, crypto, fundamentals, news | **Recommended add-on** for live US quotes. Plug in a free key and US stocks switch to `LIVE`. |
| Twelve Data | ~800 req/day, 8/min | Strong non-US coverage | Good paid upgrade if you need live European/Indian data. |
| Massive (formerly Polygon.io) | 5 calls/min, delayed | Best-in-class US real-time, options | Paid real-time plans from roughly $29-$199/mo. Overkill for now. |
| Alpha Vantage | 25 req/day | Broad but slow | Too limited for a live terminal. |

**Recommendation:** Yahoo (via yfinance) as the base provider for breadth and history, Finnhub
(free key) layered on top for real-time US quotes. Both sit behind `MarketDataProvider`, so moving
to Twelve Data or Massive later is one new class, not a rewrite.

Important: none of the free options licenses you to redistribute data commercially. If this ever
becomes a public product, budget for a paid licence.

---

## 4. Database schema

All money columns are `NUMERIC(24, 8)`. All tables have `id` and `created_at`.

| Table | Key columns | Notes |
|---|---|---|
| `users` | email (unique), password_hash, display_name | bcrypt hash |
| `accounts` | user_id, base_currency, starting_cash, cash, margin_enabled, commission/slippage settings | One paper account per user for now; schema allows many |
| `instruments` | symbol (unique), name, asset_class, exchange, currency, sector, tradable, market_hours | Seeded universe plus anything searched |
| `watchlists` / `watchlist_items` | user_id, name / watchlist_id, instrument_id, position | |
| `price_bars` | instrument_id, interval, ts, o/h/l/c/v, source | Cache of history, unique (instrument, interval, ts) |
| `quotes` | instrument_id, last, bid, ask, sizes, volume, prev_close, day_high/low, status, source, as_of | Last known quote per instrument |
| `orders` | account_id, instrument_id, side, type, qty, filled_qty, limit/stop/trail, tif, status, parent_id, oco_group, reject_reason | Bracket children link to parent |
| `executions` | order_id, qty, price, commission, slippage, liquidity_note, quote snapshot | One row per fill (supports partials) |
| `positions` | account_id, instrument_id, qty (signed), avg_price, realized_pnl | Open positions; short = negative qty |
| `closed_positions` | account_id, instrument_id, direction, qty, entry/exit price & time, gross/net pnl, commissions | Round-trips, feeds journal and risk stats |
| `transactions` | account_id, type, amount, balance_after, ref | Cash ledger: every debit/credit |
| `portfolio_snapshots` | account_id, ts, equity, cash, long/short value | Equity curve, daily P&L, drawdown |
| `strategies` / `backtest_results` | rules JSON / stats JSON, equity curve | Phase 4 |
| `journal_entries` | closed_position_id, rationale, mistakes, lessons, tags, screenshots | Phase 4 (auto rows created from closed positions) |
| `risk_metrics` / `risk_limits` | computed stats / user thresholds | Phase 4 |
| `chart_layouts` | user_id, symbol, config JSON | Saved indicators, drawings, timeframe |
| `notifications` | user_id, level, title, body, read | Fills, rejections, risk warnings |
| `audit_log` | account_id, entity, entity_id, action, payload JSON | Append-only |

Invariant checked in tests: `cash == starting_cash + sum(transactions.amount)` and
`equity == cash + sum(position.qty * mark)`.

---

## 5. Trading engine logic

**Account modes**
- *Cash account (default):* long only. Buying power = cash minus cash reserved by working buy orders.
- *Margin account (toggle in Settings):* Reg T style. Initial margin 50% on long and short market
  value. `excess = equity - 0.5 * gross_exposure`, `buying_power = excess / 0.5`. Shorting allowed.

**Pricing a fill**
1. Get a quote. Reject if `UNAVAILABLE`, older than `max_quote_age`, or the instrument's market is closed.
2. Bid/ask: use the feed's if present and sane (`0 < bid <= ask`, spread < 5%). Otherwise model a spread
   around last (`default_spread_bps`, per asset class) and mark it modelled.
3. Buys pay the ask, sells hit the bid. Add slippage: `base_slippage_bps + impact`, where impact grows with
   `sqrt(order_qty / avg_minute_volume)` when volume is known.
4. Limit orders never fill through their limit. The slippage is capped at the limit.
5. Commission: equities `$0.005/share, min $1, max 1% of notional`; crypto `0.10% of notional`. Configurable.

**Order types**
| Type | Trigger (buy) | Trigger (sell) | Fill |
|---|---|---|---|
| Market | immediately | immediately | ask/bid + slippage |
| Limit | ask <= limit | bid >= limit | min(ask+slip, limit) / max(bid-slip, limit) |
| Stop | ask >= stop | bid <= stop | becomes market |
| Stop-limit | ask >= stop | bid <= stop | becomes limit |
| Trailing stop | ask >= low-water + trail | bid <= high-water - trail | becomes market; trail as amount or % |

Stop-loss / take-profit attached to an entry are created as an OCO pair when the entry fills.
When one fills, the other is cancelled. Their size follows the filled quantity.

**Partial fills:** each evaluation can fill at most `participation_rate x avg_minute_volume`
(10% by default). Large orders in thin names fill across several ticks. Status moves
`WORKING -> PARTIALLY_FILLED -> FILLED`.

**Position accounting (signed quantity, weighted average cost)**
- Same direction: `avg = (|q| x avg + fill_q x px) / (|q| + fill_q)`.
- Opposite direction: realise `(px - avg) x closed_q x sign(q)`, write a `closed_positions` row.
- Crossing zero: close fully, then open the remainder at `px`.
- Cash: buy `-(q x px) - commission`, sell `+(q x px) - commission`. Equity = cash + Σ qty x mark.

**Validation before accepting an order:** qty > 0, instrument tradable, price fields present
for the type, limit/stop within ±50% of last (fat-finger guard), buying power check incl.
commission, no shorting in a cash account, no oversell in a cash account.

---

## 6. Frontend structure

```
frontend/src
  app/                 Next.js App Router pages, one folder per nav item
  components/
    layout/            TopBar, SideNav, IndexTicker, SymbolSearch, StatusBadge
    market/            QuoteTable, Heatmap, SectorBars, Breadth
    chart/             PriceChart (lightweight-charts), IndicatorMenu, drawing tools
    trading/           OrderTicket, OrdersBlotter, PositionsTable
    portfolio/         SummaryStrip, AllocationBars, EquityCurve
  lib/                 api client, websocket hook, formatters, types
```

Design tokens: charcoal `#0b0e14`, panels `#11151c`, navy accents `#13233f`, borders `#1f2633`,
up `#16c784`, down `#ea3943`, warn `#f0b90b`. Monospace tabular numbers for all prices. 2px radii.

---

## 7. Limitations and likely costs

- **Free data is mostly delayed.** Yahoo is typically 15-20 min delayed for many exchanges, real-time-ish
  for crypto. Every price is labelled. For live US quotes add a free Finnhub key. For live non-US data, expect
  to pay roughly $30-$200/month.
- **Yahoo can rate-limit or break.** It is unofficial. The app caches, backs off, and shows `UNAVAILABLE`
  rather than inventing numbers.
- **4-hour bars** are not native on Yahoo. They are built by resampling 1-hour bars.
- **Intraday history is short on free feeds** (1m: ~7 days, 5-30m: ~60 days, 1h: ~2 years).
- **Market holidays** are hard-coded for NYSE 2026-2027. Check and extend each year.
- **Single currency account (USD).** Non-USD instruments can be charted and watched in Phase 1 but not traded yet.
  Multi-currency accounts with FX conversion come later in the roadmap.
- **Backtests on free data carry survivorship bias**: delisted stocks aren't in Yahoo's universe. The Strategy
  Lab will say so on every report.

---

## 8. Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Architecture, auth, dashboard, market data layer, watchlists, charting with 10 indicators, drawings, compare, saved layouts | **Built** |
| 2 | Trading engine (5 order types, long/short, brackets, partial fills, margin), order management, portfolio with benchmarks, ledger, audit log | **Built** |
| 3 | Screener (12 fundamental + 11 technical filters, saved screens), fundamentals (statements, ratios, dividends, analyst estimates), news with optional labelled sentiment, FRED macro data, Fed decisions, earnings calendar | **Built** |
| 4 | Risk analytics (Sharpe, Sortino, VaR/ES, drawdown, volatility, trade stats, exposure), configurable limits with warnings, strategy lab + backtester (no look-ahead, costs), trading journal with screenshots and weekly/monthly reports | **Built** |
| 5 | Auto add-column migrations, security headers, request size limits, upload validation, error handling, Dockerfiles + full-stack compose (Postgres) | **Built**. Still worth doing before going public: Alembic for complex migrations, Redis cache for multi-worker, HTTPS reverse proxy, a paid data licence |

## 9. Phase 3-5 notes

- **Screener data** is rebuilt in the background (first time about a minute after start, then every 6 hours, or on demand). Technicals come from 1y of daily bars; fundamentals from Yahoo's quote summary. Missing values never pass a filter.
- **Macro data** is official FRED series (CSV endpoint, no key). Fed decisions are derived from changes in the daily target upper bound (DFEDTARU).
- **News sentiment** is a word-count heuristic, off by default and labelled as model output.
- **Backtester** evaluates signals on bar close and fills at the next open. Stops/targets fill at the level or the gap open, stop-first when both hit. Costs mirror the paper engine. Survivorship bias is stated on every report.
- **Risk limits** warn (banner, order ticket, notification) but do not block orders.
- **Migrations**: on start, the app adds any new nullable columns to existing tables, so upgrading keeps your data.


## 10. Multi-currency trading (USD, GBP, INR)

- The paper account stays in **USD**. UK (LSE, quoted in pence `GBp`) and Indian (NSE, `INR`) stocks/ETFs are tradable.
- Each fill converts at the live FX rate from the same market-data service (`GBPUSD=X`, `USDINR=X`).
  No rate, or only a stale stored rate, means **no trade**: rates are never guessed.
- Positions keep their price in local currency plus `avg_fx` (USD per unit at cost), so P&L in USD includes the currency move.
- Costs per market (approximate, editable in `engine/core.py`): US per-share commission; UK £3/order + 0.5% stamp duty
  on share purchases (not ETFs); India brokerage (lower of ₹20 / 0.03%) + STT 0.1% + exchange/SEBI fees + GST + stamp duty
  on buys. Plus a currency conversion fee (default 25 bps, Settings) on every non-USD trade.
- Ledger rows: `TRADE`, `COMMISSION`, `TAX`, `FX_FEE`, all in USD. The `cash == starting cash + ledger` invariant still holds.
- Display currency (USD/GBP/INR) for account totals is a view setting only.

## 11. Algorithmic trading module

Shares everything with manual trading: login, market data, instruments, the **same paper account**, the **same order engine**
(`engine.service.place_order`), positions, ledger, audit log and analytics. There is no separate algo account or order book.

```
worker loop (every 5 s) -> algo.runner.run_due_algos()
  for each RUNNING algorithm whose poll interval has passed (per-account lock held):
    latest bars (closed bars only) -> strategy.compute() -> action on the last closed bar
    -> algo_signals row (unique: algo, symbol, bar_time, action)  <- duplicate-order guard
    -> gates: market open, fresh quote, FX rate, no working order, manual-overlap rule,
              max positions, portfolio limits (BLOCK for algos), per-algo daily loss (auto-pause)
    -> size = equity x risk% / (stop distance x FX), capped by max order %
    -> place_order(MARKET + stop-loss/take-profit bracket, source="ALGO", algo_id)
    -> engine fills -> positions / ledger / audit / notifications, exactly like a manual trade
```

- Strategies (`algo/strategies.py`): Trend Following, Momentum, Mean Reversion, Breakout, and Custom (Strategy Lab rules).
  The same code runs live and in the Backtesting Laboratory. A unit test proves future bars never change past signals.
- Controls: start, pause, resume, stop (optionally flatten), emergency kill switch (stops all, cancels all algo orders,
  optionally flattens algo positions; manual positions are never touched). After a backend restart algos come back PAUSED.
- Attribution: each algorithm's holdings and P&L are replayed from its own fills, so manual and algo trades in the same
  account stay separable even though the account keeps one netted position per instrument.

### Schema changes (additive, automatic on start, database backed up first to `paper_terminal.db.bak-<timestamp>`)
- `orders.source` (MANUAL/ALGO, NULL = MANUAL), `orders.algo_id`
- `positions.currency`, `positions.avg_fx`; `closed_positions.currency`; `executions.currency`, `fx_rate`, `taxes`, `fx_fee`;
  `accounts.fx_fee_bps`
- New tables: `algorithms`, `algo_signals`, `algo_runs`, `algo_logs`

## 12. Market playbooks (4 strategies per market)
- Candidates live in `backend/app/algo/strategies.py` (daily-bar strategies: trend filter, golden cross, RSI-2, IBS,
  time-series momentum, squeeze, 52-week high, buy-and-hold, plus the original four).
- `scripts/playbook_backtest.py` backtests every candidate on each market basket with the app's own simulator, costs
  (commission, stamp duty, STT/GST, FX fee) and data cleaning; `scripts/run_playbook.bat` runs it on Windows.
- `scripts/make_playbook.py` applies fixed rules (profitable 2016-2022, positive Sharpe 2023-2026, best 4 by
  2016-2022 Sharpe, one per family, weak fill-ins flagged) and writes `frontend/src/lib/playbook-stats.ts`.
- Backtests convert the USD starting capital into the instrument's currency (pence / rupees) before simulating.
- `market/providers.clean_bars` drops short glitch patches (~10x price errors) and clips impossible share wicks.

## 13. Scanner robots (cross-sectional momentum)

A scanner robot (`strategy = "scanner"`) watches a whole market list instead of a handful of names:
S&P 100, FTSE 100 (investment trusts left out) or Nifty 50, in `backend/app/market/scan_lists.py`, plus that
market's index fund. The rules live once in `backend/app/algo/scanner.py` and are shared by the live robot
(`runner.tick_scanner`) and the portfolio backtester (`backend/app/analytics/scanner_bt.py`):

- score = return over the last 6 or 12 months, skipping the latest month; only companies above their 200-day average count
- optional market check: hold nothing while the index fund is below its 200-day average
- monthly rebalance (the first scan of each calendar month): keep holdings still inside the top `top_n x keep_rank`,
  fill empty places with the best-ranked names; trend/market-check sells on any day; 20% protective stop under each
- equal-weight slices of the robot's budget; names you or another robot hold are skipped (next one down is taken)
- one scan per trading day, at the open, on completed daily bars, so ~100 history fetches a day, not an hour

Research (`scripts/scanner_backtest.py` downloads and caches prices; `scripts/scanner_fair_test.py` runs the grid):
holdings 3/5/8 x lookback 6/12 months x market check on/off, picked on 2016-2022 Sharpe and checked on 2023-2026,
against three baselines: the index fund, an equal-weight hold of today's list, and the same rules picking at random.
Today's lists carry heavy survivorship bias (companies are in them because they did well), so the absolute returns
are flattered; the honest evidence is that the ranking beat random picks in every market and setting. The report
cards (`frontend/src/lib/scanner-stats.ts`, from `scripts/make_scanner_stats.py`) show that comparison and the warning.
