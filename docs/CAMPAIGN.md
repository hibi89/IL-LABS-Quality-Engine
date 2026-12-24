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

실제 연결에서는 신뢰하는 로컬 함수만 사용합니다. index는 기준 행 번호입니다. 입력은 같은 필드의 단순값 객체, 응답은 JSON 객체입니다. 명시적 거절은 explore.Rejected로 분리합니다. 구조 검증용 코드와 기대값은 탐색기에 주지 않습니다. 외부 판정기가 True, False, None을 돌려주면 각각 일치, 불일치, 보류입니다. 예외는 확인 전까지 후보입니다. 여러 규칙을 한꺼번에 검사하려면 아래 Violations 사용법을 확인하세요. 명세 없이 업무 의도를 확정하지 않습니다.

- plan()은 어댑터 호출 전 축·정책·예산을 계산합니다. screen은 마스크 0의 별도 안정성 확인을 포함하는 탐색 호출 수입니다. 총예산은 최대 8192회입니다. 기준 행 수와 screen 외에 재현용 3회 이상, 수정 검증 시 고정 사례 수의 네 배를 남겨야 합니다. 기본값에서는 가장 먼저 발견한 명세 불일치 한 가지를 축소합니다. 추가 시험에 필요한 예약 비용을 따로 포함하세요.
- policy는 legacy7, sequential10, window11, projection15, diverse15, hull15, serial15, group15, round15, cyclic15, neighbor15, transfer18 중 하나입니다. 10에는 기존 profiles, 18에는 계보 단위 family와 버전별 records가 필요합니다. 새 제품의 이력과 파생 이력은 학습에서 제외합니다. 전이 사용 시 약한 입력 유사도와 음의 전이에 주의하세요. 큰 설계는 sampling.sample의 마스크 콜백으로 12축까지, 통합 자동 축 선정은 2~8축입니다.
- sources에는 검토 가능한 모듈명과 코드 문자열, provenance에는 읽기·쓰기·호출 기록을 줍니다. 분석기는 파싱만 수행합니다. 동적 호출과 외부 의존은 미확정입니다. 후보 코드를 시험할 때는 Candidate에 검토한 파일·수정본·고정 시험과 별도 runner를 넘깁니다. 자세한 연결은 quality_engine/local_demo.py를 참고하세요.
- SQLite와 plan.json에는 실제 입력·원문·관측이 남을 수 있습니다. 접근이 제한된 로컬 폴더에만 보관하고 공개 저장소에 넣지 마세요. 모델 요약에는 원본을 보관하지 않습니다. 지문을 익명화나 인증으로 간주하지 마세요. 엔진은 OS 격리, 외부 부작용 차단, 실행 시간 제한을 제공하지 않습니다. 상태·시계·초기화·정리와 실제 격리는 어댑터 책임입니다.
- 상태가 바뀌는 시험은 scenarios.exercise에서 별도 상태 인스턴스와 제어 시계를 씁니다. relations.infer의 교차 표본, calibration.evaluate의 독립 라벨은 별도의 실험 API입니다. 생성한 가설은 단독으로 자동 차단에 사용하지 않습니다.

## 다른 로컬 프로그램과 파일로 연결하기

Python 콜백을 같은 프로세스에 둘 수 없다면 exchange 예제를 사용합니다. 명세에는 버전, 기준 입력, 시드, 예산, 상태와 시계를 넣습니다. 실행 프로그램의 경로나 명령은 넣지 않습니다. 이 연결은 상태 초기화가 가능한 신뢰된 로컬 시험을 전제로 합니다.

```powershell
$run = "runs/offline"
python -m quality_engine exchange examples/exchange.json --out $run
while ($LASTEXITCODE -eq 3) {
    $job = Get-ChildItem "$run/jobs/*.json" | Sort-Object { [int]$_.BaseName } | Select-Object -Last 1
    $answer = "$run/observed-$($job.BaseName).json"
    python -m examples.offline $job.FullName $answer
    if ($LASTEXITCODE -ne 0) { throw "관측 생성 실패" }
    python -m quality_engine exchange examples/exchange.json --out $run --answer $answer
}
```

이 예제에서는 두 스위치가 모두 켜진 경우 예외를 반환합니다. 최종 결과는 HOLD이며 예외 재현이 확인돼도 업무상 확정 결함으로 자동 분류하지 않습니다. 재개할 때 응답이 이미 있다면 그 파일로 --answer를 실행합니다. 같은 요청의 답을 다시 만들 필요가 없습니다.

