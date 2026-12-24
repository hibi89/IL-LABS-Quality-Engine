from unittest import TestCase
from quality_engine.adaptive import adaptive, schedule
from quality_engine.selective import fingerprint, match, screen, selective, profile
from quality_engine.interactions import collect
from quality_engine.transfer import STRATEGIES


class SelectiveTests(TestCase):
    designs = [{'changes':dict.fromkeys('abcdef',True)} for _ in range(8)]
    sample = dict(shape=[1,0,0,0,0],history=dict(version=1,dimension=6,
                  stats={a:[100,100 if a=='holes' else 0] for a in STRATEGIES}))

    def test_matching(self):
        other = dict(self.sample,shape=[0,0,1,0,0])
        scores,idx,_ = match([[other],[self.sample]],self.designs,6)
        self.assertEqual((scores,idx),([0,1],1))
        self.assertIsNone(match([[other]],self.designs,6)[1])
        self.assertEqual(fingerprint([{'changes':{'hidden':'2020-01-01','n':'99'}}]),[0,.5,.5,0,0])

    def test_empty_is_cold(self):
        rows = [dict.fromkeys('abcdef',False) for _ in range(8)]
        def cb(i,row):
            return {'tag':row['a']}
        cold = adaptive(cb,rows)
        result = selective(cb,rows,[])
        self.assertFalse(result.pop('decision')['applied'])
        self.assertEqual(result,cold)
        data,_ = collect(cb,rows)
        src = profile(data,cold['trace'])
        self.assertNotIn('tag',repr(src))
        self.assertEqual(selective(cb,rows,[[src]])['calls'],cold['calls'])

    def test_budget_cache_and_invalid(self):
        def probe(i,m):
            self.assertNotIn((i,m),seen)
            seen.add((i,m))
            return 'ok',(),()
        for budget in (1,23,24,160,512):
            seen = set()
            r = screen(probe,self.designs,6,budget,0,[[self.sample]])
            self.assertEqual(len(seen),budget)
            self.assertEqual(len(r['trace']),budget)
            self.assertLessEqual(r['decision']['pilot_calls'],budget)
        with self.assertRaises(ValueError):
            screen(probe,self.designs,6,513,0,[[self.sample]])
        with self.assertRaises(ValueError):
            screen(probe,self.designs,6,30,0,[[dict(self.sample,shape=[0]*5)]])

    def test_direct_observations_decide_both_ways(self):
        def clean(i,m):
            return 'ok',(),()
        bias = match([[self.sample]],self.designs,6)[2][0]
        first = [{(i,m) for i,m,*_ in schedule(clean,2,6,16,0,bias=b)['trace']}
                 for b in ({},bias)]
        for winner in (0,1):
            point = min(first[winner]-first[1-winner])
            def probe(i,m):
                if (i,m)==point:
                    return 'error:Example',('error:Example',),()
                return clean(i,m)
            result = screen(probe,self.designs,6,120,0,[[self.sample]])
            self.assertEqual(result['decision']['applied'],bool(winner))
            self.assertEqual(result['decision']['pilot_calls'],len(first[0]|first[1]))
            self.assertTrue(result['hits'])
