"""QE-W07E, exhaustive synthetic functional controls for the existing v1 scorer."""
from collections import Counter,defaultdict
from itertools import product
from random import Random
from time import perf_counter_ns,process_time_ns

from quality_engine.adapter import capture
from quality_engine.contracts import pretty,require
from quality_engine.evaluate import evaluate
from quality_engine.plan import build
from .time_exchange import peak_bytes


def reference(x):
    subtotal = sum((1+x[a])*(100+100*x[b]) for a,b in zip("ABC","DEF"))+200*x["G"]
    return subtotal+(subtotal//10 if x["H"] else 0)


def charge(x):
    lines = [100*(1+x[b]) for a,b in zip("ABC","DEF") for _ in range(1+x[a])]
    if x["G"]:
        lines.extend([100,100])
    return sum(value*(11 if x["H"] else 10)//10 for value in lines)


def experiment(reps=range(17000,17150)):
    wall,cpu = perf_counter_ns(),process_time_ns()
    rows = [dict(zip("ABCDEFGH",bits)) for bits in product((0,1),repeat=8)]
    def contract(bias):
        cases = [dict(input=x,expect=reference(x)+bias*x["A"]) for x in rows]
        return build(dict(schema=1,project="billing",checks=[
            dict(id="total",part="functional",cases=cases)]))
    plans = [contract(False),contract(True)]
    counts = defaultdict(Counter)
    for rep in reps:
        rng = Random(rep)
        a,b = rng.sample("ABCDEFGH",2)
        p,q = rng.randrange(2),rng.randrange(2)
        for version in ("clean","mutant","missing","biased"):
            inject = version in ("mutant","missing")
            def run(x):
                return charge(x)+int(inject and x[a]==p and x[b]==q)
            plan = plans[version=="biased"]
            jobs = plan.request()
            if version=="missing":
                jobs["jobs"] = [j for i,j in enumerate(jobs["jobs"]) if (i+rep)%5]
            result = capture(jobs,version,run)
            evidence = dict(schema=1,project=plan.project,source="synthetic",
                            plan_id=plan.fingerprint,runs=[result])
            report = evaluate(plan,evidence,version)
            for x,item in zip(rows,report["details"],strict=True):
                positive = inject and (x[a],x[b])==(p,q)
                if item["status"]=="NOT_RUN":
                    key = "missing_positive" if positive else "missing_negative"
                elif item["status"]=="PASS":
                    key = "fn" if positive else "tn"
                else:
                    key = "tp" if positive else "fp"
                counts[version][key] += 1
    def pct(a,b):
        return round(100*a/b,4) if b else None
    summary = {}
    for version,c in counts.items():
        require(c.total()==256*len(reps),"missing control")
        tp,fp,tn,fn = (c[k] for k in ("tp","fp","tn","fn"))
        summary[version] = dict(tp=tp,fp=fp,tn=tn,fn=fn,missing_positive=c["missing_positive"],
             missing_negative=c["missing_negative"],precision=pct(tp,tp+fp),
             recall=pct(tp,tp+fn),fpr=pct(fp,fp+tn),confirmed=pct(tp,tp+fn+c["missing_positive"]),
             calls=tp+fp+tn+fn)
    return dict(reps=len(reps),results=summary,wall_ns=perf_counter_ns()-wall,
                cpu_ns=process_time_ns()-cpu,peak=peak_bytes())


if __name__=="__main__":
    print(pretty(experiment()),end="")
