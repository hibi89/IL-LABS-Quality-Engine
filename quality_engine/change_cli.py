"""Standalone V3 command family. All adapter selection comes from explicit CLI flags."""
import argparse
from pathlib import Path
import sys

from .change_adapter import from_recording, loopback
from .change_demo import STAGES, recording, shop, switches, target
from .change_plan import make_plan, preview
from .change_registry import approve, receive, reviews
from .change_report import events, unpack_replay
from .change_run import run, verify
from .change_select import POLICIES
from .change_spec import validate, validate_rules
from .contracts import pretty, read, require

EXIT = {"PASS": 0, "HOLD": 1, "INCOMPLETE": 3, "PAUSED": 3}


def register(subcommands):
    sub = subcommands.add_parser("v3", help="standalone paired change checks")
    cmd = sub.add_subparsers(dest="mode", required=True)
    init = cmd.add_parser("init", help="write a synthetic project, rules and example recordings")
    init.add_argument("--sample", choices=("shop", "switches"), default="shop")
    init.add_argument("--out", type=Path, required=True)
    history = cmd.add_parser("history", help="review verified runs in chronological order")
    history.add_argument("folders", type=Path, nargs="+")
    history.add_argument("--out", type=Path, required=True)
    for name, help_text in (("demo", "run the in-memory checkout example"),
                            ("plan", "show controls, observable scope and costs, with no target calls"),
                            ("run", "check recordings or explicit test endpoints"),
                            ("replay", "repeat selected cases using fresh, explicitly supplied builds")):
        p = cmd.add_parser(name, help=help_text)
        if name == "demo":
            p.add_argument("--stage", choices=STAGES, default="broken")
            p.add_argument("--without-oracle", action="store_true")
        else:
            if name == "replay":
                p.add_argument("replay_file", type=Path)
            else:
                p.add_argument("spec", type=Path)
                p.add_argument("--oracle", type=Path)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument("--recording", type=Path, action="append",
                               help="repeat in baseline, candidate order")
            group.add_argument("--endpoint", nargs=3, action="append", metavar=("PORT", "BUILD", "VERSION"),
                               help="explicit 127.0.0.1 test port, build and adapter revision")
            if name == "replay":
                group.add_argument("--shop", choices=STAGES, help="built-in synthetic sandbox")
            p.add_argument("--allow-test-actions", action="store_true")
            if name == "run":
                p.add_argument("--expect-scope", help="require the scope_id printed by plan")
        p.add_argument("--budget", type=int, default=144, help="total calls across all builds")
        p.add_argument("--timeout-ms", type=int, default=30000, help="total measured callback time")
        p.add_argument("--bank", type=Path, help="existing approved regression bank")
        if name != "replay":
            if name in ("plan", "run"):
                p.add_argument("--extend", type=Path,
                               help="prior successful strict run on the same read-only build")
            p.add_argument("--seed", type=int, default=0)
            p.add_argument("--policy", choices=(*POLICIES, "guided"), default="guided")
            p.add_argument("--effort", choices=("strict", "triage"), default="strict",
                           help="triage can leave clean extra query samples unconfirmed")
            p.add_argument("--independent", type=int, default=1, help="protected extra probes")
            p.add_argument("--shrink", type=int,
                           help="calls reserved for one-switch reduction")
        if name != "plan":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--resume", action="store_true")
            p.add_argument("--stop-after", type=int, help="pause at a trial boundary")
    for name, help_text in (("verify", "recompute a completed run from local evidence"),
                            ("summary", "print verified CI counts and return the original verdict code"),
                            ("approve", "add a reviewed repair to a local regression bank"),
                            ("receive", "check a projected test_plan file against a verified run")):
        p = cmd.add_parser(name, help=help_text)
        p.add_argument("folder", type=Path)
        if name == "approve":
            for field in ("case", "reviewer", "ticket"):
                p.add_argument("--" + field, required=True)
            p.add_argument("--bank", type=Path, required=True)
        if name == "receive":
            p.add_argument("plans", type=Path)
            p.add_argument("--target", type=int, choices=[0, 1], default=0)
            p.add_argument("--ledger", type=Path, required=True)


