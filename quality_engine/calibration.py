"""Post-hoc reliability from independently labeled examples. No target labels at decision time."""
from math import sqrt

from .contracts import keys, number, require, label, digest


def _check(rows):
    require(type(rows) is list and 0<len(rows)<=100000,'invalid labeled sample')
    seen = set()
    for row in rows:
        keys(row,('id','score','label'))
        key = label(row['id'])
        require(key not in seen and type(row['label']) is bool,'duplicate or missing label')
        seen.add(key)
        if row['score'] is not None:
            number(row['score'],0,1)


def fit(rows, *, bins=5, minimum=10):
    _check(rows)
    require(type(bins) is int and 2<=bins<=50 and type(minimum) is int and minimum>=1,
            'invalid reliability options')
    counts = [[0,0] for _ in range(bins)]
    for row in rows:
        if row['score'] is None:
            continue
        pair = counts[min(bins-1,int(row['score']*bins))]
        pair[0] += 1
        pair[1] += int(row['label'])
    return dict(version=1,minimum=minimum,counts=counts,training=digest(rows),
                ids=sorted(digest(r['id']) for r in rows))


def _bucket(model, score):
    n = len(model['counts'])
    number(score,0,1)
    return min(int(score*n),n-1)


def shift(model, scores):
    """Total variation of score bins. Conditional label drift can still be invisible."""
    current = [0]*len(model['counts'])
    for score in scores:
        if score is not None:
            current[_bucket(model,score)] += 1
    baseline = model.get('score_counts')
    if baseline is None:
        baseline = [n for n,_ in model['counts']]
    require(type(baseline) is list and len(baseline)==len(current)
            and all(type(n) is int and n>=0 for n in baseline),'invalid score distribution')
    total = sum(baseline)
    observed = sum(current)
    if not total or observed<model['minimum']:
        return None
    return .5*sum(abs(a/total-b/observed) for a,b in zip(baseline,current,strict=True))


def predict(model, score, *, drift=0., threshold=.25, positive=.5):
    require(type(model['version']) is int and model['version']==1,'unsupported calibration')
    number(threshold,0,1)
    number(positive,.5,1)
    def hold(reason):
        return dict(decision=None,probability=None,reason=reason)
    if score is None:
        return hold('inference_unavailable')
    index = _bucket(model,score)
    if drift is None:
        return hold('missing_distribution')
    if number(drift,0,1)>threshold:
        return hold('distribution_shift')
    n,k = model['counts'][index]
    if n<model['minimum']:
        return hold('low_support')
    # Wilson interval around the observed bin rate; Laplace point estimate.
    z = 1.96
    mid = (k+z*z/2)/(n+z*z)
    radius = z*sqrt(k*(n-k)/n+z*z/4)/(n+z*z)
    decision = True if mid-radius>positive else False if mid+radius<.5 else None
    return dict(decision=decision,probability=(k+1)/(n+2),
                interval=[max(0.,mid-radius),min(1.,mid+radius)],support=n,
                reason='ambiguous' if decision is None else 'supported')


def evaluate(model, rows, *, threshold=.25, positive=.5):
    _check(rows)
    require(set(model['ids']).isdisjoint(digest(r['id']) for r in rows),'overlapping labels')
    drift = shift(model,[r['score'] for r in rows])
    result = [predict(model,r['score'],drift=drift,threshold=threshold,positive=positive) for r in rows]
    return dict(drift=drift,metrics=metrics([x['label'] for x in rows],result),
                test=digest(rows),predictions=result)


def metrics(labels, results):
    require(len(labels)==len(results),'mismatched labels')
    counts = dict(tp=0,tn=0,fp=0,fn=0,held_positive=0,held_negative=0)
    buckets = [[0,0.,0] for _ in range(10)]
    scored, brier = 0,0.
    for truth,r in zip(labels,results):
        pred = r['decision']
        require(type(truth) is bool and (pred is None or type(pred) is bool),'invalid labels')
        if pred is None:
            counts['held_positive' if truth else 'held_negative'] += 1
        else:
            counts[('t' if truth==pred else 'f') + ('p' if pred else 'n')] += 1
        p = r['probability']
        if p is not None:
            number(p,0,1)
            bucket = buckets[min(int(p*10),9)]
            bucket[0] += 1
            bucket[1] += p
            bucket[2] += truth
            scored += 1
            brier += (truth-p)**2
    def ratio(x,n):
        return x/n if n else None
    tp,tn,fp,fn,hp,hn = counts.values()
    return dict(**counts,total=len(labels),scored=scored,precision=ratio(tp,tp+fp),
                recall=ratio(tp,tp+fn),fpr=ratio(fp,fp+tn),fnr=ratio(fn,tp+fn),
                overall_recall=ratio(tp,tp+fn+hp),hold=ratio(hp+hn,len(labels)),
                brier=ratio(brier,scored),ece=ratio(sum(abs(p-k) for n,p,k in buckets),scored))
