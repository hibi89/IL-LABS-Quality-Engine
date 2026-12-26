"""Small isolated shop. A successful response can hide a second stock debit."""
from .change_adapter import Target
from .change_spec import validate
from .contracts import digest, require


def switches():
    """A stable recorded query with a single non-zero response among 256."""
    flow = dict(id="probe", mode="query", fields=["code"], steps=[], initial=None, exclude=[])
    spec = dict(schema="qe-change/1", project="flags", tenant="lab", source_kind="synthetic",
                input_version="1", environment="isolated", axes=list("ABCDEFGH"),
                mandatory=[], pairwise=False, flows=[flow])
    oracle = dict(schema="qe-oracle/1", spec_id=digest(spec), version="1", source="constant",
                  rules=[dict(id="FLAG-1", flow="probe", field="code", expected=0)])
    records = dict(schema="qe-recording/1", spec_id=digest(spec), build="candidate",
                   adapter_version="1", rows={
                       c.id: [[dict(code=int(c.mask == 154))] for _ in range(2)]
                       for c in validate(spec).values()})
    return dict(project=spec, oracle=oracle, candidate=records)


def shop():
    spec = dict(schema="qe-change/1", project="test-shop", tenant="lab", source_kind="synthetic",
                input_version="checkout-1", environment="empty-shop",
                axes=["lost", "retry", "gift", "priority"], mandatory=["order.0", "quote.0"],
                pairwise=False, flows=[
                    dict(id="order", mode="sequence", fields=["orders", "stock"],
                         steps=[dict(action="submit"), dict(action="resubmit", when="retry")],
                         initial=dict(orders=0, stock=10), exclude=[]),
                    dict(id="quote", mode="query", fields=["total"], steps=[],
                         initial=None, exclude=[])])
    rules = dict(schema="qe-oracle/1", spec_id=digest(spec), version="1", source="checkout-policy",
                 rules=[dict(id="ORDER-01", flow="order", field="orders", expected=1),
                        dict(id="STOCK-01", flow="order", field="stock", expected=9),
                        dict(id="PRICE-01", flow="quote", field="total",
                             expected=[100 + 10*bool(i & 4) + 5*bool(i & 8) for i in range(16)])])
    return spec, rules


def target(build):
    require(build in ("stable", "duplicate", "patched", "returned", "noisy", "reset-error"),
            "unknown demonstration build")
    store = {}
    iteration = 0

    def invoke(job, timeout_ms):
        nonlocal iteration
        op = job["op"]
        if op == "capabilities":
            return dict(ready=True)
        x = job["inputs"]
        if op == "query":
            return dict(total=100 + (10 if x["gift"] else 0) + (5 if x["priority"] else 0))
        if op == "reset":
            iteration += 1
            store.update(orders=0, stock=10 if build != "reset-error" else 8)
            return store.copy()
        if op == "action":
            duplicate = build in ("duplicate", "returned") or (build == "noisy" and iteration % 2)
            if not store["orders"] or (x["lost"] and duplicate):
                store["orders"] += 1
                store["stock"] -= 1
            return {}
        require(op == "read", "invalid operation")
        return store.copy()
    return Target(build, "shop-1", invoke)


STAGES = {"broken": ("stable", "duplicate"), "repair": ("duplicate", "patched"),
          "again": ("patched", "returned"), "clean": ("stable", "patched"),
          "flaky": ("stable", "noisy"), "blocked": ("stable", "reset-error")}


def recording(build):
    from .change_adapter import operations
    spec, _ = shop()
    t = target(build)
    rows = {}
    for case in validate(spec).values():
        rows[case.id] = [[t.call(op, 1000) for op in operations(spec, case, "local")]
                         for _ in range(2)]
    return dict(schema="qe-recording/1", spec_id=digest(spec), build=build,
                adapter_version=t.version, rows=rows)
