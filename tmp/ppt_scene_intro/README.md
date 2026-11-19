# 공간장면 정의·구성 — 발표용 임시 시각자료

- 목적/입력 요청: 석사학위청구논문발표 PPT에서 서울의 한 500 m × 500 m 공간장면과 이질적 지리정보 구성을 설명. **공식 논문 figure가 아닌 발표용 임시 figure**.
- 생성·검증 시각: 2026-10-12T00:20:15.212914+09:00 (Asia/Seoul).
- Fuse commit: `851efd0c94120ff250f34502fceba73a45080281`. 연구 코드·targets·원자료 변경 없음. 단일 CPU 작업, GPU 미사용.
- 내부 구성을 확대하는 장면은 **`scn_068144ef07b5a87228d748ab` 하나뿐**. 추가 요청에 따라 서울 전체 지도에는 기존 훈련·검증·평가 장면 12,421개의 중심도 표시함. 다른 예시 장면 선정·비교·내부 데이터 추출 없음.

## 입력 데이터와 방법론

실제 연구에서 생성된 original-view 입력과 검증된 뷰어 geometry를 재사용했다. 원본 ZIP이나 outdated canonical 파일로부터 새 데이터셋을 생성하지 않았다.

1. 서울시/자치구 경계 (2025-06-30):
   - `/mnt/hdd002/dhnyu/fusedata/koreaadmin/bnd_sido_00_2025_2Q.shp` 및 sidecar 파일.
   - `/mnt/hdd002/dhnyu/fusedata/koreaadmin/bnd_sigungu_00_2025_2Q.shp` 및 sidecar 파일.
   - R `sf`로 서울시 코드 11과 서울 25개 자치구를 선택, EPSG:5186으로 변환.
2. 해당 장면의 실제 연구 입력:
   - `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35/original_inputs/scn_068144ef07b5a87228d748ab.pt`
   - original evaluation scene의 중심, 개체 유형, 22종 토지피복 면적비율(22 × 100 × 100), 표준화 DEM(17 × 17)을 사용.
3. 이미 관측창에 clipped된 건물·도로·POI 형상, 위치, 검증 해시:
   - `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b/summaries/scn_068144ef07b5a87228d748ab.json` (`svg`, `center`, `counts`, `location`).
   - `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b/details/scn_068144ef07b5a87228d748ab.json` (원본 입력과 geometry의 binding).
   - `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b/lc/scn_068144ef07b5a87228d748ab.json`, `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b/index.json`, `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b/palette.json`.
   - 형상은 accepted SVG의 경로·점 좌표를 그대로 보존하고 현재 공개 뷰어 Variant C의 SVG 형상과 스타일을 직접 재사용. POI 기호 크기는 표현용이며 실제 면적이 아님.
4. 확인한 최신 논문 본문 (기준 경로 `/members/dhnyu/dhnyu-masters-dissertation/template/sections/chapters/`):
   - `methodology/01-scene-construction.typ`: `def-spatial-scene`, 관측창 W, 중심 c, 변 길이 L_W 및 경계 clipping.
   - `methodology/05-scene-embedding.typ`: `eq:landcover-scene-cell-embedding`, 토지피복 면적비율 및 DEM scene-local grid.
   - `results/01-experimental-setup.typ`: 서울, EPSG:5186, 500 m × 500 m.

문서 차이: AGENTS.md에는 250 m stride 학습 lattice가 언급되지만 최신 논문 experimental setup은 공식 500 m 중심만 사용하는 비중첩 학습창을 명시한다. 이번 작업은 기존 평가 장면 하나만 시각화하며 학습 lattice를 생성·변경하지 않으므로 해당 차이에 대한 방법론 결정을 수행하지 않았다.

## 위치와 범위

- 서울특별시 **종로구 청운효자동** (연구 뷰어의 행정동 위치 결합 결과).
- 중심 경위도: **126.9708627880943° E, 37.59033017665717° N**.
- 중심 EPSG:5186: **(197426.635963181, 554530.078136319) m**.
- Extent EPSG:5186: xmin=197176.635963181, ymin=554280.078136319, xmax=197676.635963181, ymax=554780.078136319.
- 중심 ±250 m, 가로·세로 500 m, 면적 **250,000 m²**. 북쪽이 위, 축척 왜곡 없는 동일 비율. 서울 경계 안의 중심임을 `sf::st_within()`으로 확인.

