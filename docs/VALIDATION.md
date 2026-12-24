# 실행 검증 기록 · 2026-12-25 KST

검증한 실행 코드는 [75a685a63e9c1e6fe61974e98a9951e5ee410941](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/75a685a63e9c1e6fe61974e98a9951e5ee410941)이다. 공개 엔진과 합성 예제를 새로 복제한 Windows 11 Pro 사본에서 시험했다. 내부 어댑터와 개별 제품의 수치는 공개 범위에서 제외한다.

## 환경과 재현

- CPython 3.11.9, 3.13.17 각각 별도의 빈 가상 환경에서 패키지 설치 없이 실행했다. `python -m compileall -q quality_engine examples tests`, `python -m unittest discover -v`에서 각각 231건이 통과했다. 끝난 후 추적 파일에 변경이 없었다.
- `python -m quality_engine demo`의 r4는 39건 중 12건 실패, 6건 재발로 HOLD, r5는 39건 통과다. 아래 세 명령에서 16/16 일치했다. 생성 파일에는 합성 자료만 썼다.
- Git의 줄 끝 변환을 포함한 Windows 사본의 engine_id는 `bada3ac8a7526be7631b0d22bea23f8472d8196ce31868155da572671d22c9ca`다. 이 값은 코드 바이트를 확인하는 값이다. Git의 커밋 ID와 다르다. 동일 커밋에서도 LF와 CRLF가 다르면 별도 계획으로 측정한다.

```powershell
python -B -m quality_engine plan examples/receipts.json --out runs/sqlite
python -B -m examples.sqlite_pilot runs/sqlite/jobs.json runs/sqlite/observations.json
python -B -m quality_engine check examples/receipts.json runs/sqlite/observations.json --revision by-event --out runs/sqlite/review
```

## 설치부터 복구까지

`python -I install_local.py ../clean-copy`로 새 폴더에 설치한다. 생성한 manifest.json의 90개 상대경로와 파일별 SHA-256을 실제 바이트와 대조했다. 설치본의 루트에서 아래처럼 명세와 출력 이름을 바꾸어 시험한다. 표의 실행에는 `--request examples/이름.json`을 쓴다. 각 중단 결과와 완료 결과를 검산하고, 다시 재개해 호출 수와 최종 지문이 바뀌지 않는지 확인했다.

    python -B -m quality_engine campaign --request examples/sovia.json --out runs/sample --stop-after 31
    python -B -m quality_engine verify-run runs/sample
    python -B -m quality_engine campaign --out runs/sample --resume
    python -B -m quality_engine verify-run runs/sample

|예제|요청한 중단 / 실제|완료 호출|원본|확인한 내용|
|---|---:|---:|---|---|
|sovia|31 / 31|55|HOLD|원래 정원 경계 실패, 사본 검증 성공|
|integer|11 / 11|25|HOLD|예외 없는 정수 규칙 반례 후보|
|rules|27 / 27|30|HOLD|두 위반을 따로 축소|
|timeline|6 / 5|78|HOLD|완전한 순서 앞에서 정지, 오래된 상태 쓰기|
|fixed|6 / 5|46|OBSERVED_PASS|수정된 시간 순서 모형의 관측 범위|
|review|32 / 32|69|HOLD|보정 점수와 명세 구분|
|pair / declared|66 / 66|각 75|HOLD|입력 쌍 중간에서 재개, 추정과 선언 구별|
|reuse|66 / 66|71|HOLD|같은 실행의 정상 대조 관측만 재사용|
|quota-recheck / quota-regression|59 / 59|각 102|HOLD|관측 재검사 성공과 새 회귀 기각|

파일 교환은 examples/exchange.json 및 examples.offline으로 10회, 표준 입출력 예제는 `python -B -m examples.external runs/external`로 15회였다. 각각 verify-run에서 VERIFIED이고 원본은 HOLD다. 예측 도구 estimate로 6축과 10축 660회를 따로 검산했다. [가정과 도달 하한](RARE_LIMIT.md)을 확인한다.

캠페인 중단 11개와 완료 13개, 총 24개 HTML을 Chromium 156에서 360·420·1024px로 열어 밝기·선택 저장·키보드·표의 행 수·판정 문구·가로 넘침과 외부 요청 여부를 검사했다. 자동화한 자체 확인이며 실기기 전체, 다른 브라우저, 스크린 리더 또는 독립 디자인 감사는 미확인이다.

## 보관 자료 자체 검산

저장소 루트에서 `python -B -m examples.check_studies`를 실행한다. 설치용 사본에서는 실험 자료를 별도로 복사하지 않는다. 고정한 표의 내부 일치 검사와 새로 측정한 실행 시간을 구분한다.

|실험|입력 기록|검산 단위|
|---|---:|---:|
|QE15-007 / 008 / 009|61,200 / 72,900 / 54,600행|408 / 486 / 364셀|
|QE16-004|450행|3셀|
|QE13-004|8,100행|54셀|
|QE16-006|2,700쌍|18셀|
|QE12-003|96행|24개 참조 그래프|
|QE20-008|150쌍|5개 비용 지표|
|QE20-009|150쌍과 단일 대조 4개|15개 비용 요약|
|QE19-003|34회|6개 결과 집단|

초기 실험 중에는 요약과 재실행 코드만 보관한 것도 있다. 이 명령은 원자료가 없는 실험을 새로 증명하지 않는다. 원장의 각 기술은 측정 당시 판본으로 해석한다. 운영 비용, 절대 성능, 독립 인수와 상용 출시를 보증하지 않는다.
