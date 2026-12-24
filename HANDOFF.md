# 다음 개발자를 위한 인계

2026-12-24 KST · 초기 구현 [fa901f3af888b429b838b3d42dcaebf70cd5a35e](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/fa901f3af888b429b838b3d42dcaebf70cd5a35e)

## 시작점

- [상태와 검증 범위](STATUS.md)를 읽고 [README](README.md)의 데모·SQLite 예제를 새 출력 폴더에서 재현합니다.
- 실행 순서는 `quality_engine/__main__.py` → `plan.py` → 로컬 어댑터 → `evaluate.py` → `report.py`입니다. 조합 선택은 `matrix.py`, 방향·모션 계산은 `math_tools.py`에 있습니다.
- 공개 예제는 실제 고객 규정이나 제품 실행 결과를 포함하지 않습니다. 앱별 어댑터는 외부 앱의 검증 경로에 둡니다. 저장소 사이에 자동 쓰기 경로는 없습니다.

## 다음 작업 후보

1. QE-08 · 기존 규정 조회 앱을 대상으로 [첫 파일럿](docs/INTEGRATION.md)을 읽기 전용으로 구성합니다. 브라우저 수집값과 수동 확인을 같은 판본에서 대조합니다. 앱 쪽 변경과 실제 연결은 별도 범위입니다.
2. QE-09 · Python 3.11과 Windows PowerShell에서 명령 재현, 한글 경로, 파일 잠금, HTML 좁은 화면과 키보드 사용성을 확인합니다.
3. QE-10 · 비용과 품질 비교를 위해 고유 결함, 오경보, 재발과 처리 시간을 동일한 기준으로 수집합니다. 실제 결과를 보기 전 판정을 자동으로 적용하지 않습니다.

원본 증거를 덮어쓰지 않습니다. 이전 입력이 불완전하면 새 폴더에 다시 수집합니다. 명세나 결과의 버전을 변경한 경우 [데이터 계약](docs/CONTRACT.md)을 함께 갱신합니다.

## QE-11 인계

사유 계약은 docs/CONTRACT.md와 tests/test_reasons.py 참조. 제품별 문구는 외부 어댑터에서 관리합니다. 미등록 문구를 자동 승인하지 않습니다.

### 2026-12-24 KST · feature/auto-relations

기준 feature/decision-reasons @ 9722a8697aa9cee59cd48a5dfd7ab98eddfc906c. discover 명령과 독립된 후보 관계 탐색 모듈을 추가했다. compileall, 로컬 unittest 39개, demo 회귀 및 복구, SQLite 16건을 확인했다. 스키마와 기존 판정 경로는 유지했다. 독립 검수와 배포는 미실행이다. 신규 데이터로 오경보와 미관측 범위를 추가 측정하기 전까지 자동 차단에 쓰지 않는다.

### 2026-12-24 KST · feature/context-signals

기준 feature/auto-relations @ fdfebb39d269d585a40497165963f6a23c39b886. context 명령에서 주변 필드와 문장 유사도를 비교한다. 기존 discover와 check 판정은 유지한다. 로컬 compileall, unittest 45개, demo, SQLite 16건을 확인했다. 자유 문장의 사실성은 보증하지 않는다. 다음 검증은 별도 작성자의 처음 보는 표현과 문맥을 대상으로 한다. 독립 검수와 배포는 미실행이다.

### 2026-12-24 KST · feature/event-logic

기준 feature/context-signals @ f38669514a3f7a0405355652d6244cec0d78cb0e. logic, claims 명령과 로컬 입력 변경 실험 API를 추가했다. 로컬 compileall, unittest 54건, demo, SQLite 16건을 확인했다. 독립 검수 및 운영 배포는 미실행이다. 기존 check와 context 판정은 유지했다. 다음 검토에서는 생략된 주어, 중첩 조건, 복수 원인과 시간 범위의 예외를 별도 표본으로 검증한다.

### 2026-12-24 KST · feature/auto-experiments

기준 feature/event-logic @ 53faa596f7a0665b5872ce4d8b032ebdcdcd6963. experiment-plan 명령, explore 콜백 API, 단일 변수 실험과 결과 기반 경계 탐색을 추가했다. 로컬 compileall, unittest 62개, demo, SQLite 16건을 확인했다. 독립 검수와 운영 배포는 수행하지 않았다. 비단조 구간, 복수 변수 상호작용, 새로운 정상 표본에 대한 오경고를 추가 검증할 수 있다. 기존 판정 경로는 유지했다.

### 2026-12-24 KST · feature/multivariable-rotation

