"""Offline CLI. V3 also supports explicitly selected loopback test adapters and local banks."""
import argparse
import csv
import io
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .contracts import canonical, label, pretty, read, require
from .demo import simulate
from .evaluate import combine, evaluate, event
from .math_tools import motion
from .plan import build
from .report import render


def bundle(report):
    return {"report.json": pretty(report), "report.html": render(report),
            "orbit.json": pretty(event(report))}


def write_new(directory, contents):
    """Names come only from this module. Refuse prior evidence directories."""
    directory.mkdir(parents=True, exist_ok=False)
    for relative, content in contents.items():
        path = directory / relative
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf-8", newline="") as handle:
            handle.write(content)


def summary(report):
    h = report["history"][-1]
    c = h["counts"]
    return (f"{report['revision']} {report['verdict']} | PASS {c['PASS']} | FAIL {c['FAIL']} "
            f"| NOT_RUN {c['NOT_RUN']} | regression {len(h['regressions'])} "
            f"| recurrence {len(h['recurrences'])} | {report['motion']['state']}")


def demo():
    spec = read(Path(__file__).resolve().parents[1] / "examples" / "pilot.json")
    plan = build(spec)
    request = plan.request()
    files = {"jobs.json": pretty(request)}
    messages = []
    for folder, fixed, rev, expected in [("regression", False, "r4", "HOLD"),
                                         ("repaired", True, "r5", "PASS")]:
        evidence = simulate(request, fixed)
        report = evaluate(plan, evidence, rev)
        require(report["verdict"] == expected, "unexpected demo result")
        messages.append(summary(report))
        files[folder + "/observations.json"] = pretty(evidence)
        files.update({folder + "/" + name: text for name, text in bundle(report).items()})
    return files, "SYNTHETIC / " + "\n".join(messages)


