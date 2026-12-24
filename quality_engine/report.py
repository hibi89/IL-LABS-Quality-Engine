"""Self-contained, script-free field report. Escaped labels, no raw application values."""
from html import escape

STATES = {"AT_TARGET": "목표 도달", "AWAY": "목표에서 멀어짐", "CLOSER": "목표에 접근",
          "INCOMPLETE": "측정 누락", "LATERAL": "같은 거리", "STALLED": "변화 없음",
          "BASELINE": "첫 측정"}

ISSUES = {"wrong_decision": "판정 코드 오류", "invalid_decision": "판정 형식 오류",
          "invalid_reason": "사유 누락 또는 형식 오류", "incompatible_reason": "다른 판정 사유",
          "unverified_reason": "미등록 문구 · 사람 검토 필요",
          "wrong_facts": "업무 판단 불일치", "outside_band": "화면 허용 오차 초과",
          "value_mismatch": "기대값 불일치", "missing_evidence": "증거 누락",
          "timeout": "시간 초과", "unavailable": "환경 미확인", "crash": "실행 오류"}


def fmt(x, unit=""):
    return "—" if x is None else f"{x:.2f}{unit}"


def trace(history):
    """Show pass and fail counts per run, without interpreting missing results as failures."""
    rows = []
    for h in history[-10:]:
        p, f, n = (h["counts"][s] for s in ("PASS", "FAIL", "NOT_RUN"))
        total = p + f + n
        rows.append(f'<div class="step"><code>{escape(h["revision"])}</code>'
                    f'<div class="bar"><i style="width:{100*p/total}%"></i>'
                    f'<b style="width:{100*f/total}%"></b></div>'
                    f'<span>{p} / {f} / {n}</span></div>')
    return "".join(rows)


