from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from sqlite3 import ProgrammingError
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.ordered_writes import (
    ARMS, START, Store, campaign, check_traces, demonstrate, measure, plans, summary, total_rule
)
from quality_engine.campaign import audit
from quality_engine.scenarios import Clock, replay


class SharedInMemoryStore(TestCase):
    def test_actual_overlap_and_visibility(self):
        with ExitStack() as stack:
            shared = Store(stack, 'stale', START)
            independent = Store(stack, 'atomic', START)
            self.assertNotEqual(shared.uri, independent.uri)
            self.assertEqual(shared.apply(['read', 'A'], Clock(10)), 17)
            self.assertEqual(shared.apply(['read', 'B'], Clock(11)), 17)
            self.assertEqual(len({w.thread.ident for w in shared.workers}), 2)
            self.assertTrue(all(w.thread.is_alive() for w in shared.workers))
            self.assertEqual(shared.apply(['commit', 'A'], Clock(12)), 19)
            self.assertEqual(shared.snapshot(), dict(total=19, pending=['B']))
            self.assertEqual(shared.apply(['commit', 'B'], Clock(13)), 22)
            self.assertEqual(independent.snapshot(), START)
            shared.restore(START)
            self.assertEqual(shared.snapshot(), START)
            self.assertTrue(all(not w.thread.is_alive() for w in shared.workers))
        with self.assertRaises(ProgrammingError):
            shared.snapshot()

    def test_incomplete_cancels_without_commit(self):
        with ExitStack() as stack:
            s = Store(stack, 'atomic', START)
            r = replay(lambda x: s, START, plans()['order1'][:2], budget=2, oracle=total_rule)
            self.assertEqual(r['status'], 'UNASSESSED')
            self.assertTrue(r['restored'])
            self.assertEqual(s.snapshot(), START)
            self.assertTrue(all(w.done.result() is None and not w.thread.is_alive()
                                for w in s.workers))

    def test_bad_sequence_never_passes(self):
        with ExitStack() as stack:
            s = Store(stack, 'atomic', START)
            r = replay(lambda x: s, START, plans()['order0'][1:], budget=3, oracle=total_rule)
            self.assertEqual((r['status'], r['reason']), ('HOLD', 'restore_failed'))
            self.assertEqual(r['verdict'], 'UNASSESSED')

    def test_no_oracle(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            r = audit(*campaign(stack, 'double', None), Path(tmp)/'run')
            self.assertEqual((r['status'], r['counts']), ('HOLD', dict(PASS=4, UNASSESSED=6)))
            self.assertIsNone(r['timeline']['confirmation'])

    def test_atomic_pause_and_replay_receipt(self):
        with TemporaryDirectory() as tmp:
            for mode, bad in zip(ARMS, (0, 4, 6)):
                with self.subTest(mode=mode):
                    r = demonstrate(Path(tmp)/mode, mode)
                    self.assertEqual(r['counts'].get('FAIL', 0), bad)
                    self.assertEqual(r['costs']['phases']['timeline'], 24)
                    self.assertEqual(r['costs']['phases'].get('timeline_replay', 0), 4 if bad else 0)

    def test_duplicate_evidence_and_damage(self):
        traces = {}
        measured = {m: measure(0, m, traces) for m in ARMS}
        for m in ARMS:
            self.assertEqual(measured[m]['peaks'], '122221')
        # Synthetic copies are only for validator tests. Never used as timing measurements.
        rows = [dict(measured[ARMS[(i+j)%3]], rep=i) for i in range(150) for j in range(3)]
        grouped = list(summary(rows, traces))
        self.assertEqual([r['disagree_with_first'] for r in grouped], [0, 4, 0])
        self.assertEqual([r['total_failures'] for r in grouped], [0, 4, 6])
        self.assertEqual([r['first'] for r in grouped], [None, 8, 4])
        altered = deepcopy(traces['double'])
        altered[2]['trace'][0]['value'] += 1
        with self.assertRaises(ValueError):
            check_traces('double', altered)
        rows[4]['rep'] = 2
        with self.assertRaises(ValueError):
            list(summary(rows, traces))
