# QE 경로 검사

단일 흐름, 이진 축 2~8개, 오프라인 기록 또는 신뢰하는 로컬 어댑터에 적용한다. [V3](V3.md)의 필수 사례와 승인된 회귀 은행은 유지한다. ML과 네트워크 연결은 필요 없다.

## PowerShell 재현

설치본 루트에서 시작한다. 매회 새 출력 이름을 쓴다.

```powershell
python -m quality_engine.routes init --out parcel
python -m quality_engine.routes plan parcel/request.json --out proposal.json
python -m quality_engine.routes audit parcel/request.json proposal.json
$a = @('parcel/request.json','proposal.json','--project','parcel/project.json','--oracle','parcel/oracle.json','--before','parcel/clean.json','--candidate','parcel/duplicate.json','--calls','64')
$p = python -m quality_engine.routes preflight @a | ConvertFrom-Json
if (!$p.fits) { throw 'Budget' }
python -m quality_engine.routes run @a --expect-scope $p.scope --out evidence
python -m quality_engine.routes verify evidence --expect-scope $p.scope
python -m quality_engine.routes summary evidence --expect-scope $p.scope
```

중복 처리 예제는 HOLD(1)이다. 정상 PASS(0), 관찰 불충분 INCOMPLETE(3), 잘못된 계약이나 증거(2)를 구별한다. verify의 0은 재계산 성공만 뜻한다. 실행 전 scope와 소스 버전을 별도 보관한다. 기록 재생은 새 제품 실행이 아니다. 배포 승인은 별도다.

## 실제 연결

- V3 spec의 fields에 route를 추가하고 spec_id를 갱신한다. 업무 규칙은 별도 승인 자료에서 만든다. V3 사례 ID별로 기준판을 두 번 관찰하고 각 관찰에서 사건명 목록 events와 정수 개수 사전 counts만 전달한다. 예를 들어 자료 조회 직후 문서 수를 센다. 정답과 후보판 실패 정보는 계획에 쓰지 않는다.
- 아래 예시에서 callback은 query/read 시 (사건 목록, 개수 사전, 업무 측정값 사전)을 반환하고 다른 작업은 V3 규약을 따른다. 실행마다 실제 관찰값을 넘긴다. tests/test_route_catalog.py에 완전한 테스트가 있다.

```python
from quality_engine import routes
c = routes.Catalog(spec, samples)
req = c.request(budget=12)
offer = routes.plan(req)
rules = c.rules(business_rules)
targets = [c.target("candidate", adapter_version, callback)]
args = req, offer, spec, rules, targets
p = routes.preflight(*args, calls=128)
if p["fits"]:
    routes.run(*args, "fresh", calls=128, expect_scope=p["scope"])
    routes.verify("fresh", expect_scope=p["scope"])
```

- 기준판의 준비 비용은 유효 입력 수의 두 배다. 사건은 1~64개, 개수 항목은 최대 16개다. 없음·하나·복수로 구분하며 두 관찰이 다르거나 누락되면 계획을 거부한다. 처음 보는 서명은 -1이다. 같은 구간 내 변화는 업무 규칙이 따로 검출해야 한다. 기준판 자체의 오류와 부정확한 센서는 자동 교정되지 않는다. 식별자는 인증 서명이 아니다.
- 직접 작성하는 request는 마스크 순서(첫 축이 최하위 비트)의 routes 배열에 불가능한 입력만 null로 표시한다. required는 경로 번호, fixed는 입력 번호다. suite는 고정 입력의 쌍을 인정하고 probes는 추가 입력만으로 쌍을 요구한다. 예산은 추가 행 수다. 최소성은 이 계약에만 해당하며 실제 호출 수는 preflight에서 확인한다.
- READY는 충족, SHORT는 부족 증명, UNKNOWN은 탐색 한도에서 미결이다. 후자 둘의 계획 종료 코드는 3이다. minimum이 없으면 최소성 미확정이다. audit은 계획 재생과 독립 집합 재계산을 한다. 경로 변화만으로 업무 결함을 확정하지 않는다. 누락과 업무 규칙 실패를 따로 확인한다.
- 같은 보류 결과를 만드는 여러 차단 조건이 있으면 request의 선택 필드 isolate에 해당 축 이름을 지정한다. 예를 들어 ["expired", "paused"]를 지정하면 두 조건이 모두 참인 행은 입력 쌍에는 기여하지만 경로 증거로 인정하지 않는다. 지정 축에서 참이 최대 하나인 관찰로 각 필수 경로를 확인한다. 조건마다 관찰할 수 있는 경로 코드를 별도로 정의해야 한다. 단독 관찰이 불가능한 필수 경로가 있으면 계약을 거부한다. 이 검사는 모든 조건의 독립 효과를 보증하지 않는다.
