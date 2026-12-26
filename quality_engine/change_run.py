"""Standalone paired execution, bounded evidence reduction and read-only verification."""
from collections import Counter
from pathlib import Path
import sqlite3

from .change_adapter import observe, operations, validate_observation
from .change_extension import progress
from .change_plan import make_plan, prepare, price, scope_id, strategy
from .change_registry import reviews
from .change_select import search
from .change_spec import coverage, values
from .change_verdict import clean_screen, judge, summarize
from .contracts import canonical, digest, read, require
from .journal import Diverged, Journal, Pause, journal
from .receipt import _connect, _file


def _symptom(row, rule):
    """Distinguish expectation, observed failure and rule-specific history."""
    side = 0 if row["state"] == "fixed" else -1
    statuses = tuple(k for k in ("recurring", "introduced", "existing", "unclassified")
                     if rule in row[k])
    expected = row["expected"][rule]
    actual = row["samples"][side][0]["value"][expected["field"]]
    return (row["flow"], row["state"], rule, statuses, canonical(expected), canonical(actual))


class _Run:
    def __init__(self, plan, log, targets):
        self.plan, self.log, self.targets = plan, log, targets
        self.spec = plan["spec"]
        self.cases, self.fixed, self.pins, self.independent = prepare(plan)
        self.flows = {f["id"]: f for f in self.spec["flows"]}
        self.rows, self.signatures, self.shrinks = {}, {}, []
        self.stop = set()
        self.elapsed = 0
        self.blocked = False
        self.phase_cost = Counter()
        self.extra_queries = 0

    @property
    def left(self):
        return self.plan["budget"] - self.log.index

    @property
    def time_left(self):
        return self.plan["timeout_ms"] * 1_000_000 - self.elapsed

    def trial(self, case, index, attempt, phase):
        descriptor = self.plan["targets"][index]
        requests = operations(self.spec, case, descriptor["transport"])
        if descriptor["transport"] == "recording":
            requests = [dict(item, attempt=attempt, position=i) for i, item in enumerate(requests)]
        flow = self.flows[case.flow]
        request = dict(case=case.id, target=index, attempt=attempt, phase=phase,
                       reserve=len(requests), actions=digest(requests))

        def execute():
            require(self.targets is not None, "verification cannot call a product")
            return observe(self.targets[index], requests, flow, self.time_left)

        item = self.log.call("scenario", request, execute, units=len(requests), measured=True)
        validate_observation(item, requests, flow)
        self.elapsed += self.log.rows[self.log.cursor - 1]["wall_ns"]
        self.phase_cost[phase] += item["calls"]
        if item["status"] == "reset_failed":
            self.blocked = True
            self.stop.add("reset_failed")
        if item["status"] == "timeout" or self.time_left <= 0:
            self.stop.add("timeout")
        return item

    def visit(self, case, reason, *, floor=0):
        if "timeout" in self.stop:
            return None
        if self.left < price(self.plan, case) + floor or (self.blocked and case.sequence):
            # Other flows may cost less or still be independently readable.
            return "skipped", (), ()
        phase = ("mandatory" if case.id in self.fixed else "independent"
                 if reason == "independent" else "reduce" if reason == "reduce" else "search")
        start = self.log.index
        samples = [[] for _ in self.plan["targets"]]
        triage = self.plan["effort"] == "triage" and phase == "search" and not case.sequence
        if triage:
            self.extra_queries += 1
        single = False
        for attempt in range(2):
            for index, trials in enumerate(samples):
                if "timeout" in self.stop or (case.sequence and self.blocked):
                    break
                trials.append(self.trial(case, index, attempt, phase))
            if (attempt == 0 and triage and self.extra_queries % 8 and
                    clean_screen(case, self.flows[case.flow], samples, self.plan["oracle"])):
                single = True
                break
        result = judge(case, self.flows[case.flow], samples, self.plan["oracle"],
                       self.pins.get(case.id, ()), single=single)
        row = dict(id=case.id, flow=case.flow, mask=case.mask, inputs=values(self.spec, case),
                   steps=list(case.steps), reason=reason, mandatory=case.id in self.fixed,
                   calls=self.log.index-start, first_call=start+1, **result)
        self.rows[case.id] = row
        current = samples[-1]
        if single or (len(current) == 2 and current[0]["status"] == "ok"
                      and canonical(current[0]) == canonical(current[1])):
            signature = "ok", (), digest(current[0]["value"])
        else:
            signature = "unavailable", (), ()
        self.signatures[case.id] = signature
        return signature

    def reduce(self, allowance):
        # Try one deletion at a time. Keep the same expected value and failure kind.
        initial = self.left
        grouped = set()
        for row in list(self.rows.values()):
            failed_side = "before_failed" if row["state"] == "fixed" else "failed"
            for rule in row[failed_side]:
                identity = _symptom(row, rule)
                if identity in grouped:
                    continue
                grouped.add(identity)
                current = row
                tried = []
                # Test removable context first, then changes that drop an action.
                def removal(bit):
                    other = self.cases.get(f"{current['flow']}.{current['mask'] & ~(1 << bit)}")
                    return (other is None or other.steps != tuple(current["steps"]), -bit)
                for bit in sorted(range(len(self.spec["axes"])), key=removal):
                    if not current["mask"] & (1 << bit):
                        continue
                    mask = current["mask"] ^ (1 << bit)
                    cid = f"{current['flow']}.{mask}"
                    case = self.cases.get(cid)
                    if not case:
                        continue
                    if cid not in self.rows:
                        if price(self.plan, case) > allowance - (initial - self.left):
                            continue
                        self.visit(case, "reduce")
                    trial = self.rows.get(cid)
                    if trial:
                        tried.append(cid)
                        if (trial["state"] == row["state"] and rule in trial[failed_side]
                                and _symptom(trial, rule) == identity):
                            current = trial
                self.shrinks.append(dict(original=row["id"], rule=rule, tried=tried,
                                         reduced=current["id"]))

    def run(self):
        for cid, reason in self.fixed.items():
            self.visit(self.cases[cid], reason)
        missing = [cid for cid in self.fixed if cid not in self.rows]
        if missing:
            self.stop.add("mandatory_gap")
        if (not missing or self.blocked) and not self.plan["replay"]:
            for cid in self.independent:
                self.visit(self.cases[cid], "independent")
            if any(cid not in self.rows for cid in self.independent):
                self.stop.add("independent_gap")
            if ("independent_gap" not in self.stop or self.blocked) and "timeout" not in self.stop:
                floor = min(self.left, self.plan["shrink"])
                if self.left > floor:
                    def select(case, reason):
                        if self.left <= floor:
                            return None
                        return self.visit(case, reason, floor=floor)
                    pool = self.cases
                    if self.blocked:
                        # A failed reset stops every write. Keep read-only probes
                        # available and retain every mandatory or sample gap.
                        pool = {k: c for k, c in pool.items() if not c.sequence or k in self.rows}
                    if self.plan["prior"]:
                        seen = set(self.plan["prior"]["seen"])
                        pool = {k: c for k, c in self.cases.items() if k not in seen or k in self.rows}
                    search(self.spec, pool, strategy(self.plan), self.plan["seed"],
                           self.signatures, select)
                if floor:
                    self.reduce(floor)
        rows = list(self.rows.values())
        verdict, ok = summarize(rows, missing, self.stop)
        repeated = {r["id"] for r in rows if all(
            len(batch) == 2 and all(t["status"] == "ok" for t in batch) for batch in r["samples"])}
        sampled = {r["id"] for r in rows if r["state"] == "sampled"}
        measured = repeated | sampled
        costs = self.log.costs()
        require(costs["calls"] == self.log.index == sum(self.phase_cost.values()),
                "unconsumed or missing calls")
        return dict(schema="qe-change-result/1", run_id=self.plan["run_id"], plan_id=self.log.identity,
                    scope_id=scope_id(self.plan),
                    progress=progress(self.plan, measured, self.log.index),
                    evidence_id=self.log.tip, verdict=verdict, mandatory_ok=ok,
                    strategy=strategy(self.plan), effort=self.plan["effort"], sampled=sorted(sampled),
                    repeated_coverage=coverage(self.spec, self.cases, repeated),
                    mandatory_missing=missing, stop=sorted(self.stop), release="NOT_AUTHORIZED",
                    independent_review="NOT_RUN", cases=rows, reductions=self.shrinks,
                    counts=dict(Counter(row["state"] for row in rows)),
                    coverage=coverage(self.spec, self.cases, measured),
                    unmeasured=[cid for cid in self.cases if cid not in measured],
                    skipped=[cid for cid in self.cases if cid not in self.rows],
                    phases=dict(self.phase_cost), costs=costs)


