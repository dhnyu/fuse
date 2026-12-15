# 논문 중심 연구 파이프라인

학위논문 reduced의 방법과 최종 모델 비교가 본 연구다. 분석과 새 학습의 접점은 파일이다. 서울 유지보수, FM-sum 및 downstream prediction은 독립 실행하며 본 연구에 연결하지 않는다.

## 코드 위치

R/과 python/에서 같은 절은 같은 sec_장_절_제목 경로를 쓴다. targets/는 해당 절의 계산 순서만 선언한다.

| 절 | 구현 |
|---|---|
| 3.1 Overview | 장면별 공간 관측 |
| 3.2 Encoders for Four Entity Modalities | 위치, 기하, 속성, 국소 환경 |
| 3.3 Encoders for Geospatial Entities | 관계, 융합, 문맥화 |
| 3.4 Scene Representation | 최종 인코더와 집계 |
| 3.5 Contrastive Learning of the Scene Encoder | 증강, 텐서 구성, 학습과 추론 |
| 4.1 Experimental Setup | 분할, 검증, 실험 기록 |
| 4.2 Spatial Scene Retrieval | 순위, 사례와 Inspector |
| 4.3 Representation Analysis | FM 공간 분석, 지시자별 Q |
| 4.4 Model Comparison and Ablation | 일치율과 대응 비교 |
| 부록 A–C | 증강 강도, 범례 및 모델 대비, 장면 지시자 |

각 절의 그림과 표는 그 절의 visualization.R과 tables.R에서 만든다. 공통 입출력과 여러 절의 그림 스타일만 common에 둔다.

## 두 실행 경로

- _targets.R은 기존 장면 ID·좌표, 선택된 임베딩과 지시자를 읽는다. 검색 순위에서 사례, Q, 모델 비교로 이어진다. FM의 투영·공간 통계는 독립적으로 계산한다. 실행 중 GPU를 사용하지 않는다.
- _targets_training.R은 전처리 자료와 명시적 분할에서 관측과 관계를 만들고 학습 전용 통계, 증강, 고정 검증 질의, 모델 입력을 준비한다. 검증으로 선택한 체크포인트에서 원본 장면을 추론한다. 원자료 변환은 scripts/preprocess, 서울 자료 갱신은 _targets_maintenance.R에서 수행한다.

## 인터페이스와 확인

scene_id가 좌표와 배열 행의 기준이다. CSV의 scene_id, center_x, center_y와 모델별 embeddings.npy를 함께 보관한다. 지시자는 scene_id를 가진 Parquet와 정의 사전을 쓴다. 체크포인트에는 모델과 어휘에 맞는 online_model이 필요하다. 설정과 출력 위치는 config에 둔다.

변경한 경로에서 구문, 작은 계산 예제, targets 그래프와 대표 결과를 확인한다. 공간 단위·ID·분할·차원, 입력 손상, 실패 전파와 GPU 경합을 점검한다. 데이터 처리 과정마다 같은 검사를 반복하지 않는다.

## 실제 선언과 결과

```text
study_files → setup_results
            → rankings → retrieval_cases, inspector, appendix_b
            → descriptors ─┐
                rankings ──┴→ similarity → model_comparison_results (+ rankings)
            → embedding_space, variogram
embedding_space + variogram + similarity + descriptors → representation_results

spatial_files → splits → scenes → observations → training_data → checkpoint
                           └→ new_descriptors                      ├→ validation_results
                                                                  └→ embeddings
```

분석 선언은 12개, 신규 경로는 9개다. 관계는 관측 장면에서 함께 계산한다. training_data는 spatial_files의 설정과 구현도 입력으로 받는다. 학습 중에 검증하며 validation_results는 선택 기록을 읽는다. 논문 분석이 신규 실험을 자동으로 채택하지 않는다.

1장의 예시와 §3.3 및 부록 A의 설정표는 setup_results에서 각 절의 함수를 호출한다. §4.1의 곡선은 논문에 실린 측정값을 사용한다. §4.2–4.4 및 부록 B의 지도는 기존 지도 자산과 새 분석을 조합한다. 부록 C는 기존 지시자 사전을 읽거나 새 관측으로 같은 열의 Parquet를 만든다.

실험별 입력과 파일은 외부에 둔다. 신규 학습은 config/models.yml의 모델 설정, config/train.yml의 분할과 예산, config/augmentation.yml의 증강 설정을 쓴다. 기존 모델의 설정 식별자는 난수 시드에 영향을 주므로 유지한다. 기존 입력 형식을 읽는 코드는 체크포인트 검증 및 보충 연구에 필요하다.
