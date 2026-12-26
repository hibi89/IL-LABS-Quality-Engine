"""Local replay journal. One writer, durable intent before each trusted callback."""
from collections import Counter
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
from time import perf_counter_ns, process_time_ns

from .contracts import canonical, digest, keys, require


class Pause(BaseException):
    """Cooperative stop between calls, outside target exception handlers."""


class Diverged(BaseException):
    """Never let a target exception wrapper turn replay divergence into a case failure."""


def _decode(payload):
    row = json.loads(payload)
    require(canonical(row)==payload,'noncanonical journal')
    return row


class Journal:
    def __init__(self, db, identity, limit, stop_after):
        self.db = db
        self.limit = limit
        self.stop_after = stop_after
        self.index = 0
        self.cursor = 0
        self.new = 0
        self.rows = []
        self.size = 0
        self.phases = Counter()
        self.before_call = None
        self.wall_ns = self.cpu_ns = 0
        self.identity = identity
        self.tip = identity
        state, = db.execute('SELECT payload FROM header WHERE id=1').fetchone()
        head = _decode(state)
        keys(head,('checksum','identity','pending','count','tip','completed','pause'))
        require(head.pop("checksum")==digest(head),"corrupt journal header")
        require(head['identity']==identity,'plan, version, adapter or oracle changed')
        require(head['pending'] is None,'interrupted call with unknown outcome, start fresh')
        for index,payload,checksum in db.execute('SELECT id,payload,checksum FROM calls ORDER BY id'):
            self.size += len(payload)
            require(self.size<=32_000_000,"oversized journal")
            row = _decode(payload)
            keys(row,('key','request','response','phase','units','wall_ns','cpu_ns'))
            require(type(row['phase']) is str and row['phase'] and
                    type(row['units']) is int and 1<=row['units']<=limit and
                    row['key']==digest([row['phase'],row['request'],row['units']]) and
                    all(type(row[k]) is int and row[k]>=0 for k in ('wall_ns','cpu_ns')),
                    'invalid call evidence')
            require(index==len(self.rows)+1 and checksum==digest([self.tip,index,row]),
                    'corrupt call history')
            self.rows.append(row)
            self.phases[row['phase']] += row['units']
            self.wall_ns += row['wall_ns']
            self.cpu_ns += row['cpu_ns']
            self.tip = checksum
        require(type(head['count']) is int and head['count']==len(self.rows) and
                sum(self.phases.values())<=limit and head['tip']==self.tip,'incomplete journal')
        self.completed = head['completed']
        self.paused = head['pause']
        if self.paused is not None:
            keys(self.paused,('key','marker'))
            require(self.completed is None,'inconsistent checkpoint')

    def _header(self, pending=None, completed=None, pause=None):
        head = dict(identity=self.identity,tip=self.tip,count=len(self.rows),
                    pending=pending,completed=completed,pause=pause)
        head['checksum'] = digest(head)
        self.db.execute('UPDATE header SET payload=? WHERE id=1',(canonical(head),))

    def call(self, phase, request, callback, *, units=1, measured=False):
        """Callback returns JSON. Re-walk exact paid prefix before invoking new work."""
        request = _decode(canonical(request))
        require(type(units) is int and 1<=units<=self.limit,'invalid observation cost')
        if measured:
            require(phase in ('recovery', 'scenario') and request.get('reserve')==units,
                    'invalid variable cost')
        key = digest([phase,request,units])
        if self.cursor<len(self.rows):
            row = self.rows[self.cursor]
            if measured:
                require(1<=row['units']<=units and row['response']['calls']==row['units'],
                        'wrong measured cost')
                units = row['units']
                key = digest([phase,request,units])
            if row['phase']!=phase or row['key']!=key:
                raise Diverged('call sequence changed')
            self.index += units
            self.cursor += 1
            return _decode(canonical(row['response']))
        if self.paused and not self.new and self.paused['key']!=key:
            raise Diverged('next observation changed')
        if self.completed or self.index+units>self.limit:
            raise Diverged('unexpected call or budget exceeded')
        if self.stop_after is not None and self.new+units>self.stop_after:
            raise Pause(phase,request,units)
        if self.before_call is not None:
            # External readers may stop here. No in-process callback has begun yet.
            self.before_call(phase,request,units)
        with self.db:
            self._header(pending=key)
        start,cpu = perf_counter_ns(),process_time_ns()
        response = callback()
        if measured:
            # Stop/pause uses the full reservation. A completed prefix is billed
            # by the observed steps. Both numbers are part of the durable key.
            paid = response['calls']
            require(type(paid) is int and 1<=paid<=units,'invalid measured cost')
            units = paid
            key = digest([phase,request,units])
        row = dict(phase=phase,key=key,request=request,response=response,units=units,
                   wall_ns=perf_counter_ns()-start,cpu_ns=process_time_ns()-cpu)
        payload = canonical(row)
        self.size += len(payload)
        if len(payload)>1_000_000 or self.size>32_000_000:
            raise Diverged('oversized callback result')
        stored = _decode(payload)
        self.index += units
        self.new += units
        self.cursor += 1
        self.rows.append(stored)
        self.phases[phase] += units
        self.wall_ns += stored['wall_ns']
        self.cpu_ns += stored['cpu_ns']
        self.tip = digest([self.tip,self.cursor,stored])
        with self.db:
            self.db.execute('INSERT INTO calls VALUES(?,?,?)',(self.cursor,payload,self.tip))
            self._header()
        return _decode(canonical(stored['response']))

    def checkpoint(self, result):
        job = result['next_job']
        key = digest([job['phase'],job['request'],job.get('units',1)])
        pause = dict(key=key,marker=digest([self.tip,result]))
        if self.paused and not self.new:
            require(self.paused==pause,'changed pause checkpoint')
        else:
            with self.db:
                self._header(pause=pause)

    def finish(self, result):
        require(not self.paused or self.new,'unconsumed pause checkpoint')
        require(self.cursor==len(self.rows) and self.index==sum(self.phases.values()),
                'unconsumed prior observations')
        marker = digest([self.tip,result])
        if self.completed:
            require(self.completed==marker,'result changed on replay')
        else:
            with self.db:
                self._header(completed=marker)
        return marker

    def costs(self):
        paid = sum(self.phases.values())
        return dict(calls=paid,phases=dict(self.phases),budget=self.limit,
                    remaining=self.limit-paid,
                    callback_ns=self.wall_ns,callback_cpu_ns=self.cpu_ns)


