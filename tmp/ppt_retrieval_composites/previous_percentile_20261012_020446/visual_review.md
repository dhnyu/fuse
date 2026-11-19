# 최종 시각 검토 및 검증

- 실행 시각: 2026-10-12T02:00:07.759038+09:00
- 목적/입력 요청: 지정된 두 scene의 발표용 7-panel retrieval composite 생성 및 확인.
- 입력 데이터·Git·전체 scene ID/수치·선택 규칙: README.md 및 selection_metadata.json 참조.
- 공개 reference_viewer.png와 최종 composite PNG 두 장을 직접 열어 검토했다.
- 두 이미지 모두 왼쪽 큰 Query, 오른쪽 동일 크기 2행 3열, role/scene ID/행정동/유사도/거리 표시를 확인했다.
- 지도는 원본 Composite C SVG 그대로이며 동일 500 m 전체 프레임이다. Query만 표시 크기가 크다. 지도 크롭/레이어 변경 없음.
- 최종 typography/한글/정렬/지도 렌더링/메타데이터에 잘림이나 누락 없음.
- 초기 레이아웃 검증 2회 실패: 행 높이가 커지는 CSS grid 최소 크기와 Query 글꼴의 line box overflow를 수정했다. 최종 검증 모두 PASS.
- rsvg-convert가 `Fontconfig warning: using without calling FcInit()` 경고를 출력했다. 종료 코드는 0이며 모든 SVG/PNG와 Chromium composite 렌더링이 정상임을 직접 확인했다.
- 독립 verify.py: 실제 HTML에 렌더링된 14개 카드의 ID/role/위치/cosine/거리 문자열이 JSON과 정확히 일치.
- 원본 벡터의 float64 cosine과 기록된 float32 값의 최대 오차: 1.78813934215e-07 (< 1e-6).
- math.dist 거리 검증 허용오차 1e-9 m; 원본 SHA-256 불변; 출력 PNG SHA-256은 independent_validation.json 참조.
- 생성기와 검증기의 Python syntax 검사 PASS. targets 구조/연구 계산/학습 변경 없으므로 targets 검사 및 GPU 실행 미수행.
- 최종 판정: 두 composite 모두 PASS. 발표용 순위 대표점이며 통계적 대표 표본 또는 retrieval 정확도 그림으로 해석하지 않는다.
