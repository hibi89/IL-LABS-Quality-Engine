# QE 장기 설계와 SOVIA 접점

기준은 [SOVIA ML-QE v1](https://github.com/hibi89/IL-LABS-SOVIA/blob/32bc245cf5ff81a951504eca2dd2994ac44f0502/docs/ML-QE.md)과 [단계별 로드맵](https://github.com/hibi89/IL-LABS-SOVIA/blob/32bc245cf5ff81a951504eca2dd2994ac44f0502/docs/ROADMAP.md)이다. 공동 실행 **NOT_RUN**, 통합 효과 **UNASSESSED**. 아래에서는 QE 단독으로 검증한 기능과 향후 합의할 내용을 구분한다.

## 제품과 책임

QE 단독 사용자는 제품을 연결하고 검사 예산을 정한다. 필수 회귀 사례를 지키면서 새로운 실패 조건을 찾고, 실패를 재현하고, 수정판과 다음 판본의 차이를 확인하는 것이 제품의 목표다. SOVIA 계정이나 모델 서버 없이 동작해야 한다. 버전·설치·회귀시험·배포·철회는 엔진별로 유지한다.

| 기존 설계와 근거 | 유지할 동작 | 이번 반영 또는 다음 개발 |
|---|---|---|
| [V2 계획과 검산](QE_V2_FINAL.md) | 고정 입력과 조합 보장, 계획과 실행 분리 | 검산한 계획의 사례를 외부 별칭과 연결한다. 필수 사례가 누락되면 승격을 멈춘다. |
| [캠페인 계약](CONTRACT.md)과 [자동 선택](AUTO.md) | 기본 legacy7, 선택형 auto, 정답을 보지 않는 탐색 | 단독 실행은 prediction_ref 없이 유지한다. 향후 추천은 추가 후보 일부의 순서에만 쓴다. |
| [재현과 검산](COVERAGE.md) | 설계·계획·기대값 연결, 미확인 범위 보존 | 아래 실제 판본 이력 예제를 추가했다. 다음 단계는 어댑터별 독립 정답과 승인한 회귀 사례의 연결이다. |
| 기존 SOVIA.QA.REQUEST 및 파일 교환 | 기존 형식과 명령, 검증 규칙 유지 | 선택형 test_plan 파일을 별도로 생성한다. 자동 변환과 내부 DB 쓰기는 없다. |
| V3 제품 구상 | 결함 발견 → 재현 → 수정 확인 → 재발 방지 | 검증 담당이 정답과 원인을 검토하고 승인한 사례만 추가한다. 같은 증상만으로 같은 원인이라고 단정하지 않는다. |

ML은 검토 시간과 대기 지연을 예측하며 향후 조사 순서를 추천할 수 있다. Simulation Lab은 공동 실험과 별도 정답표를 관리한다. BOA가 권한과 승인 유효성을 확인하고 ORBIT은 필요한 요약만 읽는다. QE에는 승인·지급·재전송·배포 권한이 없다.

## 지금 재현할 수 있는 결함 한 건

신뢰하는 Git 저장소 전체 이력이 있는 Python 3.11 이상 환경에서 실행한다. 아래 디렉터리는 매번 새 이름을 사용한다. 이력 예제에는 Git과 네 커밋이 필요하며 일반 QE 실행과 JSON 모듈에는 필요 없다.

```powershell
python -m unittest tests.test_plan_events
python -m examples.build_history runs/history-001
```

대상은 QE의 자동 검사 보고 기능이다. 실제 결함판에 합성 응답을 연결했다. 외부 고객 제품이나 독립 인수 실적으로 세지 않는다. [기존 회귀 시험](https://github.com/hibi89/IL-LABS-Quality-Engine/blob/21ccf5b9042544a91e0bc44336ef67f90fb4eec4/tests/test_routing.py)의 원칙에 따라 기준 입력 0을 실행했을 때만 완료 목록에 올린다. 관측자는 별도 Python 프로세스에서 호출 순서와 보고값만 돌려준다. 외부에서 전달한 실행 명령은 받지 않는다.

블록 1개, 8축, 시드 0, 응답은 입력이 0인지에 따라 두 가지다. 3회 입력은 255, 30, 225이고 4회에서는 0을 추가한다. 처음 세 입력의 응답이 같아 기준 확인을 예약해도 호출 한도에 걸리면 완료 건수는 0이다. 각 셀은 별도 프로세스에서 두 번 반복한다.

| 판본 | 3회 기대 [] | 4회 기대 [0] |
|---|---|---|
| e04d91b 결함판 | [0] 실패 | [0] 통과 |
| 21ccf5b 수정판 | [] 수정 확인 | [0] 통과 |
| 6057e47 바로 다음 판본 | [] 통과 | [0] 통과 |
| cdd51d6 연구 기준판 | [] 통과 | [0] 통과 |

관측 불일치, 입력 경로 변경, 결과 누락은 unknown이다. 수정 뒤 같은 고정 사례의 재실패는 recurrence로 표시한다. 이 상태는 단위 시험에서 재현했다. 실제 후속 두 판본에서는 재발하지 않았다. 전체 실행이 중단되어 이력 파일이 없을 때도 미확인으로 남긴다. 예제의 정상 종료는 위 표를 재현했다는 뜻이다. 독립 감사와 출시 승인은 별도다.

## JSON 경계와 호환 범위

[plan_events.py](../quality_engine/plan_events.py)는 QE 작성분만 구현한다. 버전 문자열 "1", kind 구분자, 정수 호출 예산, UTC 초 단위, null 표현과 배열 포장은 **QE 측 제안**이다. SOVIA 소비자와의 호환은 아직 검증하지 않았다. 파일별 단일 실행을 담고, 연동 전 양쪽에서 같은 정상·거절 예제를 읽어야 한다.

- 공통 필드는 schema_version, event_id, run_id, case_id, tenant_alias, observed_at, source_kind, input_version, policy_version, build_ref다. source_kind는 synthetic 또는 observed다.
- test_plan은 engine_version, plan_version, seed, budget, selection_reason, mandatory, prediction_ref를 추가한다. budget은 사례별 반복 포함 총 호출 상한이다. 예제는 6회와 8회다. fixed만 필수다. independent, boundary, qe는 추가 검사 사유다. 예측 참조는 null만 허용한다.
- 예제의 *.plans.json만 교환 대상이다. local-history.json은 원시 추적과 로컬 대조가 포함된 내부 증거다. 공통 observation이나 verdict로 가져오지 않는다. 실사용 시 별칭은 별도 허용 목록에서 발급한다. 문자열 문법 검사만으로 개인정보를 제거할 수 없다.
- 수신자는 신뢰하는 로컬 실행 정보와 함께 accept_batch를 호출한다. 한 묶음 안의 완전 동일 이벤트는 한 번만 반영한다. 충돌, 다른 조직·버전, 중복 사례, 미지원 필드는 묶음 전체를 거부한다. 파일 간 영속 중복 차단, 필수 목록 완전성 대조, 격리 보관은 소비자 통합 전 과제다.

| 이어질 기록 | 작성 주체와 연결 기준 |
|---|---|
| prediction | ML이 model_version, feature_cutoff, target, baseline, estimate, unit, expires_at, abstain_reason을 남긴다. 기한과 관찰 시점, 조직과 버전이 맞아야 한다. |
| observation | 실행기가 plan_ref, execution_status, actual, duration_ms, evidence_ref를 기록한다. 미실행은 unknown이다. |
| verdict | 별도 검증기가 observation_ref, oracle_version, expected, outcome, defect_ref를 고정한다. |
| decision | SOVIA가 verdict_refs, previous_version, scope, disposition, reason, review_ref를 보존한다. |

## 다음 개발과 반증 기준

1. **독립 제품**에서 과거 결함과 수정 이력이 있는 외부 제품을 연결한다. 승인한 기대값의 출처를 고정하고 입력·정책·정답 변경 시 새로 실행한다. 기존 실패와 보류는 보존한다. QE 중단 시 후보 승격을 멈추고 기존 승인판을 유지한다.
2. **관찰 전용 비교**에서 Simulation Lab이 부분 반품 배송비 정책과 정답표를 동결한다. ML 없이 필수 시험 전부를 먼저 실행한다. 실패와 누락은 추가 성과로 상쇄하지 않는다. 후보·버전·시간·호출·재현 조건과 독립 탐색 몫을 고정하고 나머지만 QE 기본 순서, 단순 경계값 우선, ML 추천 순으로 비교한다. 학습 자료가 없으면 ML군은 NOT_RUN이다.
3. 모든 후보의 선택 여부와 근거를 남긴다. 작은 집합은 전수 대조하고 낮은 점수도 독립 표본에 넣는다. 검토된 동일 원인만 합친다. 첫 확정까지 호출·시간, 고유 결함, 미탐·오탐, 미결률, 총비용과 예산 소진을 보고한다. ML 끄기·반전·지연·누락·만료, 정책 변경, 중복, 타 조직 혼입에서 필수 검사와 동일 사건의 업무 판정·승인·원장이 그대로여야 한다. 반전은 장애 시험으로만 집계한다.
4. **제한 적용**은 [ML 평가 기준](https://github.com/hibi89/IL-LABS-SOVIA/blob/32bc245cf5ff81a951504eca2dd2994ac44f0502/docs/ML-ANALYSIS.md)에 따른 새 기간 평가와 사건 묶음 재표집 95% 순편익 하한 양수, 최소 실익, 위험 한도, 독립 검토를 모두 통과한 범위에서 참고 표시만 허용한다. 단가나 실측이 없으면 경제성은 미확인이다.
5. **장기 운영**에서는 확정 결과만 학습 후보로 넘긴다. 제품·조직·결함군·기간으로 평가 자료를 격리하고 미실행과 미결은 정상으로 학습하지 않는다. 성능 저하나 분포 변화 시 기존 순서로 복귀하고 사유를 보존한다. 모델 교체마다 재검증한다. API는 파일 방식의 지연 비용을 측정한 뒤 검토한다.

### 개선 제안

공통 표본을 고정하면 같은 전략끼리 비교할 때 생기는 우연한 차이를 줄일 수 있다. 후보 8개 중 0번에만 결함이 있고 독립 탐색으로 2개를 뽑는 작은 대조를 전수 계산했다. 가능한 표본은 28개다. 두 군의 표본을 따로 뽑으면 784쌍 중 294쌍(37.5%)에서 한쪽만 결함을 발견한다. 같은 표본으로 짝지으면 28쌍 모두 같은 결과다. 이는 표본 변동 예시이며 추천 성능 측정은 아니다. 반복마다 시드를 바꾸되 같은 반복의 모든 군에는 같은 표본을 제공한다.

```python
from itertools import combinations
samples = list(combinations(range(8), 2))
assert sum((0 in a) != (0 in b) for a in samples for b in samples) == 294
assert sum((0 in a) != (0 in b) for a, b in zip(samples, samples)) == 0
```

[기존 합성 실험](AUTO-RESULTS.md)에서 660회 균등 단일점의 auto 이득은 legacy7 대비 +4.30%p로 목표 +5%p에 미달했고 sparseExact의 차이 구간은 0을 포함했다. 정책별 효과가 다른 만큼 독립 탐색에 **같은 후보 ID와 시드**를 세 비교군에 미리 배정하자. 비율만 맞추면 각 군이 우연히 만난 희귀 사례가 추천 효과로 섞인다. 후보 중복은 한 번만 차감하고 미리 정한 차순위로 보충한다. 독립 몫을 바꾼 별도 실험에서 낮은 점수 결함의 누락과 첫 검출 비용이 악화되면 제안을 재검토한다. 기존 연구 결과와 기본 정책은 그대로 둔다.
