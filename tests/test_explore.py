from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from quality_engine.__main__ import main
from quality_engine.explore import explore, plan, Rejected


class DiscoveryTrials(TestCase):
    def test_plan(self):
        rows=[dict(a='2024-02-28',b='12.50',c='한글',d=True)]
        work=plan(rows)
        self.assertEqual(work,plan(rows))
        self.assertEqual({x['field'] for x in work[:4]},set(rows[0]))
        self.assertIn('2024-02-29',[x['value'] for x in work])
        self.assertIn('12.51',[x['value'] for x in work])
        self.assertEqual(len(work),len({(x['field'],str(x['value'])) for x in work}))
        self.assertEqual(plan(rows,2),work[:2])

    def test_feedback(self):
        def run(i,r):
            return dict(category='high' if r['n']>=37 else 'low', fixed=1)
        report=explore(run,[{'n':10}],30)
        self.assertTrue(any(t['family']=='adaptive' for t in report['trials']))
        self.assertIn((36,37),[(t['from_value'],t['to_value']) for t in report['boundaries']])
        self.assertEqual(report['calls'],1+4*len(report['trials']))
        self.assertNotIn('fixed',report['edges']['n'])

    def test_failure_and_rejection(self):
        def run(i,r):
            if r['v']==0:
                raise Rejected
            if r['v']<0:
                raise ArithmeticError('no raw error in report')
            return {'out':r['v']}
        r=explore(run,[dict(v=2)])
        self.assertIn('error:ArithmeticError',[x['status'] for x in r['trials']])
        self.assertNotIn('no raw error',str(r))
        self.assertTrue(any(x['status']=='rejected' and not x['alerts'] for x in r['trials']))

    def test_noise_and_isolation(self):
        rows=[dict(n=2)]
        calls=[]
        def run(i,r):
            calls.append(r.pop('n'))
            return dict(noise=len(calls))
        r=explore(run,rows,1)
        self.assertEqual(rows,[dict(n=2)])
        self.assertEqual(calls,[2,2,3,3,2])
        self.assertEqual(r['trials'][0]['status'],'unstable')
        self.assertFalse(r['edges'])

    def test_injected_arithmetic_fault(self):
        rows=[dict(n=i) for i in range(2,12)]
        def run(i,x):
            n=x['n']
            return dict(net=n,tax=n*n,total=n+n*n+(n==0))
        r=explore(run,rows,50)
        flagged=[t for t in r['trials'] if t['alerts']]
        self.assertTrue(flagged)
        self.assertTrue(all(t['value']==0 for t in flagged))

    def test_unicode(self):
        def run(i,x):
            return dict(copied=x['q'],sentinel=x['q']=='한글')
        r=explore(run,[dict(q='한글')])
        t=next(t for t in r['trials'] if t['family']=='unicode')
        self.assertIn('representation_difference',t['alerts'])
        self.assertEqual(t['normalized'],['copied'])

    def test_invalid(self):
        for rows in [[],[dict(x={})],[dict(x=1),dict(y=2)]]:
            with self.assertRaises(ValueError):
                plan(rows)
        with self.assertRaises(ValueError):
            plan([dict(v=1)],100000)

    def test_cli(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            (p/'input').write_text('[{"v":1}]')
            self.assertEqual(main(['experiment-plan',str(p/'input'),'--budget','2','--out',str(p/'o')]),0)
            self.assertEqual(len(json.loads((p/'o/proposals.json').read_bytes())),2)
