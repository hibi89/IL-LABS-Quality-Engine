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
from . import advisory,equivalence,intervention,recheck,recovery,timeline
from .journal import journal, Pause
from .logic import LogicModel
from .repair import CopyChanged, intact, verify, validate_suite
from .reference import Reference
from .sampling import sample
from .sequential import sequential_screen

POLICIES = ('legacy7','sequential10','window11','projection15','diverse15','hull15','transfer18',
            'serial15','group15','round15','cyclic15','neighbor15','census15','confirm15',
            'eligible15','admission15','projected15','balanced','auto')


@dataclass(frozen=True)
class Candidate:
    path: Path
    source_sha: str
    change: bytes
    cases: list
    suite_id: str
    runner: object
    rule_id: str | None = None
    recheck: bool = False
    reuse_fixed: bool = False
    stop_on_regression: bool = False


@dataclass(frozen=True,init=False)
class Violations:
    """The complete set of failed rule IDs for one observed output."""
    ids: tuple

    def __init__(self,*ids):
        require(1<=len(ids)<=16,'return 1..16 violations or a passing verdict')
        codes = tuple(sorted(label(code) for code in ids))
        require(len(codes)==len(set(codes)),'duplicate rule')
        object.__setattr__(self,'ids',codes)


@dataclass(frozen=True)
class _Finding:
    verdict: str
    index: int
    data: dict
    status: str
    signals: list
    witnesses: dict
    output_id: str
    rule: str | None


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
    reproduce_limit: int = 1
    review: advisory.Review | None = None
    pairs: equivalence.Equivalence | None = None
    reuse_controls: bool = False
    drill: recovery.Recovery | None = None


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
    require(type(adapter.reproduce_limit) is int and 1<=adapter.reproduce_limit<=16,
            'reproduce 1..16 rules')
    repair, reserve = None,0
    c = adapter.candidate
    if c is not None:
        require(callable(c.runner) and adapter.oracle is not None,'candidate needs a trusted oracle')
        require(c.suite_id==validate_suite(c.cases),'changed suite')
        require(c.path.is_file() and not c.path.is_symlink() and c.path.stat().st_size<=2_000_000
                and c.source_sha==sha256(c.path.read_bytes()).hexdigest(),'source mismatch')
        require(type(c.change) is bytes and 0<len(c.change)<=2_000_000
                and sha256(c.change).hexdigest()!=c.source_sha,'invalid candidate')
        require(type(c.recheck) is bool,'recheck must be boolean')
        require(type(c.reuse_fixed) is bool and type(c.stop_on_regression) is bool
                and (c.recheck or not (c.reuse_fixed or c.stop_on_regression)),
                'fixed evidence and early stops require a recheck')
        reserve = 4*len(c.cases)
        if c.rule_id is not None:
            label(c.rule_id)
        repair = dict(source=c.source_sha,change=sha256(c.change).hexdigest(),
                      suite=c.suite_id,rule_id=c.rule_id)
    require(type(adapter.cross_check) is bool and (not adapter.cross_check or adapter.numeric_axes),
            'cross-check requires numeric interventions')
    probes = intervention.design(rows,adapter.numeric_axes)
    require(len(probes)==adapter.numeric_axes,'insufficient controlled integer inputs')
    order = timeline.describe(adapter.workflow)
    drill = recovery.describe(adapter.drill) if adapter.drill is not None else None
    require(type(adapter.reuse_controls) is bool,'deterministic controls require a boolean setting')
    pairs = equivalence.describe(adapter.pairs,rows)
    maximum = (len(probes)*len(intervention.OFFSETS)+(order['reserve'] if order else 0)+
               (pairs['reserve'] if pairs else 0)+(drill['reserve'] if drill else 0))
    if c and c.recheck:
        # One complete copy pair, repeated. A probe can yield at most one new input.
        repair['recheck'] = 4*(len(rows)+request['screen']+len(probes)*len(intervention.OFFSETS))
        if c.reuse_fixed or c.stop_on_regression:
            repair.update(reuse_fixed=c.reuse_fixed,stop_on_regression=c.stop_on_regression)
        reserve += repair['recheck']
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
                cross_check=adapter.cross_check,timeline=order,reproduce_limit=adapter.reproduce_limit,
                profiles=digest(adapter.profiles),memory=digest(adapter.records),
                review=advisory.describe(adapter.review),pairs=pairs,reuse_controls=adapter.reuse_controls)
    if spec['review'] and 'history' in spec['review']:
        require(request['clock']==spec['review']['history']['as_of'],'different prediction clock')
    if drill:
        spec['recovery'] = drill
    if type(adapter.oracle) is Reference:
        spec['reference'] = adapter.oracle.describe()
        spec['oracle'] = digest([adapter.oracle_version, adapter.oracle.version])
    require(len(canonical(spec))<=8_000_000,'oversized plan')
    return spec,designs


