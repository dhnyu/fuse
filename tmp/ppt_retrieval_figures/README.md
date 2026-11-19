# Spatial scene retrieval 발표용 임시 그림

## 목적과 범위

입력 요청: 9,000개 evaluation scene의 Standard / Non-local Rank-1 차이를 보여주는 다양한 PPT용 고해상도 그림과 설명 메모 제작. 논문 수정 작업이 아니다.

생성 시각 (Asia/Seoul): 2026-10-20T01:05:31.938104+09:00

Git commit: 851efd0c94120ff250f34502fceba73a45080281

개별 그림 9개 + 종합 그림 1개, 총 **10개**를 PNG / SVG / PDF로 제공한다. 개별 PNG는 **3840×2160**, 종합 PNG는 **4800×2700**이며 모두 16:9, 300 dpi, 불투명 흰색 배경이다. Noto Sans CJK KR Regular를 사용했다. 기존 TTC에서 한국어 face를 임시 추출했으며 폰트를 설치하지 않았다. Standard는 녹색 `#26834A`, Non-local은 빨간색 `#BF3D3D`로 통일했다. 거리 누적막대의 색은 거리 구간, 후보 변경 막대의 보라색/회색은 변경/유지를 뜻한다.

## 입력 데이터와 선택 이유

최종 입력 디렉터리:
`/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/fm_retrieval_behavior/20260924_0352_full`

- `master_query_table.parquet`: 실제 그래프의 최종 입력. 18,000행 = 9,000개 고유 query × 2 modes. `query_scene_id`, `mode`, `rank1_scene_id`, `rank1_similarity`, `rank1_distance_m`, `rank1_distance_km` 사용.
- `rank1_transition_standard_to_nonlocal.csv`: 9,000개 query별 전환 결과와 재대조. `similarity_drop`는 이번 정의 Standard − Non-local과 같고, `delta_sim`은 부호가 반대이므로 혼동하지 않았다.
- `audit_manifest.json`, `output_checksums.json`, `independent_acceptance_checks.csv`: 출처, 파일 체크섬, 기존 acceptance 확인.
- 앞선 `20260924_0350_full` 및 pilot 폴더는 사용하지 않았다. 기존 감사 보고서가 최종 디렉터리로 명시한 `20260924_0352_full`을 선택했다. 두 장면만 선택한 앞선 PPT composite 자료도 모집단 통계 입력으로 사용하지 않았다.

추가 독립 대조 입력:
`/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_query_bands/s10all_0d929355b8cad37b85860e2c/bands.parquet`

저장된 `configuration=cmp_FM`, `rank=1` 레코드 18,000개를 읽어 모든 후보 ID, 유사도, 거리가 master table과 **정확히 일치**함을 확인했다. 모델 학습·추론·embedding 내적·ranking 재계산을 수행하지 않았다. 기존 결과의 통계 집계 및 동일 query 간 차이 계산만 수행했다.

논문 대조 문서 (읽기 전용):
`/members/dhnyu/dhnyu-masters-dissertation/template/sections/chapters/results/03-spatial-scene-retrieval.typ`

## 생성 그림과 설명

각 파일 옆의 같은 이름 `.txt`에 설명 메모가 있다. 같은 이름 `.svg`, `.pdf`는 벡터 형식이며 SVG 글자는 경로로 저장되어 폰트 의존성이 없다.

