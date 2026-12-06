"""Links to a company's latest reports on sec.gov, so the user can read them (build step 1, R17).

SEC's "submissions" file lists every document a company has filed, newest first. For each one
it gives the form type (10-K, 10-Q, 8-K, ...), the report's ID number (accn), the dates, and
the name of the main document. With those we can link straight to the readable report:

    https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm
                                            ^ CIK  ^ accn without dashes ^ main document

We keep two links per company:
    yearly      the latest 10-K    Apple: filed 2026-11-03, for the year ending 2026-09-26
    quarterly   the latest 10-Q    Apple: filed 2026-07-31, for the quarter ending 2026-06-27

Usage (quick manual check, needs SEC_USER_AGENT in .env):
    python -m src.market.filings AAPL
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

from src.market import cache, companies, sec

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
DOCUMENT_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{document}"
MAX_AGE = timedelta(days=1)
# Original reports only. A corrected one (10-K/A) often holds just a few changed pages.
FORMS = {"yearly": "10-K", "quarterly": "10-Q"}


def document_url(cik: int, accn: str, document: str) -> str:
    """Link to a report's main document. SEC's folder name is the accn without dashes."""
    return DOCUMENT_URL.format(cik=int(cik), folder=accn.replace("-", ""), document=document)


def parse(raw: dict) -> dict:
    """SEC's submissions file -> the latest yearly and quarterly report, or None for each.

    SEC stores the list as columns: recent["form"][i], recent["accessionNumber"][i], ... all
    describe filing number i. Filings are newest first, so the first match is the latest.
    Only the last year (or last 1,000 filings, whichever is more) is in "recent"; a report
    older than that is not looked up and counts as not found.
    """
    recent = raw.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    links = {}
    for kind, form in FORMS.items():
        links[kind] = None
        for i, f in enumerate(forms):
            if f == form:
                accn = recent["accessionNumber"][i]
                links[kind] = {"form": form, "accn": accn,
                               "filed": recent["filingDate"][i],
                               "period_end": recent["reportDate"][i],
                               "url": document_url(raw["cik"], accn, recent["primaryDocument"][i])}
                break
    return {"company": raw.get("name", ""), **links}


def load(cik: int, fetch=None, cache_dir: Path = cache.CACHE_DIR, now: datetime | None = None) -> dict:
    """The links for one company. Uses the saved copy if it is less than a day old.

    Only the two links are saved, not SEC's whole list (JPMorgan's is 4.5 MB).
    fetch: stands in for sec.get_json in tests, so tests never go online.
    """
    name = f"sec_filings_{int(cik)}"
    fresh = cache.read(name, MAX_AGE, cache_dir, now)
    if fresh is not None:
        return fresh
    fetch = fetch or sec.get_json
    try:
        links = parse(fetch(SUBMISSIONS_URL.format(cik=sec.cik10(cik))))
    except Exception as e:
        old = cache.read(name, None, cache_dir, now)
        if old is not None:
            return old
        raise RuntimeError(f"Could not download the list of reports from SEC: {e}") from e
    cache.write(name, links, cache_dir, now)
    return links


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    company = companies.find(ticker, companies.load())
    if company is None:
        sys.exit(f"No US company with ticker {ticker!r}.")
    links = load(company["cik"])
    print(companies.label(company))
    for kind in FORMS:
        f = links[kind]
        print(f"  {kind:<10} " + (f"{f['form']} filed {f['filed']} (period ending {f['period_end']})\n"
                                  f"             {f['url']}" if f else "not found"))
