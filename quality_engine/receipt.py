"""Read-only consistency checks. No target imports, callbacks, discovery or repair."""
from contextlib import closing
from pathlib import Path
import sqlite3

from .campaign import engine_id
from .campaign_report import files_for
from .contracts import canonical,digest,keys,pretty,read,require
from .journal import Journal
from .sovia import unpack


def _file(path):
    require(not path.is_symlink() and path.is_file(),'missing or unsafe file: '+path.name)
    return path


def _connect(path):
    _file(path)
    require(path.stat().st_size<=80_000_000,'oversized evidence store')
    for suffix in ('-wal','-shm','-journal'):
        other = path.with_name(path.name+suffix)
        require(not other.exists() and not other.is_symlink(),'busy or interrupted evidence store')
    db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=0)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        db.execute('SELECT count(*) FROM sqlite_schema').fetchone()
    except BaseException:
        db.close()
        raise
    return closing(db)


def _pending(root,spec,log):
    folder = root/'jobs'
    require(not folder.is_symlink() and folder.is_dir(),'missing exchange folder')
    costs = log.costs()
    index = costs['calls']+1
    path = _file(folder/(str(index)+'.json'))
    message = read(path)
    payload = unpack(message,'QE.JOB')
    keys(payload,('plan_id','previous','revision','phase','index','request'))
    r = spec['request']
    require(payload['previous']==log.tip and payload['plan_id']==log.identity and
            payload['revision']==r['revision'] and payload['index']==index and
            path.read_bytes()==pretty(message).encode('utf8'),'inconsistent job')
    return dict(schema=1,run_id=r['run_id'],plan_id=log.identity,revision=r['revision'],
                policy=r['policy'],graph=spec['graph'],transfer=spec['transfer'],
                release='NOT_AUTHORIZED',independent='NOT_RUN',status='PAUSED',
                reason='call_boundary',costs=costs,evidence_id=log.tip,
                next_job=dict(phase=payload['phase'],index=index,request=payload['request']))


def _check(root,plan,log):
    costs = log.costs()
    paused = log.paused is not None
    name = 'pause-'+str(costs['calls']) if paused else 'final'
    directory = root/name
    if paused and plan['request']['adapter'] in ('file-v1','file-v2') and not directory.exists():
        report = _pending(root,plan,log)
        name = 'jobs'
    else:
        require(not directory.is_symlink() and directory.is_dir(),'missing report directory')
        report = read(_file(directory/'report.json'))
        require(type(report) is dict,'missing report')
        for filename,text in files_for(report).items():
            path = _file(directory/filename)
            data = text.encode('utf8')
            require(path.stat().st_size==len(data) and path.read_bytes()==data,
                    'inconsistent artifact: '+filename)
    require(report['plan_id']==log.identity and report['evidence_id']==log.tip and
            report['costs']==costs and report['release']=='NOT_AUTHORIZED' and
            report['independent']=='NOT_RUN','inconsistent evidence')
    if paused:
        require(report['status']=='PAUSED' and log.paused['marker']==digest([log.tip,report]),
                'inconsistent pause')
        job = report['next_job']
        require(log.paused['key']==digest([job['phase'],job['request'],job.get('units',1)]),
                'inconsistent next step')
    else:
        marker = report.pop('result_id')
        require(report['status']!='PAUSED' and marker==log.completed==digest([log.tip,report]),
                'inconsistent result')
    return dict(consistency='VERIFIED',state=report['status'],section=name,
                calls=costs['calls'],checked_records=len(log.rows),plan_id=log.identity,
                evidence_id=log.tip,release='NOT_AUTHORIZED',independent='NOT_RUN')


def verify_run(folder):
    """Check the current durable checkpoint. Earlier exports are historical copies."""
    root = Path(folder)
    require(root.is_dir() and not root.is_symlink(),'invalid run folder')
    try:
        with _connect(root/'writer.sqlite'),_connect(root/'observations.sqlite') as db:
            require(db.execute('PRAGMA quick_check').fetchall()==[('ok',)],'damaged journal')
            require(db.execute('SELECT count(*) FROM header').fetchone()==(1,),'invalid header')
            path = _file(root/'plan.json')
            spec = read(path)
            require(type(spec) is dict and path.read_bytes()==canonical(spec)
                    and spec['engine']==engine_id(),'different engine or inconsistent plan')
            require(type(spec['budget']) is int and 1<=spec['budget']<=8192,'invalid budget')
            log = Journal(db,digest(spec),spec['budget'],0)
            return _check(root,spec,log)
    except (sqlite3.Error,KeyError,TypeError,AttributeError,IndexError,RecursionError) as exc:
        raise ValueError('incomplete, busy or inconsistent campaign') from exc
