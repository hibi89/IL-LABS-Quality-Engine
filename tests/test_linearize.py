from itertools import permutations
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.overlap import INITIAL, MODES, run, step, summary
from quality_engine.linearize import check


def action(name,a,b,value,ok=True):
    return dict(id=name,start=a,end=b,op=dict(take=value,version=1),response=dict(applied=ok))


class SerialSpecification(TestCase):
    def setUp(self):
        self.a = action('a',1,5,2,False)
        self.b = action('b',2,9,5)
        self.new = dict(stock=12,version=2)

    def verdict(self,events,**kw):
        return check(INITIAL,events,self.new,step,**kw)

    def test_overlapping_order_found_even_if_listed_last(self):
        report = self.verdict([self.a,self.b])
        self.assertEqual(report['status'],'PASS')
        self.assertEqual(report['witness'],['b','a'])
        self.assertEqual(report['overlaps'],1)
        self.assertEqual(report,self.verdict([self.b,self.a]))
        self.assertEqual(report['checked'],3)
        self.assertEqual(report['endpoints'],1)

    def test_nonoverlap_prevents_wrong_order(self):
        for start in (5,6):
            r = self.verdict([self.a,dict(self.b,start=start)])
            self.assertEqual(r['status'],'FAIL')
            self.assertEqual(r['reason'],'incompatible_responses')
            self.assertEqual(r['precedence'],1)
            self.assertEqual(r['witness'],[])

    def test_state_prevents_false_confirmation(self):
        r = check(INITIAL,[self.a,self.b],dict(stock=15,version=2),step)
        self.assertEqual(r['status'],'FAIL')
        self.assertEqual(r['reason'],'incompatible_state')

    def test_equal_python_values_with_different_types(self):
        a = dict(self.a,response=dict(applied=0))
        self.assertEqual(self.verdict([a,self.b])['status'],'FAIL')
        final = dict(self.new,version=2.)
        self.assertEqual(check(INITIAL,[self.a,self.b],final,step)['status'],'FAIL')

    def test_no_unobserved_retry_or_inferred_state(self):
        def forbidden(*args):
            raise AssertionError('no attempts')
        for a,events,z,spec in ((None,[self.a],self.new,forbidden),
                                (INITIAL,[self.a],None,forbidden),
                                (INITIAL,[dict(self.a,response=None)],self.new,forbidden),
                                (INITIAL,[self.b],self.new,None)):
            r = check(a,events,z,spec)
            self.assertEqual(r['status'],'HOLD')
            self.assertEqual(r['checked'],0)
            self.assertFalse(r['witness'])

    def test_insufficient_work(self):
        r = self.verdict([self.a,self.b],limit=2)
        self.assertEqual(r['status'],'HOLD')
        self.assertEqual(r['reason'],'work_limit')
        self.assertEqual(r['checked'],2)
        self.assertEqual(self.verdict([self.a,self.b],limit=3)['status'],'PASS')
        many = [action('i'+str(i),0,2,i) for i in range(8)]
        result = check(INITIAL,many,self.new,lambda s,o:(s,dict(applied=True)),limit=31)
        self.assertEqual((result['status'],result['checked']),('HOLD',31))

    def test_undefined_model_and_projection(self):
        for f in (lambda *_: None, lambda *_: (1,2),lambda *_: 1/0,lambda *_: ()):
            r = check(INITIAL,[self.a,self.b],self.new,f)
            self.assertEqual(r['status'],'HOLD')
        self.assertEqual(self.verdict([self.a,self.b],project=lambda s: None)['status'],'HOLD')
        revised = check(INITIAL,[self.a,self.b],dict(x=12),step,project=lambda s:dict(x=s['stock']))
        self.assertEqual(revised['status'],'PASS')

    def test_model_cannot_change_evidence_or_sibling_branch(self):
        def edit(s,op):
            r = step(s,op)
            op['take']=100
            if r[0] is not s:
                s['stock']=100
            return r
        initial = INITIAL.copy()
        result = check(initial,[self.a,self.b],self.new,edit)
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(initial,INITIAL)
        self.assertEqual(self.a['op']['take'],2)

    def test_invalid_history_is_not_a_result(self):
        for events in ([],[self.a,self.a],[self.a]*9,[dict(self.a,start=True)],
                       [dict(self.a,start=-1)],[dict(self.b,end=1)],[dict(self.a,end=1)],
                       [dict(self.a,extra=1)],[dict(self.a,op={})],[dict(self.a,response={1:'y'})],
                       [dict(self.a,id='!')],[dict(self.a,end=1<<63)]):
            with self.assertRaises(ValueError):
                self.verdict(events)
        for limit in (True,0,50001):
            with self.assertRaises(ValueError):
                self.verdict([self.a],limit=limit)

    def test_tiny_brute_force_comparison(self):
        rng=Random(502)
        for _ in range(90):
            group=[]
            size=rng.randint(1,5)
            for i in range(size):
                a=rng.randrange(9)
                group.append(action(str(i),a,a+rng.randint(1,6),i+1,False))
            group[rng.randrange(size)]['response']['applied']=True
            target=dict(stock=17-rng.randint(1,size),version=2)
            allowed=[]
            for seq in permutations(group):
                if any(x['start']>=y['end'] for i,x in enumerate(seq) for y in seq[i+1:]):
                    continue
                state=INITIAL
                for item in seq:
                    state,response=step(state,item['op'])
                    if response!=item['response']:
                        break
                else:
                    if state==target:
                        allowed.append([r['id'] for r in seq])
            result=check(INITIAL,group,target,step)
            self.assertEqual(result['status'],'PASS' if allowed else 'FAIL')
            if allowed:
                self.assertIn(result['witness'],allowed)

    def test_actual_contention_and_reopened_database(self):
        traces,rows={},[]
        with TemporaryDirectory() as folder:
            for mode in MODES:
                row,trace = run(Path(folder),0,mode)
                traces[mode] = {'0':trace}
                rows.append(row)
                self.assertEqual(row['overlap'],1)
                self.assertEqual(row['together'],'PASS' if mode=='normal' else 'FAIL')
                self.assertEqual(row['readback'],'PASS')
                self.assertEqual(row['reply'],'FAIL' if mode=='blind' else 'PASS')
            self.assertFalse(list(Path(folder).iterdir()))
        self.assertEqual(len(list(summary(rows,traces,[0]))),4)
        traces['normal']['0']['final']['stock']=17
        with self.assertRaises(ValueError):
            list(summary(rows,traces,[0]))