실제 연결에서는 examples.offline 대신 직접 검토한 프로그램에서 job.payload.request의 index와 input만 사용합니다. 응답은 exchange.reply(job, outcome)으로 만듭니다. 정상은 {"status":"ok","value":{"result":1}}, 명시적 거절은 {"status":"rejected"}, 실행 예외와 시간 초과는 status에 error 또는 timeout을 지정합니다. 관측을 얻지 못했다면 응답을 만들지 않고 중지합니다. 다음 요청에는 이전 관측 지문이 포함돼 과거 답변을 다른 단계에 넣을 수 없습니다. 한 번에 한 건씩 주고받으며 재개마다 앞부분을 다시 계산하므로 대량 시험은 Python API를 권장합니다. 파일 교환 경로는 업무 오라클·사본 검증을 호출하지 않습니다. 검증에 필요한 추가 정보는 외부 판정기에 보관하세요.

## 숫자가 틀려도 예외가 없는 경우

    python -m quality_engine campaign --request examples/integer.json --out runs/integer --stop-after 11
    python -m quality_engine campaign --out runs/integer --resume

신뢰한 로컬 예시 integer-study는 수량 18에서만 반환값이 1 크다. 기준 10에서 수량만 바꿔 1~3의 양·음 변화로 규칙을 찾고, 4~6 변화로 검증하고, 7~9 변화로 반례를 찾는다. 원래 조합 관측과 동일한 값은 같은 실행 범위에서 재사용한다. 18에서 비율 2가 깨진다는 가설을 재현해도 명세가 없으므로 CANDIDATE다. 별도 명세를 준 integer-checked는 정확히 두 배라는 조건의 FAIL을 보고한다. 서로 다른 계획으로 새로 실행한다. 숫자형 대상 이외에 상태·시계가 고정되지 않는 콜백에 적용하지 않는다.

    from quality_engine.local_demo import registered
    from quality_engine.campaign import audit
    from quality_engine.campaign_report import export
    spec, adapter = registered('integer-checked', budget=30)
    report = audit(spec, adapter, 'runs/checked')
    export('runs/checked', report)

직접 작성한 Adapter에 numeric_axes=1을 지정하면 정렬된 열 순서로 제한 내의 정수 필드별 첫 기준 행을 사용한다. 1~16개 축, 절댓값 10의 15제곱 이하, 축당 최대 18회와 재현 3회 이상을 남긴다. 출력은 기준 관측의 수치 필드 최대 8개를 사용하며 초과 수를 표시한다. 미지원인 경우 적합한 축이 부족하면 실행 전 거부한다. 기본 0은 비활성이다. 개입에서 새로 지불한 관측은 cases.csv의 block과 mask가 비어 있다. not_run은 원래 이진 탐색 설계의 미실행 조합 수다. 각 단계와 반례 및 확인하지 못한 규칙은 report.json의 intervention에서 본다. 같은 모양의 정상적 요금 변화도 경고를 만들 수 있으므로 후보를 확정 결함으로 합산하지 않는다.

선택 옵션 cross_check=True는 numeric_axes와 같이 쓴다. 같은 18개 관측에서 세 구간 역할을 순환한다. 비율·상수·보존·평행 이동에 대해 양쪽 대조가 있는 한 지점만 우선 후보로 두고 끝점·연속 이탈의 신호는 held_signals에 남긴다. intervention.panels의 각 출력에 있는 corroboration.score는 0, 0.5, 1 또는 null인 순위용 값이다. 확률이나 업무상 결함 보증으로 해석하지 않는다. 일반 경고와 명세 판정은 별도로 유지한다. 수치 단발 예외와 진짜 오류를 구분하려면 업무 명세가 필요하다.

## 순서, 재시도와 복원

    python -m quality_engine campaign --request examples/timeline.json --out runs/time --stop-after 6
    python -m quality_engine campaign --out runs/time --resume
    python -m quality_engine campaign --request examples/fixed.json --out runs/fixed

기준 및 조합 5회 다음 묶음은 2회가 필요하다. 남은 정지 한도가 1이면 묶음 앞에서 PAUSED가 된다. 중단 결과의 next_job.units가 없으면 1이다. 해당 수보다 작은 --stop-after를 반복하면 진전할 수 없다. 한도 없이 재개하거나 다음 묶음 비용 이상을 준다. 완료한 묶음은 다시 호출하지 않는다.

