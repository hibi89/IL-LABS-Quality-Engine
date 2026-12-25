"""Compare a restored point, the live store and the publication boundary.

All file access belongs to a trusted local adapter. This module inspects finite
state projections only, including when a previous operation was interrupted.
"""
from collections import Counter
import re

from .contracts import canonical,decode_json,digest,keys,label,require


BOUNDARIES = ('normal','before','after')


def _token(v):
    require(type(v) is str and re.fullmatch('[0-9a-f]{64}',v),'expected a SHA-256 identifier')
    return v


def _object(body):
    data = canonical(body)
    clean = decode_json(data)
    require(clean==body,'expected JSON objects with string keys')
    return clean


def _fields(data):
    require(type(data) is dict and 1<=len(data)<=64,'expected 1..64 projected fields')
    return {label(k):digest(v) for k,v in data.items()}


def _view(value):
    keys(value,('point','meta','rows','complete'))
    require(type(value['complete']) is bool,'expected a complete read indicator')
    rows = value['rows']
    require(type(rows) is list and len(rows)<=8192,'expected at most 8192 rows per store')
    fields = {}
    duplicates = set()
    for row in rows:
        keys(row,('key','values'))
        require(type(row['key']) in (str,int,list) and row['key'] not in ('',[]),
                'expected a stable row key')
        k = digest(row['key'])
        if k in fields:
            duplicates.add(k)
        fields[k] = _fields(row['values'])
    return dict(point=_token(value['point']),meta=_fields(value['meta']),rows=fields,
                complete=value['complete']),duplicates


def _changed(expected,observed):
    return sorted(k for k in expected.keys()|observed.keys() if expected.get(k)!=observed.get(k))


def _diff(expected,observed):
    actual,duplicates = _view(observed)
    left,right = expected['rows'],actual['rows']
    changed = []
    fields = Counter()
    for key in sorted(left.keys()&right.keys()):
        delta = _changed(left[key],right[key])
        if delta:
            fields.update(delta)
            changed.append(dict(key=key,fields=[digest(k) for k in delta]))
    missing,extra = sorted(left.keys()-right.keys()),sorted(right.keys()-left.keys())
    metadata = _changed(expected['meta'],actual['meta'])
    point = expected['point']==actual['point']
    return dict(match=actual['complete'] and point and not any((duplicates,changed,missing,extra,metadata)),
                same_point=point,complete=actual['complete'],
                expected=len(left),observed=len(observed['rows']),duplicates=sorted(duplicates),
                missing=missing,extra=extra,changed=len(changed),field_counts={digest(k):v for k,v
                    in sorted(fields.items())},differences=changed[:16],truncated=len(changed)>16,
                metadata=[digest(k) for k in metadata],expected_id=digest(expected),
                observed_id=digest([actual,sorted(duplicates)]) if duplicates else digest(actual))


class Publication:
    """Freeze a complete independent expectation before calling the restore adapter."""
    def __init__(self,spec):
        spec = _object(spec)
        keys(spec,('schema','id','boundary','backup','source','copy'))
        require(type(spec['schema']) is int and spec['schema']==1 and spec['boundary'] in BOUNDARIES,
                'invalid publication contract')
        self.id = label(spec['id'])
        self.boundary = spec['boundary']
        self.backup = _token(spec['backup'])
        self._source,ds = _view(spec['source'])
        self._copy,dc = _view(spec['copy'])
        require(not ds and not dc,'duplicate key in reference state')
        require(self._source['complete'] and self._copy['complete'],'incomplete reference state')
        self.version = digest(spec)
        self._seal = self._identity()

    def _identity(self):
        return digest([self.id,self.version,self.boundary,self.backup,self._source,self._copy])

    def describe(self):
        require(self._seal==self._identity(),'publication specification changed')
        return dict(id=self.id,plan_id=self.version,boundary=self.boundary,
                    source_rows=len(self._source['rows']),copy_rows=len(self._copy['rows']))

    def review(self,evidence):
        descriptor = self.describe()
        e = _object(evidence)
        keys(e,('schema','plan_id','boundary','backup','staged','published','source','copy'))
        require(type(e['schema']) is int and e['schema']==1 and e['plan_id']==self.version,
                'different publication plan')
        require(e['boundary'] in (None,*BOUNDARIES) and all(
            value is None or type(value) is bool for value in (e['staged'],e['published'])),
            'invalid boundary observation')
        if e['backup'] is not None:
            _token(e['backup'])
        source = _diff(self._source,e['source']) if e['source'] is not None else None
        restored = _diff(self._copy,e['copy']) if e['copy'] is not None else None
        incomplete,failures = [],[]
        before = self.boundary=='before'
        if self.boundary!=e['boundary']:
            incomplete.append('unconfirmed_boundary')
        for k,expected in (('backup',self.backup),('staged',before),('published',not before)):
            if e[k] is None:
                incomplete.append('unknown_'+k)
            elif e[k]!=expected:
                failures.append('unexpected_'+k)
        if source is None or not source['complete']:
            incomplete.append('unreadable_source')
        elif not source['match']:
            failures.append('source_mismatch')
        if e['published'] is True:
            if restored is None or not restored['complete']:
                incomplete.append('unreadable_copy')
            elif not restored['match']:
                failures.append('copy_mismatch')
        elif restored is not None:
            incomplete.append('inconsistent_readback')
        # Missing boundary evidence cannot certify the result. Preserve any
        # independently visible mismatch so it cannot be masked by a HOLD.
        result = 'HOLD' if incomplete else 'FAIL' if failures else 'PASS'
        return dict(schema=1,plan=descriptor,evidence_id=digest(e),status=result,source=source,
                    copy=restored,incomplete=incomplete,failures=failures,
                    expected_placement='staged' if before else 'published',published=e['published'],
                    quarantine=e['staged'] is True,
                    retry=False,release='NOT_AUTHORIZED',independent='NOT_RUN')
