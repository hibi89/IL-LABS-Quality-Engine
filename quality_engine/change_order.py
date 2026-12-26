"""Small deterministic coverage templates, independent of product labels."""
from functools import lru_cache
from math import comb
from random import Random

from .adaptive import _patterns
from .contracts import require


@lru_cache(maxsize=14)
def _template(d, directional):
    """Greedily cover previously unseen 2..5-axis conditions.

    In neutral mode each width gets the same total weight and both bit values
    matter equally. In enabled mode a changed switch contributes twice the
    weight of an unchanged one, with additional mass on three-on/one-off
    conditions. This is a declared risk preference, never an inferred oracle.
    """
    layers = []
    for width in range(2, min(d, 5) + 1):
        table = _patterns(d, width)
        groups = comb(d, width)
        if not directional:
            layers.append((table, round(1_000_000 / (groups << width))))
            continue
        for active in range(width + 1):
            subset = sum(1 << x for x in range(1 << width) if x.bit_count() == active)
            locations = sum(subset << (i << width) for i in range(groups))
            mass = (width + active) / (groups * width * (1 << (width - 1)))
            if width == 4 and active == 3:
                mass += 2 / groups
            layers.append((tuple(value & locations for value in table), round(1_000_000 * mass)))
    used = [0] * len(layers)
    remaining = list(range(1 << d))
    Random(921).shuffle(remaining)
    order = []
    while remaining:
        def gain(mask):
            return sum(weight * (table[mask] & ~seen).bit_count()
                       for (table, weight), seen in zip(layers, used))

        m = max(remaining, key=gain)
        if not gain(m):
            break
        remaining.remove(m)
        order.append(m)
        for i, (table, _) in enumerate(layers):
            used[i] |= table[m]
    return tuple(order + remaining)


def flag_order(d, seed, emphasis="neutral"):
    require(type(d) is int and 2 <= d <= 8 and type(seed) is int, "invalid switch design")
    require(emphasis in ("neutral", "enabled", "disabled"), "unknown switch emphasis")
    rng = Random(seed)
    permutation = rng.sample(range(d), d)
    flip = (1 << d) - 1 if emphasis == "disabled" else 0
    # A global complement removes arbitrary polarity bias in equal-gain ties.
    if emphasis == "neutral" and rng.randrange(2):
        flip = (1 << d) - 1
    transform = [flip]
    for bit in permutation:
        transform.extend([m ^ (1 << bit) for m in transform])
    return tuple(transform[m] for m in _template(d, emphasis != "neutral"))
