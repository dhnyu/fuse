# Cosine 등간격 교체 검토

실행 시각: 2026-10-12T02:05:38.543404+09:00

목적 / 입력 프롬프트: 25/50/75% 순위 선택을 철회하고 Non-local rank 1과 최하위 cosine 사이를 4등분한 세 목표점에 가장 가까운 실제 scene으로 교체.

입력 artifact 및 Git: selection_metadata.json과 README.md 참조.

검사: Python syntax, 기존 62개/query ranking record 일치, 독립 전체 후보 최근접 검색, 거리 및 float64 cosine 대조, HTML 문자열 대조, PNG 규격과 카드 overflow 검사. 모두 PASS.

최종 두 PNG를 직접 열어 지도, 한글 위치, 새 Step 1/2/3 라벨, cosine/거리와 정렬을 확인했다. Query/Standard Rank 1/Non-local Rank 1/Worst의 scene ID, 수치 및 지도 hash가 이전 버전과 동일하다. 내부 세 scene만 교체되었다. 출력은 5120×2880이다.

기존 버전은 previous_percentile_20261012_020446/ 에 보존했다. 새 결과는 원래 PNG 경로에 저장했다.

경고: rsvg-convert의 비치명적 Fontconfig 초기화 경고가 있으나 이미지 렌더링은 정상이다. 등간격 목표에 정확히 일치하는 scene이 없을 수 있어 실제 cosine의 최근접 값을 사용한다. 각 목표/실제/오차는 README에 기록했다. targets/GPU 검사는 대상 변경이 없어 수행하지 않았다.

최종 판정: PASS.
