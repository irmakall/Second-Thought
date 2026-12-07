"""Second Thought: decision journal UI (REQ-020, REQ-021, REQ-025) and checklist cards (R10, R11).

Run:  streamlit run app.py              (your journal, data/private/journal.db)
      streamlit run app.py -- --demo      (fictional demo, or set DEMO_MODE=1)
Needs GEMINI_API_KEY and GEMINI_MODEL in the environment (same as the eval).
"""

import io
import os
import sys
from datetime import date

import pandas as pd

import streamlit as st

from src.cards import agent, deck, menu
from src.journal import db, demo
from src.journal.display import CHECK_NAMES, LABEL_NAMES, highlight_evidence, md_safe, with_n
from src.journal.importer import import_trades_from
from src.journal.metrics import behavior_metrics, realized_sells
from src.llm.gemini import analyze
from src.llm.prompt import prompt_hash
from src.market import companies

DISCLAIMER = "This analysis looks at your reasoning only. It is not financial advice."

st.set_page_config(page_title="Second Thought", page_icon="🧭")

# A new connection per script run: Streamlit reruns the script on every click, possibly
# in another thread, and a sqlite3 connection must stay in the thread that opened it.
DEMO = "--demo" in sys.argv or os.environ.get("DEMO_MODE") == "1"
if DEMO:
    # Each browser session gets its own seeded copy, so visitors can add notes without
    # affecting each other. data/private/ is never opened (REQ-026).
    if "demo_db" not in st.session_state:
        st.session_state["demo_db"] = demo.create_db()
    conn = db.connect(st.session_state["demo_db"])
else:
    conn = db.connect(db.DB_PATH)


@st.cache_data(ttl=3600, show_spinner="Loading the list of US companies...")
def company_list() -> list[dict]:
    """About 10,000 US companies from SEC. Kept in memory for an hour so clicks stay fast;
    companies.load() itself re-downloads at most once a day."""
    return companies.load()


def run_analysis(note_id: int, text: str) -> None:
    """Call the LLM and store whatever comes back: a result or an error."""
    with st.spinner("Analyzing..."):
        try:
            out = analyze(text)
        except RuntimeError as e:              # missing GEMINI_API_KEY / GEMINI_MODEL
            out = {"error": str(e), "model": ""}
    db.add_analysis(conn, note_id, out, prompt_hash())


def show_analysis(note: dict, where: str) -> None:
    """`where` keeps widget keys unique: the same note can appear in both tabs."""
    a = note["analysis"]
    if a is None:
        st.info("Not analyzed yet.")
    elif a["error"]:
        st.error(f"Analysis failed: {a['error']}")
    else:
        st.markdown(f"**Bias:** {LABEL_NAMES.get(a['label'], a['label'])}")
        st.markdown(highlight_evidence(note["text"], a["evidence"]), unsafe_allow_html=True)
        st.markdown(f"**Why:** {a['rationale']}")
        if a["missing_checks"]:
            st.markdown("**Missing checks:** " + ", ".join(CHECK_NAMES.get(c, c) for c in a["missing_checks"]))
        if a["questions"]:
            st.markdown("**Questions to think about:**")
            for q in a["questions"]:
                st.markdown(f"- {q['text']}")
        st.caption(f"{DISCLAIMER} · model {a['model']} · {a['created_at']}")
        return
    if st.button("Analyze again", key=f"retry-{where}-{note['id']}"):
        run_analysis(note["id"], note["text"])
        st.rerun()


@st.cache_data(ttl=600, show_spinner="Loading company data...")
def company_snapshot(ticker: str, cik: int) -> dict:
    """One company's data for the cards. Kept for 10 minutes so clicks stay fast; the files
    underneath are saved for a day (SEC) or an hour (price)."""
    return menu.load_snapshot({"ticker": ticker, "cik": cik})


@st.cache_data(ttl=600, show_spinner="Choosing the data for each card...")
def checklist(ticker: str, cik: int, bias: str | None) -> list:
    """The 7 cards, with the card-builder agent picking the items (R11). Kept for 10 minutes:
    Streamlit reruns the page on every click, and each run of the agent costs Gemini calls."""
    return deck.build_deck(company_snapshot(ticker, cik), bias, pick=agent.pick_items)


def show_cards(ticker: str, bias: str | None) -> None:
    """The 7 checklist cards, closed by default (R10). Every number on them is filled in by code."""
    st.markdown("#### Checklist")
    company = companies.find(ticker, all_companies) if all_companies else None
    if company is None:
        st.warning(f"No company data for {ticker}, so the data cards are empty.")
    cards = checklist(company["ticker"], company["cik"], bias) if company else deck.build_deck(None, bias)
    for card in cards:
        with st.expander(md_safe(card.summary)):
            if not card.items:
                st.caption(card.note)
            for item in card.items:
                shown = f"[{item.shown}]({item.url})" if item.url else md_safe(item.shown)
                st.markdown(f"**{item.label}** · {shown}")
                st.caption(f"{item.how_to_read}  \nSource: {md_safe(item.source)}")
    st.caption("Figures from SEC filings and the price from Yahoo Finance, calculated by our code. "
               "They describe the company. They are not advice.")


