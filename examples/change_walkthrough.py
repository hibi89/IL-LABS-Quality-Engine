"""Self-contained synthetic walkthrough. No project, bank or target can be supplied."""
import argparse
from pathlib import Path

from quality_engine.change_demo import STAGES, shop, target
from quality_engine.change_history import write_history
from quality_engine.change_registry import approve
from quality_engine.change_report import unpack_replay
from quality_engine.change_run import run
from quality_engine.contracts import read, require


def walkthrough(out, *, simulate_review=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    spec, oracle = shop()
    broken, repair, again = [out/name for name in ("01-detection", "02-fix", "03-return")]

    def check(stage, path, **kwargs):
        targets = [target(name) for name in STAGES[stage]]
        return run(spec, oracle, targets, path, budget=144, **kwargs)

    first = check("broken", broken, shrink=32)
    require(first["verdict"] == "HOLD", "expected the injected checkout fault")
    replay = unpack_replay(read(broken/"final/replay.json"))
    fixed = check("repair", repair, replay=replay["cases"])
    require(fixed["verdict"] == "PASS", "expected a repaired demonstration")
    folders = [broken, repair]
    if simulate_review:
        bank = out/"synthetic-review.sqlite"
        approve(repair, bank, "order.3", "simulation", "demo-only")
        last = check("again", again, bank=bank)
        require(last["counts"].get("recurrence") == 1, "expected the synthetic recurrence")
        folders.append(again)
    result = write_history(folders, out/"history")
    require(result["continuous"], "inconsistent demonstration history")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--simulate-review", action="store_true",
                        help="simulate a review only inside the newly created synthetic directory")
    args = parser.parse_args()
    walkthrough(args.out, simulate_review=args.simulate_review)
    print("SYNTHETIC ONLY |", args.out/"history/index.html")