| PNG | 전달 메시지 / 용도 |
|---|---|
| [rank1_similarity_ecdf](figures/rank1_similarity_ecdf.png) | 분포 전체와 유사도 0.90 이상의 비율을 비교한다. 평균만 제시하는 것보다 전체 이동과 상위 꼬리 차이를 명확히 보여준다. |
| [rank1_similarity_hist](figures/rank1_similarity_hist.png) | 같은 구간 경계로 정규화한 histogram. 각 막대 높이는 전체 query 중 해당 구간의 비율이다. 두 분포의 폭과 꼬리를 비교한다. |
| [rank1_similarity_violin](figures/rank1_similarity_violin.png) | Violin은 KDE로 평활한 형태이고 흰 점과 굵은 선은 실제 중앙값/IQR이다. 범위 밖 외삽은 하지 않는다. 정확한 누적 비율 비교에는 ECDF를 권장한다. |
| [rank1_similarity_delta_hist](figures/rank1_similarity_delta_hist.png) | 같은 query ID끼리 연결해 Standard − Non-local을 계산했다. 첫 histogram 구간에는 정확히 0인 값과 작은 양수 감소량이 함께 포함되며, 0의 비율은 별도로 표기했다. |
| [rank1_similarity_hexbin](figures/rank1_similarity_hexbin.png) | 9,000개의 짝을 hexbin으로 집계한다. 대각선 아래는 Non-local 점수가 더 낮은 query이며, 대각선 위의 동일 점수와 후보 ID 유지 여부는 별개다. 색상은 로그 query 수이다. |
| [rank1_distance_ecdf_log](figures/rank1_distance_ecdf_log.png) | 거리 ECDF의 가로축을 로그로 표시하여 매우 짧은 Standard 거리부터 수십 km까지 함께 보여준다. 250 m, 2 km, 10 km 보조선을 포함한다. 거리는 EPSG:5186 중심 간 평면거리이다. |
| [rank1_distance_boxplot_log](figures/rank1_distance_boxplot_log.png) | 실제 거리의 사분위수와 5/95 백분위수를 로그 축에 표시한 boxplot이다. 수염 밖의 점은 제외 데이터나 오류가 아니라 나머지 관측치다. |
| [rank1_distance_stackedbar](figures/rank1_distance_stackedbar.png) | 각 모드 9,000개 query를 네 가지 서로 겹치지 않는 거리 구간에 배분했다. 거리 재분배를 가장 빠르게 이해할 수 있다. 색상은 거리 구간이며 모드는 행으로 구분한다. |
| [rank1_candidate_change_bar](figures/rank1_candidate_change_bar.png) | 후보 ID가 달라진 비율과 유지된 비율을 보여준다. 변경은 6,849/9,000=76.1%. 점수 감소 여부와 혼동하지 않도록 ID 변경으로 정의한다. 보라색/회색은 변경/유지 상태이다. |
| [retrieval_behavior_multipanel](figures/retrieval_behavior_multipanel.png) | 유사도 ECDF, 동일 query 감소량, 거리 ECDF, 거리 구간 비율을 한 장에 통합했다. 전체 비교를 소개하거나 개별 그림 뒤에 요약하기 좋다. 상세 설명에는 개별 그림을 권장한다. |

## 발표용 추천 3개

1. **rank1_distance_stackedbar.png** — 가장 직관적인 단일 비교. Standard에서 250 m 미만 60.8%, Non-local에서 10 km 이상 46.4%로 바뀌는 구성을 바로 읽을 수 있다. 비전공 청중에게 Standard vs Non-local 차이를 설명하는 첫 그림으로 가장 추천한다.
2. **rank1_similarity_ecdf.png** — 유사도 분포 전체와 ≥0.90 비율 20.4%→2.1%를 동시에 보여준다. 거리 제한 뒤 유사도 분포가 낮아지는 현상을 설명하기 좋다. ECDF는 곡선이 왼쪽일수록 낮은 값이 많다는 점을 구두로 설명하면 좋다.
3. **retrieval_behavior_multipanel.png** — 유사도·동일 query 감소량·거리·거리 구성 네 관점을 한 슬라이드에 정리한다. 개별 설명 후 결론 슬라이드에 권장한다. 큰 강의실에서는 1, 2번 개별 그림을 먼저 사용하는 편이 읽기 쉽다.

76.1% 자체를 강조할 별도 슬라이드에는 `rank1_candidate_change_bar.png`가 적합하다. 동일 query의 변화가 핵심이면 `rank1_similarity_delta_hist.png` 또는 `rank1_similarity_hexbin.png`로 대체할 수 있다.

## 요약수치와 데이터 점검

