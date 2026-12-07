"""The card-builder agent: picks which data each card shows, and in what order (build step 4, R11).

    result = pick_items("valuation", snapshot, bias="fomo")
    result["draft"]    a CardDraft that passed the validator, or None
    result["tries"]    how many times the agent called submit_card (at most 2)
    result["errors"]   the validator's errors from the last rejected try
    result["error"]    set only when the agent couldn't run at all (no API key, network, quota)

What the agent sees: the ticker, the card, the note's bias, and the card's menu names, split
into "available" and "empty, because ...". It never sees a value (decision, Dec 7): it can't
copy a number into its answer because it never had one. Code fills in every number afterwards.

How one run goes (LangChain create_agent, one run per card):
    1. Gemini reads the task and calls the tool submit_card(items=[...]).
    2. submit_card runs validator.check(). Accepted: the run ends. Rejected: the errors go back
       to Gemini, which fixes its list and calls submit_card again.
    3. After 2 rejected tries the run ends with draft None, and the deck shows
       menu.unavailable_card() ("data not available").
The stop is a small hook that runs before every model call, so ending costs no extra call.

Configuration: GEMINI_API_KEY and GEMINI_MODEL, the same as the bias analyzer (src/llm/gemini.py).

Live check (real Gemini and real SEC/Yahoo data, 2 cards = at least 2 Gemini calls):
    python -m src.cards.agent AAPL fomo
"""

import os
import sys

from langchain.agents import create_agent
from langchain.agents.middleware import before_model
from langchain.tools import tool

from src.cards import menu, validator
from src.data.split import SEED
from src.llm import gemini           # loads .env, same as the bias analyzer
from src.market import companies

MAX_TRIES = 2
TIMEOUT_S = 60

SYSTEM_PROMPT = """\
You fill in one checklist card for a beginner investor who is about to buy or sell a US stock.
You write nothing the user reads. You only choose which data the card shows and in what order,
by menu name. Our code looks up every value and builds the card.

How to answer:
- Call submit_card once, with menu names from the "Available" list, most useful first.
- The first two names appear in the closed card's one-line summary, so put the two that matter
  most for this company first.
- Never use a name from the "Empty" list, never make up a name, never list a name twice.
- If submit_card returns errors, read them, fix your list and call submit_card again.
  You have two tries.
- Never give advice and never write numbers.

Valuation card:
- Lead with the ratio that fits the company: P/E (ratios.pe) for a company that makes a profit;
  P/S (ratios.ps) when P/E is empty because the company made a loss; P/B (ratios.pb) for a bank
  or insurer, whose value sits mostly in what it owns and lends.
- After the leading ratio, add the figure it is built from (EPS for P/E, revenue for P/S,
  equity for P/B) and the share price, so the user can see where the ratio comes from.
- Leave out items that don't help for this company.

Research card:
- The yearly report first, then the quarterly report if it is available.

The note's bias tells you what the user may have skipped. With FOMO or anchoring the user may be
looking only at the share price, so put a ratio first, never the price.
"""

BIAS_TEXT = {
    "fomo": "FOMO (fear of missing out)",
    "overconfidence": "overconfidence",
    "anchoring": "anchoring (fixed on one price)",
    "loss_aversion": "loss aversion",
    "no_bias": "no clear bias",
}


def get_model():
    """Gemini through LangChain, set up like the bias analyzer: temperature 0, fixed seed,
    and no silent retries (our own 2-tries rule decides)."""
    from langchain_google_genai import ChatGoogleGenerativeAI     # slow import: only when used
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Set GEMINI_API_KEY in .env (copy .env.example) or in the shell.")
    return ChatGoogleGenerativeAI(model=gemini.get_model(), google_api_key=key, temperature=0,
                                  seed=SEED, max_retries=0, timeout=TIMEOUT_S)


def menu_text(check: str, snap: dict) -> str:
    """The card's menu as the agent sees it: names and why some are empty, never a value.

    Example for a company that made a loss:
        Available:
        - ratios.ps: P/S (price ÷ sales)
        Empty (don't use):
        - ratios.pe: P/E (price ÷ earnings). The company made a loss last year, ...
    """
    available, empty = [], []
    for name, item in menu.MENU.items():
        if check not in item.cards:
            continue
        reason = menu.resolve(name, snap)["reason"]
        if reason is None:
            available.append(f"- {name}: {item.label}")
        else:
            empty.append(f"- {name}: {item.label}. {reason}")
    lines = ["Available:"] + (available or ["(nothing)"])
    if empty:
        lines += ["Empty (don't use):"] + empty
    return "\n".join(lines)


def task_message(check: str, snap: dict, bias: str | None) -> str:
    """What the agent gets for one card."""
    if bias is None:
        bias_line = "unknown (the note wasn't analyzed)"
    else:
        bias_line = BIAS_TEXT.get(bias, bias)
        if menu.has_warning(check, bias):
            bias_line += ". This card is marked with a warning for this bias"
    return (f"Company: {snap['ticker']}\nCard: {check}\nBias in the note: {bias_line}\n\n"
            f"{menu_text(check, snap)}")


def pick_items(check: str, snap: dict, bias: str | None, model=None) -> dict:
    """Runs the agent for one card. Never raises: an API problem comes back in "error"."""
    result = {"draft": None, "tries": 0, "errors": [], "error": None}

    @tool
    def submit_card(items: list[str]) -> str:
        """Submit the card: a list of menu names from the Available list, most useful first."""
        if result["draft"] is not None or result["tries"] >= MAX_TRIES:
            return "The card is already finished."
        result["tries"] += 1
        draft, errors = validator.check({"check": check, "items": items}, snap)
        if draft is not None:
            result["draft"], result["errors"] = draft, []
            return "Accepted."
        result["errors"] = errors
        tail = ("Fix the list and call submit_card again (one try left)."
                if result["tries"] < MAX_TRIES else "No tries left.")
        return "Rejected:\n- " + "\n- ".join(errors) + "\n" + tail

    @before_model(can_jump_to=["end"])
    def stop_when_done(state, runtime):
        """Ends the run before another model call once the card is accepted or both tries are used."""
        if result["draft"] is not None or result["tries"] >= MAX_TRIES:
            return {"jump_to": "end"}
        return None

    try:
        agent = create_agent(model or get_model(), tools=[submit_card],
                             system_prompt=SYSTEM_PROMPT, middleware=[stop_when_done])
        agent.invoke({"messages": [{"role": "user", "content": task_message(check, snap, bias)}]})
    except Exception as e:                    # no key, network, quota (429), bad model ID ...
        if result["draft"] is None:
            result["error"] = f"{type(e).__name__}: {e}"
    if result["draft"] is None and result["error"] is None and not result["errors"]:
        result["errors"] = ["The agent stopped without submitting a card."]
    return result


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    bias = sys.argv[2] if len(sys.argv) > 2 else None
    company = companies.find(ticker, companies.load())
    if company is None:
        sys.exit(f"No US company with ticker {ticker!r}.")
    snap = menu.load_snapshot(company)
    for check in ("research", "valuation"):
        print(f"\n== {check}\n{task_message(check, snap, bias)}\n")
        r = pick_items(check, snap, bias)
        if r["error"]:
            print(f"  could not run: {r['error']}")
        elif r["draft"]:
            print(f"  picked ({r['tries']} {'try' if r['tries'] == 1 else 'tries'}): {r['draft'].items}")
            print(f"  card: {menu.build_card(r['draft'], snap, bias).summary}")
        else:
            print(f"  no card after {r['tries']} tries: {r['errors']}")