## 그림과 출력 파일

- **`figure_scene_study_area.png`**: 서울 전체 경계와 옅은 자치구 경계, 전체 split 중심 점, 실제 지리적 크기의 500 m 관측창, 해당 창만 확대한 삽도. 주황색 연결선은 확대 위치를 설명하는 선이며 지리적 feature가 아님.
- **`figure_scene_example.png`**: 동일한 관측창의 토지피복 배경 위에 건물·도로·POI 표시. 오른쪽은 벡터 유형·개수와 같은 창의 토지피복·DEM 보조 패널.
- 두 PNG 모두 **3200 × 1800 px, 16:9, 흰 배경, 200 dpi**. 저장 경로: `/members/dhnyu/fuse/tmp/ppt_scene_intro/`.
- 재현 코드: `extract_boundaries.R`, `extract_centers.R`, `render_figures.py`.
- 보조 자료: `seoul_boundary.geojson`, `seoul_districts.geojson`, `scene_window.geojson` (EPSG:5186 좌표), `viewer_scene.svg`, `viewer_scene.png`, `scene_centers.csv`, `selected_scene_rasters.npz`. 이전 스타일의 `vectors.svg`/`vectors.png`는 보존되어 있으나 현재 렌더에는 사용하지 않음.
- 검증·로그: `spatial_validation.json`, `centers_validation.json`, `reference_validation.json`, `reference_config.json`, `validation.json`, `extract_centers.log`, `render.log`.

표시 규칙: 장면 지도는 공개 뷰어의 **Variant C** SVG를 직접 재사용하며 출력 크기만 1800 × 1800으로 변경했다. 흰색 50% 혼합을 제거하고 공식 토지피복 색상, soft DEM relief, 건물 윤곽, 흰 halo가 있는 도로, POI 스타일을 그대로 유지했다. 원 SVG의 북쪽 표시도 보존했다. 브라우저와 rsvg 렌더러의 안티앨리어싱 차이는 있을 수 있다.

보조 DEM 패널은 이전과 동일하게 학습 통계로 표준화된 실제 입력의 장면 내 상대 명암이며 어두울수록 높다. 절대 해발고도 표시는 아니다. 지도 배경의 Variant C relief는 기존 뷰어의 시각화용 음영(표준화 DEM에 display gain 100 m/unit, soft blend 25%)이며 정량 slope나 새 지형 데이터가 아니다. 래스터 패널의 셀 수는 scene-local grid이며 원본 센서 해상도가 아니다.

## 권장 PPT 배치

“공간장면의 정의와 구성” 슬라이드의 왼쪽에 A를 작게, 오른쪽에 B를 크게 배치하면 서울 내 위치에서 구성요소로 시선이 이어진다. 한 장에서 작아 보이면 A와 B를 연속 두 장으로 사용한다. 비율을 고정해 삽입하고, 제목은 PPT에서 별도로 붙인다. B의 토지피복·DEM 패널과 POI 점이 읽히는 크기를 유지한다.

## 검증과 판정

- PASS: 인덱스·summary·detail·LC metadata·원본 PT의 scene ID 모두 일치, 상세 예시는 단일 scene만 사용; 전체 중심 점은 사용자의 추가 요청 범위.
- PASS: summary/detail/LC 파일 해시가 인덱스와 일치하고, 원본 PT 해시가 metadata binding과 일치.
- PASS: 중심좌표 원본 PT와 summary 일치; **500 × 500 m, 250,000 m²**; 서울 전체 경계와 25개 자치구 확인.
- PASS: 건물 **90**, 도로 **20**, POI **51**, 총 **161**개. SVG 유형 순서와 원본 입력 유형 일치. 모든 vector 좌표가 500 m 창 안에 있으며 경로·점 좌표 변경 없음.
- PASS: 토지피복 유효 셀 **10,000/10,000**, DEM **289/289**. 토지피복 셀별 면적비율 합=1 (허용오차 2e-6).
- PASS: 읽은 원본 파일의 생성 전후 SHA-256 불변. PNG 크기·파일 존재·SHA-256 확인. 공개 URL의 config/layer bytes와 로컬 asset 일치, catalog의 layer SHA-256 일치, 원본 형상과 뷰어 SVG geometry 일치 확인. 상세 해시는 `validation.json`.
- PASS: R parse, Python AST syntax 검사 및 실제 렌더 실행. 두 PNG를 육안으로 검토해 서울 전체 윤곽·확대 위치·개체 구분·래스터 표시를 확인.
- 제한: 연구 입력의 upstream 전국 acceptance를 재실행하지 않았고, 이번 작업에서 원자료 전체의 과학적 정확성을 재감사하지 않았다. targets 변경이 없어 tar_make/tar_validate/network 갱신은 해당 없음. 전체 범주 범례는 간결성을 위해 생략했다.
- 최종 판정: **발표용 임시 그림으로 사용 가능**. 공식 논문 figure나 정량 분석 결과로 취급하지 않는다.

