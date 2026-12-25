# 제품의 응답을 보고 검사 순서를 바꾸는 방법

여러 입력을 함께 바꾸면 어느 입력이 무시됐는지 가려질 수 있다. 반대로 드물게 발생하는 예외는 모든 묶음에 호출 수를 똑같이 나눠서는 찾기 어렵다. `auto`는 이미 관측한 응답에 따라 남은 호출의 순서를 조정한다. 기본값은 `legacy7`이며, 사용자가 `auto`를 한 번 지정하면 실행 중에는 전략을 직접 고르지 않아도 된다.

## 직접 확인하기

Python 3.11 이상에서 압축을 푼 폴더나 저장소 루트를 열고 실행한다. 출력 폴더는 매번 새 이름을 사용한다.

```powershell
python -m examples.auto_demo --out runs/auto-01
```

- `runs/auto-01/form/final/report.html`에서 **자동 검사 전략**을 확인한다. 여덟 입력 중 하나를 빠뜨린 예제다. 여러 값을 바꾼 세 응답이 같아 기준 응답과 비교한 뒤 한 값씩 바꾼다. 독립 명세와 대조하면 하나의 입력에서 불일치가 드러난다.
- `runs/auto-01/sparse/final/report.html`에서는 한 블록의 예외가 첫 단서다. 이웃과 반대점부터 확인하고 다른 블록을 집중 검사한 뒤 두 번째 예외를 찾는다. 독립 명세가 없어 예외를 확정 결함으로 세지 않는다.

두 보고서 모두 HOLD가 정상이다. 예제 실행기의 종료 코드 0은 예제 생성이 끝났다는 뜻이다. 아래 단일 캠페인의 HOLD는 종료 코드 1이다.

```powershell
python -m quality_engine campaign --request examples/auto.json --out runs/auto-quota
```

## 내 프로그램에 적용하기

기존 캠페인의 요청 사전 또는 오프라인 exchange용 JSON에서 policy를 auto로 설정한다. 과거 실행의 정책을 바꿔 이어 쓰지 않는다. 프로그램은 신뢰하는 로컬 어댑터로 연결하고, 외부에서 받은 JSON에 실행 경로를 적지 않는다. 예제에는 제품명, 학습 이력, 기대 출력이 선택 조건으로 들어가지 않는다.

```python
from pathlib import Path
from quality_engine.campaign import Adapter, audit
from quality_engine.campaign_report import export

def run(i, x):
    return {"blocked": any(v for key,v in x.items() if key!="a")}

def judge(i, x, y):
    return y == {"blocked": any(x.values())}

spec = dict(schema=1, run_id="local", adapter="form", revision="fixture-v1",
            policy="auto", seed=812, count=1, dimension=8, screen=12, budget=25,
            rows=[dict.fromkeys("abcdefgh", False)], clock=0, state="empty")
adapter = Adapter("form", "v1", "required-v1", run, judge)
folder = Path("runs/my-form")
result = audit(spec, adapter, folder)
print(export(folder, result))
```

실제 시험에서는 run과 judge를 분리하고 소스 판본과 명세 판본을 갱신한다. 기대값이 없으면 judge 대신 None을 지정한다. 읽기 전용 사본에서 각 호출의 초기 상태를 복원할 수 있어야 한다. 기준 입력 학습, 탐색, 재현·축소가 총예산 안에 들어가도록 설정한다. 첫 예제는 학습 1회와 탐색 12회에 재현용 최대 12회를 더했다. 탐색은 2~8축, 최대 500블록, 블록 내 중복 없는 최대 8,192호출이다. 지정 입력 및 모든 가능한 쌍을 보장해야 할 때는 [검산형 계획](COVERAGE.md)을 사용한다.

## 선택 규칙과 해석

| 관측 조건 | 남은 예산을 쓰는 방식 | report.json의 decision |
|---|---|---|
| 4축 이상에서 처음 세 정상 응답의 범주가 동일 | 원점 검사를 앞당긴다. 원점 응답이 다르면 단독 변화를 먼저 시험한다. | baseline_checks, isolated_blocks |
| 5블록 이상, 블록 수의 4배만큼 탐색한 뒤 오류 블록 비중이 1/4 이하 | 오류 지점의 반대점과 한 비트 이웃을 대조한다. | contrasts |
| 예외가 한 번 이상 있고 위 희소 조건에 해당하며 거절·불안정이 없음 | 블록별 예외가 최대 한 번인 동안 미발견 블록 하나를 연속 검사한다. | deep_calls |
| 같은 조건에서 한 블록을 전수 검사해도 예외가 없음 | 한 번만 예외가 난 블록으로 돌아가 다른 지점을 탐색한다. | second_calls |
| 한 블록에서 두 번 이상 예외가 관측됨 | 추가 집중 탐색을 멈추고 기존 분산 정책으로 돌아간다. | allocation, per_block은 보고서 최상위 |

첫 두 배열은 0부터 시작하는 블록 번호다. 단독 변화 우선 선택이 실제로 모든 단독 입력을 시험했다는 뜻은 아니다. 실제 실행 내역은 cases.csv의 block과 mask에서 확인한다. deep_calls와 second_calls는 이미 탐색 비용에 포함된다. 한 블록의 두 예외가 서로 다른 결함이라는 보장은 없다.

캠페인은 불리언과 짧은 범주형 문자열의 일치 여부를 주로 사용한다. 숫자만 반환하는 제품은 다른 수치가 같은 범주로 보일 수 있다. 명세 위반 여부는 탐색이 끝난 뒤에만 검사한다. 따라서 반환값이 정상처럼 보이는 조용한 오류나 규칙성 없는 단일 오류를 항상 찾을 수는 없다.

## 평가 재실행

[결과와 한계](AUTO-RESULTS.md) · [336개 군 전체](AUTO.csv)

공개 시험 동결 커밋 e04d91bae86fe497a6c14bd980d7abc060eae54e, 후속 보고서 수정 21ccf5b9042544a91e0bc44336ef67f90fb4eec4. 실행 중 세 번째 응답 뒤 예산이 끝나면 원점 검사를 예약만 하고 호출하지 않는 경우가 있었다. 후속 수정을 통해 실제로 호출한 경우에만 baseline_checks에 남긴다. 선택 순서는 그대로다.

```powershell
python -m unittest tests.test_routing tests.test_auto_demo
python -m examples.auto_study --out runs/routing-01 --workers 3
```

중단 시 같은 소스와 환경에서 마지막 명령에 --resume을 붙인다. 완료된 반복은 그대로 검증하고 나머지 반복을 다시 실행한다. 커밋이 다르면 새 폴더를 쓴다.
