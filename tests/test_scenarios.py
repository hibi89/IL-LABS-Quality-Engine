from copy import deepcopy
from unittest import TestCase
from quality_engine.scenarios import scenarios, replay, exercise
from quality_engine.explore import Rejected


class Store:
    stale = False
    def __init__(self,state):
        self.state = state
    def snapshot(self):
        return self.state
    def restore(self,state):
        self.state = state
    def apply(self,event,clock):
        kind,key = event
        s = self.state
        if kind=='begin':
            s['pending'][key] = s['n']
        elif kind=='commit':
            old = s['pending'].pop(key)
            s['n'] = 1 + (old if self.stale else s['n'])
        elif kind=='fail':
            s['pending'][key] = 0
            raise OSError('sensitive')
        elif kind=='recover':
            s['pending'].clear()
        elif kind=='cancel':
            if key in s['done']:
                s['done'].remove(key)
                s['n'] -= 1
        elif clock.now < 10:
            raise Rejected()
        elif key not in s['done']:
            s['done'].append(key)
            s['n'] += 1
        return s['n']


class Broken(Store):
    stale = True


def reference(initial,trace):
    last = trace[-1]['state']
    if trace[0]['event'][0]=='begin':
        return last['n']==2 and not last['pending']
    if trace[0]['at']<10:
        return trace[0]['status']=='rejected' and last==initial
    if trace[0]['event'][0]=='fail' and trace[0]['status']!='error:OSError':
        return False
    expected = set()
    for step in trace:
        op,key = step['event']
        if op=='add':
            expected.add(key)
        if op=='cancel':
            expected.discard(key)
    return last['n']==len(expected) and not last['pending']


class Sequences(TestCase):
    initial = dict(done=[],pending={},n=0)
    plans = scenarios(['add','a'],['add','b'],boundary=10,retry=['add','a'],
                      cancel=['cancel','a'],fail=['fail','a'],recover=['recover','a'],
                      concurrent=([['begin','a'],['commit','a']],[['begin','b'],['commit','b']]))

    def test_overlap_and_recovery(self):
        for cls,count in ((Broken,4),(Store,0)):
            state = deepcopy(self.initial)
            out = exercise(cls,state,self.plans,reference,budget=60,revision='fixture')
            self.assertEqual(sum(x['status']=='FAIL' for x in out['results'].values()),count)
            self.assertTrue(all(x['restored'] for x in out['results'].values()))
            self.assertNotIn('sensitive',str(out))
            self.assertEqual(state,self.initial)
            self.assertEqual(out,exercise(cls,state,self.plans,reference,budget=60,revision='fixture'))

    def test_not_run_and_hold(self):
        class Sticky(Store):
            def restore(self,state):
                raise OSError()
        out = exercise(Sticky,self.initial,self.plans,reference,budget=60,revision='s')
        self.assertEqual(out['calls'],2)
        self.assertEqual(out['results']['order0']['status'],'HOLD')
        self.assertEqual(out['results']['order1']['status'],'NOT_RUN')
        r = exercise(Store,self.initial,self.plans,reference,budget=1,revision='s')
        self.assertEqual(r['calls'],1)
        with self.assertRaises(ValueError):
            replay(Store,self.initial,list(reversed(self.plans['order0'])),budget=4)
        result = replay(Store,self.initial,self.plans['order0'],budget=4,oracle=lambda *_:1/0)
        self.assertEqual(result['status'],'UNASSESSED')
