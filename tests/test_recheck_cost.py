from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.recheck import FixedEvidence
from quality_engine.repair import validate_suite


class FixedCosts(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec,self.a = registered('quota-recheck',budget=112)
        self.c = replace(self.a.candidate,reuse_fixed=True,stop_on_regression=True)

    def go(self,c,name='new',**kw):
        return audit(self.spec,replace(self.a,candidate=c),self.root/name,**kw)

    def test_resume_rebuilds_four_bound_observations(self):
        events = []
        def runner(path,row):
            events.append(row)
            return self.c.runner(path,row)
        c = replace(self.c,runner=runner)
        for i,n in enumerate((30,9,14)):
            paused = self.go(c,stop_after=n,resume=i>0)
            self.assertEqual(paused['status'],'PAUSED')
            export(self.root/'new',paused)
            self.assertEqual(verify_run(self.root/'new')['calls'],(30,39,53)[i])
        for changed in (replace(c,reuse_fixed=False),replace(c,stop_on_regression=False)):
            with self.assertRaises(ValueError):
                self.go(changed,resume=True)
        out = self.go(c,resume=True)
        record = out['repair']['recheck']
        self.assertEqual((out['costs']['calls'],len(events)),(90,64))
        self.assertEqual((record['calls'],record['reused'],record['incomplete']),(52,12,0))
        self.assertEqual(sorted(x['call'] for x in record['links']),list(range(27,39)))
        self.assertEqual(out['repair']['status'],'VERIFIED_CANDIDATE')
        self.assertTrue(record['stable'] and record['integrity'] and record['unchanged'])
        export(self.root/'new',out)
        self.assertEqual(verify_run(self.root/'new')['calls'],90)
        self.assertEqual(out,self.go(c,resume=True))
        self.assertEqual(len(events),64)

    def test_early_stop_requires_repeat_and_marks_unexamined(self):
        req,a = registered('quota-regression',budget=112)
        target = replace(a,candidate=replace(a.candidate,reuse_fixed=True,stop_on_regression=True))
        folder = self.root/'regression'
        checkpoint = audit(req,target,folder,stop_after=73)
        self.assertEqual(checkpoint['status'],'PAUSED')
        self.assertEqual(checkpoint['next_job']['phase'],'recheck')
        r = audit(req,target,folder,resume=True)
        self.assertEqual((r['costs']['calls'],r['repair']['status']),(74,'HOLD'))
        extra = r['repair']['recheck']
        self.assertEqual(extra['stop'],'confirmed_regression')
        self.assertEqual((extra['incomplete'],extra['unreviewed']),(5,20))
        self.assertEqual(extra['runs'][1][-1]['fault'],'regression')
        self.assertEqual(extra['runs'][:2],extra['runs'][2:])
        self.assertFalse(extra['stable'])
        section = export(folder,r)
        self.assertIn('마치지 않은 입력 5건',(section/'report.html').read_text(encoding='utf8'))
        self.assertEqual(verify_run(folder)['calls'],74)
        self.assertEqual(r,audit(req,target,folder,resume=True))

    def test_duplicate_suite_input_falls_back_to_fresh_samples(self):
        cases = self.c.cases + [dict(self.c.cases[1],id='another')]
        c = replace(self.c,cases=cases,suite_id=validate_suite(cases))
        result = self.go(c)
        extra = result['repair']['recheck']
        self.assertEqual((extra['reused'],extra['calls']),(8,56))
        self.assertEqual(result['repair']['status'],'VERIFIED_CANDIDATE')
        self.assertFalse({'empty','another'} & {x['case'] for x in extra['links']})

    def test_incomplete_capture_cannot_omit_work(self):
        with patch.object(FixedEvidence,'record',lambda *args:None):
            r = self.go(self.c)
        self.assertEqual(r['repair']['recheck']['reused'],0)
        self.assertEqual(r['costs']['calls'],102)

    def test_corrupt_binding_is_rejected(self):
        actual = FixedEvidence.record
        def record(obj, key, source, call, value):
            return actual(obj,key,source,call+1,value)
        with patch.object(FixedEvidence,'record',record),self.assertRaisesRegex(ValueError,'fixed output'):
            self.go(self.c)

    def test_cached_output_is_judged_again(self):
        # The fixed suite alone accepts this output. Its independent business
        # oracle is deliberately stricter for the changed copy at the empty row.
        cases = [dict(x) for x in self.c.cases]
        cases[1]['role'] = 'trigger'
        cases[1]['expect'] = {'allowed':False}
        cases.append(dict(id='additional',role='regression',
                          input=dict(a=False,b=True,c=False,d=False),expect={'allowed':True}))
        def runner(path,row):
            if path.read_bytes()==self.c.change and not any(row.values()):
                return {'allowed':False}
            return self.c.runner(path,row)
        c = replace(self.c,runner=runner,cases=cases,suite_id=validate_suite(cases))
        proof = self.go(c)['repair']
        self.assertEqual(proof['fixed_status'],'VERIFIED_CANDIDATE')
        self.assertEqual(proof['status'],'HOLD')
        extra = proof['recheck']
        self.assertEqual(extra['stop'],'confirmed_regression')
        self.assertEqual(extra['runs'][1][0]['fault'],'regression')
        self.assertEqual(extra['calls'],0)
        self.assertEqual(extra['reused'],4)
        self.assertEqual(extra['incomplete'],15)

    def test_unstable_failure_does_not_shortcut(self):
        changed = []
        def runner(path,row):
            y = self.c.runner(path,row)
            if path.read_bytes()==self.c.change and row==dict(a=True,b=False,c=False,d=False):
                changed.append(1)
                if len(changed)==1:
                    y['allowed'] = not y['allowed']
            return y
        proof = self.go(replace(self.c,runner=runner))['repair']
        extra = proof['recheck']
        self.assertEqual(proof['status'],'HOLD')
        self.assertFalse(extra['stable'])
        self.assertIsNone(extra['stop'])
        self.assertEqual(extra['incomplete'],0)

    def test_changed_sibling_is_a_recorded_failure(self):
        def runner(path,row):
            y = self.c.runner(path,row)
            if row==dict(a=True,b=False,c=False,d=False) and path.parent.name=='0':
                (path.parent.parent/'1'/path.name).write_bytes(b'changed')
            return y
        c = replace(self.c,runner=runner)
        out = self.go(c)
        self.assertFalse(out['repair']['recheck']['integrity'])
        self.assertEqual(out['repair']['status'],'HOLD')
        self.assertEqual(self.go(c,resume=True),out)

    def test_all_options_reserve_full_cost(self):
        for c in (self.c,replace(self.c,stop_on_regression=False),replace(self.c,reuse_fixed=False)):
            spec,_ = plan(self.spec,replace(self.a,candidate=c))
            self.assertEqual(spec['reserve'],80)
        for bad in (replace(self.c,stop_on_regression=1),replace(self.c,reuse_fixed=1),
                    replace(self.c,recheck=False)):
            with self.assertRaises(ValueError):
                plan(self.spec,replace(self.a,candidate=bad))

    def test_registered_local_examples(self):
        from quality_engine.sovia import options, request_message
        from quality_engine.contracts import read
        for name,total,minimum in [('pair-except',75,92),('quota-overlap',90,100),('quota-stop',74,100)]:
            msg = read(Path(__file__).resolve().parents[1]/'examples'/(name+'.json'))
            settings = options(msg)
            self.assertEqual(msg['payload']['adapter'],name)
            req,a = registered(name,**settings)
            out = audit(req,a,self.root/name)
            self.assertEqual(out['costs']['calls'],total)
            if name=='pair-except':
                self.assertEqual((out['pairs']['exempt'],out['pairs']['declared']),(1,'FAIL'))
            else:
                self.assertEqual(out['repair']['status'],'HOLD' if name=='quota-stop' else 'VERIFIED_CANDIDATE')
            with self.assertRaises(ValueError):
                options(request_message(msg['payload']|dict(budget=minimum-1)))
