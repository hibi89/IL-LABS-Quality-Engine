"""Check one finite history against a trusted deterministic serial specification.

All timestamps must come from a single monotonic clock. Windows are half-open.
The specification runs on private copies. No target operation is repeated.
"""
from copy import deepcopy

from .contracts import canonical, decode_json, digest, keys, label, require


def _object(value):
    require(type(value) is dict and bool(value), 'expected a nonempty observation')
    raw = canonical(value)
    require(len(raw) <= 200_000, 'observation too large')
    restored = decode_json(raw)
    require(restored == value, 'use canonical JSON values with string keys')
    return restored


def check(initial, events, final, step, *, project=None, limit=8192):
    """Return a witness, a refutation, or an explicit reason for an inconclusive run.

    step(state, operation) returns (next_state, response) or None for an
    unspecified transition. project(state) returns the expected read-back.
    Missing replies and reads must be supplied as None, never inferred.
    """
    require(type(events) is list and 1 <= len(events) <= 8, 'expected 1..8 operations')
    require(type(limit) is int and 1 <= limit <= 50_000, 'invalid work limit')
    require((step is None or callable(step)) and (project is None or callable(project)),
            'expected trusted specification')
    start = _object(initial) if initial is not None else None
    readback = _object(final) if final is not None else None
    rows = []
    names = set()
    for row in events:
        keys(row, ('id','start','end','op','response'))
        name = label(row['id'])
        require(name not in names, 'duplicate operation')
        names.add(name)
        a,b = row['start'],row['end']
        require(type(a) is int and type(b) is int and 0 <= a < b < 1 << 63,
                'expected positive duration on one monotonic clock')
        reply = row['response']
        rows.append(dict(id=name,start=a,end=b,op=_object(row['op']),
                         response=_object(reply) if reply is not None else None))
    rows.sort(key=lambda r:(r['end'],r['start'],r['id']))
    previous = [sum(1<<i for i,x in enumerate(rows) if x['end'] <= r['start'])
                for r in rows]
    edges = sum(v.bit_count() for v in previous)
    observation = digest(dict(initial=start,events=rows,final=readback))
    visited = endpoints = 0
    unknown = exhausted = False

    def outcome(status,reason,path=()):
        return dict(status=status,reason=reason,witness=list(path),checked=visited,
                    endpoints=endpoints,precedence=edges,overlaps=len(rows)*(len(rows)-1)//2-edges,
                    observation=observation,limit=limit)

    if start is None or readback is None:
        return outcome('HOLD','incomplete_state')
    if any(r['response'] is None for r in rows):
        return outcome('HOLD','unknown_outcome')
    if step is None:
        return outcome('HOLD','missing_specification')

    expected_final = canonical(readback)
    expected_reply = [canonical(r['response']) for r in rows]

    def visit(state, used, path):
        nonlocal visited,endpoints,unknown,exhausted
        if len(path) == len(rows):
            endpoints += 1
            try:
                value = state if project is None else _object(project(deepcopy(state)))
                if canonical(value) == expected_final:
                    return path
            except Exception:
                unknown = True
            return None
        for i,r in enumerate(rows):
            bit = 1 << i
            if bit & used or previous[i] & ~used:
                continue
            if visited >= limit:
                exhausted = True
                return None
            visited += 1
            try:
                result = step(deepcopy(state),deepcopy(r['op']))
                if type(result) is not tuple or len(result) != 2:
                    unknown = True
                    continue
                new, answer = map(_object,result)
            except Exception:
                unknown = True
                continue
            if canonical(answer) != expected_reply[i]:
                continue
            answer = visit(new, used|bit, path+(r['id'],))
            if answer is not None or exhausted:
                return answer
        return None

    witness = visit(start,0,())
    if witness is not None:
        return outcome('PASS','consistent',witness)
    if exhausted:
        return outcome('HOLD','work_limit')
    if unknown:
        return outcome('HOLD','unspecified_transition')
    return outcome('FAIL','incompatible_state' if endpoints else 'incompatible_responses')