def _policy(observe, designs, spec, adapter):
    r = spec['request']
    n,d,limit,seed = len(designs),r['dimension'],r['screen'],r['seed']
    p = r['policy']
    if p=='legacy7':
        return schedule(observe,n,d,limit,seed)
    if p=='balanced':
        from .coverage_screen import screen
        return screen(observe,n,d,limit,seed)
    if p=='auto':
        from .routing import route
        return route(observe,n,d,limit,seed)
    if p=='sequential10':
        return sequential_screen(observe,designs,d,limit,seed,adapter.profiles,
                                 compare=lambda j,m:observe(j,m,comparison=True))
    if p in ('window11','transfer18'):
        return allocate(observe,n,d,limit,seed,bias=(spec['transfer'] or {}).get('bias'))
    if p in ('neighbor15','census15','confirm15','eligible15','admission15','projected15'):
        return sample(observe,n,d,limit,seed,diversity=True,hull=True,sweep=8,neighbors=d,
                      census={'census15':'census','confirm15':'confirm','eligible15':'eligible',
                              'admission15':'admission','projected15':'pairs'}.get(p))
    if p=='cyclic15':
        return sample(observe,n,d,limit,seed,method='cyclic',diversity=True,hull=True)
    if p=='round15':
        return sample(observe,n,d,limit,seed,diversity=True,hull=True,lookahead=8)
    if p=='group15':
        return sample(observe,n,d,limit,seed,diversity=True,hull=True,batch='adaptive')
    return sample(observe,n,d,limit,seed,diversity=p in ('diverse15','hull15'),
                  hull=p=='hull15',serial=p=='serial15')


def _assess(adapter, i, x, status, value):
    if status=='rejected':
        return 'REJECTED',()
    if status=='unstable':
        return 'HOLD',()
    if status!='ok':
        return 'CANDIDATE',()
    if adapter.oracle is None:
        return 'UNASSESSED',()
    try:
        result = adapter.oracle(i,deepcopy(x),deepcopy(value))
        if type(adapter.oracle) is Reference:
            return result.verdict,result.rules
        if result is True:
            return 'PASS',()
        if result is False:
            return 'FAIL',()
        if type(result) is Violations:
            return 'FAIL',result.ids
    except Exception:
        pass
    return 'HOLD',()


def _matches(rule,ids):
    if rule is None:
        return None if ids else True
    return rule in ids if ids else None


def _shrink(target,adapter,spec,run,model,prior,budget,controls):
    i,x = target.index,target.data
    confirmed = {digest(x):target.output_id}
    def check(row):
        s,y = run(i,row,'reproduction')
        if s=='rejected':
            return None
        if target.verdict=='FAIL':
            verdict,ids = _assess(adapter,i,row,s,y)
            if verdict=='FAIL':
                valid = _matches(target.rule,ids)
                if valid is not True:
                    return valid
                key = digest(row)
                previous = confirmed.setdefault(key,digest(y))
                return True if previous==digest(y) else None
            return False if verdict=='PASS' else None
        if target.status!='ok':
            return True if s==target.status else False if s=='ok' else None
        if s!='ok':
            return None
        if target.witnesses:
            values = [w.check(row,y) for w in target.witnesses.values()]
            return None if None in values else all(values)
        return set(target.signals).issubset(set(model.inspect(y)['alerts'])-prior[i])
    req = spec['request']
    identity = [spec['oracle'],target.rule] if target.rule else spec['oracle']
    scope = dict(revision=req['revision'],state=req['state'],clock=req['clock'],oracle=identity)
    def negative(row):
        return controls.get((i,digest(row)))
    reuse = spec['reuse_controls'] and target.verdict=='FAIL'
    minimum = reduce_case(check,req['rows'][i],x,budget=budget,scope=scope,graph=spec['graph'],
                          _negative=negative if reuse else None)
    minimum.update(rule_id=target.rule,index=i,origin_id=digest(x),
                   signals=list(target.witnesses) if target.verdict=='CANDIDATE' else [])
    return minimum,confirmed


