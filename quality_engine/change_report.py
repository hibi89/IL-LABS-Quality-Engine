"""Offline evidence views and a publication-safe, count-only CI summary."""
from html import escape

from .change_plan import prepare
from .change_spec import copy_json, validate, validate_rules
from .contracts import canonical, digest, keys, label, pretty, require
from .plan_events import test_plan

STATES = {
    "recurrence": "승인 사례 재발", "regression": "새 회귀", "existing": "기존 위반",
    "violation": "규칙 위반", "flaky": "간헐적 현상", "unknown": "판정 보류",
    "review": "변경 검토", "repair_pending": "수정 검토 중", "fixed": "수정 확인",
    "sampled": "단회 관찰", "pass": "통과",
}
REASONS = {
    "approved": "등록한 회귀", "mandatory": "필수 조건", "pairs": "조합 보장",
    "independent": "독립 표본", "state_path": "상태 경로", "boundary": "경계값",
    "coverage": "미검사 조합", "isolation": "단독 변경", "neighbor": "인접 대조",
    "control": "대조 입력", "reduce": "조건 축소", "replay": "재현 대상",
}
STOPS = {"timeout": "시간 한도 도달", "reset_failed": "초기화 불일치로 쓰기 중단",
         "mandatory_gap": "필수 검사 누락", "independent_gap": "독립 표본 누락"}
VERDICTS = {"HOLD": "결함 확인", "PASS": "검사 범위 통과", "INCOMPLETE": "검사 미완료"}


def events(plan, result, target):
    spec = plan["spec"]
    cases, fixed, _, _ = prepare(plan)
    context = dict(run_id=plan["run_id"], tenant_alias=spec["tenant"],
                   source_kind=spec["source_kind"], input_version=spec["input_version"],
                   policy_version="qe-v3." + result["strategy"] + "." + plan["effort"],
                   build_ref=target["build"],
                   engine_version=plan["engine"], plan_version=result["plan_id"], seed=plan["seed"])
    selected = dict(fixed)
    selected.update({r["id"]: r["reason"] for r in result["cases"]})
    batch = []
    for cid, why in selected.items():
        reason = "fixed" if cid in fixed else why if why in ("boundary", "independent") else "qe"
        row = test_plan(context, event_id=digest([plan["run_id"], target["build"], cid]),
                        case_id=cid, observed_at=plan["stamp"], reason=reason,
                        budget=2*(cases[cid].cost + (target["transport"] == "loopback")))
        batch.append(row)
    return context, batch


def replay_record(plan, result):
    chosen = [c["id"] for c in result["cases"] if c["state"] not in ("pass", "sampled")]
    record = dict(schema="qe-replay/1", spec=plan["spec"], oracle=plan["oracle"],
                  source=result["plan_id"], targets=plan["targets"],
                  review_proofs=[digest(row) for row in plan["reviews"]],
                  cases=chosen or [c["id"] for c in result["cases"]], seed=plan["seed"])
    return dict(record=record, checksum=digest(record))


def unpack_replay(envelope):
    keys(envelope, ("record", "checksum"))
    record = envelope["record"]
    keys(record, ("schema", "spec", "oracle", "source", "targets", "cases", "seed",
                  "review_proofs"))
    require(record["schema"] == "qe-replay/1" and digest(record) == envelope["checksum"],
            "damaged replay")
    cases = validate(record["spec"])
    validate_rules(record["spec"], record["oracle"])
    proofs = record["review_proofs"]
    require(type(proofs) is list and all(len(label(p)) == 64 for p in proofs)
            and len(set(proofs)) == len(proofs), "invalid review proofs")
    require(type(record["cases"]) is list and record["cases"] and
            all(type(cid) is str and cid in cases for cid in record["cases"]),
            "nothing to replay or invalid cases")
    return copy_json(record)


def ci_summary(result):
    c = result["counts"]
    required = len(result["mandatory_missing"]) + sum(r["mandatory"] for r in result["cases"])
    lines = ["### QE · " + result["verdict"], "",
             "| Check | Count |", "| --- | ---: |"]
    lines.extend(f"| {key} | {c[key]} |" for key in STATES if key in c)
    lines += [f"| Calls | {result['costs']['calls']} |",
              f"| Mandatory missing | {len(result['mandatory_missing'])} |",
              f"| Unmeasured | {len(result['unmeasured'])} |", "",
              "Mandatory checks " + ("not specified." if not required else
                                     "passed." if result["mandatory_ok"] else "incomplete or failed."),
              "Local evidence only. No release authorization.", ""]
    return "\n".join(lines)


def _val(value):
    if value is None:
        return "미확인"
    if type(value) is bool:
        return "true" if value else "false"
    return escape(str(value))


