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

## 명시적 단위와 독립 반올림 규칙

    python -B -m examples.quantity_fixture runs/meter
    python -B -m quality_engine quantities runs/meter/quantities.json --out runs/pinned
    python -B -m quality_engine reference runs/pinned/spec.json runs/meter/observations.json --document meter runs/meter/rules.txt --out runs/readings

[입력 예제](../examples/quantity_fixture.py)는 0.8444를 백분율로 변환해 84.4로 승인한다. 0.84449의 직접 승인값은 84.4지만 소수 두 자리로 표시한 84.45를 한 자리로 재반올림하면 84.5다. 두 번째 입력에서는 보류를 요구한다. 세 번째는 직접 계산과 저장값의 차이가 정확히 허용치인 비율이다. 네 번째는 저장값 누락이다. 정상 실행의 결과는 PASS 2, HOLD 1, UNASSESSED 1이며 종료 코드는 1이다.

- [수치 입력](../quality_engine/quantities.py) schema 1은 id·sources·cases를 받는다. 각 사례는 index·rule·sources·input으로만 구성한다. input의 operation은 read 또는 ratio다. unit은 같은 단위의 same과 100을 곱하는 to_percent 가운데 고른다. approval은 0~18 정수다. display가 0~18 정수이면 표시 후 다시 승인 자릿수로 반올림한다. raw는 표시 반올림이 없음을 명시하고 null은 표시 조건을 모르는 경우다. 정확한 절반에서 절댓값을 올리는 규칙에만 적용한다.
- stored는 단위를 바꾸기 전 저장값이다. ratio에만 numerator·denominator·tolerance를 더한다. 허용 오차는 **변환한 최종 단위**로 쓰며 음수가 될 수 없다. 비율의 승인 계산은 분자/분모에서 시작한다. 저장값 편차가 허용치를 넘거나 분모가 0이면 보류한다. 계산 근거가 없으면 미판정이다. 값은 최대 64자의 평범한 십진 문자열이거나 결측 null이다. 허용 오차는 필수다. 지수·분수 표현과 수식, 부동소수 입력, 백분율 기호, 자동 단위 추정은 지원하지 않는다.
- 변환기는 관측이나 문서 원문을 읽지 않는다. 예상 집합 spec.json과 입력·명세 지문과 계산 근거가 있는 scope.json을 만들고 PENDING_EVIDENCE로 끝낸다. 별도 자료와 실제 응답을 준비한 뒤 reference에서 확인한다. 이 예제처럼 미리 정한 정답을 관측으로 재사용하면 제품 검증이 되지 않는다.
- Reference schema 2는 기존 사례 종류에 hold를 추가한다. 이때 expect에 보류를 뜻하는 실제 응답을 명시한다. 수치 변환기의 보류 응답은 `{"state":"HOLD"}`, 정상 응답은 `{"state":"VALUE","value":"84.4"}` 형식이다. 기대한 보류가 일치하면 HOLD(expected_hold), 보류를 놓치면 FAIL(missed_hold)이다. 정상값과 보류가 충돌하면 일치하는 응답이라도 HOLD(conflict)다. 기존 schema 1은 hold를 허용하지 않는다. 누락·변경·근거 충돌은 원래의 우선순위를 유지한다.

## QE13-008 · 같은 수치 오류가 두 응답에 있을 때

[생성기와 정수 검산](../examples/quantity_study.py) · [1,500행](../experiments/QE13-008/pairs.csv.gz) · [집계 10행](../experiments/QE13-008/summary.csv). 새 폴더를 지정해 `python -B -m examples.quantity_study runs/meter-study`로 실행한다.

합성 계기에서 시드 15700~15849별로 394개의 위치를 만들었다. 양수와 음수, 0~6자리, 원단위와 백분율 반영, 표시 반올림 동률과 그 양쪽, 저장된 비율의 최종 허용 오차 10⁻⁸의 안·같음·밖을 고르게 포함했다. 각 393개 위치에서 정답이 정해져 있고 1개는 저장값이 없다. 정수 검산은 마지막 두 자리와 저장 오차의 정수 단위만 사용한다. 엔진은 문자열에서 유리수로 변환하고 분자·분모로 직접 비교한다. 모든 기대 상태와 승인값이 일치했다.

|각 집단의 58,950개 확정 사례|정상에서 잘못 경고|정상 보류를 올바르게 유지|공통 오류 검출|공통 오류 미탐|
|---|---:|---:|---:|---:|
|출력끼리 일치 검사|0|0|0|58,950|
|원본 숫자만 비교|16,800|150|42,150|16,800|
|독립 명세·표시 재반올림|0|16,950|58,950|0|

원본 숫자만 비교하면 영 분모는 구별하지만 표시 재반올림과 계산값·저장값의 충돌은 놓친다. 정상에서 경고한 비율은 판정된 58,800건 중 28.571%, 보류를 포함한 전체 확정 사례로는 28.499%다. 독립 대조의 공통 오류 검출 증가는 +28.499±0.000%p다. 각 시드의 수치가 달라도 조건별 비중을 고정했으므로 차이의 표준오차가 0이다. 실사용 오차의 분포를 추정할 수 없다.

문서를 누락하면 전체 미판정, 다른 문서를 대면 전체 보류다. 이때 오탐률과 판정 내 검출률은 미산정이다. 올바른 문서가 있어도 미확정 150개 위치를 통과시키지 않았다. 정상 집단의 독립 대조 준비는 중앙값 116.902ms, 394개 위치의 확인은 9.296ms였다. 숫자만 비교하면 13.336ms와 0.176ms다. 공통 오류 때 독립 대조의 확인 중앙값은 11.057ms였다. 150회 중 최대 프로세스 메모리는 31.14MiB다. 각 위치에서 두 관측을 고정했다. 쌍 비교는 양쪽을 사용하고 수치 검산은 첫 번째에만 적용했다. 계산 및 판정 시간은 실제 문서를 준비하거나 계기를 측정하는 비용을 포함하지 않는다.
