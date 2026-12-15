# Spatial Scene Representation

논문 절 번호로 코드를 찾는다. 예를 들어 `R/sec_4_2_spatial_scene_retrieval/`은 검색 사례와 그림, `python/sec_4_2_spatial_scene_retrieval/`은 순위 계산과 지도 도구, `targets/sec_4_2_spatial_scene_retrieval.R`은 실행 순서를 담는다. [전체 대응표와 DAG](blueprint/targets_implementation_blueprint.md)

## 환경과 입력

저장소 루트에서 `conda activate rgeo`로 R과 Python을 함께 활성화한다. R은 targets, crew, data.table, arrow, sf, terra, ggplot2, yaml, jsonlite, png, rsvg를 사용한다. Python은 NumPy, SciPy, pandas, PyArrow, PyYAML, Shapely, Zarr, Numba, scikit-learn, umap-learn, PyTorch를 사용한다. 학습은 CUDA GPU 두 개와 NCCL을 사용한다.

외부 루트는 `/mnt/hdd002/dhnyu/fusedata`다. 원본은 original_data, 변환 자료는 main_data, 서울 자료는 study_data에 있다. 기존 모델은 experiments/ablation10_20261119에 있다. 분석에는 config/study.yml의 임베딩·지시자·표본과 논문 reduced의 template/materials가 필요하다.

## 논문 분석

```sh
Rscript -e 'targets::tar_make()'
Rscript -e 'targets::tar_make(names = rankings)'
Rscript -e 'targets::tar_read(representation_results)'
```

기본 실행은 CPU만 사용한다. 결과 경로는 analysis_data/dissertation 아래에 매번 새로 만들며 최신 파일은 tar_read로 찾는다. 기존 가중치의 GPU 추론은 `PYTHONPATH=python python tests/check_embeddings.py`로 모델별 여섯 장면을 확인한다.

## 새 실험

config/train.yml은 **37개 장면으로 구성된 실행 예제**다. 학습 32개 중 일부 관측창이 겹치며 검증 2개, 평가 3개만 있다. 실제 실험은 새 output_root와 dataset_id, 학습 예산, 증강 횟수, 검증·평가 수를 지정한다. dataset.centers에는 직접 지정한 중심 목록 또는 config/models.yml의 scene_index에 적힌 Parquet 경로를 넣는다. 논문 표본을 쓰면 기존 ID와 분할을 읽는다.

```sh
export STORE=/mnt/hdd002/dhnyu/fusedata/targets/dissertation-training
# 공간 관측, 지시자 및 텐서까지만
Rscript -e 'targets::tar_make(names=c(training_data,new_descriptors),script="_targets_training.R",store=Sys.getenv("STORE"))'
# 학습, 검증 및 추론 포함
Rscript -e 'targets::tar_make(script="_targets_training.R",store=Sys.getenv("STORE"))'
```

같은 입력과 설정에서 중단된 학습을 재개할 때만 두 번째 명령 앞에 `FUSE_RESUME=1`을 붙인다. 예제의 평가 장면 수로는 Top-10을 계산할 수 없다.

## 독립 작업

- 원본 변환은 [전처리 안내](scripts/preprocess/README.md)를 따른다. 서울 자료 갱신은 `Rscript scripts/run_maintenance_targets.R`로 별도 실행한다.
- FM-sum은 config/fm_sum.json과 scripts/fm_sum_train.py, scripts/fm_sum_evaluate.sh를 사용한다. downstream prediction은 config/downstream_prediction.yml의 별도 store로 `_targets_downstream_prediction.R`을 실행한다. 기존 결과를 보호하도록 쓰기 전에 새 실험 경로와 필요한 입력을 확인한다.
- 소형 검사는 `Rscript tests/research.R`와 `PYTHONPATH=python python -m pytest -q tests`로 실행한다. 그래프는 `Rscript tools/targets-network/render_targets_network.R`로 생성한다.
