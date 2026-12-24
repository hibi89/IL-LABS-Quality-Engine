from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.contracts import digest
from quality_engine.explore import Rejected
from quality_engine.local_demo import registered, quota_candidate
from quality_engine.receipt import verify_run
from quality_engine.recheck import index_inputs
from quality_engine.sovia import options, request_message


class Recheck(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'검증'
        self.spec,self.a = registered('quota-recheck',budget=112)
        self.c = self.a.candidate
        self.single = dict(a=True,b=False,c=False,d=False)

    def test_real_oracle_and_connected_copy_after_resume(self):
        executions = []
        def runner(path,row):
            executions.append(digest(row))
            return self.c.runner(path,row)
        a = replace(self.a,candidate=replace(self.c,runner=runner))
        paused = audit(self.spec,a,self.root,stop_after=59)
        export(self.root,paused)
        self.assertEqual(verify_run(self.root)['calls'],59)
        self.assertEqual(paused['next_job']['phase'],'recheck')
        self.assertEqual(len(executions),33)
        with self.assertRaises(ValueError):
            audit(self.spec,replace(a,candidate=replace(self.c,recheck=False)),self.root,resume=True)
        result = audit(self.spec,a,self.root,resume=True)
        final = export(self.root,result)
        self.assertEqual(result['status'],'HOLD')
        self.assertEqual(verify_run(self.root)['calls'],102)
        self.assertEqual(result['repair']['status'],'VERIFIED_CANDIDATE')
        extra = result['repair']['recheck']
        self.assertTrue(extra['stable'] and extra['integrity'] and extra['unchanged'])
        self.assertEqual(extra['status'],'VERIFIED_OBSERVATIONS')
        self.assertEqual(len(extra['cases']),16)
        self.assertEqual(extra['calls'],64)
        self.assertEqual(result['repair']['total_calls'],76)
        self.assertEqual(len(executions),76)
        self.assertIn('수정 전후 관측 재검사',(final/'report.html').read_text(encoding='utf8'))
        self.assertEqual(audit(self.spec,a,self.root,resume=True),result)
        self.assertEqual(len(executions),76)

    def test_weak_suite_and_single_new_regression(self):
        spec,a = registered('quota-regression',budget=112)
        result = audit(spec,a,self.root)
        proof = result['repair']
        self.assertEqual(proof['fixed_status'],'VERIFIED_CANDIDATE')
        self.assertTrue(proof['link']['verified'])
        self.assertEqual(proof['status'],'HOLD')
        self.assertEqual(result['reason'],'inconsistent_observations')
        extra = proof['recheck']
        bad = [case['input_id'] for case,row in zip(extra['cases'],extra['runs'][1],strict=True)
               if row['fault']=='regression']
        self.assertEqual(bad,[digest(self.single)])
        self.assertEqual(extra['runs'][1],extra['runs'][3])

    def test_already_rejected_does_not_run_more_checks(self):
        c = quota_candidate(8).candidate
        result = audit(self.spec,replace(self.a,candidate=c),self.root)
        self.assertEqual(result['repair']['status'],'HOLD')
        self.assertEqual(result['repair']['recheck'],dict(status='NOT_RUN',calls=0))
        self.assertEqual(result['costs']['calls'],38)

    def test_partial_oracle_or_rejected_observations_hold(self):
        def oracle(i,x,y):
            return None if x==self.single else self.a.oracle(i,x,y)
        def run(i,x):
            if x==self.single:
                raise Rejected()
            return self.a.run(i,x)
        for adapter,reason in [(replace(self.a,oracle=oracle),'HOLD'),(replace(self.a,run=run),'REJECTED')]:
            result = audit(self.spec,adapter,self.root/reason)
            proof = result['repair']
            self.assertEqual(proof['status'],'HOLD')
            self.assertEqual(proof['recheck']['excluded'],{reason:1})
            self.assertEqual(proof['recheck']['calls'],0)

    def test_copy_tampering_replays_without_promoting(self):
        def runner(path,row):
            result = self.c.runner(path,row)
            if row==self.single:
                path.write_bytes(b'changed copy')
            return result
        a = replace(self.a,candidate=replace(self.c,runner=runner))
        result = audit(self.spec,a,self.root)
        self.assertEqual(result['repair']['status'],'HOLD')
        self.assertFalse(result['repair']['recheck']['integrity'])
        self.assertTrue(result['repair']['recheck']['unchanged'])
        self.assertEqual(audit(self.spec,a,self.root,resume=True),result)

    def test_old_output_variation_and_nondeterminism(self):
        counter = []
        def runner(path,row):
            y = self.c.runner(path,row)
            if row==self.single and path.read_bytes()!=self.c.change:
                counter.append(1)
                if len(counter)==1:
                    return y|dict(unknown='new')
            return y
        a = replace(self.a,candidate=replace(self.c,runner=runner))
        proof = audit(self.spec,a,self.root)['repair']
        self.assertFalse(proof['recheck']['stable'])
        self.assertTrue(any(r['fault']=='original_differs' for r in proof['recheck']['runs'][0]))
        self.assertEqual(proof['status'],'HOLD')

    def test_guards_and_distinct_indices(self):
        frozen,_ = plan(self.spec,self.a)
        self.assertEqual(frozen['reserve'],80)
        with self.assertRaises(ValueError):
            plan(self.spec|dict(budget=99),self.a)
        with self.assertRaises(ValueError):
            plan(self.spec,replace(self.a,candidate=replace(self.c,recheck=1)))
        with self.assertRaises(ValueError):
            options(request_message(dict(adapter='quota-recheck',seed=812,policy='legacy7',budget=99)))
        inputs,excluded = index_inputs([{},{}],[('ok',{}),('ok',{})],
            [(1,0,0,{},'ok',{'x':1},[])],[dict(verdict='PASS',rules=[])],
            lambda *args: ('PASS',()))
        self.assertEqual(len(inputs),2)
        self.assertEqual(excluded,{'unstable':1})