Python에서는 Adapter.workflow에 quality_engine.timeline.Timeline을 전달한다. revision, 어댑터와 오라클 버전, 초기 상태와 순서 목록, 사건별 가상 시각을 고정한다. 명세 판별자는 주어진 실패 하나를 확인하며 의미 없는 부분 순서에는 None을 반환한다. 원인 축소는 최초 명세 불일치의 10단계 이하 순서에서 비어 있지 않은 부분수열만 길이 순으로 시험한다. 불확실한 더 짧은 후보가 있으면 최소성은 unknown이다. 묶음 도중 종료되거나 콜백 결과가 불명확하면 재개는 중지되고 원상 복구 확인 후 새 실행 폴더가 필요하다.

이벤트 적용 하나가 1회다. 필요한 예산은 전체 동작 수, 최장 순서 1번의 재현, 별도 reduction 상한, 원래 조합과 재현·사본 검증 예산의 합이다. 상태 생성, snapshot, restore와 명세 판정은 계측된 시간에 포함되며 별도 유료 동작을 수행해서는 안 된다. 초기 상태로 되돌릴 수 없으면 추가 제품 호출을 멈춘다. 상태 시험의 각 순서는 1개 판정으로 집계하고 비용은 동작 수대로 합산한다. cases.csv에서 block과 mask가 비어 있고 status가 restored 또는 restore_failed인 행은 index로 report.json의 timeline.results에서 순서명과 대조한다. 실제 운영 네트워크·외부 자원을 다루거나 물리 스레드 경쟁을 증명하지 않는다.

희귀 단일 조건 전용 serial15는 후보가 가장 적게 남은 미발견 블록을 완료한 후 다음 블록으로 이동한다. 다른 신호 없이 균일한 한 점이라는 가정과 한계는 [비용 분석](RARE_LIMIT.md)을 확인한다. 여러 원인·실행 오류가 섞인 경우 권장하지 않는다.

group15는 같은 계정·파일 등 문맥 전환이 비싼 결정적 로컬 함수에서 첫 실행 예외 전까지 같은 블록의 관측을 최대 8개씩 묶는 선택 정책이다. 기준은 hull15다. 실행 순서가 영향을 미치면 두 정책의 관측을 서로 바꿔 쓸 수 없다. 개별 제품 시간은 독립 측정한다.

round15는 현재 가중치로만 다음 순서를 가배분하고, 한 블록을 최대 8회씩 연속 관측한다. 최초 오류나 신호 다양성으로 가중치가 바뀌면 남은 예약을 취소하고 이미 지불한 이력을 유지한다. 가배분 중 실제 제품 호출은 없다. 측정한 전환 수의 감소는 실제 실행 시간 감소와 다르다.

## 보관 결과 재검산

    python -m quality_engine verify-run runs/checked
    python -m quality_engine estimate --blocks 20 --dimension 6 --training 20 --budget 660 --out runs/estimate

verify-run은 같은 엔진으로 생성한 캠페인 폴더를 읽기 전용으로 확인한다. 실행기, 제품 소스와 판정기는 호출하지 않는다. 열린 쓰기 작업, 손상된 장부·계획·현재 보고서 파일, 미완료 동작은 오류로 처리한다. 전체 폴더를 복사해 다시 확인할 수 있다. 완료 시 final, 중단 상태면 가장 최근 pause-N 또는 파일 교환 중인 현재 요청을 확인한다. 과거 중단 출력은 검증 범위에 포함되지 않는다. Python에서 audit만 실행했다면 export까지 완료한다. 일관성 검증의 종료 코드 0과 원본 판정은 별개다. 출력의 state를 확인한다. 재작성까지 탐지하는 서명이나 사용자 신원 인증은 제공하지 않는다. 로그와 보고서에는 개인 기기에서만 다룰 입력·출력이 포함될 수 있다.

estimate는 [독립 균일 단일점](RARE_LIMIT.md) 전용 비용 계산이다. 위 예시의 총 660회는 기준 입력 20회를 포함한다. 결과의 mean95와 chance95는 각각 기대 검출률 95% 및 한 실행에서 검출률 95% 이상을 달성할 확률 95%에 필요한 총 호출 수다. 실행 상한보다 큰 숫자도 분석 목적으로 표시한다. 실제 대상의 오류 분포가 알려지지 않으면 제품 성능으로 해석하지 않는다.

## 여러 규칙이 함께 실패할 때

