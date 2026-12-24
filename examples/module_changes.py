"""Exhaustive reference matrix for a changed module value, no imports of target code."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

from quality_engine.dependencies import changes,analyze
from .paired import save


def fixture(form,derived,method,shadow):
    symbol = 'BOUND' if derived else 'BASE'
    name = ('p.'+symbol,'alias',symbol)[form]
    local = name.split('.')[0]
    statement = ('import pkg.rules as p','from pkg.rules import '+symbol+' as alias',
                 'from .rules import '+symbol)[form]
    if method:
        consumer = ('class Price:\n    def read(self): return '+name+
                    '\n    def total(self): return self.read()')
    else:
        consumer = 'def read(): return '+name+'\ndef total(): return read()'
    if shadow:
        decoy = f'def other():\n    {local} = 7\n    return {local}'
    else:
        decoy = f'def other({local}): return {local}'
    def revision(k):
        return {'pkg.rules':'BASE: int = '+str(k)+('\nBOUND = BASE + 2' if derived else '')+
                '\ndef unrelated(): return 1',
                'pkg.use':'\n'.join([statement,consumer,decoy,'def unused(): return 2'])}
    root = 'pkg.use.'+('Price.' if method else '')
    return revision(1),revision(2),{root+'read',root+'total'}


def rows():
    for form,derived,method,shadow in product(range(3),range(2),range(2),range(2)):
        a,b,expected = fixture(form,derived,method,shadow)
        effects = changes(a,b)
        universe = {x for x in analyze(a)['nodes'] if not x.startswith('global:')}
        actual = set(effects['previous']['affected']) & universe
        assert len(universe)==5 and effects['previous']==effects['current']
        assert not effects['observed_after'] and effects['status']=='PARTIAL'
        assert actual==expected
        modules = set(effects['module_changes'])
        for strategy,seen in [('body',set(effects['modified'])),
                              ('module',{x for x in universe if any(x.startswith(m+'.') for m in modules)}),
                              ('all',universe),('bindings',actual)]:
            yield dict(form=form,derived=derived,method=method,shadow=shadow,strategy=strategy,
                       tp=len(seen&expected),fp=len(seen-expected),fn=len(expected-seen),
                       tn=len(universe-(seen|expected)))


def main(path):
    path.mkdir(exist_ok=False)
    data = list(rows())
    save(path/'reference.csv',data)
    for method in ('body','module','all','bindings'):
        print(method,dict(Counter({k:sum(r[k] for r in data if r['strategy']==method)
                                  for k in ('tp','fp','fn','tn')})))


if __name__=='__main__':
    main(Path(sys.argv[1]))
