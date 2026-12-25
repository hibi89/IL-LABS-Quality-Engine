"""Offline, local-only campaign report. No external assets or executable payloads."""
import csv
from html import escape
from io import StringIO
from pathlib import Path

from .contracts import pretty, require
from .sovia import consume, result_message


def _table(report):
    output = StringIO()
    writer = csv.writer(output,lineterminator='\n')
    columns = ('index','block','mask','status','verdict','input_id','observation_id')
    writer.writerow(columns)
    for case in report.get('cases',[]):
        writer.writerow([case[k] for k in columns])
    return output.getvalue()


def render(report):
    def safe(value):
        return escape(str(value))
    costs = report['costs']
    proof = report.get('repair') or {}
    minimal = report.get('minimum') or {}
    counts = report.get('counts',{})
    def metric(title,value):
        return f'<div><span>{safe(title)}</span><strong>{safe(value)}</strong></div>'
    facts = ''.join([metric('사용 호출',f"{costs['calls']} / {costs['budget']}"),
                     metric('개별 불일치' if report.get('pairs') else '명세 불일치',counts.get('FAIL',0)),
                     metric('미확인 후보',counts.get('CANDIDATE',0)),
                     metric('미탐색 조합',report.get('not_run','미산정'))])
    names = {'training':'기준 입력','search':'탐색','stability':'안정성 확인',
             'comparison':'전이 비교','reproduction':'재현·축소','verification':'사본 검증','recheck':'기존 관측 재검사',
             'recovery':'실제 상태 대조',
             'intervention':'수치 개입','timeline':'순서 시험','timeline_replay':'순서 재현',
             'timeline_reduce':'순서 축소','pair_reproduction':'입력 쌍 재현'}
    phases = ''.join(f'<li>{safe(names.get(k,k))} <b>{v}</b></li>' for k,v in costs['phases'].items())
    def location(c):
        if c.get('scenario')=='recovery' and report.get('recovery',{}).get('evidence')==c['observation_id']:
            return '복구','상태'
        if 'scenario' in c:
            return '순서',safe(c['scenario'])
        return (c['block'],c['mask']) if c['block'] is not None else ('수치','—')
    cases = ''.join(f"<tr><td>{location(c)[0]}</td><td>{location(c)[1]}</td><td>{safe(c['status'])}</td>"
                    f"<td>{safe(c['verdict'])}</td></tr>" for c in report.get('cases',[]))
    explanation = {'PAUSED':'호출 사이에서 멈췄습니다. 같은 계획과 실행 폴더로 재개할 수 있습니다.',
                   'HOLD':'원본 판정을 보류합니다. 사본의 수정 검증 결과는 아래에서 별도로 확인하세요.',
                   'OBSERVED_PASS':'실행한 범위에서 명세가 일치했습니다. 전체 기능과 출시 여부는 별도 검토가 필요합니다.'}
    changes = (', '.join(map(str,minimal['changes'])) if minimal.get('reason')=='reproduced'
               else '미확인')
    state = report['status']
    heading = {'PAUSED':'일시 정지','HOLD':'판정 보류','OBSERVED_PASS':'관측 범위 통과'}[state]
    proof_status = {'VERIFIED_CANDIDATE':'수정 전 실패, 수정 후 통과', 'HOLD':'추가 확인 필요'}.get(
        proof.get('status'),'미실행')
    scope = {'smallest_within_changes':'변경 항목 안에서 가장 작은 조합',
             'one_deletion':'한 항목씩 빼면 재현되지 않음'}.get(minimal.get('minimality'),'미확인')
    rule_block = ''
    coverage = report.get('rule_coverage',{})
    if any(coverage.get('detected',[])):
        def code(name):
            return safe(name or '이름 없음')
        def one(row):
            ok = row['reason']=='reproduced'
            extent = {'smallest_within_changes':'최소 조합 확인','one_deletion':'한 항목씩 제거해 확인'}
            size = extent.get(row['minimality'],'최소성 미확인')
            fields = ', '.join(map(str,row['changes'])) if ok else '재현 미확인'
            return (f"<li><b>{code(row['rule_id'])}</b>　{safe(fields)} · {size} · "
                    f"{row['calls']}회</li>")
        attempts = ([minimal] if minimal else [])+report['additional_minima']
        lines = ''.join(map(one,attempts))
        missing = ', '.join(map(code,coverage['not_run'])) or '없음'
        rule_block = (f'<section><h2>규칙별 재현</h2><ul>{lines}</ul>'
                      f'<p>재현 미실행　{missing}</p>'
                      '<small>각 규칙의 첫 실패를 조사했습니다. 여러 규칙에 원인이 하나일 수 있습니다.</small></section>')
    issues = [x for x in report.get('cases',[]) if x['verdict']!='PASS']
    attention = ''.join(f"<li>입력 {x['index']} · {location(x)[0]} / {location(x)[1]} <b>{safe(x['verdict'])}</b></li>"
                        for x in issues[:6])
    highlights = f'<ul>{attention}</ul>' if issues else ''
    reasons = {'baseline_unavailable':'기준 입력을 실행할 수 없습니다.',
               'unstable':'같은 입력에서 응답이 바뀌어 검증을 보류합니다.',
               'restore_failed':'초기 상태 복원에 실패해 추가 시험을 중단했습니다.',
               'unstable_trace':'같은 순서로 다시 실행한 결과가 달라졌습니다.',
               'failed_control':'대조 입력도 실패해 변경 원인을 좁힐 수 없습니다.',
               'inconsistent_observations':'고정 시험 외의 기존 관측을 모두 확인하지 못했습니다.',
               'inconsistent_candidate':'사본 응답과 원래 불일치의 연결을 확인하지 못했습니다.',
               'unlinked_candidate':'발견한 실패와 수정 검증 사례가 연결되지 않았습니다.'}
    change = proof.get('impact') or {}
    impact_note = ''
    if change:
        targets = ', '.join(change.get('modified',[])+change.get('added',[])+change.get('removed',[]))
        bindings = ', '.join(change.get('bindings',[]))
        context = (f'바뀐 모듈 변수　{safe(bindings)}<br>' if bindings else '')
        previous = ', '.join(change.get('previous',{}).get('affected',[]))
        current = ', '.join(change.get('current',{}).get('affected',[]))
        impact_note = (f'<section><h2>변경 영향 추정</h2><p>상태　{safe(change["status"])}<br>'
                       f'바뀐 함수　{safe(targets or "미확인")}<br>{context}'
                       f'기존 영향 범위　{safe(previous or "미확인")}<br>'
                       f'수정판 정적 추정　{safe(current or "미확인")}</p>'
                       '<small>이전 관측이 수정판에서도 유지된다고 가정하지 않습니다.</small></section>')
    numeric = report.get('intervention')
    detail = ''
    extra = proof.get('recheck')
    if extra:
        n = len(extra.get('cases',[]))
        missing = sum(extra.get('excluded',{}).values())
        issues = len({i for run in extra.get('runs',[]) for i,r in enumerate(run) if r['fault']})
        status_text = {'VERIFIED_OBSERVATIONS':'관측 범위 일치','HOLD':'추가 확인 필요',
                       'NOT_RUN':'미실행'}[extra['status']]
        if 'reused' in extra:
            status_text += (f" · 고정 검증 관측 재사용 {extra['reused']}회"
                            f" · 네 번의 대조를 마치지 않은 입력 {extra['incomplete']}건")
            if extra.get('stop')=='confirmed_regression':
                status_text += '<br>같은 회귀를 두 차례 확인해 남은 판정을 보류했습니다.'
        detail += (f'<section><h2>수정 전후 관측 재검사</h2><p>{status_text} · 대상 {n}건 · '
                   f'차이 또는 오류 {issues}건 · 판정 불가 관측 {missing}건 · {extra["calls"]}회 호출</p>'
                   '<small>기준·탐색·수치 개입의 개별 명세만 확인합니다. '
                   '순서 시험과 입력 쌍 관계는 별도로 대조하세요.</small></section>')
    reference = report.get('reference')
    if reference:
        citations = ''.join(f'<li>{safe(key)} <b>{safe(source["state"])}</b></li>'
                            for key,source in sorted(reference['sources'].items()))
        n = reference['points']
        missing = sum(row.get('reference',{}).get('verdict') in ('UNASSESSED','HOLD')
                      for row in report.get('cases',[]))
        detail += (f'<section><h2>업무 명세 대조</h2><p>명세 {safe(reference["id"])} · 고정 입력 {n}개'
                   f' · 탐색 응답 중 근거 부족 또는 충돌 {missing}건</p><ul>{citations}</ul>'
                   '<small>원문 지문의 일치와 문서의 정확성 및 독립 인수는 별개입니다.</small></section>')
    if numeric:
        findings = []
        for panel in numeric['panels']:
            for output in panel['outputs']:
                for rule in output['challenge']:
                    if rule['counterexamples']:
                        offsets = ', '.join(f'{v:+d}' for v in rule['counterexamples'])
                        findings.append(f"<li>{safe(panel['field'])} → {safe(output['name'])} "
                                        f"· {safe(rule['kind'])} · 변화량 {offsets}</li>")
        detail += (f'<section><h2>수치 규칙 재검사</h2><p>개입 {numeric["calls"]}회 · '
                  f'기존 관측 재사용 {numeric.get("reused",0)}회 · '
                  f'반례 입력 {numeric.get("flagged_inputs",0)}건</p>'
                  f'<ul>{"".join(findings[:10])}</ul>'
                  '<small>관측에서 추론한 규칙입니다. 정상적인 구간 변화도 반례가 될 수 있습니다. '
                  '자세한 근거와 보류 사유는 report.json에 있습니다.</small></section>')
    drill = report.get('recovery')
    if drill:
        labels = {'setup_failed':'초기화 실패', 'unreadable_initial':'초기 상태 판독 실패',
                  'wrong_initial':'시작 상태 불일치', 'incomplete':'불완전한 실행',
                  'unknown_outcome':'작업 결과 미확정', 'unreadable_state':'상태 판독 실패',
                  'unverified_boundary':'중단 시점 미확인', 'unexpected_reply':'응답 불일치',
                  'unexpected_state':'저장 상태 불일치', 'cleanup_failed':'시험 환경 정리 실패',
                  'confirmed':'상태 일치'}
        rows = ''.join(f'<li>{safe(t["id"])} <b>{safe(t["status"])}</b></li>'
                       for t in drill.get('trace',[]))
        omitted = ', '.join(map(safe,drill['not_run'])) or '없음'
        result = safe(labels.get(drill['reason'],drill['reason']))
        detail += (f'<section><h2>저장 상태 복구</h2><p>{result} · 작업 {drill.get("actions",0)}회'
                   f' · 상태 판독 {drill.get("probes",0)}회</p><ul>{rows}</ul>'
                   f'<p>미실행　{omitted}</p><small>중단 시점과 재개 후의 상태를 함께 확인합니다. '
                   '불명확한 작업은 자동으로 반복하지 않습니다.</small></section>')
    sequences = report.get('timeline')
    if sequences:
        rows = sequences['results']
        counter = sum(r['status']=='FAIL' for r in rows)
        skipped = sum(r['status']=='NOT_RUN' for r in rows)
        recovery = sum(bool(r.get('restored')) for r in rows)
        again = (sequences.get('confirmation') or {}).get('reproduced')
        state_text = '미실행' if again is None else '재현' if again else '확인 필요'
        detail += (f'<section><h2>이벤트 순서 시험</h2><p>실행 {len(rows)-skipped}개 · '
                   f'불일치 {counter}개 · 복원 확인 {recovery}개 · 미실행 {skipped}개</p>'
                   f'<p>최초 실패 순서　{state_text}</p>'
                   '<small>제어된 시계로 실행한 순서입니다. 실제 동시성은 별도 검증이 필요합니다.</small></section>')
    paired = report.get('pairs')
    if paired:
        target = paired['first']
        proof_pair = paired.get('reproduction')
        desc = {'FAIL':'불일치','CONSISTENT':'관측 범위 일치','HOLD':'판정 보류',
                'NOT_REQUESTED':'선언 없음'}[paired['declared']]
        pairing = (f"명시된 동등성　{desc}<br>비교한 입력 쌍 {paired['compared']}개 · "
                   f"추정 반례가 있는 축 {paired['candidates']}개")
        if 'exempt' in paired:
            pairing += f"<br>사전에 명시한 정상 예외로 비교에서 제외한 쌍 {paired['exempt']}개"
        if target:
            source = '명시한 관계' if target['source']=='declared' else '추정한 관계'
            pairing += (f"<br>첫 비교　{source} · 블록 {target['block']} · {safe(target['field'])} "
                        f"· 마스크 {target['masks'][0]} 및 {target['masks'][1]}")
            if proof_pair and proof_pair['reason']=='reproduced':
                fields = ', '.join(map(str,proof_pair['changes'])) or '기준 입력'
                size = '최소 변경' if proof_pair['minimality']=='smallest_within_changes' else '확인한 변경'
                pairing += f"<br>재현한 공통 문맥의 {size}　{safe(fields)}"
            else:
                pairing += '<br>두 출력의 차이를 다시 확인하지 못했습니다.'
        detail += ('<section><h2>입력 쌍의 출력 대조</h2><p>'+pairing+'</p>'
                   '<small>같은 입력이 여러 비교에 쓰일 수 있습니다. 차이만으로 틀린 쪽을 알 수 없습니다. '
                   '추정한 관계는 업무 명세와 구분합니다.</small></section>')
    review = report.get('review')
    if review:
        def percent(x):
            return f'{x:.2%}' if x is not None else '미산정'
        if review['status']=='ADVISORY':
            totals = review['counts']
            drift = review['drift']
            note = (f"참고 경고 {totals['positive']}건 · 낮은 점수 {totals['negative']}건 · "
                    f"보류 {totals['held']}건<br>점수 분포 차이　"
                    f"{'미산정' if drift is None else round(drift,4)}")
            settings = review.get('spec',{})
            if settings.get('decided_percent') is not None:
                note += (f"<br>정상 대조군에서 판정한 {settings['decided_controls']}건 중 "
                         f"오경고 {settings['control_flags']}건 · 설정 목표 {settings['decided_percent']}%")
            history = settings.get('history')
            if history:
                if history.get('check')=='negative_tail':
                    note += (f"<br>시점 {history['examined']} 독립 경보 표본 {history['size']}건"
                             f" · 판정 음성 {history['decided']}건 중 오경고 {history['flags']}건")
                    if history['alarm'] is None:
                        note += ' · 판정 음성이 없어 보류'
                    elif history['alarm']:
                        note += ' · 오경고 증가 감지'
                        if not history['renewed']:
                            note += ' · 재검산 전 권고 보류'
                    else:
                        note += ' · 경보 없음'
                    history = history['active']
                if 'current_scope' in history:
                    choice = history['selection']
                    note += (f"<br>선택한 이력 {choice['selected']+1} / {len(choice['periods'])}개"
                             f" · 검산 시점 {history['probe_at']} · 별도 대조 시점 {history['controls']}"
                             f" · 평가 시점 {history['as_of']}")
                    if history['differences']:
                        labels = dict(release='구현',inputs='입력 구조',contract='업무 기준',sensor='점수 함수')
                        names = ', '.join(labels[k] for k in history['differences'])
                        note += f"<br>{names} 변경으로 권고 보류 · 새 검산과 대조 필요"
                    elif history['reason']=='expired_labels':
                        note += ' · 라벨 사용 기한 경과로 보류'
                    elif history['reason']=='insufficient_probe':
                        note += ' · 검산 표본이 부족해 보류'
                    elif history['prior']:
                        note += ' · 독립 표본으로 재검산'
                elif 'selected_bins' in history:
                    bins = history['selected_bins']
                    sources = ' · '.join(f"이력 {i+1}에서 {bins.count(i)}개"
                                        for i in range(len(history['periods'])))
                    note += (f"<br>점수 구간 {len(bins)}개 중 {sources} · 보류 {bins.count(None)}개"
                             f"<br>사전 검산 시점 {history['probe_at']} · 공통 점수 "
                             f"{history['common']} / {history['labeled']}건"
                             f" · 새 대조 시점 {history['controls']} · 평가 시점 {history['as_of']}")
                    if history['reason']=='insufficient_probe':
                        note += ' · 검산 표본이 부족해 보류'
                    elif history['reason']=='unfamiliar_profile':
                        note += ' · 일치하는 이력이 없어 보류'
                else:
                    changed = len(history['changed_bins'])
                    note += (f"<br>과거와 최근 라벨의 양성 비율 변화 {changed}개 구간"
                             f" / 비교 가능 {history['compared_bins']}개"
                             f" · 학습 시점 {history['recent']} · 대조 시점 {history['controls']}"
                             f" · 평가 시점 {history['as_of']}")
                if 'selected' in history:
                    note += (f"<br>사전 검산 시점 {history['probe_at']} · 공통 점수 "
                             f"{history['common']} / {history['labeled']}건 · 선택한 이력 "
                             f"{history['selected']+1} / {len(history['periods'])}개"
                             f" · 검산 음성 판정 {history['probe_negatives']}건 중 "
                             f"오경고 {history['probe_flags']}건")
                    if history['reason']=='contradictory_probe':
                        note += ' · 검산 결과와 충돌해 보류'
                    elif history['reason']=='insufficient_probe':
                        note += ' · 검산 표본이 부족해 보류'
                if history.get('expired'):
                    note += ' · 라벨 사용 기한 경과로 보류'
                if review['reasons'].get('unsupported_controls'):
                    note += ' · 정상 대조 근거 부족으로 보류'
            if review['reasons'].get('distribution_shift'):
                note += ' · 분포 이동으로 보류'
            compare = review['comparison']
            if compare:
                note += (f"<br>명세 대조 {compare['total']}건 · 대조 불가 {review['unlabeled']}건"
                         f"<br>판정 내 정밀도 {percent(compare['precision'])} · 재현율 {percent(compare['recall'])}"
                         f" · 오탐률 {percent(compare['fpr'])} · 미탐률 {percent(compare['fnr'])}"
                         f"<br>보류 포함 양성 검출률 {percent(compare['overall_recall'])}"
                         f" · 보류 포함 정상 오경고율 {percent(compare.get('overall_fpr'))}"
                         f" · 명세 대조 보류율 {percent(compare['hold'])}")
            else:
                note += '<br>대조 가능한 외부 명세가 없어 정확도를 산정하지 않았습니다.'
        else:
            note = '입력 중복 또는 이력 겹침으로 참고 점수 산출을 보류했습니다.'
        detail += ('<section><h2>점수와 명세 대조</h2><p>'+note+'</p>'
                   '<small>탐색에서 관측한 입력 기준입니다. 점수는 원본 판정이나 수정 검증을 바꾸지 않습니다.</small></section>')
    pair_minimum = (paired or {}).get('reproduction') or {}
    saved = sum(len(item.get('reused',[])) for item in
                [minimal,pair_minimum,*report.get('additional_minima',[])])
    if saved:
        avoided = saved+len(pair_minimum.get('reused',[]))
        detail += (f'<section><h2>다시 사용한 대조 관측</h2><p>부분집합 {saved}개 · '
                   f'입력 {avoided}건</p><small>같은 실행에서 일치한 대조만 사용했습니다. '
                   '기준 대조, 처음 관측한 실패와 최종 재현은 다시 실행했습니다.</small></section>')
    note = reasons.get(report.get('reason'),explanation[state])
    baseline = report.get('baseline',[])
    if state!='PAUSED' and baseline and report.get('reason')!='baseline_unavailable':
        unclear = sum(item!='PASS' for item in baseline)
        if unclear:
            note += f' 기준 입력 {len(baseline)}건 중 {unclear}건도 명세 일치를 확인하지 못했습니다.'
    decision = report.get('decision') or {}
    if report.get('policy')=='auto' and decision.get('policy')=='auto':
        checked = len(decision['baseline_checks'])
        isolated = len(decision['isolated_blocks'])
        detail += ('<section><h2>자동 검사 전략</h2>'
                   f'<p>같은 범주가 반복돼 기준 입력을 다시 확인한 블록 {checked}개 · '
                   f'기준 응답이 달라 단독 변화를 우선하도록 선택한 블록 {isolated}개</p>'
                   f'<p>희귀 오류 집중 탐색 {safe(decision["deep_calls"])}회 · '
                   f'두 번째 오류 탐색 {safe(decision["second_calls"])}회</p>'
                   '<small>표시된 호출은 전체 예산에 포함됩니다. 예외 관측은 검토 대상이며 '
                   '결함 확인에는 별도 기대값이 필요합니다.</small></section>')
    return f'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>검증 기록 · {safe(report['run_id'])}</title>
