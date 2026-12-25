"""Optional multi-block probes based solely on past observations.

A mask is a set of changed coordinates. There is no access here to expected
values, unseen outputs, fault counts or labels used by evaluation.
"""
from collections import Counter, deque
from functools import lru_cache
from random import Random

from .adaptive import _patterns, adaptive
from .contracts import require


@lru_cache(maxsize=16)
def _template(d, middle):
    """Greedy pair/triple/quadruple gains, starting from two complementary controls."""
    patterns = tuple(_patterns(d,width) for width in range(2,min(4,d)+1))
    full = (1 << d)-1
    chosen = [full,0]
    used = [p[0]|p[full] for p in patterns]
    rest = list(range(1,full))
    Random(1267526).shuffle(rest)
    # Balanced rows first is an explicit prior, not an estimate of the hidden fault.
    layers = sorted({abs(2*m.bit_count()-d) for m in rest}) if middle else [None]
    for layer in layers:
        pool = [m for m in rest if layer is None or abs(2*m.bit_count()-d)==layer]
        while pool:
            if all(cover.bit_count()==p[0].bit_count()*(1<<k)
                   for k,(p,cover) in enumerate(zip(patterns,used),2)):
                chosen.extend(pool)
                break
            def gain(m):
                return tuple((p[m] & ~cover).bit_count() for p,cover in zip(patterns,used))
            best = max(pool,key=gain)
            pool.remove(best)
            chosen.append(best)
            for i,p in enumerate(patterns):
                used[i] |= p[best]
    # The caller trains on the original row. Recheck it at the end of the
    # first panel, leaving the panel's set of patterns unchanged.
    chosen.insert(min(7,full),chosen.pop(1))
    return tuple(chosen)


def order(d, seed, *, middle=True, flip=False):
    require(type(d) is int and 2 <= d <= 8 and type(seed) is int, "invalid screen coordinates")
    require(type(middle) is bool and type(flip) is bool, "invalid screen option")
    rng = Random(seed)
    columns = rng.sample(range(d),d)
    transform = [rng.randrange(1<<d) if flip else 0]
    for bit in columns:
        transform.extend([m^(1<<bit) for m in transform])
    return tuple(transform[m] for m in _template(d,middle))


def screen(observe, n, d, budget, seed=0, *, middle=True, flip=False,
           reallocate=True, contrasts=True, revisit=True, finish=True, diverse=True,
           _router=None):
    """Run exactly budget distinct screen calls. Training and replay are separate."""
    require(type(n) is int and 1<=n<=500 and type(d) is int and 2<=d<=8,
            "expected 1..500 blocks and 2..8 axes")
    size = 1<<d
    require(type(budget) is int and 1<=budget<=min(n*size,8192) and type(seed) is int,
            "invalid budget or seed")
    require(all(type(v) is bool for v in (middle,flip,reallocate,contrasts,revisit,finish,diverse)),
            "invalid screen option")
    orders = [deque(order(d,seed+i,middle=middle,flip=flip)) for i in range(n)]
    used = [set() for _ in range(n)]
    errors = [[] for _ in range(n)]
    kinds = [set() for _ in range(n)]
    partial = set()
    multiple = False
    pending = deque()
    counts = Counter()
    trace, hits, first = [],[],{}
    touched = set()
    sparse = False
    threshold = min(size,4)*n
    for step in range(budget):
        if reallocate and step == threshold:
            sparse = len(first) <= n//4
        if sparse and len(first)>n//4:
            sparse = False
            pending.clear()
        if sparse and contrasts:
            for j in first:
                if j in touched:
                    continue
                touched.add(j)
                axes = Random(seed+4999*(j+1)).sample(range(d),d)
                for shift in [size-1]+[1<<axis for axis in axes]:
                    pending.append((j,errors[j][0]^shift))
        while pending and (pending[0][1] in used[pending[0][0]] or len(errors[pending[0][0]])>1):
            pending.popleft()
        if pending:
            j,m = pending.popleft()
            phase = "contrast"
        else:
            live = [i for i in range(n) if len(used[i])<size]
            unhit = [i for i in live if not errors[i]]
            focus = [i for i in live if len(errors[i])==1]
            if not reallocate or step<n:
                choices,phase = live,"spread"
            elif not unhit:
                fewest = min(len(kinds[i]) for i in live)
                if diverse and multiple:
                    choices = [i for i in live if len(kinds[i])==fewest]
                    phase = "distinct"
                else:
                    choices,phase = live,"spread"
            elif sparse and revisit and focus and step%5==0:
                choices,phase = focus,"revisit"
            elif finish and not sparse and not partial and min(len(used[i]) for i in unhit)>=2*d:
                choices,phase = [max(unhit,key=lambda i:len(used[i]))],"finish"
            else:
                choices,phase = unhit,"unseen"
            if _router is not None:
                choices,phase = _router.allocate(choices,phase,used,errors,partial,sparse)
            j = min(choices,key=lambda i:len(used[i]))
            while orders[j][0] in used[j]:
                orders[j].popleft()
            m = orders[j].popleft()
        used[j].add(m)
        status, signals, summary = observe(j,m)
        require(type(status) is str and status and not isinstance(signals,(str,bytes)),
                "invalid screen observation")
        signals = tuple(signals)
        require(all(type(s) is str and s for s in signals), "invalid signal")
        if status.startswith("error:"):
            first.setdefault(j,step+1)
            errors[j].append(m)
            kinds[j].add(status)
            kinds[j].update(f for f in signals if f.startswith("error:"))
            multiple |= len(kinds[j])>1
        elif status != "ok":
            partial.add(j)
        if _router is not None:
            _router.update(j,m,status,summary,orders[j],used[j])
        for signal in signals:
            hits.append(dict(block=j,mask=m,signal=signal,complete=False))
        counts[phase] += 1
        trace.append((j,m,phase,status,signals))
    return dict(trace=trace,hits=hits,per_block=list(map(len,used)),budget=budget,
                allocation=dict(counts),first_errors=first,
                decision=dict(contrasts=counts["contrast"],revisits=counts["revisit"],
                              sparse=sparse,blocks_with_error=len(first),multiple=multiple,
                              incomplete_blocks=len(partial)))


def run_blocks(run, rows, count=10, dimension=6, seed=0, budget=None):
    """Same local adapter and baseline training as adaptive(), without changing its default."""
    def policy(observe, designs, d, limit, key):
        n = len(designs)
        if limit is None:
            limit = min(8192,n*min(1<<d,2+d+d*(d-1)//2))
        return screen(observe,n,d,limit,key)
    return adaptive(run,rows,count,dimension,seed,budget,_policy=policy)
