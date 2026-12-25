"""Demand-driven, offline callback exchange for separate trusted environments."""
from pathlib import Path

from .campaign import Adapter, _audit, audit
from .campaign_report import export
from .contracts import canonical, decode_json, keys, pretty, require
from .equivalence import Equivalence
from .explore import Rejected
from .sovia import envelope, result_message, unpack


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


def _settings(spec):
    require(type(spec) is dict and spec.get('adapter') in ('file-v1','file-v2'),'invalid file adapter')
    if spec['adapter']=='file-v1':
        return spec,{}
    spec = spec.copy()
    data = spec.pop('analysis',None)
    keys(data,('numeric_axes','cross_check','pairs','reuse_controls'))
    settings = data.copy()
    paired = settings['pairs']
    if paired is not None:
        keys(paired,('declared','infer','reserve'))
        require(type(paired['declared']) is list,'expected an equivalent field list')
        settings['pairs'] = Equivalence(tuple(paired['declared']),paired['infer'],paired['reserve'])
    require(paired is not None or not settings['reuse_controls'],'reuse needs paired checks')
    return spec,settings


class _Response:
    """Consume only the answer validated for the current job."""

    outcome = None

    def accept(self, job, answer):
        supplied = unpack(answer,'QE.OBSERVATION')
        keys(supplied,('job_id','outcome'))
        require(supplied['job_id']==job['checksum'],'unexpected job identity')
        _validate(supplied['outcome'])
        self.outcome = supplied['outcome']

    def __call__(self, i, x):
        outcome,self.outcome = self.outcome,None
        if outcome is None:
            raise RuntimeError('no authorized observation')
        if outcome['status']=='rejected':
            raise Rejected()
        if outcome['status']=='timeout':
            raise TimeoutError()
        if outcome['status']=='error':
            raise ExternalFailure()
        return outcome['value']


def _prepare(spec, folder):
    root = Path(folder)
    spec,settings = _settings(spec)
    require(spec.get('policy') in ('legacy7','window11','projection15','diverse15','hull15',
                                   'serial15','group15','round15','cyclic15','neighbor15','census15',
                                   'confirm15','eligible15','admission15','projected15','balanced','auto'),
            'unsupported offline policy')
    require(not root.is_symlink(),'invalid exchange root')
    adapter = Adapter(spec['adapter'],'v2' if settings else 'v1','unassessed',_Response(),**settings)
    return root,spec,adapter


def _persist(root, result):
    path = root/'jobs'
    require(not path.is_symlink(),'invalid job folder')
    path.mkdir(exist_ok=True)
    job = _message(result)
    file = path/(str(result['next_job']['index'])+'.json')
    require(not file.is_symlink(),'invalid job path')
    content = pretty(job).encode('utf8')
    if file.exists():
        require(file.read_bytes()==content,'existing job differs')
    else:
        with file.open('xb') as target:
            target.write(content)
    return job


def advance(spec, folder, answer=None):
    """Issue one job at a time. Refuse stale, future, mismatched and duplicate replies."""
    root,spec,adapter = _prepare(spec,folder)
    if answer is not None:
        require(root.is_dir(),'start an exchange first')
    result = audit(spec,adapter,root,resume=root.exists(),stop_after=0)
    if answer is not None:
        require(result['status']=='PAUSED','exchange already completed')
        adapter.run.accept(_persist(root,result),answer)
        result = audit(spec,adapter,root,resume=True,stop_after=1,
                       expected_tip=result['evidence_id'])
    if result['status']=='PAUSED':
        result['job'] = _persist(root,result)
    else:
        export(root,result)
    return result


def stream(spec, folder, incoming, outgoing):
    """Replay the prefix once and keep the same writer until EOF or completion."""
    root,spec,adapter = _prepare(spec,folder)
    def exchange(checkpoint):
        job = _persist(root,checkpoint)
        outgoing.write(canonical(job)+b'\n')
        outgoing.flush()
        line = incoming.readline(1_000_001)
        if line==b'':
            return False
        require(len(line)<=1_000_000 and line.endswith(b'\n'),'incomplete or oversized response')
        adapter.run.accept(job,decode_json(line))
        return True
    result = _audit(spec,adapter,root,resume=root.exists(),exchange=exchange)
    if result['status']=='PAUSED':
        return 3
    export(root,result)
    outgoing.write(canonical(result_message(result))+b'\n')
    outgoing.flush()
    return 1 if result['status']=='HOLD' else 0
