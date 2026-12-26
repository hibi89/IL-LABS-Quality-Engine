"""Local front door for a checked offline copy. Only the synthetic example can run here."""
from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import uuid4


def check(root):
    """Check installation consistency, not provenance or a publisher signature."""
    manifest = root/"manifest.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Install to a new folder with install_local.py before using this launcher.")
    contents = json.loads(manifest.read_text(encoding="utf8"))
    if not isinstance(contents, dict):
        raise ValueError("Invalid manifest.")
    expected = {"qe_start.py", "Start-QE.cmd", "START.html", "docs/V3.md",
                "examples/change_walkthrough.py", "quality_engine/change_run.py"}
    expected.add("quality_engine/routes/__main__.py")
    actual = {p.relative_to(root).as_posix() for folder in ("quality_engine", "quality_engine/routes", "examples")
              for p in (root/folder).glob("*.py")}
    if not (expected | actual) <= contents.keys():
        raise ValueError("Missing or unexpected program file.")
    for name, stamp in contents.items():
        path = root/name
        if (not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file()
                or path.relative_to(root).as_posix() != name
                or sha256(path.read_bytes()).hexdigest() != stamp):
            raise ValueError("Installation changed. Extract a fresh copy in a new directory.")
    return len(contents)


def main():
    parser = ArgumentParser(description="Run a local, simulated QE change cycle")
    parser.add_argument("--check", action="store_true", help="only verify installed files")
    parser.add_argument("--open", action="store_true", help="open the offline history page")
    parser.add_argument("--out", type=Path, help="a new demonstration directory")
    options = parser.parse_args()
    if sys.version_info < (3, 11):
        print("Python 3.11 or later is required.", file=sys.stderr)
        return 2
    root = Path(__file__).resolve().parent
    try:
        total = check(root)
    except (OSError, ValueError, TypeError, RecursionError):
        print("Offline copy missing or changed. Extract a fresh copy or run install_local.py.",
              file=sys.stderr)
        return 2
    print("QE V3 |", total, "files checked.", flush=True)
    if options.check:
        return 0
    sys.path.insert(0, str(root))
    from examples.change_walkthrough import walkthrough
    name = datetime.now().strftime("sample-%Y%m%d-%H%M%S-") + uuid4().hex[:8]
    output = options.out or root/"runs"/name
    print("Synthetic example | detect, repair, simulate review and test recurrence.", flush=True)
    try:
        walkthrough(output, simulate_review=True)
    except (ValueError, OSError):
        print("Cannot finish demo. Check available space and use a new writable folder.",
              file=sys.stderr)
        return 2
    page = (output/"history/index.html").resolve()
    print("Demo ready |", page)
    if options.open:
        import webbrowser
        webbrowser.open(page.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
