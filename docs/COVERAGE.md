# 선택형 이진 시험 계획 사용법

Windows PowerShell에서 Python 3.11 이상으로 저장소 루트에서 실행한다. 출력 위치마다 한 번만 쓸 수 있다. 다시 실행할 때는 폴더 이름을 바꾼다.

```powershell
python -m quality_engine design examples/coverage_flags.json --out runs/design-01
python -m quality_engine audit-design examples/coverage_flags.json runs/design-01/plan.json --out runs/audit-01
python -m examples.coverage_replay examples/coverage_flags.json runs/design-01/plan.json --out runs/replay-01
```

검산은 원 요청과 계획을 모두 읽는다. 다른 계획을 검산할 때는 반드시 해당 원 요청을 사용한다. 종료 코드 0은 READY 또는 FALLBACK, 1은 검산 불일치, 2는 잘못된 입력이나 출력 위치 충돌, 3은 HOLD다. HOLD에는 실행 행이 없다. 검산 불일치에서는 audit.json의 fields와 1부터 시작하는 positions를 확인한다. 실행 예제는 합성 비교가 끝나면 0으로 끝난다. 제품 승인은 포함하지 않는다.

## 사례와 한계

[요청](../examples/coverage_flags.json)의 모든 키가 필요하다. 0과 1은 정수다. [설계 §4](QE_V2_FINAL.md#contract)의 필드와 범위를 적용한다. BASE는 기존 matrix의 stride 1을 그대로 쓴다. 1~10축에서 가설이 없거나 고정표의 차원이 맞지 않으면 이 방식으로 복귀한다. 예산보다 행이 많으면 보류한다. G·R·M은 여덟 축 중 네 축에만 적용한다. 고정표의 뒤 네 열은 baseline, 앞 네 열은 가설을 원점으로 삼는다. 예산이 남아도 표를 늘리지 않는다.

제약이 하나라도 있으면 여덟 축에서만 CONSTRAINED를 쓴다. rules는 [witness](WITNESS.md)의 부호 있는 정수 구간식 최대 120개, required_rows는 변수 순서대로 쓴 전체 행 최대 256개다. 다음 값을 예제에 대입하면 A와 B가 같은 행 중 첫 행을 강제로 포함한다.

```json
{
  "rules": [{"id":"equal","terms":{"A":1,"B":-1},"min":0,"max":0}],
  "required_rows": [[0,0,0,0,0,0,0,0]],
  "search_budget": 16
}
```

이 경우 가능한 쌍은 110개이며 01:01, 01:10은 불가능하다. 콜론 왼쪽은 0부터 시작하는 열 번호, 오른쪽은 해당 비트다. 제약 계획은 중심·한 자리 반전 보장이 없다. 필수 행과 가능한 모든 쌍을 먼저 만족해야 한다. 노드 상한 200,000은 증인과 모순 축소, 후보 열거와 한 행 교체에 공통으로 적용한다. 후보 한 번의 점수 계산을 한 노드로 잡고 전체 후보 수를 보수적으로 청구한다. 검산용 256행 전수 계산은 별도다. 실행 시간 제한이나 최소 행 수 증명은 제공하지 않는다. 탐욕 선택과 한 행 교체가 실패하면 UNKNOWN으로 보류한다.

## 파일과 판정

| 위치 | 생성 경로와 의미 |
|---|---|
| design-01/plan.json | coverage_design.design의 design/1. request_id와 행별 지문, 변수 매핑, 사유, 제외 시안과 design_id를 담는다. code_sha는 quality_engine의 Python 파일명과 줄바꿈을 정규화한 내용의 SHA-256이다. Git 커밋은 [검증 기록](../STATUS.md)에 별도 고정했다. |
| design-01/coverage.json, audit-01/coverage.json | coverage_audit.audit가 원래 요청으로 대조한 C(2~5), 열별 최솟값, matrix 대비 획득·손실, 가설 거리별 공백과 필수 누락 행. 없는 차수는 생략한다. |
| audit-01/audit.json | 원 요청으로 재생성한 계획과 별개로 고정표 바이트를 복원하고 조합을 다시 센다. 제약 선택 순서는 계획기를 재실행하고 가능 여부와 범위는 따로 전수 대조한다. |
| replay-01/before 및 after/jobs.json | plan.build의 schema 1 작업. 검사자만 design_id와 요구사항·기대 출처·상태를 연결하며 어댑터는 입력만 받는다. |
| 같은 폴더의 observations.json | adapter.capture의 판본별 새 schema 1 관측. evaluate.evaluate가 검사한다. |
| findings.json | coverage_replay.execute의 요구사항·출처·최초 관측·재현 상태·축소 이력. followup에 추가 호출별 작업과 증거를 보존한다. |
| coverage.json | planned, executed, valid를 따로 집계한다. 중복 재시도는 범위를 늘리지 않는다. 오류와 거절은 호출에 포함하되 유효 관측에서 뺀다. |
| costs.json | 탐색과 재현, 축소 합계. retries는 confirmation의 재표시다. CPU와 경과 시간은 검산부터 측정하며 Python 추적 할당 최고치는 검산 뒤부터다. 별도 수정판 회귀가 필요하면 regression.json에 추가 비용과 결과를 둔다. |

예제 첫 계획은 10110000으로 시작한다. 합성 명세는 항상 0이고 오류판은 A와 C가 모두 1이면 1을 반환한다. 오류판 HOLD 12회 중 첫 위반을 두 번 재현하고 축소 두 번을 시도한다. 단일 축 최소성은 미확인이다. 수정판 PASS 8회는 새 관측이다. 확인 예산이 0이면 위반은 CANDIDATE로 남는다.

실제품에서는 신뢰된 로컬 코드에서 execute를 호출한다. 입력은 변수명과 비트의 사전이다. revision과 oracle_version, requirement, 초기 상태 식별자를 고정한다. 어댑터가 매 호출마다 상태와 시계·난수를 복구해야 한다. 부작용이 있으면 repeat=False로 둔다. 이 함수는 격리나 시간 제한을 대신하지 않는다. 한 번에 한 요구사항을 검사한다. 서로 다른 값 불일치를 구분하려면 failure_kind로 세부 규칙 ID를 지정한다. 명세가 없으면 expected=None으로 탐색 전용 관측만 남긴다. 이때는 v1 평가를 하지 않는다. skip은 누락을 시험하는 0 기반 위치다. 지문은 증거의 진위를 인증하지 않는다.

## 검증 재개

```powershell
python -m unittest tests.test_coverage_audit tests.test_coverage_design tests.test_coverage_replay tests.test_feasible_pairs tests.test_coverage_study
python -m examples.coverage_study --out runs/study-01
```

[원장](../EXPERIMENT_REGISTRY.md)의 QE-W07 사전 등록과 같은 비교다. 원래 본시험은 b10a205에서 실행했다. 새 사본에서는 코드 지문을 확인하고 실험별로 분리한다. trials.json은 반복별 합계와 순서 지문, summary.json은 짝 비교와 도달 실패 수, environment.json은 코드 및 환경이다. 불완전한 폴더는 재집계하지 않는다. 원본·장부·제품·평가 정답은 공개 트리에 넣지 않는다.

## 다른 로컬 프로그램에 입력을 넘길 때

위의 design-01과 replay-01을 만든 뒤 아래 명령으로 파일 기반 경로를 확인한다. 예제에서는 합성 실행이 남긴 작업과 관측을 재사용한다.

```powershell
$q = "examples/coverage_flags.json"
$p = "runs/design-01/plan.json"
$e = "examples/coverage_answers.json"
python -m quality_engine coverage-jobs $q $p --expect $e --out runs/jobs-01
python -m quality_engine coverage-check $q $p runs/replay-01/before/observations.json --expect $e --revision before --out runs/check-before
python -m quality_engine coverage-check $q $p runs/replay-01/after/observations.json --expect $e --revision after --out runs/check-after
python -m examples.coverage_replay $q $p --verify runs/replay-01
```

1. 검수자는 [합성 기대값 예제](../examples/coverage_answers.json)처럼 프로젝트·변수 순서·요구·근거 판본·초기 상태와 각 계획 행의 기대값을 독립적으로 고정한다. cases의 순서는 무관하지만 누락·중복·추가 행은 거절한다. 두 명령은 계획을 처음부터 재검산한다.
2. 실행 측에는 jobs.json만 준다. binding.json과 기대값은 검수자가 보관한다. 신뢰된 호출기가 [v1 형식](CONTRACT.md)의 observations.json에 원래 프로젝트와 plan_id, 실제 판본, 출처와 작업별 관측을 남긴다. 수정판이 같은 계획과 계약을 썼다면 동일 지문의 runs에 시간순으로 묶을 수 있다. 마지막 판본과 --revision은 같아야 한다.
3. coverage-check는 최신 판본의 유효 범위와 별도로 report.json에 이력을 남긴다. 예제의 첫 검사는 HOLD로 종료 코드 1, 수정 후 검사는 PASS로 0이다. 잘못된 계획·자료는 2다. 두 명령에서 --expect를 모두 빼면 탐색 전용으로 별도 ID를 쓴다. 이때 판정은 INCONCLUSIVE로 3이며 판정용 보고서가 없다. unavailable은 NOT_RUN이다. 파일에서 읽은 정상 반환은 ACCEPTED다. 업무상 거절을 분류하려면 로컬 execute의 rejected 함수를 사용한다. 외부의 실제 총호출·재시도·경과시간은 이 파일만으로 알 수 없으므로 null이다.
4. 별도 프로세스로 실행하는 대신 파이썬에서 직접 연동할 수도 있다. 아래 callback에는 변수와 값만 전달된다.

```python
from quality_engine.contracts import read
from quality_engine.coverage_replay import execute, verify

q = read("examples/coverage_flags.json")
p = read("runs/design-01/plan.json")
options = dict(oracle_version="always-zero-v1", source="synthetic")
def oracle(row):
    return 0
receipt = execute(q, p, "before", lambda row: row["A"] & row["C"], oracle, **options)
print(verify(q, p, "before", receipt, oracle, **options))
```

verify는 제품을 호출하지 않는다. 사용자가 고정한 계약과 관측으로 작업 ID·판정·재현·축소·커버리지·호출 수를 다시 만든다. 시계와 메모리는 형식만 검사하며 서명 인증이나 독립 감사는 제공하지 않는다. JSON의 명령을 실행하지 않는다. 실패 세부 분류가 없고 축소 중 기대값이나 실패 출력이 달라지면 최소성을 보류한다. 반복에서 같은 crash라도 예외 종류가 바뀌면 불안정으로 취급한다. 오류 원문은 저장하지 않는다.

## 선택형 추가 계획과 여러 블록

한 항목의 영향이 다른 변경으로 가려지는 경우 [단독 변화 9행 예제](coverage_one_axis.json)를 쓸 수 있다. 8개 축을 하나씩 켠 필수 행은 어느 쌍에서도 11을 포함하지 않는다. 아홉 번째에 모든 축을 함께 켜면 112쌍을 채운다. 이 필수 행 조건에서 8회는 보류다. 반대로 두 축이 켜지고 다른 한 축은 꺼져야 하는 오류를 이 표로는 전혀 볼 수 없다. 기준 입력 자체도 필요하면 0행을 필수 행에 추가하고 10회로 명시한다.

```powershell
python -m quality_engine design docs/coverage_one_axis.json --out runs/one-axis
python -m quality_engine audit-design docs/coverage_one_axis.json runs/one-axis/plan.json --out runs/one-axis-review
```

```powershell
python -m quality_engine design examples/coverage_robust.json --out runs/robust-01
python -m quality_engine audit-design examples/coverage_robust.json runs/robust-01/plan.json --out runs/robust-review
python -m quality_engine campaign --request examples/coverage_balanced.json --out runs/balanced-01
```

- coverage-plan/2는 독립 8축·가설 4축·제약과 필수 행 없음에 한정한다. R9, R12, R13, R16, R17을 명시하며 예산이 부족하면 HOLD다. R12는 지정 4축의 거리 2까지, R16은 16개 조합 전부를 포함한다. 홀수 크기는 해당 짝수 표에 단일 반전 공백을 줄이는 행을 한 개 추가한다. [검산과 비용](QE-W07-followup.md)을 참고한다. 기존 /1에서는 자동 증액하지 않는다.
- /1의 제약 계획에서 단일 교체가 실패하면 6행 구성을 제한적으로 시험한다. 기준 행과 나머지 5행 중 3행에서 비트를 바꾸며 상호 독립인 열에는 서로 다른 세 자리 집합을 준다. 두 집합에 공통·각자 전용 자리가 있고 기준 행에서는 둘 다 바뀌지 않는다. 상수는 고정하고 동치·반대 축은 같이 바꾼다. 모든 행의 적법성, 필수 행 순서, 예산, 목표 쌍 전부를 다시 확인한다. 실패하면 UNKNOWN이다. 6행 계획은 고정표의 8행 보장을 주장하지 않는다.
- 여러 블록에서는 캠페인이나 오프라인 exchange의 policy에 balanced를 지정한다. 위 합성 campaign은 의도한 결함으로 HOLD가 정상이다. 첫 관측이 예외인 블록의 잔여 비용이 다른 곳으로 갈 수 있다. 모든 블록의 쌍 보장이 필요하면 검산된 고정 계획을 쓴다. 조용히 잘못된 결과를 내는 프로그램과 희귀 오류에서 성능이 떨어질 수 있다. 기본값은 legacy7이다.
