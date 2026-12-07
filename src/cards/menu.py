"""The menu: every piece of data a card can show, and the code that fills it in (build step 2, R10 and R13).

The agent orders from this menu by name ("ratios.pe"). It never sees or writes the numbers:
our code looks each name up in the company's snapshot and builds the card.

    snapshot    all the data for one company, loaded once per decision. The agent's tools, the
                validator and build_card() all read the same snapshot, so the data can't change
                halfway through, and every value belongs to this company, never to a peer.

Menu names have two parts, "<where>.<what>":
    prices.close        the latest closing price          (src/market/prices.py)
    reports.<figure>    a figure from the latest 10-K     (src/market/reports.py)
    ratios.<ratio>      P/E, P/S or P/B                   (src/market/ratios.py)
    filings.<kind>      a link to the latest 10-K / 10-Q  (src/market/filings.py)

Only the valuation and research cards have menu items so far, made from the data built in R17.
What the other 5 cards show is still to be decided.
"""

from dataclasses import dataclass

from src.cards.schema import Card, CardDraft, Item
from src.journal.display import CHECK_NAMES
from src.llm.prompt import PRIORITY_CHECKS
from src.market import filings, prices, ratios, reports


@dataclass(frozen=True)
class MenuItem:
    label: str                  # shown on the open card: "P/E (price ÷ earnings)"
    short: str                  # shown in the closed card's summary line: "P/E"
    kind: str                   # how the value is displayed: "ratio", "money", "per_share" or "link"
    cards: tuple[str, ...]      # which cards may show it
    how_to_read: str            # our hand-written explanation


MENU = {
    "prices.close": MenuItem(
        "Share price", "Price", "per_share", ("valuation",),
        "The price of one share at the last close. On its own it says nothing about cheap or "
        "expensive: the ratios compare it with what the company earns, sells and owns."),
    "reports.revenue": MenuItem(
        "Revenue", "Revenue", "money", ("valuation",),
        "All the money the company took in from sales in its last reported year, before any costs."),
    "reports.net_income": MenuItem(
        "Net income", "Net income", "money", ("valuation",),
        "What was left of revenue after all costs and taxes. A negative number means a loss."),
    "reports.eps_diluted": MenuItem(
        "Earnings per share (EPS)", "EPS", "per_share", ("valuation",),
        "Net income divided by the number of shares: the profit behind each share you'd own. "
        "P/E is built from it."),
    "reports.equity": MenuItem(
        "Equity", "Equity", "money", ("valuation",),
        "What the company owns minus what it owes, also called book value. P/B is built from it."),
    "ratios.pe": MenuItem(
        "P/E (price ÷ earnings)", "P/E", "ratio", ("valuation",),
        "How many years of the company's current yearly profit the share price pays for. It only "
        "means something next to similar companies or the company's own past."),
    "ratios.ps": MenuItem(
        "P/S (price ÷ sales)", "P/S", "ratio", ("valuation",),
        "How many dollars you pay for each dollar of yearly sales. Useful when a company makes no "
        "profit yet, so P/E can't be used."),
    "ratios.pb": MenuItem(
        "P/B (price ÷ book value)", "P/B", "ratio", ("valuation",),
        "How many dollars you pay for each dollar of equity. Most useful for banks, whose value "
        "sits mostly in what they own and lend."),
    "filings.yearly": MenuItem(
        "Latest yearly report (10-K)", "10-K", "link", ("research",),
        "The full yearly report the figures on these cards come from. Its \"Risk Factors\" section "
        "lists what the company itself says could go wrong."),
    "filings.quarterly": MenuItem(
        "Latest quarterly report (10-Q)", "10-Q", "link", ("research",),
        "A shorter update filed after each of the first three quarters. Check it for anything "
        "that changed since the yearly report."),
}

NO_PRICE = "No share price is available right now."
NO_REPORT = "The yearly report figures couldn't be loaded from SEC right now."
NO_FILINGS = "The list of reports couldn't be loaded from SEC right now."


def make_snapshot(ticker: str, report: dict | None, price: dict | None, links: dict | None) -> dict:
    """Puts one company's data together. No downloads, so tests can pass in saved data.
    A part that couldn't be loaded is None; the items that need it get a reason instead of a value."""
    if report is None or price is None:
        why = NO_REPORT if report is None else NO_PRICE
        company_ratios = {key: {"value": None, "reason": why} for key in ratios.NAMES}
    else:
        company_ratios = ratios.calculate(ticker, report, price)
    return {"ticker": ticker, "report": report, "price": price, "filings": links, "ratios": company_ratios}


