# 다음 개발자를 위한 인계 · 2026-12-25 KST

대상은 `hibi89/IL-LABS-Quality-Engine`의 `feature/autonomous-quality-engine`이다. 10~20단계 구현과 후속 회귀를 완료한 **자체 검증 후보**다. 마지막 실행 코드 [75a685a63e9c1e6fe61974e98a9951e5ee410941](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/75a685a63e9c1e6fe61974e98a9951e5ee410941). 이 문서를 추가한 후속 커밋은 문서만 변경한다. 문서와 이전 누적 기록이 다르면 원격 HEAD의 코드와 원장을 확인한다.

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

첫 실행의 PAUSED(3), 완료된 원본의 HOLD(1), 현재 장부 검산의 VERIFIED(0)는 의도한 결과다. 사본만 VERIFIED_CANDIDATE가 된다. 완료 후 동일 재개를 해도 55회다. 새 판본에 과거 장부를 넣지 않는다. 실행 당시와 동일한 Python 세부 버전 및 엔진 소스 바이트, 명세·시드·판정기·대상 버전을 유지한다. 검산은 현재 결과와 일관성을 대조하며 업무 정확도나 이전 모든 중단 파일을 승인하지 않는다. 기존 증거는 덮어쓰지 않는다.

## 3. 코드 위치

- 고정 회귀는 `plan.py → evaluate.py → report.py`, 예산형 캠페인은 `__main__.py → campaign.plan → audit → journal → campaign_report.export` 순으로 확인한다. SOVIA 로컬 메시지는 `sovia.py`, 읽기 전용 검산은 `receipt.py`다.
- 정책은 `adaptive`, `transfer`, `selective`, `sequential`, `allocation`, `sampling`, `neighbors`에 나뉜다. 기본은 7단계다. 전수 자료와 사후 명세를 정책 선택에 넘기지 않는다.
- 가설과 원인은 `relations`, `intervention`, `equivalence`, `dependencies`, `module_values`, `causes`에서 대조한다. 시간 순서 시험은 `scenarios`, `timeline`을 함께 본다. 보정과 전이는 `calibration`, `risk`, `advisory`, `experience`에 있다.
- 수정 검증은 `repair.py`, `campaign._verify_candidate`, `recheck.py`다. 검토된 코드의 분리 사본만 실행한다. 수정 검증과 제품 원본 판정은 별개다.
- 다른 실행기의 표준 입출력은 `exchange.stream`, 파일 한 건은 `exchange.advance`다. 대화 중에는 배타적 작성자 잠금을 갖는다. 외부 프로그램의 실행 결과를 알 수 없으면 먼저 대상 측을 확인한다. 무조건 재호출하지 않는다.

## 4. 판정과 다음 우선순위

실행하는 모든 가설을 승격하지 않았다. 희소 복수 오류, 신호가 없는 공통 오류, 명세 부족과 음의 전이는 [재개 큐](NEXT_ACTIONS.md)에 남았다. 독립 검수와 고객 인수, 운영 배포 및 출시를 수행하지 않았다. 마지막으로 보관한 [이전 인계 누적 기록](https://github.com/hibi89/IL-LABS-Quality-Engine/blob/75a685a63e9c1e6fe61974e98a9951e5ee410941/HANDOFF.md)은 과거 수치와 초기 이슈 번호를 확인하는 자료다.
