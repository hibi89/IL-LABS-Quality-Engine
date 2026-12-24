"""Place an offline, dependency-free copy in a NEW directory. No shell or PATH changes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


def install(target):
    if sys.version_info < (3,11):
        raise SystemExit('Python 3.11 or later is required')
    root = Path(__file__).resolve().parent
    target = Path(target)
    target.mkdir(exist_ok=False,parents=True)
    manifest = {}
    for folder in ('quality_engine','examples'):
        for path in sorted((root/folder).iterdir()):
            if path.suffix!='.py' and path.name not in ('pilot.json','receipts.json','sovia.json','integer.json','exchange.json','timeline.json','fixed.json','rules.json','review.json','pair.json','declared.json','reuse.json','external.json','quota-recheck.json','quota-regression.json','quota-overlap.json','quota-stop.json','pair-except.json'):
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
    with (target/'manifest.json').open('x',encoding='utf8') as stream:
        json.dump(manifest,stream,sort_keys=True,indent=2)
    return manifest


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target',type=Path)
    args = parser.parse_args()
    print(len(install(args.target)),'files installed')
