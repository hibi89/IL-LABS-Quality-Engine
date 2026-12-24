"""Validate a single trusted local source change on fresh copies. No merge operation."""
import ast
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .contracts import canonical, digest, keys, label, require


class CopyChanged(Exception):
    """The observed verification copy failed its post-call integrity check."""


def intact(path, expected):
    """Missing, replaced and unreadable copies are all integrity failures."""
    try:
        return (not path.is_symlink() and path.is_file() and path.stat().st_size<=2_000_000
                and sha256(path.read_bytes()).hexdigest()==expected)
    except OSError:
        return False


def boundaries(source, line=None):
    """Suggest single inclusive/exclusive comparison edits. Never execute the text."""
    tree = ast.parse(source)
    edits = {ast.Lt:ast.LtE,ast.Gt:ast.GtE,ast.LtE:ast.Lt,ast.GtE:ast.Gt}
    for node in ast.walk(tree):
        if not isinstance(node,ast.Compare) or (line is not None and line!=node.lineno):
            continue
        for i,op in enumerate(node.ops):
            if type(op) not in edits:
                continue
            # AST coordinates are UTF-8 byte offsets. Preserve non-target bytes.
            left = node.left if not i else node.comparators[i-1]
            right = node.comparators[i]
            if left.end_lineno!=right.lineno:
                continue
            lines = source.encode('utf8').splitlines(keepends=True)
            idx = right.lineno-1
            row = lines[idx]
            segment = row[left.end_col_offset:right.col_offset]
            token = {ast.Lt:b'<',ast.Gt:b'>',ast.LtE:b'<=',ast.GtE:b'>='}
            old,new = token[type(op)],token[edits[type(op)]]
            if segment.count(old)!=1:
                continue
            lines[idx] = (row[:left.end_col_offset]+segment.replace(old,new,1)+row[right.col_offset:])
            candidate = b''.join(lines).decode('utf8')
            ast.parse(candidate)
            yield dict(line=idx+1,old=old.decode(),new=new.decode(),source=candidate)


def validate_suite(cases):
    require(type(cases) is list and 3<=len(cases)<=2048,'provide bounded fixed cases')
    roles, seen = set(),set()
    for case in cases:
        keys(case,('id','role','input','expect'))
        key = label(case['id'])
        require(key not in seen,'duplicate verification ID')
        seen.add(key)
        roles.add(case['role'])
    require(roles=={'trigger','invariant','regression'},'missing verification role')
    require(len(canonical(cases))<=4_000_000,'oversized verification suite')
    return digest(cases)


def verify(source, candidate, cases, runner, *, budget, source_sha, suite_id):
    """runner(copy_path, input) is explicitly supplied trusted Python, never from JSON.
    Four fresh copies guard against state bleed. This is not a process sandbox.
    """
    source = Path(source)
    require(source.is_file() and not source.is_symlink() and source.stat().st_size<=2_000_000,
            'invalid source file')
    original = source.read_bytes()
    require(type(candidate) is bytes and 0<len(candidate)<=2_000_000 and candidate!=original,
            'invalid candidate')
    require(sha256(original).hexdigest()==source_sha,'source changed')
    require(validate_suite(cases)==suite_id,'verification changed')
    require(type(budget) is int and 4*len(cases)<=budget<=8192,'reserve two runs per revision')
    fixed = deepcopy(cases)
    results = []
    changed = False
    with TemporaryDirectory(prefix='qe-') as folder:
        for r,content in enumerate((original,candidate,original,candidate)):
            root = Path(folder)/str(r)
            root.mkdir()
            target = root/source.name
            target.write_bytes(content)
            expected = sha256(content).hexdigest()
            rows = []
            for case in fixed:
                try:
                    actual = runner(target,deepcopy(case['input']))
                    fingerprint = digest(actual)
                    status = 'PASS' if fingerprint==digest(case['expect']) else 'FAIL'
                except Exception as exc:
                    changed |= isinstance(exc,CopyChanged)
                    status = 'ERROR'
                    fingerprint = digest(type(exc).__name__)
                rows.append(dict(id=case['id'],role=case['role'],status=status,actual_id=fingerprint))
                if changed or not intact(target,expected) or digest(cases)!=suite_id:
                    changed = True
                    break
            results.append(rows)
            if changed:
                break
    unchanged = intact(source,source_sha)
    stable = len(results)==4 and results[:2]==results[2:]
    reproduced = stable and all(x['status']==('FAIL' if x['role']=='trigger' else 'PASS')
                                for x in results[0])
    fixed_all = stable and all(x['status']=='PASS' for x in results[1])
    passed = stable and unchanged and not changed and reproduced and fixed_all
    return dict(status='VERIFIED_CANDIDATE' if passed else 'HOLD',
                before=source_sha,after=sha256(candidate).hexdigest(),suite_id=suite_id,
                unchanged=unchanged,integrity=not changed,stable=stable,reproduced=reproduced,
                calls=sum(map(len,results)),observations=results,merged=False)
