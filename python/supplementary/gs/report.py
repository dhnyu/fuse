import base64
import re
import subprocess

import pandas as pd
from scene import U, V, free
from statistics_gs import group


def read(k):
    return pd.read_csv(V / (k + ".csv"), keep_default_na=False, na_values=[""])


def table(d):
    d = d.reset_index().fillna("—")

    def line(vals):
        return (
            "| "
            + " | ".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vals)
            + " |"
        )

    return "\n".join(
        [line(d.columns), line(["---"] * len(d.columns))]
        + [line(x) for x in d.itertuples(index=False, name=None)]
    )


def avg(k):
    d = read(k)
    d["model"] = d.model.map(group)
    return d


z = read("means").set_index("group")
base = [
    "G0",
    "G0-equal",
    "G1",
    "G5-Init",
    "G5",
    "FM-Init",
    "FM",
    "GS0_0.5",
    "GS1_0.5",
    "GS2_0.5",
    "Null_0.5",
    "Residual_0.5",
]
learn = ["A", "B", "D", "Dp", "Random", "Ext"]
best = [k + "_best" for k in learn]
allrows = base + best


def report(rows, cols, sd=False):
    return table(
        pd.DataFrame(
            {
                k: [
                    f"{z.loc[r, k + '_mean']:.4f}"
                    + (
                        f" ± {z.loc[r, k + '_std']:.4f}"
                        if sd and pd.notna(z.loc[r, k + "_std"])
                        else ""
                    )
                    for r in rows
                ]
                for k in cols.split()
            },
            index=pd.Index(rows, name="Model"),
        )
    )


p = read("paired")
h = read("epochs")
h["model"] = h.name.str.split("-").str[0]
run = read("runs")
cross = (
    avg("cross")
    .groupby("model")[["hit1", "hit5", "hit10", "mrr", "ce", "margin"]]
    .mean()
)
pert = avg("perturbation").pivot_table(index="model", columns="test", values="mean")
check = avg("grid100").groupby("model").mean()
sel = (
    h[h.epoch.isin([0, 1, 5, 10, 20, 50, 100, 150, 200])]
    .groupby(["model", "epoch"])[["joint", "overlap", "turnover", "rank"]]
    .mean()
)
controls = ["G0-equal", "GS0", "GS1", "GS2", "Null", "Residual", "Dp_init", *best[:-1]]
runs = run.set_index("name")[["best", "semantic", "peak", "rho", "seconds", "MiB"]]
v = read("results")


def rows(kind):
    return [f"{k}_{c}" for k in kind for c in ["init", "semantic", "best", "final"]]


