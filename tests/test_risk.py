from math import comb
from unittest import TestCase

from quality_engine.calibration import fit
from quality_engine.risk import calibrate_gate,triage,upper_rank


def examples(tag,n,*,label=False,score=.9):
    return [dict(id=tag+str(i),score=score,label=label) for i in range(n)]


class RankGate(TestCase):
    def test_exact_small_ranks(self):
        for n in (*range(120),240,500):
            k = upper_rank(n)
            mass = sum(comb(n,i)*19**(n-i) for i in range(k))
            self.assertLessEqual(20*mass,20**n)
            self.assertGreater(20*(mass+comb(n,k)*19**(n-k)),20**n)
        self.assertEqual([upper_rank(i) for i in (58,59,100)],[0,1,2])
        self.assertEqual(upper_rank(19,conditional=False),1)
        self.assertTrue(4800<upper_rank(100000)<5000)
        with self.assertRaises(ValueError):
            upper_rank(True)

    def test_unlabeled_ties_and_overlap(self):
        model = fit(examples('learn',100,label=True))
        gate = calibrate_gate(model,examples('control',80))
        items = [dict(id='test'+str(i),score=.9 if i%2 else .95) for i in range(30)]
        result = triage(model,gate,items)
        self.assertTrue(all(x['decision'] for x in result['unrestricted']))
        self.assertEqual([x['decision'] for x in result['guarded']],[True,None]*15)
        for bad in ([items[0]]*2,[dict(id='control1',score=1)],examples('x',2),
                    [dict(id='learn3',score=.9)]):
            with self.assertRaises(ValueError):
                triage(model,gate,bad)
        with self.assertRaises(ValueError):
            calibrate_gate(model,examples('learn',20))
        with self.assertRaises(ValueError):
            triage(fit(examples('y',120)),gate,items)

    def test_no_support_or_shift(self):
        model = fit(examples('train',100,label=True))
        gate = calibrate_gate(model,examples('normal',20,score=None))
        items = [dict(id='test'+str(i),score=.9) for i in range(20)]
        out = triage(model,gate,items)
        self.assertEqual({x['reason'] for x in out['guarded']},{'few_negatives'})
        for item in items:
            item['score'] = .1
        self.assertEqual({x['reason'] for x in triage(model,gate,items)['guarded']},
                         {'distribution_shift'})