<style>
:root{{color-scheme:light;--bg:#f4f6f9;--ink:#192a41;--soft:#425471;--sheet:white;--line:#c9d3e1;--accent:#00665f}}
:root[data-dark]{{color-scheme:dark;--bg:#101724;--ink:#eef5ff;--soft:#b5c5d9;--sheet:#192537;--line:#46566b;--accent:#60e3d0}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);word-break:keep-all;font:16px/1.7 system-ui,sans-serif}}
main{{max-width:980px;margin:auto;padding:clamp(14px,4vw,44px);overflow-wrap:anywhere}}
header,nav{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}
nav{{color:var(--accent);font-size:14px;font-weight:700;letter-spacing:.08em}}
button{{border:1px solid var(--line);color:var(--ink);background:var(--sheet);padding:10px 14px;border-radius:9px;cursor:pointer}}
:focus-visible{{outline:3px solid var(--accent);outline-offset:3px}}
h1{{font-size:24px;margin:24px 0 12px}}h2{{font-size:20px;margin:0 0 10px}}
p,small,span{{color:var(--soft)}}small{{font-size:14px}}header b{{font-size:18px;color:var(--ink)}}
section,article{{background:var(--sheet);padding:clamp(14px,3vw,26px);border:1px solid var(--line);border-radius:14px;margin:16px 0}}
article{{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:18px}}
strong{{display:block;font-size:24px}}ul{{display:flex;gap:12px 24px;flex-wrap:wrap;list-style:none;padding:0}}
li b{{color:var(--accent)}}table{{width:100%;border-collapse:collapse;text-align:left;table-layout:fixed}}
th,td{{border-bottom:1px solid var(--line);padding:10px 2px;font-variant-numeric:tabular-nums}}
summary{{cursor:pointer;font-weight:700;padding:10px 0}}code{{color:var(--soft);font-size:14px}}
@media print{{button{{display:none}}:root[data-dark]{{color-scheme:light;--sheet:white;--ink:black;--bg:white;--soft:#333;--accent:black}}}}
</style></head><body><main>
<nav>IL LABS / QUALITY ENGINE <button id="theme" type="button">밝기 전환</button></nav>
<header><h1>{safe(report['run_id'])} 검증 기록</h1><b>{heading}</b></header>
<small>{safe(report['revision'])} · {safe(report['policy'])}</small>
<p>{note}</p><article>{facts}</article>
<section><h2>재현과 수정 확인</h2>
<p>재현 항목　{safe(changes)}<br>확인 범위　{scope}<br>
사본 검증　{proof_status}</p>{highlights}
<small>불일치 수는 관측 건수입니다. 같은 결함에서 여러 입력이 실패할 수 있습니다.</small></section>
{rule_block}{impact_note}{detail}<section><h2>호출 내역</h2><ul>{phases}</ul>
<p>어댑터 실행 {costs['callback_ns']/1e6:.2f} ms · 남은 호출 {costs['remaining']}회</p>
<details open><summary>탐색 관측 {len(report.get('cases',[]))}건</summary>
<table><thead><tr><th>블록</th><th>마스크</th><th>응답</th><th>판정</th></tr></thead><tbody>{cases}</tbody></table></details></section>
<section><h2>근거와 범위</h2><p>계획 <code>{safe(report['plan_id'])}</code></p>
<p>관측 <code>{safe(report['evidence_id'])}</code></p>
<small>로컬 자체 검증 · 독립 검수 미실행 · 원본 변경과 배포 승인 없음</small></section></main>
<script>
const root=document.documentElement,button=document.getElementById("theme");
let dark=matchMedia("(prefers-color-scheme: dark)").matches;
try{{const v=localStorage.getItem("qeDark");if(v!==null)dark=v==="1"}}catch{{}}
function paint(){{root.toggleAttribute("data-dark",dark);button.setAttribute("aria-pressed",String(dark));button.textContent=dark?"밝게 보기":"어둡게 보기"}}
button.onclick=()=>{{dark=!dark;paint();try{{localStorage.setItem("qeDark",dark?"1":"0")}}catch{{}}}};paint();
</script></body></html>'''


def files_for(report):
    message = result_message(report)
    consume(message,plan_id=report['plan_id'])
    return {'report.json':pretty(report),'cases.csv':_table(report),'report.html':render(report),
            'sovia.json':pretty(message)}


def export(folder, report):
    files = files_for(report)
    name = ('pause-'+str(report['costs']['calls']) if report['status']=='PAUSED' else 'final')
    target = Path(folder)/name
    target.mkdir(exist_ok=True)
    require(not target.is_symlink(),'unsafe report directory')
    for filename,content in files.items():
        path = target/filename
        binary = content.encode('utf8')
        require(not path.is_symlink(),'unsafe report file')
        if path.exists():
            require(path.read_bytes()==binary,'existing evidence differs')
        else:
            with path.open('xb') as stream:
                stream.write(binary)
    return target
