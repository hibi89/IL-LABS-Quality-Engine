"""Trusted local callbacks and explicit loopback test services. No URL or code from data."""
from dataclasses import dataclass
from http.client import HTTPConnection
from time import perf_counter_ns

from .change_spec import copy_json, integer, scalar, validate, values
from .contracts import canonical, decode_json, digest, keys, label, require


@dataclass(frozen=True)
class Target:
    build: str
    version: str
    call: object
    transport: str = "local"
    port: int | None = None

    def identity(self):
        require(self.transport in ("local", "loopback", "recording") and callable(self.call),
                "invalid test adapter")
        descriptor = dict(build=label(self.build), version=label(self.version), transport=self.transport)
        if self.transport == "loopback":
            descriptor["port"] = integer(self.port, 1024, 65535)
        else:
            require(self.port is None, "port reserved for loopback")
        return descriptor


def loopback(port, build, version, spec, *, allow_actions=False):
    """An explicit testing port with a fixed path and a read-only capability check."""
    integer(port, 1024, 65535)
    require(type(allow_actions) is bool, "invalid write option")
    has_actions = any(f["mode"] == "sequence" for f in spec["flows"])
    require(not has_actions or allow_actions, "sequence requires explicit test action permission")
    scope = dict(protocol="qe-sandbox/1", build=label(build), version=label(version),
                 spec_id=digest(spec), sandbox=True)
    ready = False

    def call(request, timeout_ms):
        nonlocal ready
        probe = request["op"] == "capabilities"
        require(probe or ready, "test endpoint is not ready")
        if not allow_actions:
            require(request["op"] in ("capabilities", "query"), "actions disabled")
        payload = dict(scope=scope, request=request)
        conn = HTTPConnection("127.0.0.1", port, timeout=min(30, timeout_ms / 1000))
        try:
            conn.request("POST", "/qe/v3/test", canonical(payload),
                         {"Content-Type": "application/json", "Connection": "close"})
            r = conn.getresponse()
            require(r.status == 200 and r.getheader("Content-Type", "").split(";")[0].strip()
                    == "application/json", "invalid test response")
            raw = r.read(65537)
            require(len(raw) <= 65536, "oversized test response")
        finally:
            conn.close()
        reply = decode_json(raw)
        keys(reply, ("scope", "request_id", "result"))
        require(canonical(scope) == canonical(reply["scope"]) and reply["request_id"] == digest(payload),
                "mismatched test response")
        if probe:
            ready = canonical(reply["result"]) == canonical({"ready": True})
        return reply["result"]

    return Target(build, version, call, "loopback", port)


def from_recording(spec, data):
    """Offline, two separately supplied trials per case. Missing samples stay unknown."""
    data = copy_json(data)
    keys(data, ("schema", "spec_id", "build", "adapter_version", "rows"))
    require(data["schema"] == "qe-recording/1" and data["spec_id"] == digest(spec),
            "recording does not match project")
    cases = validate(spec)
    rows = data["rows"]
    require(type(rows) is dict and rows.keys() <= cases.keys(), "unexpected recorded case")
    for cid, trials in rows.items():
        require(type(trials) is list and len(trials) <= 2, "invalid trial count")
        for sample in trials:
            require(type(sample) is list and len(sample) <= cases[cid].cost, "wrong trial length")

    def lookup(job, timeout_ms):
        return rows[job["case"]][job["attempt"]][job["position"]]

    label(data["adapter_version"])
    return Target(label(data["build"]), digest(data), lookup, "recording")


def operations(spec, case, transport):
    before = [dict(op="capabilities")] if transport == "loopback" else []
    base = dict(flow=case.flow, case=case.id, inputs=values(spec, case))
    if not case.sequence:
        return before + [dict(base, op="query")]
    return before + [dict(base, op="reset"),
            *(dict(base, op="action", name=step, index=i) for i, step in enumerate(case.steps)),
            dict(base, op="read")]


def project_output(op, reply, flow):
    """There is no raw output or exception string in the persistent journal."""
    if op == "capabilities":
        require(canonical(reply) == canonical({"ready": True}), "missing test capability")
        return dict(ready=True)
    if op == "reset":
        require(canonical(reply) == canonical(flow["initial"]), "unexpected initial state")
        return copy_json(reply)
    if op == "action":
        require(type(reply) is dict and not reply, "expected empty acknowledgement")
        return {}
    require(type(reply) is dict, "invalid observation")
    return {k: scalar(reply[k]) for k in flow["fields"]}


def observe(target, requests, flow, remaining_ns):
    """One indivisible, fresh trial. Never resume mid-sequence or retry a write implicitly."""
    start = perf_counter_ns()
    count = 0
    result = None
    status = "ok"
    for n, request in enumerate(requests):
        left = remaining_ns - (perf_counter_ns() - start)
        if n and left <= 0:
            status = "timeout"
            break
        count += 1
        try:
            reply = target.call(copy_json(request), max(1, left // 1_000_000))
            result = project_output(request["op"], reply, flow)
        except TimeoutError:
            status = "timeout"
            break
        except Exception:
            status = "reset_failed" if request["op"] == "reset" else "unavailable"
            break
        if perf_counter_ns() - start >= remaining_ns:
            status = "timeout"
            break
    return dict(calls=count, status=status, value=result if status == "ok" else None)


def validate_observation(reply, requests, flow):
    keys(reply, ("calls", "status", "value"))
    count = integer(reply["calls"], 1, len(requests))
    if reply["status"] == "ok":
        require(count == len(requests), "truncated observation")
        safe = project_output(requests[-1]["op"], reply["value"], flow)
        require(canonical(reply["value"]) == canonical(safe), "unexpected observation fields")
    else:
        require(reply["status"] in ("timeout", "unavailable", "reset_failed")
                and reply["value"] is None, "unknown response")
        if reply["status"] == "reset_failed":
            require(requests[count-1]["op"] == "reset", "invalid reset trace")
