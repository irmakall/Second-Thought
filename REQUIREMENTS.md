# Second Thought — Requirements

**Version 0.8** · 2026-12-07 · R11 built for the valuation and research cards. Version 0.7 reworded R13: the AI never writes a number, so the validator checks pointers to data instead of comparing numbers. Version 0.6 added R17 (stock picker and company data), now built. Version 0.5 rewrote the file for the new design: checklist cards, multi-agent card builder, sector explorer, Supabase. Earlier versions are in the git history.

## Purpose

Second Thought helps beginner and intermediate investors make more conscious decisions. It makes company information easy to find and read, spots the bias in the reasoning behind a trade, and shows which checks were skipped. It never says what to buy or sell.

## Principles

- **Numbers come from code.** The AI never writes a number. It points to data, and code fills in every number, including card summaries and comparisons like "P/E vs. peer median." Any text the AI writes contains no digits.
- **Ask, don't advise.** No buy / sell / hold, and no verdicts like "it's overvalued."
- **Every flag has proof.** A bias is only flagged with a quote from the user's own note.
- **Agents only where decisions are needed.** Fixed steps stay in plain code.
- **Measured, not guessed.** Every AI part is tested against labeled data and a simpler baseline.
- **Private by default.** Each user sees only their own notes and decisions.

## Requirements

✅ done · ⬜ not done

### Built

| | Requirement | What it means |
| :---: | :--- | :--- |
| ✅ | **R1. Labeled dataset** | 510 WSB posts, labels suggested by an AI model and reviewed by hand under the [annotation guideline](docs/annotation_guideline.md). Fixed train/test split. |
| ✅ | **R2. Bias analyzer** | One Gemini call per note: bias (FOMO, overconfidence, anchoring, loss aversion or none), a quote as evidence, and which of the 7 checks the note covers. |
| ✅ | **R3. Bias evaluation** | One command compares the analyzer with a TF-IDF baseline: macro-F1, latency, cost, invented quotes, advice in questions. Every run records its setup. |
| ✅ | **R4. Decision journal** | Write a note in Streamlit and see its analysis, with the evidence highlighted. |
| ✅ | **R5. Behavior metrics** | Holding periods, trades per month and a disposition proxy (holding losers longer than winners), always with the sample size. |
| ✅ | **R6. Demo mode** | A fictional portfolio and sample notes, so anyone can try the app without an API key. |
| ✅ | **R17. Stock picker and company data** | Search US companies by ticker or name and pick one from the list, so no free-text ticker. Code gets report figures and filing links from SEC and prices and sector from yfinance, calculates P/E, P/S and P/B itself from the latest yearly report, and saves copies locally. Tests use saved responses and never go online. |

### Next

| | Requirement | What it means |
| :---: | :--- | :--- |
| ⬜ | **R7. Accounts and cloud storage** | Supabase with login. Each user's notes, decisions and research times are private (row-level security). Replaces the local SQLite file. |
| ⬜ | **R8. Nothing to import** | Decisions logged in the app become the trade history, with prices fetched automatically. CSV import stays optional. |
| ⬜ | **R9. Sector explorer** | Pick an industry and compare companies in a sortable table with key report figures and a link to each full report. Neutral: no "best" labels, loss-making companies shown separately. |
| ⬜ | **R10. 7 checklist cards** | Thesis, research, valuation, invalidation, time horizon, position size, opportunity cost. Always all 7. Data first, then a hand-written "how to read it" line. Closed by default with a one-line summary. Always in the same order; cards related to the bias are marked ⚠, never moved or hidden. *Card UI built Dec 7: valuation and research show data, picked by the card-builder agent (R11), with the fixed rule as fallback; the other 5 say "coming later."* |
| ⬜ | **R11. Card-builder agent** | Main LangChain agent. Picks the data that fits the company (a bank is judged differently from a chip maker) and points to numbers instead of writing them. *Built Dec 7 in `src/cards/agent.py` for the valuation and research cards: it sees the menu names and why some are empty, never the values, and gets 2 tries through the validator. If it can't run at all (no API key, network, quota), the fixed rule picks instead. Subagents (R12) and the company-type signal come later.* |
| ⬜ | **R12. Subagents** | **Peer agent:** finds 3–4 comparable companies. **News agent:** finds recent headlines. **News checker:** labels each headline *confirmed*, *single source*, *rumor* or *old news*, using other sources and SEC 8-K filings. |
| ⬜ | **R13. Validator** | Code that checks every card: every pointer is on the menu, allowed on that card and has a value for this company (all data comes from one snapshot per decision, so no value can come from a peer or an older report), fields are complete, the metric fits the company type, no advice words, and no digits in any text the agent writes. Errors go back to the agent; after 2 failed tries the card says "data not available." *Built Dec 7 in `src/cards/`, except the company-type check, which waits for a "this is a bank" signal.* |
| ⬜ | **R14. Research time and decision** | Track time per decision and per card, cards opened and reports opened. Show the time spent before the user chooses proceed, change or cancel. |
| ⬜ | **R15. Profile** | Over time: which biases repeat, research time by bias, most skipped cards, decisions changed after reflecting. |
| ⬜ | **R16. Agent evaluation** | A 30-ticker test set across company types and a 40-item news set, both labeled by hand. Compare single agent vs. multi-agent on correctness, cost and time. Every prompt and tool call is traced. |

## Later

- Tracking how decisions turned out
- Searching past decisions
- Turkish stocks (BIST)
- A Next.js frontend in place of Streamlit
- Gemini paid tier, so user notes aren't used by Google

## Not in the project

- Buy, sell or hold advice, and "best stock" lists
- Free chat with the AI
- Price predictions

## Data and privacy

- Source posts come from a public dataset and are never redistributed. Only labels and post IDs are published. See [data/SOURCES.md](data/SOURCES.md).
- User data lives in Supabase and is visible only to its owner.
- Only the note text is sent to the AI. Amounts and portfolio figures are computed by code and never sent.
- **Gemini free tier for now.** On the free tier, Google may use inputs to improve its products. The app says this before the user writes a note and asks them not to include personal details such as names or account information.
