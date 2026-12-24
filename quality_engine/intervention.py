"""Opt-in integer interventions on fixed rows. No labels are consumed here."""
from dataclasses import dataclass
from .contracts import digest, require
from .discover import number
from .relations import infer, violates

OFFSETS = tuple(sign*i for i in range(1,10) for sign in (-1,1))


def design(rows, count):
    """One anchor per distinct, bounded integer field. The rest of the row stays fixed."""
    require(type(count) is int and 0<=count<=16,'invalid intervention limit')
    slices = []
    for key in sorted(rows[0]):
        if len(slices)==count:
            break
        for i,row in enumerate(rows):
            if type(row[key]) is int and abs(row[key])<=10**15:
                slices.append(dict(index=i,field=key))
                break
    return slices


@dataclass(frozen=True)
class Witness:
    field: str
    output: str
    reference: list
    rule: dict

    def check(self, row, outcome):
        return violates(self.rule,self.reference,
                        dict(id='control',x=row[self.field],y=outcome.get(self.output)))


def collect(rows, plan, known, run, *, cross_check=False):
    """Separate fit, validation and challenge. Reuse only an identical (row, input)
    under one immutable campaign scope. No advisory flag feeds back into planning.
    """
    additions, panels, witnesses = [], [], {}
    used = reused = 0
    uncertain = {}
    for k,slice_ in enumerate(plan):
        i,axis = slice_['index'],slice_['field']
        anchor = rows[i]
        s,anchor_y = known[i,digest(anchor)]
        require(s=='ok','unavailable anchor')
        records = []
        for offset in OFFSETS:
            x = dict(anchor)
            x[axis] += offset
            key = i,digest(x)
            if key in known:
                reused += 1
                status,value = known[key]
            else:
                status,value = run(i,x,'intervention')
                known[key] = status,value
                additions.append((i,x,status,value,axis,offset))
                used += 1
            records.append((offset,key,x,status,value))
        fields = sorted(f for f,v in anchor_y.items() if number(v) is not None)
        panel = dict(index=i,field=axis,outputs=[],omitted_outputs=max(0,len(fields)-8),
                     unavailable=sum(s!='ok' for _,_,_,s,_ in records),
                     observations=[dict(offset=o,input_id=key[1],status=s) for o,key,x,s,y in records])
        for name in fields[:8]:
            data = [dict(id=str(o),x=x[axis],y=y.get(name) if s=='ok' else None)
                    for o,_,x,s,y in records]
            fitted = infer(data[:6],data[6:12])
            results = []
            for rule in fitted['rules']:
                if rule['status']!='SUPPORTED' or any(number(t['y']) is None for t in data[:12]):
                    continue
                witness = Witness(axis,name,data[:12],rule)
                control = witness.check(anchor,anchor_y)
                token = 'rule:'+digest([k,name,rule])[:20]
                failures, checked = [],0
                if control is False:
                    for o,key,x,status,value in records[12:]:
                        bad = witness.check(x,value) if status=='ok' else None
                        checked += bad is not None
                        if bad:
                            failures.append(o)
                            witnesses.setdefault(key,{})[token] = witness
                results.append(dict(signal=token,kind=rule['kind'],parameter=rule['parameter'],
                                    control=control,checked=checked,counterexamples=failures,
                                    status='CANDIDATE' if failures else
                                           'CONSISTENT' if checked==6 else 'HOLD'))
            summary = dict(name=name,fit=fitted,challenge=results)
            if cross_check:
                verdict,confirmed = corroborate(axis,name,anchor,anchor_y,data,fitted)
                summary['corroboration'] = verdict
                for token in [r['signal'] for r in results if r['counterexamples']]:
                    for _,key,*_ in records[12:]:
                        if token in witnesses.get(key,{}):
                            del witnesses[key][token]
                            if not witnesses[key]:
                                del witnesses[key]
                            if not confirmed:
                                uncertain.setdefault(key,[]).append(token)
                for o,key,*_ in records:
                    if o in verdict['contradictions']:
                        if confirmed:
                            witnesses.setdefault(key,{}).update(confirmed)
                        else:
                            uncertain.setdefault(key,[]).extend(r['signal'] for r in verdict['evidence']
                                                                if o in r['offsets'])
            panel['outputs'].append(summary)
        panels.append(panel)
    return (dict(status='OBSERVED' if panels else 'UNASSESSED',source='inferred',
                 calls=used,reused=reused,panels=panels,flagged_inputs=len(witnesses)),
            additions,witnesses,uncertain)

def corroborate(axis, name, anchor, anchor_y, data, fitted):
    """Rotate whole paired ranges. Only pointwise equalities with complete,
    two-sided controls justify an isolated advisory. Unknown is never a pass.
    """
    missing = dict(status='HOLD',score=None,reason='missing',contradictions=[])
    if len(data)!=18 or any(number(x.get('y')) is None for x in data):
        return missing,{}
    groups = [data[i:i+6] for i in (0,6,12)]
    expected = set(OFFSETS)
    require({int(x['id']) for x in data}==expected,'invalid offsets')
    reasons = []
    failed,isolated = set(),{}
    compatible = 0
    for rotation in range(3):
        a,b,c = groups[rotation:]+groups[:rotation]
        fit = fitted if rotation==0 else infer(a,b)
        for rule in fit['rules']:
            if rule['status']!='SUPPORTED' or rule['kind'] not in (
                    'constant','conservation','ratio','translation'):
                continue
            witness = Witness(axis,name,a+b,rule)
            if witness.check(anchor,anchor_y) is not False:
                continue
            bad = [int(r['id']) for r in c if violates(rule,a+b,r)]
            if not bad:
                compatible += 1
                continue
            failed.update(bad)
            token = 'isolated:'+digest([name,axis,rotation,rule])[:20]
            reasons.append(dict(fold=rotation,kind=rule['kind'],parameter=rule['parameter'],
                                training=fit['training_id'],validation=fit['validation_id'],
                                offsets=bad,signal=token))
            if len(bad)==1 and -9<bad[0]<9:
                isolated[token] = witness
    report = dict(contradictions=sorted(failed),supporting_checks=compatible,evidence=reasons)
    if len(failed)==1 and isolated and not compatible:
        return dict(**report,status='CANDIDATE',score=1,reason='isolated'),isolated
    if failed:
        return dict(**report,status='HOLD',score=.5,reason='unbracketed_or_multiple'),{}
    if compatible:
        return dict(**report,status='CONSISTENT',score=0,reason='checked_equality'),{}
    return dict(**report,status='HOLD',score=None,reason='unidentified'),{}