primary = "B5 Rbuf axis R50 KDE B4joint R4joint P4joint"
url = "http://127.0.0.1:8907/"
body = rf"""# 속성의 위치를 보존하면 어떤 이웃을 찾는가

**Semantic-weighted Fourier Scene Encoder · 서울 500 m · 2026.12.27**

[모델 비교]({url}?tab=models&q=20) · [Epoch 추적]({url}?tab=epoch&q=20) · [가중치]({url}?tab=weight&q=20) · [속성 교란]({url}?tab=perturb&q=20)

## 1. Executive Summary

**대표 벡터 인코더로 GS2, λ=0.5를 추천한다.** 속성별 위치를 남겨 두면 동일한 기하와 속성 구성만 제공한 Null보다 세 유형의 결합 대응이 높았다. GS1은 125 m 격자에서 가장 강한 경쟁자다. 평가 격자를 100 m로 바꾸면 도로·POI의 순위가 뒤집힌다. 단일 모델이 모든 항목에서 우세하다는 증거는 없다.

GS2는 G0-equal 대비 건물 IoU 0.1365→0.1300, 도로 IoU 0.1141→0.0957, POI KDE 0.5273→0.5306이었다. 기하와 속성을 모두 중시한다는 전제에서 추천한다. 도로 자체의 정확한 중첩이 목적이면 G0-equal을 유지한다. 학습 모델 중 D′는 강한 대조군이지만, 같은 구조의 Init보다 기하와 의미를 동시에 개선하지 못했다.

**Table 1. Non-local top-five correspondence on the evaluation gallery.** 전 지표 ↑. B5는 5 m 건물 IoU, Rbuf는 도로 buffer IoU, axis는 도로 축 방향, R50은 50 m 배치, KDE는 POI 밀도다. B/R/P4joint는 4×4 셀과 범주를 함께 비교한다. 학습 모델은 seed 평균, best는 Best-CL이다. Dp는 D′, Random은 lookup만 동결, Ext는 확장 속성이다.

{report(allrows, primary)}

## 2. 기존 G0–G10과 연구 질문

G0는 유형별로 복소 계수를 합산한다. G0-equal은 유형 크기를 맞춘다. G1은 훈련 PCA, G2는 선형, G3는 MLP, G4는 projection을 더했다. GeoAug의 G5–G10은 동일 MLP에서 확대·회전·삭제 조합과 양성 쌍을 바꿨다. G5는 단일 변환과 원본을 짝지었다. 장면 재식별의 개선이 곧 도로·건물·POI 배치 개선으로 이어지지 않았다. 이번에는 **속성이 어디에 있는가**를 추가하고 구성, 위치 결합, 학습 효과를 순서대로 분리한다.

원본 보고서는 reports/20261227_1232_geometry500 및 reports/20261227_1305_geoaug의 FINAL_REPORT.html이다. 공통 9,000개 원본에서 기존 임베딩도 다시 채점했다. FM은 배경·raster·관계 구조 등 입력과 용량이 다르며 단일 실행이다. G5의 역사적 체크포인트는 E143/175/200이다. 이번 Best-CL과 후보 검증셋이 다르다.

## 3. 이론적 근거

장면 중심을 뺀 좌표를 500 m로 나눈다. 객체별 중심화 없이 건물 면적, 도로 호장, 점 질량을 각각 적분한다. 주파수는 0.5–50 기하 간격 8개 및 [0,π) 16방향이다. 한계 파장은 1,000 m와 10 m이며 연속적인 해상도 보장을 뜻하지 않는다.

$$F_i(ω)=∫ exp(-2πⅈω^T x)\,dμ_i(x),\quad H_t=∑_i [1;e_i]F_i^T.$$

실수 속성 벡터와 두 번째 인자에 선형인 Hermitian 내적을 쓰면

$$\operatorname{{Re}}\langle H_A,H_B\rangle_F=∑_{{i,j}}(e_i^T e_j)\operatorname{{Re}}(F_i^*F_j).$$

즉 원시 공간에서 같은 속성인 기하끼리 선택적으로 비교할 수 있다. 두 객체의 속성을 바꾸면 차이는 $(e_1-e_2)(F_1-F_2)^T$ 이다. 동일 속성, 동일 표본 응답, 상쇄에서는 구별되지 않는다. 질량 정규화는 유형별 상수를 곱하며, L2 뒤에는 분모가 바뀐다. 비선형 A/B 출력에 항별 내적 해석을 적용할 수 없다. 객체 대응·위상 관계를 명시적으로 복원하지도 않는다.

## 4. 실제 데이터와 ID 감사

EPSG:5186, 2,421/1,000/9,000개 훈련·검증·평가 창을 기존 scene_id 순서로 사용했다. 96개 P3 shard의 observed_geometry와 source_entity_id를 읽었다. 서울 및 경계 보완 원천의 building_feature_id, LINK_ID, NF_ID는 유형 내 유일하다. 증강 쪽은 G5 WKB 순서를 원천 레코드와 전수 대조한 후 변환에서 살아남은 인덱스로 ID를 추적했다. 모든 P3 객체의 공통 속성 코드를 ID로 재확인했다. 동일 좌표 POI도 구별된다.

**Table 2. Training observation coverage.** 중복 창에서는 관측별 집계다.

| 필드 | 관측 / 총수 | 정상 범주 수 |
|---|---:|---:|
| A9 용도 |580,760 / 738,115|34|
| A11 구조 |580,501 / 738,115|20|
| footprint / 관측 연면적 |738,115 / 579,191 (각 분모 738,115)|연속|
| ROAD_RANK / ROAD_TYPE / LANES |각 78,457 / 78,457|7 / 5 / 8|
| POI L1 / L2 / L3 |1,573,538 / 1,573,538 / 1,572,824 (각 분모 1,573,538)|4 / 17 / 195|
| POI L4 / L5 / L6 |532,606 / 45,291 / 0|302 / 112 / 0|

건물 용도 21.32%가 결측이다. 도로 등급이 둘 이상인 훈련 창은 전체의 34.74%다. 훈련 원본 정상 범주 외는 OOV, 원자료 누락은 MISSING, 진단용 가림은 MASK로 분리한다. 삭제와 창 밖 객체는 기여하지 않는다. 모델은 결측 기하를 유지하며 의미 평가에서는 예약 범주를 제외한다.

전 split의 GIS 재절단에만 추가된 관측은 B 343, R 38, P 620개였다. POI의 경계까지 최대 거리는 0.0478 m, 추가 도로 길이는 최대 2.97 m다. membership.R의 sf::st_as_text 기본 자릿수로 6자리 좌표가 0.1 m까지 반올림되는 것을 확인했다. 같은 정밀도의 창으로 검사하자 추가 객체 1,001개 모두 탈락했다. shard 전체 합집합 필터를 완전히 재실행한 인과 증명은 아니다. **원본 P3, 증강 G5 방식**을 보존해 원천 ID는 일치하지만 경계 모집단 차이가 남는다. 평가 원본에서 차이를 보인 창은 234/19/249개다.

## 5. 수학 및 수치 검증

유형별 순수 DC $D_t$는 면적/250000, 길이/500, 개수다. 기하는 log1p(D), 의미 DC는 범주 질량/D, AC는 실수부·허수부를 각각 D+10⁻¹²로 나눈다. 부호 있는 의미 DC로 나누지 않는다. 같은 유형이 비면 입력은 0이다. 빈 장면 373개에서는 원시 cosine을 0으로 처리하고, MLP에는 bias 출력이 가능하다. 완전 동점은 행 인덱스 순서로 처리하되 장치별 마지막 자리 차이가 생긴 경우 저장된 GPU 순위를 유지했다. 빈 장면의 순위를 지리적 근거로 해석하지 않는다.

합성 및 실제 표본의 최대 절대 오차는 객체 합 4.77e−14, 순서 4.98e−14, 질량 2.67e−15, 범주 사전 집계 forward 6.40e−14, gradient 7.11e−14, 내적 4.67e−12였다. 전수 원본·재생 뷰와 기존 복소 합의 차이는 저장 전 최대 3.15e−8, complex64 저장 후 원본 최대 2.29e−4였다. 후자는 큰 POI 계수의 절대량이다. G0-equal 정규화 후 허용오차 2e−6 검사를 통과했다. 원시 합의 상수 채널은 대수적으로 같다. 유한 정밀도에서 bitwise 일치를 주장하지 않는다.

## 6. 아키텍처와 차원

~~~text
P3 관측 / G5 변환 → 원천 ID + clipped B/R/P
                           ↓
                  category × 129 complex
                   ↙                  ↘
       Σ categories → 3 × 257     lookup → 12 × 257
                   ↘                  ↙
             A/B 공동 인코딩 또는 D/D′ 블록별 정규화
~~~

**Table 3. Scene encoders and parameter counts.** 각 유형 3개 예약 행 포함 37+10+20=67채널. 학습형은 유형이 겹치지 않는 67×4 테이블이다.

|모델|입력 → 출력|학습 / 고정 파라미터|
|---|---|---|
|GS0|771 + 67 = 838|0|
|GS1|771 + 21×67 = 2,178|0|
|GS2 / Null|771 + 67×257 = 17,990|0|
|Residual|771 + 67 + 67×257 = 18,057|0|
|A|15×257 → 256 → 128|1,020,812 / 0|
|B|공유 257→64→32, 15×32→256→128|175,532 / 0|
|D|동결 G5 128 + 의미 3084→256→128|823,436 / 231,040|
|Dp|G0-equal 771 + 같은 의미 128|823,436 / 0|
|Random|Dp의 lookup 고정|823,168 / 268|
|Ext|Dp에 A11·ROAD_TYPE·L3 추가|824,340 / 0|

MLP는 Linear, LayerNorm, GELU, Linear 순서다. B는 순수 3개 다음 유형별 4개씩 배치하고 첫 열에 DC를 둔다. 채널 위치로 유형을 구분한다. D와 D′는 최종 cosine에 고정 블록도 들어가지만 gradient는 의미 경로에만 흐른다. 두 블록이 모두 유효하면 직접적인 cosine 미분 계수는 0.5이고 softmax의 분모도 변한다. 고정 분기와 의미 분기를 따로 저장했다. Ext는 D′와 동일한 초기 주 lookup·MLP를 쓰고 추가 226×4 테이블의 응답을 더해 √2로 나눈다. 범주만 추가했다. 연면적과 차로 수는 미도입이며 연면적을 향후 쓸 때는 관측 비율을 변환 면적/(축척²×원면적)로 보정해야 한다.

## 7. 캐시 및 계산 비용

범주별 복소 합에 lookup을 좌곱한다. 같은 범주 내 가중치가 일정하므로 정확한 방식이다. ragged 원천 객체를 매 epoch 읽지 않고 67행 dense complex64로 저장했다. 학습 9뷰, 검증·평가 각 7뷰의 기본 계수 파일 합은 {sum((U / (k + "_bank.npy")).stat().st_size for k in ["training", "validation", "evaluation"]) / 2**30:.2f} GiB다. 이 방식은 연속 속성에 대한 임의의 비선형 네트워크에는 일반화되지 않는다.

RTX A6000 2장. 기본 12회, 고정 lookup 3회, 범주 확장 3회로 총 {len(run)}회, E0 포함 {201 * len(run):,}개 상태다. 내부 타이머 합계 {run.seconds.sum() / 3600:.3f} GPU·h는 학습과 매 epoch 검증·저장·검색을 포함하고 입력 준비 및 외부 CPU 평가를 제외한다. 최대 할당 {run.MiB.max():.0f} MiB. 메모리는 프로세스별 PyTorch 측정치다.

## 8. 비학습 비교

기하와 의미는 각 유형별로 L2, 그 뒤 분기별 L2, 마지막에 √(1−λ), √λ를 곱해 연결하고 다시 정규화한다. 빈 블록은 0으로 남긴다. GS1은 실제 교차 면적·길이와 점 개수를 수준별로 정규화했다. GS2는 **구성+배치**를 동시에 담는다. 전역 구성만 쓴 GS0 대비 POI KDE가 0.4706→0.5306으로 회복됐다.

## 9. Null과 Residual

Null은 각 범주 구성비를 순수 유형 Fourier에 곱한다. 범주별 총량과 전체 기하는 같지만 범주마다 상대적 위치 분포가 같아진다. Residual은 GS2에서 Null을 빼고 DC를 0으로 둔 뒤 구성비를 별도로 연결한다. 범주가 하나뿐이면 편차는 0이다. B/R/P 정규화 전 평균 제곱 노름은 GS2 11.00/13.06/15.66, Null 9.21/12.37/12.91이다. 최종 블록 노름을 맞춰도 내부 방향이 달라진다.

![Query 20. Original marks, permutation, masking and detached housing](figures/marks.png)

![Magnitude by frequency and angle. Detached housing, Query 20](figures/frequency.png)

## 10. 학습 및 검증

서울 창별 고정 8뷰 중 Geometry500의 순서 배열이 지정한 오른쪽 뷰와 원본을 묶었다. S1은 확대·축소 5–20%, 양 방향 회전 5–20°, 실제 객체 제거 5–20% 중 균등 선택한다. 확대·회전은 원천 주변부에서 최종 창을 역변환하고 절단한다. A5 삭제 시 속성 행도 사라진다. 학습 중 속성 손상은 없다.

EMA 0.999, 양방향 InfoNCE τ=0.1, 8192 키, 중심 간 거리 750 m 미만 제외, AdamW 0.001, decay 0.0001, clip 1, 기존 10 epoch warm-up 및 cosine, 32쌍×76회×200 epoch로 G5를 따랐다. G5 코드의 거리 마스크를 유지했으며 별도 공유 객체 마스크를 추가하지 않았다. projection과 추가 손실은 없다.

공식 Best-CL은 1,000개 validation 원본을 대상으로 S1, S2(기하 1종과 선택 삭제), S3(축척·회전·삭제)의 두 쿼리씩 평균 CE가 최소인 E1–200이다. A0는 도로 흡수 후 속성 배분이 불명확해 공통 비교에서 제외했다. Best-Semantic은 validation 원본의 ≥2 km Top-5에 대해 4×4 결합 대응을 유효 이웃→질의→유형 순으로 동일 가중 평균해 최대화했다. 동률은 이른 epoch다. 두 선정 모두 평가 패널을 배제했다.

![Training and validation. Mean of three seeds](figures/learning.png)

## 11. Augmented-scene retrieval

**Table 4. Evaluation cross-augmentation means.** 9,000개 원본과 각 family 18,000개 query, 전체 창 포함. 세 family에 동일 비중을 줬다. 주 실험과 고정 lookup 대조를 비교한다. 외부 FM과 별도 확장군의 공통 증강 평가는 포함하지 않았다.

{table(cross.loc[controls + ["G5"]])}

B는 재식별에서 앞섰지만 기하 대응은 Init 아래로 내려갔다. D′의 CE는 고정 분기가 logit을 제약하므로 재식별 순위와 함께 읽어야 한다.

## 12. 기하 대응

Geometry500의 2/5/10 m footprint IoU, 도로 buffer IoU, 방향 histogram cosine, R50, POI KDE를 재사용했다. 창의 중심과 북쪽을 고정했다. 결과 파일은 자기 자신을 제외한 Standard와 ≥2 km Non-local에서 K=1,5,10을 각각 담는다. 각 query의 유효 이웃 평균을 낸 뒤 query를 평균했다. IoU에서는 양쪽이 모두 비면 미정의, 한쪽만 비면 0이다. 기존 코드에서 KDE 등도 같은 부재 규칙이다.

![Geometry and neighborhood overlap by epoch](figures/geometry.png)

## 13. 의미 대응

관측 범주만 남긴 뒤 각 유형별 질량 합을 1로 맞춘다. 셀 r과 범주 c의 결합 분포를 p와 q라 하면 대응은 $J=∑_{{r,c}}\sqrt{{p_{{rc}}q_{{rc}}}}$ 이다. 셀이 하나면 전역 구성이다. 점유 분포만 사용한 대응 $O=∑_r\sqrt{{p_rq_r}}$ 로 나눈 J/O는 공통 영역의 조건부 대응이다. O=0이면 J는 0, 조건부는 NA다. 한쪽 관측 질량이 없으면 둘 다 NA로 두므로 의미 대응은 비어 있는 이웃을 벌점 처리하지 않는다. n은 유효 query 수이고 disjoint는 양쪽 유효하지만 점유 셀이 겹치지 않은 비율이다.

**Table 5. Global composition and conditional agreement.**

{report(allrows, "B1joint R1joint P1joint Bcond Rcond Pcond Bdisjoint Rdisjoint Pdisjoint")}

{table(v[(v["mode"] == "nl") & (v.K == 5) & v.model.isin(base)].set_index("model")[["n_B4joint", "n_R4joint", "n_P4joint"]])}

## 14. 결합 대응과 평가 해상도

GS2가 GS0보다 높은 결합 대응을 얻은 이유 중 일부는 기하 복제다. Null도 전역 속성 비율에 순수 Fourier를 곱하면 공간적 대응을 회복한다. 아래에서 GS2−Null은 그 효과를 통제한 차이다. 남은 차이가 실제 결합의 근거다.

**Table 6. Paired query differences and spatial 95% intervals.** 동일 질의에서 차이를 구하고 세 seed를 사용하는 경우 공통 유효 질의의 차이를 seed 평균했다. 기존 GeoAug와 동일한 EPSG:5186 2 km 블록, 3,000회 복원추출, 고정 gallery다. first/second/third 열은 seed 101/152973715/202 순서다. 재사용한 패널, 세 seed 및 다중 비교가 있어 구간은 탐색적이다.

{table(p[(p.new == "GS2_0.5") & p.ref.isin(["Null_0.5", "GS1_0.5", "GS0_0.5"]) & p.metric.isin(["B4joint", "R4joint", "P4joint", "B5", "Rbuf", "KDE"])].set_index("ref")[["metric", "queries", "blocks", "delta", "lo", "hi"]])}

**Table 7. Independent 100 m evaluation grid.** GS1이 직접 사용하는 125 m 격자와 평가가 겹치므로 5×5를 별도로 교차 계산했다. 100 m에서 GS2는 도로·POI가 GS1보다 높고 건물은 근소하게 낮다. 어느 해상도에서도 GS2가 압도한다고 볼 수 없다.

{table(check.loc[allrows])}

![Semantic correspondence by epoch](figures/semantic.png)

## 15. 통제 교란

모든 유형이 있는 256개 창을 seed 204로 뽑았다. S1/2/3은 용도·등급·업종을 각각 재배치했다. S4는 POI 수를 정확히 고정한 별도 재배치, S5는 동일 범주 교환의 입력이 같은 점을 이용한 항등 대조, S6는 관측 속성 30% 확률 MASK, drop_mean은 S7 유형 평균 벡터, S8은 기하만 90° 회전했다. MASK는 학습되지 않은 예약 행이다. S1/2는 총면적·길이의 범주별 비율도 바꿀 수 있다. 추가로 각 유형에서 두 정상 범주 이상인 256개 창의 상위 두 범주 사이에 작은 쪽 질량의 절반씩을 같은 양으로 교환해 구성비를 엄밀히 고정했다. 이는 분수형 할당 통제이며 실제 객체의 전면 재분류와 다르다.

**Table 8. Sensitivity, 1 − cosine.** 수치 오차 수준의 음수는 0으로 읽는다. P1–P11, ±회전 및 축척·삭제 강도는 perturbation.csv에 있다. P3는 100 m 이동 가능한 공통 도로 부분집합과 비교했다.

{table(pert.loc[controls, ["S1", "S2", "S3", "S4", "S5", "S6", "drop_mean", "S8", "P3_25", "A1_10", "A3_10"]])}

**Table 9. Equal-mass exchange.**

{table(avg("exchange").pivot_table(index="model", columns="type", values="mean"))}

GS0와 Null은 질량 고정 시 수치 오차 내 불변이었다. GS2는 세 유형 모두 변했다. 학습형의 더 큰 민감도는 실제 검색 개선을 보증하지 않는다.

## 16. Shortcut 및 표현 진단

**Table 10. Channel removal, mean replacement and removal of spatial coupling.** 채널을 0으로 만든 뒤 전체 모델을 다시 통과시켰다. D의 경우 순수 입력이 0이어도 G5 bias 출력이 존재한다. 의미 Fourier에도 기하가 남으므로 제거 민감도는 인과적 기여율이 아니다.

{table(pert.loc[["A_init", "A_best", "B_init", "B_best", "D_best", "Dp_init", "Dp_best", "Random_best"], ["drop_geo", "drop_sem", "drop_mean", "null", "permute"]])}

유형별 log1p 객체 수만으로 S1 Hit@1은 4.88%, 건물 결측 면적비까지 더하면 15.31%였다. 이 요약만으로 모델의 재식별 수준을 설명하기 어렵지만 결측이 단서가 될 수 있다. 무작위 10만 쌍의 비어 있지 않은 장면에서 D′ Best-CL cosine과 객체 수 유사성의 Spearman 상관은 약 0.67이었다. lookup의 분산·변위·특이값과 clip 후 열별 gradient, 고정 첫 1,024개 출력 공분산 고유값의 entropy rank를 저장했다. 정규화 전의 branch scale과 출력 rank를 구분한다.

![Lookup and representation diagnostics](figures/lookup.png)

## 17. Epoch별 실제 이웃

**Table 11. Turnover and fraction retained from Init.** joint는 세 유형 결합 대응의 기술적 평균이다. turnover는 직전 Top-5 중 교체된 비율이다. Init부터 대부분의 이웃이 달라져도 평균 대응이 비례해 오르지 않는다.

{table(sel.loc["Dp"])}

![Query 20. D-prime neighborhood across training, seed 152973715](figures/track.png)

## 18. Init, 두 선정 방식 및 Final

**Table 12. Three-seed mean ± sample standard deviation.**

{report(rows(learn), "B5 Rbuf KDE B4joint R4joint P4joint", True)}

**Table 13. Selection and compute by run.** best는 CL, semantic은 별도 validation 선정, peak는 E0 포함 평가 joint 최고 시점으로 사후 진단용이다. rho는 −validation CE와 평가 joint 간 epoch 순위상관이다. 인접 epoch는 독립 표본이 아니다.

{table(runs)}

A와 B는 학습 후 건물 속성 결합이 개선되는 한편 POI 결합과 footprint 및 도로 중첩이 감소했다. D′에서도 건물 결합은 개선되지만 도로와 POI 결합은 하락했다. D′의 의미 검증 최적점은 E15/11/31로 CE 최소 E72/113/85보다 빨랐다. 검색에 관심이 있다면 Best-Semantic을 따로 제시할 이유가 있다. 공식 CE 결과는 그대로 유지했다.

**Table 14. Increment from learning the lookup, and adding extra fields.**

{table(p[p.new.isin(["Dp_best", "Ext_best"]) & p.ref.isin(["Random_best", "Dp_best"]) & p.metric.isin(["B4joint", "R4joint", "P4joint", "B5", "Rbuf", "KDE"])].set_index("new")[["ref", "metric", "delta", "lo", "hi"]])}

D′와 Random의 차이는 lookup 업데이트와 그에 따른 선정 시점의 차이를 포함한다. 학습한 lookup 자체가 모든 유형을 일관되게 개선한다는 근거는 약하다. Ext는 주 실험에 추가한 별도 범주 대조이며 원래의 A9·등급·L2 지표로 평가했다. 같은 E200에서 D′−Random의 건물·도로·POI 결합 차이는 −0.0029/+0.0019/+0.0017이다. Ext는 D′보다 도로 IoU가 0.0027 높았으나 세 결합 지표는 모두 낮았다. 추가 범주 자체의 검색 품질은 이 표에서 식별되지 않는다.

## 19. 가중치

**Table 15. Fixed geometry versus semantic branch.** 0은 GS에서 G0-equal, D에서 해당 G5 원본 분기다. 1은 의미 경로 단독으로, 이 경로 자체에 공간 기하가 포함된다.

{report([f"{k}_{w}" for k in free for w in [0.25, 0.5, 0.75, 1.0]] + [k + "_best" + w for k in ["D", "Dp"] for w in ["_0.25", "", "_0.75", "_1.0"]], "B5 Rbuf KDE B4joint R4joint P4joint")}

![Geometry–semantic weight sensitivity](figures/weight.png)

λ=0.25에서 GS2 도로 IoU 0.1049는 λ=0.5의 0.0957보다 높다. 반면 건물 결합은 0.5309로 낮아진다. 주 실험 가중치는 유지했다.

## 20. 지도 사례

![Query 20. Matched non-local top-five results, seed 152973715](figures/models.png)

#20은 서쪽에 단독주택이 집중되고 중앙·동쪽이 비는 사례다. 주황색 건물, 회색 결측, 점 업종, 선 도로 등급을 같은 기준으로 비교한다. 지도는 북쪽이 위이고 모두 500 m 폭이다. 세부 범례는 Inspector에서 확인할 수 있다.

![Paired gains and losses. GS2 versus Null](figures/cases.png)

세 유형이 존재하고 유효한 질의에서 GS2−Null의 세 결합 지표 평균 차이가 95·5백분위에 가장 가까운 #8074(+0.0503)와 #6588(−0.0110)을 골랐다. #8074의 GS2 1위 #3922는 굽은 도로와 군집을 포함하지만 원본의 사선 도로와 완전히 같은 배치는 아니다. #6588에서는 두 방식 모두 #1954를 먼저 고르며 다섯 이웃 중 네 곳이 같다. 재정렬과 후보 한 곳의 교체만으로도 감소가 나타난다. 정량적 상승을 육안상 완전한 정합으로 해석하지 않는다.

## 21. 최종 판단

**GS2를 후속 벡터 기준으로, GS1과 G0-equal을 필수 비교군으로 유지한다.** GS2의 선택 근거는 전역 구성 고정 교란에 대한 반응, Null보다 높은 세 결합 지표, GS1 대비 기하 대응 및 100 m 도로·POI 대응이다. 단점은 17,990차원과 125 m 결합 지표의 열세다. 격자별 속성 일치와 저장 효율이 우선이면 GS1이 적합하다. GS3는 결합을 학습할 수 있지만 이번 InfoNCE에서 기하와 의미의 동시 우위를 보이지 않았다. FM 대비 차이는 입력·문맥 처리·차원이 함께 변해 특정 모듈의 효과로 귀속할 수 없다.

## 22. LC와 DEM

후속 연구에서는 고정한 벡터 블록, LC와 DEM을 별도로 정규화하고 가중치의 제곱근을 곱해 연결할 수 있다. 가용성이 다르면 유효 블록 수에 따른 실질 가중치를 보고해야 한다. 이번 실험에서 raster 결합이나 GS4를 검증하지 않았다.

## 23. 재현 및 근거

코드 python/supplementary/gs, R/supplementary/gs. 입력 기준 research/final-20261218의 0847e21, fuse reduced 94081aa, 논문 reduced 886bc41. 원천과 훈련 계보는 REPRODUCIBILITY.md에 정리했다.

- 데이터와 체크포인트 {U} / runs / 구조-seed / epoch.pt
- 매 epoch 벡터 zE.npy, 두 분기 모델의 fullE.npy, 검색 ids.npy·cos.npy, history.csv·quality.csv
- 보고서 {V} / results.csv, paired.csv, cross.csv, epochs.csv, runs.csv, perturbation.csv, grid100.csv, checks.json
- Inspector는 songlab의 loopback 8907이다. ssh -N -L 8907:127.0.0.1:8907 dhnyu@songlab 실행 후 첫머리 링크를 사용한다.
"""
md = V / "FINAL_REPORT.md"
md.write_text(body)
html = subprocess.check_output(
    [
        "pandoc",
        str(md),
        "-f",
        "markdown",
        "-t",
        "html5",
        "--mathml",
        "--toc",
        "--standalone",
        "--metadata",
        "title=SEOUL 500 M   /   GS0–GS3",
    ],
    text=True,
)


