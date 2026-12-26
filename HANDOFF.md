## 단독 QE V3 · 2026-12-26 KST · feature/coverage-preserving-probes

### 후속 경로 검사

[사용법](docs/ROUTES.md) · [비교와 재현](docs/ROUTES-RESULTS.md). 시험 코드 86b3c73fbf1802fd278af41e3ef232f08727110a. 선택기는 사건 순서와 개수 구간을 사용할 수 있다. 동일 경로에서 복수 차단 요인이 서로 가리는 경우 isolate로 단독 사례를 요구한다. 새 업무에서는 기준판 관찰 비용, 별도 정답, 단순 선택기와의 동률, 미검출을 포함해 비교한다. 기존 증거를 새 범위에서 재사용하지 않는다.

[현재 시험 결과](STATUS.md) · [설치 및 제품 연결](docs/V3.md) · [성능 비교](docs/V3-RESULTS.md) · [연동 경계](docs/SOVIA-QE.md)

시작점은 `9bd9550d38b3002c4b474ae954951433882e618e`다. 실제 검증한 코드 `b611a123a2c052a6a3e326fa8ca2028481c913e2`와 이후의 안내·시험 기록 커밋을 구분한다. V3-01~08은 [인수 기준](docs/V3-PLAN.md)에 따라 단독 범위에서 검증했다. QE-W03~08과 AC-01~12의 명령, 근거와 한계는 [기존 V2 기록](STATUS.md)에 남아 있다.

### 첫 실행과 확인

```powershell
python -m compileall -q quality_engine examples tests
python -m unittest discover -v
python -m examples.change_walkthrough --simulate-review --out runs/shop-01
python -m quality_engine v3 verify runs/shop-01/01-detection
python -m quality_engine v3 summary runs/shop-01/01-detection
```

새 경로를 사용한다. 마지막 명령은 재현된 합성 오류로 1을 반환한다. 그 앞 `verify`의 0은 증거 일치를 뜻한다. `runs/shop-01/history/index.html`에서 주문 사례가 회귀 → 수정 확인 → 재발로 이어진다. CLI의 2는 잘못된 입력·경로·증거, 3은 미완료·일시 정지·이력 단절을 나타낸다. 단독 설치는 `python install_local.py ../qe-local`로 준비한다.

### 중단·교체 시

