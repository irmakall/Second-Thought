"""A company's key figures from its latest yearly report (10-K), from SEC (build step 1, R17).

SEC's "companyfacts" file has every number from every report a company has filed. Each
number is labeled with a standard name (a tag), e.g. "NetIncomeLoss". We keep 5 numbers
from the newest yearly report:

    revenue         all money from sales                 Apple, FY2026: $478.8 billion
    net_income      profit left after all costs          Apple, FY2026: $132.2 billion
    eps_diluted     net income per share                 Apple, FY2026: $8.98
    equity          what it owns minus what it owes      Apple, FY2026: $112.1 billion
    shares_diluted  number of shares (yearly average)    Apple, FY2026: 14.72 billion

Each figure keeps its source (tag, report number, filing date), so the validator can later
check a card's numbers against it.

Not covered yet: foreign companies that file a 20-F instead of a 10-K.

Usage (quick manual check, needs SEC_USER_AGENT in .env):
    python -m src.market.reports AAPL
"""

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from src.market import cache, companies, sec

FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
MAX_AGE = timedelta(days=1)          # a new yearly report can appear any day
YEARLY_FORMS = {"10-K", "10-K/A"}    # 10-K/A: a corrected 10-K

# For each figure: the tags companies use for it, and its unit. Companies switch tags over the
# years (Apple used "SalesRevenueNet" until 2017, "Revenues" until 2018), so we look at all of
# them and keep the newest number. If two tags give the same year, the first one listed wins.
FIGURES = {
    "revenue": (["Revenues",
                 "RevenueFromContractWithCustomerExcludingAssessedTax",
                 "RevenueFromContractWithCustomerIncludingAssessedTax",
                 "SalesRevenueNet",
                 "RevenuesNetOfInterestExpense"], "USD"),
    "net_income": (["NetIncomeLoss", "ProfitLoss"], "USD"),
    "eps_diluted": (["EarningsPerShareDiluted"], "USD/shares"),
    "equity": (["StockholdersEquity",
                "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"], "USD"),
    "shares_diluted": (["WeightedAverageNumberOfDilutedSharesOutstanding"], "shares"),
}


def is_yearly(fact: dict) -> bool:
    """True if the number comes from a yearly report and covers a whole year.

    A 10-K also lists some numbers for a single quarter: those are about 90 days long.
    Figures like equity are a value on one day (no start date), so they always pass.
    """
    if fact.get("form") not in YEARLY_FORMS:
        return False
    if "start" not in fact:
        return True
    days = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days
    return 350 <= days <= 380


def newest(raw: dict, tags: list[str], unit: str) -> dict | None:
    """The newest yearly number across the given tags, with its source. None if there is none."""
    gaap = raw.get("facts", {}).get("us-gaap", {})
    best_key, best = None, None
    for i, tag in enumerate(tags):
        for fact in gaap.get(tag, {}).get("units", {}).get(unit, []):
            if not is_yearly(fact):
                continue
            key = (fact["end"], fact["filed"], -i)   # newest year, then newest filing, then tag order
            if best_key is None or key > best_key:
                best_key = key
                best = {"value": fact["val"], "tag": tag, "end": fact["end"],
                        "accn": fact["accn"], "form": fact["form"], "filed": fact["filed"]}
    return best


def parse(raw: dict) -> dict:
    """SEC's companyfacts file -> the 5 figures from the newest yearly report.

    period_end is the last day of that report's year. A figure from an older year is
    dropped (set to None): a card would otherwise show an old number as if it were current.
    """
    figures = {name: newest(raw, tags, unit) for name, (tags, unit) in FIGURES.items()}
    found = [f for f in figures.values() if f is not None]
    period_end = max((f["end"] for f in found), default=None)
    for name, f in figures.items():
        if f is not None and f["end"] != period_end:
            figures[name] = None
    return {"company": raw.get("entityName", ""), "period_end": period_end, "figures": figures}


def load(cik: int, fetch=None, cache_dir: Path = cache.CACHE_DIR, now: datetime | None = None) -> dict:
    """The figures for one company. Uses the saved copy if it is less than a day old.

    Only the 5 figures are saved, not SEC's whole file (Apple's is 3.7 MB).
    fetch: stands in for sec.get_json in tests, so tests never go online.
    """
    name = f"sec_report_{int(cik)}"
    fresh = cache.read(name, MAX_AGE, cache_dir, now)
    if fresh is not None:
        return fresh
    fetch = fetch or sec.get_json
    try:
        report = parse(fetch(FACTS_URL.format(cik=sec.cik10(cik))))
    except Exception as e:
        old = cache.read(name, None, cache_dir, now)
        if old is not None:
            return old
        raise RuntimeError(f"Could not download report figures from SEC: {e}") from e
    cache.write(name, report, cache_dir, now)
    return report


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    company = companies.find(ticker, companies.load())
    if company is None:
        sys.exit(f"No US company with ticker {ticker!r}.")
    report = load(company["cik"])
    print(f"{companies.label(company)} · yearly report for the year ending {report['period_end']}")
    for fig_name, f in report["figures"].items():
        print(f"  {fig_name:<15} " + (f"{f['value']:>20,} ({f['tag']}, filed {f['filed']})"
                                       if f else "not available"))
