"""Checks a card draft from the agent before any card is built (build step 2, R13).

    draft, errors = check(raw, snapshot)
    errors == []   the draft is fine: menu.build_card(draft, snapshot, bias)
    errors != []   send the errors back to the agent so it can fix its draft
After 2 failed tries, the agent loop (step 4) shows menu.unavailable_card() instead.

What is checked, in this order:
    1. Shape: a known card, a list of menu names, and no other fields. So there is nowhere to
       put a number (numbers rule, Dec 7).
    2. At least one item, and no item listed twice.
    3. Every item is on the menu: catches made-up names like "reports.eps_basic".
    4. Every item is allowed on this card: P/E can't go on the research card.
    5. Every item has a value for this company: P/E is empty when the company made a loss.

Not checked:
    - Advice words and digits in agent text: for now the agent writes no text the user sees.
    - Whether a metric fits the company type (a bank should lead with P/B). That needs a
      "this is a bank" signal, which waits for the SIC decision (step 5).

Every error is one plain sentence that tells the agent what to pick instead.
"""

from typing import get_args

from pydantic import ValidationError

from src.cards import menu
from src.cards.schema import CardDraft
from src.llm.schema import Check

CHECKS = get_args(Check)


def check(raw, snap: dict) -> tuple[CardDraft | None, list[str]]:
    """The draft and an empty list if it's fine; None and the errors if not."""
    try:
        draft = CardDraft.model_validate(raw)
    except ValidationError as e:
        return None, [shape_error(err) for err in e.errors()]

    errors = []
    if not draft.items:
        errors.append(f"The {draft.check} card has no items. {pick_from(draft.check)}")
    for pointer in sorted({p for p in draft.items if draft.items.count(p) > 1}):
        errors.append(f"'{pointer}' is listed more than once. List each item once.")

    for pointer in dict.fromkeys(draft.items):          # each name once, in the agent's order
        item = menu.MENU.get(pointer)
        if item is None:
            errors.append(f"'{pointer}' is not on the menu. {pick_from(draft.check)}")
        elif draft.check not in item.cards:
            errors.append(f"'{pointer}' ({item.short}) can't go on the {draft.check} card. "
                          f"It belongs on: {', '.join(item.cards)}.")
        else:
            reason = menu.resolve(pointer, snap)["reason"]
            if reason:
                errors.append(f"'{pointer}' has no value for {snap['ticker']}: {reason}")

    return (None, errors) if errors else (draft, [])


def pick_from(card: str) -> str:
    """The menu names allowed on a card, as a sentence for the agent."""
    names = [name for name, item in menu.MENU.items() if card in item.cards]
    if not names:
        return f"Nothing on the menu can go on the {card} card yet."
    return f"For the {card} card, pick from: {', '.join(names)}."


def shape_error(err: dict) -> str:
    """Pydantic's error -> a sentence the agent can act on."""
    loc = err["loc"]
    where = ".".join(str(part) for part in loc)
    if not loc:
        return 'A draft must be an object like {"check": "valuation", "items": ["ratios.pe"]}.'
    if err["type"] == "extra_forbidden":
        return f"'{where}' is not a field. A draft has only 'check' and 'items': code fills in every number."
    if err["type"] == "missing":
        return f"'{where}' is missing. A draft needs 'check' (which card) and 'items' (menu names)."
    if loc[0] == "check":
        return f"{err.get('input')!r} is not a card. Use one of: {', '.join(CHECKS)}."
    return f"'items' must be a list of menu names (text), e.g. [\"ratios.pe\"]. Problem at '{where}': {err['msg']}."
