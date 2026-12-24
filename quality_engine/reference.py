"""Evaluate a sealed, finite set of exact examples. No product code is loaded here."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType
import re

from .contracts import canonical, decode_json, digest, keys, label, require


@dataclass(frozen=True)
class Decision:
    verdict: str
    reason: str
    rules: tuple = ()
    sources: tuple = ()

    def __bool__(self):
        raise TypeError('inspect verdict explicitly, including HOLD and UNASSESSED')

    def record(self):
        return dict(verdict=self.verdict, reason=self.reason,
                    rules=list(self.rules), sources=list(self.sources))


def _key(index, data):
    require(type(index) is int and 0 <= index < 8192, 'invalid reference index')
    return index, digest(data)


def _resolve(claims, documents):
    # All sources required by an assertion must be present. No majority voting.
    names = tuple(sorted({name for row in claims for name in row['sources']}))
    states = {documents[key]['state'] for key in names}
    expected = {digest(row['expect']) for row in claims if 'expect' in row}
    rules = tuple(sorted({row['rule'] for row in claims}))
    require(len(rules) <= 16, 'too many rules for one input')
    holds = any(row['kind']=='hold' for row in claims)
    values = any(row['kind'] in ('example','derived') for row in claims)
    if 'CHANGED' in states:
        decision = Decision('HOLD', 'changed_source', sources=names)
    elif len(expected) > 1 or (holds and values):
        decision = Decision('HOLD', 'conflict', sources=names)
    elif 'MISSING' in states:
        decision = Decision('UNASSESSED', 'missing_source', sources=names)
    elif any(row['kind'] == 'unresolved' for row in claims):
        decision = Decision('UNASSESSED', 'unresolved', sources=names)
    elif holds:
        decision = Decision('HOLD', 'expected_hold', sources=names)
    else:
        kind = 'example' if any(row['kind'] == 'example' for row in claims) else 'derived'
        decision = Decision('PASS', kind, sources=names)
    return decision, rules, next(iter(expected)) if len(expected) == 1 else None


@dataclass(frozen=True, init=False)
class Reference:
    """An immutable evaluator. The descriptor contains no answers or document text."""
    _description: bytes
    _cases: object

    def __init__(self, manifest, materials):
        # Copy and validate before retaining the answers as typed JSON fingerprints.
        body = decode_json(canonical(manifest))
        keys(body, ('schema', 'id', 'sources', 'cases'))
        require(type(body['schema']) is int and body['schema'] in (1,2), 'unsupported reference')
        kinds = ('example','derived','unresolved') + (('hold',) if body['schema']==2 else ())
        label(body['id'])
        require(type(materials) is dict and type(body['sources']) is dict
                and 1 <= len(body['sources']) <= 32, 'expected 1..32 sources')
        require(materials.keys() <= body['sources'].keys(), 'undeclared material')
        documents = {}
        for name, expected in sorted(body['sources'].items()):
            label(name)
            require(type(expected) is str and re.fullmatch('[a-f0-9]{64}', expected),
                    'invalid document digest')
            present = name in materials
            raw = materials.get(name, b'')
            require(type(raw) is bytes and (not present or 0 < len(raw) <= 16_000_000),
                    'expected nonempty document bytes up to 16 MB')
            actual = sha256(raw).hexdigest() if present else None
            state = 'MISSING' if not present else 'MATCH' if actual == expected else 'CHANGED'
            documents[name] = dict(expected=expected, actual=actual, state=state)
        require(type(body['cases']) is list and 1 <= len(body['cases']) <= 8192,
                'expected 1..8192 reference assertions')
        grouped = {}
        for row in body['cases']:
            keys(row, ('index', 'input', 'rule', 'kind', 'sources'), ('expect',))
            label(row['rule'])
            require(row['kind'] in kinds
                    and ('expect' in row) == (row['kind'] != 'unresolved'), 'invalid assertion')
            sources = row['sources']
            require(type(sources) is list and 1 <= len(sources) <= len(documents)
                    and all(label(key) in documents for key in sources)
                    and len(sources) == len(set(sources)), 'invalid source references')
            grouped.setdefault(_key(row['index'], row['input']), []).append(row)
        resolved = {k: _resolve(rows, documents) for k, rows in grouped.items()}
        counts = Counter(row[0].reason for row in resolved.values())
        descriptor = dict(id=body['id'], manifest_id=digest(body), sources=documents,
                          points=len(resolved), assertions=len(body['cases']), scope=dict(counts))
        object.__setattr__(self, '_cases', MappingProxyType(resolved))
        object.__setattr__(self, '_description', canonical(descriptor))

    def describe(self):
        return decode_json(self._description)

    @property
    def version(self):
        return sha256(self._description).hexdigest()

    def __call__(self, index, data, observed):
        row = self._cases.get(_key(index, data))
        if row is None:
            return Decision('UNASSESSED', 'outside_scope')
        decision, rules, expected = row
        if decision.verdict != 'PASS' and decision.reason!='expected_hold':
            return decision
        if digest(observed) == expected:
            return decision
        reason = 'missed_hold' if decision.reason=='expected_hold' else decision.reason
        return Decision('FAIL', reason, rules, decision.sources)

    def review(self, observations):
        """Exhaustive evidence reconciliation. An absent row is not an observed null."""
        keys(observations, ('schema', 'reference_id', 'revision', 'rows'))
        require(type(observations['schema']) is int and observations['schema'] == 1,
                'unsupported observations')
        require(observations['reference_id'] == self.describe()['manifest_id'],
                'observations belong to another reference')
        revision = label(observations['revision'])
        rows = observations['rows']
        require(type(rows) is list and len(rows) <= 8192, 'expected up to 8192 observations')
        seen = set()
        results = []
        for row in rows:
            keys(row, ('index', 'input'), ('value', 'error'))
            require(('value' in row) != ('error' in row), 'provide value or error')
            key = _key(row['index'], row['input'])
            require(key not in seen, 'duplicate observation')
            seen.add(key)
            if 'value' in row:
                decision = self(row['index'], row['input'], row['value'])
            else:
                error = row['error']
                require(error in ('unavailable', 'rejected', 'crash', 'timeout'), 'invalid error')
                status = {'unavailable': 'NOT_RUN', 'rejected': 'REJECTED'}.get(error, 'HOLD')
                decision = Decision(status, error)
            results.append(dict(index=key[0], input_id=key[1], observation_id=digest(row),
                                **decision.record()))
        for index, token in sorted(self._cases.keys() - seen):
            results.append(dict(index=index, input_id=token, observation_id=None,
                                **Decision('NOT_RUN', 'missing_observation').record()))
        counts = Counter(row['verdict'] for row in results)
        return dict(schema=1, reference=self.describe(), revision=revision,
                    evidence_id=digest(observations), counts=dict(counts), cases=results,
                    status='OBSERVED_PASS' if set(counts) == {'PASS'} else 'HOLD',
                    release='NOT_AUTHORIZED', independent='NOT_RUN')
