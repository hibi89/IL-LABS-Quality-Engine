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

OFFLINE = ("qe_start.py", "Start-QE.cmd", "START.html", "docs/V3.md",
           "docs/ROUTES.md", "docs/V3-PLAN.md", "docs/V3-STUDY.md", "docs/V3-TRIAGE.md",
           "docs/V3-REFUNDS.md", "docs/V3-RESULTS.md", "docs/V3-EXTEND.md")


def install(target):
    if sys.version_info < (3,11):
        raise SystemExit('Python 3.11 or later is required')
    root = Path(__file__).resolve().parent
    target = Path(target)
    target.mkdir(exist_ok=False,parents=True)
    manifest = {}

    def copy(path):
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError('invalid source file')
        name = path.relative_to(root)
        output = target/name
        output.parent.mkdir(exist_ok=True)
        payload = path.read_bytes()
        if path.name == "Start-QE.cmd":
            payload = payload.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with output.open('xb') as stream:
            stream.write(payload)
        manifest[name.as_posix()] = sha256(payload).hexdigest()

    for item in OFFLINE:
        copy(root/item)
    for folder in ('quality_engine','quality_engine/routes','examples'):
        for path in sorted((root/folder).iterdir()):
            fixture = folder == 'examples' and path.suffix == '.json' and path.stem in FIXTURES
            if path.suffix != '.py' and not fixture:
                continue
            copy(path)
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
