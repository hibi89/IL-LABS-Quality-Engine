"""Controlled read/commit boundaries on disposable, shared in-memory SQLite stores.

Only the fixed synthetic fixture below runs. A coordinator orders commits.
The workers can wait together after reading, not race for an unrestricted lock.
"""
from concurrent.futures import Future
from contextlib import closing, ExitStack
from pathlib import Path
from statistics import mean, median, stdev
from threading import Event, Thread
from time import perf_counter, process_time
from uuid import uuid4
import sqlite3
import sys

from quality_engine.campaign import Adapter, audit
from quality_engine.campaign_report import export
from quality_engine.contracts import digest, pretty, require
from quality_engine.receipt import verify_run
from quality_engine.scenarios import interleavings, replay
from quality_engine.timeline import Timeline
from .paired import save
from .time_exchange import peak_bytes

ARMS = ('atomic', 'stale', 'double')
START = dict(total=17, pending=[])
UNITS = {'A': 2, 'B': 5}
TIMEOUT = 10


def plans():
    def actions(key):
        return [['read', key], ['commit', key]]
    return {'order'+str(i): [dict(at=10+j, event=e) for j, e in enumerate(row)]
            for i, row in enumerate(interleavings(actions('A'), actions('B')))}


class Writer:
    """A single live connection. Reading and committing are separate transactions."""
    def __init__(self, store, units):
        self.ready, self.done = Future(), Future()
        self.allow, self.abort = Event(), Event()
        self.thread = Thread(target=self.work, args=(store, units), name='synthetic-writer')
        self.thread.start()

    def work(self, store, units):
        try:
            with closing(store.connect()) as db:
                old = store.value(db)
                self.ready.set_result(old)
                if not self.allow.wait(TIMEOUT):
                    raise TimeoutError('commit was not released')
                if self.abort.is_set():
                    self.done.set_result(None)
                    return
                if store.mode == 'stale':
                    db.execute('UPDATE quantity SET total=?', (old + units,))
                else:
                    step = 2*units if store.mode == 'double' else units
                    db.execute('UPDATE quantity SET total=total+?', (step,))
                updated = store.value(db)
            self.done.set_result(updated)
        except Exception as exc:
            if not self.ready.done():
                self.ready.set_exception(exc)
            if not self.done.done():
                self.done.set_exception(exc)

    def finish(self, *, abort=False):
        if abort:
            self.abort.set()
        self.allow.set()
        self.thread.join(TIMEOUT)
        require(not self.thread.is_alive(), 'worker did not stop')
        return self.done.result(timeout=TIMEOUT)


class Store:
    def __init__(self, stack, mode, initial):
        require(mode in ARMS and initial == START, 'unexpected fixture')
        self.mode = mode
        self.uri = 'file:qe-'+uuid4().hex+'?mode=memory&cache=shared'
        self.db = stack.enter_context(closing(self.connect()))
        self.db.execute('CREATE TABLE quantity(total INTEGER NOT NULL)')
        self.db.execute('INSERT INTO quantity VALUES (?)', (initial['total'],))
        self.active = {}
        self.workers = []
        self.peak = 0
        self.broken = False
        stack.callback(self.cancel)

    def connect(self):
        return sqlite3.connect(self.uri, uri=True, timeout=1, isolation_level=None)

    @staticmethod
    def value(db):
        return db.execute('SELECT total FROM quantity').fetchone()[0]

    def snapshot(self):
        return dict(total=self.value(self.db), pending=sorted(self.active))

    def apply(self, event, clock):
        try:
            op, key = event
            require(not self.broken and key in UNITS and 10 <= clock.now <= 13, 'bad operation')
            if op == 'read':
                require(key not in self.active, 'duplicate reader')
                writer = self.active[key] = Writer(self, UNITS[key])
                self.workers.append(writer)
                seen = writer.ready.result(timeout=TIMEOUT)
                require(all(w.thread.is_alive() for w in self.active.values()), 'inactive reader')
                self.peak = max(self.peak, len(self.active))
                return seen
            require(op == 'commit' and key in self.active, 'missing reader')
            result = self.active[key].finish()
            del self.active[key]
            return result
        except Exception:
            self.broken = True
            raise

    def cancel(self):
        for writer in self.active.values():
            writer.abort.set()
            writer.allow.set()
        for writer in self.active.values():
            writer.thread.join(TIMEOUT)
        self.active.clear()
        require(all(not w.thread.is_alive() for w in self.workers), 'live worker after cleanup')
        if any(not w.done.done() or w.done.exception() is not None for w in self.workers):
            self.broken = True

    def restore(self, initial):
        self.cancel()
        self.db.execute('UPDATE quantity SET total=?', (initial['total'],))
        require(not self.broken, 'fixture error')