def _save(root, files):
    root.mkdir(exist_ok=True)
    require(not root.is_symlink() and root.is_dir(), "invalid artifact folder")
    for name, data in files.items():
        path = root / name
        raw = data.encode("utf8")
        if path.exists():
            require(_file(path).read_bytes() == raw, "refusing to replace evidence")
        else:
            with path.open("xb") as stream:
                stream.write(raw)


def run(spec, oracle, targets, folder, *, bank=None, resume=False, stop_after=None,
        expect_scope=None, required_reviews=(), **options):
    """Execute trusted adapters. A pause is only taken between fresh isolated trials."""
    from .change_report import artifacts
    root = Path(folder)
    targets = tuple(targets)
    if resume:
        previous = read(_file(root / "plan.json"))
        options.update(run_id=previous["run_id"], stamp=previous["stamp"])
    plan = make_plan(spec, oracle, targets, reviews=reviews(bank, spec, oracle), **options)
    require(expect_scope is None or expect_scope == scope_id(plan), "preflight scope changed")
    require(set(required_reviews) <= {digest(row) for row in plan["reviews"]},
            "replay requires the original review bank")
    with journal(root, plan, resume=resume, stop_after=stop_after, local_wal=True) as log:
        try:
            result = _Run(plan, log, targets).run()
        except Pause as pause:
            phase, request, units = pause.args
            paused = dict(verdict="PAUSED", costs=log.costs(), release="NOT_AUTHORIZED",
                          next_job=dict(phase=phase, request=request, units=units))
            log.checkpoint(paused)
            return paused
        log.finish(result)
        _save(root / "final", artifacts(plan, result))
        return result


