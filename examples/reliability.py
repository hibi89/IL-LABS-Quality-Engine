"""Out-of-sample calibration, fixed scores from a noisy sensor and hidden binary labels."""
from random import Random
import json
from quality_engine.calibration import fit, evaluate, metrics


def population(seed, size, mode):
    rng = Random(seed)
    rows = []
    for i in range(size):
        signal = rng.random() if mode!='shift' else .1*rng.random()
        truth = rng.random()<signal**3
        score = None if i%31==0 else signal
        rows.append(dict(id=f'r{seed}.{i}',score=score,
                         label=not truth if mode=='invert' else truth))
    return rows


def main():
    model = fit(population(812,2400,'train'),bins=12,minimum=30)
    for positive in (.5,.7):
        fresh = population(1916,2400,'normal')
        report = evaluate(model,fresh,positive=positive)
        print(json.dumps(dict(mode='fresh',positive=positive,calibrated=report['metrics'])))
    for mode in ('normal','shift','invert'):
        rows = population(915,1200,mode)
        raw = metrics([x['label'] for x in rows],
                      [dict(decision=None if x['score'] is None else x['score']>=.5,
                            probability=x['score']) for x in rows])
        result = evaluate(model,rows)
        print(json.dumps(dict(mode=mode,raw=raw,calibrated=result['metrics'],
                              drift=result['drift'])))


if __name__=='__main__':
    main()
