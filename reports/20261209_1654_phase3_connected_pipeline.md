# FUSE Phase 3 — PARTIAL / main promotion 보류

- 목적: 새 augmentation bank를 실제 fresh trainer에 연결하고 geographic producers, 분석/Inspector, cleanup 및 incremental execution을 검증한다.
- 실행: 2026-12-09 16:22 이후 KST. 보고서 최초 생성: 16:54 KST.
- 시작 commit: `7eef146`; baseline: `94081aac4af8c3542cef9675dadc331fe77645d4`.
- 브랜치: `refactor/targets-pipeline-20261209`. 논문 HEAD: `886bc412db8f4046bcc3e4b912e4e4d6f3e7144c`.
- 입력 프롬프트 요약: Phase 2 결과를 재사용하여 original scenes → 새 bank → prepared data → 학습을 우선 완성하고, 다섯 지리자료·논문 분석·Inspector·정리를 연결한다. main merge/push는 수행하지 않는다.

## 실제 구현 및 실행

**E2E-A는 성공했다. E2E-B는 geographic observation 생성까지 성공했으며 학습 연결은 미완료다.**

| 질문 | 실제 결과 |
|---|---|
| 다섯 지리자료에서 scene을 생성하는가? | 검증된 서울 전처리 자료에서 B/R/P clipping, 상대위치·속성, 관계, 객체별 배경, LC/DEM arrays 생성 성공. Raw ZIP 재생성 및 새 model-ready dataset acceptance는 미완료. |
| 새 bank를 fresh training에 사용하는가? | PASS. Main/weak 각각 32 scenes × 2 views 생성·tensorization·실제 2-GPU 학습. |
| 설정 변경이 실제 producer를 실행하는가? | PASS: augmentation, temperature, 지원 모델 VM-semantic-context 변경. Window 500/250 m는 geographic 단계까지 확인. |
| 기존 scientific definition/결과가 유지되는가? | 기존 kernel 재사용. 4,151개 객체 관측값, 두 장면의 raster/support/mask, 6개 original tensor, 132 descriptor 비교 일치. 이전 10-model checkpoint/inference/retrieval/resume 증거 재사용. 전체 새 데이터 동등성 검증은 미완료. |
| UMAP/variogram/MC1–MC8/Inspector가 연결됐는가? | Native Inspector producer 및 180만 record decode PASS. 최신 UMAP/PCA-Moran/variogram/Top-10-Random/MC1–MC8 공통 DAG 연결은 NOT RUN. |
| P01–P15 중 실행 가능한 것은? | 해당 번호의 승인된 registry를 찾지 못해 번호별 지원을 주장하지 않는다. 현재 지원되는 10개 모델의 기존 256차원 경로, augmentation profile, 온도·negative distance·EMA·queue·seed 등의 bounded 설정만 실행 가능. |
| 구조가 간결해졌는가? | historical 파일 10개/747 LOC 제거. 기존 5·8-model launcher/worker/pipeline/analysis 및 중복 entrypoint 제거. canonical entrypoint 하나에서 profile 선택. |
| main blocker가 남았는가? | YES. 아래 promotion gate 참조. |

`python/canonical_prepared.py`는 원본 P3 observations에 **새 P4 delta**를 적용한 후 기존 `tensorize_scene()`를 호출한다. 기존 accepted training tensor를 복사하지 않는다. Training reader는 manifest/payload checksum, scene/view/split identity를 검사하고 실제 소비한 view ID와 hash를 rank별로 기록한다. Fourier가 필요한 모델에는 기존 scientific kernel을 사용하는 bounded reader를 제공하지만 이번 fresh-bank GPU 검증 모델은 VM-semantic 및 VM-semantic-context다.

고정 P5 validation query와 부모 release의 training-fitted 정규화/vocabulary/augmentation resources는 명시적으로 재사용한다. 현재 경로는 **동일 release/split의 부분집합**이다. 새로운 split으로부터 통계를 다시 추정했다고 표시하지 않는다. 새 geographic dataset에는 별도 P3 acceptance, training-only resource fitting, vocabulary/validation-query lineage 및 adapter 연결이 필요하다. 기존 `ExactScheduler`의 formal 76-update/epoch 기준도 유지되어, 1-update pilot은 새로운 데이터셋의 정식 학습 스케줄 검증이 아니다.

## 실제 E2E 및 regression

