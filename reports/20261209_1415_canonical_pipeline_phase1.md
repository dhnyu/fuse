# Canonical targets pipeline — Phase 1 구현 및 검증

- 작성 시각: 2026-12-09T14:15:13.837552+09:00
- 판정: **PARTIAL** — 실제 코드와 실행 검증을 완료한 범위가 있으나 전체 Phase 1 완료 조건은 미충족
- Baseline: `94081aac4af8c3542cef9675dadc331fe77645d4`
- 이전 감사 commit: `0203c1f901f570a6067e1c11c1e74874cd09cf59`
- 구현 commit: `886be04` (별도 검증 결과 commit은 이 보고서와 함께 생성)
- Branch: `refactor/targets-pipeline-20261209`
- 논문 기준: `~/dhnyu-masters-dissertation`, HEAD `886bc412db8f4046bcc3e4b912e4e4d6f3e7144c`
- 실제 검증 store: `/mnt/hdd002/dhnyu/fusedata/refactoring/canonical_test_store`
- 새 기본 store: `/mnt/hdd002/dhnyu/fusedata/targets/fuse-canonical-v1`

## 목적과 실제 변경

이전 감사를 반복하지 않고, 최종 논문 자산을 공통 targets 실행 경로에서 안전하게 채택하고 계산하는 코드를 구현했다. 사용자 소유 변경 11개와 기존 미추적 연구 코드를 유지했다. main/reduced, backup branch/tag와 기존 데이터 및 checkpoint를 수정하지 않았다. 원격 fetch, merge와 push는 수행하지 않았다.

`_targets.R`을 정식 256차원 실험의 기본 실행 진입점으로 변경했다. `_targets_ablation10.R`은 같은 그래프를 읽는 호환 alias로 통합했다. 과거 128차원 기본 DAG를 기본 실행 경로에서 제외했으며 Git history로 보존한다. 유지보수 파이프라인은 별도다. 다른 historical entrypoint와 오래된 helper의 안전한 대규모 삭제는 이번 단계에서 하지 않았다.

재사용 R 계산은 `R/canonical_pipeline.R`, target 선언은 `targets/canonical_research.R`에 배치했다. Python은 공통 CLI와 identity, evaluation, inference, training smoke 모듈로 나누었다. 모델 정의와 checkpoint state dictionary는 변경하지 않았다. Python 실행 경로는 `config/thesis_pipeline.yml`에 rgeo 절대 경로로 지정한다.

## 정식 설정과 모델 계보

정식 설정은 현재 논문과 각 모델의 실제 `effective_configuration.json`을 기준으로 한다. `config/current_methodology.yml`의 historical 128차원 값을 기본값으로 사용하지 않는다. 10개 모델의 d=d_c=256, augmentation bank=8, EMA=.999, peak LR=.001을 채택 시 대조한다. batch=32, world size=2, rank batch=16, 최대 epoch=200, queue=8192, decay=1e-4, clipping=1, validation interval=5, patience=4도 확인한다. warmup_updates=760 및 updates_per_epoch=76은 10 epoch warmup과 대응한다.

모델별 seed와 선택 epoch는 서로 다르며 재설정하지 않았다. 자세한 값은 `docs/refactoring/phase1_configuration_comparison.json`에 기록했다. 예를 들어 FM은 seed 152973715/epoch 60, RM은 2081672964/200, VM-all은 133898199/105이다. 새 구현은 기존 checkpoint를 새 학습 결과로 표시하지 않으며 legacy receipt와 재사용 근거를 보존한다. 학습 로그 전체와 모든 checkpoint metadata의 독립적인 완전 복원은 미완료다.

## 실제 DAG와 identity

기본 그래프는 **17개 target, 34개 edge**이며 모델마다 dynamic branch를 사용한다.

```text
configuration file → scoped values → ten models
legacy selected/effective/embedding payloads → verified checkpoint adoption
verified adoption + retrieval config + evaluation source → retrieval
verified adoption + inference import closure + prepared manifests → real inference regression
verified adoption + training import closure + prepared manifests → two-GPU training smoke
all completed stages + resolved configuration → experiment run manifest
```

