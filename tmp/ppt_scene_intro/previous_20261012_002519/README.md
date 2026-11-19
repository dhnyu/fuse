# 공간장면 정의·구성 — 발표용 임시 시각자료

- 목적/입력 요청: 석사학위청구논문발표 PPT에서 서울의 한 500 m × 500 m 공간장면과 이질적 지리정보 구성을 설명. **공식 논문 figure가 아닌 발표용 임시 figure**.
- 생성·검증 시각: 2026-10-12T00:20:15.212914+09:00 (Asia/Seoul).
- Fuse commit: `851efd0c94120ff250f34502fceba73a45080281`. 연구 코드·targets·원자료 변경 없음. 단일 CPU 작업, GPU 미사용.
- 사용한 장면은 **`scn_068144ef07b5a87228d748ab` 하나뿐**. 다른 장면 후보 검색·비교·선정 없음. 전체 인덱스에서는 이 ID의 행만 조회함.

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
   - 형상은 accepted SVG의 경로·점 좌표를 그대로 보존하고 색·선 굵기·점 기호 크기만 조정. POI 기호 크기는 표현용이며 실제 면적이 아님.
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

- **`figure_scene_study_area.png`**: 서울 전체 경계와 옅은 자치구 경계, 실제 지리적 크기의 500 m 관측창, 해당 창만 확대한 삽도. 주황색 연결선은 확대 위치를 설명하는 선이며 지리적 feature가 아님.
- **`figure_scene_example.png`**: 동일한 관측창의 토지피복 배경 위에 건물·도로·POI 표시. 오른쪽은 벡터 유형·개수와 같은 창의 토지피복·DEM 보조 패널.
- 두 PNG 모두 **3200 × 1800 px, 16:9, 흰 배경, 200 dpi**. 저장 경로: `/members/dhnyu/fuse/tmp/ppt_scene_intro/`.
- 재현 코드: `extract_boundaries.R`, `render_figures.py`.
- 보조 자료: `seoul_boundary.geojson`, `seoul_districts.geojson`, `scene_window.geojson` (EPSG:5186 좌표), `vectors.svg`, `vectors.png`, `selected_scene_rasters.npz`.
- 검증·로그: `spatial_validation.json`, `validation.json`, `render.log`.

표시 규칙: 토지피복은 공식 색상표를 class fraction으로 가중 혼합한 뒤 흰색 50%를 섞어 벡터의 가독성을 높였다. 범주를 합치거나 argmax로 바꾸지 않았다. 토지피복·DEM 셀은 nearest-neighbour로 표시했다. DEM은 **학습 통계로 표준화된 실제 입력의 장면 내 상대 명암**이며 어두울수록 높다. 절대 해발고도나 hillshade가 아니고, 새로운 지형을 생성하지 않았다. 래스터 패널의 셀 수는 모델의 scene-local grid이며 원본 센서 해상도가 아니다.

## 권장 PPT 배치

“공간장면의 정의와 구성” 슬라이드의 왼쪽에 A를 작게, 오른쪽에 B를 크게 배치하면 서울 내 위치에서 구성요소로 시선이 이어진다. 한 장에서 작아 보이면 A와 B를 연속 두 장으로 사용한다. 비율을 고정해 삽입하고, 제목은 PPT에서 별도로 붙인다. B의 토지피복·DEM 패널과 POI 점이 읽히는 크기를 유지한다.

## 검증과 판정

- PASS: 인덱스·summary·detail·LC metadata·원본 PT의 scene ID 모두 일치, 단일 scene만 시각화.
- PASS: summary/detail/LC 파일 해시가 인덱스와 일치하고, 원본 PT 해시가 metadata binding과 일치.
- PASS: 중심좌표 원본 PT와 summary 일치; **500 × 500 m, 250,000 m²**; 서울 전체 경계와 25개 자치구 확인.
- PASS: 건물 **90**, 도로 **20**, POI **51**, 총 **161**개. SVG 유형 순서와 원본 입력 유형 일치. 모든 vector 좌표가 500 m 창 안에 있으며 경로·점 좌표 변경 없음.
- PASS: 토지피복 유효 셀 **10,000/10,000**, DEM **289/289**. 토지피복 셀별 면적비율 합=1 (허용오차 2e-6).
- PASS: 읽은 원본 파일의 생성 전후 SHA-256 불변. PNG 크기·파일 존재·SHA-256 확인. 상세 해시는 `validation.json`.
- PASS: R parse, Python AST syntax 검사 및 실제 렌더 실행. 두 PNG를 육안으로 검토해 서울 전체 윤곽·확대 위치·개체 구분·래스터 표시를 확인.
- 제한: 연구 입력의 upstream 전국 acceptance를 재실행하지 않았고, 이번 작업에서 원자료 전체의 과학적 정확성을 재감사하지 않았다. targets 변경이 없어 tar_make/tar_validate/network 갱신은 해당 없음. 전체 범주 범례는 간결성을 위해 생략했다.
- 최종 판정: **발표용 임시 그림으로 사용 가능**. 공식 논문 figure나 정량 분석 결과로 취급하지 않는다.

## 재현

프로젝트 루트에서 최초 생성 시:

```bash
Rscript tmp/ppt_scene_intro/extract_boundaries.R
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python tmp/ppt_scene_intro/render_figures.py > tmp/ppt_scene_intro/render.log 2>&1
```

경계 추출 스크립트는 기존 helper를 덮어쓰지 않도록 중단한다. 이미 추출된 helper가 있으면 그림 스크립트만 다시 실행할 수 있다(이 폴더의 생성된 그림·검증 결과만 갱신). 입력 파일과 연구 데이터는 읽기 전용이다. 재현 시 Python `torch`, `numpy`, `matplotlib`, `Pillow`, R `sf`·`jsonlite`, `rsvg-convert`가 필요하다.
