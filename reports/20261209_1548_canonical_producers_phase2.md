# FUSE Phase 2 — Producer 구현 및 검증

- 생성 시각: 2026-12-09T15:48:21.975071+09:00
- 최종 상태: **PARTIAL**
- 범위: 실제 producer 구현, 제한된 raw/prepared pilot, scientific regression, cache/resume 검증 및 확인된 중복 제거
- Branch: `refactor/targets-pipeline-20261209`; 구현 commits: `fe9bcc0`, `197813b`, `acfc4f3`, `8acf3bf`, `ad21a50`
- Baseline: `94081aac4af8c3542cef9675dadc331fe77645d4`; Phase 1: `7bab0a4`
- Scientific reference: `~/dhnyu-masters-dissertation`, 확인한 HEAD `886bc412db8f4046bcc3e4b912e4e4d6f3e7144c`

## 실제 구현

`_targets.R` 하나에서 profile로 실행 경로를 선택한다. 기본 `thesis`는 검증된 기존 checkpoint/embedding 채택과 retrieval만 수행한다. GPU training smoke와 inference regression은 `validation`으로 분리했다. 원본 생성과 학습은 명시적인 `raw-pilot`, `augmentation-pilot`, `train`, `resume`, `descriptors`에서만 실행한다. `scripts/run_pipeline.R`이 profile별 외부 store와 config 선택을 제공한다.

| Profile | 실제 범위 | Target/edge 수 |
|---|---|---|
| thesis/adopt | 기존 10개 모델 채택, Standard/Non-local retrieval | 12 / 21 |
| raw-pilot | 원본 변환, 도로 장면 생성 | 10 / 11 |
| augmentation-pilot | 원본 P3에서 새 view 생성 | 8 / 8 |
| train/resume | fresh 학습·선택·추론·retrieval·diagnostic 출력 | 17 / 27 |
| descriptors | 원본 관측자료의 22개 descriptor 재생성 | 8 / 8 |
| validation | 명시적 회귀·GPU smoke 검사 | 17 / 32 |

### Geographic producer

기존 `scripts/preprocess/02_road.R --mode=smoke`를 그대로 호출하여 실제 `ITS_nodelink_20260612.zip`에서 link 100개 및 제한된 관련 테이블을 변환했다. 출력·staging·QC는 별도 namespace로 격리했다. 원본 값/CRS 보존 변환과 연구용 EPSG:5186 변환을 분리했다.

도로 중심에서 500m window 3개를 만들고 기존 `square_footprints`, `clip_geometry_by_scene`, bbox-center 함수를 사용해 clipping, 원본 속성, 상대위치 및 길이를 RDS에 저장했다. 동일 원본을 직접 GEOS intersection한 결과와 3개 관측 geometry WKB가 정확히 일치했다. 250m로 변경했을 때 scene만 재생성되고 raw 변환은 재사용됐다.

**이 raw 결과는 도로만 포함하는 technical fixture다.** 원본 link/node 각 100개 제한 때문에 topology가 완전하지 않다. 공식 lattice, 연구용 split, B/P/LC/DEM, Fourier·관계·환경 feature 및 P3/model-ready serialization을 갖춘 새 연구 dataset으로 표시하지 않는다. 다른 원본 converter는 보존했으나 이번 실행에서 검증한 raw source는 도로뿐이다.

### Augmentation producer

기존 P4 kernel과 training-derived resources를 재사용하여 실제 P3 장면 2개에서 view 2개씩, 총 4개를 새로 생성했다. 11개 typed Parquet와 receipt를 file target으로 추적한다. 동일 seed 재생성, schema 및 kernel invariant 검사를 통과했다. Main/weak profile 변경에 따른 실제 새 bank 생성 및 누락 payload 복구도 검증했다.

기존 main master bank의 동일 scene/view와 비교한 **11개 table, 27,228행의 decoded 값이 모두 정확히 일치**했다. Geometry WKB, removal/absorption, attribute, raster, context, relation delta와 topology가 포함된다. 압축·파일 레이아웃의 byte identity를 주장하는 검사는 아니다. 자원 초기화도 기존 P4 worker initializer를 재사용한다.

### Fresh training/resume와 추론

공통 trainer는 기존 모델 factory, `update`, contrastive objective, validation 및 selection 함수를 재사용한다. 새로운 reconstruction/information-preservation objective는 추가하지 않았다. `train`은 fresh initialization, `resume`은 동일 identity의 epoch-boundary 상태 복원이다. 완료된 selected receipt는 binding과 실제 checkpoint SHA-256을 검증하고 재사용한다. 미완료 상태에서 train을 다시 지정하면 명시적 resume을 요구한다.

