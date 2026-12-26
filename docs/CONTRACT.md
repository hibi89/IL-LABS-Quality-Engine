# 시험 계약 v1

[선택형 경로 계약](ROUTES.md)은 qe-routes/1 요청과 qe-route-plan/1 계획을 V3 관찰과 결합한다. qe-route-result/1은 실제 관찰에서 다시 계산한다. isolate를 생략하면 기존 경로 기준을 사용한다. 기존 입력은 변경하지 않는다.

별도 명령군 [V3 변경 검사](V3.md)는 기존 시험 계약과 파일 교환을 그대로 둔다. `qe-change/1` 명세, `qe-oracle/1` 규칙과 `qe-recording/1` 기록을 구별한다. 선택기에는 기대값을 전달하지 않는다. 추가 조회는 같은 판본에서 이미 방문한 위치만 고려하며 모든 판정은 새로운 관찰에 근거한다. 기존 v1·V2 파일을 자동 승격하지 않는다.

캠페인과 파일 교환의 선택형 [auto](AUTO.md)는 완료한 탐색에 대한 예외 상태와 범주 일치 여부만 참조한다. 학습값·정답·판정 자료를 전략 선택기에 직접 전달하지 않는다. 총예산과 재현 비용 규칙은 기존과 같다. 로컬 report.json의 decision과 allocation에 추가 검사 내역이 남는다. 정책이나 엔진 코드가 달라지면 새 작업 폴더에서 시작한다. 기존 계획, 업무별 승인, 출시 여부를 변경하지 않는다.

## 이진 시험과의 연결

coverage-plan/2는 추가 행을 명시한 독립 8축 계획에만 사용하며 design/2와 짝을 이룬다. 두 계획 버전은 동일한 검산 절차와 v1 작업 파일을 사용한다. coverage-expect/1의 필수 키는 schema, project, variables, requirement, oracle_version, initial_state, cases다. cases의 각 항목에는 변수 순서의 row와 JSON 값 expect가 필요하다. [기대값 예제](../examples/coverage_answers.json)와 [파일 교환 절차](COVERAGE.md)를 참고한다.

검수자는 요청과 설계 및 근거 판본·상태를 확인하고 계약 전체에서 작업을 다시 만든다. 근거 없는 탐색 작업은 판정 작업과 다른 ID를 쓴다. 같은 입력이라도 판본이나 명세가 바뀌면 다시 실행한다. 새 코드는 이전 설계의 지문을 그대로 인수하지 않는다. 기존 v1 생성 규칙과 CLI는 유지한다.

별도 선택형 [이진 계획과 검산](COVERAGE.md)은 coverage-plan/1을 design/1로 변환한다. 제약과 필수 행은 여덟 축에서만 지원한다. 원래 v1 계획과 관측 형식은 그대로 사용한다. 새 요청과 기대 출처가 달라지면 새 검사를 만들고 다시 관측한다.

## 선택형 입력 탐색 계약

[입력과 결과 필드](WITNESS.md) 참조. witness/1 → witness-result/1, probe/1 → probe-result/1은 별도 파일이다. application_check는 NOT_RUN으로 유지한다. replay_spec은 별도로 제공한 기대 함수와 모델 지문으로 기존 v1 검사를 만든다. 모델 또는 기대값 변경 시 관측을 새로 수집한다. 기존 v1 형식은 유지한다.

## 파일 흐름

```mermaid
flowchart TD
    A[고정 시험 명세] --> B[plan]
    B --> C[jobs.json]
    C --> D[격리된 로컬 시험]
    D --> E[관측 파일]
    E --> F[check]
    A --> F
    F --> G[HTML과 JSON 보고서]
    F --> H[관제 요약 파일]
```

명세는 검사자 쪽에 보관합니다. `jobs.json`에는 실행 입력과 ID만 전달하고 기대값은 자동으로 넣지 않습니다. 사례 이름과 입력만으로 답을 추측할 수도 있으므로 독립 시험에서는 비공개 사례를 따로 만드세요.

## 최소 계약

아래 내용을 `example.local.json`에 저장합니다. 입력 파일은 UTF-8 JSON이며 UTF-8 BOM도 읽습니다.

```json
{
  "schema": 1,
  "project": "gate-demo",
  "checks": [
    {
      "id": "scope",
      "part": "access",
      "cases": [
        {"input": {"owner": "red", "viewer": "blue"}, "expect": false},
        {"input": {"owner": "red", "viewer": "red"}, "expect": true}
      ]
    }
  ]
}
```

