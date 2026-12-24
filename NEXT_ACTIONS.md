# 재개할 작업 · 2026-12-25 KST

검증한 엔진은 [65ce9ae](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/65ce9ae4b3ae1cec900b519e8e19e3cbe5a79678), SQLite 순서 예제는 [68bc35d](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/68bc35dbea7a43351e3aca6da489d712ee7a57e7), 16개 실험의 검산기는 [67d0fc4](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/67d0fc40d7ccca631626c003cebcc54d9f73c48a)다. 공개 HEAD는 인계 문서와 구분해 확인한다. [실험 원장](EXPERIMENT_REGISTRY.md)과 [검증 기록](docs/VALIDATION.md)을 함께 본다. 외부 서비스나 추가 권한이 필요한 작업은 분리한다.

## 이번 실행에서 확인한 사항

- QE13-005에서 사전 예외와 공통 편향을 대조했다. 64개 입력을 모두 봐도 공통 편향은 쌍 비교만으로 검출할 수 없었다.
- QE14-003은 별도 스레드와 메모리 SQLite로 6개 순서를 통제했다. 덮어쓰기는 4개 순서에서 발생했고 모든 순서에서 같은 오답은 별도 합계로 검출했다.
- QE15-010·011의 거리별 대조와 제한적 재배정은 미달이다. 같은 분포에서 가중치와 상한을 조정하는 실험은 보류한다.
- QE17-007에서 판정 내 오탐률의 감소와 양성 경고 손실을 함께 확인했다. 4% 목표는 손실 기준을 넘었다. 5% 목표도 매 실행에서 충족되지 않았다.
- QE19-004는 원본과 사본의 고정 시험을 그대로 수행한 뒤 중복 출력을 다시 판정했다. 합성 16점에서 102→90회로 줄였다. 조기 보류는 미완료 범위를 남긴다.

## 재개 우선순위

1. **독립된 판단 근거**. 오류가 양쪽 출력에 공통으로 나타날 때 동일 입력을 반복하는 방식으로는 구분할 수 없다. 새 업무에서 승인된 별도 명세, 단위·총량 보존 또는 독립적인 수기 기준 예시가 있는지 먼저 확인한다. 사전에 비교할 사례를 고정하고 불충분한 부분은 UNASSESSED로 둔다. 기존 최종 평가군을 신규 평가군으로 재사용하지 않는다.
2. **시계와 실제 상태 변화**. 두 스레드의 초기 읽기와 순차 쓰기는 [고정 시험](examples/ordered_writes.py)으로 확인했다. 다른 업무의 독립 로컬 상태가 명시적으로 지원될 때만 해당 업무의 명세를 먼저 고정하고, 중간 쓰기 뒤 취소·복원·재시도를 검증한다. 기존 메모리 예제로 실제 서비스의 충돌 복구를 판단하지 않는다. 결과가 불명확한 호출의 자동 반복과 운영 DB 사용은 금지한다.
3. **명세와 점수의 불일치**. 정상 대조군의 조건이 바뀌거나 정답 의미가 반전되면 기존 점수 제한도 실패한다. 별도 시점의 독립 라벨을 확보하면 판정 내 FPR, 보류를 포함한 양성 검출, 누락을 같은 분모로 다시 비교한다. 새 라벨이 없으면 기존 경고를 승격하지 않는다.
4. **독립 기술·디자인 검수**. 자체 회귀검사와 구분한다. 근거가 확보되기 전에는 인수와 출시 판단을 변경하지 않는다.

## 첫 재현

검증한 실행 코드와 같은 사본에서 새 출력 경로를 사용한다.

    python -B -m examples.check_studies
    python -B -m quality_engine campaign --request examples/quota-regression.json --out runs/next --stop-after 59
    python -B -m quality_engine verify-run runs/next
    python -B -m quality_engine campaign --out runs/next --resume
    python -B -m quality_engine verify-run runs/next

59회 정지와 102회 보류가 정상이다. 고정된 세 사례는 통과하나 수정 후 정상 입력 하나가 실패한다. 대조용 quota-recheck.json에서는 관측 재검사도 통과한다. 원본 상태는 두 경우 모두 HOLD다. [이전 진행 큐](https://github.com/hibi89/IL-LABS-Quality-Engine/blob/75a685a63e9c1e6fe61974e98a9951e5ee410941/NEXT_ACTIONS.md)는 완료 이력으로만 읽는다.

## 후속 실행 착수

기존 결과를 보존하고 QE13-006의 별도 명세부터 확인한다. 이후 실제 격리 상태 복구, 시점이 다른 라벨로 검증한 오탐률, 희소한 복수 오류를 순서대로 다룬다. 기존 최종 제품과 앞서 미달한 가중치 조정 실험은 새 평가로 세지 않는다.

QE13-006의 검산과 미판정 보존을 확인했다. 5e54328 기준으로 QE14-004의 프로세스 중단과 실제 복구 경로를 시작한다.
