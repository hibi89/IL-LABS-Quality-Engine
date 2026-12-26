"""Offline parcel dispatch. Derive routes from actual events, totals from a separate log."""
from pathlib import Path

from quality_engine.contracts import digest, pretty
from quality_engine.change_adapter import Target
from quality_engine.routes.sensor import Paths

AXES = ["retry", "lag", "stale", "pause"]
PATHS = Paths([["start", "done"], ["start", "await", "done"],
               ["start", "await", "lookup", "done"], ["start", "hold"]])


def fixture():
    # The contract and outcomes are defined separately from the simulated client.
    routes = [3 if m & 12 else 0 if not m & 1 else 2 if m & 2 else 1 for m in range(16)]
    request = dict(schema="qe-routes/1", project="parcel", flow="dispatch", axes=AXES[:],
                   routes=routes, required=[0, 1, 2, 3], fixed=[0], nodes=10000,
                   budget=8, pair_scope="suite")
    flow = dict(id="dispatch", mode="query", fields=["route", "items", "linked"],
                steps=[], initial=None, exclude=[])
    spec = dict(schema="qe-change/1", project="parcel", tenant="local", environment="sandbox",
                input_version="1", axes=AXES[:], flows=[flow], mandatory=["dispatch.0"],
                pairwise=False, source_kind="synthetic")
    rules = dict(schema="qe-oracle/1", spec_id=digest(spec), source="parcel-policy", version="1",
                 rules=[dict(id="sequence", flow="dispatch", field="route", expected=routes[:]),
                        dict(id="quantity", flow="dispatch", field="items",
                             expected=[0 if m & 12 else 5 for m in range(16)]),
                        dict(id="identity", flow="dispatch", field="linked", expected=True)])
    return request, spec, rules


def target(build):
    def query(job, limit):
        x = job["inputs"]
        log, ledger = ["start"], []
        if x["pause"] or x["stale"]:
            log.append("hold")
        else:
            ledger.append(("match", 5))
            if x["retry"]:
                log.append("await")
                if x["lag"] and build != "drift":
                    log.append("lookup")
                    if build == "duplicate":
                        ledger.append(("match", 5))
                    if build == "swapped":
                        ledger[0] = ("other", 5)
            log.append("done")
        if build == "missing":
            return {}
        return PATHS.observe(log, dict(items=sum(q for _, q in ledger),
                                      linked=all(key == "match" for key, _ in ledger)))
    return Target(build, "parcel-v1", query)


def write_example(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    req, spec, rules = fixture()
    files = dict(request=req, project=spec, oracle=rules)
    for build in ("clean", "duplicate", "drift", "swapped", "missing", "repaired"):
        adapter = target(build)
        rows = {}
        for m in range(16):
            job = dict(inputs={name: bool(m & (1 << i)) for i, name in enumerate(AXES)})
            rows[f"dispatch.{m}"] = [[adapter.call(job, 1000)] for _ in range(2)]
        files[build] = dict(schema="qe-recording/1", spec_id=digest(spec), build=build,
                            adapter_version=adapter.version, rows=rows)
    for name, data in files.items():
        with (folder/(name+".json")).open("x", encoding="utf8") as f:
            f.write(pretty(data))
