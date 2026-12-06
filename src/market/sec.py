"""Talking to SEC (build step 1).

Every SEC request goes through get_json(), so SEC's fair-access rules live in one place:
- each request says who is asking (User-Agent with a name and an email), and
- we stay under 10 requests per second.
SEC answers requests without a User-Agent with an error, so this is required.

SEC_USER_AGENT is read from the environment or from .env (see .env.example), e.g.
    SEC_USER_AGENT=Second Thought irmak@example.com

SEC's data needs no API key.
"""

import json
import os
import time
import urllib.request

from dotenv import load_dotenv

from src.data.load import ROOT

load_dotenv(ROOT / ".env", override=False)   # no-op when the file doesn't exist

TIMEOUT_S = 30
MIN_GAP_S = 0.15        # at most ~7 requests per second: safely under SEC's 10
_last_request = 0.0     # time of the last request, for the gap above


def user_agent() -> str:
    value = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in value:
        raise RuntimeError("Set SEC_USER_AGENT in .env to a name and an email, e.g. "
                           "'Second Thought irmak@example.com'. SEC refuses requests without it.")
    return value


def cik10(cik: int) -> str:
    """SEC's URLs use the company number (CIK) as 10 digits: 320193 -> '0000320193'."""
    return f"{int(cik):010d}"


def get_json(url: str):
    """Download one JSON file from SEC. Network errors are raised; the caller decides
    what to do (for example, fall back to a saved copy)."""
    global _last_request
    wait = MIN_GAP_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    request = urllib.request.Request(url, headers={"User-Agent": user_agent()})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return json.load(response)
    finally:
        _last_request = time.monotonic()