st.title("Second Thought")
if DEMO:
    st.info("**Demo mode.** Fictional portfolio and sample notes. The analyses shown were produced by the real "
            "model. Writing a new note needs a Gemini API key; without one the note is saved but not analyzed.")
tab_new, tab_journal, tab_metrics = st.tabs(["New decision", "Journal", "Behavior"])

with tab_new:
    try:
        all_companies = company_list()
    except RuntimeError as e:                  # no internet and no saved copy, or no SEC_USER_AGENT
        all_companies = []
        st.error(str(e))
    # The search box sits outside the form: inside a form, Enter would submit the form.
    query = st.text_input("Company", placeholder="Type a ticker or a name, e.g. NVDA or nvidia")
    matches = companies.search(query, all_companies)
    if query.strip() and all_companies and not matches:
        st.warning(f"No US company matches \"{query.strip()}\". Check the spelling.")
    company = st.selectbox("Pick one", matches, index=0 if matches else None,
                           format_func=companies.label, placeholder="Matches appear here")

    with st.form("new_note", clear_on_submit=True):
        side = st.radio("Side", ["buy", "sell", "hold"], horizontal=True)
        decision_date = st.date_input("Decision date", value=date.today(), max_value=date.today())
        text = st.text_area("Why are you making this decision?", height=160)
        st.caption("Write in English. Your note is sent to Gemini's free tier, where Google may use it to improve "
                   "its products. Don't include names, account details or portfolio values.")
        submitted = st.form_submit_button("Save & analyze", type="primary")

    if submitted:
        if company is None or not text.strip():
            st.warning("Pick a company and write a note.")
        else:
            note_id = db.add_note(conn, decision_date.isoformat(), company["ticker"], "US", side, text)
            run_analysis(note_id, text)
            st.session_state["last_note_id"] = note_id

    last_id = st.session_state.get("last_note_id")
    if last_id:
        note = next((n for n in db.list_notes(conn) if n["id"] == last_id), None)
        if note:
            st.divider()
            st.subheader(f"{note['ticker']} · {note['side']} · {note['decision_date']}")
            show_analysis(note, where="new")
            a = note["analysis"]
            show_cards(note["ticker"], bias=a["label"] if a and not a["error"] else None)

with tab_journal:
    notes = db.list_notes(conn)
    if not notes:
        st.info("No notes yet. Write your first one in the New decision tab.")
    for note in notes:
        a = note["analysis"]
        badge = LABEL_NAMES.get(a["label"], "–") if a and a["label"] else ("error" if a else "not analyzed")
        with st.expander(f"{note['decision_date']} · {note['ticker']} · {note['side']} · {badge}"):
            show_analysis(note, where="journal")

with tab_metrics:
    st.caption("Computed in Python from your trades (Midas-style average cost). The LLM is not involved.")

    with st.expander("Import trades from CSV"):
        st.markdown("Columns: `date, ticker, market, side, quantity, price, currency, fee` "
                    "(fee optional). Importing the same file again adds nothing.")
        upload = st.file_uploader("CSV file", type="csv")
        if upload and st.button("Import", key="import"):
            text = io.TextIOWrapper(upload, encoding="utf-8-sig", newline="")
            report = import_trades_from(conn, text)
            st.success(f"{report['imported']} imported, {report['duplicates']} already there.")
            for line_no, reason in report["rejected"]:
                st.error(f"Line {line_no}: {reason}")

    trades = pd.DataFrame(db.list_trades(conn))
    if trades.empty:
        st.info("No trades yet. Import a CSV above.")
    else:
        m = behavior_metrics(trades)
        for currency, c in m["by_currency"].items():
            st.subheader(currency)
            days = lambda x: None if x is None else f"{x:.1f} days"
            col1, col2, col3 = st.columns(3)
            col1.markdown(f"**Median hold, winners**  \n{with_n(days(c['median_hold_days_winners']), c['n_winners'])}")
            col2.markdown(f"**Median hold, losers**  \n{with_n(days(c['median_hold_days_losers']), c['n_losers'])}")
            ratio = None if c["disposition_ratio"] is None else f"{c['disposition_ratio']:.2f}"
            col3.markdown(f"**Losers held / winners held**  \n"
                          f"{with_n(ratio, min(c['n_winners'], c['n_losers']))}")
            st.caption("Above 1 means losing positions are held longer than winning ones (disposition effect).")

            per_month = f"{c['mean_trades_per_month']:.2f} on average"
            st.markdown(f"**Trades per month** · {with_n(per_month, len(c['trades_per_month']))}")
            st.bar_chart(pd.Series(c["trades_per_month"], name="trades"))

        if m["unmatched_sells"]:
            st.warning(f"{len(m['unmatched_sells'])} sell(s) have no earlier buy in your data, so they are "
                       "left out: " + ", ".join(f"{u['ticker']} on {u['date']}" for u in m["unmatched_sells"]))

        with st.expander("Closed positions"):
            sells, _ = realized_sells(trades)
            st.dataframe(sells, hide_index=True)
        with st.expander("All trades"):
            st.dataframe(trades.drop(columns=["row_hash"]), hide_index=True)
