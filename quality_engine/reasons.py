"""Strict, versioned decision explanations. No fuzzy matches or execution of input."""
from unicodedata import normalize

from .contracts import keys, require


def normalized(text):
    if type(text) is not str or len(text) > 2048:
        return ""
    return " ".join(normalize("NFC", text).split())


def compile_policy(policy):
    keys(policy, ["allow"], ["incompatible"])
    groups = {}
    seen = set()
    for name in ("allow", "incompatible"):
        entries = policy.get(name, [])
        require(type(entries) is list and len(entries) <= 128, "invalid reason list")
        forms = [normalized(item) for item in entries]
        require(all(forms) and len(set(forms)) == len(forms) and not seen.intersection(forms),
                "empty, ambiguous or duplicate reason")
        seen.update(forms)
        groups[name] = forms
    require(groups["allow"], "at least one accepted reason required")
    return groups


def reason_issues(policy, expected, actual):
    if type(actual) is not dict or set(actual) - {"decision", "reason"}:
        return ["invalid_decision"]
    issues = [] if actual.get("decision") == expected else ["wrong_decision"]
    reason = normalized(actual.get("reason"))
    if not reason:
        issues.append("invalid_reason")
    elif reason in policy["incompatible"]:
        issues.append("incompatible_reason")
    elif reason not in policy["allow"]:
        issues.append("unverified_reason")
    return issues