| 지표 | Standard | Non-local |
|---|---:|---:|
| 평균 Rank-1 유사도 | 0.802 | 0.691 |
| 중앙값 Rank-1 유사도 | 0.796 | 0.682 |
| 유사도 ≥0.90 | 20.4% | 2.1% |
| 거리 중앙값 | 0.164 km | 9.314 km |
| 거리 <250 m | 60.8% | 0% |
| 거리 <2 km | 76.1% | 0% |
| 거리 ≥10 km | 11.3% | 46.4% |

- 후보 변경: **6,849 / 9,000 (76.1%)**; 유지: **2,151 (23.9%)**.
- 같은 query 유사도 감소량: 중앙값 **0.094**, 평균 **0.111**.
- 실제 점수 감소: **6,833 / 9,000 (75.9%)**; 점수 동일: **2,167 (24.1%)**. 후보가 바뀌어도 점수가 같은 query가 **16개**이므로, ID 변경률과 점수 감소율은 다르다.
- 논문 평균/중앙값/IQR/비율 총 22개가 해당 반올림 자리까지 모두 일치한다. 전수 ID pairing, 결측/비유한 값, Standard 후보 수 8,999, Non-local 거리 ≥2 km, 감소량 비음수, 거리 구간 총합을 확인했다.
- 표의 모든 방향성은 원자료와 일치한다. `data_check/thesis_comparison.csv`, `summary_statistics.json`, `distance_category_counts.csv`, `validation.json`에 세부 수치와 입력 SHA-256이 있다.

## 해석과 주의 사항

- 거리 구간은 `[0,250 m)`, `[250 m,2 km)`, `[2 km,10 km)`, `[10 km,∞)`이다. 2 km, 10 km 경계는 오른쪽 구간에 포함한다.
- 거리는 EPSG:5186 중심 간 평면거리이며 이동거리나 보행시간이 아니다. 로그 거리 축은 원래 km 값을 그대로 표시하고 값에 상수를 더하지 않았다.
- Non-local은 Standard 후보 집합의 부분집합이므로 최대 유사도가 증가하지 않는 것은 설정상 기대되는 성질이다. 관측된 감소량과 분포 이동을 설명하는 그림이며, 감독학습 정확도나 인과 효과의 검정이 아니다.
- histogram은 각 모드 전체 query 수로 정규화한다. Delta의 첫 구간에는 정확히 0인 query와 작은 양수 감소량이 함께 포함된다. 별도 annotation에 정확한 0 비율을 표시했다.
- violin만 KDE 평활을 사용한다 (Matplotlib 기본 Scott bandwidth). 원자료 범위 안에서만 그렸으며 다른 그림은 저장된 값의 경험적 집계다. violin의 극단값 근처 형태보다 정확한 tail 비율에는 ECDF를 사용한다.
- 백분율을 소수 한 자리로 표시하므로 합계가 반올림 때문에 100.0%와 미세하게 달라질 수 있다. 정확한 집계는 CSV에 있다.
- 모든 10개 최종 PNG를 contact sheet로 확인하고 종합 그림과 추천 개별 그림을 열어 검토했다. 한글/축/범례/annotation의 표시와 잘림을 점검했다. 입력 파일 해시는 작업 전후 동일하다.

## 재현

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python /members/dhnyu/fuse/tmp/ppt_retrieval_figures/scripts/render_figures.py --output /members/dhnyu/fuse/tmp/ppt_retrieval_figures_new
```

기존 PNG가 있는 출력 폴더에는 실행하지 않도록 보호한다. 새 폴더를 사용한다. Python numpy, pandas, pyarrow, matplotlib, Pillow, fontTools 및 시스템 Noto Sans CJK Regular를 사용한다. 입력 결과를 다시 계산하는 기존 audit producer는 실행하지 않는다.

## 최종 판정

PASS. 발표용 산출물만 요청된 임시 디렉터리에 생성했다. dissertation/Typst, accepted artifacts, 연구 코드, targets pipeline을 수정하지 않았다. targets 실행과 학습/추론은 이번 작업 범위에 해당하지 않아 수행하지 않았다. commit/push 없음. 알려진 미해결 데이터 불일치 없음.