기준 feature/auto-experiments @ 33da574d176ff99fb9762e22a3df702eb03dc2c1. interaction-plan, 다변수 회전 표본과 조합 시험, 부분집합 최소화·재현, 전수 비교를 추가했다. 기존 검사 경로는 유지했다. compileall, unittest 70건, demo, SQLite 16건 자체 확인. 독립 검수와 운영 배포는 미실행이다. 회전의 일관된 우위는 입증되지 않았다. 다음 평가 대상은 다른 값 수준과 보지 않은 실제 결함 사례다.

### 2026-12-24 KST · feature/adaptive-budget

기준 feature/multivariable-rotation @ 0a206ffcbbef7aedb8a59654b3caa7e873ea21de. adaptive-demo, adaptive 및 schedule을 추가했다. 결과에 따라 전략과 실험 횟수를 배분하고 예산을 넘지 않도록 검사한다. 기존 경로는 유지했다. compileall, 로컬 unittest 78건, 합성 데모, SQLite 16건 확인. 실제 결함과 경고를 구분한다. 독립 검수와 배포는 미실행이다. 다음 과제는 평가에 사용하지 않은 실제 결함 표본과 실행 비용이 다른 콜백의 검증이다.

### 2026-12-24 KST · feature/experience-transfer

기준 feature/adaptive-budget @ ba3d54e83d2fac05a1144b93a821aa59b3c3e6f6. transfer.learn, prior, transfer 및 선택적 탐색 가중치를 추가했다. 기존 기본 경로 유지. 로컬 compileall, unittest 84건, 합성 데모, SQLite 16건 통과. 이력 없는 경우와 잘못된 이력, 예산, 중복, 개인정보 필드 제외를 검사했다. 타 제품 평가에서 예산에 따라 손해가 발생하므로 실험 옵션 유지. 다음은 독립 제품의 확정 결함으로 재검증. 공식 인수 UNASSESSED, 독립 검수 및 배포 NOT_RUN.

### 2026-12-24 KST 시작 · feature/selective-transfer

기준 feature/experience-transfer @ a48addd1fd72da47d97b58f88ea0f6ec5de14955. 입력 유형 비중과 과거 전략 요약으로 후보를 선택하고 동일 블록에서 두 전략을 비교한다. 예산과 관찰 이력을 공유하며 기존 기본 경로를 유지했다. 로컬 compileall, unittest 88건, 데모, SQLite 16건 통과. 소규모 예산에서 검출 손실이 관측돼 기본 전환 보류. 다음은 평가용 확정 결함 확보와 초기 탐색 비용 개선. 공식 인수 UNASSESSED, 독립 검수·배포 NOT_RUN.

### 2026-12-25 KST · feature/autonomous-quality-engine

기준 feature/selective-transfer @ c7e801339fbe63cc7a9e594cc471c5ba06cdc618. [실행 진입점](START_HERE.md)과 [다음 작업](NEXT_ACTIONS.md)을 확인한다. QE-10~20 최종설계 및 지침 인계. 구현 변경 없음. QE-10 READY, 신규 실험·독립 검수·배포 NOT_RUN, 공식 인수 UNASSESSED. 7단계 기본 정책 유지.

### QE10-001 · 2026-12-25 KST
d904498b8accb4b347153463c9571409b75bc1a2 기준 88건 및 SQLite 16건 통과. sequential.sequential은 adaptive의 선택 경로다. 마스크 0은 훈련 후 별도 안정성 확인 단계다. 파일럿과 본탐색 사이 동일 (블록, 마스크)는 한 번만 부른다. 확률은 관측 대리효용의 비교에만 쓴다. experiment registry와 tests/test_sequential.py 참조.

QE11/15 · 23e1f0b7d7ae5f9aafe392ab89870c1610ad9071, 29bb9de8904b2fd72827b71f446de50923b7f8b8. python -m examples.shift 및 python -m examples.sweep runs/new --workers 2. seed와 오류는 examples/paired.py의 평가기에서만 생성한다. 관측 시그니처는 해시 가능한 요약이며 전체 표는 정책에 넘기지 않는다.
dependencies.analyze → impact, relations.probe → infer, scenarios.exercise → replay. 동적 호출은 미확정으로 남기고 관측 경로만 추가한다. 테스트 fixture와 실서비스를 분리한다.