[CI 요약](docs/V3.md#6-판정과-ci)은 실행 셸에 해당하는 UTF-8 예제를 사용한다. 로컬에서 대조하려면 새 임시 요약 파일에 이전 단계의 문구를 먼저 쓰고 통과·보류·미완료·잘못된 경로를 각각 확인한다. 종료 코드는 0·1·3·2 순서다. 마지막 조건에서는 앞서 쓴 문구만 남아야 한다. 기존 실행 기록과 엔진 지문은 바꾸지 않았다.

- 실행 폴더의 계획, SQLite 두 파일과 `final`을 함께 보존한다. 일시 정지한 시험은 원래 플래그에서 `--stop-after`를 제거하고 `--resume`을 추가한다. 알 수 없는 쓰기, 불완전한 저널, 바뀐 계획은 보류한다. 새 격리 환경에서 다시 실행한다.
- 같은 판본의 `--extend`는 반복 확인이 끝난 안정적 조회에서만 사용한다. 고정·검토·독립 사례는 다시 호출한다. 판본 이름을 재사용하면 놓칠 수 있다. 이전 실행과 새 판본을 비교할 때는 `replay`로 별도 관찰을 수집한다.
- 기존 증거의 `verify`에는 그때의 엔진이 필요하다. 재현에 원래 검토 목록이 필요한 실행은 같은 `--bank`로 연결한다. 규칙 변경은 별도 검토 범위다. 승인 목록의 사본이나 지문으로 외부 신원을 인증하지 않는다.
- 주문 시연의 검토는 합성 입력 전용이다. 실제 필수 등록에는 별도 검토가 필요하다. GitHub용 `summary`만 집계용으로 사용하고 제품 입력·관찰·정답·HTML·원본 실행 폴더와 개인별 자료는 로컬에 남긴다. 모델 연결, 실제 전송, 운영 실행과 배포 권한은 없다.

### 연구 기록과 다음 대조

1. [순서](docs/V3-STUDY.md)·[반복 비용](docs/V3-TRIAGE.md)·[부분 반품](docs/V3-REFUNDS.md)·[추가 조회](docs/V3-EXTEND.md)의 고정 조건과 [재현 명령](docs/V3-RESULTS.md#재현-방법)을 대조한다. 기존 연구는 `examples.confirmation_study`, V3 비용 비교는 `examples.change_confirmation_study`다. 입력 순서와 비용 정책을 섞어 개선폭을 과장하지 않는다.
2. 새 제품군에는 시드와 평가 기간을 분리하고 고정 표본, 최초 재현 비용, 간헐 신호 손실과 오탐을 함께 보고한다. 새 서비스에서는 성공 응답과 저장 상태의 일치를 각각 규칙으로 확인한다. 검증에 쓴 개발 자료를 독립 평가로 재사용하지 않는다.
3. SOVIA가 독립 수신기를 준비하면 `python -m examples.plan_profile --out runs/profile`의 합성 파일을 읽어 별도 결과를 만든 뒤 `python -m examples.plan_profile --responses <결과파일>`로 확인한다. 생성된 expected 파일은 자체 대조용이다. ML군은 실제 유효한 예측이 확보될 때까지 NOT_RUN이다. 다음 공동 검증은 Simulation Lab의 별도 정답과 필수·독립 표본 보존, 누락·역전·기간 변경에서의 동등성, 순편익 기준과 독립 검토를 포함한다.

## 독립 실행과 SOVIA 접점 · 2026-12-26 KST

[설계 및 재현 명령](docs/SOVIA-QE.md) · 기준 cdd51d6, 실행 코드 ec631c3. 기존 교환 형식과 연구 원장은 유지한다. 새 디렉터리에서 examples.build_history를 실행한다. 공유 후보는 *.plans.json에 한정한다. 다음 단계는 별도 제품에서 독립 기대값 확보, Simulation Lab과 JSON 호환 검증, 파일 간 중복 방지와 필수 목록 누락 대조다. 공동 실행 NOT_RUN, 효과 UNASSESSED.

## 자동 선택 인계 · 2026-12-25 KST · feature/coverage-preserving-probes

[자동 선택 실행](docs/AUTO.md) · [검증 결과](docs/AUTO-RESULTS.md). 시작 7c28536, 시험 동결 e04d91bae86fe497a6c14bd980d7abc060eae54e, 실행 엔진 21ccf5b9042544a91e0bc44336ef67f90fb4eec4, 시연 코드 6057e47c054c77b20c6cea57916d43cd548b050f. 캠페인과 exchange의 policy에 auto를 지정한다. 기존 기본 정책은 legacy7이다.

동결 후 기준점 확인이 대기열에만 있고 실행되지 않은 경우도 확인 수에 들어가던 문제를 수정했다. 세 호출과 네 호출의 경계를 tests.test_routing에서 재현한다. 보고서에는 실제 확인과 선택한 블록을 구분해 표시한다. 정책의 다음 입력 선택은 바뀌지 않았다. 소스 지문이 달라 과거 실행에 덧붙일 수 없으므로 새 폴더에서 시작한다. 공개 자료는 합성 집계로 한정한다. 비공개 제품 어댑터와 시험 원본은 별도 보관한다. 다음 비교에서는 드문 예외가 항상 고유 결함을 뜻하지 않는 환경과 복합 조건의 짧은 예산을 먼저 살핀다.

## 후속 시험 완료 · 2026-12-25 16:24 KST · feature/coverage-preserving-probes

[인수 근거](STATUS.md) · [전체 비교와 재현 명령](docs/QE-W07-followup.md). 9d29f9e의 141개 체크포인트를 검사하고 15141~15149를 추가해 150개 전부 확인했다. 미완료 반복은 없다. 묶음 지문은 46c75a9c8204fbfa48ec4d8131d537479300e944c8f97db97323d04a0b693fb0이다. 최초 실행과 재개 시점의 시스템 부하는 같지 않아 속도는 참고값이다. 엔진 검증 SHA와 단계별 명령은 STATUS에 있다. 다음 검증은 독립 업무 기준을 확보한 후 새 판본과 별도 입력에서 수행한다. 비공개 기록은 분리하고 기본 정책과 운영 환경은 유지한다.

## 후속 검증 경로 · 2026-12-25 KST

feature/coverage-preserving-probes에서 실험 코드 9d29f9ec9563119de259da2ea6876db312d56871, 실행 엔진 cfa5fc7f110f4f89222521b011ad7513ffb00b04, 합성 판정 대조 272c2dbd8afd506b11be29fbb7cbfda1fbbe1550. [사용법](docs/COVERAGE.md) · [반증 결과](docs/QE-W07-followup.md). 아래 이력은 선행 판본이다.

W07D1 최초 실행은 9d29f9e의 별도 고정 사본에서 `python -m examples.coverage_screen_study --out ../study2 --workers 3`으로 시작했다. 원본 작업 폴더가 있으면 같은 코드와 환경에서 활성 작업이 종료된 뒤에만 --resume을 붙인다. 새 재현은 별도 폴더를 쓴다. 개별 반복과 환경의 지문, 150개 전부가 검증되기 전 수치는 본평가에 넣지 않는다. 이후 엔진 변경분은 실행 기록·입력 보존과 제약 계획 복구이며 선택 정책은 바뀌지 않았다.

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

# 다음 개발자를 위한 인계 · 2026-12-25 KST

> **개발 브랜치 준비 완료** · [CODEX_START.md](CODEX_START.md)에서 시작한다. `feature/coverage-preserving-probes`를 그대로 사용하며 새로 분기하지 않는다.

## V2 최종 설계 · 2026-12-25 KST

[설계도와 구현 순서](docs/QE_V2_FINAL.md#build) · 기준 9be319e28d8bd287688f875c33537afb62bafeae. 구현 요청 시 QE-W03 검산기부터 시작한다. [인수 조건](docs/QE_V2_FINAL.md#acceptance)을 먼저 고정한다. 신규 명령은 아직 동작하지 않는다. 기존 연구 중지 상태와 기본 정책을 유지한다.

## 별도 실험 feature/constraint-witness · 2026-12-25 KST

분기 기준 df2e2ec191935e80de5779d5b0477867b98e7fc1, 검증한 코드 98bba28e939c6328fd94f42ca41c1308d5e6c133. [재현 명령](docs/WITNESS.md)과 [검사 결과](STATUS.md)를 확인한다. QE-W01/W02는 선택형이며 기존 중지 과제·기본 정책은 그대로다. 다음 검증은 고정된 독립 명세에서 사전 가설을 잠그고 실제 조건을 가린 채 동일 호출 예산과 쌍 보완 비용을 비교한다. 합성 사례까지 시험했다. 제품별 원본·어댑터·관측은 저장소 밖에 둔다.

## 2차 중지 · 2026-12-25 09:20 KST

사용자 요청으로 개발과 실행을 멈췄다. 예약·자동 재개 없음. 검증된 실행 코드는 [5b0795a](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/5b0795af00c51720cbb3f9670c1a84d79d7636e7)이며 회귀 423개 및 SQLite 16건이 통과했다. 그 직전 실험 31개를 재집계했다. [독립 수치 검산](docs/REFERENCE.md), [실제 디스크 복원](docs/RECOVERY.md), [동시 변경](docs/OVERLAP.md), [거절 조건 추정](docs/DOMAIN.md), [현재 판본](docs/CURRENT.md)을 참조한다.

QE17-013의 합성 본 시험은 도중에 멈췄다. 완료된 결과로 인용하지 않는다. QE15-017은 로컬 미커밋 초안으로 보존했다. quality_engine/capacity.py, admission.py, campaign.py, exchange.py 및 examples/capacity_study.py, domain_study.py, pair_domain.py를 대조한다. 예전 검증 수치는 초안에 적용할 수 없다. 다음 단계는 [재개 순서](NEXT_ACTIONS.md)를 참조한다. 독립 검수 미실시, 공식 인수 미판정, 상용화 보류. 아래는 이전 동결·검증 이력이다.


## 재개 2차 · 전수 블록과 겹치는 수정

현재 실행 코드 [10e4bb0](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/10e4bb0da52865dc7ac7250ee7ddfa252e3b99bd). 319개 자체 검사, SQLite 16건, 실험 21개 재계산. [QE15-012](docs/CENSUS.md)와 [QE14-005](docs/OVERLAP.md)의 대조와 손실을 확인한 후 [QE15-013](EXPERIMENT_REGISTRY.md)의 독립 시드로 단일 여부를 구별하는 방식을 구현한다. 수치가 있는 이전 회차의 기록을 보존한다.


## 재개 2차 · 시점 분리까지

진행 중 실행 코드 [2f8cda3](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/2f8cda39ebb0b845b57d7a420117a2e56b259c80)에서 [독립 검산](docs/REFERENCE.md), [실제 저장과 재열기](docs/RECOVERY.md), [시점 대조](docs/DRIFT.md)를 연결했다. 295개 자체 검사와 SQLite 16건, 19개 실험의 재집계를 확인했다. 다음은 QE15-012 전수 음성 이후의 복수 오류 탐색이다. 구현 전 [원장](EXPERIMENT_REGISTRY.md)에 시드·수용 기준을 고정했다. 기본 정책·출시 판단은 유지한다.

## 1차 종료 시점의 인계


대상은 `hibi89/IL-LABS-Quality-Engine`의 `feature/autonomous-quality-engine`이다. 10~20단계 구현과 후속 회귀를 완료한 **자체 검증 후보**다. 엔진 실행 코드 [65ce9ae4b3ae1cec900b519e8e19e3cbe5a79678](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/65ce9ae4b3ae1cec900b519e8e19e3cbe5a79678). 검산기와 자료의 새 실험 번호는 [a96a25c](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/a96a25cc96286ec71f4def5ffe45cd5144eaf5b8)에 반영했다. 후속 [68bc35d](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/68bc35dbea7a43351e3aca6da489d712ee7a57e7)에서 두 스레드의 SQLite 순서 예제와 회귀검사 6개를, [67d0fc4](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/67d0fc40d7ccca631626c003cebcc54d9f73c48a)에서 측정 자료와 검산기를 추가했다. 엔진 파일은 그대로다. 이 문서를 포함하는 후속 커밋은 문서만 변경한다. 문서와 이전 누적 기록이 다르면 원격 HEAD의 코드와 원장을 확인한다.

## 1. 현재 판본 확인

    git branch --show-current
    git status --short
    git rev-parse HEAD
    git ls-remote origin refs/heads/feature/autonomous-quality-engine

같은 브랜치를 다시 생성하거나 되돌리지 않는다. 로컬 변경이 있으면 보존한다. [시작 지침](START_HERE.md), [개발 규칙](AGENTS.md), [상태](STATUS.md), [계약](docs/CONTRACT.md), [최종설계](MASTER_PLAN.md), [아키텍처](ARCHITECTURE.md), [평가 기준](BENCHMARK.md), [원장](EXPERIMENT_REGISTRY.md), [다음 작업](NEXT_ACTIONS.md) 순서로 대조한다. 소유자 전용 평가는 시작 지침이 가리키는 별도 위치에서 확인한다.

## 2. 실행과 검산

[예제 설치 및 어댑터 연결](docs/CAMPAIGN.md) · [확인한 환경과 예산](docs/VALIDATION.md) · [실험별 SHA](RESEARCH_LOG.md)

    python -m compileall -q quality_engine examples tests
    python -m unittest discover -v
    python -B -m quality_engine demo
    python -B -m examples.check_studies
    python -B -m quality_engine campaign --request examples/sovia.json --out runs/restart --stop-after 31
    python -B -m quality_engine verify-run runs/restart
    python -B -m quality_engine campaign --out runs/restart --resume
    python -B -m quality_engine verify-run runs/restart

첫 실행의 PAUSED(3), 완료된 원본의 HOLD(1), 현재 장부 검산의 VERIFIED(0)는 의도한 결과다. 사본만 VERIFIED_CANDIDATE가 된다. 완료 후 동일 재개를 해도 55회다. 새 판본에 과거 장부를 넣지 않는다. Windows CRLF 사본 engine_id는 `728e5dea2bb71f93e733a4966fd54f58716b65b1cc129bff9e449a7e1ad4c37b`다. 실행 당시와 동일한 Python 세부 버전 및 엔진 소스 바이트, 명세·시드·판정기·대상 버전을 유지한다. 검산은 현재 결과와 일관성을 대조하며 업무 정확도나 이전 모든 중단 파일을 승인하지 않는다. 기존 증거는 덮어쓰지 않는다.

다음 명령은 고정 시험을 새로 치른 뒤 같은 건을 재사용하는 선택 기능을 비교한다. 먼저 고정 점검을 하는 기존 예제와 나란히 본다. 보강 대조를 요청하지 않은 원본 예제의 비용과 구별한다.

    python -B -m quality_engine campaign --request examples/quota-recheck.json --out runs/full-correct
    python -B -m quality_engine campaign --request examples/quota-overlap.json --out runs/linked-correct
    python -B -m quality_engine campaign --request examples/quota-stop.json --out runs/stopped --stop-after 73
    python -B -m quality_engine campaign --out runs/stopped --resume
    python -B -m quality_engine verify-run runs/stopped

앞의 두 수정 사본은 각각 102·90회에 16개 관측의 보강 판정을 모두 통과한다. 마지막 사본은 74회에 같은 회귀를 두 번 관측해 5개 입력의 대조를 마치지 못하고 보류한다. 세 원본 모두 HOLD다. 별도 사본에 수정 사항을 적용하는 것은 신뢰된 실행기에서만 허용한다. [단계별 검증 기록](docs/VALIDATION.md)의 16개 보관 실험과 [실험 원장](EXPERIMENT_REGISTRY.md)을 대조한다.

메모리 SQLite 예제는 새 출력 경로에서 아래처럼 실행한다. 세 방식마다 계획을 새로 세우고 중단과 재개를 거쳐 별도의 장부를 만든다. 150회 짝 비교는 장부와 따로 측정한다.

    python -B -m examples.ordered_writes runs/writes
    python -B -m quality_engine verify-run runs/writes/stale

정상 상대 증가(atomic)는 29회, 덮어쓰기(stale)와 잘못된 증가량(double)은 재현 포함 각각 33회다. 초기량 17에 2와 5를 더한다. 두 작업이 함께 읽은 뒤 덮어쓰면 마지막 순서에 따라 19 또는 22가 나왔다. 공통 오류는 항상 31이어서 [미리 정한 합계 24와 비교](experiments/QE14-003/summary.csv)해야 드러났다. [제어한 경계와 미검증 범위](docs/CAMPAIGN.md)를 먼저 확인한다.

## 3. 코드 위치

- 고정 회귀는 `plan.py → evaluate.py → report.py`, 예산형 캠페인은 `__main__.py → campaign.plan → audit → journal → campaign_report.export` 순으로 확인한다. SOVIA 로컬 메시지는 `sovia.py`, 읽기 전용 검산은 `receipt.py`다.
- 정책은 `adaptive`, `transfer`, `selective`, `sequential`, `allocation`, `sampling`, `neighbors`에 나뉜다. 기본은 7단계다. 전수 자료와 사후 명세를 정책 선택에 넘기지 않는다.
- 가설과 원인은 `relations`, `intervention`, `equivalence`, `dependencies`, `module_values`, `causes`에서 대조한다. 시간 순서 시험은 `scenarios`, `timeline`과 [SQLite 순서 예제](examples/ordered_writes.py)를 함께 본다. 보정과 전이는 `calibration`, `risk`, `advisory`, `experience`에 있다.
- 조건부 동등성의 비교 제외와 축소 범위는 `equivalence.Equivalence.exceptions`에서 확인한다. `advisory.from_history`에서 판정한 정상 사례의 오탐률을 제한할 때는 `decided_percent`를 시험 전에 지정한다. 기본 보정 방식과 별도다.
- 수정 검증은 `repair.py`, `campaign._verify_candidate`, `recheck.py`다. 검토된 코드의 분리 사본만 실행한다. 수정 검증과 제품 원본 판정은 별개다.
- 다른 실행기의 표준 입출력은 `exchange.stream`, 파일 한 건은 `exchange.advance`다. 대화 중에는 배타적 작성자 잠금을 갖는다. 외부 프로그램의 실행 결과를 알 수 없으면 먼저 대상 측을 확인한다. 무조건 재호출하지 않는다.

## 4. 판정과 다음 우선순위

희소 복수와 단일 오류를 함께 개선하려던 두 후속 대조는 사전 기준에 미달했다. 희소 복수 오류, 신호가 없는 공통 오류, 명세 부족과 음의 전이는 [재개 큐](NEXT_ACTIONS.md)에 남았다. 독립 검수와 고객 인수, 운영 배포 및 출시를 수행하지 않았다. [이전 인계 누적 기록](https://github.com/hibi89/IL-LABS-Quality-Engine/blob/75a685a63e9c1e6fe61974e98a9951e5ee410941/HANDOFF.md)은 과거 수치와 초기 이슈 번호를 확인하는 자료다.

## 후속 실행 시작

4db1a793ca9f76144a641e4754fecea867d90456에서 재개했다. 새 업무 규칙은 제품 구현을 열기 전에 별도 저장소에 고정했다. QE13-006 이후 결과가 확인될 때까지 위의 과거 검증 범위를 유지한다.

QE13-006 코드 5e5432804ccf1d3ac6a15d6c314651918b96af6b. Windows 원격 사본 지문 e0254c1a3144d9ce722f0f9de81c7e2b94a1a38bef5e406cb3fc77058fdb0021. [고정 명세 대조와 재현](docs/REFERENCE.md). 277개 회귀와 SQLite 16건 통과. 후속 실행은 QE14-004다.

QE14-004의 통합 복구 검증은 f788f9b9aefe8bf46b6a6e22991fa9befcd8f5cb, 원격 CRLF 엔진 지문 1d2979412227b53b6d7a51c7727ae6ce4d040598c7a49df6079a9da473df0a24이다. 287개 회귀와 SQLite 16건, [복구 예제](docs/RECOVERY.md), 18개 연구 재집계 통과. 이후 QE17-008은 점수와 정답의 시점 변화를 분리한다.
