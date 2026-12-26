"""Place an offline, dependency-free copy in a NEW directory. No shell or PATH changes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


# Never enumerate arbitrary JSON: local inputs may contain confidential information.
FIXTURES = frozenset("""
    pilot receipts sovia integer exchange timeline fixed rules review pair declared reuse external
    quota-recheck quota-regression quota-overlap quota-stop pair-except
    coverage_flags coverage_robust coverage_answers coverage_balanced auto probe_flags witness_orders witness_policy
    refund_reference
""".split())


def install(target):
    if sys.version_info < (3,11):
        raise SystemExit('Python 3.11 or later is required')
    root = Path(__file__).resolve().parent
    target = Path(target)
    target.mkdir(exist_ok=False,parents=True)
    manifest = {}
    for folder in ('quality_engine','examples'):
        for path in sorted((root/folder).iterdir()):
            fixture = folder == 'examples' and path.suffix == '.json' and path.stem in FIXTURES
            if path.suffix != '.py' and not fixture:
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError('invalid source file')
            name = path.relative_to(root)
            output = target/name
            output.parent.mkdir(exist_ok=True)
            payload = path.read_bytes()
            with output.open('xb') as stream:
                stream.write(payload)
            manifest[name.as_posix()] = sha256(payload).hexdigest()
    missing = sorted(k for k in FIXTURES if f'examples/{k}.json' not in manifest)
    if missing:
        raise ValueError(f'missing example data: {missing}')
    with (target/'manifest.json').open('x',encoding='utf8') as stream:
        json.dump(manifest,stream,sort_keys=True,indent=2)
    return manifest


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target',type=Path)
    args = parser.parse_args()
    print(len(install(args.target)),'files installed')
