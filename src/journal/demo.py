"""Demo mode (REQ-026): a fictional portfolio and sample notes, never the real journal.

Each visitor gets a fresh SQLite file in a temporary folder, seeded from data/demo/.
data/private/ is never opened in demo mode.

The sample analyses in data/demo/notes.json are real model outputs, not hand-written:
they are produced once with `python -m src.journal.demo analyze` and committed,
so the public demo needs no API key and makes no API calls.
"""

import json
import sys
import tempfile
from pathlib import Path

from src.data.load import ROOT
from src.journal import db
from src.journal.importer import import_trades

DEMO_DIR = ROOT / "data" / "demo"
NOTES_FILE = DEMO_DIR / "notes.json"
TRADES_FILE = DEMO_DIR / "trades.csv"


def load_notes() -> list[dict]:
    return json.loads(NOTES_FILE.read_text(encoding="utf-8"))


def seed(conn) -> None:
    """Fill an empty database with the demo notes, their stored analyses and the demo trades."""
    for n in load_notes():
        note_id = db.add_note(conn, n["decision_date"], n["ticker"], n["market"], n["side"], n["text"])
        if n.get("analysis"):
            a = n["analysis"]
            db.add_analysis(conn, note_id, {"result": a["result"], "model": a["model"]}, a["prompt_hash"])
    report = import_trades(conn, TRADES_FILE)
    if report["rejected"]:
        raise ValueError(f"demo trades.csv has invalid rows: {report['rejected']}")


def create_db() -> Path:
    """A new seeded database in a temporary folder. Returns its path."""
    path = Path(tempfile.mkdtemp(prefix="ibd-demo-")) / "demo.db"
    conn = db.connect(path)
    seed(conn)
    conn.close()
    return path


def analyze_notes() -> None:
    """Run the real analyzer on every demo note and store the output in notes.json."""
    from src.llm.gemini import analyze
    from src.llm.prompt import prompt_hash

    notes = load_notes()
    for i, n in enumerate(notes, start=1):
        out = analyze(n["text"])
        if "error" in out:
            sys.exit(f"Note {i} failed, notes.json not changed: {out['error']}")
        n["analysis"] = {"result": out["result"], "model": out["model"], "prompt_hash": prompt_hash()}
        print(f"[{i}/{len(notes)}] {n['ticker']} -> {out['result']['label']}")
    NOTES_FILE.write_text(json.dumps(notes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {NOTES_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    if sys.argv[1:] != ["analyze"]:
        sys.exit("Usage: python -m src.journal.demo analyze")
    analyze_notes()
