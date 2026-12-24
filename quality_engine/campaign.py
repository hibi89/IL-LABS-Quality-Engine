"""Bounded functional audit. Adapters are supplied by trusted Python callers only."""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import sys

from .adaptive import schedule, signature
from .allocation import allocate
from .causes import reduce_case
from .contracts import canonical, digest, keys, label, require
from .dependencies import analyze, candidate_impact
from .experience import select
from .interactions import blocks, invoke, point
from . import intervention, timeline
from .journal import journal, Pause
from .logic import LogicModel
from .repair import CopyChanged, intact, verify, validate_suite
from .sampling import sample
from .sequential import sequential_screen

POLICIES = ('legacy7','sequential10','window11','projection15','diverse15','hull15','transfer18','serial15','group15','round15')


@dataclass(frozen=True)
class Candidate:
    path: Path
    source_sha: str
    change: bytes
    cases: list
    suite_id: str
    runner: object


@dataclass(frozen=True)
class Adapter:
    name: str
    version: str
    oracle_version: str
    run: object
    oracle: object = None
    sources: dict = field(default_factory=dict)
    provenance: tuple = ()
    candidate: Candidate | None = None
    profiles: tuple = ()
    records: tuple = ()
    family: str = ''
    generation: int = 0
    numeric_axes: int = 0
    cross_check: bool = False
    workflow: timeline.Timeline | None = None


def engine_id():
    return digest({p.name:sha256(p.read_bytes()).hexdigest()
                   for p in Path(__file__).parent.glob('*.py')})


def plan(request, adapter):
    keys(request,('schema','run_id','adapter','revision','policy','seed','dimension','count',
                  'rows','clock','state','budget','screen'))
    require(type(request['schema']) is int and request['schema']==1,'unsupported campaign')
    for k in ('run_id','adapter','revision','state'):
        label(request[k])
    for k in ('budget','screen','seed','dimension','count','clock'):
        require(type(request[k]) is int,'expected integer '+k)
    require(request['adapter']==adapter.name and request['policy'] in POLICIES,'unknown adapter or policy')
    require(callable(adapter.run) and (adapter.oracle is None or callable(adapter.oracle)),
            'invalid local callback')
    label(adapter.version)
    label(adapter.oracle_version)
    rows,d = request['rows'],request['dimension']
    require(2<=d<=8 and 1<=request['count']<=500,'unsupported design')
    designs = list(blocks(rows,request['count'],d,request['seed']))
    require(designs and 1<=request['screen']<=min(8192,len(designs)*(1<<d)),
            'invalid screening budget')
    repair, reserve = None,0
    c = adapter.candidate
    if c is not None:
        require(callable(c.runner) and adapter.oracle is not None,'candidate needs a trusted oracle')
        require(c.suite_id==validate_suite(c.cases),'changed suite')
        require(c.path.is_file() and not c.path.is_symlink() and c.path.stat().st_size<=2_000_000
                and c.source_sha==sha256(c.path.read_bytes()).hexdigest(),'source mismatch')
        require(type(c.change) is bytes and 0<len(c.change)<=2_000_000
                and sha256(c.change).hexdigest()!=c.source_sha,'invalid candidate')
        reserve = 4*len(c.cases)
        repair = dict(source=c.source_sha,change=sha256(c.change).hexdigest(),suite=c.suite_id)
    require(type(adapter.cross_check) is bool and (not adapter.cross_check or adapter.numeric_axes),
            'cross-check requires numeric interventions')
    probes = intervention.design(rows,adapter.numeric_axes)
    require(len(probes)==adapter.numeric_axes,'insufficient controlled integer inputs')
    order = timeline.describe(adapter.workflow)
    maximum = len(probes)*len(intervention.OFFSETS)+(order['reserve'] if order else 0)
    require(len(rows)+request['screen']+maximum+reserve+3<=request['budget']<=8192,
            'reserve training, screening, reproduction and verification')
    graph = analyze(adapter.sources,adapter.provenance) if adapter.sources else None
    if repair:
        repair['impact'] = candidate_impact(adapter.sources,adapter.provenance,c.source_sha,c.change)
    history = None
    if request['policy']=='transfer18':
        history = select(adapter.records,adapter.family,adapter.generation,designs)
    if request['policy']=='sequential10':
        from .selective import match
        match(adapter.profiles,designs,d)
    spec = dict(request=request,engine=engine_id(),python=list(sys.version_info[:3]),
                adapter=adapter.version,oracle=adapter.oracle_version,graph=graph,
                design=[dict(index=b['index'],axes=list(b['changes'].items())) for b in designs],
                budget=request['budget'],reserve=reserve,repair=repair,transfer=history,probes=probes,
                cross_check=adapter.cross_check,timeline=order,
                profiles=digest(adapter.profiles),memory=digest(adapter.records))
    require(len(canonical(spec))<=8_000_000,'oversized plan')
    return spec,designs


