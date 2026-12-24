from unittest import TestCase
from quality_engine.causes import contrast,reduce_case
from quality_engine.dependencies import analyze

SCOPE = dict(revision='r1',state='empty',clock=0,oracle='same')


class Interventions(TestCase):
    def test_confounder(self):
        pairs = [(dict(group=g,flag=0),dict(group=g,flag=1)) for g in (0,1)]
        self.assertEqual(contrast(lambda r:bool(r['group']),pairs,budget=4)['mean'],0)
        self.assertEqual(contrast(lambda r:bool(r['flag']),pairs,budget=4)['mean'],1)
        with self.assertRaises(ValueError):
            contrast(lambda _:self.fail(),pairs,budget=3)

    def test_object(self):
        g = analyze({'m':'def f(): return 1'},[dict(function='m.f',reads=['input:b'],writes=[])])
        result = reduce_case(lambda x:bool(x['b'] and x['d']),dict.fromkeys('abcd',0),
                             dict.fromkeys('abcd',1),budget=16,scope=SCOPE,graph=g)
        self.assertEqual(result['changes'],['b','d'])
        self.assertEqual(result['minimality'],'smallest_within_changes')
        self.assertIn('m.f',result['impact']['affected'])
        self.assertEqual(result['trials'][-1]['phase'],'replay')

    def test_event_order(self):
        for n in (2,24):
            seq = ['x']*n+['open','close']+['x']*n
            result = reduce_case(lambda s:'open' in s and 'close' in s and s.index('open')<s.index('close'),
                                 [],seq,budget=100,scope=SCOPE)
            self.assertEqual(result['case'],['open','close'])
            self.assertEqual(result['minimality'],'one_deletion' if n==24 else 'smallest_within_changes')

    def test_unknown_and_budget(self):
        for limit in (3,4,8,32):
            result = reduce_case(lambda s:None if s==[1] else len(s)>=2,
                                 [],[1,2,3],budget=limit,scope=SCOPE)
            self.assertLessEqual(result['calls'],limit)
            self.assertEqual(result['minimality'],'unknown')
        it = iter([False,True,False])
        out = reduce_case(lambda _:next(it),[],[1],budget=3,scope=SCOPE)
        self.assertEqual(out['reason'],'unstable')
        self.assertEqual(out['minimality'],'unknown')
        out = reduce_case(lambda _:True,[],[1],budget=5,scope=SCOPE)
        self.assertEqual(out['reason'],'failed_control')
