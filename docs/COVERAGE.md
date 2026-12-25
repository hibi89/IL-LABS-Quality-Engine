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
