"""Demand-driven, file-only callback exchange for separate trusted environments."""
from pathlib import Path

from .campaign import Adapter, audit
from .campaign_report import export
from .contracts import canonical, keys, pretty, require
from .explore import Rejected
from .sovia import envelope, unpack


class ExternalFailure(Exception):
    """The remote side reported a functional exception without details."""


def _message(result):
    next_job = result['next_job']
    return envelope('QE.JOB',dict(plan_id=result['plan_id'],previous=result['evidence_id'],
                                 revision=result['revision'],**next_job))


def reply(job, outcome):
    """Helper for the other side. It never runs a program or reads any path."""
    data = unpack(job,'QE.JOB')
    keys(data,('plan_id','previous','revision','phase','index','request'))
    keys(data['request'],('index','input'))
    _validate(outcome)
    return envelope('QE.OBSERVATION',dict(job_id=job['checksum'],outcome=outcome))


def _validate(outcome):
    keys(outcome,('status',),('value',))
    status = outcome['status']
    require(status in ('ok','rejected','error','timeout'),'unsupported outcome')
    if status=='ok':
        require(type(outcome.get('value')) is dict,'missing output object')
    else:
        require('value' not in outcome,'unexpected output')
    require(len(canonical(outcome))<=500_000,'response too large')


def advance(spec, folder, answer=None):
    """Issue one job at a time. Refuse stale, future, mismatched and duplicate replies."""
    root = Path(folder)
    require(type(spec) is dict and spec.get('adapter')=='file-v1','expected file-v1')
    require(spec.get('policy') in ('legacy7','window11','projection15','diverse15','hull15','serial15','group15','round15','cyclic15','neighbor15'),
            'unsupported offline policy')
    require(not root.is_symlink(),'invalid exchange root')
    if answer is not None:
        require(root.is_dir(),'start an exchange first')
    outcome = None
    def observe(i,x):
        if outcome is None:
            raise RuntimeError('no authorized observation')
        if outcome['status']=='rejected':
            raise Rejected()
        if outcome['status']=='timeout':
            raise TimeoutError()
        if outcome['status']=='error':
            raise ExternalFailure()
        return outcome['value']
    adapter = Adapter('file-v1','v1','unassessed',observe)
    result = audit(spec,adapter,root,resume=root.exists(),stop_after=0)
    if answer is not None:
        require(result['status']=='PAUSED','exchange already completed')
        supplied = unpack(answer,'QE.OBSERVATION')
        keys(supplied,('job_id','outcome'))
        require(supplied['job_id']==_message(result)['checksum'],'unexpected job identity')
        outcome = supplied['outcome']
        _validate(outcome)
        result = audit(spec,adapter,root,resume=True,stop_after=1,
                       expected_tip=result['evidence_id'])
    if result['status']=='PAUSED':
        path = root/'jobs'
        require(not path.is_symlink(),'invalid job folder')
        path.mkdir(exist_ok=True)
        job = _message(result)
        result['job'] = job
        file = path/(str(result['next_job']['index'])+'.json')
        require(not file.is_symlink(),'invalid job path')
        content = pretty(job).encode('utf8')
        if file.exists():
            require(file.read_bytes()==content,'existing job differs')
        else:
            with file.open('xb') as stream:
                stream.write(content)
    else:
        export(root,result)
    return result
