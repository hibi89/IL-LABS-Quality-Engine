# 다음 개발자를 위한 인계 · 2026-12-25 KST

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


## 2026-12-25 KST · feature/visual-audit

기준 df2e2ec191935e80de5779d5b0477867b98e7fc1. [독립 영상 평가 CLI](docs/VIDEO_AUDIT.md)를 추가했다. 새 국소 시험 5건 및 입력 순서 교환 검증 통과. 최신 전체 회귀·독립 검수·배포 NOT_RUN. 기존 중지된 연구 작업은 재개하지 않았다. 다음 검증은 별도 평정자와 미관측 영상의 선호 일치도다.


## 2026-12-25 KST · feature/scene-intent

기준 5d3e926fe1f52c4316cbdd44f1e74000d9377200. [장르 및 장면 추정 CLI](docs/SCENE_INTENT.md) 추가. 영상 국소 시험 10건 및 실제 두 입력의 순서 교환 비교 통과. 기존 시각 평가 v1 유지. 전체 회귀·독립 검수·배포 NOT_RUN. 다음은 비광고와 워터마크 포함 미관측 표본의 오분류 검증이다. 기존 중지 과제는 미재개.


## 2026-12-25 KST · feature/audience-panel

기준 92ed08b7add60ea35acab6260504b703ad669522. [한국어 카피 단서·응답 갱신](docs/AUDIENCE.md) 추가. 영상 국소 시험 14건 통과. 실제 사람의 평정 자료는 미확보. 선호 예측 일반화·전체 회귀·독립 검수·배포 NOT_RUN. 기존 중지 작업은 미재개.