def run(args):
    if args.command in ("coverage-jobs","coverage-check"):
        from .coverage_evidence import check, export
        q,plan = read(args.spec),read(args.plan)
        expected = read(args.expect) if args.expect else None
        require(not args.expect or type(expected) is dict,"expected an answer contract")
        if args.command=="coverage-jobs":
            result = export(q,plan,expected)
            message,code = ("READY" if expected else "EXPLORATORY"),0
        else:
            result = check(q,plan,read(args.evidence),args.revision,expected)
            message = result["findings"]["verdict"]
            code = {"PASS":0,"HOLD":1,"INCONCLUSIVE":3}[message]
        return {k+".json":pretty(v) for k,v in result.items()},message,code
    if args.command in ("design", "audit-design"):
        from .coverage_design import design
        from .coverage_audit import audit
        q = read(args.spec)
        creating = args.command == "design"
        plan = design(q) if creating else read(args.evidence)
        proof = audit(q, plan)
        if not proof["verified"]:
            return {"audit.json": pretty(proof)}, "MISMATCH", 1
        files = {"coverage.json": pretty(proof["coverage"])}
        files.update({"plan.json": pretty(plan)} if creating else {"audit.json": pretty(proof)})
        return files, plan["status"], 3 if plan["status"] == "HOLD" else 0
    if args.command == "probe":
        from .witness import probe_plan
        result = probe_plan(read(args.spec))
        message = (f"Fixed {len(result['fixed_budget'])} | pairs "
                   f"{result['pairs_covered']}/{result['pairs_total']} | "
                   f"extended {len(result['pair_complete'])} | model only")
        return {"probe.json": pretty(result)}, message, 0
    if args.command == "witness":
        from .witness import solve
        result = solve(read(args.spec), args.nodes)
        message = f"{result['status']} | witnesses {len(result['witnesses'])} | model only"
        return {"witness.json": pretty(result)}, message, 3 if result["status"] == "UNKNOWN" else 0
    if args.command == 'publication':
        from .publication import Publication
        review = Publication(read(args.spec)).review(read(args.evidence))
        return ({'publication.json':pretty(review)},review['status']+' | '+review['plan']['plan_id'],
                int(review['status']!='PASS'))
    if args.command == 'quantities':
        from .quantities import derive
        reference,scope = derive(read(args.spec))
        return ({'spec.json':pretty(reference),'scope.json':pretty(scope)},
                'PENDING_EVIDENCE | '+scope['manifest_id'],0)
    if args.command == 'reference':
        from .reference import Reference
        material = {}
        for name, path in args.document:
            require(label(name) not in material, 'duplicate document')
            with Path(path).open('rb') as handle:
                material[name] = handle.read(16_000_001)
            require(sum(map(len, material.values())) <= 32_000_000, 'over 32 MB of sources')
        table = Reference(read(args.spec), material)
        report = table.review(read(args.observations))
        message = f"{report['status']} | {report['counts']}"
        return {'reference.json': pretty(report)}, message, int(report['status'] == 'HOLD')
    if args.command=='estimate':
        from .exact_cost import exact_cost
        require(2<=args.dimension<=12 and 1<=args.blocks<=64 and
                0<=args.training<=args.budget,'invalid estimate')
        result = exact_cost(args.blocks,1<<args.dimension,args.budget-args.training)
        data = dict(assumptions='one independent uniform exact fault per block, no side signal',
                    blocks=args.blocks,axes=args.dimension,training=args.training,total=args.budget,
                    execution_cap=8192)
        for name in ('recall','chance'):
            data[name] = dict(percent=float(100*result[name]),fraction=str(result[name]))
        for name in ('mean95','chance95'):
            data[name] = result[name]+args.training
        message = (f"Conditional mean {data['recall']['percent']:.3f}% | "
                   f"chance of 95% {data['chance']['percent']:.3f}% | "
                   f"totals for mean / chance 95% {data['mean95']} / {data['chance95']}")
        return {'estimate.json':pretty(data)},message,0
    if args.command == "adaptive-demo":
        from .adaptive import adaptive
        rows = [dict.fromkeys("abcdef",False) for _ in range(3)]
        def simulator(i,x):
            if i==1 and x['a'] and x['b'] and not x['c']:
                raise ArithmeticError("synthetic")
            return {"state":"on" if x["a"] and x["b"] else "off"}
        report = adaptive(simulator,rows,budget=args.budget,seed=args.seed)
        return {"adaptive.json":pretty(report)}, f"Synthetic / {report['calls']} calls", 0
    if args.command == "interaction-plan":
        from .interactions import blocks, order
        designs=list(blocks(read(args.seeds),args.count,args.dimension,args.seed))
        require(bool(designs), "no eligible design")
        for i,design in enumerate(designs):
            design["axes"]=list(design["changes"])
            design["masks"]=order(args.dimension,args.method,args.seed+i,args.budget)
        return {"interactions.json":pretty(designs)}, f"{len(designs)} blocks, no execution", 0
    if args.command == "experiment-plan":
        from .explore import plan as propose
        steps = propose(read(args.seeds),args.budget)
        return {"proposals.json":pretty(steps)}, f"{len(steps)} proposals, no execution", 0
    if args.command == "claims":
        from .logic import analyze
        items = read(args.pairs)
        require(isinstance(items,list) and 0 < len(items) <= 1000, "expected 1..1000 claims")
        for x in items:
            require(isinstance(x,dict) and set(x) in ({"claim"},{"claim","evidence"}) and
                    all(isinstance(v,str) and v.strip() and len(v)<=4096 for v in x.values()),
                    "use claim and optional evidence strings of 1..4096 characters")
        rows = [analyze(x["claim"],x.get("evidence")) for x in items]
        return {"claims.json":pretty(dict(scope="advisory_only",rows=rows))}, f"{len(rows)} claims", 0
    if args.command in ("context","logic"):
        from dataclasses import asdict
        from .context import ContextModel
        training, observations = read(args.training), read(args.observations)
        from .logic import LogicModel
        model = (LogicModel if args.command == "logic" else ContextModel)(training)
        require(isinstance(observations,list) and 0 < len(observations) <= 1000,
                "expected 1..1000 observations")
        require(len(training)*len(observations)*max(1,len(model.languages)) <= 250000,
                "split the observation batch")
        findings = [model.inspect(row) for row in observations]
        report = dict(scope="advisory_only", rules=[asdict(r) for r in model.rules],
                      language_fields=sorted(model.languages), rows=findings)
        count = sum(bool(x["alerts"]) for x in findings)
        return {args.command+".json":pretty(report)}, f"{count} flagged rows (advisory)", 0
    if args.command == "discover":
        from dataclasses import asdict
        from .discover import discover, audit
        training, observations = read(args.training), read(args.observations)
        require(isinstance(observations, list) and 0 < len(observations) <= 10000,
                "expected 1..10000 observations")
        rules = discover(training)
        require(len(rules) * len(observations) <= 2000000, "split the observation batch")
        findings = [audit(rules, row) for row in observations]
        count = sum(bool(x["alerts"]) for x in findings)
        report = dict(scope="advisory_only", rules=[asdict(r) for r in rules], rows=findings)
        return {"discovery.json": pretty(report)}, f"{len(rules)} candidates / {count} flagged rows (advisory)", 0
    if args.command == "motion":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(("time", "position", "velocity", "acceleration"))
        writer.writerows(motion(args.intervals))
        return {"motion.csv": buffer.getvalue()}, "Normalized motion samples", 0
    if args.command == "demo":
        files, message = demo()
        return files, message, 0
    plan = build(read(args.spec))
    if args.command == "plan":
        request = plan.request()
        # Compact output fits back through the strict reader.
        return {"jobs.json": canonical(request).decode() + "\n"}, f"{len(plan.jobs)} cases / {plan.fingerprint}", 0
    evidence = read(args.evidence)
    if args.previous:
        evidence = combine(read(args.previous), evidence)
    report = evaluate(plan, evidence, label(args.revision))
    return bundle(report), summary(report), 0 if report["verdict"] == "PASS" else 1


