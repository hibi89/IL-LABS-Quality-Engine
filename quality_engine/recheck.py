"""Supplement a fixed repair suite with the individually judged campaign inputs."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .contracts import canonical, digest, require
from .repair import intact


def index_inputs(rows, baseline, observations, cases, assess):
    """Keep separate row identities even when the raw input happens to match."""
    unique, skipped = {}, Counter()
    def consider(i, row, status, value, verdict):
        if status != 'ok' or verdict[0] not in ('PASS', 'FAIL'):
            skipped[verdict[0]] += 1
            return
        k = i, digest(row)
        record = dict(index=i, input_id=k[1], value_id=digest(value),
                      verdict=verdict[0], rules=list(verdict[1]))
        if k not in unique:
            unique[k] = (row, record)
        elif record != unique[k][1]:
            skipped['unstable'] += 1

    for i, (status, value) in enumerate(baseline):
        consider(i, rows[i], status, value, assess(i, rows[i], status, value))
    for case, (i, _, _, row, status, value, _) in zip(cases, observations, strict=True):
        consider(i, row, status, value, (case['verdict'], case['rules']))
    return list(unique.values()), dict(skipped)


def supplement(candidate, inputs, skipped, log, assess, limit):
    """Check the original evidence twice and apply the same oracle twice to a change."""
    records = [r for _, r in inputs]
    total = len(records)
    require(4*total <= limit, 'unexpected recheck cost')
    evidence = dict(scope='baseline_screen_numeric', cases=records, excluded=skipped,
                    sample_id=digest([records, skipped]), calls=0, status='HOLD',
                    runs=[], integrity=True, stable=False, unchanged=False)
    origin = candidate.path
    if not intact(origin, candidate.source_sha):
        evidence['integrity'] = False
        return evidence
    raw = origin.read_bytes()
    if sha256(raw).hexdigest() != candidate.source_sha:
        evidence['integrity'] = False
        return evidence
    if not total or skipped:
        evidence['unchanged'] = True
        return evidence
    with TemporaryDirectory(prefix='qe-check-') as folder:
        for step, content in enumerate((raw, candidate.change, raw, candidate.change)):
            path = Path(folder) / str(step) / origin.name
            path.parent.mkdir()
            path.write_bytes(content)
            before = step % 2 == 0
            source = sha256(content).hexdigest()
            result = []
            evidence['runs'].append(result)
            for row, prior in inputs:
                def actual():
                    try:
                        value = candidate.runner(path, deepcopy(row))
                        require(type(value) is dict, 'expected a JSON object')
                        canonical(value)
                        answer = ['ok', value]
                    except Exception:
                        answer = ['unavailable', None]
                    return answer if intact(path, source) else ['copy_changed', None]

                i = prior['index']
                status, value = log.call('recheck', dict(source=source, index=i, input=row,
                                                          sample=evidence['sample_id'], step=step),
                                         actual)
                evidence['calls'] += 1
                fault = None
                if status != 'ok':
                    fault = status
                else:
                    verdict, ids = assess(i, row, status, value)
                    if before:
                        if (digest(value) != prior['value_id'] or verdict != prior['verdict']
                                or list(ids) != prior['rules']):
                            fault = 'original_differs'
                    elif verdict != 'PASS':
                        fault = ('regression' if prior['verdict'] == 'PASS' else 'unresolved') if (
                            verdict == 'FAIL') else 'unassessed'
                result.append(dict(output_id=digest(value), fault=fault))
                if (status == 'copy_changed' or not intact(path, source)
                        or digest(candidate.cases) != candidate.suite_id):
                    evidence['integrity'] = False
                    break
            if not evidence['integrity']:
                break
    runs = evidence['runs']
    evidence['unchanged'] = intact(origin, candidate.source_sha)
    evidence['stable'] = len(runs) == 4 and runs[:2] == runs[2:]
    if (evidence['unchanged'] and evidence['stable'] and evidence['integrity']
            and evidence['calls'] == 4*total and all(not r['fault'] for run in runs for r in run)):
        evidence['status'] = 'VERIFIED_OBSERVATIONS'
    return evidence
