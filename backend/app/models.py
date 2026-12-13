"""Database models. Money is NUMERIC(24, 8) and handled as Decimal in Python."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Money = Numeric(24, 8)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- identity ----------
class User(TimestampMixin, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(100))
    accounts: Mapped[list[Account]] = relationship(back_populates="user")


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100), default="Paper Account")
    base_currency: Mapped[str] = mapped_column(String(3), default="USD")
    starting_cash: Mapped[Decimal] = mapped_column(Money)
    cash: Mapped[Decimal] = mapped_column(Money)
    margin_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    commission_per_share: Mapped[Decimal] = mapped_column(Money)
    commission_min: Mapped[Decimal] = mapped_column(Money)
    commission_max_pct: Mapped[Decimal] = mapped_column(Money)
    crypto_commission_pct: Mapped[Decimal] = mapped_column(Money)
    slippage_bps: Mapped[Decimal] = mapped_column(Money)
    participation_rate: Mapped[Decimal] = mapped_column(Money)
    fx_fee_bps: Mapped[Decimal | None] = mapped_column(Money, nullable=True, default=Decimal("25"))
    user: Mapped[User] = relationship(back_populates="accounts")


# ---------- reference & market data ----------
class Instrument(TimestampMixin, Base):
    __tablename__ = "instruments"
    symbol: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    asset_class: Mapped[str] = mapped_column(String(20))  # equity, etf, index, crypto, fx, commodity
    exchange: Mapped[str] = mapped_column(String(40), default="")
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    sector: Mapped[str | None] = mapped_column(String(80), nullable=True)
    region: Mapped[str] = mapped_column(String(20), default="US")
    market_hours: Mapped[str] = mapped_column(String(20), default="NYSE")  # NYSE, 24x7, FX, NONE
    tradable: Mapped[bool] = mapped_column(Boolean, default=False)


class Watchlist(TimestampMixin, Base):
    __tablename__ = "watchlists"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    items: Mapped[list[WatchlistItem]] = relationship(
        back_populates="watchlist", cascade="all, delete-orphan", order_by="WatchlistItem.position")


class WatchlistItem(TimestampMixin, Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("watchlist_id", "instrument_id"),)
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"))
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    watchlist: Mapped[Watchlist] = relationship(back_populates="items")
    instrument: Mapped[Instrument] = relationship()


class PriceBar(Base):
    __tablename__ = "price_bars"
    __table_args__ = (UniqueConstraint("instrument_id", "interval", "ts"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    interval: Mapped[str] = mapped_column(String(8))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    open: Mapped[Decimal] = mapped_column(Money)
    high: Mapped[Decimal] = mapped_column(Money)
    low: Mapped[Decimal] = mapped_column(Money)
    close: Mapped[Decimal] = mapped_column(Money)
    volume: Mapped[Decimal] = mapped_column(Money, default=0)
    source: Mapped[str] = mapped_column(String(40))


class QuoteRecord(Base):
    __tablename__ = "quotes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), unique=True)
    last: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    bid: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    ask: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    prev_close: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    day_high: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    day_low: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    volume: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(40))
    as_of: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------- trading ----------
class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    side: Mapped[str] = mapped_column(String(4))  # BUY / SELL
    order_type: Mapped[str] = mapped_column(String(16))  # MARKET LIMIT STOP STOP_LIMIT TRAILING_STOP
    quantity: Mapped[Decimal] = mapped_column(Money)
    filled_quantity: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    avg_fill_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    limit_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    stop_price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    trail_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    trail_percent: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    trail_anchor: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # high/low water mark
    triggered: Mapped[bool] = mapped_column(Boolean, default=False)
    time_in_force: Mapped[str] = mapped_column(String(4), default="GTC")  # DAY / GTC
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    oco_group: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    attach_stop_loss: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    attach_take_profit: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    strategy_tag: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Trade source: MANUAL (you) or ALGO (an algorithm, see algo_id). NULL on pre-algo rows = MANUAL.
    source: Mapped[str | None] = mapped_column(String(10), nullable=True, default="MANUAL", index=True)
    algo_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    instrument: Mapped[Instrument] = relationship()


class Execution(TimestampMixin, Base):
    __tablename__ = "executions"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Money)
    price: Mapped[Decimal] = mapped_column(Money)
    commission: Mapped[Decimal] = mapped_column(Money)
    slippage_cost: Mapped[Decimal] = mapped_column(Money)
    realized_pnl: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    quote_snapshot: Mapped[dict] = mapped_column(JSON)
    # price is in `currency`; commission, taxes, fx_fee, slippage_cost and realized_pnl are in USD
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    fx_rate: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    taxes: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    fx_fee: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    instrument: Mapped[Instrument] = relationship()


class Position(TimestampMixin, Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("account_id", "instrument_id"),)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    quantity: Mapped[Decimal] = mapped_column(Money)  # signed: negative = short
    avg_price: Mapped[Decimal] = mapped_column(Money)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    entry_commission: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    strategy_tag: Mapped[str | None] = mapped_column(String(80), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)  # instrument currency; NULL = USD
    avg_fx: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # USD per unit at average cost; NULL = 1
    instrument: Mapped[Instrument] = relationship()


class ClosedPosition(TimestampMixin, Base):
    __tablename__ = "closed_positions"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"))
    direction: Mapped[str] = mapped_column(String(5))  # LONG / SHORT
    quantity: Mapped[Decimal] = mapped_column(Money)
    entry_price: Mapped[Decimal] = mapped_column(Money)
    exit_price: Mapped[Decimal] = mapped_column(Money)
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    exit_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    gross_pnl: Mapped[Decimal] = mapped_column(Money)
    commissions: Mapped[Decimal] = mapped_column(Money)
    net_pnl: Mapped[Decimal] = mapped_column(Money)
    exit_order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    strategy_tag: Mapped[str | None] = mapped_column(String(80), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)  # prices in this currency; P&L in USD
    instrument: Mapped[Instrument] = relationship()


class Transaction(TimestampMixin, Base):
    """Cash ledger. cash == starting_cash + sum(amount) at all times."""
    __tablename__ = "transactions"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    tx_type: Mapped[str] = mapped_column(String(20))  # DEPOSIT TRADE COMMISSION RESET
    amount: Mapped[Decimal] = mapped_column(Money)
    balance_after: Mapped[Decimal] = mapped_column(Money)
    description: Mapped[str] = mapped_column(String(255))
    execution_id: Mapped[int | None] = mapped_column(ForeignKey("executions.id"), nullable=True)


class PortfolioSnapshot(TimestampMixin, Base):
    __tablename__ = "portfolio_snapshots"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    equity: Mapped[Decimal] = mapped_column(Money)
    cash: Mapped[Decimal] = mapped_column(Money)
    long_value: Mapped[Decimal] = mapped_column(Money)
    short_value: Mapped[Decimal] = mapped_column(Money)
    priced_ok: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------- research / later phases (schema in place now) ----------
class Strategy(TimestampMixin, Base):
    __tablename__ = "strategies"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    rules: Mapped[dict] = mapped_column(JSON)


class BacktestResult(TimestampMixin, Base):
    __tablename__ = "backtest_results"
    strategy_id: Mapped[int] = mapped_column(ForeignKey("strategies.id"), index=True)
    params: Mapped[dict] = mapped_column(JSON)
    stats: Mapped[dict] = mapped_column(JSON)
    equity_curve: Mapped[list] = mapped_column(JSON)


class JournalEntry(TimestampMixin, Base):
    __tablename__ = "journal_entries"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    closed_position_id: Mapped[int | None] = mapped_column(ForeignKey("closed_positions.id"), nullable=True, unique=True)
    setup: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5 execution quality
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=utcnow, onupdate=utcnow)
    rationale: Mapped[str] = mapped_column(Text, default="")
    entry_conditions: Mapped[str] = mapped_column(Text, default="")
    exit_reasoning: Mapped[str] = mapped_column(Text, default="")
    mistakes: Mapped[str] = mapped_column(Text, default="")
    lessons: Mapped[str] = mapped_column(Text, default="")
    screenshots: Mapped[list] = mapped_column(JSON, default=list)


class RiskLimit(TimestampMixin, Base):
    __tablename__ = "risk_limits"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), unique=True)
    max_position_pct: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.25"))
    max_daily_loss_pct: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.03"))
    max_gross_exposure_pct: Mapped[Decimal] = mapped_column(Money, default=Decimal("1.0"))
    max_open_positions: Mapped[int | None] = mapped_column(Integer, nullable=True, default=10)
    max_drawdown_pct: Mapped[Decimal | None] = mapped_column(Money, nullable=True, default=Decimal("0.10"))


class RiskMetric(TimestampMixin, Base):
    __tablename__ = "risk_metrics"
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    metrics: Mapped[dict] = mapped_column(JSON)


class ChartLayout(TimestampMixin, Base):
    __tablename__ = "chart_layouts"
    __table_args__ = (UniqueConstraint("user_id", "symbol"),)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict] = mapped_column(JSON)


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    level: Mapped[str] = mapped_column(String(10))  # info warn error
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    read: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(TimestampMixin, Base):
    """Append-only. Never updated or deleted by application code."""
    __tablename__ = "audit_log"
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)


class ScreenerRow(Base):
    __tablename__ = "screener_rows"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    data: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedScreen(TimestampMixin, Base):
    __tablename__ = "saved_screens"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    filters: Mapped[list] = mapped_column(JSON)


# ---------- algorithmic trading (trades through the same account, engine and tables as manual) ----------
class Algorithm(TimestampMixin, Base):
    __tablename__ = "algorithms"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    strategy: Mapped[str] = mapped_column(String(40))  # key in algo.strategies.STRATEGIES
    params: Mapped[dict] = mapped_column(JSON)
    symbols: Mapped[list] = mapped_column(JSON)
    interval: Mapped[str] = mapped_column(String(8), default="1h")
    direction: Mapped[str] = mapped_column(String(10), default="long")  # long / short / both
    risk: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="STOPPED", index=True)  # RUNNING PAUSED STOPPED
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_tick_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AlgoSignal(TimestampMixin, Base):
    """One row per actionable signal. The unique key is what makes duplicate orders impossible."""
    __tablename__ = "algo_signals"
    __table_args__ = (UniqueConstraint("algo_id", "symbol", "bar_time", "action", name="uq_algo_signal"),)
    algo_id: Mapped[int] = mapped_column(ForeignKey("algorithms.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    bar_time: Mapped[int] = mapped_column(Integer)  # epoch seconds of the closed bar that produced it
    action: Mapped[str] = mapped_column(String(12))  # ENTER_LONG EXIT_LONG ENTER_SHORT EXIT_SHORT
    price: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    status: Mapped[str] = mapped_column(String(12))  # EXECUTED SKIPPED REJECTED
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class AlgoRun(TimestampMixin, Base):
    __tablename__ = "algo_runs"
    algo_id: Mapped[int] = mapped_column(ForeignKey("algorithms.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class AlgoLog(TimestampMixin, Base):
    """Append-only execution log."""
    __tablename__ = "algo_logs"
    algo_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    level: Mapped[str] = mapped_column(String(8))  # info warn error
    event: Mapped[str] = mapped_column(String(30))
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
