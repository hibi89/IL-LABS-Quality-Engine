# 재개할 작업 · 2026-12-25 KST

마지막으로 검증한 실행 코드는 [75a685a](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/75a685a63e9c1e6fe61974e98a9951e5ee410941)이다. 문서 전용 후속 커밋은 브랜치 HEAD로 대조한다. [인계](HANDOFF.md)와 [근거](docs/VALIDATION.md)에서 확인한 범위를 먼저 읽는다. 최초 10단계 구현부터 다시 시작하지 않는다.

## 우선순위

1. **미확인 업무 규칙의 사후 대조**. 같은 관측에 대해 명시한 동등성, 추정 관계, 규칙 없음의 입력 순서를 고정한다. 단일 정상 예외와 공통 편향을 분리한다. 레이블이 없는 관측이 통과로 바뀌거나, 추정으로 알려진 기능 판정을 덮어쓰면 중단한다. 다음에는 새 표본에서 확인할 수 있는 반례를 구체화한다. 검토된 고정 제품을 새 평가군으로 재분류하지 않는다.
2. **희소한 복수 오류와 정확 조건의 충돌**. [QE15-009](experiments/QE15-009/summary6.csv)에서 sparsePair 손실을 확인한다. 새 가설은 uniform exact, sparseExact, sparsePair, same, mixed 전체로 사전 등록한다. 7·hull15·neighbor15와 고정 예산을 처음부터 다시 전달한다. 알려진 실패 위치나 전수 자료를 계획기에 주지 않는다. 가정상 불가능한 660회 목표는 [상한](docs/RARE_LIMIT.md)을 함께 보고한다.
3. **수정 비용**. 재검사한 점을 줄이는 제안은 QE19-003의 16개 단일 회귀와 정상 수정을 동일하게 구별해야 한다. 기존 트리거·불변·회귀를 제거하지 않는다. 원본 불변과 장부 복원을 각각 검증한다. 정적 영향 추정만으로 시험을 누락하지 않는다.
4. **독립 검수**. 현재 수행한 것은 개발자 자체 검증이다. 기술과 디자인 검수의 별도 근거가 생기기 전에는 인수·게시·배포 상태를 바꾸지 않는다.

## 첫 재현

검증한 실행 코드와 같은 사본에서 새 출력 경로를 사용한다.

    python -B -m examples.check_studies
    python -B -m quality_engine campaign --request examples/quota-regression.json --out runs/next --stop-after 59
    python -B -m quality_engine verify-run runs/next
    python -B -m quality_engine campaign --out runs/next --resume
    python -B -m quality_engine verify-run runs/next

59회 정지와 102회 보류가 정상이다. 고정된 세 사례는 통과하나 수정 후 정상 입력 하나가 실패한다. 대조용 quota-recheck.json에서는 관측 재검사도 통과한다. 원본 상태는 두 경우 모두 HOLD다. [이전 진행 큐](https://github.com/hibi89/IL-LABS-Quality-Engine/blob/75a685a63e9c1e6fe61974e98a9951e5ee410941/NEXT_ACTIONS.md)는 완료 이력으로만 읽는다.