## 재현

프로젝트 루트에서 최초 생성 시:

```bash
Rscript tmp/ppt_scene_intro/extract_boundaries.R
Rscript tmp/ppt_scene_intro/extract_centers.R
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python tmp/ppt_scene_intro/render_figures.py > tmp/ppt_scene_intro/render.log 2>&1
```

경계 추출 스크립트는 기존 helper를 덮어쓰지 않도록 중단한다. 이미 추출된 helper가 있으면 그림 스크립트만 다시 실행할 수 있다(이 폴더의 생성된 그림·검증 결과만 갱신). 입력 파일과 연구 데이터는 읽기 전용이다. 재현 시 Python `torch`, `numpy`, `matplotlib`, `Pillow`, R `sf`·`arrow`·`jsonlite`, `rsvg-convert`, 공개 뷰어 접속가 필요하다.

## 스타일·전체 중심 점 추가 수정

- 수정 요청: 공개 뷰어와 동일한 진한 스타일, 훈련·검증·평가 장면 위치를 작은 고투명도 점으로 추가.
- 수정·검증 시각: 2026-10-12T00:26:52.788199+09:00 (Asia/Seoul).
- 기준 뷰어: https://reliable-president-increasing-munich.trycloudflare.com
- SVG source: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_composite_c_e067ad37b57973b09f35349b/composite/layers/scn_068144ef07b5a87228d748ab.json`.
- 고정된 연구 scene index: `/mnt/hdd002/dhnyu/fusedata/scene_data/reduced/index/rsi_55ccb6d830dac6767b822f16/spatial_scene_index.parquet`.
- 인덱스 SHA-256: `0ff1357c101ff154ee8a1b7f4c9d655050d5d03796f0c40edc614b07fbfcfe23`; 프로젝트 lock과 일치.
- 중심 점: **훈련 2,421개(파랑 #2166ac), 검증 1,000개(주황 #d78a18), 평가 9,000개(보라 #8654a0)**. 점 면적 1.1 pt², alpha 0.60 = **투명도 40%**, 테두리 없음. 범례 기호는 구분을 위해 alpha 0.7 사용.
- 전체 12,421개 ID 중복 없음, EPSG:5186, 500m window, 서울 경계 내 중심 위치를 R `sf`로 검증. 선택 장면은 evaluation에 속하며 인덱스 중심과 원본 PT 중심이 일치.
- 선택 장면의 주황색 사각형은 중심 점 위에 표시하여 강조. 모든 split의 점을 시각화하며 일부는 사각형 또는 겹친 점에 가려질 수 있음.
- 이전 결과는 `previous_20261012_002519/`에 보존. 원자료·연구 코드·targets·뷰어 서비스는 변경하지 않음.
- 초기 렌더에서 불투명 SVG가 RGB PNG로 출력되어 RGBA shape assertion이 실패했으며, RGBA 변환으로 수정한 뒤 재실행 성공. 최종 syntax/공간 검증/해시 검증/렌더/육안 검토 PASS.

## 중심 점 투명도 조정

- 요청: 지도 점 투명도 40%. alpha=0.60(불투명도 60%) 적용.
- 시각: 2026-10-12T00:29:30.915781+09:00
- 위치·색·점 크기 유지. 렌더 및 최종 PNG 해시 확인 PASS. 장면 확대 PNG는 이전 버전과 바이트 동일.
- 이전 버전: `previous_20261012_002927/`.
