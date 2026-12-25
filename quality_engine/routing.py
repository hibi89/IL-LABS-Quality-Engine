"""Opt-in paid routing. Only past statuses and equality of output signatures are used."""
from copy import deepcopy
from random import Random

from .contracts import require
from .coverage_screen import screen


class _Router:
    def __init__(self,d,seed,boundary,rare,second):
        self.d,self.seed = d,seed
        self.boundary,self.rare,self.second = boundary,rare,second
        self.samples = {}
        self.checking = set()
        self.checked = set()
        self.isolated = set()
        self.done = set()
        self.active = None

    def update(self,j,m,status,summary,queue,used):
        if not self.boundary or self.d<4 or j in self.done:
            return
        if j in self.checking and m==0:
            self.checked.add(j)
        if status!="ok":
            self.done.add(j)
            self.samples.pop(j,None)
            return
        if j in self.checking:
            self.done.add(j)
            original = self.samples.pop(j)
            if m==0 and summary!=original:
                self.isolated.add(j)
                axes = Random(self.seed+4999*(j+1)).sample(range(self.d),self.d)
                queue.extendleft(1<<i for i in axes if 1<<i not in used)
            return
        if len(used)==1:
            self.samples[j] = deepcopy(summary)
        elif summary!=self.samples[j] or m==0:
            self.done.add(j)
            self.samples.pop(j)
        elif len(used)==3:
            # Test the baseline early only on a persistent response plateau.
            self.checking.add(j)
            queue.appendleft(0)

    def allocate(self,choices,phase,used,errors,partial,sparse):
        if not self.rare or not sparse or partial or len(used)<5 or not any(errors):
            return choices,phase
        size = 1<<self.d
        # Evidence against the assumption of one easy fault in every block.
        empty = any(len(u)==size and not e for u,e in zip(used,errors))
        if self.second and empty and not any(len(e)>1 for e in errors):
            possible = [i for i,e in enumerate(errors) if len(e)==1 and len(used[i])<size]
            if possible:
                return [max(possible,key=lambda i:len(used[i]))],"second_search"
        # A confirmed pair is a reason to resume distributed contrast checks.
        if any(len(e)>1 for e in errors):
            return choices,phase
        available = [i for i,e in enumerate(errors) if not e and len(used[i])<size]
        if not available:
            return choices,phase
        if self.active not in available:
            self.active = max(available,key=lambda i:len(used[i]))
        return [self.active],"deep_search"


def route(observe,n,d,budget,seed=0,*,boundary=True,rare=True,second=True):
    """Choose within a fixed screen budget. No reference answers or product identifiers."""
    require(all(type(x) is bool for x in (boundary,rare,second)),"invalid routing flags")
    router = _Router(d,seed,boundary,rare,second)
    result = screen(observe,n,d,budget,seed,_router=router)
    result["decision"].update(policy="auto",baseline_checks=sorted(router.checked),
        isolated_blocks=sorted(router.isolated),deep_calls=result["allocation"].get("deep_search",0),
        second_calls=result["allocation"].get("second_search",0))
    return result
