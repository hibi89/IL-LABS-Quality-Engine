# IL LABS Quality Engine

**이번 수정에서 무엇이 좋아졌고, 어떤 오류가 다시 생겼을까?**

AI와 함께 개발할 때 같은 시험 계획을 여러 판본에 적용하고, 실패·재발·증거 누락을 사례 ID로 추적하는 로컬 검수 도구입니다. Python 표준 라이브러리만 사용합니다. 서버, API 키, 패키지 설치가 필요 없습니다.

![합성 데이터 39건에 대한 다섯 번의 검수. 네 번째 판본에서 12건이 다시 실패하고 다섯 번째 판본에서 복구됐다.](docs/pilot.svg)

**Local regression checks for AI-assisted development.** Generate repeatable jobs, compare observations against a frozen contract and inspect regressions across builds. Reports stay on disk. The demo uses synthetic data. [English quick start](docs/QUICKSTART.md)

## 1분 안에 실행하기

저장소를 내려받아 루트에서 실행합니다. Windows PowerShell에서는 `py -3.11`처럼 설치한 Python 버전을 지정해도 됩니다. 대상 버전은 Python 3.11 이상입니다.

```powershell
python -m quality_engine demo --out runs/first
```

[시험 입력](examples/pilot.json)으로 다섯 판본을 재현합니다. 생성된 두 파일을 브라우저에서 열어 보세요.

| 로컬 보고서 | 확인할 차이 |
|---|---|
| `runs/first/regression/report.html` | r4에서 39건 중 12건 실패. 6건은 이전에도 발생한 중복 수신 오류 |
| `runs/first/repaired/report.html` | r5에서 39건 통과. 직전 판본에서 실패한 12개 ID가 복구됨 |

다시 실행할 때는 `--out`을 생략하면 새 폴더를 만듭니다. 과거 결과를 덮어쓰지 않습니다.

## 어떤 결함을 찾는가

| 검사 | 예시 | 근거 |
|---|---|---|
| 이벤트 순서와 중복 | A·B·A·C에서 두 번째 A를 다시 더한 경우 | 동일한 입고 3건과 재수신 1건의 12가지 순서 |
| 서로 다른 거래 | 수량이 같은 두 주문을 중복으로 지운 경우 | SQLite에서 잘못된 집계와 수정한 집계를 각각 실행 |
| 화면 판단 | 개정된 규정에 이전 조항 연결 | 적용일, 접근 범위, 원문 ID 등 고정한 값과 비교 |
| 화면 크기 | 모든 요소를 75%로 줄여 비율만 유지한 경우 | 코사인 유사도와 항목별 허용 오차를 함께 기록 |
| 조합 누락 | 좁은 화면에서 확대·키보드 탐색이 겹치는 상황 | 필수 조합을 먼저 포함하고 두 조건의 모든 값 쌍을 검사 계획에 포함 |
| 반복 수정 | 목표에서 멀어지거나 직전 수정이 되돌아간 경우 | 판본별 통과율 벡터와 개별 사례 결과를 함께 비교 |

화면 검사는 제공된 수치와 업무 결과를 사용합니다. 실제 브라우저 관측값은 프로젝트의 시험 코드에서 수집해야 합니다. 데모의 화면 값은 합성값입니다.

## 실제 SQLite로 한 번 더 확인하기

새로 만든 메모리 DB에서 서로 다른 두 SQL 집계 방법을 비교합니다. 기존 DB는 열지 않습니다.

```powershell
python -m quality_engine plan examples/receipts.json --out runs/receipts
python -m examples.sqlite_pilot runs/receipts/jobs.json runs/receipts/observations.json
python -m quality_engine check examples/receipts.json runs/receipts/observations.json --revision by-event --out runs/receipts/review
```

수량 30을 가진 A가 **재전송**되면 합계는 76으로 유지되어야 합니다. 같은 수량의 **새 거래**가 오면 106이어야 합니다. 수량 기준 중복 제거는 15/16, 거래 ID를 함께 비교하면 16/16을 통과합니다. [재현 코드](examples/sqlite_pilot.py)

## 내 프로젝트에 연결하기

1. 업무별로 지켜야 할 결과를 [시험 명세](docs/CONTRACT.md)에 적습니다. 입고 기능 없이 일반 JSON 검사만 사용하는 것도 가능합니다.
2. `plan`이 만든 작업을 로컬 시험 도구에서 실행합니다. 생성한 기대값과 실제 관측값은 분리합니다.
3. `check`에 실제 판본과 결과를 전달합니다. `--previous`로 이전 실행과 비교할 수 있습니다.
4. 보고서의 `next_cases`부터 원인을 재현하고, 수정 후 같은 전체 계획을 다시 실행합니다.

| 산출물 | 용도 |
|---|---|
| `report.html` | 판본 추세, 재발 사례, 목표 대비 화면 수치 차이를 읽는 한국어 보고서 |
| `report.json` | 자동화가 읽는 사례별 판정과 재검사 목록 |
| `orbit.json` | 관제 시스템을 위한 최소 요약. 자동 전송 없음 |

`check`의 종료 코드는 **0** 통과, **1** 보류, **2** 입력·실행 오류입니다. 데모의 종료 코드 0은 의도한 실패와 복구가 둘 다 재현됐다는 뜻입니다. 로컬 통과만으로 독립 검수나 출시를 승인하지 않습니다.

## 설계와 검증

- [데이터 형식과 어댑터](docs/CONTRACT.md) · [수학적 원리와 한계](docs/METHODS.md)
- [IL LABS 적용 순서와 비교 실험](docs/INTEGRATION.md) · [현재 상태](STATUS.md) · [개발 인계](HANDOFF.md)

```powershell
python -m unittest discover -v
python -m quality_engine motion --intervals 120 --out runs/motion
```

모션 명령은 UI 전환용 사이클로이드 위치·속도·가속도 표를 CSV로 출력합니다. 품질 판정과 독립적으로 사용합니다.

> 공개 예제에는 합성 자료만 사용하세요. 로컬 시험 입력, 관측값과 보고서에는 업무 정보가 포함될 수 있습니다. 이 저장소에 고객 자료와 인증 정보를 올리지 마세요.
