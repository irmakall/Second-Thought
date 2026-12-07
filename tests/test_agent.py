"""The card-builder agent (step 4, R11) with a fake Gemini: no API key and no network.

FakeGemini returns answers we wrote ahead of time, one per model call, so each test decides
exactly what the "agent" submits and we check what our code does with it.
"""

import re

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.cards import agent, deck
from tests import test_cards as saved      # module import: its tests aren't collected twice


class FakeGemini(GenericFakeChatModel):
    """A stand-in for Gemini. bind_tools() is a no-op: the scripted answers already call the tool."""
    def bind_tools(self, tools, **kwargs):
        return self


class BrokenGemini(FakeGemini):
    """A Gemini that fails on every call, like a quota error (429)."""
    def _generate(self, *args, **kwargs):
        raise RuntimeError("429 quota exceeded")


def submits(*lists):
    """Scripted answers: each one calls submit_card with the given menu names."""
    return [AIMessage(content="", tool_calls=[{"name": "submit_card", "args": {"items": items}, "id": f"call-{n}"}])
            for n, items in enumerate(lists)]


def test_accepted_on_the_first_try_ends_without_another_call():
    answers = submits(["ratios.pe", "prices.close"]) + [AIMessage(content="never reached")]
    model = FakeGemini(messages=iter(answers))
    result = agent.pick_items("valuation", saved.AAPL, "fomo", model=model)
    assert result["draft"].items == ["ratios.pe", "prices.close"]
    assert result["tries"] == 1 and result["errors"] == [] and result["error"] is None
    assert next(model.messages).content == "never reached"      # the run stopped before a 2nd model call


def test_loss_maker_fixes_its_list_after_the_validator_error():
    model = FakeGemini(messages=iter(submits(["ratios.pe", "ratios.ps"], ["ratios.ps", "reports.revenue"])))
    result = agent.pick_items("valuation", saved.loss_maker(), None, model=model)
    assert result["draft"].items == ["ratios.ps", "reports.revenue"]
    assert result["tries"] == 2


def test_two_rejected_tries_give_no_draft():
    answers = submits(["reports.eps_basic"], ["filings.yearly"]) + submits(["ratios.pe"])
    model = FakeGemini(messages=iter(answers))
    result = agent.pick_items("valuation", saved.AAPL, None, model=model)
    assert result["draft"] is None and result["tries"] == 2 and result["error"] is None
    assert "can't go on the valuation card" in result["errors"][0]   # the errors of the last try
    assert next(model.messages).tool_calls                            # a 3rd try was never asked for


def test_agent_that_never_submits_gives_no_draft():
    model = FakeGemini(messages=iter([AIMessage(content="I think P/E is best.")]))
    result = agent.pick_items("valuation", saved.AAPL, None, model=model)
    assert result["draft"] is None and result["tries"] == 0
    assert result["errors"] == ["The agent stopped without submitting a card."]


def test_api_failure_is_returned_not_raised():
    result = agent.pick_items("valuation", saved.AAPL, None, model=BrokenGemini(messages=iter([])))
    assert result["draft"] is None and "429" in result["error"]


def test_missing_api_key_is_returned_not_raised(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = agent.pick_items("valuation", saved.AAPL, None)
    assert "GEMINI_API_KEY" in result["error"]


def test_the_agent_never_sees_a_number():
    for snap in (saved.AAPL, saved.JPM, saved.loss_maker()):
        valuation = agent.task_message("valuation", snap, "fomo")
        research = agent.task_message("research", snap, "fomo")
        assert not re.search(r"\d", valuation), valuation
        assert not re.search(r"\d", re.sub(r"10-[KQ]", "", research)), research  # report names only


def test_menu_splits_available_and_empty_with_the_reason():
    text = agent.menu_text("valuation", saved.loss_maker())
    available, empty = text.split("Empty (don't use):")
    assert "ratios.ps" in available and "ratios.pe" not in available
    assert "ratios.pe" in empty and "Look at P/S instead" in empty
    assert "filings.yearly" not in text                       # research items stay off the valuation menu


def test_task_mentions_the_bias_warning():
    assert "marked with a warning" in agent.task_message("valuation", saved.AAPL, "fomo")
    assert "marked with a warning" not in agent.task_message("valuation", saved.AAPL, "loss_aversion")
    assert "unknown" in agent.task_message("valuation", saved.AAPL, None)


def scripted_pick(answers_per_card):
    """A pick() for build_deck: a fresh fake agent per card, with that card's scripted answers."""
    def pick(check, snap, bias):
        return agent.pick_items(check, snap, bias, model=FakeGemini(messages=iter(answers_per_card[check])))
    return pick


def test_deck_uses_the_agents_order():
    pick = scripted_pick({"valuation": submits(["ratios.ps", "ratios.pe"]),
                          "research": submits(["filings.quarterly"])})
    thesis, research, valuation, *_ = deck.build_deck(saved.AAPL, "fomo", pick=pick)
    assert valuation.summary == "Valuation · P/S 8.6 · P/E 31.2 ⚠"
    assert research.summary == "Research · 10-Q filed 2026-07-31 ⚠"
    assert valuation.picked_by == research.picked_by == "agent"
    assert thesis.picked_by is None                                    # placeholders: nobody picked


def test_deck_shows_data_not_available_after_two_rejected_tries():
    pick = scripted_pick({"valuation": submits(["ratios.xx"], ["ratios.yy"]),
                          "research": submits(["filings.yearly"])})
    cards = deck.build_deck(saved.AAPL, None, pick=pick)
    assert cards[2].summary == "Valuation · data not available" and cards[2].picked_by == "agent"


def test_deck_falls_back_to_the_fixed_rule_when_the_agent_cant_run():
    def pick(check, snap, bias):
        return agent.pick_items(check, snap, bias, model=BrokenGemini(messages=iter([])))
    cards = deck.build_deck(saved.AAPL, None, pick=pick)
    assert cards[2].summary == "Valuation · P/E 31.2 · P/S 8.6" and cards[2].picked_by == "rule"