서로 다른 규칙이 같은 입력에서 깨질 수 있다면 각 규칙을 이름으로 구분한다. 아래는 결과의 두 항목이 각각 참이어야 한다고 명세한 예다. 응답이 일부 빠져 검사할 수 없으면 보류한다.

    from quality_engine.campaign import Adapter, Violations

    def judge(index, row, output):
        if not all(type(output.get(k)) is bool for k in ("valid", "balanced")):
            return None
        failed = [k for k in ("valid", "balanced") if not output[k]]
        return Violations(*failed) if failed else True

    adapter = Adapter("checks", "v1", "rules-v1", run, judge, reproduce_limit=2)

run은 호출자가 작성한 로컬 함수다. 위반 규칙을 모두 명시하는 명세가 있어야 다른 규칙의 실패를 대조로 사용할 수 있다. 입력 규칙별 시도는 report.json의 minimum 및 additional_minima, 시도하지 못한 규칙은 rule_coverage.not_run에서 확인한다. 이름을 붙인 규칙에는 수정 후보에도 일치하는 rule_id가 있어야 한다. 사본에서 발견 당시의 실패 응답이 유지되고, 수정본에서 기존 판정도 통과해야 한다. 사본 범위의 검증은 다른 규칙의 자동 승인이나 실제 제품 변경으로 이어지지 않는다.

두 규칙이 함께 깨지는 합성 예제를 실행한다. 전체 30회 중 27회에서 멈춘 뒤 나머지를 이어간다. 첫 규칙에는 a와 b가 모두 필요하고 둘째 규칙은 c 하나로 재현된다. 동일 규칙이 깨진 여러 입력은 각각의 원인으로 합산하지 않는다.

    python -m quality_engine campaign --request examples/rules.json --out runs/rules --stop-after 27
    python -m quality_engine campaign --out runs/rules --resume
    python -m quality_engine verify-run runs/rules

## 여러 축이 함께 바뀌는 입력

cyclic15는 5~11개의 이진 축에서 12개 입력으로 모든 세 축 값의 조합을 포함하고, 최대 24개로 모든 네 축 조합을 포함하는 순서를 사용한다. 블록마다 이만큼 호출할 수 있을 때의 성질이다. 총예산을 나눠 쓰거나 입력이 거절되면 실제 실행 범위는 줄어든다. 통합 Adapter는 8축까지이며 더 높은 차원은 sampling.sample의 마스크 콜백으로만 연결한다. 2~4축과 12축은 기존 projection 순서를 사용한다. 실험 옵션 sweep은 집중 편향 때문에 일반 실행용 정책에 넣지 않았다.

## 한 점에만 몰린 실패인지 확인하기

neighbor15는 hull15로 시작한다. 블록당 탐색 예산이 12회 이상이고 최소 두 블록에서 예외가 관측되면 미발견 블록을 적어도 8회씩 본 뒤 첫 두 오류점에서 한 비트씩 다른 입력을 모두 확인한다. 이전의 동일 관측은 재사용하고 다른 확인은 screen에서 지불한다. 더 넓은 실패·거절·다중 신호가 관측되면 집중 배분을 취소한다. 이웃 대조를 통과하면 아직 발견하지 못한 블록에 일시적으로 집중한다. 보고서의 decision.probes, reused, switched_at은 각각 추가 호출, 재사용, 탐색 중 배분 전환 시점이다.

한 비트 이웃이 모두 정상이어도 멀리 떨어진 다른 실패가 존재할 수 있다. 이 방식은 임의의 오류 분포를 보장하지 않는다. 6축처럼 전체 이진 마스크 수가 비교적 작고 여러 블록에 개별 오류가 예상될 때 기존 7 및 hull15와 비교한다. 비용과 반례는 [실험 원장](../EXPERIMENT_REGISTRY.md)에서 QE15-009를 확인한다.

## 점수 보정은 명세 대조와 구분한다

    python -m quality_engine campaign --request examples/review.json --out runs/review
    python -m quality_engine verify-run runs/review

사전에 수집한 두 집합으로 점수를 보정한다. 첫 집합은 점수와 실제 라벨의 관계를 학습하고 둘째 집합의 명시적 정상 사례로 추가 경고를 제한한다. 실행한 입력은 양쪽과 겹치면 안 된다. 적용하는 분야와 측정 단위, 표본 독립성, 이력의 식별자 규칙은 호출자가 확인한다.

    from quality_engine.advisory import from_history, input_id
    from quality_engine.campaign import Adapter

    def measure(output):
        return output.get("risk")

    study = from_history("sensor1", measure, training, controls, bins=5, minimum=20)
    adapter = Adapter("local", "v1", "rule1", run, oracle, review=study)

