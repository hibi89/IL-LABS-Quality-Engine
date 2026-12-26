"""Compile stable prior event streams and count bands, independently of answers."""
from types import MappingProxyType

from ..change_adapter import Target
from ..change_select import independent
from ..change_spec import copy_json, integer, names, validate, validate_rules
from ..contracts import digest, keys, require
from .planner import domain
from .sensor import Paths


def signature(events, counts):
    """Use ordered names, and only zero/one/many for each observed collection."""
    trace = Paths._key(events)
    require(type(counts) is dict, "counts must be named")
    names(list(counts), 0, 16)
    return trace, tuple((name, min(2, integer(counts[name], 0, 2**53-1)))
                        for name in sorted(counts))


class Catalog:
    """Build from approved reference traces, never from the candidate's reported verdict."""

    def __init__(self, spec, samples):
        cases = validate(spec)
        require(len(spec["flows"]) == 1 and "route" in spec["flows"][0]["fields"],
                "one instrumented flow required")
        require(type(samples) is dict and samples.keys() == cases.keys(), "incomplete catalog")
        shapes = {}
        columns = None
        for cid, case in cases.items():
            trials = samples[cid]
            require(type(trials) is list and len(trials) == 2, "two reference traces required")
            observed = []
            for item in trials:
                keys(item, ("events", "counts"))
                observed.append(signature(item["events"], item["counts"]))
            require(observed[0] == observed[1], "unstable reference profile")
            fields = tuple(k for k, _ in observed[0][1])
            if columns is None:
                columns = fields
            require(columns == fields, "inconsistent dimensions")
            shapes[case.mask] = observed[0]
        self._columns = columns
        self._codes = MappingProxyType({key: i for i, key in enumerate(sorted(set(shapes.values())))})
        self._spec = copy_json(spec)
        self._shape = tuple(self._codes.get(shapes.get(mask))
                            for mask in range(1 << len(spec["axes"])))
        self._tag = digest(["qe-path-catalog/1", spec, shapes])

    @property
    def identity(self):
        return self._tag

    def observe(self, events, counts, values):
        key = signature(events, counts)
        require(tuple(k for k, _ in key[1]) == self._columns, "missing collection observation")
        require(type(values) is dict and values and "route" not in values, "unexpected route input")
        return dict(values, route=self._codes.get(key, -1))

    def target(self, build, adapter_version, callback):
        """Only trusted local Python. Query/read must return events, counts, outcomes."""
        def invoke(job, ms):
            raw = callback(job, ms)
            if job["op"] in ("query", "read"):
                events, counts, values = raw
                return self.observe(events, counts, values)
            return raw
        return Target(build, self.identity + "-" + digest(adapter_version)[:15], invoke)

    def request(self, budget, nodes=10000):
        spec = self._spec
        cases = validate(spec)
        controls = spec["mandatory"] + independent(cases, spec["mandatory"], 1, 0)
        request = dict(schema="qe-routes/1", project=spec["project"], flow=spec["flows"][0]["id"],
                       axes=spec["axes"][:], routes=list(self._shape), required=list(self._codes.values()),
                       fixed=[cases[cid].mask for cid in controls], pair_scope="suite",
                       budget=budget, nodes=nodes, catalog=self.identity)
        domain(request)
        return request

    def rules(self, oracle):
        """Attach only the path assertion. Every business outcome needs its own trusted rule."""
        result = copy_json(oracle)
        validate_rules(self._spec, result)
        flow = self._spec["flows"][0]
        require({r["field"] for r in result["rules"]} == set(flow["fields"])-{"route"},
                "supply all outcome rules separately")
        result["rules"].append(dict(id="profile-" + self.identity[:32], flow=flow["id"],
                                    field="route", expected=list(self._shape)))
        result["version"] = digest([result["version"], self.identity])
        validate_rules(self._spec, result)
        return result
