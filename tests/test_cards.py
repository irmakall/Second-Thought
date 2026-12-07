"""Card drafts, the validator and the card builder, using saved SEC files (Apple, JPMorgan) and
made-up prices. No network and no API key."""

import json
from pathlib import Path

import pytest

from src.cards import menu, validator
from src.cards.schema import CardDraft
from src.journal.display import CHECK_NAMES
from src.market import filings, reports

FIXTURES = Path(__file__).parent / "fixtures"


def saved(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def snapshot(ticker: str, price: float | None = None) -> dict:
    """A company's snapshot from the saved SEC files and a made-up price."""
    report = reports.parse(saved(f"sec_companyfacts_{ticker}.json"))
    links = filings.parse(saved(f"sec_submissions_{ticker}.json"))
    p = None if price is None else {"ticker": ticker, "price": price, "date": "2026-12-04"}
    return menu.make_snapshot(ticker, report, p, links)


AAPL = snapshot("AAPL", 280.12)
JPM = snapshot("JPM", 300.0)


def loss_maker() -> dict:
    """A made-up company that lost money last year: P/E is empty, P/S still works."""
    figures = {"revenue": 1000, "net_income": -150, "eps_diluted": -1.5, "equity": 500, "shares_diluted": 100}
    report = {"period_end": "2025-12-31",
              "figures": {name: {"value": v, "end": "2025-12-31", "filed": "2026-02-20"} for name, v in figures.items()}}
    return menu.make_snapshot("XYZ", report, {"ticker": "XYZ", "price": 20.0, "date": "2026-12-04"}, {})


# --- valid drafts -> cards ---------------------------------------------------------------

def test_valuation_card_for_apple():
    draft, errors = validator.check({"check": "valuation", "items": ["ratios.pe", "ratios.ps", "reports.revenue"]}, AAPL)
    assert errors == []
    card = menu.build_card(draft, AAPL, bias="no_bias")
    assert card.title == "Valuation" and card.available and not card.warning
    pe, ps, revenue = card.items
    assert (pe.value, pe.shown) == (31.19, "31.2")                  # 280.12 / 8.98, computed by code
    assert ps.shown == "8.6"
    assert (revenue.value, revenue.shown) == (478834000000, "$478.8B")
    assert revenue.source == "10-K filed 2026-11-03, year ending 2026-09-26"
    assert pe.source == "Price on 2026-12-04 and the 10-K for the year ending 2026-09-26"
    assert card.summary == "Valuation · P/E 31.2 · P/S 8.6"         # first two items, in the agent's order


def test_research_card_links_to_the_real_reports():
    draft, errors = validator.check({"check": "research", "items": ["filings.yearly", "filings.quarterly"]}, AAPL)
    assert errors == []
    card = menu.build_card(draft, AAPL, bias=None)
    yearly = card.items[0]
    assert yearly.value is None
    assert yearly.url == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm"
    assert card.summary == "Research · 10-K filed 2026-11-03 · 10-Q filed 2026-07-31"


def test_bank_card_with_pb():
    draft, errors = validator.check({"check": "valuation", "items": ["ratios.pb", "reports.equity"]}, JPM)
    assert errors == []
    card = menu.build_card(draft, JPM, bias=None)
    assert card.items[0].value == pytest.approx(300 / (362438000000 / 2781500000), abs=0.01)
    assert card.items[1].shown == "$362.4B"


@pytest.mark.parametrize("bias, check, warned", [
    ("fomo", "valuation", True), ("fomo", "research", True), ("fomo", "position_size", False),
    ("loss_aversion", "valuation", False), ("no_bias", "valuation", False), (None, "valuation", False),
])
def test_warning_follows_the_bias(bias, check, warned):
    assert menu.has_warning(check, bias) is warned


def test_warning_shows_in_the_summary():
    draft, _ = validator.check({"check": "valuation", "items": ["ratios.pe"]}, AAPL)
    assert menu.build_card(draft, AAPL, bias="fomo").summary == "Valuation · P/E 31.2 ⚠"


def test_unavailable_card():
    card = menu.unavailable_card("valuation", bias="anchoring")
    assert not card.available and card.items == []
    assert card.summary == "Valuation · data not available ⚠"


# --- the numbers rule: nowhere to put a number --------------------------------------------

def test_a_number_from_the_agent_is_rejected():
    draft, errors = validator.check({"check": "valuation", "items": ["ratios.pe"], "pe": 52}, AAPL)
    assert draft is None
    assert errors == ["'pe' is not a field. A draft has only 'check' and 'items': code fills in every number."]


def test_items_must_be_menu_names_not_objects():
    _, errors = validator.check({"check": "valuation", "items": [{"pointer": "ratios.pe", "value": 52}]}, AAPL)
    assert len(errors) == 1 and errors[0].startswith("'items' must be a list of menu names")


# --- other errors go back to the agent ----------------------------------------------------

def test_unknown_card():
    _, errors = validator.check({"check": "price_target", "items": ["ratios.pe"]}, AAPL)
    assert errors[0].startswith("'price_target' is not a card. Use one of: thesis, invalidation, valuation")


def test_missing_fields():
    _, errors = validator.check({"check": "valuation"}, AAPL)
    assert errors == ["'items' is missing. A draft needs 'check' (which card) and 'items' (menu names)."]


def test_not_an_object():
    _, errors = validator.check("valuation: P/E", AAPL)
    assert errors[0].startswith("A draft must be an object")


def test_made_up_menu_name():
    _, errors = validator.check({"check": "valuation", "items": ["reports.eps_basic"]}, AAPL)
    assert errors[0].startswith("'reports.eps_basic' is not on the menu. For the valuation card, pick from: prices.close,")


def test_item_on_the_wrong_card():
    _, errors = validator.check({"check": "research", "items": ["ratios.pe"]}, AAPL)
    assert errors == ["'ratios.pe' (P/E) can't go on the research card. It belongs on: valuation."]


def test_empty_value_says_what_to_pick_instead():
    snap = loss_maker()
    _, errors = validator.check({"check": "valuation", "items": ["ratios.pe"]}, snap)
    assert errors == ["'ratios.pe' has no value for XYZ: The company made a loss last year, "
                      "so P/E has no meaning. Look at P/S instead."]
    draft, errors = validator.check({"check": "valuation", "items": ["ratios.ps"]}, snap)   # the fix works
    assert errors == [] and menu.build_card(draft, snap, None).items[0].shown == "2.0"     # 20 / (1000 / 100)


def test_no_price_means_no_ratios():
    snap = snapshot("AAPL", price=None)
    _, errors = validator.check({"check": "valuation", "items": ["ratios.pe", "prices.close", "reports.revenue"]}, snap)
    assert errors == ["'ratios.pe' has no value for AAPL: No share price is available right now.",
                      "'prices.close' has no value for AAPL: No share price is available right now."]


def test_missing_report_link():
    _, errors = validator.check({"check": "research", "items": ["filings.yearly"]}, loss_maker())
    assert errors == ["'filings.yearly' has no value for XYZ: No 10-K was found in SEC's recent filings."]


def test_empty_and_duplicate_items():
    _, errors = validator.check({"check": "valuation", "items": []}, AAPL)
    assert errors[0].startswith("The valuation card has no items. For the valuation card, pick from:")
    _, errors = validator.check({"check": "valuation", "items": ["ratios.pe", "ratios.pe"]}, AAPL)
    assert errors == ["'ratios.pe' is listed more than once. List each item once."]


def test_card_without_menu_items_yet():
    _, errors = validator.check({"check": "thesis", "items": ["ratios.pe"]}, AAPL)
    assert errors == ["'ratios.pe' (P/E) can't go on the thesis card. It belongs on: valuation."]
    _, errors = validator.check({"check": "thesis", "items": []}, AAPL)
    assert errors == ["The thesis card has no items. Nothing on the menu can go on the thesis card yet."]


def test_every_error_is_returned_at_once():
    _, errors = validator.check({"check": "research", "items": ["ratios.pe", "reports.eps_basic"]}, AAPL)
    assert len(errors) == 2       # the agent fixes everything in one retry, not one error per try


# --- the menu itself ----------------------------------------------------------------------

def test_every_menu_item_works_for_apple():
    for name, item in menu.MENU.items():
        assert set(item.cards) <= set(CHECK_NAMES), name
        assert item.kind in {"ratio", "money", "per_share", "link"}, name
        assert menu.resolve(name, AAPL)["reason"] is None, name


@pytest.mark.parametrize("value, kind, shown", [
    (31.19, "ratio", "31.2"), (8.98, "per_share", "$8.98"), (-1.5, "per_share", "-$1.50"),
    (478834000000, "money", "$478.8B"), (-1200000000, "money", "-$1.2B"),
    (2.5e12, "money", "$2.5T"), (950000000, "money", "$950.0M"), (12345, "money", "$12,345"),
])
def test_fmt(value, kind, shown):
    assert menu.fmt(value, kind) == shown
