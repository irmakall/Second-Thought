"""Prices, using made-up price tables in yfinance's format. No network: a fake stands in for Yahoo."""

import math
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from src.market import prices

NOW = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def history(*days):
    """A made-up price table like yfinance returns: history(("2026-12-03", 278.5), ...)."""
    index = pd.DatetimeIndex([pd.Timestamp(d, tz="America/New_York") for d, _ in days], name="Date")
    closes = [c for _, c in days]
    return pd.DataFrame({"Open": closes, "High": closes, "Low": closes, "Close": closes,
                         "Volume": [1_000_000] * len(days)}, index=index)


WEEK = history(("2026-12-01", 276.0), ("2026-12-02", 277.25), ("2026-12-03", 278.5),
               ("2026-12-04", 280.12))


def test_latest_close_and_its_day():
    assert prices.parse("AAPL", WEEK) == {"ticker": "AAPL", "price": 280.12, "date": "2026-12-04"}


def test_day_without_a_price_is_skipped():
    table = history(("2026-12-03", 278.5), ("2026-12-04", math.nan))
    assert prices.parse("AAPL", table)["date"] == "2026-12-03"


def test_no_prices():
    assert prices.parse("XYZ", pd.DataFrame()) is None            # what yfinance gives for an unknown ticker
    assert prices.parse("XYZ", history(("2026-12-04", math.nan))) is None


class FakeYahoo:
    """Stands in for prices.yahoo_history. Counts calls; raises `error` instead if given."""

    def __init__(self, table=WEEK, error=None):
        self.table, self.error, self.calls = table, error, 0

    def __call__(self, ticker):
        self.calls += 1
        if self.error:
            raise self.error
        return self.table


def test_saved_price_is_used_within_an_hour(tmp_path):
    prices.load("aapl", fetch=FakeYahoo(), cache_dir=tmp_path, now=NOW)
    yahoo = FakeYahoo()
    p = prices.load("AAPL", fetch=yahoo, cache_dir=tmp_path, now=NOW + timedelta(minutes=30))
    assert yahoo.calls == 0 and p["price"] == 280.12


def test_price_is_fetched_again_after_an_hour(tmp_path):
    prices.load("AAPL", fetch=FakeYahoo(), cache_dir=tmp_path, now=NOW)
    yahoo = FakeYahoo()
    prices.load("AAPL", fetch=yahoo, cache_dir=tmp_path, now=NOW + timedelta(minutes=61))
    assert yahoo.calls == 1


def test_yahoo_down_uses_the_old_price(tmp_path):
    prices.load("AAPL", fetch=FakeYahoo(), cache_dir=tmp_path, now=NOW)
    down = FakeYahoo(error=ConnectionError("Too Many Requests"))
    p = prices.load("AAPL", fetch=down, cache_dir=tmp_path, now=NOW + timedelta(days=1))
    assert p["date"] == "2026-12-04"


def test_no_price_and_no_saved_copy_raises(tmp_path):
    with pytest.raises(RuntimeError, match="no recent price for XYZ"):
        prices.load("XYZ", fetch=FakeYahoo(table=pd.DataFrame()), cache_dir=tmp_path, now=NOW)