Binding은 prepared manifest/split identity, effective model, training 설정과 seed, 관련 source, 환경 및 schema를 포함한다. Git commit/dirty 상태와 실행 시도도 기록한다. 변경된 설정은 별도 root로 분리한다. 지원하지 않는 key/모델 설정은 오류로 처리한다. 현재 공통 update 경로는 d=256, GPU 2개, global batch 32에 고정되어 있으며 임의의 pooling/batch/dimension 구현을 추가하지 않았다.

실제 prepared-data pilot은 **2 epoch × 2 update**, validation original 16개를 사용했다. 이 pilot은 validation interval을 1로 명시한다. 정식 interval 기본값은 5이며, 작은 budget 마지막 epoch에도 selection을 위한 validation을 수행한다. Scheduler/EMA/queue/negative filtering은 기존 kernel이다. 제한된 학습 budget을 논문 성능 재현으로 해석하지 않는다.

새로 선택한 checkpoint로 **original evaluation 장면 6개의 pre-projection, normalized embedding**을 생성했다. 별도 validation-original 추론도 지원한다. Standard 및 설정 기반 Non-local retrieval, diagnostic CSV/PNG/HTML을 연결했다. 이 HTML은 기존 Inspector service나 native bundle이 아니다.

### Descriptor producer와 authority 정리

모델 학습 target에 의존하지 않고 기존 P3 관측자료에서 R/sf·raster kernel로 22개 descriptor를 계산한다. 실제 장면 2개, **44개 값 모두 기존 accepted descriptor와 정확히 일치**했다. 비교 기준은 사전 atol=1e-12/rtol=0이었으며 관측된 차이는 0이었다.

기존 S11 lock은 현재 사라진 논문 파일명을 요구하여 첫 실행이 실패했다. 기존 경로의 strict 검사는 기본값으로 유지하고, 순수 계산 함수에 explicit context를 전달할 수 있도록 분리했다. 새 producer는 **현재 Appendix C와 실제 정의 table의 SHA-256을 별도로 검증**하고 historical observation/contract hashes를 유지한다. 현재 table도 내부 dictionary 정의가 유지되고 display code만 바뀌었음을 명시한다. Global authority 검사를 무조건 끄거나 기존 lock을 덮어쓰지 않았다. 실제 읽는 P3 tar, gallery/category/lineage metadata, schema와 baseline descriptor를 file dependency로 등록했다.

## 실제 검증

신규/관련 unit 검사 **14개 통과**(canonical 6, raster 8). Phase 1의 59개 테스트와 기존 checkpoint 60건 비교는 이전 성공 결과를 재사용했으며 전체를 다시 실행하지 않았다.

| Integration 검사 | 결과 | Wall seconds |
|---|---|---|
| raw_initial | PASS | 6.79 |
| raw_no_change | PASS | 1.22 |
| window_size | PASS | 2.11 |
| bank_initial | PASS | 23.04 |
| augmentation_profile | PASS | 23.58 |
| missing_bank_payload | PASS | 22.96 |
| independent_stop_after_checkpoint | PASS | 13.08 |
| independent_resume | PASS | 21.07 |
| fresh_reuse | PASS | 3.39 |
| uninterrupted_reference | PASS | 21.38 |
| resume_vs_uninterrupted_weights | PASS | — |
| training_temperature | PASS | 22.38 |
| palette_only | PASS | 2.17 |
| model_only | PASS | 26.67 |

별도 복사한 코드 closure에서 Python model source만 변경한 검사도 실제 fresh checkpoint를 새 identity에 생성하여 PASS했다. 원본 repository source는 이 검사에서 수정하지 않았다.

최종 구현에 대해 epoch 1 저장 후 별도 R/Python/DDP process로 epoch 2를 재개했다. 중단 없이 수행한 reference와 **두 rank의 online/EMA weights, optimizer, queue, progress, Python/NumPy/PyTorch/CUDA RNG까지 18/18 항목이 정확히 일치**했다. 보장 범위는 동일 입력·설정·소스·환경의 epoch-boundary resume이며 arbitrary mid-update 복구는 검증하지 않았다.

Optional validation fixture도 별도 store에서 실제 실행하여 통과했고 producer config 및 checkpoint payload를 file dependency로 추적한다. 전체 validation profile을 전부 실행한 것은 아니다.

현재 prepared producer 실행 후 무변경 재실행은 **17개 모두 재사용**, payload 재계산 0개였다(약 170ms pipeline time, R 시작 제외). Raw 경로 무변경 실행도 재사용됐다. Palette 변경은 output만, temperature/model 변경은 실제 새 학습과 downstream, window 변경은 scene만, augmentation profile 변경은 새 bank 생성으로 확인했다.

