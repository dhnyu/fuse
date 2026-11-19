# 발표용 retrieval composite figures

생성: 2026-10-12T02:04:46.879337+09:00

입력 요청: 지정된 두 query의 실제 retrieval 결과를 왼쪽 큰 Query + 오른쪽 2행 3열로 정리한 발표용 PNG 2장. 논문 공식 figure가 아니다.

Git: `851efd0c94120ff250f34502fceba73a45080281` (기존 작업 파일은 수정하지 않음).

## 데이터와 코드

- Viewer: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_composite_c_e067ad37b57973b09f35349b`
- Accepted S10: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35`
- Embeddings: `/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35/embeddings/cmp_FM/vectors.npy`
- Gallery/acceptance/ranking manifests: S10 아래 `gallery_manifest.json`, `acceptance.json`, `rankings/cmp_FM/manifest.json`
- 현재 viewer의 `bands/cmp_FM/*.bin`과 `orders.json`에서 기존 rank 결과를 읽었다.
- cosine 등간격 대표 지점은 band artifact에 모두 들어 있지 않으므로 accepted 9,000 × 256 float32 FM embedding으로 두 query만 전체 순위를 재구성했다. 모델 실행/재학습 없음.
- 지도: viewer `composite/layers/<scene_id>.json`의 SVG를 그대로 사용. summary의 행정동 위치 및 EPSG:5186 중심 좌표 사용.
- 모델: `cmp_FM`; checkpoint `p9ck_8ff9d205b9ff93e4d985ab06`; embedding manifest `s10_embeddings_f70b8dbb9eaf05657fca83d2`
- 재현 코드: `generate.py`, `style.css`. 실행: `python generate.py --output /tmp/ppt_retrieval_composites_new` (새 폴더 사용). Python numpy, threadpoolctl, playwright/Chromium, Pillow, 프로젝트 s10 모듈과 rsvg-convert 필요.

## 선택 규칙

논문 `sections/chapters/results/03-spatial-scene-retrieval.typ` 및 `04-methodology-training.typ`와 동일하게 L2-normalized FM scene embedding의 내적을 cosine으로 사용한다. float32 GEMV, cosine 내림차순, 정확한 동률은 scene ID 사전순이다. Standard는 query 자신만 제외; Non-local은 자신과 중심 거리 2,000 m 미만을 제외한다. 거리는 EPSG:5186 중심 간 Euclidean 거리이며 도로 이동거리가 아니다.

사용자 수정 요청에 따라 순위 25/50/75% 선택을 철회했다. Non-local Rank 1의 cosine을 s_max, 최하위 cosine을 s_min이라 할 때 **t_k = s_max + k(s_min−s_max)/4 (k=1,2,3)**를 목표로 삼는다. 각 목표와 실제 cosine의 절대 차가 최소인 Non-local 후보를 선택한다. 오차 동률은 더 좋은 retrieval rank 우선, cosine 동률은 scene ID 사전순이다. 세 선택이 서로 다르고 rank 1/최하위 사이에 순서대로 놓이는지 검증한다. 카드의 Non-local Step 1/2/3은 이 내부 목표점이며 Worst는 최하위다. 실제 데이터가 이산적이므로 완벽한 등차 대신 가장 가까운 값을 사용한다. 상위/중간/하위 10개 band에서 뽑는 기존 논문 figure와 별개의 발표용 선택이다. cosine 4자리, 거리는 1 km 미만 정수 m, 이상 소수 2자리 km. Query의 자기 유사도는 실제 내적이며 반올림하여 1.0000, 거리 0 m. 원정밀도 값은 JSON에 보존한다. 위치는 scene 중심이 속한 행정동(경계 2025-06-30), 도로명 주소가 아니다.

## 스타일 확인 및 반영

지정 URL https://reliable-president-increasing-munich.trycloudflare.com/ 을 Playwright Chromium으로 직접 열고 `reference_viewer.png`로 화면을 확인했다. 웹 검색 도구의 URL open은 실패했지만 실제 브라우저와 HTTP 연결은 성공했다. 공개 `config.json`과 로컬 viewer의 byte 일치를 확인했다. 흰 카드, 옅은 회녹색 배경과 구분선, 짙은 글자, role/ID/행정동/수치 배치를 반영했다. 지도는 Composite C의 토지피복 + soft hillshade + 건물/도로/POI SVG를 수정 없이 사용했다. 발표용으로 Query에 청록색 강조, 큰 글꼴과 2×3 결과 카드를 적용하고 조작 UI는 생략했다. 모든 지도는 500×500 m 전체 범위, 북쪽 위, 동일 레이어와 색상이다. Query는 화면에서만 더 크게 표시한다.

## scn_011c63b4ca6296d9f1765fa4

Viewer global index: 44; Non-local N=8848.

| Role | Scene ID | Rank (index) | Cosine (표시값) | 거리 (표시값) | 위치 |
|---|---|---:|---:|---:|---|
| Query | `scn_011c63b4ca6296d9f1765fa4` | self (None) | 0.999999821186 (1.0000) | 0.000000000 m (0 m) | 서울 노원구 · 상계3·4동 |
| Standard Rank 1 | `scn_e3ad0189ee8723053ae2c145` | 1 (0) | 0.946270287037 (0.9463) | 91.673698973 m (92 m) | 서울 노원구 · 상계3·4동 |
| Non-local Rank 1 | `scn_d34b2c44e2812fc16723728b` | 1 (0) | 0.666136264801 (0.6661) | 23231.113571976 m (23.23 km) | 서울 관악구 · 행운동 |
| Non-local Step 1 | `scn_0bd226264df077e07a6abeb0` | 249 (248) | 0.378717213869 (0.3787) | 28008.135528277 m (28.01 km) | 서울 양천구 · 신정3동 |
| Non-local Step 2 | `scn_5f7c1e6515eb2f5b02e710ab` | 2889 (2888) | 0.090306833386 (0.0903) | 15751.602642062 m (15.75 km) | 서울 서대문구 · 천연동 |
| Non-local Step 3 | `scn_34afba2b1baa41027d305530` | 7811 (7810) | -0.197607874870 (-0.1976) | 16958.280606848 m (16.96 km) | 서울 강남구 · 압구정동 |
| Non-local Worst | `scn_573707815fd09329b1173ccf` | 8848 (8847) | -0.485522359610 (-0.4855) | 29654.513313425 m (29.65 km) | 서울 강서구 · 공항동 |


