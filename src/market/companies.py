"""The list of US companies, from SEC's company_tickers.json (build step 1).

One row per ticker: ticker, company name and SEC's number for the company (CIK), e.g.
    {"ticker": "AAPL", "name": "Apple Inc.", "cik": 320193}

Used for:
- the stock picker: the user types "apple" or "aapl" and picks from the matches (search),
- checking that a ticker exists ("APPL" is a typo: not found),
- finding a company's reports later: SEC files them under the CIK, not the ticker.

The file has about 10,000 rows and is under 1 MB. It is downloaded at most once a day
and saved in data/cache/. If a fresh download fails, an older saved copy is used.

Usage (quick manual check, needs SEC_USER_AGENT in .env):
    python -m src.market.companies AAPL
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

from src.market import cache, sec

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
CACHE_NAME = "sec_company_tickers"
MAX_AGE = timedelta(days=1)   # new companies appear and tickers change (FB became META in 2022)


def parse(raw: dict) -> list[dict]:
    """SEC's format -> simple rows, in SEC's order (biggest companies first).

    SEC's format: {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}, ...}
    """
    rows = (raw[key] for key in sorted(raw, key=int))
    return [{"ticker": r["ticker"].upper(), "name": r["title"], "cik": int(r["cik_str"])}
            for r in rows]


def load(fetch=None, cache_dir: Path = cache.CACHE_DIR, now: datetime | None = None) -> list[dict]:
    """All companies. Uses the saved copy if it is less than a day old, else downloads.

    fetch: stands in for sec.get_json in tests, so tests never go online.
    """
    fresh = cache.read(CACHE_NAME, MAX_AGE, cache_dir, now)
    if fresh is not None:
        return fresh
    fetch = fetch or sec.get_json
    try:
        rows = parse(fetch(TICKERS_URL))
    except Exception as e:
        old = cache.read(CACHE_NAME, None, cache_dir, now)
        if old is not None:
            return old
        raise RuntimeError(f"Could not download the company list from SEC: {e}") from e
    cache.write(CACHE_NAME, rows, cache_dir, now)
    return rows


def find(ticker: str, companies: list[dict]) -> dict | None:
    """The company with this ticker, or None. Case and spaces don't matter: ' aapl ' finds AAPL."""
    wanted = ticker.strip().upper()
    return next((c for c in companies if c["ticker"] == wanted), None)


def search(query: str, companies: list[dict], limit: int = 10) -> list[dict]:
    """Companies that match what the user typed, best matches first.

    Matches are sorted into 4 groups, in this order:
      1. the ticker is exactly what was typed      "aapl"  -> AAPL
      2. the ticker starts with it                 "goog"  -> GOOGL
      3. the company name starts with it           "apple" -> Apple Inc.
      4. a word in the name starts with it         "chase" -> JPMORGAN CHASE & CO
    Inside a group, SEC's order is kept, so bigger companies come first.
    Text in the middle of a word doesn't count: "pple" finds nothing.
    """
    q = query.strip().lower()
    if not q:
        return []
    groups = ([], [], [], [])
    for c in companies:
        ticker, name = c["ticker"].lower(), c["name"].lower()
        if ticker == q:
            groups[0].append(c)
        elif ticker.startswith(q):
            groups[1].append(c)
        elif name.startswith(q):
            groups[2].append(c)
        elif any(word.startswith(q) for word in name.split()):
            groups[3].append(c)
    return [c for group in groups for c in group][:limit]


def label(company: dict) -> str:
    """How a company is shown in the picker: 'AAPL · Apple Inc.'"""
    return f"{company['ticker']} · {company['name']}"


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    all_companies = load()
    match = find(ticker, all_companies)
    print(f"{len(all_companies)} companies in the list.")
    print(label(match) + f" (CIK {match['cik']})" if match else f"No US company with ticker {ticker!r}.")
