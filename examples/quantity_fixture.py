"""A complete synthetic meter policy and four independent observations."""
from hashlib import sha256
from pathlib import Path
import sys

from quality_engine.contracts import digest, pretty
from quality_engine.quantities import derive


DOCUMENT = (b'Convert ratios to percent before comparison. Round to nearest, '
            b'ties away from zero. Report one decimal place. Hold a conflicting '
            b'display round-trip or zero denominator. Stored tolerance is one '
            b'trillionth of a percentage point inclusive. Missing is unknown.')


def example():
    a = dict(operation='read',unit='to_percent',approval=1,display=2,stored='0.8444')
    b = dict(a,stored='0.84449')
    c = dict(a,operation='ratio',numerator='1',denominator='2',stored='0.50000000000001',
             tolerance='0.000000000001')
    d = dict(c,stored=None)
    inputs = [a,b,c,d]
    observed = [dict(state='VALUE',value='84.4'),dict(state='HOLD'),
                dict(state='VALUE',value='50.0'),dict(state='unknown')]
    spec = dict(schema=1,id='meter-policy',sources=dict(meter=sha256(DOCUMENT).hexdigest()),
                cases=[dict(index=i,input=x,rule=x['operation'],sources=['meter'])
                       for i,x in enumerate(inputs)])
    manifest,_ = derive(spec)
    evidence = dict(schema=1,reference_id=digest(manifest),revision='device-a',
                    rows=[dict(index=i,input=x,value=observed[i]) for i,x in enumerate(inputs)])
    return spec,evidence


def write(path):
    spec,observations = example()
    path.mkdir(parents=True,exist_ok=False)
    (path/'rules.txt').write_bytes(DOCUMENT)
    for name,data in [('quantities',spec),('observations',observations)]:
        (path/(name+'.json')).write_text(pretty(data),encoding='utf8')


if __name__=='__main__':
    write(Path(sys.argv[1]))
