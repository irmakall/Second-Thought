import pandas as pd

from src.journal import db, demo
from src.journal.metrics import behavior_metrics


def test_demo_db_is_seeded_outside_the_private_folder():
    path = demo.create_db()
    assert db.DB_PATH.parent not in path.parents        # REQ-026: never data/private/
    conn = db.connect(path)
    assert len(db.list_notes(conn)) == len(demo.load_notes())
    assert len(db.list_trades(conn)) > 0


def test_demo_trades_give_enough_data_for_usd_metrics():
    conn = db.connect(":memory:")
    demo.seed(conn)
    usd = behavior_metrics(pd.DataFrame(db.list_trades(conn)))["by_currency"]["USD"]
    assert usd["n_winners"] >= 10 and usd["n_losers"] >= 10
    assert usd["disposition_ratio"] > 1                  # the demo portfolio shows the effect


def test_stored_analyses_match_the_schema():
    from src.llm.schema import Analysis
    for n in demo.load_notes():
        if n.get("analysis"):
            Analysis.model_validate(n["analysis"]["result"])
