"""P/E, P/S and P/B, calculated by our own code from SEC report figures and the price
(build step 1, R17). No AI and no ready-made ratios from Yahoo: every number can be traced
back to its source.

    P/E = price ÷ earnings per share              how many years of profit the price pays for
    P/S = price ÷ (revenue ÷ shares)              useful when a company has no profit yet
    P/B = price ÷ (equity ÷ shares)               useful for banks

Example (Apple FY2026 report, made-up price of $280.12):
    P/E = 280.12 ÷ 8.98                     = 31.19
    P/S = 280.12 ÷ (478.8B ÷ 14.72B shares) =  8.61
    P/B = 280.12 ÷ (112.1B ÷ 14.72B shares) = 36.79

A ratio is left out (value None, with a reason the user can read) when it would mislead:
- the figure it needs isn't in the report,
- the figure is zero or negative (a loss, or debts bigger than what the company owns),
- the ticker is one of several share types (BRK-B, preferred shares like JPM-PC): the
  report's per-share numbers may be for another type, so the ratio could be off by 1,000x.

Shares are the yearly average from the report, not today's count: a simplification.

Usage (quick manual check, needs SEC_USER_AGENT in .env and internet):
    python -m src.market.ratios AAPL
"""

import sys

from src.market import companies, prices, reports

NAMES = {"pe": "P/E", "ps": "P/S", "pb": "P/B"}


def result(value=None, reason=None) -> dict:
    return {"value": None if value is None else round(value, 2), "reason": reason}


def per_share(report: dict, name: str) -> float | None:
    """A report figure divided by the number of shares, e.g. revenue per share."""
    figure = report["figures"].get(name)
    shares = report["figures"].get("shares_diluted")
    if figure is None or shares is None or shares["value"] <= 0:
        return None
    return figure["value"] / shares["value"]


def calculate(ticker: str, report: dict, price: dict) -> dict:
    """The three ratios for one company. Each is {"value": 31.19, "reason": None}
    or {"value": None, "reason": "why it's left out"}."""
    if "-" in ticker:
        why = (f"{ticker} is one of several share types of this company. The report's "
               "per-share numbers may be for another type, so this ratio could be wrong.")
        return {key: result(reason=why) for key in NAMES}

    p = price["price"]
    eps = report["figures"].get("eps_diluted")
    sales = per_share(report, "revenue")
    book = per_share(report, "equity")

    if eps is None:
        pe = result(reason="Earnings per share isn't in the latest yearly report.")
    elif eps["value"] <= 0:
        pe = result(reason="The company made a loss last year, so P/E has no meaning. Look at P/S instead.")
    else:
        pe = result(p / eps["value"])

    if sales is None:
        ps = result(reason="Revenue or the share count isn't in the latest yearly report.")
    elif sales <= 0:
        ps = result(reason="The company reported no revenue last year.")
    else:
        ps = result(p / sales)

    if book is None:
        pb = result(reason="Equity or the share count isn't in the latest yearly report.")
    elif book <= 0:
        pb = result(reason="The company owes more than it owns (negative equity), so P/B has no meaning.")
    else:
        pb = result(p / book)

    return {"pe": pe, "ps": ps, "pb": pb}


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    company = companies.find(ticker, companies.load())
    if company is None:
        sys.exit(f"No US company with ticker {ticker!r}.")
    report = reports.load(company["cik"])
    price = prices.load(company["ticker"])
    print(f"{companies.label(company)} · price ${price['price']:,} on {price['date']} · "
          f"report for the year ending {report['period_end']}")
    for key, r in calculate(company["ticker"], report, price).items():
        print(f"  {NAMES[key]}  " + (f"{r['value']}" if r["value"] is not None else f"— {r['reason']}"))
