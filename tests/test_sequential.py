from unittest import TestCase

from quality_engine.adaptive import schedule
from quality_engine.explore import Rejected
from quality_engine.sequential import decide, sequential, sequential_screen, RULES
from quality_engine.transfer import STRATEGIES


class Pilot(TestCase):
    designs = [dict(changes=dict.fromkeys('abcdef', True)) for _ in range(20)]
    source = dict(shape=[1,0,0,0,0], history=dict(dimension=6, version=1,
                  stats={s:[100,100 if s=='holes' else 0] for s in STRATEGIES}))

    @staticmethod
    def empty(j, m):
        return 'ok', (), ()

    def test_rules(self):
        for rule in RULES:
            self.assertTrue(decide(12,0,0,300,12,rule)['applied'])
            self.assertFalse(decide(0,12,0,300,12,rule)['applied'])
            self.assertFalse(decide(1,1,1,300,12,rule)['applied'])
        self.assertTrue(decide(0,0,6,20,12)['stop'])
        self.assertFalse(decide(0,0,0,300,12)['stop'])
        for bad in (-1,True,501):
            with self.assertRaises(ValueError):
                decide(bad,0,0,30,12)

    def test_legacy_fallback(self):
        for data in ([], [[dict(self.source,shape=[0,1,0,0,0])]]):
            out = sequential_screen(self.empty,self.designs,6,280,0,data)
            self.assertFalse(out.pop('decision')['applied'])
            self.assertEqual(out,schedule(self.empty,20,6,280))
        with self.assertRaises(ValueError):
            sequential_screen(lambda *_:self.fail(),self.designs,6,1281,0,[])

    def test_no_duplicates_or_hidden_calls(self):
        def observe(j,m):
            self.assertNotIn((j,m), seen)
            seen.append((j,m))
            return self.empty(j,m)
        for limit in (1,160,230,460,1280):
            seen = []
            out = sequential_screen(observe,self.designs,6,limit,31,[[self.source]])
            self.assertEqual(seen,[t[:2] for t in out['trace']])
            self.assertEqual(len(seen),limit)
            pilot = out['decision']
            self.assertLessEqual(pilot['pilot_calls'],limit//4)
            if limit <= 160:
                self.assertEqual(pilot['pilot_calls'],0)
            else:
                self.assertTrue(pilot['pilot_calls'])
            self.assertEqual(out,sequential_screen(self.empty,self.designs,6,limit,31,[[self.source]]))

    def test_unstable_and_rejected(self):
        def unstable(j,m):
            return ('unstable', ('unstable',), ()) if not m else ('rejected',(),())
        out = sequential_screen(unstable,self.designs,6,300,0,[[self.source]])
        self.assertEqual(out['decision']['reason'],'unstable')
        self.assertFalse(out['decision']['applied'])
        rows = [dict.fromkeys('abcdef',False) for _ in range(20)]
        def callback(i,x):
            if any(x.values()):
                raise Rejected
            return {'v':0}
        data = sequential(callback,rows,[[self.source]],20,budget=340)
        self.assertFalse(data['hits'])
        self.assertEqual(data['calls'],340)

    def test_unseen_and_early_stop(self):
        cold = sequential_screen(self.empty,self.designs,6,460,7,[[self.source]])
        points = {t[:2] for t in cold['trace']}
        self.assertEqual(cold,sequential_screen(
            lambda i,m:self.empty(i,m) if (i,m) in points else self.fail(),
            self.designs,6,460,7,[[self.source]]))
        other = sequential_screen(self.empty,self.designs,6,460,7,[[self.source]],early=False)
        self.assertLessEqual(cold['decision']['pilot_calls'],other['decision']['pilot_calls'])
