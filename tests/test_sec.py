"""SEC request rules, with a fake urlopen: no network."""

import io
import urllib.request

import pytest

from src.market import sec


def test_user_agent_is_required(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        sec.user_agent()
    monkeypatch.setenv("SEC_USER_AGENT", "Second Thought")       # no email
    with pytest.raises(RuntimeError):
        sec.user_agent()


def test_every_request_says_who_is_asking(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Second Thought test@example.com")
    sent = []

    def fake_urlopen(request, timeout):
        sent.append(request)
        return io.BytesIO(b'{"ok": true}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert sec.get_json("https://www.sec.gov/x.json") == {"ok": True}
    assert sent[0].get_header("User-agent") == "Second Thought test@example.com"


def test_cik10_pads_to_ten_digits():
    assert sec.cik10(320193) == "0000320193"
