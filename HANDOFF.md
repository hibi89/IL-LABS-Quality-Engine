# 다음 개발자를 위한 인계

2026-12-24 KST · 초기 구현 [fa901f3af888b429b838b3d42dcaebf70cd5a35e](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/fa901f3af888b429b838b3d42dcaebf70cd5a35e)

## 시작점

- [상태와 검증 범위](STATUS.md)를 읽고 [README](README.md)의 데모·SQLite 예제를 새 출력 폴더에서 재현합니다.
- 실행 순서는 `quality_engine/__main__.py` → `plan.py` → 로컬 어댑터 → `evaluate.py` → `report.py`입니다. 조합 선택은 `matrix.py`, 방향·모션 계산은 `math_tools.py`에 있습니다.
- 공개 예제는 실제 고객 규정이나 제품 실행 결과를 포함하지 않습니다. 앱별 어댑터는 외부 앱의 검증 경로에 둡니다. 저장소 사이에 자동 쓰기 경로는 없습니다.

## 다음 작업 후보

1. QE-08 · 기존 규정 조회 앱을 대상으로 [첫 파일럿](docs/INTEGRATION.md)을 읽기 전용으로 구성합니다. 브라우저 수집값과 수동 확인을 같은 판본에서 대조합니다. 앱 쪽 변경과 실제 연결은 별도 범위입니다.
2. QE-09 · Python 3.11과 Windows PowerShell에서 명령 재현, 한글 경로, 파일 잠금, HTML 좁은 화면과 키보드 사용성을 확인합니다.
3. QE-10 · 비용과 품질 비교를 위해 고유 결함, 오경보, 재발과 처리 시간을 동일한 기준으로 수집합니다. 실제 결과를 보기 전 판정을 자동으로 적용하지 않습니다.

원본 증거를 덮어쓰지 않습니다. 이전 입력이 불완전하면 새 폴더에 다시 수집합니다. 명세나 결과의 버전을 변경한 경우 [데이터 계약](docs/CONTRACT.md)을 함께 갱신합니다.

## QE-11 인계

사유 계약은 docs/CONTRACT.md와 tests/test_reasons.py 참조. 제품별 문구는 외부 어댑터에서 관리합니다. 미등록 문구를 자동 승인하지 않습니다.