- 최종 빈 store 실행: 29개 target, **160.9초**, 모든 단계 성공. 이후 experiment run manifest target을 추가·실행하여 현재 **30 targets / 61 edges**.
- 입력: 실제 500 m original observations, training 32 / validation 6 / evaluation 6. 새 bank 64 views. 최종 prepared tensors 120개: training original 32, training views 64, validation gallery 6, fixed queries 12, evaluation originals 6.
- 실제 학습: 두 GPU, global batch 32, d=d_c=256, 1 epoch/1 update 기능검증. Loss `2.90224099`, queue count 64, validation queries 12/gallery 6. Rank 0 peak allocated VRAM 약 1.23 GiB. 논문 성능 재현 지표로 해석하지 않는다.
- Main/weak 비교: 동일 training code/config/seed에서 **64/64 tensor 쌍의 실제 tensor 값 변경**, 객체 수 절대 차이 합 3,340. 두 rank가 각 조건의 64개 새 view를 모두 소비. Checkpoint 최대 parameter 차이 `2.8610e-6`; 서로 다른 checkpoint identity 확보.
- 새 bank를 그대로 재사용한 VM-semantic-context fresh training도 성공. 관측값/bank/prepared/descriptors는 재생성하지 않고 학습 이후 payload만 실행(28.5초).
- Geographic pilot: 실제 두 장면, 건물 1,020 / 도로 92 / POI 3,039개. 기존 관측값과 entity/local IDs, WKB, 좌표·상대위치, 면적/길이 및 semantic attributes 정확 일치(허용오차 0). Raster 12개 array/support/mask도 decoded 값 정확 일치.
- 500 m 및 250 m geographic execution 성공. 250 m는 raster grid 100×100/17×17과 절대 relation 설정을 유지한 **technical compatibility**다. 규모의 과학적 적절성이나 250 m descriptor 정의는 검증하지 않았다.
- 새 prepared adapter의 validation original tensor 6개 recursive exact comparison 성공. Evaluation descriptor 6×22=132개 정확 일치, 최대 차이 0.
- Python 관련 테스트 **80개 통과**. R spatial observation 테스트 **13개 case 통과**.
- Phase 1/2의 checkpoint strict-load 10개, embedding 60건(max difference 0), augmentation 27,228행, descriptor 44개, retrieval 1,200 positions, independent-process resume 18개 state 비교는 이전 증거를 재사용했다. 이를 이번에 재실행한 것으로 합산하지 않는다.

## Incremental execution

정적 `tar_outdated()` 전파 목록과 실제 payload 실행을 구분했다. 설정 selector는 변경된 설정에서 다시 hash되며, 값이 같은 downstream payload는 재사용된다. 초기 harness는 selector 실행까지 금지해 FAIL을 냈으나 원본 데이터/descriptors는 실행되지 않았다. 원시 실행 목록과 harness 수정 근거를 JSON에 함께 보존했다.

| 검사 | 관측한 payload 실행 | 판정 |
|---|---|---|
| No change | 0; 최종 30개 재사용, 전체 호출 약 0.81초 | PASS |
| Augmentation Main → weak | bank, prepared, checkpoint, inference, retrieval, outputs; originals/descriptors 재사용 | PASS |
| Palette | outputs만 | PASS |
| Temperature | training과 downstream만 | PASS |
| Model VM-semantic → context | training과 downstream/run manifest만 | PASS |
| Prepared tensor 1개 격리 | prepared producer만 실행; 동일 SHA-256 복구; checkpoint 재사용 | PASS |
| Incomplete bank 주입 | 실제 prepared target 실패, downstream training 미실행 | PASS |
| 500 → 250 m | geographic producer 실행, 별도 identity | PASS(geographic 범위) |
| Fourier/raw POI/sampling·split 변경의 완전 연결 | 미실행 | NOT RUN |
| 새-bank 경로 independent-process interruption/resume | 이전 accepted-cache 경로 증거만 재사용 | NOT RUN |

기존 production 파일을 수정하지 않았다. Missing-file 검사는 생성된 test tensor만 격리했고 원본 bytes도 보존했다.

## Inspector, 분석 및 간소화

`inspector` profile은 기존 `scripts/retrieval10/build.py`를 실행해 약 52 MB native bundle을 새 hash namespace에 생성한다. Standard/Non-local, 10 models, 9,000 queries의 **1,800,000개 24-byte ranking record**를 독립 decoder로 검증했다. 기존 geometry/legend 자산은 공유한다. Server 및 tunnel lifecycle은 조작하지 않았다. Browser/UI 검증과 작은 fresh-model bundle schema는 NOT RUN이다. 사용자 수정 중인 UI 파일은 commit하지 않았다.

현재 보존된 `ablation10_analysis.py`의 contrast는 7개지만 최신 논문은 MC1–MC8이다. 이를 정식 최신 분석으로 연결하지 않았다. 최신 representation/retrieval revision 구현 일부는 사용자 소유 미추적 파일이다. 임의로 commit·삭제하거나 과거 7개 contrast를 최신 8개로 표시하지 않았다. 추가 scientific correction도 수행하지 않았다.

