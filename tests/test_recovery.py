from contextlib import contextmanager, nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.durable import MODES, demonstrate
from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.contracts import pretty
from quality_engine.journal import journal
from quality_engine.local_demo import fixture, request
from quality_engine.recovery import Recovery, describe, exercise
from quality_engine.receipt import verify_run


class State:
    def __init__(self,fault=None):
        self.fault = fault
        self.n = 0
        self.probes = 0

    def reopen(self):
        self.probes += 1
        if self.fault=='initial' or (self.fault=='unavailable' and self.n==2):
            raise OSError('private')
        return dict(count=self.n)

    def perform(self,event):
        self.n += 1
        if self.n==2:
            if self.fault=='lost':
                raise TimeoutError('private')
            if self.fault=='reply':
                return dict(kind='APPLIED',point='end')
            if self.fault=='ambiguous':
                return dict(kind='INTERRUPTED',point='late')
            if self.fault=='return':
                return True
            if self.fault=='partial':
                self.n += 1
            if self.fault=='hard':
                raise KeyboardInterrupt
        return dict(kind='INTERRUPTED',point='commit') if event==2 else dict(kind='APPLIED',point='end')


def drill(s):
    steps = [dict(id='step'+str(i),event=i,state=dict(count=i),
                  receipt=dict(kind='INTERRUPTED',point='commit') if i==2
                  else dict(kind='APPLIED',point='end')) for i in (1,2,3)]
    return Recovery('local-v1','rows-v1',dict(count=0),steps,lambda:nullcontext(s))


class RecoveryTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)/'check'

    def test_known_restart(self):
        s = State()
        report = exercise(drill(s),budget=7)
        self.assertEqual((s.n,s.probes,report['calls'],report['status']),(3,4,7,'PASS'))
        self.assertNotIn('"count"',pretty(report))
        self.assertNotIn('"count"',pretty(describe(drill(s))))

    def test_unknown_outcome_never_retries(self):
        for failure,why in [('lost','unknown_outcome'),('unavailable','unreadable_state'),
                            ('return','unknown_outcome'),('reply','unverified_boundary'),
                            ('ambiguous','unverified_boundary')]:
            with self.subTest(failure=failure):
                s = State(failure)
                r = exercise(drill(s),budget=7)
                self.assertEqual((s.n,s.probes,r['calls'],r['status']),(2,3,5,'HOLD'))
                self.assertEqual((r['reason'],r['not_run']),(why,['step3']))
                self.assertNotIn('private',pretty(r))

    def test_initial_setup_and_release(self):
        @contextmanager
        def factory():
            yield State()
            raise OSError('private')
        s = State('initial')
        a = exercise(drill(s),budget=7)
        b = exercise(replace(drill(s),factory=factory),budget=7)
        c = exercise(replace(drill(s),factory=lambda:1/0),budget=7)
        d = exercise(replace(drill(State()),initial=dict(count=False)),budget=7)
        for x,reason,n in [(a,'unreadable_initial',1),(b,'cleanup_failed',7),
                           (c,'setup_failed',1),(d,'wrong_initial',1)]:
            self.assertEqual((x['status'],x['reason'],x['calls']),('HOLD',reason,n))
        self.assertEqual(b['verdict'],'PASS')
        self.assertFalse(b['closed'])
        self.assertEqual(s.n,0)

    def test_unexpected_receipt_is_failure(self):
        study = drill(State())
        study.steps[0]['receipt']['kind']='REJECTED'
        r = exercise(study,budget=7)
        self.assertEqual((r['status'],r['reason'],r['calls']),('FAIL','unexpected_reply',3))

    def test_reservation_and_strict_plan(self):
        s = State()
        orig = drill(s)
        with self.assertRaises(ValueError):
            exercise(orig,budget=6)
        with self.assertRaises(ValueError):
            plan(request(budget=43),replace(fixture(),drill=orig,candidate=None))
        for value in ([],orig.steps*2,[dict(orig.steps[0],receipt='done')],
                      [dict(orig.steps[0],state=None)],[dict(orig.steps[0],extra=True)]):
            with self.assertRaises(ValueError):
                describe(replace(orig,steps=value))
        self.assertEqual(s.n,0)

    def test_measured_prefix_and_no_repair_after_unknown(self):
        s = State('lost')
        a = replace(fixture(),drill=drill(s))
        req = request(budget=100)
        paused = audit(req,a,self.folder,stop_after=40)
        self.assertEqual(paused['next_job']['units'],7)
        self.assertEqual(s.n,0)
        export(self.folder,paused)
        self.assertEqual(verify_run(self.folder)['state'],'PAUSED')
        self.assertEqual(paused,audit(req,a,self.folder,resume=True,stop_after=6))
        with self.assertRaises(ValueError):
            audit(req,replace(a,drill=replace(a.drill,oracle_version='new')),self.folder,resume=True)
        r = audit(req,a,self.folder,resume=True)
        self.assertEqual(r['costs']['phases']['recovery'],5)
        self.assertEqual(r['costs']['calls'],39)
        self.assertEqual((r['status'],r['reason'],r['repair']),('HOLD','unknown_outcome',None))
        self.assertIsNone(r['minimum'])
        export(self.folder,r)
        self.assertEqual(verify_run(self.folder)['state'],'HOLD')
        self.assertEqual(r,audit(req,a,self.folder,resume=True))
        self.assertEqual(s.n,2)

    def test_hard_stop_cannot_repeat_unknown_prefix(self):
        s = State('hard')
        a = replace(fixture(),drill=drill(s))
        req = request(budget=100)
        with self.assertRaises(KeyboardInterrupt):
            audit(req,a,self.folder)
        with self.assertRaisesRegex(ValueError,'unknown outcome'):
            audit(req,a,self.folder,resume=True)
        self.assertEqual(s.n,2)

    def test_unchanged_observation_at_unknown_boundary_is_not_success(self):
        state = State('lost')
        r = exercise(drill(state),budget=7)
        self.assertTrue(r['trace'][-1]['state_matches'])
        self.assertIsNone(r['trace'][-1]['reply_matches'])
        self.assertEqual(r['status'],'HOLD')

    def test_measured_charge_checks_bound(self):
        with journal(self.folder,{'budget':7}) as log:
            with self.assertRaises(ValueError):
                log.call('recovery',dict(reserve=6),lambda:dict(calls=7),units=6,measured=True)

    def test_disk_subprocess_and_campaign_replay(self):
        for mode,n in zip(MODES,(17,5,9,15)):
            with self.subTest(mode=mode):
                result = demonstrate(self.folder/mode,mode)
                self.assertEqual(result['costs']['calls'],5+n)
                self.assertEqual(result['status'],'OBSERVED_PASS' if mode=='ok' else 'HOLD')
                self.assertEqual(result['recovery']['calls'],n)
                self.assertTrue(all(r['reply_matches'] for r in result['recovery']['trace']))
                if mode!='ok':
                    self.assertFalse(result['recovery']['trace'][-1]['state_matches'])
