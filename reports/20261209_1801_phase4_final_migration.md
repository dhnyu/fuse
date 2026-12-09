# Phase 4 final migration

- 목적/입력 프롬프트: 새 geographic dataset의 학습 연결, 최신 논문 분석 통합, 안전한 cleanup 및 조건부 main 승격. 새로운 P01–P15 본실험은 수행하지 않았다.
- 최초 작성: 2026-12-09 18:01 Asia/Seoul. 실제 실행 기록은 당일 `logs/20261209_phase4_*` 및 외부 Phase 4 store에 있다.
- 시작 HEAD: `6bfeb4d059ad094298acc1c5f71345042d7518ad`; 구현 commit: `ba43b30`.
- 과학적 기준: dissertation `886bc412db8f4046bcc3e4b912e4e4d6f3e7144c`, 최신 Appendix B/C와 실제 accepted 분석. 사용자 소유 최신 미추적 분석 코드는 읽기 전용으로 대조했으며 그대로 commit하지 않았다.
- 판정: **PASS WITH CONDITIONS**. 필수 engineering promotion gate 충족. main 실행 결과는 아래 Git 항목 및 `docs/refactoring/phase4_results.json`에 기록한다.

## 실제 연결과 실행

`_targets.R`의 `release` profile은 다섯 종류의 검증된 Seoul 전처리 자료에서 시작한다. 기존 P2 membership/clipping/raster/relation/topology와 P3 storage layout, P4 augmentation, P5 fixed query 및 model-data kernels를 재사용한다.

`geographic sources → explicit centers/splits → observations → P3 acceptance → training-only resources → new bank + fixed validation queries → prepared tensors → DDP training/selection → unaugmented inference → descriptors/retrieval → native S10 Inspector`

| 검증 | 실제 범위와 결과 |
|---|---|
| 새 500 m E2E-B | 새 중심 37개: training 32 / validation 2 / evaluation 3. 64개 training views, 4개 fixed validation queries, 105개 prepared tensor entries. 새 checkpoint·embedding·22개 descriptor·retrieval·Inspector 생성: PASS |
| 새 250 m E2E-B | 같은 개수의 독립 release와 별도 checkpoint. 관측창 면적 62,500 m², LC cell area 6.25 m², geometry normalization 250 m: PASS |
| split 변경 | 250 m의 동일 scene IDs에서 train/validation 한 장면씩 교환. training population 및 실제 수치 통계량 변경. independent training-only refit와 저장값 정확 일치: PASS. 이 split의 추가 GPU training은 NOT RUN |
| validation 계보 | validation gallery 2개와 positive IDs 일치, 각 2개 query. training intensity와 별도 fixed Main 및 seed namespace: PASS |
| scheduler | 공식 2,421 scenes → 76 groups/epoch, warmup 760 updates 유지. 새 32-scene release → 1 group/epoch, 2 epochs/1 warmup epoch: PASS |
| independent resume | 새 release의 독립 process stop/resume와 uninterrupted reference: 두 rank의 18개 상태 항목 정확 일치. epoch boundary만 보장: PASS |
| 기존 thesis assets | 기본 thesis profile 전체 9,000 queries × 10 models 실행. 기존 selected checkpoint/embedding 검증·재사용. 이전 strict-load/60 inference comparisons 증거 재사용 |

출발점은 **preprocessed-source execution**이다. 전국 raw ZIP 재처리 성공으로 표현하지 않는다. 새 중심은 기존 release 중심을 17 m/13 m 이동한 실제 지점이며 기존 prepared cache를 복사하지 않았다. 학습 모델은 기능 검증용 VM-semantic, d=d_c=256, 2 GPUs/global batch 32, 두 번의 optimizer update이다. 500 m pilot에는 evaluation/training window overlap 1쌍이 있으므로 공간적 독립성이나 논문 모델 성능 재현을 주장하지 않는다.

수치 normalization과 geometry-complexity/P4 resources는 training 32 scenes에서만 추정한다. semantic category mapping은 명시적인 frozen thesis domain taxonomy와 hard-OOV 정책이다. 이를 새 validation/evaluation에서 추정한 vocabulary라고 표시하지 않는다. 새 도시/새 category domain에는 별도 계약이 필요하다.

## 최신 dissertation 분석

`analysis` profile은 검증된 10개 모델의 9,000 embeddings와 accepted 22 descriptors를 공유한다. 학습 및 fresh inference에 의존하지 않는다. 정식 분석에서 query_count=6을 사용하지 않는다.

- Standard/Non-local ranking, exact eligible-population Random expectation, valid-support를 보존한 Top-10/Random Q.
- Appendix B의 정확한 방향으로 MC1–MC8, paired `Q_B − Q_A`, 176개 contrast/descriptor summaries.
- 새 UMAP 계산: accepted coordinates와 정확 일치.
- PCA 기반 symmetric kNN Moran, k=4/8/16, PC1–5, 999 permutations.
- 40,495,500개 전체 unordered pairs의 empirical variogram.
- 논문 SVG는 수치 회귀검증 후 checksum으로 검증하여 재사용한다. Q/MC/variogram summary chart와 표는 실제 생성한다. 모든 논문 SVG를 새 plotting code로 재생성했다고 주장하지 않는다.

