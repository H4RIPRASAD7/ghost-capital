from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class OrderIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT", "STOP", "STOP_LIMIT", "TRAILING_STOP"]
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    limit_price: Decimal | None = Field(default=None, gt=0)
    stop_price: Decimal | None = Field(default=None, gt=0)
    trail_amount: Decimal | None = Field(default=None, gt=0)
    trail_percent: Decimal | None = Field(default=None, gt=0)
    time_in_force: Literal["DAY", "GTC"] = "GTC"
    stop_loss: Decimal | None = Field(default=None, gt=0)
    take_profit: Decimal | None = Field(default=None, gt=0)
    strategy_tag: str | None = Field(default=None, max_length=80)


class OrderModifyIn(BaseModel):
    quantity: Decimal | None = Field(default=None, gt=0)
    limit_price: Decimal | None = Field(default=None, gt=0)
    stop_price: Decimal | None = Field(default=None, gt=0)


class AccountSettingsIn(BaseModel):
    margin_enabled: bool | None = None
    commission_per_share: Decimal | None = Field(default=None, ge=0, le=1)
    commission_min: Decimal | None = Field(default=None, ge=0, le=50)
    commission_max_pct: Decimal | None = Field(default=None, ge=0, le=Decimal("0.05"))
    crypto_commission_pct: Decimal | None = Field(default=None, ge=0, le=Decimal("0.01"))
    slippage_bps: Decimal | None = Field(default=None, ge=0, le=100)
    participation_rate: Decimal | None = Field(default=None, gt=0, le=1)
    fx_fee_bps: Decimal | None = Field(default=None, ge=0, le=200)


class WatchlistIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class SymbolIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)


class IndicatorReq(BaseModel):
    name: Literal["SMA", "EMA", "BB", "VWAP", "RSI", "MACD", "ATR", "STOCH", "ADX", "OBV"]
    params: dict[str, float] = {}


class IndicatorsIn(BaseModel):
    symbol: str
    interval: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M"]
    indicators: list[IndicatorReq] = Field(max_length=12)


class ChartLayoutIn(BaseModel):
    config: dict
