"""Local append-only review and test-plan receipts, with atomic batch validation."""
from contextlib import closing
from pathlib import Path
import sqlite3

from .contracts import canonical, decode_json, digest, keys, label, require
from .plan_events import accept_batch


def _store(path, kind, additions=(), *, create=False, validate_prior=None):
    # A missing previously named bank is an error. Only an explicit intake may create it.
    p = Path(path)
    require(not p.is_symlink() and (p.is_file() or (create and not p.exists())),
            "missing or unsafe receipt store")
    require(kind in ("reviews", "plans"), "unsupported ledger")
    uri = p.resolve().as_uri() + ("?mode=rwc" if create else "?mode=ro")
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db, db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE" if create else "BEGIN")
            initial = digest(["qe-register/1", kind])
            if create and not db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                db.execute("CREATE TABLE meta (kind TEXT, tip TEXT)")
                db.execute("INSERT INTO meta VALUES (?, ?)", (kind, initial))
                db.execute("CREATE TABLE receipt (seq INTEGER PRIMARY KEY, event TEXT UNIQUE,"
                           " row BLOB NOT NULL, link TEXT NOT NULL)")
            entries = {}
            tip = initial
            for n, event, raw, link in db.execute("SELECT * FROM receipt ORDER BY seq"):
                row = decode_json(raw)
                require(n == len(entries) + 1 and row["event_id"] == event and
                        canonical(row) == raw and digest([tip, n, row]) == link,
                        "damaged receipt history")
                entries[event] = row
                tip = link
            require(db.execute("SELECT * FROM meta").fetchall() == [(kind, tip)],
                    "missing or incompatible receipts")
            prior = len(entries)
            if validate_prior is not None:
                validate_prior(list(entries.values()))
            for row in additions:
                event = label(row["event_id"])
                if event in entries:
                    require(canonical(entries[event]) == canonical(row), "conflicting event")
                    continue
                entries[event] = row
                tip = digest([tip, len(entries), row])
                db.execute("INSERT INTO receipt VALUES (?, ?, ?, ?)",
                           (len(entries), event, canonical(row), tip))
            if create:
                db.execute("UPDATE meta SET tip=?", (tip,))
            return list(entries.values()), len(entries) - prior
    except sqlite3.Error as exc:
        raise ValueError("unavailable or invalid receipt store") from exc


def receive(path, records, context, trusted):
    """Reconcile a whole file before ingest. A consumer supplies its trusted plan."""
    expected = accept_batch(trusted, context)
    rows = accept_batch(records, context)
    index = {row["case_id"]: row for row in rows}
    require(all(row["case_id"] in index for row in expected if row["mandatory"]),
            "missing mandatory case")
    require(index == {row["case_id"]: row for row in expected}, "plan or budget mismatch")
    def validate_prior(prior):
        old = [row for row in prior if row["run_id"] == context["run_id"]]
        common = ("tenant_alias", "input_version", "policy_version", "source_kind",
                  "engine_version", "seed", "plan_version")
        require(all(row[k] == context[k] for k in common for row in old),
                "incompatible batches under one run ID")
        previous = {r["case_id"]: r for r in old if r["build_ref"] == context["build_ref"]}
        require(not previous or previous == index, "different inputs for a recorded build")

    _, added = _store(path, "plans", rows, create=True, validate_prior=validate_prior)
    return dict(added=added, repeated=len(rows)-added)


def check_reviews(spec, oracle, records):
    scope = digest([spec, oracle])
    require(type(records) is list, "invalid review list")
    seen = set()
    for row in records:
        keys(row, ("event_id", "scope", "case_id", "run_id", "reviewer", "ticket",
                   "failed", "repaired", "proof", "rules"))
        for key in ("event_id", "case_id", "run_id", "reviewer", "ticket", "failed",
                    "repaired", "proof"):
            label(row[key])
        require(row["scope"] == scope, "review belongs to another project or oracle")
        require(row["failed"] != row["repaired"] and type(row["rules"]) is list
                and row["rules"] and all(label(r) for r in row["rules"]),
                "incomplete review receipt")
        require(row["event_id"] == digest([scope, row["case_id"], row["run_id"]])
                and row["event_id"] not in seen, "invalid review identity")
        seen.add(row["event_id"])
    return records


def reviews(path, spec, oracle):
    if path is None:
        return []
    records, _ = _store(path, "reviews")
    return check_reviews(spec, oracle, records)


def approve(folder, path, case_id, reviewer, ticket):
    """Explicit local review action. Never called automatically by the runner."""
    from .change_run import verify
    plan, result = verify(folder)
    case = next((c for c in result["cases"] if c["id"] == case_id), None)
    require(case and case["state"] == "fixed" and result["mandatory_ok"]
            and result["verdict"] == "PASS",
            "requires reproduced failure, passing repair and mandatory controls")
    scope = digest([plan["spec"], plan["oracle"]])
    row = dict(event_id=digest([scope, case_id, plan["run_id"]]), scope=scope, case_id=case_id,
               run_id=plan["run_id"], reviewer=label(reviewer), ticket=label(ticket),
               failed=plan["targets"][0]["build"], repaired=plan["targets"][-1]["build"],
               proof=digest(result), rules=case["before_failed"])
    check_reviews(plan["spec"], plan["oracle"], [row])
    def validate_prior(prior):
        check_reviews(plan["spec"], plan["oracle"], prior)
        tested = {r["id"] for r in result["cases"] if r["mandatory"]}
        require(all(r["case_id"] in tested or r["run_id"] == plan["run_id"] for r in prior),
                "repeat with the current review bank before adding another repair")
    _, added = _store(path, "reviews", [row], create=True, validate_prior=validate_prior)
    return dict(added=added, receipt=row)
