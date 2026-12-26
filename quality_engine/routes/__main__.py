"""python -m quality_engine.routes: offline planner, recording runner and verifier."""
from argparse import ArgumentParser
from pathlib import Path
import sys

from ..change_adapter import from_recording
from ..contracts import canonical, pretty, read
from . import audit, plan, preflight, run, verify


def main():
    parser = ArgumentParser(description="Certified route and pair checks")
    modes = parser.add_subparsers(dest="command", required=True)
    init = modes.add_parser("init", help="write synthetic parcel fixtures in a new folder")
    init.add_argument("--out", type=Path, required=True)
    create = modes.add_parser("plan")
    create.add_argument("request")
    create.add_argument("--out", type=Path, required=True)
    check = modes.add_parser("audit")
    check.add_argument("request")
    check.add_argument("proposal")
    for name in ("preflight", "run"):
        p = modes.add_parser(name)
        p.add_argument("request")
        p.add_argument("proposal")
        p.add_argument("--project", required=True)
        p.add_argument("--oracle", required=True)
        p.add_argument("--before")
        p.add_argument("--candidate", required=True)
        p.add_argument("--calls", required=True, type=int)
        p.add_argument("--timeout-ms", type=int, default=30000)
        p.add_argument("--bank", type=Path)
        if name == "run":
            p.add_argument("--expect-scope", required=True)
            p.add_argument("--out", type=Path, required=True)
    for name in ("verify", "summary"):
        p = modes.add_parser(name)
        p.add_argument("folder")
        p.add_argument("--expect-scope", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init":
            from examples.route_demo import write_example
            write_example(args.out)
            return 0
        if args.command in ("summary", "verify"):
            result = verify(args.folder, expect_scope=args.expect_scope)
            if args.command == "verify":
                print("VERIFIED", result["verdict"])
                return 0
            c = result["coverage"]
            print("### QE routes", result["verdict"])
            print(f"\nPairs {c['pairs']}/{c['possible_pairs']} | Missing routes {len(c['missing_routes'])}"
                  f" | Drift {len(c['drift'])} | Unknown {len(c['unknown'])}"
                  f" | Outcome failures {len(c['business_failures'])} | Calls {result['calls']}")
            print("\nLocal evidence only. No release authorization.")
        else:
            request = read(args.request)
            if args.command == "plan":
                offer = plan(request)
                with args.out.open("xb") as f:
                    f.write(canonical(offer))
                print(pretty(offer), end="")
                return 0 if offer["state"] == "READY" else 3
            offer = read(args.proposal)
            if args.command == "audit":
                report = audit(request, offer)
                print(pretty(dict(state=offer["state"], proposed=report)), end="")
                return 0 if offer["state"] == "READY" else 3
            spec = read(args.project)
            targets = [from_recording(spec, read(path))
                       for path in (args.before, args.candidate) if path is not None]
            inputs = (request, offer, spec, read(args.oracle), targets)
            options = dict(calls=args.calls, bank=args.bank, timeout_ms=args.timeout_ms)
            if args.command == "preflight":
                preview = preflight(*inputs, **options)
                print(pretty(preview), end="")
                return 0 if preview["fits"] else 3
            result = run(*inputs, args.out, expect_scope=args.expect_scope, **options)
            print(pretty(result), end="")
        return {"PASS": 0, "HOLD": 1, "INCOMPLETE": 3}[result["verdict"]]
    except (ValueError, TypeError, KeyError, IndexError, OSError, RecursionError):
        print("Invalid route contract, scope, evidence or path.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