training과 controls는 id, score, label의 목록이다. label은 결함 여부를 뜻하는 불리언이다. 0~1 사이의 점수가 클수록 위험하다고 가정한다. 다른 이력에서도 행 번호와 입력을 식별하는 input_id(index, row)를 동일한 방식으로 써야 중복을 감지할 수 있다. 고객명, 원문이나 비밀을 ID로 넣지 않는다. 이 지문은 익명화 수단이 아니다. 이력 분리는 모델이 자동으로 확인할 수 있는 ID 중복보다 강한 조건이다.

점수 함수에는 관측 출력의 사본만 들어간다. 별도의 제품 호출과 외부 부작용이 없는 결정적인 함수여야 한다. 일치하는 판본의 재생에서도 다시 계산된다. 입력 탐색과 수치 개입이 끝난 뒤 외부 명세를 채점하기 전에 계산하고 점수로 판정·탐색·재현 대상을 변경하지 않는다. report.json의 review.estimates 순서는 cases의 입력 관측 순서다. 시간 시나리오 및 초기 학습·재현용 호출은 포함하지 않는다. comparison은 명세로 판정한 PASS·FAIL만 대조한다. 그 밖의 입력은 unlabeled다. 보류와 누락은 제외된 분모를 확인한다.

분포 차이는 점수 구간 질량의 총변동 거리다. 0.25 초과 또는 표본 부족 등으로 보류될 수 있다. 라벨 관계가 뒤집혀도 점수 분포는 같을 수 있다. 합성 예제의 결과는 실제 일반화나 독립 수용을 나타내지 않는다. 자세한 가정은 [점수 대조 기준](RISK.md)에서 확인한다.

## 정답 없이도 두 출력을 직접 비교할 수 있는 경우

한 묶음의 순서만 뒤집었을 때 합계가 바뀌는 예제입니다. 두 실행은 입력 순서와 개별 관측이 같습니다. 첫 실행에서는 엔진이 규칙을 추정합니다. 두 번째 실행에서는 순서가 합계에 영향을 주면 안 된다고 명시합니다.

    python -m quality_engine campaign --request examples/pair.json --out runs/pair --stop-after 66
    python -m quality_engine campaign --out runs/pair --resume
    python -m quality_engine verify-run runs/pair
    python -m quality_engine campaign --request examples/declared.json --out runs/declared

기준 1회, 탐색 64회 뒤 첫 재현 쌍의 첫 입력에서 멈춥니다. 재개하면 두 번째 입력부터 실제 호출합니다. 둘 다 총 75회입니다. a와 c를 켰을 때 순서를 바꾸면 두 출력이 달라집니다. 개별 정답표가 없으므로 64개 관측의 판정은 UNASSESSED이고 전체는 HOLD입니다. pairs에는 추정 CANDIDATE 또는 명시한 관계의 FAIL이 따로 기록됩니다. 자체적으로 어느 쪽이 틀렸는지는 판정하지 않습니다.

    from quality_engine.equivalence import Equivalence
    from quality_engine.campaign import Adapter

    def totals(i, row):
        x = [n for n in (1, 2) if row[str(n)]]
        return {"total": sum(reversed(x) if row["backward"] else x)}

    relation = Equivalence(("backward",), infer=False, reserve=12)
    adapter = Adapter("sum", "sum1", "order1", totals, pairs=relation)

`declared`는 같은 행에서 **그 입력 하나만 바꿔도 전체 응답이 정확히 같아야 하는** 필드명 튜플입니다. 비교 필드의 수는 최대 8개입니다. 순서가 의미를 가진 배열이나 시간 표식이 들어가는 응답에는 적합하지 않습니다. 정확한 관계가 없으면 `Equivalence(infer=True, reserve=12)`로 관측에서만 추정합니다. 기본적으로 이 분석은 꺼져 있습니다.

동등성 대조는 조합 관측을 재사용합니다. 시간 순서 및 별도 정수 개입은 제외합니다. reserve는 첫 반례의 공통 문맥을 줄일 때 쓸 호출 상한입니다. 0이면 재현하지 않습니다. 양수이면 6~512의 짝수입니다. 명시한 관계의 반례를 추정 반례보다 먼저 확인합니다. 짝이 없는 입력, 거절된 쌍, 보류, 비교한 쌍의 수는 report.json의 pairs.panels에 있습니다. 관계를 선언했는데 비교할 수 없거나 차이가 있으면 개별 판정이 모두 PASS여도 전체는 HOLD입니다. 한 쌍이 맞더라도 시험하지 않은 전체 문맥에 대한 보증은 없습니다.

