"""Compare the same paid observations with per-job replay and one open writer."""
from pathlib import Path
from statistics import mean, median, stdev
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import sys

from quality_engine.contracts import canonical, decode_json, digest, read
from quality_engine.exchange import advance, reply, stream
from quality_engine.receipt import verify_run
from quality_engine.sovia import consume, result_message, unpack
from .paired import save
from .time_exchange import peak_bytes

REPS = range(2250, 2400)
SIZES = (180, 340, 480, 660)


class Peer:
    def __init__(self):
        self.trace = []
        self.message = None

    def write(self, msg):
        if not msg.endswith(b'\n'):
            raise ValueError('incomplete job')
        self.message = decode_json(msg)
        return len(msg)

    def flush(self):
        pass

    def readline(self, limit):
        job = unpack(self.message, 'QE.JOB')
        value = {'status': 'ok', 'value': {'result': True}}
        self.trace.append([job[k] for k in ('phase', 'index', 'request')] + [value])
        line = canonical(reply(self.message, value)) + b'\n'
        if len(line) > limit:
            raise ValueError('oversized job')
        return line


def restart(spec, path, peer):
    # QE20-008 protocol. Both paths run on the same source and write all job files.
    result = advance(spec, path)
    while result['status'] == 'PAUSED':
        peer.write(canonical(result['job']) + b'\n')
        peer.flush()
        line = peer.readline(1_000_001)
        result = advance(spec, path, decode_json(line))
    peer.write(canonical(result_message(result)) + b'\n')
    peer.flush()
    return 1 if result['status'] == 'HOLD' else 0


def measure(seed, calls, path, mode):
    n = 1 if calls == 33 else 20
    spec = dict(schema=1, run_id='long', adapter='file-v1', revision='constant1',
                seed=seed, dimension=6, policy='legacy7', count=n,
                rows=[dict.fromkeys('abcdef', False) for _ in range(n)], state='reset',
                clock=0, budget=calls+3, screen=calls-n)
    peer = Peer()
    start, cpu = perf_counter(), process_time()
    if mode == 'open':
        code = stream(spec, path, peer, peer)
    else:
        code = restart(spec, path, peer)
    wall, cpu = perf_counter()-start, process_time()-cpu
    peak = peak_bytes()
    checked = verify_run(path)
    result = read(path/'final/report.json')
    assert consume(peer.message, plan_id=checked['plan_id'])['status'] == 'HOLD'
    assert peer.message == read(path/'final/sovia.json') and code == 1
    assert checked['calls'] == len(peer.trace) == calls == len(list((path/'jobs').glob('*.json')))
    assert result['counts'] == {'UNASSESSED': calls-n}
    assert result['not_run'] == n*64-(calls-n)
    for k in ('evidence_id', 'result_id'):
        del result[k]
    for k in ('callback_cpu_ns', 'callback_ns'):
        del result['costs'][k]
    return dict(identity=digest([peer.trace, result]), calls=calls, ms=round(1000*wall, 4),
                cpu=round(1000*cpu, 4), peak=peak)


def pair(rep, calls):
    modes = ('replay', 'open') if rep % 2 == 0 else ('open', 'replay')
    with TemporaryDirectory() as tmp:
        arms = {mode: measure(812+20*rep, calls, Path(tmp)/mode, mode) for mode in modes}
    if arms['replay']['identity'] != arms['open']['identity']:
        raise ValueError('changed observations')
    return dict(rep=rep, first=modes[0], **{m+'_'+k: v for m in ('replay', 'open')
                                           for k, v in arms[m].items()})


def summary(raw):
    expected = [(r, 33) for r in REPS] + [(2400+i, n) for i, n in enumerate(SIZES)]
    if len(raw) != len(expected):
        raise ValueError('incomplete population')
    for r, (rep, calls) in zip(raw, expected):
        if not (int(r['rep']) == rep and r['first'] == ('open' if rep % 2 else 'replay')
                and r['replay_identity'] == r['open_identity'] and len(r['open_identity']) == 64
                and int(r['replay_calls']) == int(r['open_calls']) == calls):
            raise ValueError('inconsistent pair')
    for calls in (33,) + SIZES:
        rows = [r for r in raw if int(r['open_calls']) == calls]
        for metric in ('ms', 'cpu', 'peak'):
            a, b = [[float(x[p+'_'+metric]) for x in rows] for p in ('replay', 'open')]
            diff = [y-x for x, y in zip(a, b)]
            yield dict(calls=calls, n=len(rows), metric=metric,
                       replay_median=median(a), open_median=median(b), delta=round(mean(diff), 4),
                       half95=round(1.96*stdev(diff)/len(diff)**.5, 4) if len(rows) > 1 else None,
                       median_saving_pct=round(100*(1-median(b)/median(a)), 3) if median(a) else None)


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    raw = []
    for r, n in [(i, 33) for i in REPS] + [(2400+i, v) for i, v in enumerate(SIZES)]:
        row = pair(r, n)
        raw.append(row)
        with (folder/(str(r)+'.json')).open('xb') as f:
            f.write(canonical(row))
        if len(raw) % 10 == 0 or n != 33:
            print(r, n, row['replay_ms'], row['open_ms'], flush=True)
    save(folder/'pairs.csv', raw)
    save(folder/'summary.csv', summary(raw))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
