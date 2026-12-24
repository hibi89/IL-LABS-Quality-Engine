"""Durability, isolation and replay of a long-lived, one-job-at-a-time exchange."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.external import respond
from quality_engine import campaign
from quality_engine.contracts import canonical, decode_json, read
from quality_engine.exchange import advance, reply, stream
from quality_engine.receipt import verify_run
from tests.test_channel import Duplex


class LiveExchange(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'실험'
        self.spec = read('examples/external.json')

    def test_one_plan_durable_jobs_and_exclusive_cursor(self):
        visited = []
        def inspect(job):
            i = job['payload']['index']
            visited.append(i)
            self.assertEqual(read(self.root/'jobs'/f'{i}.json'), job)
            # A paused exchange may only be consumed by the writer holding the lock.
            if i in (1, 3, 8, 15):
                with self.assertRaises(ValueError):
                    advance(self.spec, self.root)
                with self.assertRaises(ValueError):
                    verify_run(self.root)
            return respond(job)
        pipe = Duplex(inspect)
        with patch.object(campaign, 'plan', wraps=campaign.plan) as planner:
            self.assertEqual(stream(self.spec, self.root, pipe, pipe), 1)
            self.assertEqual(planner.call_count, 5)  # one connection + four blocked writers
        self.assertEqual(visited, list(range(1, 16)))
        report = read(self.root/'final/report.json')
        self.assertEqual(verify_run(self.root)['calls'], 15)
        with sqlite3.connect((self.root/'observations.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            rows = [decode_json(t[0]) for t in db.execute('select payload from calls order by id')]
        db.close()
        for column, total in [('cpu_ns', 'callback_cpu_ns'), ('wall_ns', 'callback_ns')]:
            self.assertEqual(sum(t[column] for t in rows), report['costs'][total])

    def test_eof_after_a_paid_prefix_and_continuation(self):
        class End(Duplex):
            def readline(self, limit):
                if len(self.messages) == 10:
                    return b''
                return super().readline(limit)
        pipe = End(respond)
        self.assertEqual(stream(self.spec, self.root, pipe, pipe), 3)
        checked = verify_run(self.root)
        self.assertEqual((checked['calls'], checked['state']), (9, 'PAUSED'))
        last = pipe.messages[-1]
        current = advance(self.spec, self.root)
        self.assertEqual(current['job'], last)
        changed = deepcopy(self.spec)
        changed['seed'] += 1
        with self.assertRaises(ValueError):
            stream(changed, self.root, BytesIO(), BytesIO())
        self.assertEqual(verify_run(self.root), checked)
        self.assertEqual(advance(self.spec, self.root, respond(last))['costs']['calls'], 10)
        rest = Duplex(respond)
        self.assertEqual(stream(self.spec, self.root, rest, rest), 1)
        self.assertEqual([x['payload']['index'] for x in rest.messages[:-1]], list(range(11, 16)))
        self.assertEqual(verify_run(self.root)['calls'], 15)

    def test_duplicate_after_prefix_keeps_matching_job_only(self):
        def answer(job):
            i = job['payload']['index']
            return respond(read(self.root/'jobs/4.json') if i == 5 else job)
        pipe = Duplex(answer)
        with self.assertRaises(ValueError):
            stream(self.spec, self.root, pipe, pipe)
        before = verify_run(self.root)
        self.assertEqual(before['calls'], 4)
        pending = self.root/'jobs/5.json'
        raw = pending.read_bytes()
        good = respond(read(pending))
        pending.write_bytes(canonical(pipe.messages[0]))
        for f in (lambda: advance(self.spec, self.root, good),
                  lambda: stream(self.spec, self.root, BytesIO(), BytesIO()),
                  lambda: verify_run(self.root)):
            with self.assertRaises(ValueError):
                f()
        pending.write_bytes(raw)
        self.assertEqual(verify_run(self.root), before)
        self.assertEqual(advance(self.spec, self.root, good)['costs']['calls'], 5)

    def test_failure_read_write_and_exit_do_not_forge_results(self):
        class Broken(Duplex):
            def write(self, data):
                if len(self.messages) == 3:
                    raise BrokenPipeError()
                return super().write(data)
        peer = Broken(respond)
        with self.assertRaises(BrokenPipeError):
            stream(self.spec, self.root, peer, peer)
        self.assertEqual(verify_run(self.root)['calls'], 3)
        self.assertFalse((self.root/'final').exists())
        next_peer = Duplex(respond)
        self.assertEqual(stream(self.spec, self.root, next_peer, next_peer), 1)
        self.assertEqual(next_peer.messages[0]['payload']['index'], 4)

    def test_stable_equivalence_with_file_mode_for_all_outcomes(self):
        def run(job):
            x = job['payload']['request']['input']
            if job['payload']['phase'] == 'training' or not any(x.values()):
                return respond(job)
            status = ('rejected' if not x['left'] else 'timeout' if x['reverse'] else 'error')
            return reply(job, dict(status=status))
        pipe = Duplex(run)
        self.assertEqual(stream(self.spec, self.root, pipe, pipe), 1)
        other = self.root.parent/'files'
        last = advance(self.spec, other)
        while last['status'] == 'PAUSED':
            last = advance(self.spec, other, run(last['job']))
        new = read(self.root/'final/report.json')
        self.assertEqual(verify_run(other)['calls'], verify_run(self.root)['calls'])
        self.assertEqual({t['status'] for t in new['cases']},
                         {'ok', 'rejected', 'error:TimeoutError', 'error:ExternalFailure'})
        for key in ('cases', 'counts', 'status', 'pairs', 'minimum', 'plan_id', 'reason'):
            self.assertEqual(new[key], last[key])
        self.assertEqual(new['costs']['phases'], last['costs']['phases'])
