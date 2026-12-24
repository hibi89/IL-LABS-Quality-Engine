"""Small executable systems under test. Never consult the expected results."""
from .adapter import capture


def receive(events, mode):
    seen, last, total = {}, None, 0
    for event in events:
        eid, units = event["id"], event["units"]
        if eid in seen and seen[eid] != units:
            return {"state": "conflict", "net": None}
        duplicate = (mode == "unique" and eid in seen) or (mode == "adjacent" and eid == last)
        if not duplicate:
            total += units
        seen[eid] = units
        last = eid
    return {"state": "ok", "net": total}


def view(scene, environment, broken):
    if scene["access"] == "guest":
        facts = {"days": None, "clause": None, "status": "hidden"}
    elif scene["as_of"] < "2026-06-01":
        facts = {"days": 10, "clause": "R2", "status": "previous"}
    else:
        facts = {"days": 5, "clause": "R8", "status": "current"}
    scale = 1
    if broken and environment["viewport"] == "compact":
        scale = 0.75
        if facts["status"] == "current":
            facts["clause"] = "R2"
    metrics = {"font_px": 16 * scale, "gap_px": 12 * scale, "button_px": 40 * scale}
    return {"facts": facts, "metrics": metrics}


def simulate(request, fixed=False):
    versions = [("r1", "sum", False), ("r2", "adjacent", False),
                ("r3", "unique", False), ("r4", "adjacent", True)]
    if fixed:
        versions.append(("r5", "unique", False))
    runs = []
    for revision, mode, broken in versions:
        def adapter(data, mode=mode, broken=broken):
            if "events" in data:
                return receive(data["events"], mode)
            if "scene" in data:
                return view(data["scene"], data["environment"], broken)
            return {"visible": data["owner"] == data["viewer"]}

        runs.append(capture(request, revision, adapter))
    return {"schema": 1, "project": request["project"], "plan_id": request["plan_id"],
            "source": "synthetic", "runs": runs}