대규모 payload는 file target으로 추적한다. historical receipt, checkpoint, embedding, scene IDs 및 prepared acceptance/manifests를 입력으로 사용하며 새 결과는 별도 경로에 기록한다. configuration, source closure 및 결과 경계는 실제 target dependency로 표현했다. evaluation 소스 변경은 checkpoint 채택과 추론 소스를 변경하지 않는다. 공유 identity 코드 변경은 실제 공유 단계에 전파된다. Python source closure는 AST 기반 local import closure이며 동적 import 전체의 완전한 증명은 아니다.

receipt는 stage binding, source identity, 실행 Python/package identity, 완료 상태를 포함한다. 동일 binding의 다른 결과는 collision으로 실패한다. checkpoint/embedding/scene-ID checksum 불일치와 scientific 설정 불일치는 실패한다. 실패한 실행은 완료 receipt를 만들지 않는다. 실험 run manifest는 experiment ID, resolved configuration, 단계 산출물 목록 및 실행 당시 Git commit을 기록한다. 현재 environment identity는 기존 학습 환경을 복원했다는 주장이 아니다.

**아직 구현하지 않은 부분:** raw input→canonical preprocessing→scene extraction→feature/bank 생산, config 기반 정식 전체 학습과 checkpoint 선택, 독립 geographic descriptor 생산 및 논문 그림·Inspector 생성이다. 이 그래프는 legacy 호환·실제 retrieval·추론 회귀·prepared-data 학습 smoke까지의 구현이다. scientific 설정을 변경한 새 실험은 legacy adoption이 실패하며, 자동으로 새 전체 학습을 시작하는 producer는 아직 없다. 전체 논문 재현 pipeline으로 표시하면 안 된다.

## 과학적 검증

| 검사 | 실제 결과 | 범위 |
|---|---|---|
| 기존 unit/checkpoint 및 신규 identity 테스트 | **59 passed**, 최종 18.65초 | fixture 및 호환성 테스트 |
| 실제 checkpoint 로드 | 10/10 성공 | strict state-dictionary load |
| 실제 추론 | 6개 장면 × 10개 모델 = **60건** | 동일 original tensors와 기존 저장 embedding 비교 |
| 최대 embedding 절대 차이 | **0.0** | 사전 기준 atol=1e-6, rtol=1e-5; 기존 inference 기준 유지 |
| 실제 Non-local Top-10 | 10개 모델 × 첫 6개 query에서 **장면 ID·순서 정확 일치** | 전체 9,000개 gallery 사용, 600개 순위 위치 |
| ranking microbenchmark 동등성 | 128개 실제 embedding subset에서 정확 일치 | 같은 입력의 순위 계산 |
| 2 GPU DDP smoke | 성공 | VM-semantic, 실제 prepared augmentation inputs |

추론 장면은 scene index에 균등 간격을 둔 6개다. 지리적 유형별 대표성을 입증한 선택이 아니며, 전체 9,000개 추론 검증도 아니다. 입력 파일의 해시와 기존 변환 함수를 그대로 사용했지만 intermediate entity/context/pooling/raster 표현의 독립적인 전후 비교와 raw geographic preprocessing 회귀는 수행하지 않았다.

DDP smoke는 실제 view-pair sampling, forward/backward, optimizer, EMA, queue, negative filtering, validation을 기존 계산 함수로 실행했다. 첫 update 후 rank별 checkpoint를 저장·로드하고 두 번째 update를 수행했다. Loss는 약 3.16635, 3.31299로 유한했고 gradient norm도 유한했다. queue는 64→128개, 두 rank의 queue digest는 일치했다. validation은 query 32/gallery 16이다. peak VRAM은 rank 0 기준 약 1.18 GB였다.

