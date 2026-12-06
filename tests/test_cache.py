"""File cache: saved copies, their age, and broken files."""

from datetime import datetime, timedelta, timezone

from src.market import cache

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def test_saved_copy_is_read_back(tmp_path):
    cache.write("x", {"a": 1}, tmp_path, NOW)
    assert cache.read("x", timedelta(days=1), tmp_path, NOW + timedelta(hours=1)) == {"a": 1}


def test_too_old_copy_is_ignored_unless_any_age_is_fine(tmp_path):
    cache.write("x", [1, 2], tmp_path, NOW)
    later = NOW + timedelta(days=2)
    assert cache.read("x", timedelta(days=1), tmp_path, later) is None
    assert cache.read("x", None, tmp_path, later) == [1, 2]


def test_missing_or_broken_file_counts_as_no_copy(tmp_path):
    assert cache.read("nothing", None, tmp_path, NOW) is None
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    assert cache.read("broken", None, tmp_path, NOW) is None