def _policy(observe, designs, spec, adapter):
    r = spec['request']
    n,d,limit,seed = len(designs),r['dimension'],r['screen'],r['seed']
    p = r['policy']
    if p=='legacy7':
        return schedule(observe,n,d,limit,seed)
    if p=='sequential10':
        return sequential_screen(observe,designs,d,limit,seed,adapter.profiles,
                                 compare=lambda j,m:observe(j,m,comparison=True))
    if p in ('window11','transfer18'):
        return allocate(observe,n,d,limit,seed,bias=(spec['transfer'] or {}).get('bias'))
    if p=='round15':
        return sample(observe,n,d,limit,seed,diversity=True,hull=True,lookahead=8)
    if p=='group15':
        return sample(observe,n,d,limit,seed,diversity=True,hull=True,batch='adaptive')
    return sample(observe,n,d,limit,seed,diversity=p in ('diverse15','hull15'),
                  hull=p=='hull15',serial=p=='serial15')


def _judge(adapter, i, x, status, value):
    if status=='rejected':
        return 'REJECTED'
    if status=='unstable':
        return 'HOLD'
    if status!='ok':
        return 'CANDIDATE'
    if adapter.oracle is None:
        return 'UNASSESSED'
    try:
        result = adapter.oracle(i,deepcopy(x),deepcopy(value))
        if result is True:
            return 'PASS'
        if result is False:
            return 'FAIL'
    except Exception:
        pass
    return 'HOLD'


