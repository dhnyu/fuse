# 발표용 retrieval composite figures

생성: 2026-10-12T01:58:48.809018+09:00

입력 요청: 지정된 두 query의 실제 retrieval 결과를 왼쪽 큰 Query + 오른쪽 2행 3열로 정리한 발표용 PNG 2장. 논문 공식 figure가 아니다.

Git: `851efd0c94120ff250f34502fceba73a45080281` (기존 작업 파일은 수정하지 않음).

## 데이터와 코드

- Viewer: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_composite_c_e067ad37b57973b09f35349b`
- Accepted S10: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35`
- Embeddings: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35/embeddings/cmp_FM/vectors.npy`
- Gallery/acceptance/ranking manifests: S10 아래 `gallery_manifest.json`, `acceptance.json`, `rankings/cmp_FM/manifest.json`
- 현재 viewer의 `bands/cmp_FM/*.bin`과 `orders.json`에서 기존 rank 결과를 읽었다.
- 전체 percentile 지점은 band artifact에 모두 들어 있지 않으므로 accepted 9,000 × 256 float32 FM embedding으로 두 query만 전체 순위를 재구성했다. 모델 실행/재학습 없음.
- 지도: viewer `composite/layers/<scene_id>.json`의 SVG를 그대로 사용. summary의 행정동 위치 및 EPSG:5186 중심 좌표 사용.
- 모델: `cmp_FM`; checkpoint `p9ck_8ff9d205b9ff93e4d985ab06`; embedding manifest `s10_embeddings_f70b8dbb9eaf05657fca83d2`
- 재현 코드: `generate.py`, `style.css`. 실행: `python generate.py --output /tmp/ppt_retrieval_composites_new` (새 폴더 사용). Python numpy, threadpoolctl, playwright/Chromium, Pillow, 프로젝트 s10 모듈과 rsvg-convert 필요.

## 선택 규칙

논문 `sections/chapters/results/03-spatial-scene-retrieval.typ` 및 `04-methodology-training.typ`와 동일하게 L2-normalized FM scene embedding의 내적을 cosine으로 사용한다. float32 GEMV, cosine 내림차순, 정확한 동률은 scene ID 사전순이다. Standard는 query 자신만 제외; Non-local은 자신과 중심 거리 2,000 m 미만을 제외한다. 거리는 EPSG:5186 중심 간 Euclidean 거리이며 도로 이동거리가 아니다.

Non-local 후보 수 N에 대해 Upper/Middle/Lower/Bottom은 각각 **ceil(0.25N), ceil(0.50N), ceil(0.75N), N**의 1-based rank, 배열 index는 rank−1이다. 상위/중간/하위 10개 band에서 뽑는 기존 논문 figure와 별개의 발표용 선택이다. cosine 4자리, 거리는 1 km 미만 정수 m, 이상 소수 2자리 km. Query의 자기 유사도는 실제 내적이며 반올림하여 1.0000, 거리 0 m. 원정밀도 값은 JSON에 보존한다. 위치는 scene 중심이 속한 행정동(경계 2025-06-30), 도로명 주소가 아니다.

## 스타일 확인 및 반영

지정 URL https://reliable-president-increasing-munich.trycloudflare.com/ 을 Playwright Chromium으로 직접 열고 `reference_viewer.png`로 화면을 확인했다. 웹 검색 도구의 URL open은 실패했지만 실제 브라우저와 HTTP 연결은 성공했다. 공개 `config.json`과 로컬 viewer의 byte 일치를 확인했다. 흰 카드, 옅은 회녹색 배경과 구분선, 짙은 글자, role/ID/행정동/수치 배치를 반영했다. 지도는 Composite C의 토지피복 + soft hillshade + 건물/도로/POI SVG를 수정 없이 사용했다. 발표용으로 Query에 청록색 강조, 큰 글꼴과 2×3 결과 카드를 적용하고 조작 UI는 생략했다. 모든 지도는 500×500 m 전체 범위, 북쪽 위, 동일 레이어와 색상이다. Query는 화면에서만 더 크게 표시한다.

## scn_011c63b4ca6296d9f1765fa4

Viewer global index: 44; Non-local N=8848.

| Role | Scene ID | Rank (index) | Cosine (표시값) | 거리 (표시값) | 위치 |
|---|---|---:|---:|---:|---|
| Query | `scn_011c63b4ca6296d9f1765fa4` | self (None) | 0.999999821186 (1.0000) | 0.000000000 m (0 m) | 서울 노원구 · 상계3·4동 |
| Standard Rank 1 | `scn_e3ad0189ee8723053ae2c145` | 1 (0) | 0.946270287037 (0.9463) | 91.673698973 m (92 m) | 서울 노원구 · 상계3·4동 |
| Non-local Rank 1 | `scn_d34b2c44e2812fc16723728b` | 1 (0) | 0.666136264801 (0.6661) | 23231.113571976 m (23.23 km) | 서울 관악구 · 행운동 |
| Non-local Upper 25% | `scn_f48d3f2c49543328c23ee1bd` | 2212 (2211) | 0.136397257447 (0.1364) | 26058.918499237 m (26.06 km) | 서울 관악구 · 미성동 |
| Non-local Middle 50% | `scn_b0d647276540c0f7f4f39d70` | 4424 (4423) | 0.008145868778 (0.0081) | 11827.211280358 m (11.83 km) | 서울 성동구 · 마장동 |
| Non-local Lower 75% | `scn_175caeca3424c37f691e3d52` | 6636 (6635) | -0.112480208278 (-0.1125) | 26399.884204185 m (26.40 km) | 서울 강서구 · 방화1동 |
| Non-local Bottom 100% | `scn_573707815fd09329b1173ccf` | 8848 (8847) | -0.485522359610 (-0.4855) | 29654.513313425 m (29.65 km) | 서울 강서구 · 공항동 |


출력: `/members/dhnyu/fuse/tmp/ppt_retrieval_composites/query_scn_011c63b4ca6296d9f1765fa4_composite.png`


## scn_23e39be038a3bf0de6783dcd

Viewer global index: 1234; Non-local N=8814.

| Role | Scene ID | Rank (index) | Cosine (표시값) | 거리 (표시값) | 위치 |
|---|---|---:|---:|---:|---|
| Query | `scn_23e39be038a3bf0de6783dcd` | self (None) | 1.000000000000 (1.0000) | 0.000000000 m (0 m) | 서울 관악구 · 청룡동 |
| Standard Rank 1 | `scn_4358af031b62271ed5ee308b` | 1 (0) | 0.874800801277 (0.8748) | 65.373365863 m (65 m) | 서울 관악구 · 청룡동 |
| Non-local Rank 1 | `scn_4664f18b88ec3e5a04eb5822` | 1 (0) | 0.705535054207 (0.7055) | 8773.621960164 m (8.77 km) | 서울 강남구 · 역삼1동 |
| Non-local Upper 25% | `scn_02ff634143e5ae6ee706fe5a` | 2204 (2203) | 0.136206179857 (0.1362) | 2611.428116791 m (2.61 km) | 서울 관악구 · 대학동 |
| Non-local Middle 50% | `scn_b338fec04c1e6b2472b10d6a` | 4407 (4406) | 0.002751089633 (0.0028) | 12982.434955472 m (12.98 km) | 서울 양천구 · 신월3동 |
| Non-local Lower 75% | `scn_5b800665498386cc4a4a7975` | 6611 (6610) | -0.128058463335 (-0.1281) | 16472.486405063 m (16.47 km) | 서울 광진구 · 중곡4동 |
| Non-local Bottom 100% | `scn_f127b3ba0b9a812586f1d5ab` | 8814 (8813) | -0.551939725876 (-0.5519) | 11443.863530724 m (11.44 km) | 서울 마포구 · 상암동 |


출력: `/members/dhnyu/fuse/tmp/ppt_retrieval_composites/query_scn_23e39be038a3bf0de6783dcd_composite.png`


## 검증 및 산출물

- PASS: 두 query ID 및 viewer global index 일치.
- PASS: accepted lineage/embedding payload hash와 gallery 순서, 9,000 evaluation / EPSG:5186 확인.
- PASS: 각 query의 기존 standard/non-local 총 62개 band record에서 rank/ID/cosine/distance가 재구성 결과와 **정확히 일치**. Rank 1과 worst 포함.
- PASS: stable sort와 독립 lexsort 일치, percentile index·self 제외·2 km 제한 검증.
- PASS: 위치 중심과 gallery 중심 일치, 행정동 unique match. SVG hash/catalog 검증; 원본 SVG 그대로 저장.
- PASS: 이미지 2장 각 5120×2880 (16:9); 7개 카드, 오른쪽 동일 크기 2행 3열, 모든 지도 로드, 텍스트/카드 overflow 없음.
- PASS: 입력 파일 SHA-256 전후 불변. 전체 정밀도와 provenance는 `selection_metadata.json`, 검증은 `validation.json`.
- PNG 외에 각 composite HTML, `panels/`의 SVG/1600px PNG, 공개 URL 스크린샷 및 reference config, 코드/CSS를 보존했다.
- targets 변경 없음: tar_make/tar_validate/전체 pipeline 및 GPU 실행은 수행하지 않았으며 이 표시 작업에는 해당하지 않는다. 모든 산출물은 요청된 tmp 폴더에만 저장, commit/push 없음.
- 주의: 25/50/75%는 순위 위치이며 유사도 값의 quantile이나 정답률을 뜻하지 않는다. 공개 임시 URL은 향후 만료될 수 있다.

최종 판정: 데이터 및 레이아웃 자동 검증 PASS. 렌더링 결과의 직접 시각 검토는 `visual_review.md` 참고.

## 최종 직접 검토

두 최종 PNG와 공개 viewer 화면을 직접 열어 비교: PASS. `verify.py`의 독립 수치 검증과 HTML 표기 대조도 PASS (`independent_validation.json`). 초기 CSS 레이아웃 오류는 수정 완료. rsvg-convert의 비치명적 Fontconfig 초기화 경고가 있었으며 출력은 정상이다. 자세한 검토는 `visual_review.md`, 실행 기록은 `generation.log`와 `verification.log`.
