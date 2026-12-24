# 연구 기록 · 2026-12-25 KST

## 연구 질문과 선택

고정된 초기 비교가 작은 예산에서 일반 탐색의 기회를 빼앗는지 확인했다. 180회에서는 비교를 생략하면 9의 손실이 사라졌지만 나머지 예산에서 7을 꾸준히 넘지 못했다. 입력 형식이 비슷해도 업무의 의미와 오류 위치가 비슷하다는 보장은 없다. 7을 기본 정책으로 유지하고 나머지는 가설에 맞을 때만 선택한다.

[실험 원장](EXPERIMENT_REGISTRY.md)은 가설·절차·실패·시드와 해석을, [현재 상태](STATUS.md)는 지원 범위와 남은 위험을, [검증 기록](docs/VALIDATION.md)은 마지막 판본의 재현 절차를 담는다. 아래 링크는 변경을 포함하는 구현 커밋이다. 개별 측정에는 원장의 고정한 사본과 해석 범위를 적용한다. 제품별 이력은 소유자 전용 위치에 분리한다.

## 변경 이력

|구현|실험 또는 단계|변경과 확인 범위|
|---|---|---|
|[23e1f0b](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/23e1f0b7d7ae5f9aafe392ab89870c1610ad9071)|QE10-001|두 정책의 순차 비교와 관측 공유|
|[29bb9de](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/29bb9de8904b2fd72827b71f446de50923b7f8b8)|QE11-001~002|전환 시점·비용·탐색 편향 대조|
|[f647c58](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/f647c583bee558011ffd77debc550ef7dec6e94a)|QE15-001|6축과 10축 투영·조합 및 제거 대조|
|[5eeae60](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/5eeae606a998780ae5eb847f9b643cb22ed69fbd)|QE12~14-001|의존관계, 반례 시험과 제어된 시계|
|[8dc14f7](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/8dc14f7678922a6e4c23d07ef78d185cc9dde796)|QE15-002, 16~18|다중 신호 구별, 원인 축소, 보정과 초기 이력|
|[8399c9d](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/8399c9d5de7c22bfc7804baa00fb608e8cd19839)|QE15-003, 19-001|단일 원인 가정의 반례와 수정 사본 검증|
|[8d10af6](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/8d10af6481c0344c794a7c9f8b78d9089c7c2204)|QE20-001|CLI·장부·정지 복원·SOVIA 통합|
|[6fee551](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/6fee5510c8e1298ca9efd94494752a2ffb3d7ee2)|QE18-002|전이 요약 v2, 계보 필터와 감쇠|
|[1aa5a33](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/1aa5a33a034dfee7251b8717fb418931a19fa03b)|QE20-002|외부 요청·응답 파일 교환|
|[d9aa4d7](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/d9aa4d70b3539af04db611d57700bb4ac5856faa)|QE15-004|정확 단일 조건의 예산과 발견 블록 후순위 배치|
|[2640b1b](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/2640b1ba43b4560759819ba87d2cfb2a728ad133)|QE20-003|재생 시 사본 손상 및 장부 불일치 유지|
|[44aa27a](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/44aa27a2c347999ea5760edbdd223a659238a651)|QE13-002, 20-004|수치 반례 개입과 무경고 오류 재현|
|[216fa00](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/216fa0059202d8ae652c590898e3083779621f3c)|QE13-003|세 묶음 교차 검증과 편향 대조|
|[4edef56](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/4edef56c4bb1d88673f13207e13e42de18ce76a1)|QE14-002|원자적 순서 복원 및 전체 이벤트 비용|
|[c391f12](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/c391f12eb401692fa40c350fa711cf29ac0d8dde)|QE15-005|정확 단일 조건의 도달 비용 상한과 소규모 동적 계획 대조|
|[75a5098](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/75a5098f45205f447de857af6f16a813e1eb5d78)|QE11-003|호출 전환 비용과 예외 관측 후 묶음 해제|
|[a71c511](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/a71c5114bbbe175ff4a871fe41bfac425276d9be)|QE11-004|예약한 관측 순서와 미사용 비용 회수|
|[2c6c7b9](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/2c6c7b9c8417e73a8723263d06a489a2f2060c61)|QE17-005|독립 정상 대조와 위험 제한의 손실|
|[76869da](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/76869dac47fd88c36095e338a15c9eb6fd5aa671)|QE12-002|변경 전후 영향 그래프 분리|
|[6c14973](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/6c14973cc0ed0442814053a8a4dfc1e8527acd01)|QE20-005|장부 검산과 정확 조건 비용 추정 CLI|
|[438e51d](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/438e51daf9c147ea532718cfebe90155384d049f)|QE19-002|발견한 원본 실패와 사본 트리거 직접 대조|
|[2a0a77a](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/2a0a77a82712bd3da239a679ff1aa2968f65d1b9)|QE16-004|명세 위반별 별도 최소 사례와 미실행 사유|
|[af4f14e](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/af4f14eb4539b443d5c045db487f7001480c502c)|QE15-007|순환 조합과 순차 집중의 희소 분포 손실|
|[1cc676e](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/1cc676e00960be757a4736d09b56ede895e31c9a)|QE15-008|일부 이웃 대조와 집중 중단|
|[c07b119](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/c07b119dee3ca8c56a08842bb0b54c45d39b7ce1)|QE15-009|한 비트 이웃 전수 대조와 희소 반례|
|[aa69391](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/aa69391693f53f101f2837ef4fd267b7f4f579c5)|QE17-006, 20-006|보정 점수와 개별 판정의 사후 대조|
|[5092f66](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/5092f663d0c6292da54dd5c16587405ccde711d4)|QE13-004, 16-005, 20-007|동등성 관계의 선언·추정과 쌍 문맥 축소|
|[a07eb25](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/a07eb2556729cd92bd5146b1513339a858560496)|QE16-006|동일 실행의 결정적 음성 대조만 선택적으로 재사용|
|[bbf0afc](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/bbf0afcf82f5928381811cc3c4b866162c03c35f)|QE12-003|모듈 값의 변화와 전역 참조 연결|
|[c74d868](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/c74d86877e82f1a77e2938174a83cb85da026eb2)|QE20-008|외부 file-v2와 표준 입출력의 프로세스 비용|
|[24fa77a](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/24fa77a64bf8c6ae0b3bdcf185a0288c666f5730)|QE20-009|한 연결 안에서 계획과 앞선 관측의 반복 재생 제거|
|[75a685a](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/75a685a63e9c1e6fe61974e98a9951e5ee410941)|QE19-003|고정 스위트에 없는 관측점의 수정 후 회귀 확인|
|[3860c5b](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/3860c5bef9beb379e4d0a821a0e51b4e4127c3a0)|문서|공개 연동 예제를 기능명으로 정리|
|[3597d17](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/3597d17e0c79470eff455b194863e99238f8b297)|사전등록|대조 위치, 정상 예외, 검증 비용의 수용 기준 고정|
|[b0f0326](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/b0f0326835a0b5f63e4dda12f0165725fd662925)|QE15-010|한 블록의 첫 실패에서 가까운 점, 임의 점, 반대 점과 회수 대조|
|[3377158](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/3377158ef18c474c627b5c7750c8d7128092910f)|QE15-010|42,000개 짝 지표 및 단일 오류의 기각 근거 보존|
|[7c2eed9](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/7c2eed9a4f71a569cb980f14ba384c72b5f2a185)|QE13-005|사전에 고정한 입력 예외와 공통 편향 반증|
|[9e5e3ee](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/9e5e3eebe90eac7f667a391fb9fb6702cf75a906)|QE19-004|고정 관측 재사용과 반복 회귀의 조기 보류, 이후 두 실험 사전등록|
|[65ce9ae](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/65ce9ae4b3ae1cec900b519e8e19e3cbe5a79678)|QE17-007, 15-011|판정한 정상 사례에서의 오탐 제한과 희소 오류의 제한적 재탐색|
|[a96a25c](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/a96a25cc96286ec71f4def5ffe45cd5144eaf5b8)|자료 번호|기존 점수 통합과 겹친 후속 실험 번호를 정정. 원자료와 요약 수치 동일|
|[6936672](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/693667238e7aff9e5c95006f1375066cc579cd42)|문서|회귀 범위와 선택 기능, 인계 및 운영 한계 정리|
|[63bd10b](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/63bd10bb08772be3ff84a41270a8f68224263053)|QE14-003|두 작업의 SQLite 순서와 수기 합계 대조 사전등록|
|[68bc35d](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/68bc35dbea7a43351e3aca6da489d712ee7a57e7)|QE14-003|두 독립 연결의 읽기·쓰기 경계 제어와 여섯 회귀검사|
|[67d0fc4](https://github.com/hibi89/IL-LABS-Quality-Engine/commit/67d0fc40d7ccca631626c003cebcc54d9f73c48a)|QE14-003|450개 측정과 대표 18개 순서, 지문 및 집계 검산|
