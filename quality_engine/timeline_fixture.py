"""Reviewed local-only synthetic counters. No external processes or real clocks."""
from .campaign import Adapter
from .explore import Rejected
from .scenarios import scenarios
from .timeline import Timeline


class Counter:
    def __init__(self, state, *, stale):
        self.state = state
        self.stale = stale

    def snapshot(self):
        return self.state

    def restore(self, state):
        self.state = state

    def apply(self, event, clock):
        op,key = event
        state = self.state
        if clock.now<10:
            raise Rejected()
        if op=='read':
            state['pending'][key] = state['total']
        elif op=='complete':
            if key not in state['pending']:
                raise Rejected()
            old = state['pending'].pop(key)
            state['total'] = 1+(old if self.stale else state['total'])
            state['done'].append(key)
        elif op=='reserve':
            state['pending'][key] = 0
            raise OSError()
        elif op=='reset':
            state['pending'].clear()
        elif op=='undo':
            if key in state['done']:
                state['done'].remove(key)
                state['total'] -= 1
        elif op=='add':
            if key not in state['done']:
                state['done'].append(key)
                state['total'] += 1
        return state['total']


def contract(initial,trace):
    completed,open_keys = set(),set()
    for item in trace:
        op,key = item['event']
        if item['at']<10:
            if item['status']!='rejected' or item['state']!=initial:
                return False
            continue
        if op=='read':
            open_keys.add(key)
        elif op=='complete':
            if key not in open_keys:
                return None
            open_keys.remove(key)
            completed.add(key)
        elif op=='reserve':
            if item['status']!='error:OSError':
                return False
            open_keys.add(key)
        elif op=='reset':
            open_keys.clear()
        elif op=='add':
            completed.add(key)
        elif op=='undo':
            completed.discard(key)
        if op!='reserve' and item['status']!='ok':
            return False
        state = item['state']
        if (state['total']!=len(completed) or set(state['done'])!=completed
                or set(state['pending'])!=open_keys):
            return False
    return not open_keys or None


def example(name,seed,policy,budget):
    plans = scenarios(['add','a'],['add','b'],boundary=10,retry=['add','a'],
                      cancel=['undo','a'],fail=['reserve','a'],recover=['reset','a'],
                      concurrent=([['read','a'],['complete','a']],[['read','b'],['complete','b']]))
    stale = name=='timeline-stale'
    revision = 'stale-v1' if stale else 'fixed-v1'
    timeline = Timeline(revision,'unique-actions-v1',dict(done=[],pending={},total=0),plans,
                        lambda state:Counter(state,stale=stale),contract,reduction=40)
    spec = dict(schema=1,run_id='counter-demo',revision=revision,adapter=name,seed=seed,
                policy=policy,count=1,dimension=2,state='empty',clock=10,
                rows=[dict(a=False,b=False)],budget=budget,screen=4)
    def run(i,row):
        instance = Counter(dict(done=[],pending={},total=0),stale=stale)
        # The stateless preview is a separate pure read.
        return dict(total=instance.state['total']+sum(row.values()))
    adapter = Adapter(name,revision,'preview-v1',run,
                      oracle=lambda i,x,y:y['total']==len([k for k in x if x[k]]),
                      workflow=timeline,family='timeline')
    return spec,adapter
