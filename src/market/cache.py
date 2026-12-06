"""A small file cache for public market data (build step 1).

Why: the same company is often looked up again within minutes. Reading a saved copy
is instant, works without internet, and keeps us far below SEC's request limit.

Each entry is one JSON file in the git-ignored data/cache/ folder:
    {"saved_at": "2026-12-03T14:00:00+00:00", "data": ...}
Only public data goes here (company lists, report figures, prices). User data never does.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.data.load import ROOT

CACHE_DIR = ROOT / "data" / "cache"


def _path(name: str, cache_dir: Path) -> Path:
    return cache_dir / f"{name}.json"


def read(name: str, max_age: timedelta | None, cache_dir: Path = CACHE_DIR,
         now: datetime | None = None):
    """Return the saved data, or None if there is no copy or it is older than max_age.

    max_age=None means "any age is fine". Used as a fallback when a fresh download fails:
    a day-old company list is better than no list.
    """
    path = _path(name, cache_dir)
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        saved_at = datetime.fromisoformat(entry["saved_at"])
        data = entry["data"]
    except (ValueError, KeyError, TypeError):
        return None   # a broken file counts as no copy; the next download overwrites it
    now = now or datetime.now(timezone.utc)
    if max_age is not None and now - saved_at > max_age:
        return None
    return data


def write(name: str, data, cache_dir: Path = CACHE_DIR, now: datetime | None = None) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    entry = {"saved_at": now.isoformat(), "data": data}
    # Write to a temporary file, then rename it: a crash halfway can't leave half a file.
    tmp = _path(name, cache_dir).with_suffix(".tmp")
    tmp.write_text(json.dumps(entry), encoding="utf-8")
    tmp.replace(_path(name, cache_dir))