목표 cosine / 선택 cosine / 오차:
- Step 1: 0.378221609 / 0.378717214 / +0.000495605
- Step 2: 0.090306953 / 0.090306833 / -0.000000119
- Step 3: -0.197607704 / -0.197607875 / -0.000000171


출력: `/members/dhnyu/fuse/tmp/ppt_retrieval_composites/query_scn_011c63b4ca6296d9f1765fa4_composite.png`


## scn_23e39be038a3bf0de6783dcd

Viewer global index: 1234; Non-local N=8814.

| Role | Scene ID | Rank (index) | Cosine (표시값) | 거리 (표시값) | 위치 |
|---|---|---:|---:|---:|---|
| Query | `scn_23e39be038a3bf0de6783dcd` | self (None) | 1.000000000000 (1.0000) | 0.000000000 m (0 m) | 서울 관악구 · 청룡동 |
| Standard Rank 1 | `scn_4358af031b62271ed5ee308b` | 1 (0) | 0.874800801277 (0.8748) | 65.373365863 m (65 m) | 서울 관악구 · 청룡동 |
| Non-local Rank 1 | `scn_4664f18b88ec3e5a04eb5822` | 1 (0) | 0.705535054207 (0.7055) | 8773.621960164 m (8.77 km) | 서울 강남구 · 역삼1동 |
| Non-local Step 1 | `scn_1bd0b35cf4f665a193b4e05b` | 286 (285) | 0.391169011593 (0.3912) | 8624.916330532 m (8.62 km) | 서울 마포구 · 서교동 |
| Non-local Step 2 | `scn_3a05b41b9a652eae52322611` | 3119 (3118) | 0.076809361577 (0.0768) | 12914.434017623 m (12.91 km) | 서울 은평구 · 수색동 |
| Non-local Step 3 | `scn_bf9dbdc46d4f868b0b1f6262` | 7926 (7925) | -0.237592130899 (-0.2376) | 12685.167768779 m (12.69 km) | 서울 강남구 · 일원1동 |
| Non-local Worst | `scn_f127b3ba0b9a812586f1d5ab` | 8814 (8813) | -0.551939725876 (-0.5519) | 11443.863530724 m (11.44 km) | 서울 마포구 · 상암동 |


목표 cosine / 선택 cosine / 오차:
- Step 1: 0.391166359 / 0.391169012 / +0.000002652
- Step 2: 0.076797664 / 0.076809362 / +0.000011697
- Step 3: -0.237571031 / -0.237592131 / -0.000021100


출력: `/members/dhnyu/fuse/tmp/ppt_retrieval_composites/query_scn_23e39be038a3bf0de6783dcd_composite.png`


## 검증 및 산출물

- PASS: 두 query ID 및 viewer global index 일치.
- PASS: accepted lineage/embedding payload hash와 gallery 순서, 9,000 evaluation / EPSG:5186 확인.
- PASS: 각 query의 기존 standard/non-local 총 62개 band record에서 rank/ID/cosine/distance가 재구성 결과와 **정확히 일치**. Rank 1과 worst 포함.
- PASS: stable sort와 독립 lexsort 일치, cosine 목표점 최근접 선택·self 제외·2 km 제한 검증.
- PASS: 위치 중심과 gallery 중심 일치, 행정동 unique match. SVG hash/catalog 검증; 원본 SVG 그대로 저장.
- PASS: 이미지 2장 각 5120×2880 (16:9); 7개 카드, 오른쪽 동일 크기 2행 3열, 모든 지도 로드, 텍스트/카드 overflow 없음.
- PASS: 입력 파일 SHA-256 전후 불변. 전체 정밀도와 provenance는 `selection_metadata.json`, 검증은 `validation.json`.
- PNG 외에 각 composite HTML, `panels/`의 SVG/1600px PNG, 공개 URL 스크린샷 및 reference config, 코드/CSS를 보존했다.
- targets 변경 없음: tar_make/tar_validate/전체 pipeline 및 GPU 실행은 수행하지 않았으며 이 표시 작업에는 해당하지 않는다. 모든 산출물은 요청된 tmp 폴더에만 저장, commit/push 없음.
- 주의: Step 1/2/3은 cosine 범위의 등간격 목표점이며 순위 백분위나 정답률을 뜻하지 않는다. 공개 임시 URL은 향후 만료될 수 있다.

최종 판정: 데이터 및 레이아웃 자동 검증 PASS. 렌더링 결과의 직접 시각 검토는 `visual_review.md` 참고.

## 교체 및 최종 검토

기존 percentile 버전은 `previous_percentile_20261012_020446`에 보존했다. 최종 PNG 두 장 직접 검토 PASS. 독립 `verify.py`로 세 cosine 목표점에 대한 전체 Non-local 후보 최근접 선택과 표시값을 확인했다. Query/Standard Rank 1/Non-local Rank 1/Worst는 이전 결과와 일치한다. 비치명적 Fontconfig 경고 외 미해결 사항 없음. 상세: `visual_review.md`.
