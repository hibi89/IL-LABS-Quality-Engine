# 로컬 품질 시험 이용자 설명서

정원이 3명인 예약 예제입니다. 한 자리씩 세 번 요청하면 정원이 찬 순간 기존 구현이 거절합니다. 엔진이 어떤 조합에서 실패하는지 찾고 세 요청만 남겨 재현합니다. 별도 사본의 수정 후보로 같은 사례와 빈 예약, 네 자리 요청을 다시 검사합니다.

## 설치와 재개

Windows 11 PowerShell과 CPython 3.11에서 저장소 루트로 이동합니다. 설치 위치와 실행 기록 위치는 새 폴더를 지정하세요. 외부 서비스나 별도 패키지를 사용하지 않습니다.

```powershell
python -X utf8 install_local.py ../local-engine
Set-Location ../local-engine
python -X utf8 -m quality_engine campaign --request examples/sovia.json --out runs/first --stop-after 31
python -X utf8 -m quality_engine campaign --out runs/first --resume
```

첫 명령의 설치본은 패키지, 합성 예제와 manifest.json을 담습니다. 새 버전은 다른 폴더에 설치합니다. 원래 버전은 해당 실행을 재개할 때 필요합니다. 저장소에서 직접 실행해도 됩니다.

- 31회 후 PAUSED와 종료 코드 3이 나옵니다. pause-31/report.html에서 사용한 예산을 봅니다. 같은 폴더에서 이어서 실행하면 저장한 관측을 다시 사용합니다. `--stop-after`는 이번 프로세스에서 추가하는 호출 수입니다.
- 기본 합성 결과는 원본 HOLD, 종료 코드 1, 총 55회입니다. final/report.html에서 실패를 보세요. 두 블록의 불일치가 한 원인에서 나왔습니다. 64회 중 기준 2, 안정성 2, 탐색 30, 축소·재현 9, 사본 검증 12회를 썼습니다. 네 번째 스위치만 켜면 정원을 초과하므로 기존 거절 동작을 유지합니다.
- final/report.json은 축소 증거와 수정 전후 지문을, cases.csv는 탐색 관측별 판정을 담습니다. 원본을 교체하거나 병합하지 않습니다. 원본 HOLD는 수정 사본이 통과해도 유지됩니다.
- OBSERVED_PASS는 관측 범위에서 외부 판정이 일치할 때의 코드 0입니다. 오류 코드 2의 자료는 사용하지 마세요. 계획, 버전, 축 순서, 판정기 또는 실행 환경이 달라지면 새 폴더에서 측정합니다. callback 도중 중단돼 결과가 불명확하면 자동 재시도하지 않습니다. 실행을 수동 확인하고 상태를 복구한 후 새로 측정하세요. 다른 작성자가 쓰는 중이면 두 실행을 겹치지 마세요.
- `--request` 생략 시 7단계가 기본입니다. SOVIA v1 예제는 hull15를 명시합니다. 요청은 sovia.request_message, 응답은 sovia.result_message와 consume으로 검증합니다. 허용한 합성 어댑터만 CLI에서 호출합니다. 임의 코드 경로·명령·외부 주소를 받지 않습니다. 체크섬은 송신자 인증을 제공하지 않습니다.

## Python에서 자체 프로그램 연결

```python
from quality_engine.campaign import Adapter, audit

def run(index, row):
    return {"total": row["left"] + row["right"]}

def oracle(index, row, result):
    return result["total"] - row["right"] == row["left"]

adapter = Adapter("adder", "adapter1", "inverse1", run, oracle)
request = dict(schema=1, run_id="smoke", adapter="adder", revision="build1",
               policy="legacy7", seed=812, dimension=2, count=1,
               rows=[dict(left=1, right=2)], clock=0, state="empty", budget=8, screen=4)
result = audit(request, adapter, "runs/adder")
print(result["status"], result["costs"])
```

실제 연결에서는 신뢰하는 로컬 함수만 사용합니다. index는 기준 행 번호입니다. 입력은 같은 필드의 단순값 객체, 응답은 JSON 객체입니다. 명시적 거절은 explore.Rejected로 분리합니다. 구조 검증용 코드와 기대값은 탐색기에 주지 않습니다. 외부 판정기가 True, False, None을 돌려주면 각각 일치, 불일치, 보류입니다. 예외는 확인 전까지 후보입니다. 한 판정기는 한 종류의 실패만 구별하도록 범위를 좁히세요. 명세 없이 업무 의도를 확정하지 않습니다.

- plan()은 어댑터 호출 전 축·정책·예산을 계산합니다. screen은 마스크 0의 별도 안정성 확인을 포함하는 탐색 호출 수입니다. 총예산은 최대 8192회입니다. 기준 행 수와 screen 외에 재현용 3회 이상, 수정 검증 시 고정 사례 수의 네 배를 남겨야 합니다. 가장 먼저 발견한 명세 불일치를 우선해 한 원인을 축소합니다.
- policy는 legacy7, sequential10, window11, projection15, diverse15, hull15, transfer18 중 하나입니다. 10에는 기존 profiles, 18에는 계보 단위 family와 버전별 records가 필요합니다. 새 제품의 이력과 파생 이력은 학습에서 제외합니다. 전이 사용 시 약한 입력 유사도와 음의 전이에 주의하세요. 큰 설계는 sampling.sample의 마스크 콜백으로 12축까지, 통합 자동 축 선정은 2~8축입니다.
- sources에는 검토 가능한 모듈명과 코드 문자열, provenance에는 읽기·쓰기·호출 기록을 줍니다. 분석기는 파싱만 수행합니다. 동적 호출과 외부 의존은 미확정입니다. 후보 코드를 시험할 때는 Candidate에 검토한 파일·수정본·고정 시험과 별도 runner를 넘깁니다. 자세한 연결은 quality_engine/local_demo.py를 참고하세요.
- SQLite와 plan.json에는 실제 입력·원문·관측이 남을 수 있습니다. 접근이 제한된 로컬 폴더에만 보관하고 공개 저장소에 넣지 마세요. 모델 요약에는 원본을 보관하지 않습니다. 지문을 익명화나 인증으로 간주하지 마세요. 엔진은 OS 격리, 외부 부작용 차단, 실행 시간 제한을 제공하지 않습니다. 상태·시계·초기화·정리와 실제 격리는 어댑터 책임입니다.
- 상태가 바뀌는 시험은 scenarios.exercise에서 별도 상태 인스턴스와 제어 시계를 씁니다. relations.infer의 교차 표본, calibration.evaluate의 독립 라벨은 별도의 실험 API입니다. 생성한 가설은 단독으로 자동 차단에 사용하지 않습니다.
