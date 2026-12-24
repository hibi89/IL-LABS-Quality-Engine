from collections import Counter
from random import Random
from unittest import TestCase

from quality_engine.census import MODES
from quality_engine.sampling import proposals, sample


class CensusTests(TestCase):
    def exercise(self, fn, n=3, d=5, budget=96, mode='census', seed=812):
        calls = {}
        def observe(j,m):
            self.assertIn(j, range(n))
            self.assertIn(m, range(1<<d))
            self.assertNotIn((j,m), calls)
            status = fn(j,m,len(calls))
            calls[j,m] = status
            return status, (status,) if status.startswith('error:') else (), ()
        run = sample(observe,n,d,budget,seed,hull=True,diversity=True,
                     sweep=8,neighbors=d,census=mode)
        self.assertEqual(list(calls), [(j,m) for j,m,*_ in run['trace']])
        self.assertEqual(len(calls), budget)
        self.assertEqual(sum(run['per_block']), budget)
        if mode is None:
            return run
        detail = run['decision']
        paid = sum(v for k,v in detail.items() if k.startswith('paid_'))
        self.assertLessEqual(paid+detail['probes'], budget)
        if detail['empty_at'] is not None:
            k = detail['empty_at']
            block = detail['clean_block']
            records = [s for j,_,_,s,_ in run['trace'][:k] if j == block]
            self.assertEqual(records, ['ok']*(1<<d))
            self.assertEqual(run['trace'][k-1][0], block)
        elif mode != 'without-empty':
            self.assertEqual(detail['paid_scan'], paid)
        if detail['repeat_at'] is not None:
            at = detail['repeat_at']
            before = Counter(j for j,_,_,s,_ in run['trace'][:at-1] if s.startswith('error:'))
            self.assertEqual(max(before.values()), 1)
            j,_,_,s,_ = run['trace'][at-1]
            self.assertEqual(before[j],1)
            self.assertTrue(s.startswith('error:'))
        if mode in ('without-finish','census-only') or not detail['repeat_at']:
            self.assertEqual(detail['paid_finish'],0)
        if mode in ('without-cover','without-audit','census-only'):
            self.assertEqual(detail['paid_cover'],0)
        if mode in ('without-audit','census-only'):
            self.assertEqual(detail['paid_adjacent'] + detail['paid_opposite'],0)
        return run

    def test_census_is_evidence_only_after_last_observation(self):
        fn = lambda *_: 'ok'
        a = self.exercise(fn,budget=47)
        self.assertIsNone(a['decision']['empty_at'])
        self.assertEqual(a['per_block'],[31,8,8])
        b = self.exercise(fn,budget=48)
        self.assertEqual(b['decision']['empty_at'],48)
        self.assertEqual(b['per_block'],[32,8,8])
        self.assertEqual(a['trace'],b['trace'][:-1])
        self.assertEqual(b['decision']['paid_scan'],24)
        self.assertEqual(b['hits'],[])

    def test_pending_and_paid_opposite_are_distinct(self):
        anchor = proposals(5,'projection',812,32)[0]
        fn = lambda j,m,t: 'error:X' if j==0 and m in (anchor,anchor^31) else 'ok'
        actual = self.exercise(fn)
        i = actual['decision']['empty_at']
        self.assertEqual(actual['decision']['repeat_at'],i+1)
        self.assertEqual(actual['trace'][i][:2],(0,anchor^31))
        before = self.exercise(fn,budget=i)
        self.assertTrue(before['decision']['census_pending'])
        self.assertEqual(before['decision']['paid_opposite'],0)
        after = self.exercise(fn,budget=i+1)
        self.assertEqual(after['decision']['paid_opposite'],1)
        self.assertEqual(before['trace'],after['trace'][:-1])
        self.assertFalse(actual['decision']['census_pending'])

    def test_no_empty_block_no_audit(self):
        fn = lambda j,m,t: 'error:X' if m==j else 'ok'
        a = self.exercise(fn)
        self.assertIsNone(a['decision']['empty_at'])
        self.assertEqual(len(a['hits']),3)

    def test_small_matches_original(self):
        fn = lambda j,m,t: 'error:X' if m%7==0 else 'ok'
        for mode in MODES:
            a = self.exercise(fn,budget=35,mode=mode)
            self.assertEqual(a['decision']['census_stop'],'small')
            self.assertEqual(a['trace'],self.exercise(fn,budget=35,mode=None)['trace'])

    def test_unavailable_never_certifies_or_restarts(self):
        for invalid in ('rejected','unknown','unstable'):
            fn = lambda j,m,t: invalid if t==47 else 'ok'
            detail = self.exercise(fn)['decision']
            self.assertIsNone(detail['empty_at'])
            self.assertEqual(detail['census_stop'],'unavailable')
            self.assertEqual(detail['census_stop_at'],48)
            self.assertEqual(detail['paid_scan'],24)
            self.assertFalse(detail['census_pending'])

    def test_third_failure_disables_intervention(self):
        a = self.exercise(lambda *_: 'error:X')
        self.assertEqual(a['decision']['census_stop'],'broad')
        self.assertEqual(a['decision']['paid_scan'],0)
        self.assertIsNotNone(a['decision']['repeat_at'])
        self.assertEqual(len(a['hits']),96)

    def test_paid_completion_and_reuse(self):
        a,b = (proposals(6,'projection',812+j,32)[0] for j in range(2))
        def fn(j,m,t):
            return 'error:X' if (j==0 and m in (a,a^63)) or (j==1 and m==b) else 'ok'
        run = self.exercise(fn,n=4,d=6,budget=256)
        detail = run['decision']
        self.assertGreater(detail['paid_finish'],0)
        self.assertGreater(detail['paid_cover'],0)
        self.assertGreater(detail['census_reused'],0)
        self.assertEqual(len(run['hits']),3)

    def test_same_binary_responses_independent_of_error_name(self):
        def run(name):
            return self.exercise(lambda j,m,t: name if j==2 and m in (1,30) else 'ok')
        self.assertEqual([x[:2] for x in run('error:abc')['trace']],
                         [x[:2] for x in run('error:def')['trace']])

    def test_exhaustion_including_expansion_and_interruption(self):
        rng = Random(90210)
        for mode in MODES:
            for d in range(2,9):
                n = 4
                loci = [set(rng.sample(range(1<<d),j)) for j in range(n)]
                fn = lambda j,m,t: 'error:X' if m in loci[j] else 'ok'
                run = self.exercise(fn,n,d,n*(1<<d),mode)
                self.assertEqual(run['per_block'],[1<<d]*n)
                self.assertEqual(len(run['hits']),6)
                self.exercise(fn,n,d,rng.randint(1,n*(1<<d)),mode)
        for d in (9,12):
            self.exercise(lambda j,m,t: 'error:X' if t==0 else 'ok',3,d,256)

    def test_invalid_configuration_rejected_before_call(self):
        options = dict(neighbors=5,sweep=8,census='census',diversity=True,hull=True)
        for change in (dict(census='other'),dict(census=True),dict(sweep=7),dict(neighbors=4),
                       dict(contrast='combined'),dict(method='random'),dict(batch=2)):
            with self.assertRaises(ValueError):
                sample(self.fail,3,5,96,**(options|change))

    def test_campaign_replays_pending_actions_and_binds_policy(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from examples.census_demo import fixture, request
        from quality_engine.campaign import Adapter, audit
        calls = []
        def run(i,x):
            calls.append(i)
            return fixture(i,x)
        adapter = Adapter('options','v1','none',run)
        with TemporaryDirectory() as folder:
            root = Path(folder)/'trial'
            paused = audit(request(),adapter,root,stop_after=128)
            self.assertEqual(paused['status'],'PAUSED')
            self.assertEqual(len(calls),128)
            with self.assertRaises(ValueError):
                audit(request('neighbor15'),adapter,root,resume=True)
            self.assertEqual(len(calls),128)
            report = audit(request(),adapter,root,resume=True)
            self.assertEqual(report['status'],'HOLD')
            self.assertEqual(report['decision']['empty_at'],120)
            self.assertEqual(report['decision']['paid_opposite'],2)
            self.assertEqual(report['counts']['CANDIDATE'],4)
            self.assertEqual(report,audit(request(),adapter,root,resume=True))
            self.assertEqual(len(calls),report['costs']['calls'])

    def test_offline_exchange(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from examples.offline import respond
        from quality_engine.contracts import read
        from quality_engine.exchange import advance
        task = dict(read('examples/exchange.json'),policy='census15')
        with TemporaryDirectory() as folder:
            root = Path(folder)/'trial'
            result = advance(task,root)
            for i in range(12):
                if result['status']!='PAUSED':
                    break
                result = advance(task,root,respond(result['job']))
            self.assertEqual(result['status'],'HOLD')
            self.assertEqual(result['decision']['census_stop'],'small')
            self.assertEqual(result['minimum']['changes'],['left','right'])

    def test_study_denominator_and_billing_checks(self):
        from examples.census_study import evaluate, inspect
        rows = evaluate(403,('sparseExact',),(180,))
        row = next(x for x in rows if x['method']=='census')
        for item in rows:
            inspect(item)
        for edit in (dict(paid=159),dict(paid_scan=1),dict(training=19),
                     dict(empty_at=3),dict(repeat_at=12),dict(at95=181,found=0)):
            with self.assertRaises(ValueError):
                inspect(dict(row,**edit))
