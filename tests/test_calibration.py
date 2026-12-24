from unittest import TestCase
from quality_engine.calibration import evaluate, fit, predict, metrics


class Reliability(TestCase):
    def records(self,prefix):
        return [dict(id=prefix+str(i),score=.9 if i%2 else .1,label=bool(i%2)) for i in range(80)]

    def test_independent(self):
        model = fit(self.records('a'))
        info = evaluate(model,self.records('b'))
        self.assertEqual(info['metrics']['recall'],1)
        self.assertEqual(info['metrics']['fpr'],0)
        self.assertAlmostEqual(info['metrics']['ece'],1/42)
        with self.assertRaises(ValueError):
            evaluate(model,self.records('a'))

    def test_hold(self):
        model = fit(self.records('a'))
        rows = self.records('b')[::2]
        self.assertEqual(evaluate(model,rows)['metrics']['hold'],1)
        self.assertIsNone(evaluate(model,rows)['metrics']['precision'])
        self.assertEqual(predict(model,.4)['reason'],'low_support')
        self.assertEqual(predict(model,None)['reason'],'inference_unavailable')
        with self.assertRaises(ValueError):
            predict(model,float('nan'))

    def test_metrics(self):
        r = metrics([True,False,True,False,True],
                    [dict(decision=v,probability=None) for v in (True,False,False,True,None)])
        self.assertEqual((r['precision'],r['recall'],r['fpr'],r['fnr']),(.5,)*4)
        self.assertEqual(r['hold'],.2)
        self.assertEqual(r['overall_recall'],1/3)
        self.assertIsNone(metrics([],[])['ece'])