def load_snapshot(company: dict) -> dict:
    """Everything for one company from companies.search(): saved copies if fresh, else downloads.

    Each part is loaded on its own: if Yahoo is down, the report figures and links still work.
    """
    def attempt(load, *args):
        try:
            return load(*args)
        except RuntimeError:            # no internet and no saved copy, or no SEC_USER_AGENT
            return None

    return make_snapshot(company["ticker"], attempt(reports.load, company["cik"]),
                         attempt(prices.load, company["ticker"]), attempt(filings.load, company["cik"]))


def fmt(value: float, kind: str) -> str:
    """How a value is displayed: ratio 31.19 -> "31.2", money 478834000000 -> "$478.8B",
    per share 8.98 -> "$8.98". A negative amount keeps its sign: "-$1.2B"."""
    if kind == "ratio":
        return f"{value:.1f}"
    sign, v = ("-" if value < 0 else ""), abs(value)
    if kind == "per_share":
        return f"{sign}${v:,.2f}"
    for size, letter in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if v >= size:
            return f"{sign}${v / size:.1f}{letter}"
    return f"{sign}${v:,.0f}"


def resolve(pointer: str, snap: dict) -> dict:
    """Looks one menu name up in the snapshot. The pointer must be on the menu.

    Returns {"value", "shown", "url", "source", "reason"}. "reason" is set, and the rest is
    None, when there's nothing to show, e.g. P/E for a company that made a loss.
    """
    item = MENU[pointer]
    where, what = pointer.split(".", 1)
    report, price = snap["report"], snap["price"]

    def empty(reason):
        return {"value": None, "shown": None, "url": None, "source": None, "reason": reason}

    def found(value, source, shown=None, url=None):
        shown = shown if shown is not None else fmt(value, item.kind)
        return {"value": value, "shown": shown, "url": url, "source": source, "reason": None}

    if where == "prices":
        if price is None:
            return empty(NO_PRICE)
        return found(price["price"], f"Closing price on {price['date']}")
    if where == "reports":
        if report is None:
            return empty(NO_REPORT)
        f = report["figures"].get(what)
        if f is None:
            return empty(f"{item.short} isn't in the latest yearly report.")
        return found(f["value"], f"10-K filed {f['filed']}, year ending {f['end']}")
    if where == "ratios":
        r = snap["ratios"][what]
        if r["value"] is None:
            return empty(r["reason"])
        return found(r["value"], f"Price on {price['date']} and the 10-K for the year ending {report['period_end']}")
    if where == "filings":
        if snap["filings"] is None:
            return empty(NO_FILINGS)
        f = snap["filings"].get(what)
        if f is None:
            return empty(f"No {item.short} was found in SEC's recent filings.")
        return found(None, f"{f['form']} filed {f['filed']}, period ending {f['period_end']}",
                     shown=f"filed {f['filed']}", url=f["url"])
    raise ValueError(f"No rule for menu name {pointer!r}")


def has_warning(check: str, bias: str | None) -> bool:
    """⚠ on cards linked to the note's bias, e.g. FOMO -> valuation, research, time horizon."""
    return check in PRIORITY_CHECKS.get(bias or "", [])


def build_card(draft: CardDraft, snap: dict, bias: str | None) -> Card:
    """The card the user sees, from a draft that passed validator.check().

    The summary line uses the first two items, so the agent's order decides what shows while
    the card is closed: ["ratios.pe", "ratios.ps"] -> "Valuation · P/E 31.2 · P/S 8.6".
    """
    items = []
    for pointer in draft.items:
        r = resolve(pointer, snap)
        items.append(Item(pointer=pointer, label=MENU[pointer].label, value=r["value"], shown=r["shown"],
                          url=r["url"], source=r["source"], how_to_read=MENU[pointer].how_to_read))
    title = CHECK_NAMES[draft.check]
    warning = has_warning(draft.check, bias)
    parts = [title] + [f"{MENU[i.pointer].short} {i.shown}" for i in items[:2]]
    summary = " · ".join(parts) + (" ⚠" if warning else "")
    return Card(check=draft.check, title=title, items=items, summary=summary, warning=warning, available=True)


def unavailable_card(check: str, bias: str | None) -> Card:
    """Shown when the agent's draft failed the validator twice."""
    title = CHECK_NAMES[check]
    warning = has_warning(check, bias)
    return Card(check=check, title=title, items=[], warning=warning, available=False,
                summary=f"{title} · data not available" + (" ⚠" if warning else ""),
                note="The data for this card isn't available for this company right now.")
