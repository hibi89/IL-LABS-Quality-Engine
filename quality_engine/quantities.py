"""Independent arithmetic for explicitly specified base-10 quantities and stored ratios."""
from dataclasses import dataclass
from fractions import Fraction
import re

from .contracts import require


_LITERAL = re.compile(r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?')


def decimal(text):
    """Accept plain literal quantities only."""
    require(type(text) is str and len(text)<=64 and _LITERAL.fullmatch(text),
            'expected a finite, plain decimal string of at most 64 characters')
    return Fraction(text)


def _places(n):
    require(type(n) is int and 0<=n<=18,'expected 0..18 decimal places')
    return n


def _units(value,places):
    x = abs(value)*10**_places(places)
    whole,remainder = divmod(x.numerator,x.denominator)
    nearest = whole+int(2*remainder>=x.denominator)
    return -nearest if value<0 else nearest


def rounded(value,places):
    """Round an exact value to the nearest decimal with midpoint ties away from zero."""
    require(type(value) in (int,Fraction),'expected exact arithmetic')
    n = _units(Fraction(value),places)
    whole,part = divmod(abs(n),10**places)
    return ('-' if n<0 else '')+str(whole)+(f'.{part:0{places}d}' if places else '')


@dataclass(frozen=True)
class Expectation:
    state: str
    reason: str
    value: str | None = None
    displayed: str | None = None
    rechecked: str | None = None

    def __post_init__(self):
        require(self.state in ('VALUE','HOLD','UNASSESSED') and
                ((self.state=='VALUE')==(self.value is not None)),'inconsistent expectation')
        if self.value is not None:
            # Dividing two 64-character literals and adding scale may exceed input length.
            require(type(self.value) is str and len(self.value)<=160 and _LITERAL.fullmatch(self.value),
                    'invalid computed quantity')

    def payload(self):
        """The observable result excludes internal explanations and intermediate values."""
        require(self.state!='UNASSESSED','no defined answer')
        return dict(state=self.state,**({'value':self.value} if self.state=='VALUE' else {}))

    def assertion(self,index,data,rule,sources):
        """Generate a schema 2 Reference row. Material identity is checked by Reference."""
        base = dict(index=index,input=data,rule=rule,sources=sources)
        if self.state=='UNASSESSED':
            return dict(base,kind='unresolved')
        return dict(base,kind='hold' if self.state=='HOLD' else 'derived',expect=self.payload())


@dataclass(frozen=True)
class Scale:
    """The unit conversion is applied *before* approval or display rounding.

    'same' preserves the unit. 'to_percent' expresses a ratio in percent.
    An integer denotes displayed decimal places, 'raw' explicitly keeps the
    exact value and None means the display rule is not known.
    """
    unit: str
    approval: int
    display: int | str | None

    def __post_init__(self):
        require(self.unit in ('same','to_percent'),'unrecognized unit')
        _places(self.approval)
        if self.display is not None and self.display!='raw':
            _places(self.display)

    @property
    def factor(self):
        return 100 if self.unit=='to_percent' else 1

    def _compare(self,raw):
        if self.display is None:
            return Expectation('UNASSESSED','display_unknown')
        approved = rounded(raw,self.approval)
        if self.display=='raw':
            return Expectation('VALUE','raw',approved)
        displayed = rounded(raw,self.display)
        back = rounded(Fraction(displayed),self.approval)
        if back!=approved:
            return Expectation('HOLD','rounding_conflict',displayed=displayed,rechecked=back)
        return Expectation('VALUE','consistent',approved,displayed,back)

    def inspect(self,text):
        if text is None:
            return Expectation('UNASSESSED','value_missing')
        return self._compare(decimal(text)*self.factor)

    def ratio(self,numerator,denominator,stored,*,tolerance):
        """Compare in final units, allowing equality at the tolerance limit."""
        limit = decimal(tolerance)
        require(limit>=0,'negative tolerance')
        a,b,cached = (None if x is None else decimal(x) for x in (numerator,denominator,stored))
        if b==0:
            return Expectation('HOLD','zero_denominator')
        if a is None or b is None or cached is None:
            return Expectation('UNASSESSED','ratio_incomplete')
        raw = a/b
        if abs(raw-cached)*self.factor>limit:
            return Expectation('HOLD','stored_difference')
        return self._compare(raw*self.factor)


def assess(data):
    """Only the two closed operations are accepted. The inputs contain no code."""
    from .contracts import keys
    base = ('operation','unit','approval','display')
    require(type(data) is dict and data.get('operation') in ('read','ratio'),'invalid measurement')
    if data['operation']=='read':
        keys(data,(*base,'stored'))
    else:
        keys(data,(*base,'numerator','denominator','stored','tolerance'))
    scale = Scale(data['unit'],data['approval'],data['display'])
    if data['operation']=='read':
        return scale.inspect(data['stored'])
    return scale.ratio(data['numerator'],data['denominator'],data['stored'],tolerance=data['tolerance'])


def derive(spec):
    """Compile a quantity specification into a finite reference before collecting observations."""
    from .contracts import digest,keys
    from .reference import Reference
    keys(spec,('schema','id','sources','cases'))
    require(type(spec['schema']) is int and spec['schema']==1 and type(spec['cases']) is list
            and type(spec['sources']) is dict and 0<len(spec['cases'])<=8192,'invalid quantity request')
    assertions = []
    diagnostics = []
    for row in spec['cases']:
        keys(row,('index','input','rule','sources'))
        expected = assess(row['input'])
        assertions.append(expected.assertion(row['index'],row['input'],row['rule'],row['sources']))
        diagnostics.append(dict(index=row['index'],input_id=digest(row['input']),
                                state=expected.state,reason=expected.reason))
    manifest = dict(schema=2,id=spec['id'],sources=dict(spec['sources']),cases=assertions)
    # Check structure without certifying a document. The consumer must still supply the bytes.
    table = Reference(manifest,{})
    return manifest,dict(manifest_id=table.describe()['manifest_id'],input_id=digest(spec),
                         state='PENDING_EVIDENCE',cases=diagnostics)
