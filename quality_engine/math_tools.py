"""Geometric diagnostics. They do not authorize changes."""
import math

from .contracts import require


def cosine(a, b):
    require(len(a) == len(b) and a, "non-empty vectors of equal length required")
    norm = math.hypot(*a) * math.hypot(*b)
    if not norm:
        return None
    return max(-1.0, min(1.0, math.fsum(x * y for x, y in zip(a, b)) / norm))


def angle(a, b):
    value = cosine(a, b)
    return None if value is None else math.degrees(math.acos(value))


def trajectory(points, target):
    """All axes on the same scale. Unmeasured revisions break the path."""
    if not points or any(p is None for p in points):
        return {"state": "INCOMPLETE", "efficiency": None}
    require(target and all(len(p) == len(target) for p in points), "axis mismatch")
    distances = [math.dist(p, target) for p in points]
    if len(points) == 1:
        return {"state": "BASELINE", "distance": distances[0], "efficiency": None}
    steps = [[y - x for x, y in zip(a, b)] for a, b in zip(points, points[1:])]
    path = math.fsum(math.hypot(*step) for step in steps)
    last = steps[-1]
    toward = [t - v for t, v in zip(target, points[-2])]
    gain = distances[-2] - distances[-1]
    state = ("AT_TARGET" if not distances[-1] else "STALLED" if not any(last)
             else "AWAY" if gain < 0 else "CLOSER" if gain > 0 else "LATERAL")
    return {"state": state, "distance": distances[-1], "gain": gain,
            "net_gain": distances[0] - distances[-1], "path": path,
            "efficiency": min(1.0, math.dist(points[0], points[-1]) / path) if path else None,
            "goal_angle_deg": angle(last, toward),
            "turn_deg": angle(steps[-2], last) if len(steps) > 1 else None,
            "revisited_vector": points[-1] in points[:-2] and any(last)}


def motion(intervals):
    """One normalized cycloidal displacement with analytic time derivatives."""
    require(type(intervals) is int and 2 <= intervals <= 10000, "use 2..10000 intervals")
    for i in range(intervals + 1):
        u = i / intervals
        a = math.tau * u
        s = math.sin(a) if i not in (0, intervals) else 0.0
        yield (u, u - s / math.tau, 1 - math.cos(a), math.tau * s)
