"""Candidate ordering from capabilities and completed, anonymous observations only."""
from collections import Counter
from random import Random

from .adaptive import _patterns, schedule
from .coverage_screen import screen
from .routing import route

POLICIES = ("legacy7", "balanced", "auto", "explore", "random", "boundary", "static")


def independent(cases, fixed, count, seed):
    pool = [cid for cid in cases if cid not in fixed]
    return Random(710881 + seed).sample(pool, min(len(pool), count))


class _Done(Exception):
    pass


def search(spec, cases, policy, seed, previous, visit):
    """visit(case, reason) returns (status, signals, signature) or None to stop.

    The caller alone controls the budget. Signals come from the tested system,
    never from expected values or final pass/fail labels.
    """
    d = len(spec["axes"])
    names = [f["id"] for f in spec["flows"]]
    observed = dict(previous)
    if len(observed) == len(cases):
        return
    if policy in ("legacy7", "balanced", "auto"):
        def observer(index, mask):
            cid = f"{names[index]}.{mask}"
            if cid not in cases:
                return "excluded", (), ()
            if cid not in observed:
                item = visit(cases[cid], policy)
                if item is None:
                    raise _Done()
                observed[cid] = item
            return observed[cid]

        try:
            {"legacy7": schedule, "balanced": screen, "auto": route}[policy](
                observer, len(names), d, len(names) * (1 << d), seed)
        except _Done:
            pass
        return

    order = list(cases.values())
    Random(seed).shuffle(order)
    if policy in ("random", "boundary"):
        if policy == "boundary":
            order.sort(key=lambda c: min(c.mask.bit_count(), d - c.mask.bit_count()))
        for case in order:
            if case.id not in observed and visit(case, policy) is None:
                break
        return

    # Ties follow the seeded order. Cover a new flow before spending more on an old
    # one. Alternating a control with broad interactions keeps small budgets usable.
    patterns = [_patterns(d, width) for width in range(2, min(d, 4) + 1)]
    cover = {name: [0] * len(patterns) for name in names}
    signatures = {name: Counter() for name in names}
    spent, counts, novelty = Counter(), Counter(), Counter()
    max_steps = {name: max(len(c.steps) for c in order if c.flow == name) for name in names}
    last_new = {}

    def update(case, observation):
        flow = case.flow
        counts[flow] += 1
        spent[flow] += case.cost
        for i, table in enumerate(patterns):
            cover[flow][i] |= table[case.mask]
        if policy == "static" or observation[0] != "ok":
            return
        signature = observation[2]
        if signature not in signatures[flow]:
            novelty[flow] += 1
            last_new[flow] = case.mask
        signatures[flow][signature] += 1

    for cid, item in observed.items():
        update(cases[cid], item)
    remaining = {c.id: c for c in order if c.id not in observed}
    while remaining:
        active = {c.flow for c in remaining.values()}

        def priority(name):
            # The most recent extra observation can tip a near tie, never lock a
            # second flow out. Repeated identical responses give no extra reward.
            return (not counts[name], -spent[name] + novelty[name] / (counts[name] + 1),
                    bool(max_steps[name]), -names.index(name))

        flow = max(active, key=priority)
        seen = signatures[flow]
        plateau = len(seen) == 1 and 3 <= sum(seen.values()) < 4 + d
        reference = last_new.get(flow)

        def rank(case):
            mask = case.mask
            gains = tuple((table[mask] & ~cover[flow][i]).bit_count()
                          for i, table in enumerate(patterns))
            weight = mask.bit_count()
            if not counts[flow]:
                return (len(case.steps), weight)
            if counts[flow] == 1:
                return (mask == 0, *gains)
            if plateau:
                return (weight == 1, *gains)
            # A periodic contrast checks a neighbor of the last new response.
            contrast = (reference is not None and counts[flow] % 5 == 4
                        and (mask ^ reference).bit_count() == 1)
            return (contrast, *gains, -abs(d - 2 * weight), -case.cost)

        selected = max((c for c in remaining.values() if c.flow == flow), key=rank)
        reason = ("state_path" if selected.sequence else "boundary") if not counts[flow] else (
            "control" if counts[flow] == 1 else "isolation" if plateau else
            "neighbor" if rank(selected)[0] else "coverage")
        item = visit(selected, reason)
        if item is None:
            break
        del remaining[selected.id]
        update(selected, item)