## 이미 확인한 대조군 사용하기

    python -m quality_engine campaign --request examples/reuse.json --out runs/reuse
    python -m quality_engine verify-run runs/reuse

결정적인 함수의 동일한 초기 상태를 보장할 수 있을 때만 Python의 Adapter에서 `reuse_controls=True`로 설정합니다. 기본은 False입니다. 이 예제는 pair.json과 같은 입력을 시험하고 이미 확인한 두 부분집합의 양쪽 관측 4건을 사용해 총 71회를 호출합니다. 처음 발견한 실패와 재현의 양 끝, 기준 대조는 다시 측정합니다. 단일 명세 축소는 같은 행에서 일치한 PASS만, 두 입력 대조는 같은 블록에서 두 출력이 정확히 같았던 정상 쌍만 사용할 수 있습니다. 부분집합의 reused 기록은 원래 cases에 연결됩니다. 거절, 차이, 다른 행의 같은 입력, 다른 실행의 관측, 시각·상태 변화, 사본 검사에는 사용할 수 없습니다. 표시한 재사용 건수가 곧 절감량을 뜻하지는 않습니다. 예산이 작을 때는 같은 호출 수로 더 많은 대조를 확인할 수도 있습니다.

## 외부 프로그램과 한 건씩 주고받기

파일을 직접 교환하거나 표준 입출력으로 같은 작업을 처리할 수 있습니다. 다음 예제는 합계가 순서에 따라 바뀌는 합성 함수를 시험합니다.

    python -B -m examples.external runs/external
    python -B -m quality_engine verify-run runs/external

세 입력의 8가지 조합을 비교합니다. 두 항목이 모두 있을 때만 순서를 뒤집으면 합계가 달라집니다. 총 15회, 관계 위반 FAIL, 원본 상태 HOLD입니다. 예제 프로그램은 예상한 결과를 확인하면 0으로 끝납니다. 시험 결과와 예제 프로그램의 성공 여부를 구분하세요.

직접 연결할 때는 호출자가 검토한 로컬 엔진을 다음과 같이 시작하고 표준 출력에서 작업 한 줄을 읽습니다.

    python -B -m quality_engine exchange examples/external.json --out runs/bridge --stream

1. 출력이 `QE.JOB`이면 체크섬, 계획, 순서와 요청을 확인합니다. 입력을 별도 시험 환경에서 처리하고 `quality_engine.exchange.reply(job, outcome)`으로 응답을 만듭니다.
2. 표준 입력에 UTF-8 JSON 한 줄과 LF를 써서 즉시 전송합니다. 앞선 답을 확인하기 전에 다음 작업을 만들지 않습니다. [작동 예제](../examples/external.py)의 로컬 응답 함수를 참조하세요.
3. `SOVIA.QA.RESULT`이면 완료입니다. 상태와 호출 비용은 final 폴더에서 확인하세요. CLI는 HOLD에서 1, 잘못된 입력은 2, 답을 받기 전에 EOF를 만나면 3으로 종료합니다. 표준 오류는 별도로 읽습니다.
4. 정상 중단 시 같은 명세와 실행 폴더로 재개하면 현재 요청을 다시 받습니다. 해당 요청의 응답을 이미 보관했다면 그 응답을 사용하세요. `--stream`을 빼고 `--answer 답변.json`으로 파일 교환을 이어갈 수도 있습니다. 외부 호출이 이미 실행됐는지 불확실하면 먼저 대상 측 기록과 상태를 대조하세요. 엔진은 다른 프로세스의 부작용이나 실제 소요 시간을 확인할 수 없습니다.

[예제 명세](../examples/external.json)는 file-v2를 선택해 reverse 필드의 동등성, 대조군 재사용과 재현 예산을 선언합니다. 결과가 시각이나 이전 호출에 따라 달라지면 재사용을 끄세요. 정수 입력 탐색에는 numeric_axes를 1로, cross_check를 true로 둘 수 있습니다. 쌍 비교가 필요 없으면 pairs를 null로 두고 reuse_controls를 false로 설정합니다. 모든 설정은 실행 전 고정합니다. 외부 명세 판정과 수정 사본 실행이 필요하면 신뢰된 Python Adapter를 사용하세요.