def _card(row, labels, expanded=False):
    state = row["state"]
    shade = "bad" if row["failed"] else ("good" if state in ("pass", "fixed") else "warn")
    inputs = " · ".join(f"{escape(k)}={int(v)}" for k, v in row["inputs"].items())
    steps = " → ".join(escape(v) for v in row["steps"])
    headers = "".join(f"<th>{escape(label)}</th>" for label in labels)
    table = ""
    fields = [(rule["field"], key, rule["value"]) for key, rule in row["expected"].items()]
    fields.extend((field, "—", None) for field in row["missing"])
    for field, key, expected in fields:
        cols = ""
        for i, samples in enumerate(row["samples"]):
            vals = [_val(trial["value"][field]) if trial["status"] == "ok"
                    else escape(trial["status"]) for trial in samples]
            failed = row["failed"] if i == len(labels)-1 else row["before_failed"]
            style = ' class="mismatch"' if key in failed else ""
            cols += f"<td{style}>" + " / ".join(vals or ["미실행"]) + "</td>"
        table += f"<tr><td>{escape(field)} · {escape(key)}</td><td>{_val(expected)}</td>{cols}</tr>"
    basis = "필수" if row["mandatory"] else "추가"
    why = escape(REASONS.get(row["reason"], row["reason"]))
    detail = ("단회 관찰입니다. 반복 안정성은 확인하지 않았습니다." if state == "sampled"
              else "관찰값은 1차 / 2차 순서입니다.")
    notes = "".join(f"<p>{escape(build)} · 반복값 변동　{escape(', '.join(fields))}</p>"
                    for build, fields in zip(labels, row["unstable_fields"]) if fields)
    for code, text in (("introduced", "새 회귀"), ("existing", "기존 위반"),
                       ("unclassified", "위반 시작 시점 미확인"), ("recurring", "승인 사례 재발")):
        if row[code]:
            notes += f"<p>{text}　{escape(', '.join(row[code]))}</p>"
    return f"""<details class="card {shade}" data-state="{state}"{' open' if expanded else ''}>
<summary><b>{STATES[state]}</b><code>{escape(row['id'])}</code>
<span>{basis} · {why} · {row['calls']}회</span></summary>
<div class="body"><div class="muted">입력</div><code>{inputs}</code>
{f'<p>초기화 → {steps} → 상태 조회</p>' if steps else ''}
<div class="scroll"><table class="observed"><thead><tr><th>관찰값 · 규칙</th><th>기대값</th>{headers}</tr></thead>
<tbody>{table}</tbody></table></div>
{notes}<small>{detail} 최초 호출 #{row['first_call']}</small></div></details>"""


def _highlight(row):
    if row["failed"]:
        rule = (row["recurring"] or row["introduced"] or row["failed"])[0]
        answer = row["expected"][rule]
        field = answer["field"]
        value = row["samples"][-1][0]["value"][field]
        return (f'{escape(row["id"])} · {escape(field)}　기대 {_val(answer["value"])} / '
                f'관측 {_val(value)}　·　2회 재현')
    if row["state"] == "fixed":
        rule = row["before_failed"][0]
        field = row["expected"][rule]["field"]
        values = [_val(group[0]["value"][field]) for group in row["samples"]]
        return f'{escape(row["id"])} · {escape(field)}　수정 전 {values[0]} → 수정 후 {values[1]}'
    return {"flaky": "반복했을 때 결과가 달라졌습니다. 초기 상태와 시점을 확인하세요.",
            "review": "버전별 응답이 다릅니다. 기대값이 없는 항목을 검토하세요.",
            "unknown": "관찰 기록 또는 기대값이 부족합니다. 해당 입력을 다시 확인하세요.",
            "repair_pending": "수정 전후 차이는 확인했습니다. 필수 검사가 남아 있습니다."}.get(row["state"], "")


def _time(value):
    return escape(value[:16].replace("T", " ")) + " UTC"


def _progress(result):
    info = result["progress"]
    if not info:
        return ""
    return (f'<p class="note">같은 판본의 {info["round"]}번째 조회입니다. '
            f'이번에 새 입력 {info["new"]}건을 관찰했습니다. '
            f'누적 방문 {info["visited"]}건 · 누적 {info["calls"]}회 호출. '
            '판정과 아래 미관측 목록에는 이번 실행만 반영합니다.</p>')


