"""Evaluator only. Rotate the eligibility axes and stress a misspecified input model."""
from functools import partial
from pathlib import Path
from random import Random
import sys

from quality_engine.admission import Admission
from quality_engine.contracts import require
from quality_engine.transfer import STRATEGIES
from . import domain_study as domain

REPS = range(11300,11450)
FAMILIES = ('fixed','nonlinear')
METHODS = tuple(k for k in domain.METHODS if k!='census')+Admission.designs
REFERENCES = ('7','confirm','eligible','rank-spread','rank-finish','rank-all')
EXTRA = ('learned','refuted','withdrawn','preferred','promotions','promoted_rejections')


def population(family,rep):
    require(family in FAMILIES,'unsupported domain')
    rng = Random(575000+rep)
    axes = [sum(1<<b for b in rng.sample(range(6),2)) for j in range(20)]
    def row(j,m):
        bits = axes[j]
        active = m&bits
        if family=='fixed':
            rejected = bool(active & -bits) if j%3==1 else bool(active) if j%3==2 else False
        else:
            rejected = active==bits if j%3==1 else active.bit_count()==1 if j%3==2 else False
        return ('rejected',(),()) if rejected else ('ok',(),(m&3,))
    return [[row(j,m) for m in range(64)] for j in range(20)]


def evaluate(rep,designs,observed,profiles,*,budgets=domain.BUDGETS,methods=METHODS):
    rows = domain.evaluate(rep,designs,observed,profiles,budgets=budgets,methods=methods,
                           additional=EXTRA)
    for row in rows:
        validate(row)
    return rows


def simulate(family,rep):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    profiles = [[dict(shape=[1,0,0,0,0],history=dict(version=1,dimension=6,
                 stats={k:[100,70 if k=='holes' else 40] for k in STRATEGIES}))]]
    return evaluate(rep,designs,population(family,rep),profiles)


def validate(row):
    if row['method'] in Admission.designs:
        learned,refuted,withdrawn,preferred,promotions,wrong = (int(row[k]) for k in EXTRA)
        require(0<=withdrawn<=min(learned,refuted) and learned+refuted-withdrawn<=20,
                'invalid constraint counts')
        require(0<=wrong<=promotions<=preferred<=int(row['paid']) and wrong<=int(row['rejected']),
                'invalid admission costs')
        require(int(row['budget'])!=180 or not any(int(row[k]) for k in EXTRA),
                'ranking below the supported budget')
    else:
        require(all(row[k] in (None,'') for k in EXTRA),'unplanned ranker')


def summary(rows,reps=REPS):
    def checked():
        peers = {}
        for r in rows:
            validate(r)
            if int(r['budget'])==180 and r['method'] in ('eligible',*Admission.designs):
                key = (r['rep'],r['scope'],r['mode'])
                require(peers.setdefault(key,r['trace'])==r['trace'],'changed low-budget path')
            yield r
    yield from domain.summary(checked(),reps,methods=METHODS,references=REFERENCES,extra=EXTRA)


def main(folder,reps=REPS,workers=4):
    folder.mkdir(exist_ok=False)
    for family in FAMILIES:
        domain.measure(folder/family,reps,partial(simulate,family),workers,summary)


if __name__=='__main__':
    main(Path(sys.argv[1]))
