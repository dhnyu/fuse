from pathlib import Path
import json, csv

A = Path(
    "/mnt/hdd002/dhnyu/fusedata/analysis_data/downstream_prediction/20261130_0145_phase2/academic_report"
)
p = json.loads((A / "manifest/MANUSCRIPT_PATHS.json").read_text())
summary = """# 학습된 공간장면 표현의 Downstream Predictive Utility: 한국어 연구 요약

작성 시각: 2026년 11월 30일 02:55 Asia/Seoul. 이 문서는 완료된 Phase 1 및 Phase 2 산출물을 다시 분석한 학위논문 심사 보조자료이다. 새로운 모델 학습, 임베딩 추론, target 구성 또는 학위논문 수정은 수행하지 않았다.

## 연구 목적과 평가 범위

기존 연구는 서로 다른 지리공간 객체와 환경 정보를 결합하여 공간장면(spatial scene)을 표현하고, 자기지도 대조학습으로 장면 간 유사성을 학습하였다. 이번 보충 연구는 그 유사성이 외부에서 관측한 지리적 현상의 예측에도 유용한지를 검토한다. 그럴듯한 검색 결과와 높은 예측력은 서로 다른 타당성 근거이다. 특정 변수의 예측력이 높다는 사실만으로 모든 목적의 공간장면 유사성이 타당하다고 결론 내릴 수 없다.

서울의 기존 9,000개 평가 장면과 10개 최종 representation configuration을 사용하였다. 각 장면은 500m × 500m observation window이며, encoder의 contrastive projection head 이전에서 얻은 256차원 L2-normalized embedding을 고정하였다. FM은 Foundation Model이 아니라 Full Model이다. 모델 비교에는 FM, FM-context(1/2), RM 및 7개 VM 구성이 포함되며, 과거 LEGACY 모델은 추가하지 않았다.

Downstream predictor는 Ridge regression과 cosine k-NN이다. Ridge는 임베딩에서 선형적으로 추출 가능한 정보를, k-NN은 학습된 cosine similarity 자체의 예측 활용성을 평가한다. Ridge의 표준화는 각 training fold 안에서만 수행하였다. k-NN에는 차원별 표준화를 적용하지 않았으며, 해당 CV split의 적격 training scenes에서 이웃을 다시 선택하였다. 좌표는 embedding에 추가하지 않고 별도 coordinate-only Ridge reference로만 사용하였다.

## 데이터와 공간 검증

독립 외부 target 11개는 2024년 SGIS, 2025년 생활인구, 2026년 공시지가, 2025년 ECOSTRESS 자료에서 구성되었다. 변수별 유효 표본 수는 다음과 같다.

| Target | 유효 장면 수 | 전체 9,000개 대비 |
|---|---:|---:|
| Total population | 2,025 | 22.5% |
| Households | 1,975 | 21.9% |
| Housing units | 1,746 | 19.4% |
| Establishments | 2,645 | 29.4% |
| Workers | 2,645 | 29.4% |
| Weekday daytime | 3,725 | 41.4% |
| Weekday nighttime | 3,039 | 33.8% |
| Weekend daytime | 3,872 | 43.0% |
| Weekend nighttime | 3,283 | 36.5% |
| Official land value | 3,108 | 34.5% |
| ECOSTRESS LST | 9,000 | 100.0% |

동일 target에서는 모든 모델이 동일 장면, 관측값 및 fold를 공유한다. 서로 다른 target은 유효 population이 다르므로 target 간 R² 차이를 정보의 본질적 예측 가능성 차이로만 해석하지 않았다. SGIS의 공개되지 않은 관측과 suppression은 실제 0과 구분하였다. 생활인구는 시간대별 총합이 아니라 유효 시간별 인구의 평균이다. 공시지가는 유효 가격이 있는 필지 지지면적의 면적가중 평균이며, 해결되지 않은 중첩 문제가 있는 장면은 제외되었다. LST는 QA/cloud 조건을 통과한 위성 관측시점들의 요약으로, 연속적으로 관측한 정확한 연평균 온도가 아니다.

주 평가인 buffered nested Spatial CV는 4km spatial blocks, 5개 outer folds, 5개 inner folds, 500m window-to-window buffer를 사용한다. 500m는 중심점 간 거리가 아니다. 원본 격자·필지·픽셀 지지체를 train/test가 공유하지 않도록 추가 제외하였다. Outer test labels는 hyperparameter selection에 사용하지 않았다. Random CV는 동일 population에 대한 보조 진단이다. 공간 분리 조건이 없는 Random CV는 서로 중첩되는 장면이나 원자료 지지체를 공유할 수 있다.

## 주요 실증 결과

총 440개 representation–target–predictor–CV 조합과 44개 reference 조합을 검증하였다. 1,630,772개 OOF 행에서 pooled 지표를 독립 재계산했으며, 3,388개 지표의 최대 절대 차이는 4.66 × 10⁻¹⁰으로 수치 허용오차 안이었다. 모델별 동일 population, 저장된 fold 및 각 적격 장면의 유일한 OOF prediction도 확인하였다.

| Target | FM Ridge R² | FM cosine k-NN R² |
|---|---:|---:|
| Total population | 0.178 | 0.228 |
| Households | 0.037 | 0.095 |
| Housing units | 0.480 | 0.320 |
| Establishments | 0.512 | 0.459 |
| Workers | 0.630 | 0.516 |
| Weekday daytime | 0.466 | 0.367 |
| Weekday nighttime | 0.236 | 0.276 |
| Weekend daytime | 0.255 | 0.278 |
| Weekend nighttime | 0.265 | 0.304 |
| Official land value | 0.270 | 0.394 |
| ECOSTRESS LST | 0.469 | 0.503 |

FM은 두 predictor 모두 11개 target 전체에서 training-fold mean 및 coordinate-only Ridge를 능가하였다. 그러나 최고 성능은 Ridge 4개, k-NN 3개 target에 한정되었다. 따라서 학습된 표현의 유용성은 지지되지만 FM의 보편적 우월성은 지지되지 않는다. 모든 target에 동일 가중치를 부여한 평균 R²는 FM Ridge 0.345, k-NN 0.340이다. 이는 서로 다른 population에서 계산한 지표의 기술적 요약이며 새로운 통합 test metric이 아니다.

경제활동 예측은 비교적 높았다. FM의 종사자 Ridge R²는 0.6305이고, FM-context(1/2)는 약 0.646으로 더 높았다. 인구·가구 예측은 상대적으로 낮았으며 semantic/environmental VM이 경쟁력이 있었다. 주택 수는 FM보다 VM-semantic-context가 높았다. 공시지가에서는 FM k-NN이 Ridge보다 높아 유사한 도시환경을 이용한 analogy의 가능성을 보였다. LST는 RM이 Ridge 약 0.515, k-NN 약 0.503으로 최고였다. RM과 FM의 LST k-NN 차이는 약 0.00084에 불과하므로 확정적 우월성으로 해석하지 않는다.

## Architecture와 predictor의 차이

Contextualization의 효과는 정보 구성에 따라 달랐다. MC1의 전체 entity modalities에서는 Ridge가 11개 중 10개 target에서 개선되었지만 k-NN은 4개에서만 개선되었다. MC2의 geographic representation에서는 establishments R²가 −0.056에서 0.270, workers가 0.005에서 0.295, weekday daytime이 0.029에서 0.250으로 상승하였다. 개별 객체의 상대위치·형태를 보완하는 관계적 구성이 도시 기능의 예측에 기여할 가능성이 있다. 다만 이는 관찰된 configuration 차이에 대한 해석이지 mechanism의 직접 검증은 아니다.

Semantic/environmental representation의 contextualization은 일관되게 유리하지 않았다. MC3 평균 R² 변화는 Ridge −0.019, k-NN −0.038이었다. 이 감소를 검증 없이 oversmoothing으로 단정할 수 없다. Partial contextualization 비교에는 fusion 구조 변화도 함께 포함되므로 placement 하나의 독립 효과로 해석하지 않는다.

MC8에서 VM-all-context에 scene-level raster branch와 vector–raster fusion을 더한 FM은 k-NN의 11개 target 모두에서 개선되었고 평균 증가량은 약 0.044였다. 이는 raster와 entity 표현의 상호보완성과 부합한다. 그러나 VM-all에도 entity-level environmental background가 있으므로 LC/DEM 정보가 전혀 없는 모델과의 비교가 아니며, LC와 DEM 각각의 독립 효과도 아니다.

FM에서는 k-NN이 7개 target, Ridge가 4개에서 높았다. Ridge는 임베딩 좌표와 target 사이의 전역적 선형 관계를 추정하고, k-NN은 similarity geometry의 국소 관계를 활용한다. 두 결과의 차이는 정보 접근 방식, 정규화, target 분포 및 이웃 구성에 영향을 받으므로 특정 정보의 존재·부재를 단정하는 검사는 아니다.

## 공간적 분리와 geographic analogy

FM의 Random-to-Spatial 평균 R² 감소는 Ridge 0.162, k-NN 0.387이었다. 예를 들어 k-NN total population은 0.700에서 0.228, households는 0.665에서 0.095, workers는 0.836에서 0.516으로 감소하였다. 공시지가는 0.781에서 0.394, LST는 0.795에서 0.503으로 달라졌다. 이는 인접 장면을 이용하는 평가와 공간적으로 떨어진 target을 예측하는 평가의 차이를 보여준다. 전체 차이를 spatial autocorrelation 또는 leakage 하나로 귀속할 수는 없다. Buffer와 support exclusion에 따른 training sample 감소도 함께 발생한다.

FM의 실제 예측 이웃은 target별 평균 거리가 약 11–14km였으며, query별 2km 이상 이웃 비중의 평균은 약 98%였다. 이는 먼 장면을 활용한 analogy가 실제 예측에 사용되었음을 보여주지만, 이번 CV가 2km 이웃 제한을 적용한 것은 아니다. 보고서는 성공과 실패 사례를 함께 제시한다. 높은 cosine similarity에도 target이 다를 수 있으며, 이웃 target의 이질성은 workers와 land value의 오차와 기술적 연관을 보였다.

기존 retrieval의 geographic-characteristic alignment와 downstream 성능은 모델 수준에서 연관되지만, validation loss와 effective rank가 downstream 순위를 일관되게 대체하지는 않았다. 비교 모델은 10개뿐이며 독립 무작위 표본도 아니다. 따라서 model-level correlation은 탐색적 근거이다.

## 한계와 심사에서 설명할 핵심

첫째, LST 외 target의 coverage가 제한된다. Total population의 적격 장면은 비적격 장면보다 건물 피복률과 POI 밀도가 높았다. 이는 평가 population의 공간환경이 선택되어 있음을 보여주지만, 구체적 결측 원인의 인과적 분해는 아니다. 둘째, areal interpolation은 원격자 내부의 균등 분포를 가정하며 공간단위와 위치에 민감할 수 있다. 셋째, 2024–2026년 자료가 혼합되어 temporal forecasting을 평가하지 않는다.

넷째, log-response를 역변환한 예측은 original-scale conditional mean과 같지 않다. 높은 관측값의 과소예측이 확인되지만 모든 오차를 변환만으로 설명할 수 없다. 다섯째, encoder pretraining도 서울 자료를 사용했으므로 unseen-city transfer를 입증하지 않는다. 여섯째, 반복 training seeds와 강력한 spatial interpolation 또는 외부 representation baseline이 없다. 작은 성능 차이를 확정적 superiority로 해석할 수 없다.

건물·도로·POI가 모두 없는 373개 장면은 VM 계열에서 동일한 벡터를 공유했다. FM과 RM은 이 집합을 각각 356개 벡터로 구분하지만 일부 ambiguity는 남는다. 동일 embedding만으로 서로 다른 target을 완전히 구분할 수 없다는 한계는 similarity와 prediction 양쪽에 관련된다.

심사에서는 “공간장면 유사성은 목적과 보존 정보에 따라 달라지는 다차원적 관계”라는 기존 논의에 이번 결과가 추가적인 경험적 근거를 제공한다고 설명할 수 있다. 다만 본 실험은 preliminary supplementary evaluation이며 기존 논문의 공식 범위를 변경하지 않는다. 핵심 결론은 frozen representation의 재사용 가능성, target-dependent configuration utility, similarity-based prediction의 가능성, 그리고 공간 분리 검증의 중요성이다.

## 근거와 재현성

상세 표·그림·인용 및 제한사항은 동시 생성된 영문 학술 보고서에 수록하였다. 수치 근거는 academic_report/tables/VERIFIED_POOLED_METRICS.csv, validation/METRIC_RECONCILIATION.csv 및 SCIENTIFIC_CLAIM_AUDIT.csv이다. 원래 Phase 2 산출물과 dissertation source는 변경하지 않았다. 관측시점 차이의 지역별 LST 편향, contextualization의 내부 mechanism, cross-city transfer는 미검증 분석 또는 후속 연구 과제로 남는다.
"""
Path(p["korean_summary"]).write_text(summary)
qa = [
    (
        "왜 downstream evaluation을 수행했는가?",
        "기존 spatial scene retrieval의 타당성과 외부 지리현상의 예측 가능성은 서로 다른 질문이다. 이미 학습된 frozen representation이 사회경제·환경 target에도 재사용 가능한지를 동일한 평가 protocol로 검토하였다.",
    ),
    (
        "학습된 representation은 prediction을 지원하는가?",
        "FM은 Spatial CV에서 두 predictor 모두 11개 target 전체에 대해 training mean과 coordinate-only reference를 능가하였다. Workers Ridge R²는 0.6305, LST cosine k-NN R²는 0.5025였다. 다만 성능과 해석 범위는 target별 eligible population에 한정된다.",
    ),
    (
        "왜 FM이 모든 target에서 최고가 아닌가?",
        "Representation이 보존하는 정보와 target이 요구하는 정보가 다르기 때문이다. FM은 Ridge 4개, k-NN 3개 target에서 최고였으며, semantic/environmental VM과 raster-only RM이 다른 target에서 더 높았다. 이 차이를 모든 modality의 결합이 항상 최적이라는 주장으로 단순화하지 않는다.",
    ),
    (
        "왜 geographic-only representation이 상대적으로 약한가?",
        "Relative position과 intrinsic geometry만으로는 도시환경의 기능적 차이를 충분히 구분하지 못할 가능성이 있다. Geographic-only 평균 R²는 Ridge 약 0.026, k-NN 약 0.035였다. 하지만 이러한 해석은 configuration 비교에 근거한 가설이며 semantic information의 독립 causal effect를 측정한 것은 아니다.",
    ),
    (
        "Relation-aware contextualization은 개선을 가져오는가?",
        "조건부로 그렇다. Geographic representation의 establishments Ridge R²는 −0.056에서 0.270으로 개선되었으나 semantic/environmental 구성에서는 평균적으로 감소하였다. 따라서 모든 modality나 predictor에 보편적으로 유리하다고 결론 내리지 않는다.",
    ),
    (
        "왜 RM이 LST에서 경쟁력 있는가?",
        "RM은 scene-level land cover와 DEM raster 정보를 표현하므로 지표 환경과 관련된 정보를 보존할 수 있다. RM의 LST Ridge R²는 약 0.515로 FM의 약 0.469보다 높았다. k-NN 차이는 약 0.00084에 불과하므로 확정적인 우월성으로 해석하지 않는다.",
    ),
    (
        "왜 Random CV가 Spatial CV보다 크게 높은가?",
        "Random partition은 가까운 장면, 중첩 observation windows 및 공유 target support를 train/test에 함께 둘 수 있다. Spatial CV는 이를 통제하면서 training population도 줄인다. FM 평균 R² 차이는 Ridge 0.162, k-NN 0.387이지만 이 전체 차이를 하나의 spatial autocorrelation 효과로 해석할 수 없다.",
    ),
    (
        "Cosine k-NN은 spatial scene similarity에 관해 무엇을 보여주는가?",
        "기존 cosine geometry를 직접 이용해 외부 target을 예측할 수 있다는 근거를 제공한다. FM은 land value에서 k-NN R² 0.394로 Ridge 0.270보다 높았다. 그러나 similarity가 높아도 target이 다른 실패 사례가 있어 모든 지리적 특성의 유사성을 보장하지 않는다.",
    ),
    (
        "다른 도시로 일반화할 수 있는가?",
        "이번 실험만으로 답할 수 없다. Encoder pretraining과 downstream evaluation 모두 서울을 대상으로 하였다. 검증한 것은 within-city spatially held-out target prediction이며 unseen-city transfer에는 별도 실험이 필요하다.",
    ),
    (
        "왜 eligible scene count가 낮은가?",
        "Suppression, 원자료의 관측 가능 범위, 공간·시간 coverage 기준 및 unresolved parcel overlap을 엄격히 구분했기 때문이다. SGIS는 약 19–29%, 생활인구는 약 34–43%, 공시지가는 약 35%가 적격이었다. 결측을 0으로 바꾸거나 성능을 높이기 위해 threshold를 변경하지 않았다.",
    ),
    (
        "보충 실험의 주요 한계는 무엇인가?",
        "제한된 coverage, 공간집계 가정, 관측연도 불일치, log-response inverse transformation 및 단일도시 pretraining이다. Encoder의 반복 seeds, 강력한 외부 supervised baseline 및 cross-city 평가도 없다. 공간 CV의 train/test 분리가 OOF residual 전체의 독립성을 의미하지는 않는다.",
    ),
    (
        "어떤 후속 연구가 필요한가?",
        "독립 도시와 관측기간에서의 transfer, 반복 encoder training 및 더 강력한 spatial baseline 비교가 필요하다. Original-scale regression과 다른 nonlinear probes를 통해 predictor inductive bias도 검토할 수 있다. 이러한 분석은 이번 보고서에서 실행한 결과가 아니라 future research이다.",
    ),
]
Path(p["defense_brief"]).write_text(
    "# Downstream Predictive Utility: 학위논문 심사 대비 문답\n\n작성: 2026-11-30 02:55 Asia/Seoul. 완료된 Phase 2 결과를 검증한 preliminary supplementary evaluation이며 학위논문 공식 결과를 변경하지 않는다.\n\n"
    + "\n\n".join(f"## {i}. {q}\n\n{a}" for i, (q, a) in enumerate(qa, 1))
    + "\n\n근거: 동시 생성 영문 academic report, VERIFIED_POOLED_METRICS.csv, METRIC_RECONCILIATION.csv 및 SCIENTIFIC_CLAIM_AUDIT.csv. 새 fitting·inference·target construction은 수행하지 않았다.\n"
)
claims = [
    (
        "5.1",
        "FM exceeds both minimal references for every target and both probes",
        "22/22 comparisons",
        "Table_7_references.csv",
        "Directly supported",
        "Restricted eligible populations",
    ),
    (
        "5.3",
        "FM is not universally best",
        "4 Ridge and 3 k-NN wins",
        "Table_8_best_models.csv",
        "Directly supported",
        "Single selected encoder runs",
    ),
    (
        "5.1",
        "FM workers Ridge R² is 0.63049696",
        "Recomputed OOF R²",
        "VERIFIED_POOLED_METRICS.csv",
        "Directly supported",
        "Rounded to .630 in main tables",
    ),
    (
        "5.1",
        "FM establishments Ridge R² is approximately .512",
        "Recomputed OOF R²",
        "VERIFIED_POOLED_METRICS.csv",
        "Directly supported",
        "Target-specific eligibility",
    ),
    (
        "5.2",
        "FM LST k-NN R² is approximately .503",
        "Recomputed OOF R²",
        "VERIFIED_POOLED_METRICS.csv",
        "Directly supported",
        "Acquisition mean, not continuous annual mean",
    ),
    (
        "5.2",
        "FM land value k-NN R² is approximately .394",
        "Recomputed OOF R²",
        "VERIFIED_POOLED_METRICS.csv",
        "Directly supported",
        "Parcel exclusions and inverse log",
    ),
    (
        "5.4",
        "MC1 improves Ridge in ten targets",
        "10/11 positive deltas",
        "Table_10_ablation_summary.csv",
        "Directly supported",
        "Not a causal estimate",
    ),
    (
        "5.4",
        "Geographic contextualization improves economic activity strongly",
        "MC2 establishments, workers and WD day",
        "ABLATION_RECALCULATED.csv",
        "Directly supported",
        "Independent training configurations",
    ),
    (
        "5.4",
        "Semantic contextualization is not uniformly beneficial",
        "MC3 negative mean changes",
        "Table_10_ablation_summary.csv",
        "Directly supported",
        "Mechanism not identified",
    ),
    (
        "5.4",
        "MC8 improves k-NN in all targets",
        "11/11 positive deltas",
        "ABLATION_RECALCULATED.csv",
        "Directly supported",
        "Raster branch and fusion jointly added",
    ),
    (
        "6.4",
        "Vector and raster information may be complementary",
        "MC7/MC8 improvements and RM LST performance",
        "Table_10_ablation_summary.csv",
        "Plausible interpretation",
        "Not separate LC or DEM causal effects",
    ),
    (
        "5.5",
        "FM k-NN exceeds Ridge in seven targets",
        "7/11",
        "Table_7_references.csv",
        "Directly supported",
        "No universal predictor superiority",
    ),
    (
        "5.6",
        "FM average CV R² gap is .1623/.3873",
        "Mean across targets",
        "CV_REDUCTION_SUMMARY.csv",
        "Directly supported",
        "Training size differs too",
    ),
    (
        "5.7",
        "Distant analogues contribute to prediction",
        "Mean distances approximately 11–14 km",
        "ANALOGY_SUMMARY.csv",
        "Directly supported",
        "No imposed 2 km candidate threshold",
    ),
    (
        "5.7",
        "Neighbor target dispersion associates with errors",
        "Within-target Spearman summaries",
        "ANALOGY_SUMMARY.csv",
        "Descriptive association",
        "Not causal",
    ),
    (
        "5.8",
        "Geographic-characteristic alignment associates with downstream utility",
        "Q–performance model correlations",
        "GEOGRAPHIC_ALIGNMENT_CORRELATIONS.csv",
        "Descriptive association",
        "Ten related configurations; exploratory",
    ),
    (
        "5.8",
        "Validation loss is not a universal downstream proxy",
        "Weak model-ranking correlations",
        "RETRIEVAL_PREDICTION_CORRELATIONS.csv",
        "Descriptive association",
        "Small nonrandom model set",
    ),
    (
        "6.7",
        "Eligible population differs in observed environment",
        "Building and POI medians differ",
        "ELIGIBILITY_DESCRIPTOR_COMPARISON.csv",
        "Descriptive association",
        "Missingness mechanism not identified",
    ),
    (
        "6.7",
        "373 empty-vector scenes share VM embeddings",
        "Input counts and exact-vector groups",
        "DUPLICATE_EMPTY_INPUT_EVIDENCE.csv",
        "Directly supported",
        "Other semantic duplicates are not all empty",
    ),
    (
        "6.7",
        "Raster models distinguish many empty-vector scenes",
        "356 distinct FM/RM vectors among 373 scenes",
        "DUPLICATE_GROUP_RASTER_DISTINCTION.csv",
        "Directly supported",
        "Residual duplicate groups remain",
    ),
    (
        "6.7",
        "Upper-tail underprediction is common",
        "Top-decile residual summaries",
        "TAIL_RESIDUAL_DIAGNOSTICS.csv",
        "Directly supported",
        "Cannot attribute entirely to log transform",
    ),
    (
        "6.3",
        "Information mixing may explain contextualization differences",
        "Possible explanation only",
        "Table_10_ablation_summary.csv",
        "Unverified hypothesis",
        "Not tested; explicitly qualified",
    ),
    (
        "6.7",
        "Acquisition timing may introduce spatial LST bias",
        "Heterogeneous filename clock times",
        "LST_ACQUISITION_COVERAGE.csv",
        "Unverified hypothesis",
        "Timezone and bias not established",
    ),
    (
        "6.7",
        "FM generalizes to unseen cities",
        "No cross-city experiment",
        "VERIFIED_POOLED_METRICS.csv",
        "Unsupported",
        "Excluded claim",
    ),
    (
        "6.5",
        "Spatial CV eliminates all dependence",
        "Overlapping evaluation scenes remain",
        "APPENDIX_LEAKAGE_COUNTS.csv",
        "Unsupported",
        "Excluded claim; train/test separation only",
    ),
    (
        "6.6",
        "Similarity is purpose-dependent",
        "Target-dependent model rankings",
        "SPATIAL_MODEL_RANKINGS.csv",
        "Plausible interpretation",
        "Evidence does not prove entire theoretical claim",
    ),
]
with (A / "validation/SCIENTIFIC_CLAIM_AUDIT.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(
        [
            "claim_id",
            "report_section",
            "scientific_claim",
            "supporting_result",
            "supporting_artifact",
            "evidence_strength",
            "interpretation_limit",
            "verification_status",
        ]
    )
    for i, (sec, c, r, a, e, l) in enumerate(claims, 1):
        w.writerow(
            [
                f"C{i:02d}",
                sec,
                c,
                r,
                str(A / "tables" / a),
                e,
                l,
                "EXCLUDED_UNSUPPORTED"
                if e == "Unsupported"
                else "QUALIFIED_NOT_VERIFIED"
                if e == "Unverified hypothesis"
                else "CHECKED",
            ]
        )
print("Companions and", len(claims), "claims written")