QE16~18 · reduce_case는 단일한 실패 판별자를 새 상태에서 실행한다. 작은 변경은 부분집합 크기 순서, 큰 변경은 삭제 단위만 확인한다. calibration은 별도 라벨, experience는 대상 제품 계보 ID 단위로 제외한다. 스냅샷에 원본 필드가 남지 않는지 검사하며 지문 자체의 추측 가능성은 남는다.
QE19 verify는 고정된 외부 사례와 원본 파일 SHA를 대조한다. 경계 연산자 제안은 개발자의 검토 대상이다. 사본 실행은 보안 격리 환경이 아니다.
campaign.audit와 CLI campaign가 동일 경로를 쓴다. plan과 로컬 SQLite 파일을 함께 보존한다. 불명확한 실행은 재시작 보류. 진입점은 docs/CAMPAIGN.md 참조.

QE20-002 · 파일 교환은 docs/CAMPAIGN.md의 exchange와 examples.offline을 따른다. 외부 프로그램의 명령이나 출력 경로는 요청으로 받지 않는다. 신뢰한 환경에서 특정 job에 대한 관측 한 건만 제공한다. 과거 실행은 당시 엔진과 환경으로만 재개한다.

QE13-002 / QE20-004 · examples/integer.json을 사용해 --stop-after 11 뒤 --resume. 새 입력을 시험할 때 numeric_axes만큼 정수 축이 있어야 한다. 조합과 수치 개입 모두 끝난 후에 명세로 채점한다. 근거가 없는 업무상 단정은 금지한다.

QE14-002 · docs/CAMPAIGN.md의 timeline.json과 fixed.json은 같은 시나리오를 비교한다. journal은 완료한 사건 묶음의 동작 수로 계상한다. 중단된 1회가 완료된 증거가 없으면 보류한다.

QE20-005 · 폴더별 verify-run으로 현재 중단·완료 근거를 읽기 전용 검증한다. 과거 폴더는 그 엔진과 바이트가 동일한 작업 사본이 필요하다. 새 요청에 기존 실행 폴더를 재사용하지 않는다.

QE19-002 · 6c14973 이후 사본을 확인할 때 기존 입력과 응답, 기존 오라클을 함께 대조한다. 이전 버전에서 관측된 검증 상태를 새 증거로 읽지 않는다.

QE16-004 · Violations와 reproduce_limit 추가. 기존 bool 계약은 한 실패 기준이다. named candidate는 rule_id를 고정해야 한다. examples/rules.json으로 재개 시험.

QE15-006·007 · 12행과 보수의 조합 설계 추가. 새 cyclic15 선택 가능. 순차 집중의 희소 분포 손실로 일반 승격 거부.

QE15-008 · 이웃당 추가 호출을 예산에 포함해 검증했다. 이웃이 모두 정상이라는 사실만으로 고유 원인이라고 단정하지 않는다.

QE15-009 · python -B -m examples.check_studies. 이웃 확인 중 중단 후 그대로 이어간다. 기존 기본값 7 유지.

QE17-006/20-006 · 보정 점수와 명세를 분리했다. examples/review.json의 명세와 점수 반전은 tests.test_advisory에서 대조한다.

QE13-004 / QE16-005 / QE20-007 · examples/pair.json과 declared.json의 동등성 실험을 같은 탐색으로 실행한다. 전자는 미확인 추정, 후자는 명시한 관계다. 66회에 중단하면 쌍 중 한 입력만 실제 호출한 상태다. 같은 장부로 복원 후 75회 및 verify-run을 확인한다.

QE16-006 · 같은 실행의 음성 대조 재사용은 명시한 결정적 어댑터에만 허용한다. examples/reuse.json과 pair.json을 대조한다. 64회 탐색 이후 재현 지출과 총비용을 구분한다.

QE12-003 · global: 접두사와 binding 간선을 추가했다. 함수가 같아도 모듈 값이 바뀌면 해당 지점에서 양쪽 영향 범위를 찾는다. 동적 할당과 미해결 범위는 수동 확인한다.

QE20-008 · python -B -m examples.external runs/external 후 python -B -m quality_engine verify-run runs/external. 15호출, 순서에 따른 합계 위반, 원본 HOLD. 표준 입출력 중 EOF와 파일 재개는 tests.test_channel 참조. 기존 장부 복구는 생성한 엔진과 Python 버전을 유지한다.

QE20-009 · --stream이 한 연결 안에서 이미 확정한 기록을 반복 재생하지 않는다. 대화 중에는 작성자 잠금이 유지된다. EOF와 출력 오류로 중지한 뒤 verify-run으로 현재 대기 요청을 검산한다.

QE19-003 · examples/quota-regression.json과 quota-recheck.json을 새 폴더에서 실행한다. 59회 중단 후 102회 재개 완료. 두 사례의 원본은 HOLD이고 첫 후보의 고정 검증은 통과하나 재검사에서 기각된다.