기존 embedding을 이용한 현재 retrieval 재계산은 10개 모델 × query 6개에서 **Standard 600개와 Non-local 600개 순위 위치가 모두 기존 결과와 정확히 일치**했다. Gallery는 기존 전체 9,000개다. 이 검사는 전체 9,000개 query나 전체 fresh inference 검증이 아니다.

Missing bank artifact 복구와 cross-identity checkpoint 분리를 확인했다. Fourier parameter, raw POI source, 전체 scene sampling/split, 새 bank→새 prepared dataset→학습의 invalidation은 **NOT RUN/미구현**이다. Augmentation producer 성공을 새 bank를 사용하는 학습 성공으로 확대하지 않는다. 세부 observed execution/reuse와 결과 경로는 `docs/refactoring/phase2_results.json`에 보관한다.

## 실제 성능·환경

동일 raw road 입력에서 기존 converter와 새 producer가 만든 link 100개의 geometry·속성이 정확히 일치했고, GPKG 크기는 둘 다 237,568 bytes였다.

| 측정 | 기존 직접 converter | 새 targets/identity/QC 경로 |
|---|---:|---:|
| 단일 warm-cache 실행 wall time | 4.03 s | 6.15 s |
| GNU time 최대 RSS | 98,428 KiB | 226,636 KiB |
| Filesystem input counter | 0 | 0 |
| Filesystem output counter | 2,616 | 3,360 |

현재는 속도 개선이 아니라 약 2.12초의 추적·검증 overhead가 있다. 새 경로는 hashing/metadata/QC도 수행하므로 numerical engine의 동등 작업 speedup 비교가 아니다. Input counter 0은 warm page cache 영향이며 논리적인 읽기가 없다는 뜻이 아니다. RSS는 GNU time 보고값이며 process들의 동시 합산 peak가 아니다. 대표 계산들의 통계적 benchmark와 전체 I/O/throughput 최적화는 미완료다.

NCCL probe에서 P2P 허용(`NCCL_P2P_DISABLE=0`)은 20초 내 초기화되지 않아 테스트 process group만 정리했다. 비활성화(1)는 약 5.37초에 완료했고 1 MiB float32 all-reduce 100회 자체 시간은 약 0.046초였다. Enabled 경로가 완료되지 않아 throughput 개선율을 계산하지 않았다. Root cause는 확정하지 않았으며 pilot YAML에 explicit transport 설정을 두었다. Production 기본값으로 일반화하지 않았다.

Rgeo를 유지했고 패키지·드라이버·공유 환경을 변경하지 않았다. Worker 1개와 내부 single-thread 설정, GPU controller 1개 및 두 장치 lock을 사용했다. Full lockfile/isolated restore는 NOT RUN이다. Environment identity가 모든 가능한 system 변화의 자동 invalidation을 보장한다고 주장하지 않는다.

## 정리와 규모

실제 제거한 파일은 **16개**다: 이전 ablation5/8/10 entrypoint·R helper/target·operator·snapshotter 13개와 초기 중복 audit snapshot 3개다. 변경 전 사용 참조를 확인하고 snapshot caller도 함께 제거했으며 `7bab0a4` 및 backup history로 복구할 수 있다. `CLEANUP_MANIFEST.csv`에 기록했다. Tracked root `_targets*.R` entrypoint는 12개에서 10개로 줄었으며 나머지는 maintenance와 아직 대체하지 않은 historical 분석 경로다.

`ablation10_pipeline.py` 등은 사용자 미추적 variogram audit의 실행 hash 검증 및 현재 호환 helper가 참조하므로 무단 제거하지 않았다. 모든 historical entrypoint를 정리한 것은 아니다. 기본 canonical entrypoint 1개와 config-driven operator 1개를 제공하며, 새 supported pilot에는 Python pipeline 복사 없이 YAML 한 파일만 추가/변경한다.

Tracked files: Phase 1 **1135개**, 코드 정비 후 **1126개**. 이 결과/report/producer graph까지 포함한 최종 tracked file 수는 **1129개**다. Metadata CSV 삭제를 코드 LOC 감소로 계산하지 않는다.

정적·명시적 closure의 같은 파일 집합으로 계산한 물리적 line 수는 R 2355→2541, Python 11611→11848이다. 현재 scope는 producer를 포함하여 Phase 1보다 넓다. 파일 단위 보수적 closure이며 완전한 dynamic import/use 감사는 아니다. 실제 기능과 검증을 추가하여 코드량은 증가했고, 전체 simplification gate는 아직 미충족이다.