첫 DDP 시도는 NCCL 초기화에서 진행되지 않아 이번 작업의 테스트 torchrun만 SIGTERM으로 중단했다. 이후 `NCCL_P2P_DISABLE=1`로 재시도하여 성공했다. timeout과 실패 시 전체 테스트 process group 정리를 구현했다. 이는 별도 process 재시작 후 checkpoint resume equivalence를 증명한 것은 아니다. 이번 성공 검사는 동일 DDP 실행 내 save/load 후 다음 update이다.

## Incremental execution 결과

격리 checkout subset, 별도 store와 별도 output에서 실제 `tar_make()`를 실행했다. expected/observed outdated, 실행·재사용 target, 시간을 `docs/refactoring/phase1_incremental_results.json`에 기록했다.

| Test | 결과 | wall seconds |
|---|---|---|
| initial | PASS | 9.564 |
| no_change | PASS | 1.795 |
| evaluation_only | PASS | 6.189 |
| python_evaluation_source | PASS | 5.941 |
| missing_artifact | PASS | 2.221 |
| failure_propagation | PASS | 1.949 |
| failure_recovery | PASS | 2.312 |
| changed_scientific_legacy_reuse_rejected | PASS | 미기록 |

최종 기본 그래프에 대해 crew 실행도 성공했다. 최종 무변경 실행은 **0개 재실행, 53개 target/branch 재사용**, 약 107 ms의 pipeline 실행시간을 기록했다(R 시작 시간 제외). 최종 network에는 17개 target 모두 up-to-date, error/running/outdated 0개로 표시된다. `tar_validate()`와 manifest 확인도 통과했다.

여기서 scientific 설정 변경 검사는 **legacy 재사용 거부** 검사이며, 변경된 모델의 정식 재학습 invalidation 성공을 뜻하지 않는다. Model-only, augmentation 변경, Fourier/window/raw-data 변경, palette-only producer, Python model source 변경과 독립 process interruption/resume의 전체 계약은 **NOT RUN/미구현**이다. 평가 threshold 변경과 평가 Python source 변경의 성공을 전체 invalidation 계약 성공으로 확대하지 않는다.

초기 missing-output 검사에서는 이전 설정의 superseded receipt를 제거하여 FAIL이 발생했다. 현재 tar_read가 반환하는 등록 receipt를 제거하도록 검사 코드를 수정한 후 PASS를 확인했다. Manifest 전체 필드 JSON export는 environment 객체 직렬화 오류가 있어 name/command/format의 직렬화 가능한 registry로 수정했다. Network renderer도 처음에는 historical phase rule 불일치로 실패했으며 현재 canonical phase mapping으로 수정하여 생성했다.

## 성능과 환경

48 logical CPUs/24 physical cores, RAM 약 754 GiB, RTX A6000 2개를 확인했다. R 및 GDAL/GEOS/PROJ는 `phase1_r_environment.json`, Python/PyTorch/CUDA/driver는 `phase1_environment.json`에 기록했다. 기존 rgeo를 유지했으며 패키지 설치·업그레이드는 하지 않았다. observed Python requirements를 추가했지만 재현 가능한 solved lockfile 또는 격리 환경 복원 성공을 주장하지 않는다.

대표 128개 입력의 ranking microbenchmark는 historical 함수 약 0.00147초, canonical core 약 0.00124초였다. historical 함수가 Standard와 Non-local을 모두 계산하므로 같은 작업량의 speedup 비교가 아니다. 같은 입력에서 순위가 일치한다는 근거로만 사용한다. 해당 process peak RSS 약 632 MB에는 import 비용도 포함된다. GPU를 사용하지 않았고, 출력 index 배열은 10,240 bytes였다. 개별 단계별 disk/peak RAM의 정밀한 전후 비교는 미완료다.

