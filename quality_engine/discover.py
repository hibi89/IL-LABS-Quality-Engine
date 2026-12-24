"""Offline candidate invariants. No project schemas, labels or executable expressions."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from itertools import combinations
import json
import re
import unicodedata


def number(v):
    if type(v) not in (int, float, str, Decimal):
        return None
    s = str(v)
    if not re.fullmatch(r'-?(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,12})?', s):
        return None
    return Decimal(s)


def word(v):
    if isinstance(v, str) and len(v) <= 2048 and number(v) is None:
        return ' '.join(unicodedata.normalize('NFC', v).split())
    return None


def unique(v):
    return len(v) == len({json.dumps(x, sort_keys=True, allow_nan=False) for x in v})


def calc(op, a, b):
    with localcontext() as ctx:
        ctx.prec = 64
        return a + b if op == 'sum' else (a*b).to_integral_value(rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Rule:
    kind: str
    fields: tuple
    support: int
    condition: str = ''
    expected: str = ''
    multi_rows: int = 0

    def check(self, row):
        """True for agreement, False for contradiction, None for no evidence."""
        if any(row.get(k) is None for k in self.fields):
            return None
        vals = [row[k] for k in self.fields]
        if self.kind == 'unique':
            return unique(vals[0]) if isinstance(vals[0], list) else None
        if self.kind == 'mapping':
            if word(vals[0]) != self.condition:
                return None
            return word(vals[1]) == self.expected
        nums = list(map(number, vals))
        if None in nums:
            return None
        rhs = nums[2] if len(nums) == 3 else calc('sum', *nums[2:])
        return calc(self.kind, *nums[:2]) == rhs


def discover(records, minimum=6, repeats=3):
    """Learn on trusted clean flat rows only. Missing evidence never proves agreement."""
    if not isinstance(records, (tuple, list)):
        raise ValueError('expected array')
    data = list(records)
    if type(minimum) is not int or type(repeats) is not int or minimum < 3 or repeats < 2:
        raise ValueError('invalid support')
    if not data or not all(isinstance(r, dict) and all(isinstance(k, str) for k in r) for r in data):
        raise ValueError('expected nonempty collection of objects')
    keys = sorted(set().union(*(r.keys() for r in data)))
    if len(keys) > 64 or len(data) > 10000:
        raise ValueError('split wide or long data before discovery')
    rules, columns, texts = [], {}, {}
    for k in keys:
        values = [r.get(k) for r in data]
        present = [x for x in values if x is not None]
        if not present:
            continue
        if all(isinstance(x, list) for x in present):
            active = [x for x in present if x]
            multi = sum(len(x) > 1 for x in active)
            if len(active) >= minimum and all(map(unique, active)):
                # A column of singletons gives very weak evidence. Expose this count.
                rules.append(Rule('unique', (k,), len(active), multi_rows=multi))
        elif all(number(x) is not None for x in present):
            col = {i:number(x) for i,x in enumerate(values) if x is not None}
            if len(col) >= minimum and len(set(col.values())) >= 3:
                columns[k] = col
        elif all(word(x) for x in present) and len(set(present)) > 1:
            texts[k] = list(map(word, values))
    if len(columns) > 24:
        raise ValueError('split numeric columns into smaller blocks')
    if sum(len(x) for x in texts.values()) * len(texts) > 4000000:
        raise ValueError('split text columns into smaller blocks')
    for left, col in texts.items():
        groups = defaultdict(list)
        for i, value in enumerate(col):
            if value:
                groups[value].append(i)
        for value, ids in sorted(groups.items()):
            if len(ids) < repeats:
                continue
            for right, target in texts.items():
                if right == left:
                    continue
                found = {target[i] for i in ids}
                if len(found) == 1 and None not in found:
                    if len(rules) >= 4096:
                        raise ValueError('too many candidates')
                    rules.append(Rule('mapping', (left,right), len(ids), value, found.pop()))
    # Join identical observation vectors on a common availability mask.
    by_mask = defaultdict(dict)
    for name, col in columns.items():
        by_mask[tuple(col)][name] = tuple(col.values())
    for mask, cols in by_mask.items():
        targets = defaultdict(list)
        for name, vec in cols.items():
            targets[vec].append((name,))
        pairs = list(combinations(cols, 2))
        for op in ('sum', 'rounded_product'):
            for a,b in pairs:
                vec = tuple(calc(op,x,y) for x,y in zip(cols[a], cols[b]))
                if len(set(vec)) < 3:
                    continue
                for rhs in targets.get(vec, []):
                    if not {a,b}.intersection(rhs) and (op != 'sum' or len(rhs) == 1):
                        if len(rules) >= 4096:
                            raise ValueError('too many candidates')
                        rules.append(Rule(op, (a,b)+rhs, len(mask)))
                if op == 'sum':
                    targets[vec].append((a,b))
    return tuple(rules)


def audit(rules, row):
    """Return indices for traceability. A signal is advisory, never a release gate."""
    if not isinstance(row, dict):
        raise ValueError('expected object')
    result = {'alerts': [], 'mapping_alerts': [], 'structural_alerts': [], 'weak_list_alerts': [], 'checked': 0, 'skipped': 0}
    for i, rule in enumerate(rules):
        test = rule.check(row)
        if test is None:
            result['skipped'] += 1
        else:
            result['checked'] += 1
            if not test:
                result['alerts'].append(i)
                if rule.kind == 'mapping':
                    result['mapping_alerts'].append(i)
                elif rule.kind == 'unique' and rule.multi_rows < 3:
                    result['weak_list_alerts'].append(i)
                else:
                    result['structural_alerts'].append(i)
    return result
