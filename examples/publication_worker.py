"""Fixed, disposable publication worker. No arbitrary path or procedure."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from durable_worker import report,stop


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in (
            'normal','before','after','latest','quantity','approval','history','drop','early'):
        raise SystemExit('for the local publication test only')
    marker = sys.stdin.buffer.read(65)
    if len(marker)!=64 or Path('fixture-only').read_bytes()!=marker:
        raise SystemExit('expected disposable workspace')
    mode = sys.argv[1]
    source = Path('live.json' if mode=='latest' else 'backup.json')
    data = json.loads(source.read_bytes())
    rows = data['rows']
    if mode in ('quantity','approval','history'):
        a,b = rows[0]['values'],rows[1]['values']
        a[mode],b[mode] = b[mode],a[mode]
    if mode=='drop':
        rows.pop()
    rows.reverse()  # a correct view need not preserve retrieval order
    stage,final = Path('working'),Path('restored')
    stage.mkdir()
    folder = stage
    if mode=='early':
        final.mkdir()
        folder = final
    with (folder/'state.json').open('x',encoding='utf8') as f:
        json.dump(data,f)
        f.flush()
        os.fsync(f.fileno())
    if mode in ('early','before'):
        stop(51)
    stage.rename(final)
    if mode=='after':
        stop(52)
    report(0)


if __name__=='__main__':
    main()