def total_rule(initial, trace):
    # Separately specified: 17 with two completed increments must end at 24.
    # No reference to the implementation, update mode, or observed serial run.
    if (initial != dict(total=17, pending=[]) or len(trace) != 4 or
            any(item['status'] != 'ok' for item in trace) or
            any([op for op, k in (item['event'] for item in trace) if k == key]
                != ['read', 'commit'] for key in ('A', 'B'))):
        return None
    return trace[-1]['state'] == dict(total=24, pending=[])


def campaign(stack, mode, oracle=total_rule):
    require(mode in ARMS and (oracle is total_rule or oracle is None), 'unversioned fixture')
    version = mode+'-v1'
    study = Timeline(version, 'total-v1' if oracle else 'absent', START, plans(),
                     lambda initial: Store(stack, mode, initial), oracle)
    # Stateless preview checks selection only. No execution of the workflow here.
    def preview(i, row):
        return dict(selected=sorted(k for k in row if row[k]))

    def present(i, row, result):
        return result['selected'] == [k for k in ('a', 'b') if row[k]]

    adapter = Adapter('quantity', version, 'selection-v1', preview, present, workflow=study)
    spec = dict(schema=1, run_id='quantity', revision=version, adapter=adapter.name,
                seed=812, policy='legacy7', count=1, dimension=2, state='initial', clock=10,
                rows=[dict(a=False, b=False)], budget=36, screen=4)
    return spec, adapter


def demonstrate(root, mode):
    with ExitStack() as stack:
        args = campaign(stack, mode)
        paused = audit(*args, root, stop_after=12)
        require(paused['status'] == 'PAUSED' and paused['costs']['calls'] == 9, 'unsafe pause')
        export(root, paused)
        require(verify_run(root)['state'] == 'PAUSED', 'invalid pause')
        report = audit(*args, root, resume=True)
        export(root, report)
        receipt = verify_run(root)
        proof = report['timeline']
        require(receipt['calls'] == (29 if mode == 'atomic' else 33) and
                receipt['state'] == ('OBSERVED_PASS' if mode == 'atomic' else 'HOLD') and
                all(r['restored'] for r in proof['results']), 'incomplete report')
        if mode != 'atomic':
            require(proof['confirmation']['reproduced'], 'unconfirmed')
        require(audit(*args, root, resume=True) == report, 'changed on replay')
        return report


def measure(rep, mode, traces=None):
    start, cpu = perf_counter(), process_time()
    records, peaks, results = [], [], []
    for seq in plans().values():
        with ExitStack() as stack:
            store = Store(stack, mode, START)
            row = replay(lambda initial: store, START, seq, budget=4,
                         oracle=total_rule, revision=mode+'-v1')
            require(row['calls'] == 4 and row['restored'] and store.snapshot() == START and
                    row['status'] in ('PASS', 'FAIL'), 'invalid run')
            peaks.append(store.peak)
            records.append(row)
            results.append(row['trace'][-1]['state']['total'])
    seconds, used = perf_counter()-start, process_time()-cpu
    if traces is not None:
        traces[mode] = records
    return dict(rep=rep, mode=mode, calls=sum(r['calls'] for r in records),
                restored=sum(r['restored'] for r in records),
                complete=sum(r['status'] == 'PASS' for r in records),
                trace=digest(records), peaks=''.join(map(str, peaks)),
                totals=' '.join(map(str, results)), ms=round(seconds*1000, 4),
                cpu_ms=round(used*1000, 4), peak_bytes=peak_bytes())