```powershell
python -m quality_engine plan example.local.json --out runs/gate
```

실제 검사는 다음 [SQLite 어댑터](../examples/sqlite_pilot.py)와 같은 방식으로 프로젝트의 로컬 시험 환경에 연결합니다. 예제에서는 순수 함수 하나를 직접 호출합니다. 아래 코드를 저장소 루트의 임시 Python 파일에서 실행할 수 있습니다.

```python
from pathlib import Path
from quality_engine.adapter import capture
from quality_engine.contracts import read, pretty

request = read("runs/gate/jobs.json")

def can_view(data):
    return data["owner"] == data["viewer"]

observed = {
    "schema": 1,
    "project": request["project"],
    "plan_id": request["plan_id"],
    "source": "synthetic",
    "runs": [capture(request, "build-1", can_view)]
}
with Path("runs/gate/observations.json").open("x", encoding="utf-8") as out:
    out.write(pretty(observed))
```

```powershell
python -m quality_engine check example.local.json runs/gate/observations.json --revision build-1 --out runs/gate/review
```

새 판본을 비교할 때는 고정 명세로 수집한 새 파일을 첫 번째 관측 파일로, 과거 묶음을 `--previous`에 줍니다. 판본 순서는 사용자가 제출한 배열의 순서입니다. 두 파일 사이에 겹치는 판본은 허용하지 않습니다.

```powershell
python -m quality_engine check example.local.json runs/next/observations.json --revision build-2 --previous runs/gate/observations.json
```

## 명세 필드

최상위 `schema`는 정수 1, `project`는 공개해도 되는 별칭입니다. ID는 영숫자로 시작하는 영문자·숫자·점·밑줄·하이픈 조합으로 최대 80자입니다. `ledger`, `checks`, `scenes` 중 하나 이상으로 실제 시험을 지정합니다.

| 항목 | 입력과 판정 |
|---|---|
| `checks[]` | 고유한 `id`, 책임 파트 `part`, 하나 이상의 `cases`를 지정합니다. 각 사례는 `input`과 독립적으로 결정한 `expect`로 구성합니다. 파트명 ledger와 ui는 예약어입니다. |
| `ledger` | 한 업무 범위의 입고 2~5건을 `lots`에 ID별 양의 정수로 넣습니다. `replay`는 중복 수신할 ID, `return_units`는 총량 이하의 양의 정수입니다. RETURN과 TWIN은 예약 ID입니다. |
| `scenes[]` | 고유 `id`, 업무 입력 `input`, 기대 사실 `facts`, 측정 기준 `bands`를 지정합니다. 기준은 각 지표의 [양의 목표, 음이 아닌 허용 오차]입니다. |
| `matrix` | 화면에 공통 적용할 독립 환경 변수 `factors`와 `mode`를 지정합니다. `pairwise`는 모든 값 쌍, `full`은 모든 조합입니다. `pinned`로 반드시 넣을 전체 조합을 우선 배치합니다. `stride` 기본값은 1입니다. |

[통합 예시](../examples/pilot.json)에서 입고 요청은 `{"events":[{"id":"A","units":30}, ...]}`처럼 전달됩니다. 응답은 `{"state":"ok","net":76}` 또는 `{"state":"conflict","net":null}` 형태입니다. 여러 조직·통화·주문을 섞는 시험은 별도 checks와 어댑터로 분리하세요. 이 회계 예제는 단일 범위의 정수 수량만 다룹니다.

화면에는 `scene`과 `environment`가 전달됩니다. 환경을 실제로 적용하고 다음 형식으로 관측값을 반환합니다.

```json
{
  "facts": {"days": 5, "clause": "R8", "status": "current"},
  "metrics": {"font_px": 16, "gap_px": 12, "button_px": 40}
}
```

예상 결과가 달라져야 하는 권한이나 날짜는 장면을 나눕니다. 같은 장면의 환경 조합은 같은 업무 결과와 수치 허용 범위를 공유합니다. 시험 불가능한 조합의 자동 제외는 지원하지 않습니다. 서로 호환되는 조건만 한 명세로 묶으세요.

## 관측과 신뢰 경계

