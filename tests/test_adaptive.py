import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from quality_engine.adaptive import adaptive,schedule
from quality_engine.__main__ import main
from quality_engine.explore import Rejected


class Feedback(TestCase):
    rows=[dict.fromkeys('abcdef',False) for _ in range(4)]

    @staticmethod
    def empty(i,m):
        return 'ok',(),()

    def test_budget_no_duplicate_and_no_lookahead(self):
        calls=[]
        def observe(i,m):
            self.assertNotIn((i,m),calls)
            calls.append((i,m))
            return self.empty(i,m)
        s=schedule(observe,3,5,45,seed=12)
        self.assertEqual(len(calls),45)
        self.assertEqual(sum(s['allocation'].values()),45)
        self.assertEqual(sum(s['per_block']),45)
        self.assertEqual(s['trace'],schedule(self.empty,3,5,60,12)['trace'][:45])
        self.assertGreater(len(s['allocation']),1)

    def test_feedback_changes_budget(self):
        a=schedule(self.empty,4,6,92)
        b=schedule(lambda i,m:('ok',(),(m,) if i==1 else ()),4,6,92)
        self.assertGreater(b['per_block'][1],a['per_block'][1])
        self.assertNotEqual(a['allocation'],b['allocation'])

    def test_exhaustive(self):
        def run(i,r):
            if r['a'] and r['c'] and r['d']:
                raise ValueError('private text')
            return dict(z='alert' if r['a'] and r['b'] else 'idle')
        report=adaptive(run,self.rows[:1],budget=65)
        self.assertEqual(report['calls'],65)
        hit,=report['hits']
        self.assertTrue(hit['complete'])
        self.assertEqual(hit['mask'].bit_count(),3)
        self.assertNotIn('private text',str(report))
        self.assertEqual(len(report['designs'][0]['interactions']),1)

    def test_abstain_with_rejected_subset(self):
        def observe(i,m):
            if m==3:
                return 'error:x',('error:x',),()
            return ('rejected' if m==1 else 'ok'),(),()
        hit,=schedule(observe,1,2,4)['hits']
        self.assertFalse(hit['complete'])

    def test_limits_before_execution(self):
        def forbidden(*args):
            self.fail('called before validation')
        for b in [1,4,261,False]:
            with self.assertRaises(ValueError):
                adaptive(forbidden,self.rows,budget=b)
        for bad in [0,-1,65]:
            with self.assertRaises(ValueError):
                schedule(self.empty,1,6,bad)
        with self.assertRaises(ValueError):
            adaptive(lambda *a:(_ for _ in ()).throw(Rejected()),self.rows)

    def test_cli(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'out'
            self.assertEqual(main(['adaptive-demo','--out',str(p)]),0)
            data=json.loads((p/'adaptive.json').read_bytes())
            self.assertEqual(data['calls'],72)
            self.assertEqual(data['scope'],'local_advisory')

    def test_backfill_and_exact_budget(self):
        base=schedule(self.empty,2,6)
        extended=schedule(self.empty,2,6,64)
        self.assertEqual(base['trace'],extended['trace'][:46])
        self.assertGreater(extended['allocation']['control'],0)
        calls=[]
        def f(i,x):
            calls.append(i)
            return dict(s=str(i))
        answer=adaptive(f,self.rows,budget=40)
        self.assertEqual(len(calls),answer['calls'])
        self.assertEqual(answer['calls'],40)

    def test_feedback_vs_unseen(self):
        def on(m):
            def trial(i,j):
                if j==m:
                    return 'error:Example',('error:Example',),()
                return self.empty(i,j)
            return trial
        short=schedule(self.empty,1,6,12)
        unseen=next(m for m in range(64) if m not in {t[1] for t in short['trace']})
        self.assertEqual(short,schedule(on(unseen),1,6,12))
