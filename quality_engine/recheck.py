"""Supplement a fixed repair suite with the individually judged campaign inputs."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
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


class FixedEvidence:
    """Only the current campaign's four copies. No persisted cache or cross-index reuse."""
    def __init__(self):
        self.entries = {}
        self.remaining = 4_000_000

    def record(self, input_id, source, call, value):
        if type(value) is not dict:
            return
        raw = canonical(value)
        if len(raw) <= self.remaining:
            self.entries.setdefault(input_id, []).append((source, call, raw))
            self.remaining -= len(raw)

    def bind(self, candidate, fixed, records, end):
        require(fixed['status']=='VERIFIED_CANDIDATE' and fixed['link']['verified']
                and fixed['before']==candidate.source_sha
                and fixed['after']==sha256(candidate.change).hexdigest()
                and fixed['suite_id']==candidate.suite_id==digest(candidate.cases),
                'mismatched fixed verification')
        n = len(candidate.cases)
        require(fixed['calls']==4*n and len(fixed['observations'])==4,
                'incomplete fixed verification')
        indices = Counter(x['input_id'] for x in records)
        cues = [digest(x['input']) for x in candidate.cases]
        counts = Counter(cues)
        result = {}
        for k, key in enumerate(cues):
            items = self.entries.get(key, [])
            # Ambiguous row association, duplicate suite input or retention
            # limit: re-run the ordinary supplemental test on all four copies.
            if indices[key]!=1 or counts[key]!=1 or len(items)!=4:
                continue
            for step,(source,call,raw) in enumerate(items):
                observed = fixed['observations'][step][k]
                require(source==fixed['after' if step%2 else 'before']
                        and call==end-(4-step)*n+k+1
                        and observed['id']==candidate.cases[k]['id']
                        and sha256(raw).hexdigest()==observed['actual_id'],
                        'mismatched fixed output')
            result[key] = (candidate.cases[k]['id'], items)
        return result


def _review(prior, row, before, status, value, assess):
    fault = None
    if status != 'ok':
        fault = status
    else:
        verdict, ids = assess(prior['index'], row, status, value)
        if before:
            if (digest(value) != prior['value_id'] or verdict != prior['verdict']
                    or list(ids) != prior['rules']):
                fault = 'original_differs'
        elif verdict != 'PASS':
            fault = ('regression' if prior['verdict'] == 'PASS' else 'unresolved') if (
                verdict == 'FAIL') else 'unassessed'
    return dict(output_id=digest(value), fault=fault)


def _copy_call(candidate, copies, step, row):
    path, _ = copies[step]
    if not all(intact(p, s) for p, s in copies):
        return ['copy_changed', None]
    try:
        value = candidate.runner(path, deepcopy(row))
        require(type(value) is dict, 'expected a JSON object')
        canonical(value)
        answer = ['ok', value]
    except Exception:
        answer = ['unavailable', None]
    return answer if all(intact(p, s) for p, s in copies) else ['copy_changed', None]


def supplement(candidate, inputs, skipped, log, assess, limit, *, capture=None, fixed=None):
    """Require the same oracle twice on both versions. A stopped comparison cannot pass."""
    records = [r for _, r in inputs]
    total = len(records)
    require(4*total <= limit, 'unexpected recheck cost')
    early = candidate.stop_on_regression
    extra = candidate.reuse_fixed or early
    evidence = dict(scope='baseline_screen_numeric', cases=records, excluded=skipped,
                    sample_id=digest([records, skipped]), calls=0, status='HOLD',
                    runs=[], integrity=True, stable=False, unchanged=False)
    if extra:
        evidence.update(reused=0, links=[], incomplete=total, stop=None, unreviewed=4*total)
    origin = candidate.path
    if not intact(origin, candidate.source_sha):
        evidence['integrity'] = False
        return evidence
    raw = origin.read_bytes()
    if sha256(raw).hexdigest() != candidate.source_sha or digest(candidate.cases)!=candidate.suite_id:
        evidence['integrity'] = False
        return evidence
    if not total or skipped:
        evidence['unchanged'] = True
        return evidence
    links = {}
    if candidate.reuse_fixed:
        require(type(capture) is FixedEvidence and fixed is not None,'fixed observations required')
        links = capture.bind(candidate, fixed, records, log.index)
    # In ordinary mode keep step-major order, including exactly the same journal requests.
    order = (((k, step) for k in range(total) for step in range(4)) if early else
              ((k, step) for step in range(4) for k in range(total)))
    runs = evidence['runs']
    with TemporaryDirectory(prefix='qe-check-') as folder:
        copies = []
        for step, content in enumerate((raw, candidate.change, raw, candidate.change)):
            path = Path(folder) / str(step) / origin.name
            path.parent.mkdir()
            path.write_bytes(content)
            copies.append((path, sha256(content).hexdigest()))
        for k, step in order:
            path, source = copies[step]
            row, prior = inputs[k]
            key = prior['input_id']
            if step==len(runs):
                runs.append([])
            if key in links:
                suite_case, observed = links[key]
                expected, call, payload = observed[step]
                require(source==expected and digest(row)==key, 'wrong fixed observation')
                status, value = 'ok', json.loads(payload)
                evidence['reused'] += 1
                evidence['links'].append(dict(position=k, step=step, case=suite_case, call=call))
            else:
                status, value = log.call('recheck', dict(source=source, index=prior['index'],
                                         input=row, sample=evidence['sample_id'], step=step),
                                         lambda: _copy_call(candidate, copies, step, row))
                evidence['calls'] += 1
            runs[step].append(_review(prior, row, step%2==0, status, value, assess))
            if (status=='copy_changed' or not intact(path, source)
                    or digest(candidate.cases)!=candidate.suite_id):
                evidence['integrity'] = False
                break
            if early and step==3 and k+1<total:
                before, after, again, repeat = (run[k] for run in runs)
                if (before==again and after==repeat and before['fault'] is None
                        and after['fault']=='regression'):
                    evidence['stop'] = 'confirmed_regression'
                    break
        evidence['integrity'] &= all(intact(p, s) for p, s in copies)
    evidence['unchanged'] = intact(origin, candidate.source_sha)
    judged = sum(map(len,runs))
    require(judged==evidence['calls']+evidence.get('reused',0), 'wrong recheck total')
    if extra:
        evidence['unreviewed'] = 4*total-judged
        evidence['incomplete'] = total-(min(map(len,runs)) if len(runs)==4 else 0)
    evidence['stable'] = judged==4*total and len(runs)==4 and runs[:2]==runs[2:]
    if (evidence['unchanged'] and evidence['stable'] and evidence['integrity']
            and all(not r['fault'] for run in runs for r in run)):
        evidence['status'] = 'VERIFIED_OBSERVATIONS'
    return evidence