def inline(m):
    return (
        'src="data:image/png;base64,'
        + base64.b64encode((V / m[1]).read_bytes()).decode()
        + '"'
    )


html = re.sub('src="(figures/[^"]+)"', inline, html)
css = """<style>body{font:16px/1.85 system-ui,sans-serif;background:#f6f8fa;color:#153046;max-width:1450px;margin:0 3% 0 284px;padding:3%;word-break:keep-all;overflow-wrap:anywhere}nav{position:fixed;left:0;top:0;bottom:0;width:232px;overflow:auto;background:#12344a;padding:22px 12px}nav ul{list-style:none;padding:0;margin:0}nav a{display:block;padding:6px;font-size:13px;color:#ebf7ff}nav a:hover{background:#13746e}h1{font-size:36px;line-height:1.3}header h1{font-size:15px;letter-spacing:.15em;color:#088477}h2{padding-top:14px;margin-top:56px;border-top:3px solid #0c8576}a,strong{color:#00675f}a{text-decoration:none}table{display:table;margin:0;width:100%;font:13px/1.5 system-ui;font-variant-numeric:tabular-nums;white-space:nowrap}th,td{text-align:right;padding:8px}td:first-child{text-align:left;font-weight:600}th{position:sticky;top:0;background:#174258;color:#fff}tr:nth-child(odd){background:white}tr:hover{background:#dbf4ef}.scroll{overflow:auto;max-height:70vh}pre,figure,math[display=block]{background:white;padding:16px;overflow:auto}figure{margin:20px 0}img{width:100%;height:auto;cursor:zoom-in}img.big{width:auto;max-width:none;cursor:zoom-out}figcaption{font-size:14px;color:#50677a}@media(max-width:940px){nav{position:static;width:auto;max-height:180px}body{margin:0}}@media print{nav{display:none}body{margin:0}.scroll{max-height:none}}</style>"""
html = (
    html.replace("</head>", css + "</head>")
    .replace("<table", '<div class="scroll"><table')
    .replace("</table>", "</table></div>")
    .replace(
        "</body>",
        """<script>document.querySelectorAll('img').forEach(i=>i.onclick=()=>i.classList.toggle('big'))</script></body>""",
    )
)
(V / "FINAL_REPORT.html").write_text(html)