긴 시험에서 --stream은 연결마다 이전 기록을 한 번 다시 읽습니다. 대화 중에는 같은 실행 폴더를 다른 작성자나 검산기가 열지 못합니다. 마지막 결과를 받거나 연결을 닫은 다음 verify-run을 사용하세요. 한 건씩 별도로 프로세스를 실행하는 --answer는 매번 앞선 관측을 읽습니다. 외부 실행기가 답을 보낼 수 없으면 표준 입력을 닫아 대기를 끝내세요. 현 상태를 모르는 외부 작업은 자동으로 다시 실행하지 마세요.

## 고정 시험을 통과한 후보를 기존 관측으로 다시 검사하기

합성 정원 예제의 두 수정안 모두 원래 고정해 둔 세 사례를 통과합니다. quota-regression은 한 자리 요청만 새로 잘못 거절합니다. 같은 입력을 아래와 같이 대조합니다.

    python -B -m quality_engine campaign --request examples/quota-regression.json --out runs/regression --stop-after 59
    python -B -m quality_engine verify-run runs/regression
    python -B -m quality_engine campaign --out runs/regression --resume
    python -B -m quality_engine verify-run runs/regression
    python -B -m quality_engine campaign --request examples/quota-recheck.json --out runs/corrected

각각 총 102회입니다. 두 원본은 HOLD(종료 코드 1)를 유지합니다. final/report.json의 repair에서 fixed_status는 고정 시험 결과, recheck는 보강 대조, status는 두 대조를 반영한 최종 사본 상태입니다. 첫 번째는 HOLD, 두 번째는 VERIFIED_CANDIDATE입니다. recheck.cases의 위치와 같은 runs 항목에서 원래 관측의 입력 지문과 네 번의 대조 결과를 찾습니다. regression은 원래 명세에 맞던 입력을 수정 후 틀린 경우입니다. 이 합성 예제에서 해당 입력은 a만 true입니다.

Python API에서는 신뢰할 수 있는 결정적 원본과 동일 입력을 반복할 수 있을 때만 Candidate에 recheck=True를 지정합니다. 원본 입력·조합 탐색·수치 개입 상한 합계의 네 배를 고정 시험 외에 추가 예약합니다. 예제는 기준 한 건과 조합 16건을 합쳐 같은 행에서 완전히 같은 관측 한 건만 중복 제거합니다. 실제 추가 지출은 64회입니다. 앞선 시험이 실패했거나 미확인 관측이 있으면 보강 시험을 통과시키지 않습니다. 순서 시험·출력 쌍·다른 버전·탐색하지 않은 입력에는 적용하지 않습니다. 기본은 비활성입니다.

## 미리 아는 동등성 예외

Python API에서 한 필드가 전체 출력에 영향을 주지 않아야 하지만 미리 아는 업무상 예외가 있으면 아래처럼 선언할 수 있습니다.

    from quality_engine.equivalence import Equivalence

    relation = Equivalence(
        declared=("reverse",), infer=False, reserve=32,
        exceptions=(("reverse", (("promotional", True), ("count", 2))),),
    )

이 관계를 Adapter의 pairs에 넣습니다. promotional이 참이고 동시에 count가 정수 2인 문맥에서만 reverse 비교를 제외합니다. 다른 입력의 판정이나 탐색 순서는 바꾸지 않습니다. 명시한 필드마다 조건 묶음 한 개까지, 서로 다른 문맥 키 1~16개와 짧은 문자열·정수·참거짓·null만 허용합니다. 비교하는 필드 자체와 출력값은 조건에 넣을 수 없습니다. 1과 true는 구분합니다. 조건 변경은 새 계획입니다. 명세에 이 예외가 실제로 있는지 먼저 확인하세요.

예외로 빠진 완전한 입력 쌍은 pairs.exempt와 각 패널에 따로 집계합니다. 모두 예외이거나 필요한 응답이 없으면 일치로 확인할 수 없습니다. 제외된 문맥을 정상 대조로 재사용하지 않습니다. 기준 입력이 제외되면 발견한 두 점을 반복 확인하되 전역 최소성을 주장하지 않습니다. 조건부 관계만으로는 어느 쪽이 틀렸는지, 두 출력이 모두 같은 방식으로 틀렸는지 알 수 없습니다. 개별 출력에 대한 독립적인 정답 규칙은 별도로 등록하세요.

## 고정 시험의 관측 재사용과 반복 회귀 중단

결정적인 순수 실행기에서만 Python API의 Candidate에 recheck=True와 함께 reuse_fixed=True, stop_on_regression=True를 개별 지정할 수 있습니다. 네 개의 고정 검증 사본과 최악의 경우에 필요한 예약 예산은 유지합니다. 순서·주변 파일·이전 실행·시간·상태에 의존하는 실행기에는 쓰지 마세요.

