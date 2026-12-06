"""Report figures, using SEC companyfacts saved on Dec 6, 2026 for Apple and JPMorgan, trimmed
to the tags we use (10-K and 10-Q facts filed since 2016). A fake download stands in for SEC."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.market import reports

FIXTURES = Path(__file__).parent / "fixtures"
AAPL = json.loads((FIXTURES / "sec_companyfacts_AAPL.json").read_text())
JPM = json.loads((FIXTURES / "sec_companyfacts_JPM.json").read_text())
NOW = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def fact(val, end, start=None, form="10-K", filed="2026-02-01"):
    """A made-up SEC fact in SEC's format."""
    f = {"val": val, "end": end, "accn": "0000000000-26-000001", "form": form, "filed": filed}
    if start:
        f["start"] = start
    return f


def facts(**tags):
    """Made-up companyfacts: facts(NetIncomeLoss=[...]) -> SEC's nested format."""
    unit = {"EarningsPerShareDiluted": "USD/shares",
            "WeightedAverageNumberOfDilutedSharesOutstanding": "shares"}
    return {"entityName": "Test Co", "facts": {"us-gaap": {
        tag: {"units": {unit.get(tag, "USD"): fs}} for tag, fs in tags.items()}}}


def test_apple_latest_yearly_report():
    r = reports.parse(AAPL)
    f = r["figures"]
    assert r["period_end"] == "2026-09-26"
    assert f["revenue"]["value"] == 478_834_000_000
    assert f["net_income"]["value"] == 132_175_000_000
    assert f["eps_diluted"]["value"] == 8.98
    assert f["equity"]["value"] == 112_093_000_000
    assert f["shares_diluted"]["value"] == 14_720_306_000
    assert f["revenue"]["accn"] == "0000320193-26-000026"   # the source is kept


def test_apple_old_revenue_tags_are_skipped():
    # Apple's "Revenues" tag stops in 2018 and "SalesRevenueNet" in 2017: the newer tag wins.
    assert reports.parse(AAPL)["figures"]["revenue"]["tag"] == \
        "RevenueFromContractWithCustomerExcludingAssessedTax"


def test_bank_uses_its_own_tags():
    r = reports.parse(JPM)
    f = r["figures"]
    assert r["period_end"] == "2025-12-31"
    assert f["revenue"]["value"] == 182_447_000_000
    assert f["revenue"]["tag"] == "Revenues"                 # two tags give this number; first listed wins
    assert f["net_income"]["value"] == 57_048_000_000
    assert f["equity"]["tag"] == "StockholdersEquity"        # not the other tag, which stops in 2015


def test_quarter_inside_a_yearly_report_is_skipped():
    r = reports.parse(facts(NetIncomeLoss=[
        fact(400, "2025-12-31", start="2025-01-01"),         # the whole year
        fact(90, "2025-12-31", start="2025-10-01"),          # last quarter only: about 90 days
    ]))
    assert r["figures"]["net_income"]["value"] == 400


def test_quarterly_reports_are_ignored():
    r = reports.parse(facts(NetIncomeLoss=[
        fact(400, "2025-12-31", start="2025-01-01"),
        fact(500, "2026-09-30", start="2025-10-01", form="10-Q"),   # newer, but a 10-Q
    ]))
    assert r["figures"]["net_income"]["value"] == 400


def test_figure_from_an_older_year_is_dropped():
    r = reports.parse(facts(
        NetIncomeLoss=[fact(400, "2025-12-31", start="2025-01-01")],
        StockholdersEquity=[fact(900, "2021-12-31")],        # stopped being reported years ago
    ))
    assert r["period_end"] == "2025-12-31"
    assert r["figures"]["equity"] is None


def test_no_yearly_report():
    r = reports.parse(facts(NetIncomeLoss=[fact(5, "2026-06-30", start="2026-04-01", form="10-Q")]))
    assert r["period_end"] is None
    assert all(f is None for f in r["figures"].values())


class FakeFetch:
    """Stands in for sec.get_json. Records the URLs; raises `error` instead if given."""

    def __init__(self, error=None):
        self.error = error
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return AAPL


def test_load_downloads_once_then_uses_the_saved_copy(tmp_path):
    fetch = FakeFetch()
    reports.load(320193, fetch=fetch, cache_dir=tmp_path, now=NOW)
    assert fetch.urls == ["https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"]
    again = FakeFetch()
    r = reports.load(320193, fetch=again, cache_dir=tmp_path, now=NOW + timedelta(hours=5))
    assert again.urls == []
    assert r["figures"]["eps_diluted"]["value"] == 8.98


def test_failed_download_uses_the_old_copy(tmp_path):
    reports.load(320193, fetch=FakeFetch(), cache_dir=tmp_path, now=NOW)
    offline = FakeFetch(error=OSError("no internet"))
    r = reports.load(320193, fetch=offline, cache_dir=tmp_path, now=NOW + timedelta(days=3))
    assert r["period_end"] == "2026-09-26"


def test_failed_download_without_any_copy_raises(tmp_path):
    with pytest.raises(RuntimeError, match="report figures"):
        reports.load(320193, fetch=FakeFetch(error=OSError("no internet")), cache_dir=tmp_path, now=NOW)
