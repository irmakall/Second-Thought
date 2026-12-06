"""Company list, using 8 real rows saved from SEC's company_tickers.json on Dec 3, 2026
(the real file has about 10,000). A fake download stands in for SEC: no network."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.market import companies

RAW = json.loads((Path(__file__).parent / "fixtures" / "sec_company_tickers.json").read_text())
NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


class FakeFetch:
    """Stands in for sec.get_json. Counts downloads; raises `error` instead if given."""

    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    def __call__(self, url):
        self.calls += 1
        if self.error:
            raise self.error
        return RAW


def test_parse_keeps_sec_order_and_fields():
    rows = companies.parse(RAW)
    assert len(rows) == 8
    assert rows[0] == {"ticker": "AAPL", "name": "Apple Inc.", "cik": 320193}
    assert rows[-1]["ticker"] == "JPM"            # key "11" comes after "9", not after "1"


def test_find_ignores_case_and_spaces():
    rows = companies.parse(RAW)
    assert companies.find(" aapl ", rows)["name"] == "Apple Inc."
    assert companies.find("brk-b", rows)["cik"] == 1067983
    assert companies.find("APPL", rows) is None   # a common typo: no such ticker


def tickers(results):
    return [c["ticker"] for c in results]


def test_search_by_ticker_or_name():
    rows = companies.parse(RAW)
    assert tickers(companies.search("aapl", rows)) == ["AAPL"]      # exact ticker
    assert tickers(companies.search(" Apple ", rows)) == ["AAPL"]   # name; case and spaces don't matter
    assert tickers(companies.search("goog", rows)) == ["GOOGL"]     # start of a ticker
    assert tickers(companies.search("chase", rows)) == ["JPM"]      # a word inside the name


def test_search_finds_nothing():
    rows = companies.parse(RAW)
    assert companies.search("pple", rows) == []     # middle of a word doesn't count
    assert companies.search("xyzxyz", rows) == []
    assert companies.search("   ", rows) == []      # empty box: no list yet


def test_search_exact_ticker_comes_first():
    # Made-up rows: the fund comes first in the list, but typing "meta" means META.
    rows = [{"ticker": "METV", "name": "Roundhill Ball Metaverse ETF", "cik": 1},
            {"ticker": "META", "name": "Meta Platforms, Inc.", "cik": 2}]
    assert tickers(companies.search("meta", rows)) == ["META", "METV"]


def test_search_limit():
    rows = companies.parse(RAW)
    assert tickers(companies.search("a", rows)) == ["AAPL", "GOOGL"]   # Apple; Alphabet by name
    assert len(companies.search("a", rows, limit=1)) == 1


def test_label():
    assert companies.label({"ticker": "AAPL", "name": "Apple Inc.", "cik": 320193}) == "AAPL · Apple Inc."


def test_first_load_downloads_and_saves(tmp_path):
    fetch = FakeFetch()
    rows = companies.load(fetch=fetch, cache_dir=tmp_path, now=NOW)
    assert fetch.calls == 1
    assert companies.find("JPM", rows)["cik"] == 19617
    assert (tmp_path / "sec_company_tickers.json").exists()


def test_saved_copy_is_used_within_a_day(tmp_path):
    companies.load(fetch=FakeFetch(), cache_dir=tmp_path, now=NOW)
    fetch = FakeFetch()
    companies.load(fetch=fetch, cache_dir=tmp_path, now=NOW + timedelta(hours=5))
    assert fetch.calls == 0


def test_list_is_downloaded_again_after_a_day(tmp_path):
    companies.load(fetch=FakeFetch(), cache_dir=tmp_path, now=NOW)
    fetch = FakeFetch()
    companies.load(fetch=fetch, cache_dir=tmp_path, now=NOW + timedelta(days=1, minutes=1))
    assert fetch.calls == 1


def test_failed_download_uses_the_old_copy(tmp_path):
    companies.load(fetch=FakeFetch(), cache_dir=tmp_path, now=NOW)
    offline = FakeFetch(error=OSError("no internet"))
    rows = companies.load(fetch=offline, cache_dir=tmp_path, now=NOW + timedelta(days=3))
    assert companies.find("AAPL", rows) is not None


def test_failed_download_without_any_copy_raises(tmp_path):
    with pytest.raises(RuntimeError, match="company list"):
        companies.load(fetch=FakeFetch(error=OSError("no internet")), cache_dir=tmp_path, now=NOW)
