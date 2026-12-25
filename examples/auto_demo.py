"""Two local examples of selection from observations, including a silent defect."""
import argparse
from pathlib import Path

from quality_engine.campaign import Adapter,audit
from quality_engine.campaign_report import export


def form(_,row):
    # One input was accidentally disconnected.
    return {"blocked":any(v for k,v in row.items() if k!="a")}


def contract(_,row,output):
    return output=={"blocked":any(row.values())}


def sparse(index,row):
    if index==0 and all(row.values()):
        raise ValueError("synthetic")
    return {"level":"stable"}


def demo(root):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=False)
    for name,fn,judge,n,d,cap in (("form",form,contract,1,8,12),
                                  ("sparse",sparse,None,8,5,112)):
        spec=dict(schema=1,run_id=name,adapter=name,revision="fixture-v1",
                  policy="auto",seed=812,count=n,dimension=d,screen=cap,
                  budget=n+cap+12,clock=0,state="empty",
                  rows=[dict.fromkeys("abcdefgh"[:d],False) for _ in range(n)])
        adapter=Adapter(name,"v1","required-v1" if judge else "none",fn,judge)
        report=audit(spec,adapter,root/name)
        export(root/name,report)
        yield report


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    for result in demo(parser.parse_args().out):
        print(result["run_id"],result["status"],result["costs"]["calls"],result["decision"])
