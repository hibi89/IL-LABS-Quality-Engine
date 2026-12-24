"""Exercise a real SQLite aggregate using isolated synthetic receipts."""
import sys
from contextlib import closing
from pathlib import Path
import sqlite3

from quality_engine.adapter import capture
from quality_engine.contracts import pretty, read


def ledger(data, *, distinct_by_amount):
    # Isolate every job. No existing database is opened.
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE deliveries (event TEXT NOT NULL, units INTEGER NOT NULL)")
        db.executemany("INSERT INTO deliveries VALUES (?, ?)",
                       [(e["id"], e["units"]) for e in data["events"]])
        conflict = db.execute("""
            SELECT event FROM deliveries
            GROUP BY event HAVING min(units) != max(units)
        """).fetchone()
        if conflict:
            return {"state": "conflict", "net": None}
        if distinct_by_amount:
            query = "SELECT sum(DISTINCT units) FROM deliveries"
        else:
            query = "SELECT sum(units) FROM (SELECT DISTINCT event, units FROM deliveries)"
        total = db.execute(query).fetchone()[0]
        return {"state": "ok", "net": total}


def collect(request):
    # Deliberately compare an attractive but faulty shortcut with id-based grouping.
    before = capture(request, "by-quantity", lambda x: ledger(x, distinct_by_amount=True))
    after = capture(request, "by-event", lambda x: ledger(x, distinct_by_amount=False))
    return {"schema": 1, "project": request["project"], "plan_id": request["plan_id"],
            "source": "synthetic", "runs": [before, after]}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("python -m examples.sqlite_pilot JOBS NEW_OBSERVATIONS_FILE")
    request = read(sys.argv[1])
    if request.get("project") != "sqlite-replay":
        sys.exit("Use jobs from examples/receipts.json")
    observations = collect(request)
    with Path(sys.argv[2]).open("x", encoding="utf-8") as out:
        out.write(pretty(observations))
