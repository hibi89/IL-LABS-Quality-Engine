# 검증 상태 · 2026-12-24 KST

대상 구현은 [fa901f3af888b429b838b3d42dcaebf70cd5a35e](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/fa901f3af888b429b838b3d42dcaebf70cd5a35e)입니다. 초기 로컬 도구 구현 후보입니다. 아래 기록은 작성자의 자체 검사입니다.

| 단위 | 기능 | 자체 확인 |
|---|---|---|
| QE-01 | 고정 명세, 일반 검사와 로컬 어댑터 | 잘못된 입력·판본·지문·중복·누락 검사 |
| QE-02 | 이벤트 순열과 불변량 | 재수신 12가지, 동액 신규 ID, 반품, 충돌 |
| QE-03 | 환경 조합 선택 | 1,680개 중 35개 계획에서 211개 값 쌍을 별도 열거로 대조 |
| QE-04 | 화면 사실과 수치 비교 | 잘못된 근거와 비례 축소 검출 |
| QE-05 | 고차원 추세와 회귀 | 방향 이탈·재발·증거 누락·정지·왕복 처리 |
| QE-06 | CLI, 보고서 및 관제 파일 | 동일 입력 재검사, 종료 코드와 결과 재현, 기존 출력 폴더 보호 |
| QE-07 | 모션 CSV | 양 끝점·단조성·중간 속도 확인 |

## 재현 결과

- Linux Python 3.12.16 및 3.13.5에서 표준 라이브러리 테스트 각각 28/28 통과. Python 3.11 문법 호환성을 대상으로 작성했습니다. 3.11 런타임과 Windows 실기기는 미검증입니다.
- 합성 시험 5판본의 통과 사례는 차례로 27, 33, 39, 27, 39건입니다. r4의 실패 12건 중 6건은 재발입니다. r5에서 12건이 복구됐습니다. 사례 수를 고유 결함 수로 해석하지 않습니다.
- 신규 메모리 SQLite에서 합성 거래를 실집계한 결과 수량 기준 15/16, 이벤트 ID와 수량 기준 16/16입니다.
- 기계 판독용 출력과 정적 HTML을 재생성해 비교했습니다. 실제 브라우저 시각 인수, 실제품 연결, 독립 감사, 외부 CI, 고객 인수와 운영 배포는 NOT_RUN입니다. 외부 권한 변경이나 서비스 연결은 없습니다.

실제 제품에 대한 효과와 비용 절감률은 UNMEASURED입니다. 전체 상품 검증률은 UNASSESSED입니다.

## QE-11 · 판정 사유 계약

선택 기능으로 추가했습니다. Python 3.12 및 3.13 자체 테스트 각각 32/32, 기존 데모 및 SQLite 16/16 통과. 독립 검수 미실행.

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

QE10-001 구현 후보 · Python 3.11.9 Windows 11 Pro. 순차 선택 국소 5건 통과. 7 기본 유지. 성능 승격 보류.
자체 회귀 93/93, compileall, demo r4 HOLD→r5 PASS, SQLite 16/16.

QE11-001/002 · 29bb9de8904b2fd72827b71f446de50923b7f8b8, 97/97. QE15-001 탐색 부분 선행 · 2~12축, 배분·재할당·제거군 비교 준비. 후속 12~14, 16~20과 통합 전까지 후보. 실험 원장의 비용 한계 참조.
QE12~14 국소 9건 통과. 분리 검증도 공통 편향이 있으면 오탐하므로 후보로만 사용.

QE15-002/16~18 자체 점검 122/122, demo, SQLite 16/16. tests.test_experience의 unittest.run 이름 충돌은 callback으로 변경해 재검증했다. 독립 인수·기본 정책 승격 보류.
QE19 사본 검증 국소 3건 통과. QE15-003 별도 150쌍, 단일 신호 복수 조건 개선, 정확 조건 한계 유지.
QE20-001 로컬 통합 후보. 7 기본 유지. QE19까지 8399c9d5de7c22bfc7804baa00fb608e8cd19839 126건 회귀 통과.

2026-12-25 KST · QE20-002 파일 교환 추가. Python 3.11.9 전체 136건 및 SQLite 16건. 예외 재현은 업무상 확정과 별도. 기본 경로 변경 없음. 새 정책과 실제품 도입은 보류한다.

QE13-002 / QE20-004 · 선택형 수치 개입과 세 구간 증거를 통합했다. 선언된 명세가 없으면 새로운 반례는 추론 후보로 표시한다. 현재 계단형 정상의 반례 경고가 많아 기본 적용하지 않는다.

QE14-002 · 가상 시각, 재시도, 경계, 복원과 상호 배치를 통합했다. 3.11.9 전체 157건과 합성 데모·SQLite 16건 통과. 복원과 실패 재현은 완료 동작 기준이다. 기본 정책과 실서비스 상태는 변경하지 않았다.

QE11-004 · 164개 자체 검사와 SQLite 16건 확인. 8개 단위의 가배분은 합성 조건에서 전환과 비열화 기준을 충족한다. 일반 용도 기본 정책 유지.

QE20-005 · 3.11.9 전체 174개, SQLite 16개. verify-run과 estimate를 새 CLI로 제공한다. 기존 캠페인의 중단·완료 호환 범위는 docs/CONTRACT.md를 확인한다.

QE19-002 · 원래 불일치와 사본 결과 연결을 추가했다. 178 자체 테스트와 SQLite 16건 통과. 다른 실패로의 전환은 QE16-004 별도 검증.

QE16-004 · 150쌍에서 두 규칙을 따로 확인하면 각 최소 재현 150건. 추가 비용 평균 6.76회. 예산 부족·판정 불명·다른 명세 실패를 구분한다.

QE15-006·007 · 5..11축 3·4축 패턴 전수와 61,200개 고정 실험. 1회 분산 추가는 일부 블록만 실패하는 경우 미달.

QE15-008 · 72,900개 실행의 오류 호출 집계. 3개 이웃의 6축 정확 탐색은 개선, 희소 네 축 하한은 미달.

QE15-009 · 최초 두 오류의 전체 이웃을 확인하는 neighbor15 선택 경로. 사전 한정 조건 만족, 희소한 보수 쌍 등 일반 우위 실패. 재검산 가능한 공개 자료 189,150행.

QE17-006/20-006 · 사전 학습 및 음성 대조가 있는 경우 선택형 보고서를 작성한다. 거꾸로 된 점수에서도 명세·호출 동일. 자동 판정 영향 없음.

QE13-004 / QE16-005 / QE20-007 · 한 축 차이의 출력 쌍을 대조하고 공통 문맥을 축소한다. 추정은 개별 입력의 정답으로 쓰지 않는다. 국소 7건 통과.
