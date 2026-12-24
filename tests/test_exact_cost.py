from fractions import Fraction
from functools import lru_cache
from itertools import product
from unittest import TestCase

from quality_engine.exact_cost import exact_cost
from quality_engine.sampling import sample


@lru_cache(None)
def solve(remaining,horizon,need=None):
    """Enumerate every possible next block. No greedy assumption."""
    if need==0:
        return Fraction(1)
    if not remaining or not horizon:
        return Fraction(0)
    values = []
    for k,width in enumerate(remaining):
        without = remaining[:k]+remaining[k+1:]
        success = solve(without,horizon-1,None if need is None else need-1)+(need is None)
        failed = (solve(tuple(sorted(without+(width-1,))),horizon-1,need)
                  if width>1 else Fraction(0))
        values.append((success+(width-1)*failed)/width)
    return max(values)


class ExactConditions(TestCase):
    def test_all_actions(self):
        for n,d in product(range(1,5),range(1,6)):
            for q in range(n*d+1):
                result = exact_cost(n,d,q)
                self.assertEqual(result['recall'],solve((d,)*n,q)/n)
                self.assertEqual(result['chance'],solve((d,)*n,q,n))

    def test_full_joint_enumeration(self):
        for q in range(1,9):
            found = []
            for pair in product(range(4),repeat=2):
                hits = set()
                def observe(j,m):
                    if pair[j]==m:
                        hits.add(j)
                        return 'error:One',('error:One',),()
                    return 'ok',(),()
                result = sample(observe,2,2,q,seed=29,serial=True)
                self.assertEqual(len({(j,m) for j,m,*_ in result['trace']}),q)
                found.append(len(hits))
            self.assertEqual(Fraction(sum(found),32),exact_cost(2,4,q)['recall'])
            self.assertEqual(Fraction(found.count(2),16),exact_cost(2,4,q)['chance'])

    def test_limits(self):
        item = exact_cost(20,64,640)
        self.assertEqual((item['mean95'],item['chance95']),(663,750))
        self.assertLess(item['recall'],Fraction(95,100))
        for name,measure in [('mean95','recall'),('chance95','chance')]:
            q = item[name]
            self.assertLess(exact_cost(20,64,q-1)[measure],Fraction(95,100))
            self.assertGreaterEqual(exact_cost(20,64,q)[measure],Fraction(95,100))
        for args in [(1,1,2),(True,1,1),(0,1,0),(64,1024,1),(20,64,-1)]:
            with self.assertRaises(ValueError):
                exact_cost(*args)
        with self.assertRaises(ValueError):
            sample(lambda *_:self.fail(),2,2,4,hull=True,serial=True)