- 관측 파일은 `schema`, `project`, `plan_id`, `source`, `runs`만 받습니다. 출처는 합성 환경인 `synthetic` 또는 관측을 수집한 `local`입니다. 서로 다른 출처를 섞을 수 없습니다.
- 각 실행은 고유 `revision`과 `observations` 배열로 구성합니다. 각 항목에는 `id`와 `value` 또는 `error` 중 하나만 넣습니다. 실제 JSON null을 받았을 때도 value를 생략하지 않습니다.
- `timeout`과 `crash`는 실패, `unavailable`과 누락은 미실행입니다. `capture`는 발생한 예외를 분류합니다. 자체적으로 타임아웃을 걸거나 코드를 격리하지 않으므로 어댑터는 별도의 신뢰된 환경에서 실행하세요.
- `plan_id`는 정렬된 명세·작업·기대값의 SHA-256입니다. `evidence_id`는 제출한 관측 묶음의 SHA-256입니다. 지문은 비교를 돕습니다. 측정값의 진위, 실제 실행 여부, 빌드 출처는 별도로 검증해야 합니다. 판본에는 실제 빌드 ID나 고정 커밋 SHA를 권장합니다.
- 일반 값은 객체 키 순서를 제외하고 엄격하게 비교합니다. 배열 순서, 1과 true, 1과 1.0도 구별합니다. 화면 수치만 지정한 절대 오차를 허용합니다.
- 입력은 파일당 16 MB, 확장 사례·기대값은 총 8 MB, 작업은 최대 4,096건입니다. 환경은 1~10개 축, 축별 1~64개 수준, 총 4,096조합 이내입니다. 이력은 100판본 이내, 판본 수 × 작업 수는 50,000 이하입니다.
- 원본과 출력 경로를 분리하세요. 출력 중 오류가 발생한 폴더는 불완전할 수 있습니다. 종료 코드 2인 경우 소비하지 마세요. 공개할 자료는 합성 예제만 선별합니다.

## 선택 기능 · 판정 사유 검수

일반 checks의 개별 사례에 reasons를 추가하면 expect는 판정 코드가 됩니다. 기존 사례의 지문과 판정은 그대로 유지합니다. 새 기능에는 이 기능을 포함한 엔진 판본이 필요합니다.

```json
{"schema":1,"project":"supply","checks":[{"id":"stock","part":"orders","cases":[
  {"input":{"count":0},"expect":"WAIT","reasons":{"allow":["재고 부족","수량이 부족합니다."],"incompatible":["배송 완료"]}}
]}]}
```

관측 value는 {"decision":"WAIT","reason":"재고 부족"} 형태입니다. 허용 문구는 최소 1개, 양쪽 목록별 최대 128개입니다. 문구당 최대 2,048자입니다. 유니코드 NFC와 공백 정리 후 문장 전체를 대조합니다. 부정, 수치, 추가 문구와 문장 부호를 임의 제거하지 않습니다. 판정과 사유를 따로 검사합니다.

- invalid_reason은 누락·공백·잘못된 형식입니다.
- incompatible_reason은 해당 조건과 맞지 않는 것으로 등록한 사유입니다.
- unverified_reason은 미등록 표현입니다. 정상 바꿔쓰기일 수도 있어 자동 통과를 막고 사람이 확인합니다.

모든 미충족은 사례 FAIL과 전체 HOLD로 처리합니다. 일반 자연어 의미 판단을 제공하지 않습니다. 고객별 사유 목록은 독립 검토하고 비공개로 보관합니다.

## 호환성
기존 schema 1 jobs, observations, check 계약은 유지한다. campaign 명령은 별도 버전 1의 요청과 로컬 장부를 사용한다. [새 계약과 예제](CAMPAIGN.md)를 참고한다. 실행마다 Python 버전과 엔진 파일 지문을 고정한다. experience 스냅샷 컨테이너 버전 1은 기존 프로필 1과 선택형 프로필 2를 구별한다. 2의 보상은 새 투영과 출력 범주의 신규성이다. 이전 판독기는 2를 거절한다. 서로 다른 보상 정의를 같은 실험으로 합산하지 않는다.

캠페인의 사본 검증은 각 호출의 사후 무결성 결과를 관측과 함께 고정한다. 사본이 없거나 내용이 바뀌면 HOLD, 동일 실행을 다시 읽어도 오염된 호출을 반복하지 않는다. 과거 엔진의 장부는 그때와 동일한 엔진·환경에서만 재개할 수 있다. 별도 보안 격리나 악의적 동시 파일 변경에 대한 보호를 보장하지 않는다.

