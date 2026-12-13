# Notes for Claude Code

Paper trading terminal. Read ARCHITECTURE.md first: it has the schema, engine rules and roadmap.

## Layout
- `backend/app/engine/core.py`: pure Decimal trading maths. Change it only together with tests in `tests/test_core.py`.
- `backend/app/engine/service.py`: applies the engine to the DB (orders, fills, ledger, audit).
- `backend/app/market/`: data providers, caching, market hours, seed universe.
- `backend/app/analytics/`: indicators, risk statistics, backtester (all unit tested).
- `backend/app/research/`: fundamentals, screener, news, FRED macro.
- `backend/app/api/`: HTTP routes (research.py = phase 3, analytics.py = risk/strategy/journal).
- `frontend/src/`: Next.js App Router. Pages live in `app/(app)/<module>/page.tsx`. The chart is `components/ChartWorkspace.tsx`.

## Rules (from the product brief, do not break)
- Never fabricate market data. If a provider fails, show UNAVAILABLE. Test-only fixtures stay in `tests/`.
- Every price shown carries status (LIVE/DELAYED/UNAVAILABLE), source and timestamp.
- Money is Decimal in the engine. `cash == starting_cash + sum(transactions)` must always hold.
- Every order state change writes an `audit_log` row. Never update or delete audit rows.
- API keys only in `backend/.env`. The browser only calls `/api/*` through the Next.js proxy.
- Label the app as simulated. No real brokerage connections.

## Commands
- Backend tests: `cd backend && python -m pytest -q`
- Frontend typecheck: `cd frontend && npx tsc --noEmit`
- Run: `start.bat` (Windows) or `./start.sh`

- `backend/app/algo/`: strategies (shared by live + backtest) and the live runner. Algos MUST trade via `engine.service.place_order`
  with source="ALGO"; never write positions or cash directly.
- `backend/app/engine/fx.py`: FX rates. Never trade on a missing or stored (stale) rate.

## Status
All five phases are built. Ideas for next: multi-currency accounts (trade FTSE/NIFTY), options, Alembic migrations,
Redis cache, alerts on price levels, paid data provider adapter (Twelve Data / Massive).
