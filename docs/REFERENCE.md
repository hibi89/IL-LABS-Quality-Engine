# 별도 문서로 같은 오답 찾기

두 계산이 모두 반환 좌석을 빼먹으면 서로 비교해서는 오류가 드러나지 않습니다. 평가자는 구현과 별도로 정한 잔여 좌석 수를 고정하고 각 응답을 확인할 수 있습니다. 아래 예제는 11석 중 단체 4명, 예약 5명, 취소 2명이면 4석이 남는다는 수기 사례와 그 규칙에서 파생한 입력을 사용합니다.

## 실행

깨끗한 경로를 사용합니다. 표준 라이브러리로 실행하며 외부 프로그램을 로드하지 않습니다.

    python -B -m examples.reference_study runs/seats
    python -B -m quality_engine reference runs/seats/rules.json runs/seats/observed.json --document seats runs/seats/seats.txt --out runs/review
    python -B -m quality_engine verify-run runs/seats/shared

두 번째 명령은 16건 일치, 48건 실패로 HOLD와 종료 코드 1을 돌려줍니다. 결과는 runs/review/reference.json에 있습니다. 첫 명령은 원본과 실험용 오류 각각 한 캠페인을 9회에서 멈췄다가 재개하고, 별도 비교를 150회 반복합니다. runs/seats/shared/final/report.html에서 확인할 수 있습니다.

## 평가자가 준비하는 자료

- 문서별로 바이트 SHA-256을 고정합니다. 줄바꿈도 구별합니다. 실제 문서의 위치는 명령줄에서만 지정합니다. 여러 문서는 --document 옵션을 반복합니다. 문서마다 16MB 이하, CLI 전체 32MB 이하입니다.
- 명세 JSON의 schema는 정수 1입니다. id는 명세 이름, sources는 문서 이름을 소문자 SHA-256 문자열에 연결한 객체입니다. cases는 1~8192개입니다. 각 항목에 index(0~8191), input, rule, sources(문서 이름 목록), kind와 expect를 넣습니다. kind가 example이면 별도 기준점, derived면 규칙에서 계산한 기댓값입니다. unresolved인 경우 expect를 생략합니다. 같은 index와 입력을 공유하는 주장은 전체 응답이 같아야 합니다. 여러 필드의 일부만 확인할 때에는 양쪽에서 동일한 투영을 명시적으로 적용하세요.
- 관측 JSON에는 schema 1, reference_id, revision, rows를 넣습니다. reference_id는 quality_engine.contracts.digest로 명세 전체를 계산한 값입니다. 관측마다 index, input 및 value 또는 error 하나만 둡니다. JSON null도 관측값입니다. 입력과 응답은 숫자 종류와 불리언을 구분합니다. 중복 관측과 다른 명세의 관측은 입력 오류입니다. 자료 구조는 생성한 rules.json, observed.json에서 확인할 수 있습니다.
- 원문 불일치와 답안 간 충돌은 HOLD입니다. 근거 미제공, 범위 밖, 미확정은 UNASSESSED입니다. 누락과 unavailable은 NOT_RUN, rejected는 REJECTED, timeout과 crash는 HOLD입니다. 모든 사례가 PASS일 때에만 OBSERVED_PASS(0)입니다. 그 밖의 정상적인 보고는 HOLD(1), 입력이나 실행 오류는 2입니다. 전체 자료의 독립성과 승인 여부는 해시로 입증할 수 없습니다.

## 신뢰된 Python 호출자

    from quality_engine.reference import Reference
    from quality_engine.campaign import Adapter
    from quality_engine.contracts import read
    from pathlib import Path

    table = Reference(read("runs/seats/rules.json"),
                      {"seats": Path("runs/seats/seats.txt").read_bytes()})
    print(table.describe())
    row = read("runs/seats/observed.json")["rows"][0]
    print(table(row["index"], row["input"], row["value"]).record())

캠페인에는 Adapter의 oracle 인자로 table을 그대로 전달합니다. [실행 예제](../examples/reference_study.py)의 example 함수를 참조하세요. 캠페인은 탐색 뒤 평가하며 검산기와 원문 상태의 지문을 계획에 추가합니다. 원문과 기대표는 계획에 넣지 않습니다. 대상에는 사례 인덱스와 입력만 전달합니다. 동일 엔진의 재개도 명세를 바꾸면 거절합니다. 사용자 정의 래퍼로 감싸면 이 전용 바인딩이 적용되지 않습니다. Decision은 불리언으로 사용하지 말고 verdict를 확인하세요.

파일 대조는 고정 명세 전체를 보고합니다. 캠페인은 실행한 부분만 평가합니다. 후보 신호가 있으면 캠페인의 최종 관측 분류는 CANDIDATE가 될 수 있습니다. 개별 reference.verdict에 근거 상태를 보존합니다. 기본 응답 형태와 파일 교환 계약은 유지합니다. 엔진 소스 바이트가 바뀌면 기존 장부를 새 버전으로 재개하지 마세요. 증거·원문·어댑터는 자체 저장 경계 안에 둡니다.
