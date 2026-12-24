"""Fixed controls for QE12-14. No independent acceptance is inferred."""
from collections import Counter
from quality_engine.relations import infer


def challenge():
    # Negative laws agree exactly on the fitting domain, then change slope.
    # Labels are fixed by construction, never sent to the miner.
    for regime in ('clean','contaminated','few','shared_bias'):
        metrics = Counter()
        for factor in range(1,13):
            for truth in (False,True):
                def row(x):
                    value = x*factor
                    if not truth and x>6 and regime!='shared_bias':
                        value += x-6
                    if regime=='contaminated' and x==2:
                        value += 1
                    return dict(id=str(x),x=x,y=value)
                a = [row(x) for x in range(1,7)]
                b = [row(x) for x in range(7,9 if regime=='few' else 13)]
                result = infer(a,b)
                rule = next((r for r in result['rules'] if r['kind']=='ratio'),None)
                status = rule['status'] if rule else 'HOLD'
                if status=='HOLD':
                    metrics['held'] += 1
                elif status=='SUPPORTED':
                    metrics['tp' if truth else 'fp'] += 1
                else:
                    metrics['fn' if truth else 'tn'] += 1
        yield regime,dict(metrics)


if __name__=='__main__':
    for regime, counts in challenge():
        print(regime,counts)
