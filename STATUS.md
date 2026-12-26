## QE V3 · 단독 실행 검증 · 2026-12-26 KST · feature/coverage-preserving-probes

### 선택형 경로 검사

시험 코드 86b3c73fbf1802fd278af41e3ef232f08727110a. [결과](docs/ROUTES-RESULTS.md) · [안내](docs/ROUTES.md). 제한 합성 계약에서 탐욕 1024회보다 1건 더 예산 안에 들어왔다. 5축에서는 탐욕 64회와 동률이다. 일반 우위와 독립 심사는 미확인이다. V3 기본 실행 경로는 그대로다.

[실행 안내](docs/V3.md) · [합성 결과와 반례](docs/V3-RESULTS.md) · [사전 인수 기준](docs/V3-PLAN.md) · [재개 지점](HANDOFF.md)

- 기준 `9bd9550d38b3002c4b474ae954951433882e618e`에서 분리했다. 실행 엔진 검증본 `fd5241009fefeb0e24b97f1af133b02cf1c714b8`에 수신기 대조 예제와 세 시험을 더한 코드가 `b611a123a2c052a6a3e326fa8ca2028481c913e2`다. 두 코드의 `quality_engine` 트리는 `c7234dd68497433c977f7d0da3d349e7c5b9ec09`로 동일하다. 후속 변경은 문서에 한한다.
- Python 3.11.9와 3.13.17, Windows에서 각 고정 사본에 `python -m compileall -q quality_engine examples tests`와 `python -m unittest discover -v`를 실행했다. 앞 코드 각 533건, 최종 코드 각 536건 통과. 격리 환경에서 발생한 하드 링크 생성 권한 오류와 초기 3.13 하위 명령의 15초 초과는 시험 한도를 유지한 채 일반 Windows에서 다시 확인했다.
- `demo`의 회귀 HOLD와 수정 PASS, README의 SQLite 세 명령 결과 PASS, `examples.witness_study`와 `examples.probe_study`의 합계 10개 파일이 두 버전의 기존 보관본과 바이트 단위로 일치했다. V2 설계·검산·실행·복원, auto 예제와 네 판본 이력을 재실행했다. 기존 `examples.confirmation_study`와 연구 자료를 유지했고 QE15-013 관찰 157,500행에서 요약 600행·비용 8행이 일치했다.
- QE-W03~W08과 AC-01~12는 아래 V2의 판정과 명령을 보존한다. 이번 검사는 V3-01~08과 기존 기능 회귀에 한정한다. 별도 업무 인수, 독립 감사, 정책 승격과 출시 권한은 없다.
- Windows PowerShell 5.1에서 설치본 안내의 명령 19개와 종료 코드를 확인했다. 로컬 함수 예제와 격리 HTTP 시험을 포함한 8개 실행을 다시 검산했다. 단일점 주입은 1,026회 직접 실행하고 각 위치별 결과를 원래 비교와 대조했다.
- GitHub의 `2b573841ebff856f5eab3917e7aa40244e24fc0b`을 새로 받아 [CI 요약](docs/V3.md#6-판정과-ci)을 대조했다. 기존 Bash 예제에서 Windows 기본·CP949·CP1252는 UTF-8과 달랐고 ASCII는 HOLD가 입력 오류로 바뀌었다. 두 셸의 출력 인코딩을 명시한 예제로 고쳤다. Git Bash와 Windows PowerShell 5.1에서 로컬 임시 파일을 사용해 22가지 조건의 기존 내용 보존, 종료 코드 0·1·2·3, 줄바꿈을 통일한 요약 일치를 확인했다. 원격 Actions 실행은 포함하지 않는다.

| 항목 | 단독 실행에서 확인한 내용 | 재현 명령 또는 증거 |
|---|---|---|
| V3-01 | 기존 인수 기록에 따른 격리 제품의 실패·수정·후속 판본과 과거판 재투입을 대조했다. 재투입은 실사용 재발로 더하지 않았다. | 제품 증거는 비공개로 보존한다. 공개 재현에는 `python -m examples.change_walkthrough --simulate-review --out runs/shop-01`을 사용한다. |
| V3-02 | 로컬 함수와 기록 파일, 실제 루프백 시험 경로를 대조했다. 항목·비용·입력 판본·포트·검토 기록이 계획과 다르면 첫 호출 전에 거부한다. | `python -m unittest tests.test_change_cli tests.test_changes` |
| V3-03 | 반복되는 위반은 별도 필드의 값이 흔들려도 보존한다. 정답 누락, 기준판 미확인, 초기화 실패, 간헐 신호와 안정적 재현을 구분했다. | `python -m unittest tests.test_change_signals` |
| V3-04 | 증거를 복원하고 선택·판정·비용을 다시 검산했다. 명시한 중단은 재개하며 결과를 모르는 쓰기는 재시도하지 않는다. | `python -m unittest tests.test_change_journal tests.test_change_extension` |
| V3-05 | 재현된 위반과 수정 후 통과, 필수 완료, 명시적 검토가 있어야 등록한다. 중복 등록, 원래 검토 목록 누락과 범위 교체를 대조했다. | `python -m unittest tests.test_changes tests.test_change_cli` |
| V3-06 | 입력 순서 7개, 조합과 제외 조건, 한도와 축소를 대조했다. 331개 명세·498개 동작에서 고정 전후 4,634번 충분한 예산으로 허용 입력 전체를 순회했다. | `python -m unittest tests.test_change_domain tests.test_change_order tests.test_change_signals` · [선택과 비용 비교](docs/V3-RESULTS.md) |
| V3-07 | 고정·독립 항목, 전송 중복과 충돌, 판본·조직 경계를 확인했다. 합성 파일 24개에서 신규 2개, 재수신 3개, 격리 19개였다. | `python -m examples.plan_profile --out runs/profile` · `python -m unittest tests.test_plan_events tests.test_change_profile tests.test_refund_check` |
| V3-08 | 새 설치 두 곳에서 Python 간 양방향 검산, 재개, 재현, 결과 코드 및 요약 대조 64개 동작을 확인했다. 한글 폴더와 Windows 실행기·오프라인 보고서도 점검했다. 16개 HTML의 너비 320·390·768·1280픽셀에서 배치와 필터를 확인했다. | `python -m unittest tests.test_change_install tests.test_change_cli` · [설치](docs/V3.md#독립-설치) |

**판정의 범위**는 지원하는 제한 입력과 실제로 관찰한 사례다. 기존 캠페인의 기본값 legacy7을 유지한다. V3의 일반 조회는 auto, 순차 동작이나 방향이 명시된 대규모 조회는 explore로 배분하고 두 번 관찰한다. 간헐 신호 손실과 분포별 역전이 있어 비용 절감 옵션은 자동 승격하지 않았다. 미사용 제품군의 일반화와 경제성은 미확인이다. [SOVIA](docs/SOVIA-QE.md)의 외부 수신기·별도 정답표·ML군과 운영 비교는 NOT_RUN이다.

## SOVIA 설계 대조와 QE 단독 검증 · 2026-12-26 KST

[범위와 실행법](docs/SOVIA-QE.md) · ec631c304ce8b3037b78ef8f4121a249c4c3bf7d에서 Python 3.11과 3.13 각각 compileall 및 전체 486건 통과. 회귀 HOLD, 수정 PASS, SQLite PASS의 JSON 보고서 6개가 각 환경의 기존 보관본과 일치했다. 별도 설치한 3.11에서 계획 4묶음을 읽었다.

QE 실제 네 판본 × 합성 조건 2개 × 반복 2회 × 환경 2개로 32회 실행했다. 총 112회 호출을 기록했다. 기준 입력 0의 실제 호출 여부와 보고값을 추적에서 재계산하고 계획 참조와 증거 지문을 대조했다. 결함판 3회 조건만 불일치했다. 동일 원인 한 건이며 외부 제품 인수, 공동 실험, 독립 감사와 출시 승인은 포함하지 않는다.

## 자동 선택 검증 · 2026-12-25 16:47 KST · feature/coverage-preserving-probes

[실행법](docs/AUTO.md) · [전체 합성 비교](docs/AUTO-RESULTS.md). policy=auto는 기존 요청에 선택해서 사용한다. 합성 336군 × 150쌍을 재집계하고, 동결 후 보고서 수정이 있는 최종 엔진에서 auto 추적 156건을 재실행했다. 660회 균등 한 점 검출률은 7단계 13.87%, balanced 11.03%, auto 18.17%였다. 7단계 대비 +4.30%p로 사전 기준 +5%p에는 미달했다. 기본값 legacy7을 유지한다. 실제 제품의 적용 자료는 비공개로 분리했다.

21ccf5b의 Python 3.11.9와 3.13.17 고정 사본에서 각각 compileall과 전체 480건 통과. demo·SQLite·witness_study·probe_study 결과 16개가 기존 기준과 일치했다. 6057e47의 자동 시연 추가 시험 1건도 두 판본에서 각각 통과했다. 독립 업무 인수와 출시 승인은 포함하지 않는다.

## 최종 결과 · 2026-12-25 16:24 KST · feature/coverage-preserving-probes

QE-W03~08 구현과 자체 인수 12건, 추가 비교와 반증까지 마쳤다. [실행법](docs/COVERAGE.md) · [전체 합성 집계](docs/QE-W07-followup.md). 9d29f9e의 150쌍 520군을 완결하고 초기화 대조 2군까지 별도 계산으로 검산했다. 혼합 오류에서 7단계 대비 +21.70~26.00%p였으며 호출 수를 30% 줄여도 네 구간 모두 기존 검출률을 넘었다. 660회 균등 한 점에서는 12.97%에서 10.97%로 하락했다. 기본 정책은 legacy7로 유지한다. 독립 업무 인수와 출시 승인은 포함하지 않는다.

## 후속 인수 근거 · 2026-12-25 KST · feature/coverage-preserving-probes

실행 엔진 cfa5fc7f110f4f89222521b011ad7513ffb00b04. W03~W06은 선택형 확장, 파일 교환, 기록 재검산과 제약 복구를 포함한다. W07의 [추가 반증](docs/QE-W07-followup.md)과 W08의 비공개 로컬 재실행은 평가 범위를 구분했다. 독립 인수와 기본 정책 변경은 보류다.

| 항목 | 판정 | 추가 근거 |
|---|---|---|
| AC-01~03 | 자체 통과 | 기존 3,360가지 외에 5개 크기의 변환 5,600가지 및 잘못된 표를 tests.test_coverage_extension에서 대조 |
| AC-04~05 | 자체 통과 | 기존 요청을 증액하지 않으며 HOLD에서 파일 교환과 실행을 차단. 단독 변화 필수 행 8개는 8회 HOLD, 9회 READY, 기준 행까지 고정하면 10회 READY. 256개 원점에서 112쌍 확인 |
| AC-06~08 | 자체 통과 | tests.test_coverage_evidence 및 tests.test_coverage_replay. 호출자가 행을 바꾼 경우, 가변 기대값 재사용, 충돌하는 오류 축소, 중복·변경·누락된 증거 재현 후 수정. 저장된 발견·비용·경로 변조 거절 |
| AC-09~10 | 자체 통과 | tests.test_feasible_pairs. 필수 행이 있는 6회에서 단일 교체가 실패하던 경우를 복구하고 예산 부족은 UNKNOWN 유지. 부호·동치·반대 열 및 불가능한 필수 행 대조 |
| AC-11 | 자체 통과 | 기존 실패군 유지. 별도 12·16행의 축 대체 하한 동시 충족 기각. W07E 산술 대조에서 잘못된 기준으로 50% 오탐 재현 |
| AC-12 | 자체 통과 | CPython 3.11.9와 3.13.17 각각 고정 사본 compileall 및 전체 473건 통과. demo 9개, SQLite 5개, witness_study와 probe_study 각 1개 파일이 e13f8a0과 바이트 단위 일치. 이후 추가된 합성 대조 1건도 두 버전에서 각각 통과 |

전체 명령은 [설계 §8](docs/QE_V2_FINAL.md#acceptance)과 [실행 안내](docs/COVERAGE.md)에 있다. 272c2dbd8afd506b11be29fbb7cbfda1fbbe1550의 추가 검사는 `python -m unittest tests.test_coverage_controls`다. 배포용 오프라인 사본의 두 Python 버전에서 같은 design/1 계획 파일을 생성했다. CLI 실행·재검산·파일 교환·R17·balanced를 확인했다. 다음은 사전 정의된 업무 근거의 독립 확인이다. 선행 이력의 실험 단계와 결과는 아래에 보존했다.

## 검증 결과 · 2026-12-25 KST · feature/coverage-preserving-probes

시작 e13f8a098ecad2b18bdb12a25ee405836cd1e053 → 제품 연결 및 엔진 d9a33d571602639414b8cbfc1ceb1792d640419f → 후속 반증 예제 fae61f2ef489ca69dcb1ecf2890395447da19e5e. 아래 인수표 AC-01~12는 개발자 자체 검증 통과다. W03~06 구현, W07 본평가와 반증, W08 승인된 로컬 기능 시험을 수행했다. 업무별 미확정 요건과 독립 인수는 남아 있다.

- AC-12 최종 확인. 고정 사본 CPython 3.11.9에서 compileall, unittest discover -v 449/449 통과. 아래 demo·SQLite 사례와 witness_study·probe_study 결과가 시작 커밋과 파일 단위로 일치했다. CPython 3.13.17은 신규 16건만 통과했다. [신규 세 명령](docs/COVERAGE.md)을 새 사본에서 실행하고 두 계획 파일의 SHA-256 일치를 확인했다.
- [W07 전체 비교와 기각 근거](docs/QE-W07.md). 150쌍 256군. 혼합 660회에서 7단계 78.533%, M 75.733%. 축 대체 보강은 C4 감소로 기각했다. 7단계 유지, 독립 감사 미실시, 출시 보류.
- 재개 시 이 브랜치의 최신 HEAD에서 시작한다. 같은 실험은 새 폴더로 분리하고 미완료 반복을 더하지 않는다. 다음 검증은 추가 행의 C4 하한을 고정한 축 대체 실험과 독립 업무 라벨을 확보한 비교다. 과거 중지 과제는 재개하지 않는다.

## V2 검증 재개 · 2026-12-25 KST

`feature/coverage-preserving-probes` · 시작 e13f8a098ecad2b18bdb12a25ee405836cd1e053 · 실행 코드 d9a33d571602639414b8cbfc1ceb1792d640419f. [사용법](docs/COVERAGE.md) · [최초 작업 지시](CODEX_START.md). 아래 과거 이력의 NOT_RUN은 당시 상태다.

| 단계 | 확인한 동작 | 재현 및 근거 |
|---|---|---|
| W03·W04 | AC-01~05 자체 통과 | `python -m unittest tests.test_coverage_audit tests.test_coverage_design`. 3,360개 변환, 쌍 112, C4 539/537/538. 비트·요약·지문 동시 변조 거절, 중복과 순서 구분. 가설 누락 시 BASE 복귀, 7회 HOLD와 빈 행. CLI 0/1/2/3 확인. |
| W05 | AC-06~08 자체 통과 | `python -m unittest tests.test_coverage_replay`. 누락 시 7회 및 범위 감소, 미지 명세 미판정, 변경 재현 10회 UNSTABLE, 기대만 변경한 관측 거절. [합성 실행](docs/COVERAGE.md)은 8+2+2회 HOLD, 수정판 신규 8회 PASS. 첫 위반 재현, 나머지 2건 후보, 최소성 미확인. |
| W06 | AC-09~10 자체 통과 | `python -m unittest tests.test_feasible_pairs`. 9노드 한 해 UNKNOWN. 1노드 핀 미확정, 위반 핀 보류, 모순, signed 110/2/0과 256행 대조. |
| W07 | AC-11 자체 통과 | `python -m unittest tests.test_coverage_study`. G 거리 2와 R 거리 3의 전부 미탐, M은 각각 1/6·1/4. 4열 최솟값 6→5. 사전 등록 4fd9ebbe49610785b3e2ac7ebf480e6ebf0a49c2, 본시험 b10a2055b0e383e4abdd34e90beb61835b1ad03e. |
| W08 | 로컬 기능 경로 검증 수행 | 승인 범위의 사본과 합성 입력만 사용했다. 별도 근거와 미확정 항목은 비공개 인계본에서 확인한다. 독립 업무 라벨·현장 성능·공식 인수는 미확인이다. |
| 회귀 | AC-12 검증 이력 | [설계 §8](docs/QE_V2_FINAL.md#acceptance)의 기존 명령 전체. 원본 사본에서 433건, 본시험 코드에서 448건 통과. demo r4 HOLD 27/39 → r5 PASS 39/39. SQLite by-event 16/16. |

처음 회귀 중 파일 변경으로 기존 지문 검사가 3건 중단됐다. 시작 커밋과 각 실행 코드를 분리한 새 작업 트리에서 재실행했다. W05 테스트는 v1의 check. 접두사와 확인 한도에서 남는 1회를 바로잡았다. 확인 두 회를 확보하지 못하면 새 재현을 시작하지 않는다. 분류가 다른 불일치까지 축소하던 위험은 failure_kind 회귀로 차단했다. 별도 순서 복원과 BASE 복귀 검사를 보강했다. 독립 감사 NOT_RUN, 공식 인수 UNASSESSED, 출시 HOLD. 기존 정책과 중단된 이전 연구를 유지한다.

# 검증 상태 · 2026-12-25 KST

> **V2 인계 시점** · [실행 인계서](CODEX_START.md) 등록. QE-W03~W08 구현과 인수는 NOT_RUN이다. 이후 실측 기록을 이 항목 위에 추가한다.

## V2 설계 동결 · 2026-12-25 KST

[최종 설계도](docs/QE_V2_FINAL.md) · 설계 기준 9be319e28d8bd287688f875c33537afb62bafeae. 작성자 검산으로 3,360개 표 변환 확인. 기존 엔진 compileall, demo, 회귀 433/433 통과. QE-W03~08은 설계 항목이며 구현·실제품·독립 인수는 NOT_RUN이다.

## feature/constraint-witness · 2026-12-25 KST

QE-W01·W02 [구현 98bba28](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/98bba28e939c6328fd94f42ca41c1308d5e6c133). Linux Python 3.12.16·3.13.5 각 433/433 자체 검사 통과. 3.12에서 compileall, 기존 demo r4 HOLD 27/39 → r5 PASS 39/39, 메모리 SQLite by-event 16/16 재현. [합성 결과와 한계](docs/WITNESS.md). Python 3.11·Windows·실제품·독립 감사·외부 CI·배포 NOT_RUN. 공식률 UNASSESSED. 아래는 기존 분기의 이력이다.

## 2차 중지 · 재개 전 확인

실행 코드 5b0795a에서 회귀 423개와 SQLite 16건 통과. 31개 실험 집계 완료. [디스크 복원](docs/RECOVERY.md)의 결함 900개를 합계로 300개, 시점과 이력을 포함해 900개 검출했다. [두 축 조건](docs/DOMAIN.md)에서 480회 유효 복수 평균은 66.53%다. 336회 한 점 손실과 [표시 없는 변화](docs/CURRENT.md)의 오탐 문제가 남았다. 추가 경보 본 시험과 후속 탐색 정책은 미완료다. 자체 시험이며 독립 검수와 상용 승인은 없다.


## 2차 · 동시 기록 검산 추가

[현행 10e4bb0](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/10e4bb0da52865dc7ac7250ee7ddfa252e3b99bd)에서 전체 319개, SQLite 16건, 21개 실험 재검산을 확인했다. [동시 쓰기](docs/OVERLAP.md) 600회 중 정상 오탐 0, 세 변형 모두 검출했다. [희소 탐색](docs/CENSUS.md)은 480회에서 세 복수 조건 평균이 nearD보다 12.83%p 높았다. 660회에서 무작위 두 점은 combined보다 23.08%p 낮았다. QE15-013은 별도 가설로 등록했다. 기본 정책 7과 독립 검수·출시 판단은 유지한다.


## 2차 진행 중

현행 실행 코드 [2f8cda3](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/2f8cda39ebb0b845b57d7a420117a2e56b259c80). [공통 오답 48/48 대조](docs/REFERENCE.md), [별도 프로세스 판독으로 세 오류 각각 150/150 검출](docs/RECOVERY.md), [사전 반전과 뒤늦은 반전의 비교](docs/DRIFT.md)까지 추가했다. 시점 대조 이후 갑자기 바뀐 정답에서 평균 판정 내 오탐률 59.38%로 미달했다. 현재 자문 전용이다. QE15-012는 사전 등록 단계다.

## 1차 검증 기록


**10~20단계의 실행 가능한 구현 후보를 연결했다.** Windows 11, CPython 3.11.9와 3.13.17에서 마지막 실행 코드 [65ce9ae](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/65ce9ae4b3ae1cec900b519e8e19e3cbe5a79678)를 확인했다. [a96a25c](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/a96a25cc96286ec71f4def5ffe45cd5144eaf5b8)에서 점수 실험 번호를 분리했다. [68bc35d](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/68bc35dbea7a43351e3aca6da489d712ee7a57e7)의 합성 스레드 예제와 [67d0fc4](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/67d0fc40d7ccca631626c003cebcc54d9f73c48a)의 검산기가 후속 변경이다. [새 사본 검증](docs/VALIDATION.md) · [실험별 비교](EXPERIMENT_REGISTRY.md) · [다음 작업](NEXT_ACTIONS.md)

기본 정책은 **7단계**다. 8·9단계는 이전 API로 선택하며 신규 후보도 명시한 경우에만 사용한다. 독립 기술·디자인 검수 NOT_RUN, 모델 적합성 MODEL_UNVERIFIED, 공식 인수 UNASSESSED, 상용화 HOLD, 병합·배포·등록 NOT_AUTHORIZED. 이 결과는 개발자의 자체 검증이다.

## 단계별 현재 범위

|단계|구현과 확인한 기능|제약 또는 미달|
|---|---|---|
|10|순차 우도, Beta 사후확률, 정보량, 1단계 가치, 밴딧, 고정 횟수. 정책 간 관측 공유, 분산과 중단 대조|180회에서는 비교를 생략해 7과 동일했다. 340 이상에서 이득이 일관되지 않았다.|
|11|관측 창, 전략·비용별 피드백, 예산 회수, 호출 묶기와 취소|환경 전환 시험에서 후회가 줄어도 총비용이 커지는 조건이 있었다.|
|12|Python AST·심벌 표, 호출·전역 대입·입출력 관측, 전후 영향 그래프. [참조 24종](experiments/QE12-003/reference.csv)|동적 참조·실행 중 재할당·다른 언어는 미확정이다. 그래프로 회귀를 생략하지 않는다.|
|13|비율·보존·단조·대칭·주기·불변·역연산·조건부 관계, 정수 개입, 정상 예외를 사전에 고정한 입력 쌍 대조|학습과 검증의 공통 편향, 합법적 예외가 있는 경우 오판한다. 선언과 추정을 분리한다.|
|14|제어 시계, 취소·부분 실패·재시도·순서·중복, 초기 상태 복구. [두 스레드와 메모리 SQLite](experiments/QE14-003/summary.csv)에서 6개 순서 중 4개 덮어쓰기와 6개 공통 오류 재현|읽기와 쓰기 경계를 제어했다. 동시 쓰기 경쟁·외부 서비스 복구는 미검증이다.|
|15|회전·저불일치·투영·조합·우선순위·이웃·희귀사건 탐색과 제거 대조. 마스크 12축, 통합 자동 축 선택 2~8축|혼합 단일에서 우세했지만 일부 블록의 두 오류와 고차원 정확 조건에서 손실이 있다.|
|16|층별 개입과 반사실, 부분집합·순서·입력 쌍 축소, 여러 명세 위반 분리, 결정적 음성 대조의 선택적 재사용|개별 입력은 변경 12개 이내에서만 크기 순 전수 확인 가능하다. 예산·판정 부족이나 교란이 남으면 최소성 미확인이다.|
|17|독립 라벨 보정과 전용 정상 대조, 점수 반전·분포 이동·누락·보류·오탐·미탐 대조|독립 정상 대조가 있어도 실측 오탐률이 매회 5% 이하라는 보장은 없다. 점수는 자문용이다.|
|18|버전별 특성·관측·비용 요약, 대상 계보 제외, 무전이 대조와 감쇠·격리·폐기·복원|이력이 없거나 유사성이 약하면 이전하지 않는다. 재사용의 보편적 이득은 입증되지 않았다.|
|19|경계 변경 제안, 네 사본에서 고정 시험, 발견 응답·원명세 연결, 전후 영향 대조, 관측 입력 추가 재검사, 고정 관측 재사용과 반복 회귀 중단|신뢰된 호출자와 명세가 필요하다. OS 격리, 임의 코드의 안전성, 시험하지 않은 모든 동작의 정확성을 보증하지 않는다.|
|20|Python API와 CLI, 설치, SQLite 중단·복원·읽기 전용 검산, JSON·CSV·HTML, 로컬 SOVIA v1, 파일·표준 입출력 교환|실서비스에 연결하지 않았다. 외부 부작용의 중복 방지는 실행기 책임이다.|

## 연구 목표의 해석

- [최초 6축 대조](experiments/QE15-001/summary6.csv)에서 혼합 단일 모의 오류 480회는 7단계 85.800%, 15단계 100.000%였다. 예산 30% 감축을 평가하는 336회는 별도 설계다. 여러 오류와 정확 조건에서 같은 성능을 유지하지 못했다.
- [이웃 확인](experiments/QE15-009/summary6.csv)의 6축 정확 조건 480회는 7단계 36.700%, hull 47.033%, 모든 이웃 확인 62.267%다. 일부 블록의 반대 위치 두 오류에서는 이웃 확인이 7단계보다 9.917%p 낮았다. [조건부 상한](docs/RARE_LIMIT.md) 아래의 결과도 남긴다.
- [경고 보정](docs/RISK.md)에서는 보류를 뺀 정상 사례 중 오경고 비율을 따로 측정했다. QE17-007 신규 150쌍에서 목표 5% 설정 시 판정 내 평균 오탐률 4.350→3.955%, .05 초과 32→13회, 전체 양성 검출 46.193→44.177%였다. 라벨 반전에서는 실패했다. 개별 제품의 실제 전체 결함 수는 알 수 없으므로 모의 오류 지표로 대체하지 않는다.
- [조건부 명세](experiments/QE13-005/summary.csv)는 예외가 알려진 합성 입력 64개를 모두 관측했을 때 정상 경고 150→0, 단일 위반 150/150, 공통 편향 0/150이었다. 절대 명세는 공통 편향도 150/150 찾았다.
- [회수 정책](experiments/QE15-010/summary.csv)과 [추가 비용 제한](experiments/QE15-011/summary.csv)에서 480회 희소 복수 평균을 개선했으나 단일점 또는 무작위 위치 두 점에서 허용 하락을 초과했다. 임계값 재선택을 중지했다.
- [수정 대조](experiments/QE19-004/summary.csv)는 4축 16개 단일점 회귀를 모두 기각하고 올바른 수정의 비용을 102→90회로 낮췄다. 고정 시험 밖 회귀 13개의 평균 102→66회는 미완료 입력을 남기는 조기 중단을 포함한다.

기존 1~9단계 구현과 실험은 유지한다. [이전 구현 판본별 누적 상태](https://github.com/hibi89/IL-LABS-Quality-Engine/blob/75a685a63e9c1e6fe61974e98a9951e5ee410941/STATUS.md)는 해당 시점의 기록이다. 이전에 사용한 이슈 번호는 [최종설계](MASTER_PLAN.md)의 단계 번호와 다를 수 있다.

## 후속 실행

2026-12-25 KST. QE13-006 개발 착수. 근거가 있는 입력과 범위 밖 입력을 분리한다. 이전 통과 기록과 승인 상태를 유지한다.

[QE13-006](docs/REFERENCE.md)은 5e54328의 고정 문서와 대조한다. 277개 회귀시험과 원격 사본에서 64점 공통 오류 중 영향받은 48점을 검출했다. 실무 명세의 범위가 모호하면 미판정으로 유지한다. QE14-004의 디스크 상태 시험을 시작한다.

[QE14-004](docs/RECOVERY.md)는 디스크 SQLite 취소·부분 커밋·응답 상실·시점 복원을 비교해 오류 세 조건을 각각 150회 검출했다. 287개 회귀와 18개 연구를 확인했다. 실제 업무별 시험은 별도로 기록했다.