QE14-002부터 로컬 장부의 한 행은 한 개의 원자적 실행 단위다. units는 일반 입력에서 1, 상태 시나리오에서 apply 동작 수다. 호출 수와 남은 예산은 units 합계로 계산한다. 이전 엔진의 기록은 이전 판본에서만 연다. 중단된 순차 비교 비용은 완료 전에도 comparison으로 표시한다. 같은 순서의 완료 증거는 이전 동작을 반복하지 않고 재생한다.

dependencies.changes(before, after, previous=(), current=())는 위치 정보 없는 AST를 기준으로 함수 정의의 추가·삭제·변경과 양쪽 영향을 비교한다. 동적 호출, 중첩, 모듈 문맥 변경 및 관측 누락을 확인해야 한다. 사본은 원본의 UTF-8 바이트 지문이 한 모듈에만 일치할 때 자동 연결한다. 이전 판본의 관측 경로를 새로운 판본에서 관측한 것으로 재사용하지 않는다. 승인·회귀 범위 축소 근거로 쓰지 않는다.

QE20-005의 새 장부는 완료 전 중단 위치도 다음 요청과 결과 지문으로 묶어 보존한다. 이전 버전 장부는 생성 당시의 엔진과 Python으로만 복원한다. verify-run은 현재 보고서 또는 대기 요청과 읽기 전용 SQLite의 해시 연결 및 비용을 검사한다. 제품 코드 실행이나 독립 인수는 포함하지 않는다.

QE19-002에서 campaign.repair.link는 고정 시험의 연결된 트리거마다 수정 전 출력이 발견한 응답과 같은지, 원래 판정기를 다시 적용했을 때 수정 전 실패와 수정 후 통과가 유지되는지 검사한다. 관측을 재사용하므로 제품 추가 호출은 없다. 고정 시험만 별도 통과해도 이 연결이 입증되지 않으면 사본 상태는 HOLD다. 독립 verify()의 입력은 별도 캠페인 관측을 포함하지 않아 해당 추가 검증을 하지 않는다. 오라클은 순수하고 결정적이어야 한다.

QE16-004에서 판정기가 한 입력의 전체 위반을 식별할 수 있으면 Violations(*ids)를 반환한다. 하나 이상 16개 이하의 중복 없는 label 형식 ID다. 정확히 하나의 판정만 하는 기존 True/False/None 계약도 유지한다. 규칙을 전부 검사할 수 없으면 None으로 보류한다. 이름 없는 False를 특정 규칙이 확인된 것으로 바꾸지 않는다. 각 사례의 rules는 적용 결과이고 rule_coverage는 입력 관측의 발견·시도·미실행 규칙이다. 이름 없는 불일치는 null이다. 시간 순서의 명세는 별도다. 검증하지 못한 범위를 위반이 없다고 해석하지 않는다.

한 규칙에 여러 반례가 있으면 탐색에서 처음 관측한 한 건을 축소한다. 한 입력의 규칙은 ID 순서로 정렬하고 재현 순서는 최초 관측 순이다. 기본 재현 한도는 1개, 지정 시 최대 16개다. 최소 3회씩 확보되는 범위에서만 시도한다. 실패가 재현되면 그 규칙이 없는 별도의 이름 있는 실패를 동일 결함으로 인정하지 않는다. 원래 minimum은 첫 시도이고 나머지는 additional_minima에 담는다. 설정 변경과 Candidate.rule_id 변경은 새 계획이다. 규칙명은 고유한 원인 수나 별도 요구사항 수가 아니다.

QE17-006에서 선택형 Adapter.review는 판정기 또는 실행 예산의 일부가 아니다. 학습과 정상 대조의 지문, 점수기 버전과 한계값은 계획에 묶는다. 원시 이력 대신 집계와 지문만 계획에 들어간다. 시험 입력에 대한 추정과 이미 얻은 명세 판정의 대조를 사후 보고한다. 확인되지 않은 추정은 기존 명세 우선순위와 승인에 영향을 주지 않는다. 이력 변경은 새 계획으로 측정한다.

