"""The latest share price, from Yahoo Finance through the yfinance library (build step 1, R17).

SEC has the report figures but no prices, so prices come from Yahoo. yfinance is free but
unofficial: Yahoo can change or limit it at any time. That is why every price is saved
(cached) for an hour, and why an older saved price is used if a new one can't be fetched.

What we keep, e.g. for Apple:
    {"ticker": "AAPL", "price": 280.12, "date": "2026-12-04"}
"date" is the trading day the price is from, so a card can say "price on 4 Dec 2026".

Usage (quick manual check, needs internet):
    python -m src.market.prices AAPL
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

from src.market import cache

MAX_AGE = timedelta(hours=1)    # prices move during the day; an hour old is fine for a journal


def yahoo_history(ticker: str) -> pd.DataFrame:
    """Daily prices for the last 5 days: one row per trading day, columns Open, High, Low,
    Close, Volume. 5 days, not 1: on a weekend or holiday the last trading day was earlier."""
    return yf.Ticker(ticker).history(period="5d")


def parse(ticker: str, history: pd.DataFrame) -> dict | None:
    """Yahoo's price table -> the latest closing price and its date. None if there is none."""
    if "Close" not in history:
        return None
    closes = history["Close"].dropna()     # a day without a price (NaN) is skipped
    if closes.empty:
        return None
    return {"ticker": ticker, "price": round(float(closes.iloc[-1]), 4),
            "date": closes.index[-1].date().isoformat()}


def load(ticker: str, fetch=None, cache_dir: Path = cache.CACHE_DIR, now: datetime | None = None) -> dict:
    """The latest price for one ticker. Uses the saved copy if it is less than an hour old.

    fetch: stands in for yahoo_history in tests, so tests never go online.
    """
    ticker = ticker.strip().upper()
    name = f"price_{ticker}"
    fresh = cache.read(name, MAX_AGE, cache_dir, now)
    if fresh is not None:
        return fresh
    fetch = fetch or yahoo_history
    try:
        price = parse(ticker, fetch(ticker))
        if price is None:
            raise ValueError(f"Yahoo Finance returned no recent price for {ticker}")
    except Exception as e:
        old = cache.read(name, None, cache_dir, now)
        if old is not None:
            return old
        raise RuntimeError(f"Could not get a price for {ticker}: {e}") from e
    cache.write(name, price, cache_dir, now)
    return price


if __name__ == "__main__":
    p = load(sys.argv[1] if len(sys.argv) > 1 else "AAPL")
    print(f"{p['ticker']}: ${p['price']:,} (closing price on {p['date']})")
