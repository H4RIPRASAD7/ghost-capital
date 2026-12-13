"""Application settings. Everything sensitive comes from environment variables / backend/.env."""
from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Ghost Capital"
    database_url: str = "sqlite:///./paper_terminal.db"
    secret_key: str = "change-me-in-backend-env"  # override in .env
    token_ttl_minutes: int = 60 * 12
    cors_origins: str = "http://localhost:3000"
    auth_rate_limit_per_minute: int = 10

    # Market data
    finnhub_api_key: str = ""  # optional; enables LIVE US quotes
    quote_cache_seconds: int = 10
    history_cache_seconds: int = 300
    max_quote_age_minutes: int = 30  # fills are refused on quotes older than this

    # Simulation defaults (each account stores its own copy, editable in Settings)
    starting_cash: Decimal = Decimal("100000")
    commission_per_share: Decimal = Decimal("0.005")
    commission_min: Decimal = Decimal("1.00")
    commission_max_pct: Decimal = Decimal("0.01")
    crypto_commission_pct: Decimal = Decimal("0.001")
    slippage_bps: Decimal = Decimal("2")
    participation_rate: Decimal = Decimal("0.10")

    engine_interval_seconds: int = 5
    snapshot_interval_seconds: int = 300


settings = Settings()