def _execute(adapter, spec, designs, log):
    req = spec['request']
    rows = req['rows']
    def run(i,x,phase):
        return log.call(phase,dict(index=i,input=x),lambda:invoke(adapter.run,i,x))
    base = [run(i,x,'training') for i,x in enumerate(rows)]
    if any(s!='ok' for s,y in base):
        return dict(status='HOLD',reason='baseline_unavailable',cases=[],screened=0,
                    baseline=[s for s,y in base],repair=None,minimum=None)
    model = LogicModel(list({canonical(y):y for s,y in base}.values()))
    prior = [set(model.inspect(y)['alerts']) for s,y in base]
    observations = []
    def observe(j,m,comparison=False):
        b = designs[j]
        i = b['index']
        x = point(rows[i],b['changes'],m)
        s,y = run(i,x,'comparison' if comparison else 'stability' if m==0 else 'search')
        if m==0 and (s!='ok' or canonical(y)!=canonical(base[i][1])):
            s = 'unstable'
        flags = (sorted(set(model.inspect(y)['alerts'])-prior[i]) if s=='ok'
                 else [] if s=='rejected' else [s])
        observations.append((i,j,m,x,s,y,flags))
        return s,flags,signature(y)
    result = _policy(observe,designs,spec,adapter)
    screened = len(observations)
    numeric = None
    witnesses,uncertain = {},{}
    if spec['probes']:
        if any(row[4]=='unstable' for row in observations):
            numeric = dict(status='HOLD',reason='unstable',calls=0,panels=[])
        else:
            known = {(i,digest(rows[i])):pair for i,pair in enumerate(base)}
            known.update({(i,digest(x)):(s,y) for i,j,m,x,s,y,flags in observations})
            numeric,extra,witnesses,uncertain = intervention.collect(
                rows,spec['probes'],known,run,cross_check=spec['cross_check'])
            numeric['uncertain_inputs'] = len(uncertain)
            for i,x,s,y,axis,offset in extra:
                signals = (sorted(set(model.inspect(y)['alerts'])-prior[i]) if s=='ok'
                           else [] if s=='rejected' else [s])
                observations.append((i,None,None,x,s,y,signals))
    # The evaluator is deliberately downstream of the last planner decision.
    sequences = timeline.exercise(adapter.workflow,spec,log) if spec['timeline'] else None
    cases = []
    target = None
    for i,j,m,x,s,y,flags in observations:
        linked = witnesses.get((i,digest(x)),{})
        flags = list(flags)+list(linked)
        verdict = _judge(adapter,i,x,s,y)
        if flags and verdict=='UNASSESSED':
            verdict = 'CANDIDATE'
        held = uncertain.get((i,digest(x)),[])
        if held and verdict=='UNASSESSED':
            verdict = 'HOLD'
        cases.append(dict(index=i,block=j,mask=m,status=s,verdict=verdict,signals=flags,
                          held_signals=held,
                          input_id=digest(x),observation_id=digest([s,y])))
        priority = 3 if verdict=='FAIL' else (2 if linked else 1)
        if verdict in ('FAIL','CANDIDATE') and (target is None or priority>target[0]):
            target = priority,verdict,i,x,s,flags,linked,digest(y)
    minimum = proof = None
    reason = 'budget'
    if sequences:
        for j,item in enumerate(sequences['results']):
            if item['status']=='NOT_RUN':
                continue
            cases.append(dict(index=j,block=None,mask=None,scenario=item['name'],
                              status='restored' if item['restored'] else 'restore_failed',
                              verdict=item['status'],signals=[],held_signals=[],
                              input_id=digest(spec['timeline']['schedule'][j]),
                              observation_id=item['evidence']))
    if target is not None and not any(x[4]=='unstable' for x in observations) and not (
            sequences and sequences['stop']):
        _,expected,i,x,status,flags,linked,observed = target
        confirmed = {digest(x):observed}
        def check(row):
            s,y = run(i,row,'reproduction')
            if s=='rejected':
                return None
            if expected=='FAIL':
                verdict = _judge(adapter,i,row,s,y)
                if verdict=='FAIL':
                    previous = confirmed.setdefault(digest(row),digest(y))
                    return True if previous==digest(y) else None
                return False if verdict=='PASS' else None
            if status!='ok':
                return True if s==status else False if s=='ok' else None
            if s!='ok':
                return None
            if linked:
                values = [w.check(row,y) for w in linked.values()]
                return None if None in values else all(values)
            return set(flags).issubset(set(model.inspect(y)['alerts'])-prior[i])
        minimum = reduce_case(check,rows[i],x,budget=spec['budget']-log.index-spec['reserve'],
                              scope=dict(revision=req['revision'],state=req['state'],clock=req['clock'],
                                         oracle=spec['oracle']),graph=spec['graph'])
        minimum['signals'] = list(linked) if linked and expected=='CANDIDATE' else []
        reason = minimum['reason']
        c = adapter.candidate
        if c and reason=='reproduced' and expected=='FAIL':
            triggers = {digest(case['input']) for case in c.cases if case['role']=='trigger'}
            matched = triggers.intersection((digest(x),digest(minimum['case'])))
            if not matched:
                reason = 'unlinked_candidate'
            else:
                # A suite can fail for an unrelated reason or accept the wrong fix.
                # Bind its trigger to the observed failure and the original oracle.
                checks = []
                def runner(path,data):
                    before = sha256(path.read_bytes()).hexdigest()
                    def actual():
                        try:
                            value = c.runner(path,deepcopy(data))
                            canonical(value)
                            outcome = ['ok',value]
                        except Exception:
                            outcome = ['unavailable',None]
                        # A fresh copy on replay cannot reveal a prior mutation.
                        return outcome if intact(path,before) else ['copy_changed',None]
                    state,y = log.call('verification',dict(source=before,input=data),actual)
                    if state=='copy_changed':
                        raise CopyChanged()
                    if state!='ok':
                        raise ValueError('runner failed')
                    key = digest(data)
                    if key in matched:
                        original = before==c.source_sha
                        same = digest(y)==confirmed[key] if original else None
                        verdict = _judge(adapter,i,data,'ok',y)
                        valid = (same and verdict=='FAIL') if original else verdict=='PASS'
                        checks.append(dict(input_id=key,original=original,
                                           matches_observation=same,verdict=verdict,valid=valid))
                    return y
                proof = verify(c.path,c.change,c.cases,runner,budget=spec['reserve'],
                               source_sha=c.source_sha,suite_id=c.suite_id)
                proof['impact'] = spec['repair']['impact']
                covered = Counter((row['input_id'],row['original']) for row in checks)
                aligned = (all(row['valid'] for row in checks) and
                           all(covered[key,side]>=2 for key in matched for side in (False,True)))
                proof['link'] = dict(verified=aligned,checks=checks)
                if not aligned:
                    proof['status'] = 'HOLD'
                    reason = 'inconsistent_candidate'
    if any(x[4]=='unstable' for x in observations):
        reason = 'unstable'
    if sequences and sequences['stop']:
        reason = sequences['stop']
    baseline = [_judge(adapter,i,rows[i],s,y) for i,(s,y) in enumerate(base)]
    counts = dict(Counter(row['verdict'] for row in cases))
    status = 'HOLD' if any(x!='PASS' for x in baseline) or set(counts)-{'PASS'} else 'OBSERVED_PASS'
    return dict(status=status,reason=reason,cases=cases,counts=counts,screened=screened,intervention=numeric,
                baseline=baseline,minimum=minimum,repair=proof,allocation=result['allocation'],
                timeline=sequences,
                decision=result.get('decision'),per_block=result['per_block'],
                not_run=len(designs)*(1<<req['dimension'])-screened)


def audit(request, adapter, folder, *, resume=False, stop_after=None, expected_tip=None):
    spec,designs = plan(deepcopy(request),adapter)
    with journal(folder,spec,resume=resume,stop_after=stop_after) as log:
        require(expected_tip is None or expected_tip==log.tip,'stale evidence prefix')
        common = dict(schema=1,run_id=request['run_id'],plan_id=log.identity,
                      revision=request['revision'],policy=request['policy'],graph=spec['graph'],
                      transfer=spec['transfer'],release='NOT_AUTHORIZED',independent='NOT_RUN')
        try:
            result = _execute(adapter,spec,designs,log)
        except Pause as paused:
            phase, next_input, units = paused.args
            next_job = dict(phase=phase,index=log.index+1,request=next_input)
            if units>1:
                next_job['units'] = units
            result = dict(**common,status='PAUSED',reason='call_boundary',costs=log.costs(),
                          evidence_id=log.tip,next_job=next_job)
            log.checkpoint(result)
            return result
        result.update(common,costs=log.costs(),evidence_id=log.tip)
        result['result_id'] = log.finish(result)
        return result