def campaign_cli(args,target):
    from .campaign import audit
    from .campaign_report import export
    from .local_demo import registered
    from .sovia import options, unpack
    if args.resume:
        require(args.out is not None and args.request is None,'resume requires only the original output folder')
        original = read(target/'plan.json')
        config = original.get('request',{}) if isinstance(original,dict) else {}
        require(type(config) is dict and all(k in config for k in ('seed','policy','budget')),
                'invalid campaign plan')
        spec,adapter = registered(config.get('adapter'),config['seed'],config['policy'],config['budget'])
        require(spec==config,'only the registered local fixture can resume via CLI')
    else:
        if args.request:
            message = read(args.request)
            settings = options(message)
            name = unpack(message,'SOVIA.QA.REQUEST')['adapter']
            spec,adapter = registered(name,**settings)
        else:
            spec,adapter = registered('local-quota')
    result = audit(spec,adapter,target,resume=args.resume,stop_after=args.stop_after)
    output = export(target,result)
    print(f"{result['status']} | {result['costs']['calls']} calls | {output}")
    if result['status']=='PAUSED':
        return 3
    return 1 if result['status']=='HOLD' else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m quality_engine")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    from . import change_cli
    change_cli.register(sub)
    check = sub.add_parser('verify-run',help='check the latest campaign checkpoint without executing it')
    check.add_argument('folder',type=Path)
    for name, help_text in [("design", "plan binary inputs"),
                            ("audit-design", "check a binary plan against the request"),
                            ("coverage-jobs", "export audited v1 jobs without answers"),
                            ("coverage-check", "review local v1 observations against a binary plan"),
                            ('estimate','estimate independent uniform single-point costs'),
                            ("exchange", "request the next local observation without executing software"),
                            ("campaign", "run or resume the trusted offline audit example"),
                            ("demo", "run synthetic regression and repair"),
                            ("plan", "generate jobs without answer keys"),
                            ("check", "evaluate observed job results"),
                            ("adaptive-demo", "run an offline feedback example"),
                            ("interaction-plan", "propose multivariable experiments"),
                            ("experiment-plan", "propose single-field experiments without executing them"),
                            ("logic", "check event and snapshot consistency"),
                            ("probe", "compare binary neighbor and pairwise plans"),
                            ("witness", "find two feasible inputs or explain a conflict"),
                            ("publication", "check the live and restored states at a recorded boundary"),
                            ("quantities", "derive a finite reference with explicit decimal units"),
                            ("reference", "reconcile observations with pinned document examples"),
                            ("claims", "compare event claims to optional independent evidence"),
                            ("context", "check prose and structured relationships"),
                            ("discover", "learn relationships from clean JSON and flag deviations"),
                            ("motion", "sample the cycloidal motion profile")]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--out", type=Path, help="a new directory (by default runs/<UTC timestamp>)")
        if name=='estimate':
            cmd.add_argument('--blocks',type=int,required=True)
            cmd.add_argument('--dimension',type=int,required=True)
            cmd.add_argument('--budget',type=int,required=True)
            cmd.add_argument('--training',type=int,required=True)
        if name == "exchange":
            cmd.add_argument("spec",type=Path)
            mode = cmd.add_mutually_exclusive_group()
            mode.add_argument("--answer",type=Path)
            mode.add_argument('--stream',action='store_true',help='exchange UTF-8 JSON lines on standard I/O')
        if name == "campaign":
            cmd.add_argument("--resume",action="store_true")
            cmd.add_argument("--request",type=Path,help="SOVIA v1 local request")
            cmd.add_argument("--stop-after",type=int,help="pause after N new calls")
        if name == "adaptive-demo":
            cmd.add_argument("--budget",type=int,default=None)
            cmd.add_argument("--seed",type=int,default=0)
        if name == "interaction-plan":
            cmd.add_argument("seeds",type=Path)
            cmd.add_argument("--method",choices=("rotation","pairwise","random","controlled_rotation","controlled_pairwise","unrotated","by_degree","layered"),default="rotation")
            cmd.add_argument("--count",type=int,default=10)
            cmd.add_argument("--dimension",type=int,default=6)
            cmd.add_argument("--budget",type=int,default=16)
            cmd.add_argument("--seed",type=int,default=0)
        if name == "experiment-plan":
            cmd.add_argument("seeds",type=Path)
            cmd.add_argument("--budget",type=int,default=120)
        if name == "reference":
            cmd.add_argument("spec", type=Path)
            cmd.add_argument("observations", type=Path)
            cmd.add_argument("--document", nargs=2, action="append", default=[], metavar=("ID","PATH"))
        if name == "claims":
            cmd.add_argument("pairs", type=Path)
        if name in ("discover", "context", "logic"):
            cmd.add_argument("training", type=Path)
            cmd.add_argument("observations", type=Path)
        if name == "witness":
            cmd.add_argument("--nodes", type=int, default=20000)
        if name in ("coverage-jobs","coverage-check"):
            cmd.add_argument("spec",type=Path)
            cmd.add_argument("plan",type=Path)
            cmd.add_argument("--expect",type=Path,help="separate local answer contract")
            if name=="coverage-check":
                cmd.add_argument("evidence",type=Path)
                cmd.add_argument("--revision",required=True)
        if name in ("design", "audit-design", "probe", "witness", "plan", "check", "quantities", "publication"):
            cmd.add_argument("spec", type=Path)
        if name in ("audit-design", "check", "publication"):
            cmd.add_argument("evidence", type=Path)
        if name == "check":
            cmd.add_argument("--previous", type=Path, help="earlier observations for the same plan")
            cmd.add_argument("--revision", required=True, help="expected final build ID")
        if name == "motion":
            cmd.add_argument("--intervals", type=int, default=60)
    args = parser.parse_args(argv)
    if args.command == "v3":
        return change_cli.execute(args)
    try:
        if args.command=='verify-run':
            from .receipt import verify_run
            print(pretty(verify_run(args.folder)),end='')
            return 0
        target = args.out or Path("runs") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        if args.command == "exchange":
            from .exchange import advance
            require(args.out is not None,'exchange requires an explicit run folder')
            if args.stream:
                from .exchange import stream
                return stream(read(args.spec),target,sys.stdin.buffer,sys.stdout.buffer)
            result = advance(read(args.spec),target,read(args.answer) if args.answer else None)
            if result['status']=='PAUSED':
                print(f"PAUSED | {target / 'jobs' / (str(result['next_job']['index'])+'.json')}")
                return 3
            print(f"{result['status']} | {target / 'final'}")
            return 1 if result['status']=='HOLD' else 0
        if args.command == "campaign":
            return campaign_cli(args,target)
        files, message, code = run(args)
        write_new(target, files)
        print(message)
        print(f"Output: {target}")
        return code
    except (ValueError, TypeError, OSError, RecursionError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
