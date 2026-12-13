"""Configurable risk limits. Breaches produce warnings (and notifications); they do not block orders."""
from __future__ import annotations

from datetime import datetime, time, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Account, Notification, PortfolioSnapshot, RiskLimit
from . import service as eng

DEFAULTS = {"max_position_pct": Decimal("0.25"), "max_daily_loss_pct": Decimal("0.03"),
            "max_gross_exposure_pct": Decimal("1.0"), "max_open_positions": 10, "max_drawdown_pct": Decimal("0.10")}


def get_limits(db: Session, acct: Account) -> RiskLimit:
    rl = db.scalar(select(RiskLimit).where(RiskLimit.account_id == acct.id))
    if rl is None:
        rl = RiskLimit(account_id=acct.id, **DEFAULTS)
        db.add(rl)
        db.commit()
    for k, v in DEFAULTS.items():  # columns added by migration may be NULL on old rows
        if getattr(rl, k) is None:
            setattr(rl, k, v)
    return rl


def check(db: Session, acct: Account, marks: dict[int, Decimal]) -> list[dict]:
    rl = get_limits(db, acct)
    state, _ = eng.account_state(db, acct, marks)
    equity = state.equity
    out: list[dict] = []
    if equity <= 0:
        return [{"limit": "equity", "message": "account equity is zero or negative", "level": "error"}]
    pos = eng.positions(db, acct.id)
    for p in pos:
        m = marks.get(p.instrument_id) or eng.base_cost_per_unit(p)
        w = abs(p.quantity * m) / equity
        if w > rl.max_position_pct:
            out.append({"limit": "max_position_pct", "level": "warn",
                        "message": f"{p.instrument.symbol} is {w * 100:.1f}% of equity (limit {rl.max_position_pct * 100:.0f}%)"})
    g = state.gross_exposure / equity
    if g > rl.max_gross_exposure_pct:
        out.append({"limit": "max_gross_exposure_pct", "level": "warn",
                    "message": f"gross exposure is {g * 100:.0f}% of equity (limit {rl.max_gross_exposure_pct * 100:.0f}%)"})
    if rl.max_open_positions and len(pos) > rl.max_open_positions:
        out.append({"limit": "max_open_positions", "level": "warn",
                    "message": f"{len(pos)} open positions (limit {rl.max_open_positions})"})
    start = datetime.combine(datetime.now(timezone.utc).date(), time(0), tzinfo=timezone.utc)
    base = db.scalar(select(PortfolioSnapshot.equity).where(PortfolioSnapshot.account_id == acct.id,
                     PortfolioSnapshot.ts < start).order_by(PortfolioSnapshot.ts.desc()).limit(1)) or acct.starting_cash
    day = (equity - base) / base
    if day < -rl.max_daily_loss_pct:
        out.append({"limit": "max_daily_loss_pct", "level": "warn",
                    "message": f"down {abs(day) * 100:.2f}% today (limit {rl.max_daily_loss_pct * 100:.1f}%)"})
    peak = db.scalar(select(func.max(PortfolioSnapshot.equity)).where(PortfolioSnapshot.account_id == acct.id))
    peak = max(peak or acct.starting_cash, acct.starting_cash, equity)
    dd = (equity - peak) / peak
    if rl.max_drawdown_pct and dd < -rl.max_drawdown_pct:
        out.append({"limit": "max_drawdown_pct", "level": "warn",
                    "message": f"drawdown {abs(dd) * 100:.1f}% from peak (limit {rl.max_drawdown_pct * 100:.0f}%)"})
    return out


def notify_new(db: Session, acct: Account, warnings: list[dict]):
    """Create a notification for each breach not already notified in the last hour."""
    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    recent = set(db.scalars(select(Notification.body).where(Notification.user_id == acct.user_id,
                                                           Notification.created_at >= since)))
    for w in warnings:
        if w["message"] not in recent:
            db.add(Notification(user_id=acct.user_id, level="warn", title="Risk limit exceeded", body=w["message"]))
    db.commit()