- reuse_fixed는 같은 실행의 고정 시험과 관측 목록에 한 번씩만 있는 같은 입력에 한정합니다. 각 사본의 코드, 입력, 고정 항목, 장부 순서 및 출력 지문을 대조하고 원래 명세로 다시 판정합니다. 실행기 관측을 메모리에 최대 4,000,000바이트 보유합니다. 중복, 연결 불가나 보유 한도로 관측이 없으면 네 사본을 다시 호출합니다. 연결된 지문과 순서가 맞지 않으면 중단합니다. 새 출력 근거를 꾸며 넣지 않습니다.
- stop_on_regression은 한 입력의 원본과 수정본을 번갈아 두 번씩 확인합니다. 원래 통과했던 입력에 같은 회귀가 두 번 있고 원본이 일치할 때만 남은 입력을 보류합니다. recheck의 incomplete는 네 번 모두 판정하지 못한 입력 수, unreviewed는 남은 개별 대조 수입니다. 불일치 위치의 전수 목록이 필요하면 이 옵션을 끄세요. 전체가 끝나지 않으면 검증된 수정 후보가 될 수 없습니다.
- 이 두 옵션이 없는 기존 예제의 기본 동작은 유지합니다. 중단 후에는 같은 코드와 계획이 필요합니다. 조건부 동등성 예제는 다섯 품목을 모두 뒤집을 때의 할인은 예외로 두고 두 품목에서 잘못 더한 금액을 따로 찾습니다.

아래는 각각 90회, 74회, 75회에 원본이 보류되는 로컬 예제입니다. 처음 두 예제는 수정 사본 통과와 조기 보류를 대조합니다.

    python -B -m quality_engine campaign --request examples/quota-overlap.json --out runs/overlap
    python -B -m quality_engine campaign --request examples/quota-stop.json --out runs/stopped
    python -B -m quality_engine campaign --request examples/pair-except.json --out runs/discount

## 읽기와 쓰기가 겹친 두 작업 대조

[합성 SQLite 예제](../examples/ordered_writes.py)는 두 스레드가 각각 독립 연결을 열어 같은 수량에 2와 5를 더합니다. 초기량은 17입니다. 예제 안에서 새 메모리 공간을 만들고, 각 순서가 끝날 때 대기 중인 작업을 취소하고 스레드가 끝났는지 검사합니다. 연결을 닫기 전에 시작 상태와 같은지도 확인합니다. 사용자의 DB 경로나 임의 SQL을 받지 않습니다.

    python -B -m examples.ordered_writes runs/writes
    python -B -m quality_engine verify-run runs/writes/atomic
    python -B -m quality_engine verify-run runs/writes/stale
    python -B -m quality_engine verify-run runs/writes/double

새 출력 폴더를 지정하세요. 12회에서 중단을 요청하면 미리보기 5회와 첫 순서 4회까지 9회에서 멈춥니다. 이어 한 순서를 도중에 자르지 않고 재개합니다. 각 폴더의 final/report.html과 pause-9/report.html을 비교하세요.

|하위 폴더|같은 6개 순서의 결과|장부 합계|판정|
|---|---|---:|---|
|atomic|현재 수량에 증가분을 더해 모두 24|29|OBSERVED_PASS|
|stale|둘 다 17을 읽은 네 순서에서 늦게 쓴 쪽에 따라 19 또는 22|33|HOLD|
|double|두 작업의 증가량을 모두 두 배로 계산해 여섯 번 모두 31|33|HOLD|

오류를 찾은 두 가지 방식에서는 처음 실패한 순서를 4회로 다시 확인합니다. 6개 순서의 결과가 같아도 업무상 정답인지는 별도로 확인해야 합니다. 미리 명시한 최종 수량 24 기준을 제거하면 이 예제의 순서 판정은 UNASSESSED입니다.

같은 명령은 세 방식을 150회씩 교대 측정합니다. 바로 아래의 pairs.csv, traces.json, summary.csv에 별도 측정 결과가 있습니다. [검증한 자료](../experiments/QE14-003/summary.csv)와 비교할 때 컴퓨터마다 달라지는 시간과 메모리는 구분하세요. 두 스레드의 읽기 이후에 쓰기 신호를 순차로 보냅니다. SQLite의 공유 메모리 연결 지원이 필요합니다. 동시 쓰기 잠금 경쟁이나 여러 프로세스 사이의 복구 시험은 포함하지 않습니다.
