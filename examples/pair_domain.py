"""QE15-016. Labels and the full acceptance map stay in the retrospective evaluator."""
from functools import partial
from pathlib import Path
from random import Random
import sys

from quality_engine.admission import Admission
from quality_engine.contracts import require
from quality_engine.transfer import STRATEGIES
from . import domain_study as domain
from .admission_cost import costs
from .admission_study import EXTRA
from .check_studies import table
from .paired import save

REPS = range(16900,17050)
FAMILIES = ('mixed','parity')
CANDIDATES = ('pairs','pairs-positive','pairs-first','pairs-spread')
METHODS = ('random','pairwise','rotation','7','8','9','15-hull','nearD','combined',
           'confirm','eligible','admission',*CANDIDATES)
REFERENCES = ('7','eligible','admission','pairs-positive','pairs-first','pairs-spread')
CHECKS = ('deferred_count','deferred_valid')


def population(family,rep):
    require(family in FAMILIES,'unsupported projections')
    rng = Random(797000+rep)
    result = []
    for i in range(20):
        a,b,c = (1<<v for v in rng.sample(range(6),3))
        block = []
        for m in range(64):
            pair = m&(a|b)
            cases = (bool(m&a),bool(pair),pair==a|b,pair in (a,b),False)
            rejected = cases[i%5] if family=='mixed' else (m&(a|b|c)).bit_count()%2==1
            block.append(('rejected',(),()) if rejected else ('ok',(),(m&3,)))
        result.append(block)
    return result


def evaluate(rep,designs,observed,profiles,*,budgets=domain.BUDGETS,methods=METHODS,
             family='transfer'):
    # No target truth is used to choose a call. The evaluator scores the frozen
    # hypothetical rejections on the pre-injection map after returning from policy().
    valid = [sum(1<<m for m,r in enumerate(block) if r[0]=='ok') for block in observed]
    def retrospective(name,detail):
        if name not in CANDIDATES:
            return dict.fromkeys(CHECKS)
        deferred = [int(s,16) for s in detail['deferred_masks']]
        require(len(deferred)==len(valid) and all(0<=m<1<<64 for m in deferred) and
                sum(m.bit_count() for m in deferred)==detail['deferred_count'],'invalid tier trace')
        wrong = sum((m&ok).bit_count() for m,ok in zip(deferred,valid,strict=True))
        return dict(deferred_count=detail['deferred_count'],deferred_valid=wrong)
    rows = domain.evaluate(rep,designs,observed,profiles,budgets=budgets,methods=methods,
                           additional=EXTRA,audit=retrospective)
    for row in rows:
        validate(row,family)
    return rows


def simulate(family,rep):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    profiles = [[dict(shape=[1,0,0,0,0],history=dict(version=1,dimension=6,
                 stats={k:[100,70 if k=='holes' else 40] for k in STRATEGIES}))]]
    return evaluate(rep,designs,population(family,rep),profiles,family=family)


def validate(row,family):
    require(family in (*FAMILIES,'transfer'),'unknown evaluation group')
    key = row['method']
    if key in ('admission',*CANDIDATES):
        learned,refuted,withdrawn,preferred,promotions,wrong = (int(row[k]) for k in EXTRA)
        require(0<=withdrawn<=min(learned,refuted) and learned+refuted-withdrawn<=20,
                'inconsistent projection coverage')
        require(0<=wrong<=promotions<=preferred<=int(row['paid']) and wrong<=int(row['rejected']),
                'incorrect scheduling costs')
        require(int(row['budget'])!=180 or not any(int(row[k]) for k in EXTRA),
                'low budget changed')
    else:
        require(all(row[k] in (None,'') for k in EXTRA),'unexpected reordering')
    if key in CANDIDATES:
        n,bad = (int(row[k]) for k in CHECKS)
        require(0<=bad<=n<=20*64 and (int(row['budget'])!=180 or n==0),'invalid deferred masks')
        if family=='mixed':
            require(not refuted and (not bad or key=='pairs-first'),'false rejection under valid model')
    else:
        require(all(row[k] in (None,'') for k in CHECKS),'unexpected deferred masks')


def summary(rows,reps=REPS,*,family='transfer'):
    def checked():
        peers = {}
        for r in rows:
            validate(r,family)
            if int(r['budget'])==180 and r['method'] in ('eligible','admission',*CANDIDATES):
                key = (r['rep'],r['scope'],r['mode'])
                require(peers.setdefault(key,r['trace'])==r['trace'],'different fallback')
            yield r
    yield from domain.summary(checked(),reps,methods=METHODS,references=REFERENCES,extra=EXTRA+CHECKS)


def reduced(rows,reps=REPS):
    yield from costs(rows,'pairs',reps)


def main(folder,reps=REPS,workers=4):
    folder.mkdir(exist_ok=False)
    for family in FAMILIES:
        dest = folder/family
        domain.measure(dest,reps,partial(simulate,family),workers,partial(summary,family=family))
        save(dest/'cost.csv',reduced(table(dest/'pairs.csv'),reps))


if __name__=='__main__':
    main(Path(sys.argv[1]))