def verify(folder):
    """Re-execute the selector, case generator, cost ledger and verifier without a target."""
    from .change_report import artifacts
    root = Path(folder)
    require(root.is_dir() and not root.is_symlink(), "invalid evidence folder")
    try:
        with _connect(root / "writer.sqlite"), _connect(root / "observations.sqlite") as db:
            require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
                    and db.execute("SELECT count(*) FROM header").fetchone() == (1,),
                    "damaged observations")
            path = _file(root / "plan.json")
            plan = read(path)
            require(path.read_bytes() == canonical(plan), "noncanonical plan")
            prepare(plan)
            log = Journal(db, digest(plan), plan["budget"], 0)
            require(log.completed and log.paused is None, "no completed evidence")
            result = _Run(plan, log, None).run()
            log.finish(result)
            final = root / "final"
            require(final.is_dir() and not final.is_symlink(), "invalid report folder")
            for name, content in artifacts(plan, result).items():
                path = _file(final / name)
                raw = content.encode("utf8")
                require(path.stat().st_size == len(raw) and path.read_bytes() == raw,
                        "inconsistent artifact: " + name)
            return plan, result
    except (sqlite3.Error, TypeError, KeyError, IndexError, RecursionError, Diverged, Pause) as exc:
        raise ValueError("incomplete or divergent evidence") from exc