QE13-004 / QE16-005 / QE20-007은 pairs를 선택적으로 계획에 고정한다. 한 블록의 관측에서 특정 입력 하나만 다른 두 점의 전체 JSON 응답 지문을 대조한다. 개별 cases의 명세와 같은 관측의 다중 사용을 분리해 쌍을 counts에 더하지 않는다. SOVIA v1은 기존 개별 관측 집계와 최종 상태를 전달한다. 상세 관계 근거는 로컬 report.json에 둔다. 분석 비용과 실제 재현 호출을 구분한다. pairs.reproduction.calls는 양쪽 합산, pair_attempts는 시도한 쌍의 수다.

추정에서는 완성된 쌍을 시드·블록·축·마스크로 정렬하고 유효한 쌍을 세 묶음에 순환 배치한다. 각 묶음 4개 이상, 기준 문맥 일치, 거절·오류 쌍 없음, 단 한 문맥에서만 두 응답이 다른 경우 CANDIDATE다. 나머지 두 묶음은 동등성을 지지한다. 같은 자료를 나눠 돌려 본 결과이며 독립 재평가나 통계적 유의성 검정이 아니다. 합법적인 예외, 부분 관측 및 여러 축 비교에 따른 우연한 경고와 공통 편향의 미탐이 가능하다. 선언된 관계는 관측된 유효 쌍에서 한 번만 달라도 FAIL이다. 개별 입력의 잘못된 쪽까지 판단하지 않는다. 기준 문맥도 다른 경우 그 차이 자체를 두 번 다시 확인한다. 재현에서는 이미 본 양쪽 응답의 상태와 지문이 다시 일치하는지 검사한다.

QE16-006의 reuse_controls는 호출 전 계획의 일부다. 재현 중 같은 행에서 이미 시험한 음성 대조의 입력·관측 지문을 연결하며 비용 상한은 실제 호출로 계산한다. 재사용 기록은 같은 실행의 cases를 참조한다. 신규 조회를 줄일 때도 최초 대조, 원래 실패의 재실행, 최소 사례의 반복과 네 검증 사본은 생략하지 않는다. 애플리케이션의 결정성은 어댑터 책임이며 이전 실행에서는 가져오지 않는다.

QE12-003부터 Python 의존 그래프의 bindings는 모듈에서 한 이름에 직접 대입한 값의 AST 지문이다. 예를 들어 global:units.CAP이 바뀌면 binding 간선으로 파생값과 읽는 함수를 찾고 호출자까지 추적한다. 어휘 범위는 표준 심벌 표로 확인하고 알려진 모듈 별칭만 따라간다. 대상 소스를 불러오지 않는다. 실제 읽기 관측과 정적 읽기 추정을 구분한다. 상수의 추가·삭제·변경은 changes의 bindings에, 함수의 추가·삭제·변경은 기존 키에 남긴다. 모듈 문맥 변경 결과는 PARTIAL이다. 동적 조회, 실행 중 변경, 클래스 속성, 조건부 바인딩, 표현식 내부 별도 범위와 모듈 재노출 등에는 누락이 있을 수 있다. 이 결과로 회귀 시험을 줄이지 않는다.

## QE20-008 외부 교환

캠페인 스키마 1에서 file-v1은 기존 명세를 유지한다. file-v2는 analysis 객체에 numeric_axes, cross_check, pairs, reuse_controls 네 설정을 모두 요구한다. pairs는 null 또는 declared(문자열 배열), infer(불리언), reserve(정수)를 가진 객체다. 사용 가능한 비교와 예산은 Python 계약과 같다. 파일·표준 입출력 모두 명령·실행 경로·오라클·수정 코드를 전달하지 않는다. 개별 입력에 대한 명세 판정은 미확인이며 추정·명시한 쌍 관계를 구분한다.

exchange --stream은 한 번에 한 요청만 미결 상태로 둔다. stdout에는 UTF-8 JSON 한 줄로 QE.JOB 또는 SOVIA.QA.RESULT를 보낸다. stdin의 QE.OBSERVATION은 줄 끝 LF 포함 1,000,000바이트 이하, outcome은 정규 JSON 변환 후 500,000바이트 이하다. job_id는 전달된 요청의 checksum이어야 한다. 승인되지 않은 필드, 비유한 수, 중복 키, 잘린 줄, 오래된 응답은 거절한다. EOF 자체는 정상 일시 정지다. --answer와 --stream은 동시에 쓰지 않는다. 절대 시간과 외부 실행기 CPU는 대상에서 별도 계측한다. 장부의 callback_ns는 결과 수용 경로만 측정한다. 체크섬은 자료 연결 검사용이다.

