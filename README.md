# IL LABS Quality Engine

## 경로 검사 · 선택 기능

[시작과 실행](docs/ROUTES.md) · [비교와 한계](docs/ROUTES-RESULTS.md). 변경 전후에 입력 쌍과 업무 경로를 함께 확인한다. 같은 보류 결과를 내는 조건을 분리하고, 누락 관찰을 대체할 후보와 필요한 검사 수를 제시한다.

## V3 · 변경한 코드가 다시 깨뜨린 동작 찾기

[설치와 제품 연결](docs/V3.md) · [비교 결과와 놓치는 경우](docs/V3-RESULTS.md) · [단독 실행 검증 기록](STATUS.md)

Python 3.11 이상에서 별도 패키지 없이 다음 명령을 실행한다.

```powershell
python -m examples.change_walkthrough --simulate-review --out runs/shop-01
```

**`runs/shop-01/history/index.html`**을 열어 `order.3` 행을 확인한다. 같은 주문을 두 번 저장하는 합성 오류가 발견되고 수정된 뒤 다음 판본에서 재발한다. 각 판본의 기대값, 실제 관찰, 재현 입력과 미검사를 함께 볼 수 있다. 모의 검토는 새 합성 예제에만 적용한다.

제품을 연결할 때는 명세와 별도 기대값을 정하고 로컬 함수·기록 파일·명시적 루프백 시험 API 중 하나를 사용한다. 검토한 사례와 필수 검사를 보호하고 나머지 예산에서 새 입력을 찾는다. 추가 조회와 재확인 절약은 선택 사항이다. 로컬 결과는 자동 승인·배포를 실행하지 않는다. 기존 CLI와 기본 정책은 유지한다.

[SOVIA 연동 설계와 실제 결함 이력 재현](docs/SOVIA-QE.md) · ML 없이 네 판본을 비교하고 선택형 JSON 시험 계획을 생성한다. 공동 실험은 미실행이다.

## 제품 응답에 따라 검사 순서 선택

캠페인 또는 오프라인 교환에서 `policy`를 `auto`로 지정한다. 여러 입력에 같은 응답이 나오면 단독 변화를 확인하고, 여러 블록에서 예외가 드문 경우 남은 예산을 집중 배정한다. 일반적인 기본값은 `legacy7`이다. [실행법과 판정 범위](docs/AUTO.md)

```powershell
python -m examples.auto_demo --out runs/auto-01
```

`form/final/report.html`과 `sparse/final/report.html`의 **자동 검사 전략**에서 선택 이유와 호출 수를 확인한다. 두 예제는 의도적으로 결함과 미확정 예외를 포함한다.

