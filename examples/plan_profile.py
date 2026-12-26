"""JSON-only conformance vectors for a separate test_plan reader.

The mock consumer starts with one trusted, empty local ledger. It receives
each file in index order. No model, outbound connection or live input.
"""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from quality_engine.change_adapter import Target
from quality_engine.change_registry import receive
from quality_engine.change_report import events
from quality_engine.change_run import run, verify
from quality_engine.contracts import Invalid, digest, keys, pretty, read, require


def fixture(folder):
    spec = dict(schema="qe-change/1", project="profile", tenant="lab", input_version="i1",
                environment="offline", source_kind="synthetic", axes=["gift", "rush"],
                mandatory=["quote.0"], pairwise=False,
                flows=[dict(id="quote", mode="query", fields=["total"],
                            steps=[], initial=None, exclude=[])])
    rules = dict(schema="qe-oracle/1", spec_id=digest(spec), version="1", source="flat",
                 rules=[dict(id="flat", flow="quote", field="total", expected=100)])

    def quote(job, limit):
        return dict(total=100)

    targets = [Target(build, "flat-1", quote) for build in ("base", "candidate")]
    result = run(spec, rules, targets, folder, budget=16, policy="boundary", seed=7,
                 stamp="2026-12-26T00:00:00Z", run_id="qe-profile-test-1")
    plan, restored = verify(folder)
    require(result == restored and result["verdict"] == "PASS" and
            len(result["cases"]) == 4, "unverified fixture")
    batches = {}
    for index, target in enumerate(plan["targets"]):
        context, rows = events(plan, result, target)
        require(rows == read(folder / f"final/plans-{index}.json"), "projection changed")
        batches[target["build"]] = dict(context=context, records=rows)
    return batches


def vectors(batches):
    base = batches["base"]["records"]
    other = batches["candidate"]["records"]
    fixed = next(r for r in base if r["mandatory"])
    probe = next(r for r in base if r["selection_reason"] == "independent")
    require(len(base) == len(other) == 4, "unexpected cohort")
    # Each rejected file must be atomic, including when it ends with a conflict.
    yield "late-conflict", "base", base + [dict(fixed, budget=3)], "reject"
    yield "missing-fixed", "base", [r for r in base if r != fixed], "reject"
    yield "missing-control", "base", [r for r in base if r != probe], "reject"
    yield "empty", "base", [], "reject"
    yield "valid", "base", base, "add"
    yield "same-event", "base", base + [fixed], "repeat"
    yield "reordered", "base", list(reversed(base)), "repeat"
    for name, patch in (
        ("tenant", dict(tenant_alias="another")),
        ("build", dict(build_ref="candidate")),
        ("version", dict(input_version="i2")),
        ("policy", dict(policy_version="other")),
        ("schema", dict(schema_version="2")),
        ("event", dict(event_id="another-event")),
        ("budget", dict(budget=fixed["budget"]+1)),
        ("boolean-budget", dict(budget=True)),
        ("scope", dict(run_id="other-run")),
        ("reason", dict(selection_reason="boundary")),
        ("demoted", dict(mandatory=False, selection_reason="qe")),
        ("prediction", dict(prediction_ref="unavailable")),
        ("unknown-field", dict(extra="synthetic")),
        ("non-utc", dict(observed_at="2026-12-26")),
    ):
        yield name, "base", [dict(r, **patch) if r == fixed else r for r in base], "reject"
    yield "mixed-files", "candidate", other + [fixed], "reject"
    yield "next-build", "candidate", other, "add"
    yield "resend", "candidate", other, "repeat"


def expect(state):
    return {"reject": dict(disposition="quarantine", added=0, repeated=0),
            "add": dict(disposition="ok", added=4, repeated=0),
            "repeat": dict(disposition="ok", added=0, repeated=4)}[state]


def create(destination):
    """Self-test the QE reader and export *only* synthetic fixture data."""
    destination = Path(destination)
    require(not destination.exists(), "use a new fixture directory")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        trusted = fixture(work / "source")
        steps, answers, files = [], [], {}
        for name, build, rows, state in vectors(trusted):
            context = trusted[build]
            try:
                outcome = receive(work / "ledger.sqlite", rows,
                                  context["context"], context["records"])
            except Invalid:
                actual = expect("reject")
            else:
                actual = dict(disposition="ok", **outcome)
            require(actual == expect(state), "reader disagrees on " + name)
            files[name] = rows
            steps.append(dict(id=name, build=build, file=name+".json"))
            answers.append(dict(id=name, **expect(state)))
        suite_id = digest([trusted, steps, files])
    destination.mkdir(parents=True)
    index = dict(schema="qe-profile-test/1", suite_id=suite_id,
                 trusted=trusted, steps=steps, source_kind="synthetic")
    answer = dict(schema="qe-profile-result/1", suite_id=suite_id, results=answers)
    for name, obj in [*files.items(), ("index", index), ("expected", answer)]:
        with (destination / (name+".json")).open("xb") as stream:
            stream.write(pretty(obj).encode("utf8"))
    return answer


def score(expected, response):
    """Compare with a local reader's structured counts, with no reader-supplied paths."""
    keys(response, ("schema", "suite_id", "results"))
    require(response["schema"] == expected["schema"] and response["suite_id"] == expected["suite_id"],
            "wrong evaluation scope")
    rows, reference = response["results"], expected["results"]
    require(type(rows) is list and len(rows) == len(reference), "missing or surplus results")
    mismatches = []
    for row, target in zip(rows, reference):
        keys(row, ("id", "disposition", "added", "repeated"))
        require(row["id"] == target["id"] and row["disposition"] in ("ok", "quarantine")
                and all(type(row[k]) is int and row[k] >= 0 for k in ("added", "repeated")),
                "bad result, order or type")
        if row != target:
            mismatches.append(target["id"])
    return mismatches


def main():
    parser = ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="new directory for the synthetic kit")
    group.add_argument("--responses", type=Path, help="compare another reader's result file")
    args = parser.parse_args()
    try:
        if args.out:
            answer = create(args.out)
            print("QE local checks:", len(answer["results"]), "External reader: NOT_RUN")
            return 0
        with TemporaryDirectory() as tmp:
            expected = create(Path(tmp) / "reference")
            missing = score(expected, read(args.responses))
        print("File differences:", len(missing), *missing)
        print("Comparison only. Independent acceptance: NOT_RUN")
        return int(bool(missing))
    except (OSError, ValueError, RecursionError):
        parser.error("cannot verify the fixture or read the requested path")


if __name__ == "__main__":
    raise SystemExit(main())