| 회귀 항목 | 최대 차이 |
|---|---:|
| 220 model/descriptor median Q | 5.55×10⁻¹⁶ |
| MC1–MC8 median paired delta | 2.07×10⁻¹⁶ |
| Moran observed I | 5.55×10⁻¹⁷ |
| Variogram bin mean | 1.11×10⁻¹⁶; pair counts 정확 일치 |
| Full native Inspector vs canonical ranks | 1,800,000 positions 정확 일치 |

허용오차는 Q/MC/Moran 1e-10, variogram mean 1e-12로 비교 전에 명시했다. 이는 float64 reduction/order 차이를 허용하는 범위이며 실제 오차는 훨씬 작다. 기존 Phase 3의 augmentation 27,228행, geographic observations 4,151개, descriptor 132개 및 original tensor 비교는 재실행하지 않고 기존 증거를 재사용한다.

새 dataset에는 기존 native S10 consumer가 읽는 격리된 작은 bundle을 생성했다. 기존 10-model Composite C publication UI와 동일한 전체 UI라고 표현하지 않는다. 기존 Inspector service/tunnel은 변경하지 않았다.

## Incremental execution과 문제 수정

- no-change: release 34개 targets, analysis 31개 targets 모두 계산 0개. release 최종 tar_make 자체 약 0.69초, 분석 약 0.26초; R 시작/검사까지 포함한 test driver 시간은 별도 JSON에 있다.
- prepared tensor 하나를 보존 위치로 옮긴 뒤 recovery: `dataset_prepared`만 실행되고 복원 파일 SHA 정확 일치.
- 잘못된 warmup을 전달하면 Python training target이 실패. 올바른 설정으로 복구할 때 `dataset_checkpoint`만 재실행하며 upstream resources/bank는 재사용.
- Fourier minimum-frequency 변경: acceptance/prepared/fresh checkpoint/inference 실행, geographic observations와 descriptors 재사용. 검증 모델은 VM-semantic이므로 이 검사는 입력 계보와 invalidation 검증이며 geometry encoder 성능 검증이 아니다.
- palette 변경: `analysis_figures`만 수치 payload 단계 중 실행. restore도 성공.
- variogram bins 변경: 새 release의 실제 3-scene embeddings를 사용하는 격리 test DAG에서 bins/variogram만 실행. 전체 9,000-query sensitivity 실험이 아니다.
- 새 window의 전체 chain 실행 및 identity 분리, 새 split의 resources/query 생성 성공.

검증 중 whole-config output-root dependency가 training-only 변경을 resources/bank에 전파하는 문제를 발견하여 scoped target으로 수정했다. 동일 identity SVG의 timestamp/random element IDs 충돌도 고정 metadata/hashsalt로 수정했다. 파일 target mtime은 실행 여부와 다르므로 최종 integration driver는 `tar_progress()`로 실제 실행 target을 판정한다. 초기 실패 로그를 삭제하지 않았다.

최종 Python 관련 55 cases 통과; 앞선 관련 suite 57 cases와 중복되므로 합산하지 않는다. R spatial 13 cases/34 assertions 및 canonical analysis case 통과. 수정 R/Python parse/syntax, tar_validate, manifest/network, 실제 targets 실행 및 산출물 acceptance 통과. 실제 DAG는 thesis 12 targets/21 edges, release 34/75, analysis 31/86이다. dynamic thesis branches의 실제 최초 실행은 39 targets였다.

Raw geographic input mutation fixture는 이번 Phase에서 NOT RUN. 이전 source-change 검증을 재사용한다. mid-epoch bitwise resume와 isolated environment restore도 NOT RUN.

## 간소화와 성능

검증된 obsolete P11 entrypoint/helper/target 파일 3개, 82 LOC를 제거했다. cleanup manifest에 replacement와 근거를 기록했다. 이전 Phase의 26개 제거도 보존되어 있다. root tracked `_targets*.R`은 9→8, canonical research 진입점은 `_targets.R` 하나이다.

Phase 4 시작 tracked 1,133개 → 구현 commit 1,146개. 최종 문서/HTML 포함 tracked 수는 1,150개이다. 같은 보수적 source closure 기준 Python 12,750→13,191 LOC(52→55 files), R 4,214→4,379 LOC(19→22 files). **전체 파일/LOC는 감소하지 않았다.** 기존 kernels를 재작성하지 않고 빠져 있던 producers/분석을 연결한 증가이다. 실질적인 consolidation은 obsolete execution path 제거, 새 실험의 pipeline 복사 제거, 공통 trainer/serializer/analysis 진입점 확정이다.

