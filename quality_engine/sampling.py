"""High-dimensional binary screens. All methods share a callback boundary."""
import heapq
from functools import lru_cache
from itertools import combinations
from math import cos, tau
from random import Random

from .adaptive import adaptive, _patterns
from .interactions import order, rotate
from .neighbors import Neighborhood, SecondLook
from .census import Census
from .confirmation import Confirmation, Eligible
from .admission import Admission

BASES = (2,3,5,7,11,13,17,19,23,29,31,37)
METHODS = ('random','pairwise','rotation','unrotated','halton','orthogonal',
           'projection','rare','subspace','sensitive','cyclic')


def _radical(k, base):
    value, weight = 0., 1.
    while k:
        k, digit = divmod(k,base)
        weight /= base
        value += digit*weight
    return value


def _series(d, method, rng, limit):
    offset = [rng.random() for _ in range(d)]
    planes = []
    if method == 'rotation':
        planes = [(i,j,tau*rng.random()) for i,j in combinations(range(d),2)]
        rng.shuffle(planes)
    if method == 'orthogonal':
        # Fixed Givens transform of a scrambled low-discrepancy sequence.
        planes = [(i,i+1,tau/8) for i in range(d-1)]
    for k in range(1,32*limit+1):
        if method in ('rotation','unrotated'):
            v = [cos(tau*(offset[i]+k*BASES[i]**.5)) for i in range(d)]
        else:
            v = [2*((_radical(k,BASES[i])+offset[i])%1)-1 for i in range(d)]
        if planes:
            v = rotate(v,planes)
        yield sum(1 << i for i,x in enumerate(v) if x >= 0)


@lru_cache(maxsize=96)
def _cover(d, width, limit):
    # A reusable covering design. Coordinate permutations preserve coverage.
    available = list(range(1 << d))
    Random(157).shuffle(available)
    masks = _patterns(d,width)
    other = _patterns(d,min(4,d)) if width >= 3 and d <= 8 else masks
    covered = covered4 = 0
    out = []
    for _ in range(limit):
        m = max(available,key=lambda i:((masks[i]&~covered).bit_count(),
                                         (other[i]&~covered4).bit_count()))
        out.append(m)
        available.remove(m)
        covered |= masks[m]
        covered4 |= other[m]
        if covered4.bit_count() == other[0].bit_count()*(1 << min(d,4 if other is not masks else width)):
            break
    return tuple(out)


@lru_cache(maxsize=7)
def _cyclic(d):
    """Exhaustively checked on 5..11 binary coordinates. Reorder within each group."""
    if not 5<=d<=11:
        raise ValueError('cyclic design requires 5..11 axes')
    full = (1<<d)-1
    on = {1,3,4,5,9}
    rows = [full]+[sum(((i+j)%11 in on)<<i for i in range(d)) for j in range(11)]
    def masks(width):
        return tuple(sum(1<<i for i in axes) for axes in combinations(range(d),width))
    triple,quad = masks(3),masks(4)
    def patterns(x,groups):
        return {(mask,x&mask) for mask in groups}
    used = set()
    sequence = []
    for values in (rows,[x^full for x in rows]):
        remaining = {m:(patterns(m,triple),patterns(m,quad)) for m in values if m not in sequence}
        while remaining:
            m = max(remaining,key=lambda row:tuple(len(s-used) for s in remaining[row]))
            used.update(*remaining.pop(m))
            sequence.append(m)
    return tuple(sequence)


@lru_cache(maxsize=8192)
def proposals(d, method, seed, limit):
    if (type(d) is not int or not 2 <= d <= 12 or type(limit) is not int
            or not 1 <= limit <= 1 << d or method not in METHODS):
        raise ValueError('invalid sampler')
    rng = Random(seed)
    if d <= 8 and method in ('random','pairwise','rotation','unrotated'):
        return tuple(order(d,method,seed,limit))
    if method in ('rotation','unrotated','halton','orthogonal'):
        seen = {}
        for m in _series(d,method,rng,limit):
            seen[m] = None
            if len(seen) == limit:
                return tuple(seen)
        front = list(seen)
    elif method in ('pairwise','projection','rare','sensitive','cyclic'):
        perm = rng.sample(range(d),d)
        flip = rng.randrange(1 << d)
        design = (_cyclic(d) if method=='cyclic' and 5<=d<=11
                  else _cover(d,2 if method=='pairwise' else 3,limit))
        front = [sum(((m>>i)&1)<<j for i,j in enumerate(perm)) ^ flip for m in design]
        if method == 'rare':
            # Deliberately oversample both corners and sparse changes.
            front = [0,(1 << d)-1] + front
        if method == 'sensitive':
            front = [0]+[1 << j for j in perm]+front
    elif method == 'subspace':
        perm = rng.sample(range(d),d)
        front = [0]+[sum(1<<j for j in js) for w in (1,2) for js in combinations(perm,w)]
    else:
        front = []
    if len(front)<limit or len(set(front))<limit:
        front.extend(rng.sample(range(1 << d),1 << d))
    return tuple(dict.fromkeys(front))[:limit]


