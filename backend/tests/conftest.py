"""Test setup. The FixtureProvider below exists ONLY for tests: the app itself never invents prices."""
import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ENGINE_INTERVAL_SECONDS"] = "0"
os.environ["QUOTE_CACHE_SECONDS"] = "0"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-1234"
os.environ["FINNHUB_API_KEY"] = ""
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "1000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.market.types import DELAYED, UNAVAILABLE, Quote  # noqa: E402


class FixtureProvider:
    name = "Test fixture"

    def __init__(self):
        self.prices: dict[str, Decimal] = {}
        self.as_of: datetime | None = None
        self.bars: dict[str, list] = {}

    def quote(self, symbol):
        if symbol not in self.prices:
            return Quote.unavailable(symbol, self.name, "not in fixture")
        p = self.prices[symbol]
        return Quote(symbol=symbol, status=DELAYED, source=self.name, last=p, prev_close=p,
                     as_of=self.as_of or datetime.now(timezone.utc))

    def history(self, symbol, interval):
        return self.bars.get(symbol, [])

    def history_range(self, symbol, interval, start, end):
        return self.bars.get(symbol, [])

    def profile(self, symbol):
        return {}


@pytest.fixture(scope="session")
def fixture_provider():
    from app.market.service import market
    fp = FixtureProvider()
    market.yahoo = fp
    market.finnhub = None
    return fp


@pytest.fixture(scope="session")
def client(fixture_provider):
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def prices(fixture_provider):
    fixture_provider.prices.clear()
    fixture_provider.as_of = None
    fixture_provider.bars.clear()
    from app.market.service import market
    market.cache = type(market.cache)()
    return fixture_provider


_n = [0]


@pytest.fixture()
def user(client):
    _n[0] += 1
    r = client.post("/api/auth/register", json={"email": f"t{_n[0]}@example.com", "password": "password123",
                                                "display_name": "Tester"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


_ = UNAVAILABLE