남은 historical entrypoints는 maintenance, S09 campaign runner, S10 accepted-source identity, 사용자가 소유한 representation/downstream workflow의 실제 참조 때문에 유지한다. 예를 들어 미추적 `representation_refresh.py`가 `_targets_representation.R` 및 `targets/s11_representation.R`을 pin한다. 이 파일들을 삭제하여 사용자 작업을 끊지 않았다. 기존 이름을 가진 안정적인 model/augmentation kernels도 checkpoint/source compatibility 때문에 유지한다.

최종 새 release의 training target은 약 9–10초, augmentation은 500 m 약 22초/250 m 약 9.6초였다. CPU geographic extraction, hash/metadata, payload 시간이 별도로 로그에 남는다. 서로 다른 규모의 작업을 speedup으로 비교하지 않는다. 가장 명확한 효율 개선은 no-change 0 rebuild와 공통 자료 재사용이다. GPU peak allocation은 500 m 약 356 MiB, 250 m 약 157 MiB의 기능 검증 모델 기준이며 FM production 자원 요구량이 아니다.

rgeo를 유지했다. 실제 R/Python executables, package versions, GDAL/GEOS/PROJ 및 CUDA/driver는 evidence에 있다. 환경 upgrade/install은 하지 않았다. 명시적인 pilot NCCL_P2P_DISABLE만 사용하며 production 성능 개선으로 주장하지 않는다.

## 재현 및 P01–P15 준비 상태

```sh
Rscript scripts/run_pipeline.R adopt
Rscript scripts/run_pipeline.R analysis config/analysis.yml
Rscript scripts/run_pipeline.R release config/dataset_pilot.yml
FUSE_TRAIN_MODE=resume Rscript scripts/run_pipeline.R release my_pilot.yml
```

`release`는 명시적인 GPU 학습 실행이다. 새 실험은 YAML 하나를 복사하여 dataset centers/splits, window, augmentation, supported training/evaluation settings와 output namespace를 변경한다. 별도 pipeline 코드는 필요하지 않다. batch/world/dimension 변경, 100 m, 새 sampling algorithm 또는 새 pooling은 현재 지원되는 것으로 표시하지 않는다.

- READY: P01, P06, P07, P10, P11(250/500 m technical).
- READY WITH SMALL EXTENSION: P02–P05, P08–P09, P13–P15. 새로운 pooling, post-projection export, prediction target/estimator, 새 augmentation kernel은 각각 별도 연구 확장이다.
- BLOCKED: P12. 현재 geographic adapter는 Seoul 자료를 검증하며 새 도시 input contract/coverage가 필요하다.

이 registry는 준비 상태 평가이며 본실험 실행 결과가 아니다. 세부 제한은 machine-readable registry에 있다.

## Promotion gate와 Git

기존 자산/사용자 작업 보존, 500 m 설정, 독립 새 dataset 학습, 새 bank 소비, train-only/validation 계보, identity isolation, 최신 MC1–MC8, 기존 checkpoint compatibility, canonical entrypoint, 주요 cleanup, 실제 E2E/incremental, 심각한 scientific inconsistency 부재의 12개 필수 gate를 PASS로 판정한다.

전국 raw regeneration, 정식 10개 모델 재학습/전체 fresh inference, 모든 historical 파일 삭제, 완전한 isolated restore는 미실행이며 non-blocking conditions이다. 과학적 설계를 바꾸는 correction은 수행하지 않았다.

baseline/reduced 및 backup branch/tag는 `94081aac4af8c3542cef9675dadc331fe77645d4`로 보존한다. local/remote main은 통합 전 `88c3f19a259a2c095df23f9c1fd04b62b80af888`, refactor의 조상이고 main-only commits는 0개였다. GitHub main protection=false를 실제 조회했다. 사용자의 blueprint/UI/미추적 작업을 commit하거나 stash하지 않았다.

승격은 별도 clean worktree에서 fast-forward 후 기본 entrypoint를 검사하고 정상 non-force push하는 방식이다. 최초 작성 이후 실제 clean worktree에서 `88c3f19 → 33c7372` fast-forward와 정상 main push에 성공했다. main에서 기본 manifest 12 targets와 tar_validate를 검사하고 tar_make를 실행했다. worktree 경로가 달라진 config-file target 1개만 실행, 나머지 38개 실행 단위 재사용; unexpected GPU training 없음. 이 통합 결과를 기록한 후속 documentation commit도 동일한 fast-forward 방식으로 반영한다. 최종 delivery SHA와 원격 확인 결과는 외부 `phase4/promotion_receipt.json` 및 최종 사용자 답변에 남긴다.

Evidence: `docs/refactoring/phase4_results.json`; 전체 외부 receipts/실행 store: `/mnt/hdd002/dhnyu/fusedata/refactoring/phase4/`. HTML은 `artifacts/targets-network-canonical/`의 실제 구현 graph이다.

최종 추가 QC: 두 새 release 각각 실제 두 rank의 training tensor reads 128건을 prepared SHA/scene/view ID 및 새 bank receipt와 대조했다. 64개 새 view가 모두 실제로 소비되었다. 사용자 소유 modified/untracked 134개 파일은 승격 전후 SHA-256 정확 일치했다.
