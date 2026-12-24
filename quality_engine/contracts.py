"""Strict JSON boundaries. Inputs are data, never code or filesystem paths."""
import hashlib
import json
import math
import re
from pathlib import Path


class Invalid(ValueError):
    """An input cannot be interpreted unambiguously."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def keys(obj, required, optional=()):
    require(type(obj) is dict, "expected JSON object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    require(not missing, f"missing fields: {sorted(missing)}")
    require(not extra, f"unexpected fields: {sorted(extra)}")


def label(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value),
            "use 1 to 80 characters from A-Z, a-z, 0-9, dot, underscore or dash for IDs")
    return value


def number(value, low=0, high=1_000_000):
    require(type(value) in (float, int) and low <= value <= high and math.isfinite(value),
            f"expected finite number between {low} and {high}")
    return value


def obj_pairs(pairs):
    result = {}
    for key, val in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = val
    return result


def _reject(token):
    raise Invalid(f"non-finite number {token}")


def read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(16_000_001)
    return decode_json(raw)


def decode_json(raw):
    require(type(raw) is bytes and len(raw) <= 16_000_000, "expected up to 16 MB of JSON bytes")
    result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=obj_pairs, parse_constant=_reject)
    canonical(result)  # also rejects overflow (e.g. 1e500) and unpaired surrogates
    return result


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def pretty(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