정리 commit: `562d041`. 삭제 대상과 대체 경로는 `docs/refactoring/CLEANUP_MANIFEST.csv`에 기록했다. Retrieval primitive 두 개는 AST가 동일함을 확인했고 기존 ranking 테스트를 canonical ten-model implementation으로 옮겼다. Historical `_targets_training.R` 등은 실제 테스트/도구 참조가 있어 보존했다. Maintenance 및 사용자 downstream entrypoint도 독립적으로 보존했다.

현재 closure의 동일 파일 집합으로 정규화한 LOC는 Python 50 files: 12,044→12,270, R 17 files: 3,994→4,164다. 이는 새 adapter와 기존 geographic 함수의 활성화 범위이며 전체 repository dynamic-use proof는 아니다. Active LOC 감소를 주장하지 않는다. Tracked files는 1,129→1133, tracked root `_targets*.R`는 10→9다. 파일 수 순감소는 달성하지 못했다. 검증한 코드 commit은 `390c55b`이며 문서 commit은 해당 보고서의 Git 이력으로 확인한다.

## 실행 방법과 산출물

```sh
Rscript scripts/run_pipeline.R e2e config/e2e_pilot.yml
Rscript scripts/run_pipeline.R geographic config/geographic_pilot.yml
Rscript scripts/run_pipeline.R inspector
Rscript scripts/run_pipeline.R adopt
```

- 새 pilot: `config/e2e_pilot.yml`만 복사하고 experiment ID/output namespace 및 지원 설정을 변경한다. Pipeline 복사는 필요 없다.
- 기본 thesis configuration은 9,000 queries다. 변경된 기본 profile 전체 실행은 이번에 수행하지 않았다. 6-query functional pilot과 구분한다.
- 최종 E2E store: `/mnt/hdd002/dhnyu/fusedata/refactoring/phase3/final_store`.
- 최종 E2E outputs: `/mnt/hdd002/dhnyu/fusedata/refactoring/phase3/final/`.
- 상세 execution/identity/regression 증거: `docs/refactoring/phase3_results.json` 및 외부 `phase3/validation/`.
- 최신 실제 DAG HTML: `artifacts/targets-network-canonical/` 아래 default, `producers/`, `geographic/`, `inspector/`.
- 로그: `logs/20261209_phase3_*.log` 및 canonical subprocess의 timestamped logs.

rgeo 환경을 유지했고 패키지·CUDA·공유 R library를 업그레이드하지 않았다. 최종 receipts에 Python/Torch/CUDA/입력/code identity를 기록했다. Full isolated restore는 NOT RUN이다. 명시된 canonical-v1 store는 현재 존재하지 않아 이전 `canonical_test_store` 및 새 격리 store를 사용했다.

성능은 동일 작업량의 속도 개선을 주장하지 않는다. 최종 E2E 약 161초 중 bank generation 약 106초, tensorization 약 17초, DDP 약 11초, inference 약 7초였다. No-change 재사용은 payload 계산 전체를 회피했다. 상세 Disk I/O/peak RAM/VRAM은 확보한 단계의 receipt만 제공하며 전체 단계 측정으로 일반화하지 않는다.

## Promotion gate와 남은 작업

| Gate | 판정 |
|---|---|
| 기존 자산/사용자 작업 보존 | PASS |
| 새 geographic dataset의 학습 가능한 완전 경로 | PARTIAL — observation 생성까지 |
| 새 bank → prepared → fresh training | PASS |
| 실제 E2E 최소 하나 | PASS — E2E-A |
| 최신 논문 분석·그림·표 전체 연결 | PARTIAL |
| 검증한 cache contracts | PASS; 미실행 complete-chain 항목은 NOT RUN |
| Historical duplicate 정리 | PASS(검증한 10개 범위); 추가 historical entrypoint 유지 |
| Pilot configuration 공통 실행 | PASS(지원 옵션/동일 release 범위) |
| 심각한 불일치 은폐 없음 | PASS; 최신 8-contrast 분석과 historical 7-contrast 차이를 명시 |

**최종 PARTIAL. Main promotion 준비 미완료.** 다음 연결이 필요하다: (1) geographic bundle→P3 acceptance/새 training-only resources/고정 validation query→prepared adapter, (2) 최신 논문 분석과 MC1–MC8/그림·표의 canonical producers, (3) Fourier/raw-input/sampling/split 및 새 경로 interruption/resume 검증. 기존 `main`/`reduced`/backup branch/tag를 변경하지 않았으며 merge/push를 수행하지 않았다. Remote 최신 상태 및 main 고유 이력 검토는 실제 promotion 단계에 남아 있다.