@contextmanager
def _local_writer(db, enabled):
    """Keep FULL synchronization on each commit and leave a single portable DB.

    Switch only for the new local change runner. Other campaign formats keep
    their existing writer. A failed return to DELETE makes the run unusable.
    """
    if not enabled:
        yield
        return
    require(db.execute('PRAGMA journal_mode').fetchone() == ('delete',),
            'unclean observation store, start fresh')
    db.execute('PRAGMA locking_mode=EXCLUSIVE')
    mode = db.execute('PRAGMA journal_mode=WAL').fetchone()[0]
    require(mode in ('wal', 'delete'), 'unsupported local journal mode')
    try:
        require(db.execute('PRAGMA synchronous').fetchone() == (2,), 'FULL sync required')
        yield
    finally:
        if db.in_transaction:
            db.rollback()
        require(db.execute('PRAGMA journal_mode=DELETE').fetchone() == ('delete',),
                'could not close the local journal')


@contextmanager
def journal(folder, plan, *, resume=False, stop_after=None, local_wal=False):
    require(stop_after is None or type(stop_after) is int and stop_after>=0,'invalid pause interval')
    root = Path(folder)
    if not resume:
        root.mkdir(parents=True,exist_ok=False)
    require(root.is_dir() and not root.is_symlink(),'invalid run folder')
    path, lock = root/'observations.sqlite', root/'writer.sqlite'
    for file in (path,lock):
        require(not file.is_symlink() and (file.is_file() if resume else not file.exists()),
                'missing or unsafe journal')
        if local_wal:
            for suffix in ('-wal','-shm','-journal'):
                extra = file.with_name(file.name+suffix)
                require(not extra.is_symlink() and not extra.exists(),
                        'unclean observation store, start fresh')
    identity = digest(plan)
    def connect(file):
        uri = file.resolve().as_uri()+('?mode=rw' if resume else '?mode=rwc')
        db = sqlite3.connect(uri,uri=True,timeout=0)
        db.execute('PRAGMA trusted_schema=OFF')
        return closing(db)
    try:
        with connect(lock) as owner:
            owner.execute('BEGIN EXCLUSIVE')
            with connect(path) as db:
                db.execute('PRAGMA synchronous=FULL')
                if not resume:
                    with db:
                        db.execute('CREATE TABLE header(id INTEGER PRIMARY KEY,payload BLOB)')
                        db.execute('CREATE TABLE calls(id INTEGER PRIMARY KEY,payload BLOB,checksum TEXT)')
                        head = dict(identity=identity,tip=identity,count=0,pending=None,completed=None,pause=None)
                        head['checksum'] = digest(head)
                        db.execute('INSERT INTO header VALUES(1,?)',(canonical(head),))
                    with (root/'plan.json').open('xb') as f:
                        f.write(canonical(plan))
                spec = root/'plan.json'
                require(not spec.is_symlink() and spec.is_file() and
                        spec.stat().st_size<=8_000_000 and spec.read_bytes()==canonical(plan),
                        'plan mismatch')
                log = Journal(db,identity,plan['budget'],stop_after)
                with _local_writer(db, local_wal and not log.completed):
                    yield log
    except (sqlite3.Error,KeyError,TypeError,RecursionError,Diverged) as exc:
        raise ValueError('invalid, busy or divergent journal') from exc
