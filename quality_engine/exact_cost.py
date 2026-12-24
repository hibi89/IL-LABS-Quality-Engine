"""Exact planning costs for independent, uninformative, single-point failures."""
from fractions import Fraction
from functools import lru_cache

from .contracts import require


@lru_cache(4,typed=True)
def curve(blocks, width):
    """Return integer numerators for mean recall and probability of reaching 95%.
    width is the number of candidates per block, not the count of binary axes.
    No labels or empirical outcome tables are inputs to the calculation.
    """
    require(type(blocks) is int and type(width) is int and 1<=blocks<=64
            and 1<=width<=4096 and blocks*width<=32768,'unsupported cost domain')
    total = blocks*width
    denominator = width**blocks
    expected = [0]*(1+total)
    reached = [0]*(1+total)
    successes = (95*blocks+99)//100
    pmf = [1]
    for k in range(1,blocks+1):
        # Convolution of discrete uniform ranks using a rolling window.
        ways = [0]*(k*width+1)
        rolling = cumulative = 0
        scale = width**(blocks-k)
        for q in range(1,total+1):
            if q<len(ways):
                if q<=len(pmf):
                    rolling += pmf[q-1]
                if q>width:
                    rolling -= pmf[q-1-width]
                ways[q] = rolling
                cumulative += rolling
            partial = cumulative*scale
            expected[q] += partial
            if k==successes:
                reached[q] = partial
        pmf = ways
    return tuple(expected),tuple(reached),denominator


def exact_cost(blocks, width, queries):
    """Expected coverage and the chance of meeting a 95% threshold in one run."""
    expected,reached,denominator = curve(blocks,width)
    require(type(queries) is int and 0<=queries<len(expected),'out of range cost')
    def threshold(values,scale):
        return next(q for q,value in enumerate(values) if 100*value>=95*scale)
    return dict(recall=Fraction(expected[queries],blocks*denominator),
                chance=Fraction(reached[queries],denominator),
                mean95=threshold(expected,blocks*denominator),
                chance95=threshold(reached,denominator))
