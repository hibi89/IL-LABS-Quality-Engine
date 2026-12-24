from unittest import TestCase
from quality_engine.relations import infer,probe


class Relations(TestCase):
    def test_families(self):
        a = list(range(-8,9))
        b = list(range(-22,-8))+list(range(9,23))
        for f,k in [(lambda x:x*3,'ratio'),(lambda x:30-x,'conservation'),
                    (abs,'symmetry'),(lambda x:x%4,'period'),(lambda x:x+3,'translation'),
                    (lambda x:x*x*x,'monotone'),(lambda x:9,'constant')]:
            data = probe(f,a+b,split=len(a))
            self.assertIn(k,{r['kind'] for r in data['rules'] if r['status']=='SUPPORTED'})
        z = probe(lambda x:2*x,a+b,split=len(a),reverse=lambda x:x//2)
        self.assertEqual(z['calls'],2*len(a+b))
        self.assertTrue({'roundtrip','scale'} <= {r['kind'] for r in z['rules'] if r['status']=='SUPPORTED'})

    def test_condition(self):
        def rows(d):
            return [dict(id=f'{d}-{j}-{i}',group=str(j),x=i,y=j*i)
                    for j in (1,2) for i in range(d,d+6)]
        out = infer(rows(1),rows(7))
        self.assertEqual([r['condition'] for r in out['rules'] if r['kind']=='ratio'],['1','2'])
        with self.assertRaises(ValueError):
            infer(rows(1),rows(1))

    def test_exception_and_contamination(self):
        rows = probe(lambda x:x*2 if x<6 else 3*x,list(range(10)),split=6)
        rule, = [r for r in rows['rules'] if r['kind']=='ratio']
        self.assertEqual((rule['status'],rule['contradictions']),('REFUTED',4))
        sparse = probe(lambda x:x,list(range(6)),split=4)
        self.assertEqual({r['status'] for r in sparse['rules']},{'HOLD'})
        failure = probe(lambda x:1/x,list(range(5)),split=3)
        self.assertEqual(failure['errors'],[(0,'ZeroDivisionError')])
        with self.assertRaises(ValueError):
            probe(lambda x:self.fail(),[1,2,3],split=1,budget=2)