def _inputs(args):
    options = dict(budget=args.budget, timeout_ms=args.timeout_ms)
    if args.mode == "replay":
        record = unpack_replay(read(args.replay_file))
        spec, rules = record["spec"], record["oracle"]
        options.update(replay=record["cases"], seed=record["seed"],
                       required_reviews=record["review_proofs"])
    else:
        default = min(32, args.budget//4) if args.mode == "demo" else 0
        options.update(seed=args.seed, policy=args.policy, independent_count=args.independent,
                       effort=args.effort, extend=getattr(args, "extend", None),
                       shrink=default if args.shrink is None else args.shrink)
        if args.mode == "demo":
            spec, rules = shop()
            targets = [target(build) for build in STAGES[args.stage]]
            return spec, None if args.without_oracle else rules, targets, options
        spec = read(args.spec)
        rules = read(args.oracle) if args.oracle else None
    validate(spec)
    validate_rules(spec, rules)
    if args.recording:
        targets = [from_recording(spec, read(f)) for f in args.recording]
    elif args.endpoint:
        targets = [loopback(int(port), build, version, spec,
                            allow_actions=args.allow_test_actions)
                   for port, build, version in args.endpoint]
    else:
        require(spec == shop()[0], "only the built-in example supports --shop")
        targets = [target(build) for build in STAGES[args.shop]]
    return spec, rules, targets, options


def execute(args):
    try:
        if args.mode == "history":
            from .change_history import write_history
            history = write_history(args.folders, args.out)
            print("HISTORY |", args.out / "index.html")
            return 0 if history["continuous"] else 3
        if args.mode == "init":
            if args.sample == "switches":
                files = switches()
            else:
                spec, rules = shop()
                files = dict(project=spec, oracle=rules)
                files.update({build: recording(build) for build in ("stable", "duplicate", "patched")})
            args.out.mkdir(parents=True, exist_ok=False)
            for name, data in files.items():
                with (args.out / (name + ".json")).open("x", encoding="utf8") as stream:
                    stream.write(pretty(data))
            print("SYNTHETIC |", args.out)
            return 0
        if args.mode in ("verify", "summary"):
            _, result = verify(args.folder)
            if args.mode == "summary":
                from .change_report import ci_summary
                print(ci_summary(result), end="")
                return EXIT[result["verdict"]]
            print("VERIFIED |", result["verdict"], "|", result["evidence_id"])
            return 0
        if args.mode == "approve":
            print(pretty(approve(args.folder, args.bank, args.case, args.reviewer, args.ticket)))
            return 0
        if args.mode == "receive":
            plan, result = verify(args.folder)
            require(args.target < len(plan["targets"]), "unknown target")
            context, trusted = events(plan, result, plan["targets"][args.target])
            print(pretty(receive(args.ledger, read(args.plans), context, trusted)))
            return 0
        spec, rules, targets, options = _inputs(args)
        if args.mode == "plan":
            plan = make_plan(spec, rules, targets, reviews=reviews(args.bank, spec, rules), **options)
            summary = preview(plan)
            print(pretty(summary))
            return 0 if summary["fits"] else 3
        result = run(spec, rules, targets, args.out, bank=args.bank, resume=args.resume,
                     expect_scope=getattr(args, "expect_scope", None),
                     stop_after=args.stop_after, **options)
        code = result["verdict"]
        print(code, "|", result["costs"]["calls"], "calls |",
              args.out if code == "PAUSED" else args.out / "final" / "report.html")
        return EXIT[code]
    except (ValueError, TypeError, OSError, KeyError, RecursionError, IndexError) as exc:
        # Do not print unknown keys or product response strings in CI logs.
        hints = {
            "preflight scope changed": "Run plan again and compare scope_id before contacting the target.",
            "extension requires strict queries only": "Use strict read-only checks without reduction.",
            "extension needs a stable passing run": "Review the previous run before starting fresh.",
            "extension scope changed": "Use identical builds, rules and settings, or start a new run.",
            "no unseen input or invalid visit list": "Check coverage. There may be no remaining input.",
            "replay requires the original review bank": "Supply the original --bank including all reviews.",
            "sequence requires explicit test action permission": "Isolated test actions require --allow-test-actions.",
            "missing or unsafe receipt store": "Check the existing --bank file.",
            "wrong oracle or input version": "Check the oracle spec_id and input version.",
            "plan mismatch": "Resume with the same options, builds, engine, bank and inputs.",
            "interrupted call with unknown outcome, start fresh": "Use an empty sandbox and a new output folder.",
            "unclean observation store, start fresh": "Preserve the folder and use a fresh isolated sandbox.",
            "no completed evidence": "Complete or resume the run before verifying.",
        }
        hint = ("Use a new output folder." if isinstance(exc, FileExistsError) else
                hints.get(str(exc), "Check the input format, path and engine version."))
        print("Invalid V3 configuration, path or evidence.", hint, file=sys.stderr)
        return 2