def html(plan, result):
    from .change_style import CSS, FILTER
    spec = plan["spec"]
    labels = [t["build"] for t in plan["targets"]]
    counts = result["counts"]
    verdict = result["verdict"]
    cost = result["costs"]
    cases = result["cases"]
    n = len(cases) + len(result["skipped"])
    failures = sum(bool(c["failed"]) for c in cases)
    tiles = [("재현된 위반 사례", failures), ("수정 확인", counts.get("fixed", 0)),
             ("미관측·불완전", len(result["unmeasured"])), ("호출 사용", f"{cost['calls']} / {cost['budget']}")]
    ordered = sorted(cases, key=lambda r: (list(STATES).index(r["state"]),
                                          r["mask"].bit_count(), r["first_call"]))
    highlight = _highlight(ordered[0]) if ordered else ""
    cards = "".join(_card(row, labels, i == 0 and bool(highlight))
                    for i, row in enumerate(ordered))
    controls = "".join(f'<option value="{key}">{STATES[key]} ({counts[key]})</option>'
                       for key in STATES if key in counts)
    rows = "".join(f"<tr><td>{escape(name)}</td><td>{v['observed']} / {v['feasible']}</td>"
                   f"<td>{v['pairs']} / {v['possible_pairs']}</td></tr>"
                   for name, v in result["coverage"].items())
    reduced = "".join(f"<li>{escape(s['rule'])} · {escape(s['original'])} → "
                      f"{escape(s['reduced'])} · 대조 {len(s['tried'])}건</li>" for s in result["reductions"])
    source = plan["oracle"]
    provenance = (escape(source["source"]) + " · " + escape(source["version"])) if source else "없음"
    stops = " · ".join(STOPS[s] for s in result["stop"])
    gaps = ", ".join(escape(c) for c in result["unmeasured"]) or "없음"
    required = len(result["mandatory_missing"]) + sum(r["mandatory"] for r in cases)
    fixed = ("미지정" if not required else
             f"{required}건 충족" if result["mandatory_ok"] else f"{required}건 중 미충족 있음")
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>QE · {escape(spec['project'])} · {VERDICTS[verdict]}</title><style>{CSS}</style></head>
<body><main><header><strong>IL LABS / QE</strong><span>V3　 변경 검사</span><time>{_time(plan['stamp'])}</time></header>
<section class="hero"><div class="kicker">{escape(spec['project'])}　/　{'합성 입력' if spec['source_kind']=='synthetic' else '관측 입력'}</div>
<h1 class="{verdict}">{VERDICTS[verdict]}</h1><p class="build">{' → '.join(escape(x) for x in labels)}</p>
{f'<p class="signal">{highlight}</p>' if highlight else ''}
<p>필수 검사 {fixed}　·　선택 {len(cases)} / {n}건　·　{escape(result['strategy'])} / {plan['effort']}</p>
{f'<p class="notice">{stops}</p>' if stops else ''}</section>
<div class="tiles">{''.join(f'<div><span>{k}</span><b>{v}</b></div>' for k,v in tiles)}</div>
<p class="note">입력별 사례 수입니다. 같은 원인이 여러 사례에 나타날 수 있습니다. 확인 범위는 선언한 입력과 규칙에 한정됩니다.</p>
{_progress(result)}
{f'<p class="note">단회 관찰 {len(result["sampled"])}건은 반복 안정성을 확인하지 않았습니다.</p>' if result["sampled"] else ''}
<section><div class="line"><h2>판정과 재현 조건</h2><select aria-label="판정 필터"><option value="">전체 ({len(cases)})</option>{controls}</select></div>
<p>기대값 출처　{provenance}</p>{cards or '<p>관측한 사례가 없습니다.</p>'}
{f'<h3>조건 축소</h3><ul>{reduced}</ul><p>하나씩 끈 조건만 대조했습니다. 최소 조합은 보장하지 않습니다.</p>' if reduced else ''}</section>
<section><h2>검사 범위</h2><table><thead><tr><th>동작</th><th>관측 / 가능</th><th>입력 쌍 / 가능</th></tr></thead><tbody>{rows}</tbody></table>
<details><summary>관측이 끝나지 않은 입력 ({len(result['unmeasured'])})</summary><p>{gaps}</p></details></section>
<section><h2>실행 근거</h2><p>재현 파일 <code>replay.json</code>　·　판정 원본 <code>report.json</code></p>
<p>호출 시간 {cost['callback_ns']/1e6:,.2f} ms / {plan['timeout_ms']:,} ms　·　시드 {plan['seed']}</p>
<p>사전 조건 <code>{result['scope_id']}</code></p>
<p>계획 <code>{result['plan_id']}</code></p><p>증거 <code>{result['evidence_id']}</code></p></section>
<footer>로컬 검사 결과　/　독립 인수 미실시　/　출시 권한 없음</footer></main><script>{FILTER}</script></body></html>"""


def artifacts(plan, result):
    files = {"report.json": pretty(result), "report.html": html(plan, result),
             "ci.md": ci_summary(result), "replay.json": pretty(replay_record(plan, result))}
    for i, target in enumerate(plan["targets"]):
        _, batch = events(plan, result, target)
        if batch:
            files[f"plans-{i}.json"] = pretty(batch)
    return files