def render(report):
    current = report["history"][-1]
    counts = current["counts"]
    state = report["verdict"]
    tone = "bad" if state == "HOLD" else "good"
    source = "합성 시험" if report["source"] == "synthetic" else "로컬 관측"
    motion = report["motion"]
    coverage = report["coverage"]
    line = (f'환경 {coverage["selected_rows"]} / {coverage["total_rows"]}조합 · '
            f'조건 쌍 {coverage["covered_pairs"]} / {coverage["pairs"]}개 포함'
            if coverage else "환경 조합 미사용")
    parts = []
    for name, part in current["parts"].items():
        parts.append(f'<tr><td><code>{escape(name)}</code></td><td>{part["met"]} / '
                     f'{part["requirements"]}</td><td>{part["passed"]} / {part["cases"]}</td>'
                     f'<td>{part["failed"]}</td><td>{part["missing"]}</td></tr>')
    by_id = {r["id"]: r for r in report["details"]}
    regressions = set(current["regressions"])
    repeats = set(current["recurrences"])
    errors = []
    for case in report["next_cases"]:
        row = by_id[case]
        tag = ("재발" if case in repeats else "회귀" if case in regressions
               else "미실행" if row["status"] == "NOT_RUN" else "실패")
        reason = " · ".join(ISSUES[k] for k in row["issues"])
        delta = ", ".join(f"{escape(name)} {v:+.3g}" for name, v in row.get("delta", {}).items())
        if "cosine" in row:
            delta += f' · cos {fmt(row["cosine"])}'
        errors.append(f"<tr><td><code>{escape(case)}</code></td><td>{tag}</td>"
                      f"<td>{reason}</td><td>{delta or '—'}</td></tr>")
    table = ('<div class="wrap"><table><thead><tr><th>사례 ID</th><th>상태</th>'
             '<th>원인</th><th>실측 − 목표</th></tr></thead><tbody>'
             + "".join(errors) + "</tbody></table></div>" if errors else
             "<p>이 범위에서 남은 실패와 미실행이 없습니다.</p>")
    guidance = ("아래 ID로 입력을 재현하고 이전 판본과 비교하세요." if errors else
                "별도 환경 시험과 독립 인수 검증 상태를 확인하세요.")
    return f"""<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{escape(report["project"])} · {escape(report["revision"])} · {state}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f9;color:#172539;font:15px/1.6 system-ui,'Malgun Gothic',sans-serif}}
main{{max-width:1024px;margin:auto;padding:36px 24px}}header,section{{background:white;border:1px solid #dbe1e9;border-radius:14px;padding:24px;margin:16px 0}}
nav,.row,.step{{display:flex;justify-content:space-between;align-items:center;gap:16px}}
nav{{font-size:12px;font-weight:750;letter-spacing:.09em;color:#314561}}nav b{{color:#1554a1}}
h1{{font-size:clamp(21px,4vw,32px);letter-spacing:-.035em;margin:0;overflow-wrap:anywhere}}
h2{{font-size:17px;margin:0 0 12px}}p,small,footer{{color:#516178}}p{{margin:6px 0}}
.stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:24px 0 0}}
.stats div{{border-top:1px solid #dbe1e9;padding-top:12px}}strong{{font-size:27px;display:block;font-variant-numeric:tabular-nums}}
.good{{color:#00715e}}.bad{{color:#b33521}}.pill{{background:#f1f4f8;padding:6px 16px;border-radius:6px;font-weight:bold}}
.bar{{background:#dbe1e9;border-radius:3px;display:flex;flex:1;overflow:hidden;height:12px}}
.bar i{{background:#138575}}.bar b{{background:#d65537}}
.step{{margin:14px 0}}.step code{{width:19%;overflow-wrap:anywhere}}.step span{{min-width:112px;text-align:right;font-variant-numeric:tabular-nums}}
.wrap{{overflow:auto}}table{{width:100%;border-collapse:collapse;white-space:nowrap;text-align:left;font-size:14px}}
th,td{{padding:10px;border-bottom:1px solid #e4e8ed;font-variant-numeric:tabular-nums}}th{{background:#f5f7fa}}
code{{font-family:Consolas,monospace;font-size:14px}}footer{{overflow-wrap:anywhere;font-size:12px}}
@media(max-width:640px){{main{{padding:16px 10px}}header,section{{padding:16px}}.stats{{grid-template-columns:1fr 1fr}}.row{{flex-wrap:wrap}}}}
@media print{{body{{background:#fff}}.wrap{{overflow:visible}}tr,.step{{break-inside:avoid}}}}
</style>
<main>
<nav><b>IL LABS &nbsp; / &nbsp; QUALITY ENGINE</b><span>{source} · V1</span></nav>
<header><div class="row"><h1>{escape(report["project"])} · {escape(report["revision"])}</h1>
<span class="pill {tone}">{state}</span></div>
<p>{guidance} 이 판정은 입력한 시험에만 적용됩니다.</p>
<div class="stats"><div>통과<strong class="good">{counts["PASS"]}</strong></div>
<div>실패<strong class="bad">{counts["FAIL"]}</strong></div><div>미실행<strong>{counts["NOT_RUN"]}</strong></div>
<div>실패 중 재발<strong>{len(repeats)}</strong></div></div></header>
<section><div class="row"><h2>최근 판본별 시험 결과</h2><small>통과 / 실패 / 미실행</small></div>
{trace(report["history"])}
<p><b>{STATES[motion["state"]]}</b> · 목표 거리 감소 {fmt(motion.get("gain"))}
 · 이동 효율 {fmt(motion.get("efficiency"))} · 방향 전환 {fmt(motion.get("turn_deg"), "°")}</p>
<small>직전 판본 대비 회귀 {len(regressions)}건 · 복구 {len(current["fixed"])}건 · 증거 소실 {len(current["lost_evidence"])}건</small></section>
<section><h2>파트별 요구 충족</h2><p>{line}</p><div class="wrap"><table><thead><tr>
<th>파트</th><th>충족 요구</th><th>통과 사례</th><th>실패</th><th>미실행</th></tr></thead>
<tbody>{"".join(parts)}</tbody></table></div>
<p>요구 충족률 평균 {fmt(current["mean"], "%")} · 최저 {fmt(current["minimum"], "%")}</p>
<small>같은 요구의 변형을 모두 통과해야 한 번 인정합니다. 실패나 미실행이 있으면 평균에 관계없이 보류합니다.</small></section>
<section><h2>다시 확인할 사례</h2>{table}</section>
<footer>계획 ID &nbsp; {report["plan_id"]}<br>관측 ID &nbsp; {report["evidence_id"]}<br>
화면 수치는 외부에서 전달받은 관측값입니다. 독립 검수와 배포 승인은 별도입니다.</footer>
</main></html>
"""