def contradictory(seen):
    """Can one conjunction of fixed bits explain all observed errors?"""
    failures = [m for m,(s,_) in seen.items() if s.startswith('error:')]
    if len(failures)<2:
        return False
    ref = failures[0]
    free = 0
    for m in failures:
        free |= m ^ ref
    return any(s=='ok' and not ((m^ref)&~free) for m,(s,_) in seen.items())


def _forecast(lengths, weights, capacity, width, available):
    """Simulate unchanged priorities only, then group the proposed prefixes.
    Stop before any one block would need more than width calls. The caller
    cancels the remaining queue as soon as new evidence changes a weight.
    """
    heap = [(size*weights[i],i) for i,size in enumerate(lengths) if size<capacity]
    heapq.heapify(heap)
    groups = {}
    for _ in range(available):
        _,j = heapq.heappop(heap)
        count = groups.get(j,0)+1
        groups[j] = count
        if count==width:
            break
        size = lengths[j]+count
        if size<capacity:
            heapq.heappush(heap,(size*weights[j],j))
    # Reversed for cheap pop from the end.
    return [i for i,count in reversed(groups.items()) for _ in range(count)]


def sample(observe, n, d, budget, seed=0, *, method='projection', reclaim=True,
           followup=8, focus=True, diversity=False, hull=False, serial=False, batch=1,
           lookahead=1, sweep=None, neighbors=None, contrast=None, census=None):
    """Stratify over blocks. Exceptions reduce, never erase, future block priority."""
    if (type(n) is not int or not 1 <= n <= 500 or type(d) is not int or not 2 <= d <= 12
            or type(budget) is not int or not 1 <= budget <= min(n*(1 << d),8192)
            or type(followup) is not int or not 1 <= followup <= 64 or method not in METHODS):
        raise ValueError('invalid sampling plan')
    if type(serial) is not bool or serial and (not reclaim or hull or diversity):
        raise ValueError('serial requires a separate single-hit experiment')
    if not (type(batch) is int and 1<=batch<=16 or batch=='adaptive') or (serial and batch!=1):
        raise ValueError('invalid block batch')
    if (type(lookahead) is not int or not 1<=lookahead<=16 or
            lookahead>1 and (serial or batch!=1)):
        raise ValueError('invalid forecast width')
    if sweep is not None and (type(sweep) is not int or not 0<=sweep<=12 or serial or
                              lookahead!=1 or batch!=1 or not (reclaim and hull and diversity)):
        raise ValueError('sweep requires adaptive multi-signal redistribution')
    if neighbors is not None and method!='projection':
        raise ValueError('use projection with neighborhood tests')
    guard = None if neighbors is None else Neighborhood(n,d,budget,seed,neighbors,sweep)
    if contrast is not None and guard is None:
        raise ValueError('first-hit contrasts require the neighborhood policy')
    second = None if contrast is None else SecondLook(n, d, seed, contrast)
    if census is not None and (sweep != 8 or neighbors != d or second is not None):
        raise ValueError('census needs an exclusive full-neighborhood sweep of eight')
    rule = (Admission if census in Admission.designs else Eligible if census in Eligible.designs else
            Confirmation if census in Confirmation.designs else Census)
    search = None if census is None else rule(n, d, budget, seed, census, proposals)
    limit = min(1 << d, max((budget+n-1)//n, 32))
    orders = [list(proposals(d,method,seed+j,limit)) for j in range(n)]
    records = [{} for _ in range(n)]
    first, trace, hits = {}, [], []
    types = [set() for _ in range(n)]
    multiple = False
    complex_blocks = set()
    def cost(i):
        if not reclaim or i not in first:
            return 1
        if (diversity or hull) and multiple and len(types[i])==1 and i not in complex_blocks:
            return 1.5
        return followup
    def priority(i):
        if search and search.pending and i == search.pending[0]:
            return -2, i
        if second and second.pending and i == second.pending[0]:
            return -2, i
        if guard and i==guard.next_block():
            return -1,i
        if second and second.active:
            return len(records[i]) * (0.5 if second.promote(i) else cost(i)), i
        if sweep is not None and not multiple and (not guard or guard.state=='concentrate'):
            # Rebuild the queue on a second signal or contradiction.
            return ((1<<d)+len(records[i]) if i in first else min(sweep,len(records[i]))),i
        if serial:
            # Finish the first unhit block before beginning the next. If all
            # have failed, spend the rest on the least explored hit blocks.
            return (1+len(records[i]) if i in first else 0),i
        weight = len(records[i])*cost(i)
        if batch==1 or batch=='adaptive' and first:
            return weight,i
        width = 8 if batch=='adaptive' else batch
        if not first:
            # Keep the exact same per-block prefixes when there is no failure.
            quota = budget//n+int(i<budget%n)
            if len(records[i])>=quota:
                return (1<<d)+1,i
        return weight//width,i
    pending = [(0,j) for j in range(n)]
    forecast = []
    for step in range(budget):
        if lookahead>1:
            if not forecast:
                forecast = _forecast(list(map(len,records)),[cost(i) for i in range(n)],
                                     1<<d,lookahead,budget-step)
            j = forecast.pop()
            previous = cost(j)
        else:
            _, j = heapq.heappop(pending)
        seen = records[j]
        k = len(seen)
        if k == len(orders[j]):
            # Retain earlier choices if a longer proposal stream differs.
            extra = proposals(d,method,seed+j,min(1 << d,2*k))
            orders[j].extend(x for x in extra if x not in seen)
        if method == 'sensitive' and k == d+1 and focus:
            base = seen[0]
            active = sum(1 << i for i in range(d) if seen[1<<i] != base)
            if active:
                # Prioritize distinct assignments on responsive coordinates.
                used = {m & active for m in seen}
                front, tail = [], []
                for x in orders[j][k:]:
                    (tail if x & active in used else front).append(x)
                    used.add(x & active)
                orders[j][k:] = front+tail
        if second:
            second.prepare(j, orders[j], k, guard)
        elif search and search.pending:
            search.prepare(j, orders[j], k)
        elif guard:
            guard.prepare(j,orders[j],k)
        m = orders[j][k]
        status, flags, summary = observe(j,m)
        flags = tuple(flags)
        seen[m] = status, summary
        trace.append((j,m,method,status,flags))
        rebalance = batch!=1 and not first and status.startswith('error:')
        if status.startswith('error:'):
            first.setdefault(j,step+1)
            types[j].update(f for f in flags if f.startswith('error:'))
            if not any(f.startswith('error:') for f in flags):
                types[j].add(status)
        if hull and j in first and j not in complex_blocks and contradictory(seen):
            complex_blocks.add(j)
        if not multiple and ((diversity and len(types[j])>1) or complex_blocks):
            multiple = True
            rebalance = True
        if guard and guard.update(j,m,status,records,multiple,step+1,
                                  declared_rejection=bool(search and search.allow_rejection)):
            rebalance = True
        if search and search.update(j, m, status, records, step+1, bool(guard.probes)):
            rebalance = True
        if second and second.update(j, m, status, seen, step+1):
            rebalance = True
        if lookahead>1:
            if rebalance or cost(j)!=previous:
                forecast.clear()
        elif rebalance:
            pending = [priority(i) for _,i in pending]
            heapq.heapify(pending)
        for flag in flags:
            hits.append(dict(block=j,mask=m,signal=flag,complete=False))
        if lookahead==1 and k+1 < 1 << d:
            heapq.heappush(pending,priority(j))
    extra = dict(decision=guard.summary()) if guard else {}
    if second:
        extra['decision'].update(second.summary())
    if search:
        extra['decision'].update(search.summary())
    return dict(trace=trace, hits=hits, per_block=list(map(len,records)), budget=budget,**extra,
                first_errors=first, multiple=multiple, allocation={method:budget})


def sampled(run, rows, count=10, dimension=6, seed=0, budget=None, **options):
    """Use the existing fixture/logic path for 2..8 axes, sample() for larger designs."""
    def policy(observe, designs, d, limit, key):
        n = len(designs)
        if limit is None:
            limit = min(8192, n*min(1 << d,2+d+d*(d-1)//2))
        return sample(observe,n,d,limit,key,**options)
    return adaptive(run,rows,count,dimension,seed,budget,_policy=policy)
