from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.equivalence import Equivalence, describe, inspect
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from examples.exceptions import fixture, measure


def checks(*terms):
    return Equivalence(('reverse',),False,32,(('reverse',terms),))


class DeclaredExceptions(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.r,self.a = registered('pair-declared',budget=112)

    def trial(self,name,rule,**kw):
        return audit(self.r,replace(self.a,pairs=rule,**kw),self.path/name)

    def test_unlabelled_and_explicit_points_stay_separate(self):
        rule = checks(('a',True),('c',True))
        r = self.trial('unlabelled',rule)
        p = r['pairs']
        self.assertEqual((p['compared'],p['exempt'],p['declared']),(24,8,'CONSISTENT'))
        self.assertEqual(r['counts'],{'UNASSESSED':64})
        self.assertEqual(r['status'],'HOLD')
        ruled = self.trial('ruled',rule,oracle=lambda i,x,y: not (x['a'] and x['c']))
        self.assertEqual(ruled['counts']['FAIL'],16)
        self.assertEqual(ruled['status'],'HOLD')

    def test_changed_exception_will_not_resume(self):
        req,a = fixture(2750,'one','except',64)
        output = self.path/'trial'
        held = audit(req,a,output,stop_after=66)
        self.assertEqual(held['status'],'PAUSED')
        export(output,held)
        self.assertEqual(verify_run(output)['calls'],66)
        with self.assertRaises(ValueError):
            audit(req,replace(a,pairs=replace(a.pairs,exceptions=())),output,resume=True)
        final = audit(req,a,output,resume=True)
        p = final['pairs']
        self.assertEqual((p['exempt'],p['declared'],p['compared']),(1,'FAIL',31))
        self.assertEqual(p['reproduction']['reason'],'reproduced')
        self.assertEqual(p['reproduction']['calls'],len(p['reproduction']['pairs'])*2)
        self.assertEqual(final['status'],'HOLD')
        report = export(output,final)
        self.assertIn('비교에서 제외한 쌍 1개',(report/'report.html').read_text(encoding='utf8'))
        self.assertEqual(verify_run(output)['calls'],65+p['calls'])
        self.assertEqual(audit(req,a,output,resume=True),final)

    def test_exempt_anchor_replays_without_claiming_global_minimum(self):
        r = self.trial('anchor',checks(('a',False)))
        x = r['pairs']['reproduction']
        self.assertEqual((x['reason'],x['calls'],x['minimality']),('reproduced',4,'unknown'))
        self.assertTrue(x['control_exempt'])
        self.assertEqual(set(x['changes']),{'a','c'})
        self.assertTrue(x['counterpart']['reverse'])

    def test_exempt_subset_is_not_a_reused_negative(self):
        for reuse in (False,True):
            r = self.trial(str(reuse),checks(('a',True),('c',False)),reuse_controls=reuse)
            x = r['pairs']['reproduction']
            self.assertEqual(len(x['exempt_trials']),1)
            self.assertEqual(x['minimality'],'unknown')
            self.assertEqual(x['reason'],'reproduced')
            self.assertFalse(x['control_exempt'])
            self.assertEqual(x['calls'],len(x['pairs'])*2)

    def test_exempt_everything_cannot_confirm_a_rule(self):
        spec,designs = plan(self.r,replace(self.a,pairs=checks(('a',True))))
        j = list(designs[0]['changes']).index('reverse')
        obs = [(0,0,k,{'a':True},'ok',{'v':k},[]) for k in (0,1<<j)]
        result = inspect(spec['pairs'],designs,obs,1)
        self.assertEqual((result['declared'],result['exempt'],result['missing']),('HOLD',1,['reverse']))
        obs[-1][3]['a'] = False
        with self.assertRaises(ValueError):
            inspect(spec['pairs'],designs,obs,1)

    def test_scalar_types_and_invalid_exceptions(self):
        r = self.trial('int',checks(('a',1)))
        self.assertEqual((r['pairs']['exempt'],r['pairs']['declared']),(0,'FAIL'))
        for x in (checks(),checks(('a',[])),checks(('a',float('nan'))),checks(('a','v'*513)),
                  checks(('a',False),('a',True)),checks(('reverse',True)),checks(('other',True)),
                  Equivalence(exceptions=(('a',(('b',False),)),)),
                  replace(checks(('a',True)),exceptions=[('reverse',(('a',False),))])):
            with self.assertRaises(ValueError):
                describe(x,self.r['rows'])
        with self.assertRaises(ValueError):
            describe(checks(('a',True)),self.r['rows']+[{'reverse':False}])

    def test_ground_truth_and_common_bias(self):
        for kind, expected in [('normal',0),('one',1),('shared',0),('missing',0)]:
            x = measure(2752,kind,'except',64)
            self.assertEqual(x['found'],expected)
            self.assertEqual(x['false_alarm'],0)
            self.assertEqual(x['held'],int(kind=='missing'))
        y = measure(2752,'shared','absolute',64)
        self.assertEqual(y['failed_points'],2)
        self.assertEqual(y['found'],1)
