from fractions import Fraction
from random import Random
from unittest import TestCase

from examples.exact_study import evaluate,history,pilot,summary
from quality_engine.drift import Panel
from quality_engine.recurrence import _brier,choose,prepare


class ExactBrierTests(TestCase):
    def setUp(self):
        p = list(map(history,range(4)))
        self.bank = prepare([(p[0],p[1]),(p[2],p[3])],bins=2)

    def test_legacy_perturbation_and_exact_order_all_three_cases(self):
        for k in (47,48,49):
            for seed in (18,19,67):
                data = pilot(seed,k)
                for rule in ('checked','loss'):
                    config = choose(self.bank,data,as_of=5,max_age=6,rule=rule)
                    selected = config[-1]
                    self.assertEqual(selected.selected,int(k<=48))
                    self.assertEqual(selected.losses[0]==selected.losses[1],k==48)
                    self.assertEqual(selected.describe()['loss_order'],'exact-bin-brier-v1')
                    self.assertEqual(selected.reason,'contradictory_probe' if rule=='checked' else None)
                    data.rows.reverse()

    def test_differences_smaller_than_reporting_precision(self):
        observed = [[999,500],[1,0]]
        a = _brier([[100,50],[99000,0]],observed)
        b = _brier([[100,50],[98999,0]],observed)
        self.assertLess(a,b)
        self.assertEqual(float(a),float(b))
        self.assertEqual(b-a,(Fraction(1,99001)**2-Fraction(1,99002)**2)/1000)
        self.assertIsNone(_brier([[99,49]],[[0,0]]))

    def test_different_histories_and_missing_data_against_rowwise_truth(self):
        rng = Random(503)
        for bins in (2,3,12,50):
            for _ in range(12):
                counts,observed,values = [],[],[]
                for i in range(bins):
                    n = rng.randrange(1000)
                    k = rng.randrange(n+1)
                    counts.append([n,k])
                    answers = [rng.randrange(2) for _ in range(rng.randrange(13))]
                    observed.append([len(answers),sum(answers)])
                    values.extend((Fraction(k+1,n+2)-y)**2 for y in answers)
                self.assertEqual(_brier(counts,observed),sum(values)/len(values) if values else None)
        probe = pilot(33,48)
        probe.rows.append(dict(id='missing',score=None,label=True))
        same = choose(self.bank,probe,as_of=5,max_age=6)[-1]
        self.assertEqual((same.common,same.labeled,same.selected),(240,241,1))
        empty = Panel(4,[probe.rows[-1]])
        none = choose(self.bank,empty,as_of=5,max_age=6)[-1]
        self.assertEqual((none.losses,none.reason),((None,None),'insufficient_probe'))

    def test_three_period_tie_skips_expired_history(self):
        new = [Panel(i+2,[dict(r,id='later'+r['id']) for r in history(i).rows]) for i in (2,3)]
        bank = self.bank+prepare([new],bins=2)
        probe = Panel(6,pilot(878,48).rows)
        e = choose(bank,probe,as_of=7,max_age=5)[-1]
        self.assertIsNone(e.losses[0])
        self.assertEqual((e.selected,e.periods[e.selected][:2]),(2,(4,5)))

    def test_changed_future_or_size_invalidates_summary(self):
        rows = evaluate(14,self.bank,0,0)
        self.assertEqual(len(list(summary(rows,[14]))),36)
        for key,value in (('labels',2680),('sample','invalid'),('prediction','changed'),
                          ('tp',120),('held_negative',100),('overall_fpr',1)):
            altered = [dict(rows[0],**{key:value}),*rows[1:]]
            with self.assertRaises(ValueError):
                list(summary(altered,[14]))