def _verify_candidate(adapter,spec,log,target,minimum,confirmed,*,capture=None):
    c = adapter.candidate
    triggers = {digest(case['input']) for case in c.cases if case['role']=='trigger'}
    matched = triggers.intersection((digest(target.data),digest(minimum['case'])))
    if not matched:
        return None,'unlinked_candidate'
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
        if capture is not None:
            capture.record(key,before,log.index,y)
        if key in matched:
            original = before==c.source_sha
            same = digest(y)==confirmed[key] if original else None
            verdict,ids = _assess(adapter,target.index,data,'ok',y)
            valid = (same and verdict=='FAIL' and _matches(target.rule,ids) is True
                     if original else verdict=='PASS')
            checks.append(dict(input_id=key,original=original,
                               matches_observation=same,verdict=verdict,valid=valid))
        return y
    proof = verify(c.path,c.change,c.cases,runner,budget=spec['reserve'],
                   source_sha=c.source_sha,suite_id=c.suite_id)
    proof['impact'] = spec['repair']['impact']
    covered = Counter((row['input_id'],row['original']) for row in checks)
    aligned = (all(row['valid'] for row in checks) and
               all(covered[key,side]>=2 for key in matched for side in (False,True)))
    proof['link'] = dict(verified=aligned,checks=checks,rule_id=target.rule)
    if not aligned:
        proof['status'] = 'HOLD'
        return proof,'inconsistent_candidate'
    return proof,None