> **[Codex 개발 인계서 열기 →](CODEX_START.md)** · QE-W03~W08 · [인수 시험 12건](docs/QE_V2_FINAL.md#acceptance)

## V2 · 제한된 시험 횟수로 더 많은 조건을 확인하는 방법

**[로컬 실행과 외부 작업 파일](docs/COVERAGE.md)** · [추가 행 및 대조 시험](docs/QE-W07-followup.md) · [처음 적용한 계획과 비교](docs/QE-W07.md)

[![8회 시험에서 세 가지 계획이 확인하는 네 조건의 조합과 공백](docs/qe-v2-coverage.svg)](docs/QE_V2_FINAL.md)

**[최종 설계도 열기](docs/QE_V2_FINAL.md)** · [구현 순서](docs/QE_V2_FINAL.md#build) · [인수 시험 12개](docs/QE_V2_FINAL.md#acceptance) · [표 검산](docs/QE_V2_FINAL.md#audit)

[V2 실행법과 결과 읽기](docs/COVERAGE.md) · [검증 상태](STATUS.md). 기본 정책은 7단계다. 새 계획기는 명시적으로 선택한다. 아래 예제는 가설을 포함한 여덟 입력을 검산하고 동일한 합성 명세로 오류판과 수정판을 비교한다.

```powershell
python -m quality_engine design examples/coverage_flags.json --out runs/design-01
python -m quality_engine audit-design examples/coverage_flags.json runs/design-01/plan.json --out runs/audit-01
python -m examples.coverage_replay examples/coverage_flags.json runs/design-01/plan.json --out runs/replay-01
```

## 실험 브랜치 · 다른 정답과 충돌 조건 찾기

[실행법과 실패 사례](docs/WITNESS.md) · [정산 예제](examples/witness_orders.json) · [정책 예제](examples/witness_policy.json)

```powershell
python -m quality_engine witness examples/witness_orders.json --out runs/orders
python -m quality_engine witness examples/witness_policy.json --out runs/policy
python -m quality_engine probe examples/probe_flags.json --out runs/flags
```

같은 100을 만드는 두 거래 조합, 함께 성립할 수 없는 다섯 조건, 한 조건을 잘못 추정했을 때의 대안 입력을 확인한다. 실제 제품 판정과 분리한 선택형 기능이다.

[Persistent 개발 시작](START_HERE.md) · [최종설계](MASTER_PLAN.md) · [다음 작업](NEXT_ACTIONS.md)

[독립 문서로 공통 오답 대조하기](docs/REFERENCE.md) · [중단 후 저장 상태 확인하기](docs/RECOVERY.md) · [분포 변화와 오경고 확인하기](docs/DRIFT.md)

[희소 오류 탐색](docs/CENSUS.md) · [겹친 요청과 실제 저장 상태](docs/OVERLAP.md)

## 자율 탐색과 수정 검증을 처음 실행할 때

[빠른 설치와 로컬 연결](docs/CAMPAIGN.md) · [현재 단계와 성능 한계](STATUS.md) · [새 사본 검증](docs/VALIDATION.md) · [개발 인계](HANDOFF.md)

Python 3.11 이상에서 아래 세 줄을 차례로 실행합니다. 원본의 정원 경계 실패를 재현하고, 별도 사본에서 동일 시험으로 수정 효과를 확인합니다. 기존 실행 폴더를 덮어쓰지 않도록 새 경로를 지정하세요.

```powershell
python -B -m quality_engine campaign --request examples/sovia.json --out runs/quota --stop-after 31
python -B -m quality_engine campaign --out runs/quota --resume
python -B -m quality_engine verify-run runs/quota
```

31회에 PAUSED(3), 55회에 원본 HOLD(1), 장부 검산 VERIFIED(0)가 의도한 결과입니다. `runs/quota/final/report.html`에서 원본 실패와 사본 검증을 나누어 확인하세요. 기본 정책은 7단계입니다. 예제는 선택형 hull15를 지정합니다. 자체 검증은 원본 자동 수정이나 출시를 승인하지 않습니다.

추가 사례는 [조건부 동등성, 관측 재사용, 회귀 중단](docs/CAMPAIGN.md)에서 확인하세요. 정원 예제의 정상 수정은 102회에서 90회로 줄었습니다. 같은 입력의 고정 시험을 네 사본에서 수행한 기록이 명세에 맞는지 다시 판정합니다. 재현된 회귀에서 일찍 중단한 경우 미완료 입력 수를 따로 표시합니다.

두 작업이 합계 24를 지키는지도 확인할 수 있습니다. `python -B -m examples.ordered_writes runs/writes`는 메모리 SQLite에 두 작업 스레드를 연결해 같은 입력을 여섯 순서로 실행합니다. [순서별 결과](experiments/QE14-003/summary.csv) · [예제와 한계](docs/CAMPAIGN.md)

## 고정 회귀 검사

**이번 수정에서 무엇이 좋아졌고, 어떤 오류가 다시 생겼을까?**

AI와 함께 개발할 때 같은 시험 계획을 여러 판본에 적용하고, 실패·재발·증거 누락을 사례 ID로 추적하는 로컬 검수 도구입니다. Python 표준 라이브러리만 사용합니다. 서버, API 키, 패키지 설치가 필요 없습니다.

![합성 데이터 39건에 대한 다섯 번의 검수. 네 번째 판본에서 12건이 다시 실패하고 다섯 번째 판본에서 복구됐다.](docs/pilot.svg)

**Local regression checks for AI-assisted development.** Generate repeatable jobs, compare observations against a frozen contract and inspect regressions across builds. Reports stay on disk. The demo uses synthetic data. [English quick start](docs/QUICKSTART.md)

## 1분 안에 실행하기

저장소를 내려받아 루트에서 실행합니다. Windows PowerShell에서는 `py -3.11`처럼 설치한 Python 버전을 지정해도 됩니다. 대상 버전은 Python 3.11 이상입니다.

```powershell
python -m quality_engine demo --out runs/first
```

[시험 입력](examples/pilot.json)으로 다섯 판본을 재현합니다. 생성된 두 파일을 브라우저에서 열어 보세요.

| 로컬 보고서 | 확인할 차이 |
|---|---|
| `runs/first/regression/report.html` | r4에서 39건 중 12건 실패. 6건은 이전에도 발생한 중복 수신 오류 |
| `runs/first/repaired/report.html` | r5에서 39건 통과. 직전 판본에서 실패한 12개 ID가 복구됨 |

다시 실행할 때는 `--out`을 생략하면 새 폴더를 만듭니다. 과거 결과를 덮어쓰지 않습니다.

## 어떤 결함을 찾는가

| 검사 | 예시 | 근거 |
|---|---|---|
| 이벤트 순서와 중복 | A·B·A·C에서 두 번째 A를 다시 더한 경우 | 동일한 입고 3건과 재수신 1건의 12가지 순서 |
| 서로 다른 거래 | 수량이 같은 두 주문을 중복으로 지운 경우 | SQLite에서 잘못된 집계와 수정한 집계를 각각 실행 |
| 화면 판단 | 개정된 규정에 이전 조항 연결 | 적용일, 접근 범위, 원문 ID 등 고정한 값과 비교 |
| 화면 크기 | 모든 요소를 75%로 줄여 비율만 유지한 경우 | 코사인 유사도와 항목별 허용 오차를 함께 기록 |
| 조합 누락 | 좁은 화면에서 확대·키보드 탐색이 겹치는 상황 | 필수 조합을 먼저 포함하고 두 조건의 모든 값 쌍을 검사 계획에 포함 |
| 반복 수정 | 목표에서 멀어지거나 직전 수정이 되돌아간 경우 | 판본별 통과율 벡터와 개별 사례 결과를 함께 비교 |

화면 검사는 제공된 수치와 업무 결과를 사용합니다. 실제 브라우저 관측값은 프로젝트의 시험 코드에서 수집해야 합니다. 데모의 화면 값은 합성값입니다.

## 실제 SQLite로 한 번 더 확인하기

새로 만든 메모리 DB에서 서로 다른 두 SQL 집계 방법을 비교합니다. 기존 DB는 열지 않습니다.

```powershell
python -m quality_engine plan examples/receipts.json --out runs/receipts
python -m examples.sqlite_pilot runs/receipts/jobs.json runs/receipts/observations.json
python -m quality_engine check examples/receipts.json runs/receipts/observations.json --revision by-event --out runs/receipts/review
```

수량 30을 가진 A가 **재전송**되면 합계는 76으로 유지되어야 합니다. 같은 수량의 **새 거래**가 오면 106이어야 합니다. 수량 기준 중복 제거는 15/16, 거래 ID를 함께 비교하면 16/16을 통과합니다. [재현 코드](examples/sqlite_pilot.py)

## 내 프로젝트에 연결하기

1. 업무별로 지켜야 할 결과를 [시험 명세](docs/CONTRACT.md)에 적습니다. 입고 기능 없이 일반 JSON 검사만 사용하는 것도 가능합니다.
2. `plan`이 만든 작업을 로컬 시험 도구에서 실행합니다. 생성한 기대값과 실제 관측값은 분리합니다.
3. `check`에 실제 판본과 결과를 전달합니다. `--previous`로 이전 실행과 비교할 수 있습니다.
4. 보고서의 `next_cases`부터 원인을 재현하고, 수정 후 같은 전체 계획을 다시 실행합니다.

| 산출물 | 용도 |
|---|---|
| `report.html` | 판본 추세, 재발 사례, 목표 대비 화면 수치 차이를 읽는 한국어 보고서 |
| `report.json` | 자동화가 읽는 사례별 판정과 재검사 목록 |
| `orbit.json` | 관제 시스템을 위한 최소 요약. 자동 전송 없음 |

`check`의 종료 코드는 **0** 통과, **1** 보류, **2** 입력·실행 오류입니다. 데모의 종료 코드 0은 의도한 실패와 복구가 둘 다 재현됐다는 뜻입니다. 로컬 통과만으로 독립 검수나 출시를 승인하지 않습니다.

## 설계와 검증

- [데이터 형식과 어댑터](docs/CONTRACT.md) · [수학적 원리와 한계](docs/METHODS.md)
- [IL LABS 적용 순서와 비교 실험](docs/INTEGRATION.md) · [현재 상태](STATUS.md) · [개발 인계](HANDOFF.md)

```powershell
python -m unittest discover -v
python -m quality_engine motion --intervals 120 --out runs/motion
```

모션 명령은 UI 전환용 사이클로이드 위치·속도·가속도 표를 CSV로 출력합니다. 품질 판정과 독립적으로 사용합니다.

> 공개 예제에는 합성 자료만 사용하세요. 로컬 시험 입력, 관측값과 보고서에는 업무 정보가 포함될 수 있습니다. 이 저장소에 고객 자료와 인증 정보를 올리지 마세요.

## 정상 표본에서 관계 찾기

    python -m quality_engine discover clean.json unseen.json --out runs/discovery

두 입력은 별개의 JSON 객체 배열이다. 정상임을 따로 확인한 사례만 첫 파일에 넣고 평가 대상이나 같은 사례의 변형은 제외한다. 제품별 정답표는 사용하지 않는다. 결과 discovery.json의 rows 순서는 두 번째 파일과 같다. alerts는 rules의 0부터 시작하는 인덱스다. 조건과 예시 값이 포함될 수 있으므로 결과는 로컬에 보관한다.

- sum은 첫 두 필드의 합과 세 번째 필드를 비교한다. rounded_product는 앞의 두 필드를 곱해 정수로 반올림한 값과 나머지 필드의 합을 비교한다. 절반은 0에서 멀어지는 방향으로 반올림한다. 함께 관측된 행이 동일한 열에서 6행 이상, 열별 서로 다른 값 3개 이상을 요구한다. 소수는 문자열로 주면 정확하다. 부호를 제외하고 정수부 18자리, 소수부 12자리 이내의 일반 십진 표기만 수치로 인식한다.
- unique는 비어 있지 않은 목록이 6행 이상이고 내부 중복이 없었을 때 제안한다. 복수 원소가 있던 행이 3개 미만이면 weak_list_alerts로 구분한다. 중복이 허용되는 목록일 수 있다.
- mapping은 같은 문자열 조건이 3회 이상 관측되고 상대 필드의 값이 한 가지일 때만 제안한다. mapping_alerts는 표현의 차이에도 발생한다. 의미나 인과관계를 추론하지 않는다.
- 누락되거나 적용 불가능한 관계는 skipped로 센다. checked가 0이면 판단 근거가 없다. structural_alerts도 수학적 증명은 아니다. 학습 표본에서 우연히 성립한 관계일 수 있다. 경고는 검토 후보이며 기존 check 판정과 배포 권한에 영향을 주지 않는다.

최상위 필드만 비교한다. 데이터가 넓거나 크면 동종 레코드끼리 나눈다. 64열, 수치 24열, 1만 행 이내이며 작업량 제한도 적용한다.

## 문맥을 이용한 검토 후보

    python -m quality_engine context clean.json new.json --out runs/context-check

정상 기록과 새 기록을 각각 JSON 객체 배열로 분리한다. 이전 discover와 같은 구조 검사를 바탕으로, 학습 표본 6개 이상, 전체의 80% 이상에서 관측되며 공백 단위와 단어 수의 중앙값이 각각 3 이상인 문자열 열을 문장 후보로 선택한다. 한국어와 영어의 일부 표현을 지원한다. 문장 열과 연결된 문자 그대로의 일치 규칙은 이 명령에서만 대체한다. 언어 열이 없으면 기존 검사를 유지한다.

반복되는 주변 필드와 목록 길이로 문맥을 비교하고, 어미를 줄인 단어와 글자 쌍의 희소성 가중치, 소규모 공통 개념 사전으로 문장 유사도를 계산한다. context.json의 language_fields와 rows[].language를 보면 해당 열, 문장 유사도, 가장 비슷한 문장이 나온 문맥과의 유사도, 가까운 문맥의 표본 수를 확인할 수 있다. 점수는 정답 확률이 아니다. support가 0이면 비교할 유사 문맥이 없다.

- context_conflict는 다른 상황의 문구에 더 가깝다는 뜻이다. negation, opposite, existence_change, number는 비슷한 문장의 부정·대립·존재·수치 차이다.
- fragment, low_overlap, missing_or_invalid는 문장 형태, 낯선 표현, 누락 등에 대한 약한 신호다. 문장의 의미가 틀렸다는 근거로 쓰지 않는다.
- alerts는 새 경고 목록이고 previous는 기존 discover의 규칙 인덱스다. raw_checked는 기존 검사의 적용 횟수다. 정상 문구도 경고가 생길 수 있고 낯선 상황이나 주체가 뒤바뀐 문장은 놓칠 수 있다.

최대 1,000행씩, 문장 8열 이내에서 실행한다. 문장당 4,096자를 넘으면 비교에서 제외하거나 미확인으로 표시한다. 로컬 표준 라이브러리로만 실행하며 모델 서버나 외부 API를 호출하지 않는다. 임곗값은 탐색용이다. 자동 승인과 자동 거부에 사용하지 않는다.

## 논리 검토와 입력 변경 실험

    python -m quality_engine logic clean.json new.json --out runs/logic-check
    python -m quality_engine claims pairs.json --out runs/claims-check

logic은 context의 기존 경고를 stage3에 보존한다. 문장 열의 각 절에서 주체, 행위, 조건, 대상, 시간, 부정 표현을 분리한다. 주어와 행위자가 다를 수 있다. 주체나 목적어가 생략되면 빈 값이 나올 수 있다. 한국어 조사와 어미를 사용하는 제한적 추출기이며 형태소 분석이나 전체 논리 증명은 수행하지 않는다. 같은 문맥의 긍정과 부정, 명시한 원인이 결과보다 늦은 날짜, 한 쌍의 유사한 구조를 가진 객체에서 문장과 값의 변경 여부가 다른 경우를 표시한다. 비교 대상이 여럿이거나 선택지가 모호하면 해당 비교를 건너뛴다. 일반 속성명 사전과 한국어 키를 이용하며 자동으로 고른 두 객체가 실제 비교 대상인지 확인해야 한다.

claims 입력은 객체 배열이다. claim은 검토할 문장이고 evidence는 선택적인 동일 사건의 독립 근거다. 문자열당 4,096자 이내로 사용한다.

    [{"claim":"직원이 2026-03-02에 점검을 완료했기 때문에 기사가 2026-03-01에 운행을 시작했습니다."}]

이 예시는 cause_after_effect를 돌려준다. 시간 순서가 맞아도 인과관계는 미확인이다. reported_in_evidence는 근거문에 같은 방향의 진술이 있음을 뜻한다. 진술 방향이 반대면 reversed_link가 나온다. 조건, 주체 등 속성 차이는 검토 신호다. 경고가 없거나 추출하지 못한 결과를 참으로 간주하지 않는다.

Python API quality_engine.logic.intervene(run, baseline, variant)는 부작용 없는 격리된 함수에서만 사용한다. 한 개의 단순 입력만 바꿔 A, B, B, A 순으로 네 번 실제 실행하고 각 출력 키를 변경, 유지, 불안정으로 구분한다. check_link(report, source, outcome)는 해당 실험에서 변화가 관찰됐는지 확인한다. 내부 상태, 입력 복사, 우연한 변동이 개입할 수 있다. 다른 상황이나 현실에서의 인과관계까지 입증하지 않는다. 함수 실행은 Python 호출자가 직접 지정하며 JSON에서 코드를 받지 않는다.

## 자동 입력 실험

    python -m quality_engine experiment-plan seeds.json --budget 120 --out runs/proposals

seeds.json은 같은 열을 가진 단순 값의 JSON 객체 배열이다. CLI는 실행 전 검토할 후보만 생성한다. 실제 피드백 실험은 격리된 로컬 Python 함수로 연결한다.

    from quality_engine.explore import explore

    def evaluate(index, record):
        n = record["n"]
        return {"band": "high" if n >= 37 else "low", "double": 2*n}

    report = explore(evaluate, [{"n": 10}], budget=30)
    print(report["edges"], report["boundaries"])

1. 읽기 전용 합성 입력을 준비한다. 비밀, 권한, 외부 작업, 원본 식별자는 어댑터 안에 고정한다. 후보와 결과에 입력값이 남으므로 로컬에 보관한다. 콜백은 매번 독립 실행해야 한다. 이 도구 자체는 샌드박스나 실행 시간 제한을 제공하지 않는다.
2. 함수는 0부터 시작하는 원본 행 번호와 복사한 행을 받아 JSON 객체를 반환한다. 제품에서 명시적으로 거절한 입력만 Rejected로 알린다. 나머지 예외는 유형별로 검토한다. 첫 정상 출력 집합에서 중복을 제거하고 기존 논리 모델을 만든다. 원본의 정확성은 별도로 확인해야 한다.
3. 1~500개 시작 행, 1~64개 열, 1~2,000회 실험을 지원한다. 날짜, 숫자 문자열, 불리언, 문자열에 따라 인접값, 배수, 부호, 관측된 대안, 공백, 유니코드 분해 등을 번갈아 선택한다. 적응 단계에서는 값이 바뀐 짧은 범주형 출력 하나를 기준으로 구간을 좁힌다. 정수 형태의 식별자도 숫자 후보가 될 수 있다.
4. 각 실험에서 원본, 변경, 변경, 원본 순으로 호출한다. 호출 수는 시작 행 수 + 실제 실험 수 × 4다. 예산의 마지막 약 1/4을 후속 실험에 우선 배정한다. 중복 제안이나 후보 부족으로 경계를 끝까지 좁히지 못할 수 있다.
5. trials의 seed와 parent는 0부터 시작한다. edges는 안정적으로 달라진 최상위 출력 키별 횟수다. 입력 사본과 메타데이터도 포함된다. boundaries는 해당 표기 정밀도에서 인접해 보이는 값 쌍이다. 양 끝을 다시 실행해 확인한다. 비단조 함수의 모든 경계를 보장하지 않는다.
6. alerts에는 기존 관찰에 없던 논리 경고, 공백과 유니코드 변형 후 차이, 예외와 불안정성이 담긴다. normalized는 표기 정규화 후 같아진 출력 키다. 유효성 거절은 별도 집계한다. 경고는 오류 후보이며 자동 배포나 합격 판정에 사용하지 않는다. 여러 입력의 상호작용이나 모든 실행에서 같은 오답을 내는 경우는 놓칠 수 있다.

## 여러 변수의 동시 변경

    python -m quality_engine interaction-plan seeds.json --dimension 6 --count 10 --method rotation --budget 16 --seed 612 --out runs/six

입력은 experiment-plan과 같은 단순 객체 배열이다. 이 명령은 계획만 출력한다. 각 블록의 index는 시작 행 번호, axes는 비트 순서다. masks의 최하위 비트가 1이면 axes[0]을 changes의 대체 값으로 바꾼다. 블록은 2~8개 열을 각각 원본과 대체 값 두 수준으로 시험한다. 후보는 형식, 기존 관측값과 사용 빈도로 선택한다. 후보가 부족한 행은 제외된다.

    from quality_engine.interactions import search

    def example(index, row):
        if row["a"] and row["b"] and row["c"]:
            raise ArithmeticError("synthetic")
        return {"band": "high" if row["d"] and row["e"] else "low"}

    rows = [dict.fromkeys("abcdef", False)]
    report = search(example, rows, method="rotation", budget=64)
    print(report["blocks"][0]["hits"])

* search는 격리된 로컬 콜백으로 실행한다. 입력 변경 실험과 같은 제한이 적용된다. 각 블록의 선별 예산과 별도로 학습, 최소화, 재현 호출을 집계한다. 예외 유형과 기존 검수기의 신규 신호가 기준이다. 신호가 같아도 근본 원인이 다를 수 있다. 콜백의 오류도 포함될 수 있다.
* rotation은 축별 코사인 표본에 각 좌표 평면의 기븐스 회전을 합성하고 부호를 두 수준으로 바꾼다. 범주 이름이나 금액 자체를 회전하지 않는다. 중복된 부호 조합은 제외하고 시도 한도에 걸리면 남은 조합을 섞어 채운다. unrotated는 같은 표본에 회전만 생략한다. pairwise는 아직 채우지 못한 두 열의 값 쌍을 가장 많이 채우는 후보부터 고른다. 동점은 고정 시드로 섞고 전체 쌍을 채운 뒤에도 같은 예산까지 진행한다. random은 비복원 추출이다.
* controlled_pairwise와 controlled_rotation은 원본과 한 변수씩 바꾼 대조군을 먼저 넣는다. by_degree는 변경한 변수 수가 적은 순이다. layered는 원본, 단일 변경, 두 변수 변경, 전체 변경 후 남은 예산에 회전 표본을 쓴다. 6축이면 첫 23회가 모든 세 축의 여덟 값 조합을 포함한다. 나머지 세 축을 원본에 고정한 상태에서 모든 삼중 변경을 실행한다는 뜻은 아니다.
* 최소화는 발견한 변경 집합 내부에서 작은 부분집합부터 같은 신호를 찾는다. 하위 입력이 거절되면 최소임을 보장하지 않는다. 재실행이 일치하고 더 작은 미확인 집합이 없어야 minimal이 참이다. 모든 대체값과 행에 대한 전역 최소는 아니다. 원본과 하위 조합을 확보한 경우에만 상호작용을 보고한다. switch는 모든 진부분집합에서 같은 범주가 유지되고 함께 바꿀 때만 달라진 경우다. mixed는 숫자 출력의 교대합이 0이 아닌 경우다. 곱셈처럼 정상인 계산도 포함된다.
* collect는 검증 기준으로 전체 조합을 실행해 원시 출력을 메모리에 반환한다. 민감한 데이터는 외부에 공유하지 않는다. witnesses와 minimal_signals는 그 결과를 분석한다. benchmark는 미리 실행한 동일 결과에서 각 방법의 선별 순서를 재생한다. 3~8축에서만 사용하고 예산은 조합 수 이하로 둔다. pair_pct와 triple_pct는 모든 두 축과 세 축 값 패턴의 관찰률, witness_pct는 관찰된 상호작용 지점 선택률, verified_pct는 하위 대조군까지 확보한 비율이다. flag_pct는 경고가 있던 블록 중 하나 이상의 경고를 선택한 비율이다.
* injection_pct는 임의 세 변수가 모두 변경되면 무조건 실패한다고 가정한 별도 모의실험이다. 모든 세 변수 집합을 따로 평가한다. mean_extra는 이 모의 실패를 찾은 경우 최소화에 필요한 추가 지점 수의 평균이며 재실행 비용은 제외한다. 전부 변경하는 한 점만으로도 모든 모의 실패가 발동할 수 있다. 이 수치를 제품 결함 검출률로 쓰지 않는다.

## 피드백으로 다음 실험 선택하기

    python -m quality_engine adaptive-demo --out runs/adaptive

이 명령은 합성 함수만 호출한다. 실제 검사는 입력 변경 실험의 격리 조건을 따르는 신뢰된 로컬 함수로 연결한다. 앞의 example과 rows 예시를 그대로 사용할 수 있다.

    from quality_engine.adaptive import adaptive
    report = adaptive(example, rows, dimension=6, count=1, seed=612, budget=24)
    print(report["calls"], report["allocation"], report["hits"])

* budget은 원본 행 학습을 포함한 총 호출 상한이다. 결과의 training은 학습 호출 수이고 budget은 학습을 제외한 탐색 예산이다. 합계는 calls다. 생략하면 탐색 예산은 묶음 수 × min(전체 조합 수, 2 + 축 수 + 두 축 조합 수)로 정하며 최대 8,192회다. 6축이면 평균 23회다. 각 묶음에 배정되는 실제 횟수는 per_block에 기록한다. 제품 호출 한 번을 비용 1로 간주한다. 로그인과 연산 지연 등 실제 시간은 최적화하지 않는다.
* schedule은 실행한 점의 상태, 경고와 범주형 출력 요약만 받는다. 매회 관찰한 성과와 표본 수를 바탕으로 UCB 방식의 탐색 보너스를 계산해 묶음과 전략을 선택한다. 이미 경고가 있는 묶음에는 작은 감점을 준다. 후보는 쌍별, 회전, 회전 생략, 단계별과 아직 덜 관찰한 세 축·네 축 조합을 우선하는 holes다. 전략별 보상은 새 세 축 패턴 40%, 새 범주형 출력 30%, 새 경고 유무 30%다. 제안점의 추가 조합 범위도 선택에 반영한다. 이 수치들은 설계상 휴리스틱이다. 실제 오류 정답이나 오경고율을 온라인으로 알지는 못한다.
* 기본 예산 구간에는 묶음별로 선행 호출 16회마다 최대 한 번 하위 조합 확인에 쓴다. 추가 예산은 미확인 하위 조합과 대조군에 우선 배정한다. control은 원본과 한두 열 변경, reduce는 경고를 좁히는 확인이다. trace에는 묶음 번호, 비트 마스크, 전략, 상태, 신호가 순서대로 남는다.
* hits의 complete는 같은 경고가 더 작은 부분집합에서 나타나지 않고 필요한 모든 하위 대조군이 성공했음을 뜻한다. false면 관측된 최소 후보일 뿐이다. 재실행이나 제품 오류 확인을 의미하지 않는다. 독립된 재현에는 이전 search 또는 collect 검사를 사용한다. 예산 안에서 실제로 관찰한 모든 하위 집합이 있는 경우에만 상호작용을 계산한다. 상호작용 입증이 주목적이면 layered와 별도로 비교한다.

## 8단계 · 제품 간 탐색 경험 이전

신뢰하는 로컬 콜백으로 얻은 이전 시험 기록을 제품별로 묶어 전달한다. 세부 업무 규칙이나 대상의 시험 결과를 미리 지정할 필요가 없다.

    from quality_engine.transfer import learn, transfer
    profiles = [[learn(cubes, report["trace"]) for cubes, report in runs]
                for runs in historical_products]
    result = transfer(run, rows, profiles, dimension=6, seed=812)

각 runs의 원소는 동일한 입력·순서·시드·차원으로 실행한 collect의 첫 반환값과 adaptive 보고서 쌍이다. 기록의 출처와 축 순서는 호출자가 보존한다. learn은 과거에 실제 선택된 지점에서 신규 3변수·4변수 조합 비율과 새로운 범주형 출력에 35%, 35%, 30%를 부여한다. 미확인 경고는 과거 성과로 보상하지 않는다. 전체 조합 중 방문하지 않은 출력은 학습에 쓰지 않는다. 내보낼 수 있는 프로필은 버전·차원·전략별 횟수와 점수 합으로 제한한다. 원본 및 보고서는 비공개로 유지한다.

동일 차원 기록에서 제품별 평균 대비 전략의 차이를 8회분 평활화하고 제품별 동일 비중으로 평균한다. 새 제품에서 전략을 k번 사용하면 초기 가중치를 1+k/12로 나눠 줄이며 7단계의 온라인 학습을 계속한다. 호환 기록이 없으면 기존 탐색 순서를 따른다. 과거의 선택 편향과 제품 간 차이로 검출률이 떨어질 수 있다. 기본 adaptive는 그대로 사용 가능하다. 평가 제품의 이력은 학습 목록에 넣지 않는다.

## 9단계 · 선택적 전이

    from quality_engine.selective import profile, selective
    products = [[profile(cubes, report["trace"]) for cubes, report in runs]
                for runs in historical_products]
    result = selective(run, rows, products, dimension=6, count=20, seed=812)
    print(result["decision"])

8단계와 같은 과거 기록에서 프로필을 다시 만든다. 추가로 저장하는 값은 제안된 변경값 중 불리언, 날짜, 숫자, 기타 비어 있지 않은 값, 빈 값의 비중이다. 같은 차원에서 제품별 평균 비중과 새 입력 비중의 겹침을 계산한다. 유형별로 작은 쪽을 더한 값이 가장 큰 제품 하나를 후보로 선택한다. 동점이면 앞선 제품을 사용한다. 이는 입력 구조의 유사도다. 업무 의미나 실제 정확도를 나타내지 않는다.

이력이 없거나 겹침이 없거나 탐색 예산이 24회 미만이면 7단계를 따른다. 후보가 있으면 같은 블록에서 기존 정책과 후보 정책을 각각 시험한다. 시험 블록 수는 전체 블록 수의 1/4(내림, 최소 1)과 탐색 예산을 24로 나눈 몫 중 작은 값이다. 정책당 블록 수 × 최대 8회로 제한한다. 중복 관측은 캐시하고 서로 다른 호출을 모두 총예산과 최종 결과에 포함한다.

블록별로 서로 다른 예외를 더 많이 관측한 정책을 우선한다. 동수면 신규 출력 범주 수와 3·4변수 조합 탐색 범위의 합산 점수를 비교한다. 후보가 엄격히 앞설 때만 초기 가중치를 채택한다. 거부해도 시험에 사용한 예산과 관측은 유지되므로 순수 7단계와 경로가 달라질 수 있다. 결정은 한 번 내리고 이후 가중치는 8단계처럼 감소한다. decision에는 유사도, 후보 인덱스, 실제 시험 호출 수, 비교 점수 및 채택 여부를 남긴다.

이 방식은 작은 예산에서 초기 시험 때문에 불리할 수 있다. 경고나 출력 다양성이 실제 오류를 보장하지 않는다. 평가 대상을 학습 목록에서 분리하고, 결정적이며 격리된 로컬 콜백에서만 사용한다.

## 자율 실험 · 10~20단계
[로컬 설치·재개·어댑터 설명서](docs/CAMPAIGN.md) · [단계별 근거](STATUS.md) · [비교 원장](EXPERIMENT_REGISTRY.md)
기본은 기존 7단계입니다. 자체 시험에서 통과한 사본도 운영 수정이나 고객 인수를 뜻하지 않습니다.
