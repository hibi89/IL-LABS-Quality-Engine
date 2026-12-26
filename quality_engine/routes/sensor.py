"""Map observed event streams into stable codes without persisting raw events."""
from ..contracts import label, require


class Paths:
    """Exact sequence checks. Unknown paths map to -1 and absent traces remain missing."""

    def __init__(self, catalog):
        require(type(catalog) is list and 1 <= len(catalog) <= 256, "invalid catalog")
        self._codes = {self._key(seq): index for index, seq in enumerate(catalog)}
        require(len(self._codes) == len(catalog), "duplicate trace")

    @staticmethod
    def _key(events):
        require(type(events) is list and 1 <= len(events) <= 64, "missing or oversized trace")
        return tuple(label(event) for event in events)

    def observe(self, events, outcomes):
        require(type(outcomes) is dict and outcomes and "route" not in outcomes,
                "separate outcome measurements required")
        return dict(outcomes, route=self._codes.get(self._key(events), -1))
