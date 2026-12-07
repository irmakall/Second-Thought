"""The shapes of a checklist card (build step 2, R10 and R13).

A card exists in two shapes:

    CardDraft   what the card-builder agent sends: which card, and which menu items to show.
                Only choices: no numbers and no text.
    Card        what the user sees. Our code builds it from the draft (src/cards/menu.py),
                filling in every number from the company's saved data.

Numbers rule (Dec 7): the agent never writes a number. CardDraft has no field where a
number could go, and extra="forbid" rejects any field we didn't define, so an agent that
sends {"check": "valuation", "items": [...], "pe": 52} gets an error instead of a card.

Example draft, as the agent would send it:
    {"check": "valuation", "items": ["ratios.pe", "ratios.ps", "reports.revenue"]}
"""

from pydantic import BaseModel, ConfigDict

from src.llm.schema import Check


class CardDraft(BaseModel):
    """What the agent sends. Checked by src/cards/validator.py before any card is built."""
    model_config = ConfigDict(extra="forbid")

    check: Check                # which of the 7 cards, e.g. "valuation"
    items: list[str]            # menu names, e.g. ["ratios.pe", "reports.revenue"]


class Item(BaseModel):
    """One line of data on a card. Every field is filled in by code."""
    pointer: str                # the menu name it came from: "ratios.pe"
    label: str                  # "P/E"
    value: float | None         # 31.19; None for a link to a report
    shown: str                  # how it's displayed: "31.2", "$478.8B", "filed 2026-11-03"
    url: str | None = None      # link to the report on sec.gov, for report items
    source: str                 # where the value comes from: "10-K filed 2026-11-03"
    how_to_read: str            # our hand-written explanation, copied from the menu


class Card(BaseModel):
    """What the user sees."""
    check: Check
    title: str                  # "Valuation", from src/journal/display.py
    items: list[Item]
    summary: str                # the line shown while the card is closed: "Valuation · P/E 31.2 · P/S 8.6 ⚠"
    warning: bool               # True if the note's bias is linked to this card (src/llm/prompt.py)
    available: bool             # False: no data to show (see note)
    note: str | None = None     # shown instead of items on an empty card: "data not available" or "coming later"
    picked_by: str | None = None  # who chose the items: "agent" or "rule" (the fixed rule); None on placeholders