## QE20-009 연결의 복원 범위

연결을 열면 확정된 접두부를 한 번 재생하고, 새 관측을 기다리는 동안 같은 SQLite 작성자 잠금을 유지한다. 새 작업을 stdout에 전달하기 전에 계획·비용·다음 요청을 포함하는 중단 지점을 기록하고 해당 jobs 파일을 확인한다. 응답을 거절하거나 EOF가 발생하면 미결 작업에 관측 비용을 청구하지 않는다. 이미 저장한 답의 재전송, 두 번째 작성자, 대화 도중의 독립 검산 요청은 거절한다. 연결을 닫은 후 verify-run을 실행한다. 개별 응답 수용 단계에서 결과가 불명확하게 끊기면 기존 미완료 호출 보호를 유지한다. 타임아웃을 포함한 대상 프로세스의 생명주기는 호출자가 관리한다. 재개 시 버전·원본 파일·현재 작업과 장부를 다시 확인한다. 파일 교환 모드도 답을 기록하기 전에 현재 작업 파일이 그대로인지 확인한다.

## QE19-003 관측 재검사

Candidate.recheck는 선택적 불리언이다. true이면 고정 스위트를 하나도 바꾸지 않고 별도 사본에 기준·탐색·수치 개입 관측을 대조한다. 계획에 예약한 recheck 비용은 최대 4 × (기준 행 수 + screen + 정수 개입의 최대 호출 수)다. 고정 시험 비용과 재현 예산은 별도다. repair.calls는 기존 고정 시험, repair.recheck.calls는 보강 검사, repair.total_calls는 두 검사의 합계다. 비용 장부에는 recheck 단계가 추가된다.

같은 행 번호, 동일 입력에 일치하는 이전 관측만 합친다. 모든 원래 관측에 개별 명세가 있어야 한다. 미확인·거절·불안정·판정 불가가 남으면 HOLD다. 기존 스위트와 원본 연결을 통과한 경우에만 추가한다. 이전 결과를 사본 원본의 출력 지문과 규칙 단위로 대조한다. 수정안에는 최초에 고정한 개별 판정기를 그대로 적용한다. 두 쌍의 전후 응답 지문과 원본 및 각 사본의 무결성을 확인한다. 검산 불가, 수정안의 오류, 반복 불일치 중 하나라도 있으면 보강 성공으로 표시하지 않는다. 각 runs 배열 위치는 같은 cases의 입력과 연결되고 fault는 original_differs, regression, unresolved, unassessed, unavailable, copy_changed 또는 null이다. 불완전한 배열은 끝까지 검증되지 않은 상태다. 전체 제품 승인이나 추정 관계, 상태 시나리오의 수정 검증으로 확대하지 않는다.

## 추가 선택 기능의 호환성

- QE13-005의 Equivalence.exceptions를 지정하면 쌍 설정 버전이 2가 된다. 계획의 필드별 예외 조건은 입력에만 적용한다. 제외는 명시한 출력 동등성 비교에만 적용하고 개별 명세 판정은 유지한다. 완전한 비교 쌍 중 제외 수는 pairs.exempt, 패널별 마스크는 panels의 exempt에 보존한다. 과거에 선언하지 않았던 예외를 관측 후 추가하면 새 계획으로 시작한다.
- QE19-004에서 Candidate.reuse_fixed 또는 stop_on_regression은 recheck=True일 때만 지정한다. 장부의 verification으로 이미 지불한 관측은 recheck.links에서 위치·실행 순서·고정 사례 ID·기존 장부 순번에 연결한다. recheck.calls는 추가로 실행한 호출 수다. reused는 다시 판정한 출력 수, incomplete는 네 대조를 끝내지 않은 입력 수, unreviewed는 대조하지 않은 개별 출력 수다. 남은 대조가 있으면 검증된 후보로 표시하지 않는다. 두 옵션 모두 최악 비용을 먼저 예약한다.
- QE17-007에서 advisory.from_history에 decided_percent를 지정하는 경우 정상 대조의 조건부 목표를 계획에 포함한다. 평가용 라벨을 경고 계산에 사용하지 않는다. comparison.fpr은 개별 판정을 받은 음성만 분모에 넣는다. comparison.overall_fpr은 보류된 음성도 분모에 포함한다. 점수 경고는 명세 위반을 대체하지 않는다. 분모가 없으면 null이다.
