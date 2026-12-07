"""The 7 checklist cards for one decision, always in the same order (build steps 3 and 4, R10, R11).

Who picks each card's items:
    the agent       src/cards/agent.py, when build_deck() gets pick=agent.pick_items (the app).
    the fixed rule  default_draft(): the card's preferred menu items in a fixed order, keeping
                    the ones that have a value. For a company that made a loss, P/E is dropped
                    and P/S comes first.

The fixed rule is used when no agent is passed (tests, quick checks) and when the agent
couldn't run at all (no API key, network, quota), so the cards still show data. When the agent
ran but both its tries were rejected, the card says "data not available" instead.

The rule stays useful after step 4: it's the simple baseline the agent is compared with in the
evaluation (R16). If the agent can't pick better than a fixed list, it isn't worth its cost.
"""

from src.cards import menu, validator
from src.cards.schema import Card, CardDraft
from src.journal.display import CHECK_NAMES

CARD_ORDER = ("thesis", "research", "valuation", "invalidation",
              "time_horizon", "position_size", "opportunity_cost")

# Each card's items in the order the fixed rule tries them. The first two go in the summary line.
PREFERRED = {
    "research": ("filings.yearly", "filings.quarterly"),
    "valuation": ("ratios.pe", "ratios.ps", "ratios.pb", "prices.close",
                  "reports.revenue", "reports.net_income"),
}


def default_draft(check: str, snap: dict) -> CardDraft | None:
    """The fixed rule's pick for one card, or None if nothing has a value."""
    items = [p for p in PREFERRED.get(check, ()) if menu.resolve(p, snap)["reason"] is None]
    return CardDraft(check=check, items=items) if items else None


def placeholder_card(check: str, bias: str | None) -> Card:
    """A card whose data isn't designed yet (thesis, invalidation, ...). Still shown: all 7 always are."""
    title = CHECK_NAMES[check]
    warning = menu.has_warning(check, bias)
    return Card(check=check, title=title, items=[], warning=warning, available=False,
                summary=f"{title} · coming later" + (" ⚠" if warning else ""),
                note="What this card shows is still being designed.")


def choose(check: str, snap: dict, bias: str | None, pick=None) -> tuple[CardDraft | None, str]:
    """One card's checked draft (or None) and who picked it: "agent" or "rule"."""
    if pick is not None:
        result = pick(check, snap, bias)
        if result["error"] is None:            # the agent ran: its draft, or None after 2 rejected tries
            return result["draft"], "agent"
    draft = default_draft(check, snap)         # no agent, or it couldn't run
    if draft is not None:
        draft, errors = validator.check(draft.model_dump(), snap)
    return draft, "rule"


def build_deck(snap: dict | None, bias: str | None, pick=None) -> list[Card]:
    """All 7 cards. snap is None when the company's data couldn't be loaded at all.
    pick is the agent (agent.pick_items) or None for the fixed rule."""
    cards = []
    for check in CARD_ORDER:
        if check not in PREFERRED:
            cards.append(placeholder_card(check, bias))
            continue
        if snap is None:
            cards.append(menu.unavailable_card(check, bias))
            continue
        draft, picked_by = choose(check, snap, bias, pick)
        card = menu.build_card(draft, snap, bias) if draft else menu.unavailable_card(check, bias)
        cards.append(card.model_copy(update={"picked_by": picked_by}))
    return cards
