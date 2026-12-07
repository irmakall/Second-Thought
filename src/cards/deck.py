"""The 7 checklist cards for one decision, always in the same order (build step 3, R10).

Until the card-builder agent exists (step 4), a fixed rule picks each card's items:
default_draft() takes the card's preferred menu items, in a fixed order, and keeps the ones
that have a value for this company. For a company that made a loss, P/E is dropped and
P/S comes first.

The rule goes through the same validator the agent will, and it stays useful after step 4:
it's the simple baseline the agent is compared with in the evaluation (R16). If the agent
can't pick better than a fixed list, it isn't worth its cost.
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


def build_deck(snap: dict | None, bias: str | None) -> list[Card]:
    """All 7 cards. snap is None when the company's data couldn't be loaded at all."""
    cards = []
    for check in CARD_ORDER:
        if check not in PREFERRED:
            cards.append(placeholder_card(check, bias))
            continue
        draft = default_draft(check, snap) if snap else None
        if draft is not None:
            draft, errors = validator.check(draft.model_dump(), snap)
        cards.append(menu.build_card(draft, snap, bias) if draft else menu.unavailable_card(check, bias))
    return cards
