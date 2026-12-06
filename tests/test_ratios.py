"""Ratios, using Apple's saved SEC figures and made-up prices and figures. Pure arithmetic: no network."""

import json
from pathlib import Path

import pytest

from src.market import ratios, reports

AAPL = reports.parse(json.loads((Path(__file__).parent / "fixtures" / "sec_companyfacts_AAPL.json").read_text()))
PRICE = {"ticker": "AAPL", "price": 280.12, "date": "2026-12-04"}     # made-up price


def report(**values):
    """Made-up report figures: report(eps_diluted=2.0, revenue=100, ...)."""
    return {"period_end": "2025-12-31",
            "figures": {name: ({"value": values[name]} if name in values else None)
                        for name in reports.FIGURES}}


def test_apple_ratios():
    r = ratios.calculate("AAPL", AAPL, PRICE)
    assert r["pe"] == {"value": 31.19, "reason": None}     # 280.12 / 8.98
    assert r["ps"]["value"] == 8.61                         # 280.12 / (478.834B / 14.720306B)
    assert r["pb"]["value"] == 36.79                        # 280.12 / (112.093B / 14.720306B)


def test_loss_making_company_has_no_pe():
    r = ratios.calculate("XYZ", report(eps_diluted=-1.5, revenue=1000, equity=500, shares_diluted=100), PRICE)
    assert r["pe"]["value"] is None and "loss" in r["pe"]["reason"]
    assert r["ps"]["value"] == pytest.approx(28.01)         # P/S still works: 280.12 / (1000 / 100)


def test_negative_equity_has_no_pb():
    r = ratios.calculate("XYZ", report(eps_diluted=2, revenue=1000, equity=-50, shares_diluted=100), PRICE)
    assert r["pb"]["value"] is None and "owes more than it owns" in r["pb"]["reason"]


def test_missing_figures():
    r = ratios.calculate("XYZ", report(eps_diluted=2), PRICE)   # no revenue, equity or shares
    assert r["pe"]["value"] == pytest.approx(140.06)
    assert r["ps"]["value"] is None and r["pb"]["value"] is None
    assert "isn't in the latest yearly report" in r["ps"]["reason"]


@pytest.mark.parametrize("ticker", ["BRK-B", "JPM-PC"])
def test_share_types_get_no_ratios(ticker):
    # BRK-B's price is per B share, but Berkshire reports EPS per A share: P/E would be ~0.01.
    r = ratios.calculate(ticker, report(eps_diluted=40_000, revenue=1, equity=1, shares_diluted=1), PRICE)
    assert all(v["value"] is None and "several share types" in v["reason"] for v in r.values())