## Gate와 최종 질문에 대한 판정

| Gate | 판정 | 이유 |
|---|---|---|
| Functional | PARTIAL | 실제 raw-road/bank/fresh/prepared/descriptor producer는 성공; 전체 raw chain 미연결 |
| Reproducibility | PARTIAL | Identity·reuse·resume·부분 invalidation 검증; 전체 입력/설정 matrix 미완료 |
| Simplification | PARTIAL | 16개 실제 제거, 단일 operator; 다른 historical 중복 잔존 |
| Safety | PASS(확인 범위) | 초기 미추적 파일 123개 byte 일치, 사용자 변경·원본 자산·service·branch 보존 |

1. **Raw에서 새 dataset 생성:** 도로 geometry/attribute scene fixture까지 가능. B/R/P/raster와 정식 split을 갖춘 model-ready dataset은 아직 불가.
2. **새 augmentation bank:** 지원 profile/view count로 실제 생성 가능. 원본 P3의 frozen training resources를 사용한다.
3. **새 모델 설정 학습:** 기존 지원 factory와 hyperparameter로 실제 fresh 학습 가능. 실제 실행한 fresh model families는 VM-semantic 및 VM-semantic-context다.
4. **Legacy/fresh 구분:** adopt와 train/resume, legacy flag 및 checkpoint identity로 구분한다.
5. **독립 downstream:** descriptor와 retrieval/diagnostic output은 독립 target이다. Full UMAP/variogram/MC1–MC8와 native Inspector 출력은 미연결.
6. **Raw pilot:** 실제 ZIP 도로 pilot 성공. 전체 다중모달 raw end-to-end는 NOT RUN.
7. **Prepared pilot:** fresh→validation→selection→evaluation-original inference→retrieval→diagnostic output 성공.
8. **기존 결과 유지:** 검사한 descriptor/augmentation/ranking 값은 정확 일치. 이전 60건 inference 결과를 재사용했고 전체 9,000개 재추론은 NOT RUN.
9. **간소화:** 일부 실제 제거·실행 경로 정리는 완료했으나 전체 구조 정비는 PARTIAL.
10. **새 pilot 등록:** `config/producer_pilot.yml`을 별도 YAML로 복사하여 output_root와 지원 설정을 바꾸고 `Rscript scripts/run_pipeline.R train path.yml` 등으로 실행한다. Unsupported scientific option은 구현이 추가되기 전 오류가 난다.
11. **Main 이전 blocker:** 다중모달 geographic producer/정식 split/feature·serialization, 새 bank를 소비하는 prepared-cache adapter, full geographic regression, 나머지 invalidation, thesis/native Inspector 분석·출력 통합, 추가 cleanup 및 환경 복원 검증이다.

새로 만든 bank는 아직 fresh trainer의 accepted prepared cache를 대체하지 않는다. 이 핵심 연결이 없으므로 raw/bank/prepared pilot들을 하나의 완성된 raw-to-training pipeline으로 표시하지 않는다.

## 산출물과 Git

실제 default network는 `artifacts/targets-network-canonical/targets-network.html`, fresh producer network는 `artifacts/targets-network-canonical/producers/targets-network.html`이다. 두 HTML은 실제 선언/실행된 graph이며 계획상의 producer를 추가하지 않았다. Profile별 registry/edges, 검사 결과와 artifact 경로는 `docs/refactoring/phase2_results.json`에 함께 기록했다.

처음 실패한 temporary-root raw 검사에서는 free-space contract가 거부되어 외부 HDD namespace로 옮겨 다시 성공했다. Descriptor의 historical-path 오류는 explicit current authority context로 해결했다. Reference 비교 도중 sf 객체를 st_as_binary에 직접 전달한 검사 명령은 geometry를 전달하도록 수정했다. Raw reference sf 검사에서 spatially-constant attribute 경고가 있었으며 코드 결과를 바꾸지 않았다. 미실행 검사를 PASS로 보고하지 않는다.

`main`과 `reduced`, 기존 backup branch/tag는 보존했다. Merge/push는 수행하지 않았으며 **main promotion 불가**다. 빌드가 commit 전 실행되어 provenance가 build-time HEAD/dirty 상태를 가리키는 것은 정상이며 source hashes를 함께 기록한다. 로그는 ignored `logs/`에만 저장한다.

입력 프롬프트 요약: Phase 1을 반복하지 말고 실제 geographic·augmentation·fresh/resume·descriptor/output producer 및 작은 실행을 구현하고 중복을 정리하라는 요청. 과학적 방법론 변경, 기존 자산 덮어쓰기와 main merge/push는 금지되었다.
