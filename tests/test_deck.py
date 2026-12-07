"""The 7-card deck built by the fixed rule (step 3), using the same saved data as test_cards.py."""

import pytest

from src.cards import deck, menu
from src.journal.display import CHECK_NAMES, md_safe
from tests import test_cards as saved      # module import: its tests aren't collected twice

PRICE = {"ticker": "AAPL", "price": 280.12, "date": "2026-12-04"}


def summaries(cards):
    return [c.summary for c in cards]


def test_all_seven_cards_in_the_fixed_order():
    cards = deck.build_deck(saved.AAPL, bias=None)
    assert [c.check for c in cards] == ["thesis", "research", "valuation", "invalidation",
                                        "time_horizon", "position_size", "opportunity_cost"]
    assert set(deck.CARD_ORDER) == set(CHECK_NAMES)


def test_apple_deck():
    thesis, research, valuation, *_ = deck.build_deck(saved.AAPL, bias=None)
    assert thesis.summary == "Thesis · coming later" and thesis.note
    assert research.summary == "Research · 10-K filed 2026-11-03 · 10-Q filed 2026-07-31"
    assert valuation.summary == "Valuation · P/E 31.2 · P/S 8.6"
    assert [i.pointer for i in valuation.items] == list(deck.PREFERRED["valuation"])


def test_loss_maker_gets_ps_first():
    cards = deck.build_deck(saved.loss_maker(), bias=None)
    valuation = cards[2]
    assert valuation.summary == "Valuation · P/S 2.0 · P/B 4.0"            # P/E dropped: the company lost money
    assert "ratios.pe" not in [i.pointer for i in valuation.items]
    assert [i.shown for i in valuation.items if i.pointer == "reports.net_income"] == ["-$150"]
    assert cards[1].summary == "Research · data not available"              # no report links for XYZ


def test_warnings_follow_the_bias_on_every_card():
    cards = deck.build_deck(saved.AAPL, bias="fomo")                         # fomo -> valuation, research, time horizon
    assert [c.check for c in cards if c.warning] == ["research", "valuation", "time_horizon"]
    assert all(c.summary.endswith(" ⚠") == c.warning for c in cards)


def test_no_data_at_all():
    cards = deck.build_deck(None, bias=None)
    assert len(cards) == 7 and not any(c.available for c in cards)
    assert cards[2].summary == "Valuation · data not available"


def test_report_missing_but_price_works():
    snap = menu.make_snapshot("AAPL", None, PRICE, None)
    valuation = deck.build_deck(snap, bias=None)[2]
    assert [i.pointer for i in valuation.items] == ["prices.close"]
    assert valuation.summary == "Valuation · Price $280.12"
    assert menu.resolve("ratios.pe", snap)["reason"] == menu.NO_REPORT
    assert menu.resolve("filings.yearly", snap)["reason"] == menu.NO_FILINGS


def test_load_snapshot_keeps_the_parts_that_worked(monkeypatch):
    def offline(*args):
        raise RuntimeError("no internet")
    monkeypatch.setattr(menu.prices, "load", offline)
    monkeypatch.setattr(menu.reports, "load", lambda cik: saved.AAPL["report"])
    monkeypatch.setattr(menu.filings, "load", lambda cik: saved.AAPL["filings"])
    snap = menu.load_snapshot({"ticker": "AAPL", "cik": 320193})
    assert snap["price"] is None
    assert menu.resolve("ratios.pe", snap)["reason"] == menu.NO_PRICE
    assert menu.resolve("reports.revenue", snap)["shown"] == "$478.8B"


@pytest.mark.parametrize("check, items", deck.PREFERRED.items())
def test_preferred_items_are_on_the_menu_and_allowed(check, items):
    for pointer in items:
        assert check in menu.MENU[pointer].cards, pointer


def test_md_safe():
    assert md_safe("Price $280.12 · Revenue $478.8B") == "Price \\$280.12 · Revenue \\$478.8B"