완료된 한 전체 검증 실행에서 wall 126.19초, user CPU 191.83초, system CPU 28.33초, 최대 RSS 약 2.19 GB, filesystem input/output counters 562832/149680을 기록했다(`/usr/bin/time -v`; pipeline 전체 및 자식 process 합산 범위). 이후 crew 실행과 마지막 변경 반영 실행도 성공했다. 이러한 값은 historical 전체 학습 대비 개선율이 아니다. 검증 가능한 주요 이점은 평가 변경 시 상위 자산을 재계산하지 않고, 무변경 시 payload 계산을 생략하는 것이다.

## 간소화와 저장소 규모

기본 연구 entrypoint와 ablation10 entrypoint는 한 구현과 하나의 호환 alias로 통합했다. 기본 entrypoint 관련 중복 정의를 교체하여 기존 코드 68줄을 제거/교체했다. checkpoint 호환성 때문에 모델 구현은 유지했다. 안전성이 검증되지 않은 historical 파일을 대량 삭제하지 않았다. `CLEANUP_MANIFEST.csv`에는 이 두 경로의 consolidation만 기록했다.

작업 전 tracked 파일은 1111개, 구현 commit 이후에는 1125개다. 검증 결과 파일과 이 보고서 추가 이후의 최종 수는 `phase1_repository_metrics.json`의 tracked_after에 기록한다. 정적 active import closure의 44개 파일과 R 선언에서 baseline 9752줄→현재 약 10031줄을 기록했다(후속 작은 선언 추가 반영값은 metrics 파일 기준). 이는 같은 closure에 해당하는 기존·신규 코드 비교이며, 저장소 전체 active/legacy 분류가 아니다. 파일 수와 코드량은 감소하지 않았다. 따라서 대규모 cleanup 목표는 아직 달성하지 못했다.

## 실행 방법

```sh
Rscript -e 'targets::tar_make()'
Rscript -e 'targets::tar_make(names=thesis_retrieval)'
Rscript -e 'targets::tar_make(names=thesis_inference_regression)'
Rscript -e 'targets::tar_make(names=thesis_training_smoke)'
Rscript -e 'targets::tar_outdated()'
```

기본 전체 실행 범위는 위에서 명시한 호환·검증 pipeline이다. 새 실험은 설정의 model subset 및 retrieval 설정으로 등록할 수 있으나, 새로운 scientific architecture 또는 전체 학습 producer는 아직 필요하다. 기본 query_count는 6이며 전체 retrieval query를 계산하려면 9000으로 명시한다. 실제 2 GPU 사용과 기존 external cache가 필요하다.

Dependency HTML: `artifacts/targets-network-canonical/targets-network.html`. Manifest와 machine-readable edges는 `docs/refactoring/phase1_target_manifest.json`, `phase1_dependency_edges.json`이다. 실제 실행 결과에서 생성한 그래프이며 계획상의 raw-data producer를 표시하지 않는다.

## 최종 판정과 다음 단계

**PARTIAL, main 통합 불가.** 실제 canonical 호환 pipeline, 안전한 legacy 채택, 실제 추론·retrieval 회귀, 2 GPU save/load smoke 및 incremental 검사 일부는 확보했다. 그러나 raw-data producer 통합, config 기반 전체 학습/선택, geographic 전처리 회귀, 모든 invalidation 계약, 전체 9,000개 추론, intermediate 표현 비교, Inspector/논문 output 생산 및 충분한 legacy cleanup이 남았다. main promotion gate를 통과한 것으로 보지 않는다.

다음 구현은 기존 geographic producer를 공통 graph로 연결하고, legacy adoption과 fresh training의 명시적인 두 경로를 추가하는 것이다. 이후 독립 descriptor/output producer, 나머지 invalidation 및 geographic 회귀를 수행해야 한다. 새로운 연구 실험이나 방법론 변경을 섞지 않는다.

입력 프롬프트 요약: 이전 보존·감사를 반복하지 말고 정식 논문 설정을 기준으로 실제 canonical targets 구현, safe cache identity, 실제 scientific regression 및 incremental execution을 수행하라는 요청이다. main merge/push는 이번 단계에서 금지되었다.