def _execute(adapter, spec, designs, log):
    req = spec['request']
    rows = req['rows']
    def run(i,x,phase):
        return log.call(phase,dict(index=i,input=x),lambda:invoke(adapter.run,i,x))
    base = [run(i,x,'training') for i,x in enumerate(rows)]
    if any(s!='ok' for s,y in base):
        result = dict(status='HOLD',reason='baseline_unavailable',cases=[],screened=0,
                      baseline=[s for s,y in base],repair=None,minimum=None)
        if 'recovery' in spec:
            result['recovery'] = dict(status='NOT_RUN',reason=result['reason'],calls=0,
                                      not_run=[s['id'] for s in spec['recovery']['steps']])
        return result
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
    stopped = bool(sequences and sequences['stop'])
    drill = None
    if 'recovery' in spec and not stopped:
        drill = recovery.recorded(adapter.drill,spec['recovery'],log)
        stopped = drill['status']!='PASS'
    paired = equivalence.inspect(spec['pairs'],designs,observations,req['seed'])
    review = advisory.review(adapter.review,spec['review'],observations)
    cases = []
    failures = {}
    possible = candidate = None
    for i,j,m,x,s,y,flags in observations:
        linked = witnesses.get((i,digest(x)),{})
        flags = list(flags)+list(linked)
        verdict,ids = _assess(adapter,i,x,s,y)
        if flags and verdict=='UNASSESSED':
            verdict = 'CANDIDATE'
        held = uncertain.get((i,digest(x)),[])
        if held and verdict=='UNASSESSED':
            verdict = 'HOLD'
        cases.append(dict(index=i,block=j,mask=m,status=s,verdict=verdict,signals=flags,
                          held_signals=held,rules=list(ids),
                          input_id=digest(x),observation_id=digest([s,y])))
        if 'reference' in spec and s=='ok':
            cases[-1]['reference'] = adapter.oracle(i,x,y).record()
        if verdict=='FAIL':
            for code in ids or (None,):
                if code not in failures:
                    failures[code] = _Finding(verdict,i,x,s,flags,linked,digest(y),code)
        elif verdict=='CANDIDATE' and (possible is None or linked and not possible.witnesses):
            possible = _Finding(verdict,i,x,s,flags,linked,digest(y),None)
    advisory.compare(review,cases)
    controls = {}
    if spec['reuse_controls']:
        for case in cases:
            if case['status']=='ok' and case['verdict']=='PASS':
                controls[case['index'],case['input_id']] = dict(index=case['index'],
                    inputs=[case['input_id']],observations=[case['observation_id']])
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
    if drill:
        cases.append(dict(index=0,block=None,mask=None,scenario='recovery',status=drill['reason'],
                          verdict=drill['status'],signals=[],held_signals=[],
                          input_id=digest(spec['recovery']),observation_id=drill['evidence']))
    attempts = []
    attempted = set()
    if not any(x[4]=='unstable' for x in observations) and not stopped:
        equivalence.reproduce(paired,spec['pairs'],spec,designs,observations,run)
    if (failures or possible) and not any(x[4]=='unstable' for x in observations) and not stopped:
        targets = list(failures.values()) if failures else [possible]
        available = spec['budget']-log.index-spec['reserve']
        count = min(len(targets),spec['reproduce_limit'],available//3)
        for position,target in enumerate(targets[:count]):
            # Keep at least three calls per remaining reproduction. Return unused calls.
            left = spec['budget']-log.index-spec['reserve']
            item,confirmed = _shrink(target,adapter,spec,run,model,prior,left//(count-position),controls)
            attempts.append(item)
            attempted.add(target.rule)
            if minimum is None:
                minimum = item
                reason = item['reason']
            if adapter.candidate and target.verdict=='FAIL' and adapter.candidate.rule_id==target.rule:
                candidate = target,item,confirmed
        if adapter.candidate and failures:
            if candidate is None:
                reason = 'unlinked_candidate'
            elif candidate[1]['reason']=='reproduced':
                capture = recheck.FixedEvidence() if adapter.candidate.reuse_fixed else None
                proof,issue = _verify_candidate(adapter,spec,log,*candidate,capture=capture)
                reason = issue or reason
                if proof and adapter.candidate.recheck:
                    proof['fixed_status'] = proof['status']
                    proof['recheck'] = dict(status='NOT_RUN',calls=0)
                    if proof['status']=='VERIFIED_CANDIDATE':
                        def assess(i,row,status,value):
                            return _assess(adapter,i,row,status,value)
                        items,excluded = recheck.index_inputs(
                            rows,base,observations,cases[:len(observations)],assess)
                        extra = recheck.supplement(adapter.candidate,items,excluded,log,assess,
                                                   spec['repair']['recheck'],capture=capture,
                                                   fixed=proof)
                        proof['recheck'] = extra
                        if extra['status']!='VERIFIED_OBSERVATIONS':
                            proof['status'],reason = 'HOLD','inconsistent_observations'
                    proof['total_calls'] = proof['calls']+proof['recheck']['calls']
            else:
                reason = candidate[1]['reason']
    coverage = dict(detected=list(failures),attempted=[r['rule_id'] for r in attempts
                                                     if r['rule_id'] in failures],
                    not_run=[k for k in failures if k not in attempted])
    if any(x[4]=='unstable' for x in observations):
        reason = 'unstable'
    if sequences and sequences['stop']:
        reason = sequences['stop']
    if drill and stopped:
        reason = drill['reason']
    baseline = [_assess(adapter,i,rows[i],s,y)[0] for i,(s,y) in enumerate(base)]
    counts = dict(Counter(row['verdict'] for row in cases))
    status = 'HOLD' if any(x!='PASS' for x in baseline) or set(counts)-{'PASS'} else 'OBSERVED_PASS'
    if paired:
        if paired['declared'] in ('FAIL','HOLD'):
            status = 'HOLD'
        if (paired['reproduction'] or {}).get('reason')=='unstable':
            status,reason = 'HOLD','unstable'
    if stopped:
        status = 'HOLD'
    extra = {}
    if 'recovery' in spec:
        extra['recovery'] = drill or dict(status='NOT_RUN',calls=0,reason=reason,
                                           not_run=[s['id'] for s in spec['recovery']['steps']])
    return dict(status=status,reason=reason,cases=cases,counts=counts,screened=screened,intervention=numeric,
                pairs=paired,
                baseline=baseline,minimum=minimum,additional_minima=attempts[1:],rule_coverage=coverage,
                repair=proof,allocation=result['allocation'],review=review,
                timeline=sequences,
                decision=result.get('decision'),per_block=result['per_block'],
                not_run=len(designs)*(1<<req['dimension'])-screened,**extra)


def audit(request, adapter, folder, *, resume=False, stop_after=None, expected_tip=None):
    return _audit(request,adapter,folder,resume=resume,stop_after=stop_after,expected_tip=expected_tip)


def _audit(request, adapter, folder, *, resume, stop_after=None, expected_tip=None, exchange=None):
    """The optional local exchange only handles durable, single-unit external requests."""
    spec,designs = plan(deepcopy(request),adapter)
    with journal(folder,spec,resume=resume,stop_after=stop_after) as log:
        require(expected_tip is None or expected_tip==log.tip,'stale evidence prefix')
        common = dict(schema=1,run_id=request['run_id'],plan_id=log.identity,
                      revision=request['revision'],policy=request['policy'],graph=spec['graph'],
                      transfer=spec['transfer'],release='NOT_AUTHORIZED',independent='NOT_RUN')
        if 'reference' in spec:
            common['reference'] = spec['reference']
        def checkpoint(phase, next_input, units):
            next_job = dict(phase=phase,index=log.index+1,request=next_input)
            if units>1:
                next_job['units'] = units
            result = dict(**common,status='PAUSED',reason='call_boundary',costs=log.costs(),
                          evidence_id=log.tip,next_job=next_job)
            log.checkpoint(result)
            return result
        if exchange is not None:
            def deliver(phase, next_input, units):
                require(units==1,'unsupported grouped external request')
                if not exchange(checkpoint(phase,next_input,units)):
                    raise Pause(phase,next_input,units)
            log.before_call = deliver
        try:
            result = _execute(adapter,spec,designs,log)
        except Pause as paused:
            return checkpoint(*paused.args)
        result.update(common,costs=log.costs(),evidence_id=log.tip)
        result['result_id'] = log.finish(result)
        return result
