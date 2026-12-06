"""Report links, using SEC submissions files saved on Dec 6, 2026 for Apple and JPMorgan,
trimmed to their 10-K / 10-Q filings plus 30 other filings each. A fake download stands in for SEC."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.market import filings, reports

FIXTURES = Path(__file__).parent / "fixtures"
AAPL = json.loads((FIXTURES / "sec_submissions_AAPL.json").read_text())
JPM = json.loads((FIXTURES / "sec_submissions_JPM.json").read_text())
NOW = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def test_document_url():
    assert filings.document_url(320193, "0000320193-26-000026", "aapl-20260926.htm") == \
        "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm"


def test_apple_latest_reports():
    links = filings.parse(AAPL)
    assert links["yearly"]["filed"] == "2026-11-03"
    assert links["yearly"]["period_end"] == "2026-09-26"
    assert links["yearly"]["url"].endswith("/aapl-20260926.htm")
    assert links["quarterly"]["filed"] == "2026-07-31"
    assert links["quarterly"]["period_end"] == "2026-06-27"


def test_bank_report_is_found_among_other_filings():
    # JPMorgan's newest filings are paperwork for products it sells (forms FWP, 424B2, ...);
    # the 10-K is far further down the list.
    assert JPM["filings"]["recent"]["form"][:5] == ["FWP", "424B2", "424B2", "424B2", "424B2"]
    links = filings.parse(JPM)
    assert links["yearly"]["accn"] == "0001628280-26-008131"
    assert links["yearly"]["period_end"] == "2025-12-31"


def test_link_matches_the_report_the_figures_came_from():
    # The yearly link and the report figures point to the same 10-K.
    figures = reports.parse(json.loads((FIXTURES / "sec_companyfacts_AAPL.json").read_text()))
    assert filings.parse(AAPL)["yearly"]["accn"] == figures["figures"]["revenue"]["accn"]


def test_no_reports_found():
    raw = {"cik": 1, "name": "Test Co", "filings": {"recent": {
        "form": ["8-K", "4"], "accessionNumber": ["a", "b"], "filingDate": ["2026-01-01"] * 2,
        "reportDate": ["", ""], "primaryDocument": ["x.htm", "y.htm"]}}}
    links = filings.parse(raw)
    assert links["yearly"] is None and links["quarterly"] is None


def fake_fetch(urls, error=None):
    def fetch(url):
        urls.append(url)
        if error:
            raise error
        return AAPL
    return fetch


def test_load_downloads_once_then_uses_the_saved_copy(tmp_path):
    urls = []
    filings.load(320193, fetch=fake_fetch(urls), cache_dir=tmp_path, now=NOW)
    assert urls == ["https://data.sec.gov/submissions/CIK0000320193.json"]
    again = []
    links = filings.load(320193, fetch=fake_fetch(again), cache_dir=tmp_path, now=NOW + timedelta(hours=5))
    assert again == [] and links["yearly"]["filed"] == "2026-11-03"


def test_failed_download_uses_the_old_copy(tmp_path):
    filings.load(320193, fetch=fake_fetch([]), cache_dir=tmp_path, now=NOW)
    offline = fake_fetch([], error=OSError("no internet"))
    links = filings.load(320193, fetch=offline, cache_dir=tmp_path, now=NOW + timedelta(days=3))
    assert links["yearly"] is not None


def test_failed_download_without_any_copy_raises(tmp_path):
    with pytest.raises(RuntimeError, match="list of reports"):
        filings.load(320193, fetch=fake_fetch([], error=OSError("x")), cache_dir=tmp_path, now=NOW)