def check_traces(mode, records):
    require(len(records) == 6, 'missing schedules')
    totals = []
    for seq, record in zip(plans().values(), records):
        trace = record['trace']
        revision = mode+'-v1'
        require(len(trace) == record['calls'] == 4 and record['restored'] is True and
                record['initial'] == START and record['revision'] == revision and
                digest([revision, START, trace]) == record['evidence'], 'bad receipt')
        pending = set()
        level = START['total']
        for entry, step in zip(trace, seq):
            op, key = step['event']
            require(entry['at'] == step['at'] and entry['event'] == step['event'] and
                    entry['status'] == 'ok', 'wrong step')
            if op == 'read':
                pending.add(key)
            else:
                pending.remove(key)
                level = entry['value']
            require(type(level) is int and entry['value'] == level and
                    entry['state'] == dict(total=level, pending=sorted(pending)), 'bad observation')
        require(total_rule(START, trace) is not None and record['reason'] == 'declared_oracle' and
                record['verdict'] == record['status'] == ('PASS' if level == 24 else 'FAIL'),
                'wrong verdict')
        totals.append(level)
    return totals


def summary(rows, traces):
    require(len(rows) == 450 and set(traces) == set(ARMS), 'missing runs')
    for j, row in enumerate(rows):
        require(int(row['rep']) == j//3 and row['mode'] == ARMS[(j//3+j%3)%3],
                'incorrect order or identity')
    for mode, expected in (('atomic', [24]*6), ('stale', [24, 22, 19, 22, 19, 24]),
                           ('double', [31]*6)):
        selected = [r for r in rows if r['mode'] == mode]
        baseline = [r for r in rows if r['mode'] == 'atomic']
        totals = check_traces(mode, traces[mode])
        require(totals == expected, 'unexpected outcome')
        trace_id = digest(traces[mode])
        paired_ms = [float(a['ms'])-float(b['ms']) for a, b in zip(selected, baseline)]
        for row in selected:
            require(int(row['calls']) == 24 and int(row['restored']) == 6 and
                    int(row['complete']) == expected.count(24) and row['peaks'] == '122221' and
                    list(map(int, row['totals'].split())) == expected and
                    row['trace'] == trace_id and
                    float(row['ms']) > 0 and float(row['cpu_ms']) >= 0 and
                    int(row['peak_bytes']) > 0, 'inconsistent evidence')
        first = next((4*i for i, total in enumerate(totals, 1) if total != 24), None)
        yield dict(mode=mode, n=len(selected), calls=24, serial_only_failures=(
                   int(totals[0] != 24) + int(totals[-1] != 24)),
                   disagree_with_first=sum(v != totals[0] for v in totals),
                   total_failures=sum(v != 24 for v in totals), overlaps=4, first=first,
                   delta_ms=round(mean(paired_ms), 4),
                   half95=round(1.96*stdev(paired_ms)/len(paired_ms)**0.5, 4),
                   restored=6, median_ms=round(median(float(r['ms']) for r in selected), 4),
                   mean_cpu_ms=round(mean(float(r['cpu_ms']) for r in selected), 4),
                   peak_bytes=max(int(r['peak_bytes']) for r in selected))


def main(folder):
    folder.mkdir(exist_ok=False)
    for mode in ARMS:
        report = demonstrate(folder/mode, mode)
        print(mode, report['counts'], report['costs']['calls'], flush=True)
    traces = {}
    measurements = [measure(i, ARMS[(i+j)%3], traces if i == 0 else None)
                    for i in range(150) for j in range(3)]
    with (folder/'traces.json').open('x', encoding='utf8', newline='\n') as f:
        f.write(pretty(traces))
    save(folder/'pairs.csv', measurements)
    save(folder/'summary.csv', summary(measurements, traces))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
