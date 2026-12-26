"""Chronological views of already verified runs. Never infer a pass from an absent case."""
from html import escape
from pathlib import Path

from .change_extension import link
from .change_report import STATES, VERDICTS, html, _time
from .change_run import verify
from .change_style import CSS
from .contracts import digest, pretty, require


def timeline(runs):
    require(1 <= len(runs) <= 50, "expected one to fifty runs")
    first = runs[0][0]
    scope = digest([first["spec"], first["oracle"]])
    tests, ids, prior_reviews, index = {}, set(), set(), []
    previous = None
    last_stamp = ""
    for position, (plan, result) in enumerate(runs):
        require(scope == digest([plan["spec"], plan["oracle"]]), "different product or oracle")
        require(plan["run_id"] not in ids and plan["stamp"] >= last_stamp,
                "duplicate or unordered run")
        ids.add(plan["run_id"])
        last_stamp = plan["stamp"]
        approvals = {digest(r) for r in plan["reviews"]}
        missing = prior_reviews - approvals
        prior_reviews.update(approvals)
        baseline = plan["targets"][0] if len(plan["targets"]) == 2 else None
        candidate = plan["targets"][-1]
        if plan["prior"] is not None:
            connected = position > 0 and plan["prior"]["parent"] == digest(runs[position-1][1])
            if connected:
                require(plan["prior"] == link(*runs[position-1]), "inconsistent prior visits")
        else:
            connected = previous is None or previous == baseline
        previous = candidate
        index.append(dict(run_id=plan["run_id"], stamp=plan["stamp"], candidate=candidate,
                          baseline=baseline, connected=connected, missing_reviews=len(missing),
                          result_id=digest(result), verdict=result["verdict"], counts=result["counts"],
                          calls=result["costs"]["calls"], unmeasured=len(result["unmeasured"])))
        for row in result["cases"]:
            states = tests.setdefault(row["id"], ["untested"] * len(runs))
            states[position] = row["state"]
        for cid in result["mandatory_missing"]:
            states = tests.setdefault(cid, ["untested"] * len(runs))
            states[position] = "omitted"
    return dict(schema="qe-history/1", project=first["spec"]["project"], scope=scope,
                source_kind=first["spec"]["source_kind"], builds=index, cases=tests,
                continuous=all(b["connected"] and not b["missing_reviews"] for b in index),
                release="NOT_AUTHORIZED")


def render(history):
    builds, cases = history["builds"], history["cases"]
    last = builds[-1]
    state = last["verdict"]
    names = dict(STATES, untested="미검사", omitted="필수 누락")
    columns, links = [], []
    for i, item in enumerate(builds, 1):
        build = escape(item["candidate"]["build"])
        gap = "이전 실행 연결 미확인" if not item["connected"] else ""
        if item["missing_reviews"]:
            gap += f" 검토 기록 {item['missing_reviews']}건 미연결"
        columns.append(f'<th><a href="run-{i}.html">{i:02}<span> · {build}</span></a></th>')
        links.append(f'<li><a href="run-{i}.html">{build}</a> · {VERDICTS[item["verdict"]]}'
                     f' · {item["calls"]}회 호출 · 미관측 {item["unmeasured"]}건'
                     f'<strong class="gap">{gap}</strong></li>')

    def importance(cid):
        return min(list(names).index(s) for s in cases[cid]), cid

    rows = []
    for cid in sorted(cases, key=importance):
        cols = "".join(f'<td class="{s}">{names[s]}</td>' for s in cases[cid])
        rows.append(f"<tr><th>{escape(cid)}</th>{cols}</tr>")
    chain = "판본 연결 확인" if history["continuous"] else "판본 또는 검토 기록 확인 필요"
    source = "합성 입력" if history["source_kind"] == "synthetic" else "관측 입력"
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>QE · 검사 이력</title><style>{CSS}
a{{color:#164c88}}.gap{{color:#a54029;margin-left:10px;font-size:14px;letter-spacing:0}}
li{{margin:8px 0}}.scroll td{{min-width:110px}}.scroll th{{min-width:112px}}
.regression,.recurrence,.existing,.violation,.omitted{{background:#ffebe5;color:#97271d}}
.fixed{{background:#d6f6e9;color:#076146}}.pass{{color:#126458}}.untested{{color:#687690}}
.flaky,.unknown,.review,.repair_pending{{color:#844e00;background:#fff3d9}}
@media(max-width:650px){{.compact{{table-layout:fixed;font-size:13px}}
.scroll .compact th,.scroll .compact td{{min-width:0;padding:6px 3px}}
.compact th span{{display:none}}ol{{padding-left:22px}}}}
</style></head><body><main>
<header><strong>IL LABS / QE</strong><span>V3　 판본 이력</span><time>{_time(last["stamp"])}</time></header>
<section class="hero"><div class="kicker">{escape(history["project"])}　/　{source}</div>
<h1 class="{state}">최근 검사 · {VERDICTS[state]}</h1>
<p>{len(builds)}개 실행　·　관찰 대상 {len(cases)}건　·　{chain}</p></section>
<section><h2>실행별 근거</h2><ol>{''.join(links)}</ol>
<p>판본 이름을 선택하면 해당 실행의 입력, 기대값, 관찰 기록을 확인할 수 있습니다.</p></section>
<section><h2>같은 입력의 변화</h2>
<p>미검사와 필수 누락은 통과로 집계하지 않습니다. 재발은 검토된 회귀 사례에만 표시합니다.</p>
<div class="scroll"><table class="{'compact' if len(builds) <= 3 else 'wide'}"><thead><tr><th>사례</th>{''.join(columns)}</tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>
<footer>로컬 증거 일치 확인　/　독립 인수 미실시　/　출시 권한 없음</footer></main></body></html>"""


def write_history(folders, output):
    require(1 <= len(folders) <= 50, "expected one to fifty runs")
    runs = [verify(folder) for folder in folders]
    history = timeline(runs)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    files = {"index.html": render(history), "history.json": pretty(history)}
    for i, (plan, result) in enumerate(runs, 1):
        files[f"run-{i}.html"] = html(plan, result)
    for name, data in files.items():
        with (output/name).open("xb") as f:
            f.write(data.encode("utf8"))
    return history
