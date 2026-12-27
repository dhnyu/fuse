import base64
import re
import subprocess

import numpy as np
import pandas as pd
from assess import Y as V
from assess import cp
from run_obj import X, models, seeds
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


def fig(k, label):
    return f"![{label}](figures/{k}.png)"


def avg(k):
    df = read(k)
    df["model"] = df.model.map(group)
    return df


def compact(d, keys):
    return table(d[keys.split()])


e = read("epochs")
runs = read("runs")
assert len(e) == 27 * 201
a = read("means").set_index("key")
best = [k + "_best" for k in models]
main = ["O1_init", *best]
ref = "FM-Init FM G0-equal G5 GS0_0.5 GS1_0.5 GS2_0.5 Null_0.5 A_best B_best D_best Dp_best".split()


def overview(keys):
    df = a.loc[keys].copy()
    for k in ["G", "J"]:
        df[k] = [
            f"{v:.4f} ± {w:.4f}" if np.isfinite(w) else f"{v:.4f}"
            for v, w in zip(df[k + "_mean"], df[k + "_std"])
        ]
    df.index = df.index.str.replace("O1_init", "O0").str.replace("_best", "")
    return compact(df, "G J Global_mean Cond_mean Empty_mean")


e0 = e[e.epoch == 0]
mean = e.groupby(["model", "epoch"]).mean(numeric_only=True)


def snapshot(c):
    return pd.concat(
        [
            e[(e.model == r.model) & (e.seed == r.seed) & (e.epoch == getattr(r, c))]
            for r in runs.itertuples()
        ]
    )


snap = snapshot("best").groupby("model").mean(numeric_only=True)
end = e[e.epoch == 200].groupby("model").mean(numeric_only=True)
queue = e[(e.epoch > 4) & (e.model != "O6")].copy()
queue["keys"] = np.where(
    queue.model.str.endswith("M"), 2421, np.where(queue.model == "O1", 8256, 8192)
)
queue["repeat"] = queue["keys"] / queue.unique
queue["dup"] = 1 - queue.unique / queue["keys"]
queue = queue.groupby("model").mean(numeric_only=True)
rel = read("pressure")


def press(g):
    return (
        rel[(rel.epoch == 200) & (rel.subset == g)]
        .groupby("model")
        .mean(numeric_only=True)
    )


cross = avg("cross")
cross = cross[cross.model.isin(main)]
pert = avg("pert")
pert = pert[pert.model.isin(main)].pivot_table(
    index="model", columns="test", values="mean"
)
diag = avg("diag")
diag = diag[diag.model.isin(main)].groupby("model").mean(numeric_only=True)
pa = read("paired")
pa = pa[pa.metric.isin(["G", "J"]) & pa.a.isin(best) & (pa.b == "O1_init")]
ver = read("verification")
gpu = pd.read_csv(X / "gpu.csv", header=None)


def sel(c):
    d = runs.pivot(index="model", columns="seed", values=c)[seeds]
    return d.apply(lambda r: " / ".join(map(str, r)), axis=1)


picked = pd.DataFrame({c: sel(c) for c in cp[1:-1]})
for c in cp[1:]:
    for k in ["G", "J"]:
        picked[c + " " + k] = [a.loc[m + "_" + c, k + "_mean"] for m in picked.index]


def comp(k):
    return a.loc[k, ["G_mean", "J_mean"]].to_numpy()


def delta(k, r="O1_init"):
    return " / ".join(f"{v:+.4f}" for v in comp(k) - comp(r))


r0 = press("high")
ratio = r0.loc["O1", "grad"] / press("rest").loc["O1", "grad"]
url = "http://127.0.0.1:8908/"
body = rf"""
## 1. 요약

**서울 500m에서 학습 목적만으로는 초기 표현의 기하 대응과 GS2의 의미·위치 대응을 동시에 넘지 못했다.** 동일 장면을 다시 찾는 능력과 다른 장소에서 유사한 공간구조를 찾는 능력은 구별해야 한다. 주 결과는 검증용 증강 검색 CE로 선택한 Best-Retrieval이다. 의미 대응으로 직접 선택한 결과는 독립된 보조 분석이다.

[모델 비교]({url}?tab=models&q=20) · [매 epoch 이웃]({url}?tab=epoch&q=20&model=O4) · [학습 관계]({url}?tab=rel&model=O4&slider=10) · [범주 임베딩]({url}?tab=lookup&model=O4&slider=200)

{overview(main)}

Table 1. Non-local top-five retrieval, mean ± sample SD across seeds. G와 J가 높을수록 유사하다. Global은 전역 속성, Cond는 공통 점유를 조건으로 한 속성, Empty는 공통 점유 셀이 없는 비율이다. 아래의 O1_init은 세 seed별 O0이다.

**가장 중요한 대조는 O4다.** 전체 평균으로 보이는 J의 +0.0007은 공통 유효 질의 7,221개에서 −0.0052로 바뀐다. 모델마다 검색 후보가 달라 관측 가능한 유형과 질의도 달라진다. 세 속성 모두를 비교할 수 있는 동일 질의에서 세 seed가 모두 하락했다. 이 차이를 학습에 따른 의미 개선으로 보지 않는다. 학습 조건 중 의미 대응이 가장 높았던 것은 O3의 Best-Semantic이다. 다만 기하 대응을 희생했고 두 지표 모두 GS2보다 낮았다.

## 2. 이전 연구와 비교 기준

Geometry500과 GeoAug는 서로 다른 위치·방향의 객체를 구별하기 위해 장면 좌표계에서 복소 계수를 합산했다. GS에서는 이 계수에 속성값을 결합했다. 기존 분류 기준을 이용한 참조 모델을 동일한 평가 패널에서 다시 집계했다. FM은 배경과 래스터 등을 이용한다. 과거 GS3-A/B/D/Dp와 G5는 당시 선택 시점을 그대로 사용하므로 현행 O1의 선정 조건과 다르다. GS0은 전역 구성, GS1은 격자 피라미드, GS2는 범주별 Fourier, Null은 결합 제거 조건이다.

{overview(ref)}

Table 2. Historical references with their original selection rules.

## 3. 원문과 구현 근거

- [He 외, MoCo, CVPR 2020](https://arxiv.org/pdf/1911.05722)와 [공식 구현](https://github.com/facebookresearch/moco/blob/132aea9da9bb995a411c915c0420be3db62052f3/moco/builder.py)은 정규화한 질의와 양성 키 및 FIFO 사전의 분류를 사용한다. 기본 K=65,536, 온도 0.07, 모멘텀 0.999이며 v1은 최종 선형 투영을 쓴다.
- [Zheng 외, ReSSL, NeurIPS 2021](https://arxiv.org/pdf/2107.09282)와 [공식 구현](https://github.com/mingkai-zheng/ReSSL/blob/4d67daa/ressl.py)은 약한 뷰의 모멘텀 교사와 강한 뷰의 온라인 학생을 두고 똑같은 큐에 대한 상대적 유사도를 맞춘다. 교사 0.04, 학생 0.1, ImageNet의 약 13만 키와 2층 투영을 확인했다.
- [Denize 외, SCE](https://arxiv.org/pdf/2111.14585)의 [공식 저장소](https://github.com/CEA-LIST/SCE/blob/07cbe63/sce/models/siamese/sce.py)는 WACV 2023으로 표기한다. 배포판의 기본값은 단방향, 학생 0.1, 교사 0.05, λ=0.5다. 투영·예측기와 대칭 학습 등 원문 변형을 본 비교에 추가하지 않았다.
- [Bardes 외, VICReg, ICLR 2022](https://arxiv.org/pdf/2105.04906)와 [공식 구현](https://github.com/facebookresearch/vicreg/blob/4e12602/main_vicreg.py)은 두 뷰에 모두 역전파한다. 확장 MLP를 거친 비정규화 벡터를 이용하고 교사와 음성 사전이 없다. 본 연구는 공식 코드의 두 분기 분산 항 평균과 공분산 항 합을 구분했다.

## 4. 손실과 기울기

공통 학생 온도는 0.1이다. $p$는 학생 확률, $t$는 참조 키에만 정규화한 교사 확률이다. 모멘텀 인코더 출력과 사전은 역전파에서 제외한다.

|모델|온라인 입력 → 비교 대상|목표 또는 제약|
|---|---|---|
|O1|원본 ↔ 증강, 반대쪽 키 + 배치 및 FIFO|양성 one-hot|
|O2 / O7|증강 → 사전 ← 원본 교사|$t$ 전체, O7은 교사 고정|
|O3 / O4 / O5|증강 → 원본 양성 및 사전|$[lambda,(1-lambda)t]$, λ=.25/.50/.75|
|O6|원본 ↔ 증강, 두 분기 공유|일치·분산·공분산|

$$L=-sum_j w_jlog p_j,qquad rac{{partial L}}{{partial s_j}}=(p_j-w_j)/	au_s.$$

O1의 음성에서는 $w_j=0$, O2는 $t_j$, SCE의 참조 항은 $(1-lambda)t_j$다. SCE를 양성 CE와 참조 전용 CE로 혼합할 때는 $-(1-lambda)log(1-p_+)$가 빠진다. 따라서 두 손실의 단순 가중합과 다르다. λ=1은 같은 방향과 사전에서만 InfoNCE다. 각 키의 편미분은 단일 질의 기준이며 양수이면 경사하강이 유사도를 낮추려 한다.

$$L_6=25,mathrm{{MSE}}(X,Y)+12.5sum_{{Z=X,Y}}mathrm{{mean}}_d[1-sqrt{{C_{{Z,dd}}+10^{{-4}}}}]_++sum_{{Z=X,Y}}|mathrm{{offdiag}}(C_Z)|_F^2/128.$$

$C_Z$는 중심화 후 분모 B−1의 표본 공분산이다.

{fig("gradient", "Figure 1. Targets, student mass and similarity derivatives for training query 20 at initialization.")}

## 5. 인코더와 공통 프로토콜

서울 EPSG:5186의 500m 창, 훈련 2,421·검증 1,000·평가 9,000개다. 객체 ID에 정렬한 건물 A9, 도로 ROAD_RANK, POI L2를 사용한다. 면적·호장·점의 Fourier 적분을 8개 반경과 16개 반평면 방향에서 범주별로 더한다.

```text
범주별 DC + 복소 AC ──┬── 순수 기하 3 × 257 ───────────────┐
                       └── 유형별 4열 lookup → 12 × 257 ───┤
원본과 S1이 공유하는 GS3-A ← 3855 → 256 → LayerNorm → GELU → 128
                                       ↓
   O1 반대 뷰 CE  /  O2·7 관계 CE  /  O3–5 혼합 CE  /  O6 원시 모멘트
```

기하 DC는 log1p, 의미 DC와 복소 실수·허수는 유형 총량으로 정규화한다. 67×4 lookup 268개와 MLP 1,020,544개를 합쳐 **1,020,812개**이다. 평가 시 128차원 출력을 L2 정규화한다. 투영기와 보조 손실이 없다.

S1의 고정 8뷰에서 5–20% 확대·축소, 양방향 5–20° 회전, 5–20% 객체 제거 중 하나를 균등 선택한다. O/order 파일의 원본과 지정 뷰를 사용한다. 한 epoch은 32쌍씩 76회이므로 2,428회 노출되며 훈련 장면 수와 차이가 7개다. 동일 배치에 같은 ID가 반복되는 경우는 없었다. AdamW, 최대 0.001, decay 0.0001, clip 1, 10 epoch 선형 준비와 cosine 감소로 15,200회 업데이트했다.

## 6. 연구용 변경사항

O1은 양방향이고 O2–5, O7은 원본 교사 단방향이다. 교사 갱신은 온라인 갱신 뒤 EMA 0.999이며 큐에는 갱신 전 키를 넣었다. ReSSL의 무작위 큐 시작 대신 원본 훈련 키를 순환 채웠다. SCE 공식 코드가 양성 교사 logit을 0으로 둔 채 softmax하는 부분은 미세한 양성 질량을 허용한다. 이번에는 논문 정의와 요청에 따라 해당 슬롯을 완전히 제외한 후 λ를 정확히 할당했다. 이것은 손실 계열 비교이며 방향·사전 구성까지 동일한 단일 요인 인과실험은 아니다.

GS 당시 A0의 속성 연결이 빠져 있었다. 기존 기하 편집 이력과 원본 local_entity_id를 연결하고 흡수된 도로는 남은 링크의 등급으로 처리했다. A0는 원래의 속성 교란까지 재현하는 조건이 아니다. 복원한 기하 계수의 저장 전 최대 절대오차는 검증 2.97×10⁻¹¹, 평가 5.14×10⁻¹¹이다.

## 7. 사전 감사

{compact(queue, "keys unique repeat maxmult dup eligible age oldest topmass Hscene")}

Table 3. End-of-epoch dictionary diagnostics averaged over E5–200. O1은 현재 배치 64키 포함, O2–5와 O7은 원본 키 8,192개, M은 2,421개 원본으로 시작해 관측 ID만 갱신했다. age는 업데이트 단위이며 각 열은 마지막 배치의 통계량을 평균했다. 모든 방법에서 훈련 ID만 참조하고 기존 float32 중심 거리 750m 미만인 키는 차단한다. 자기 ID의 과거 키에도 질량은 0이다. O1의 교사 확률은 비교용으로 계산한 가상 분포다.

## 8. 수치 검증

27회 모두 seed별 초기 상태와 순서 해시를 대조했다. 기존 GS3-A와 O1의 모든 평가 벡터 및 학습 손실 차이는 최대 {ver.z_max.max():.3g}, {ver.O1_loss_max.max():.3g}이다. 독립 float64 루프에서 관계 손실 차이는 7.11×10⁻¹⁵ 이내였고 입력 기울기와 교사 차단, λ=1, 마스크, 동일 분포, 빈 입력, VICReg 공분산을 검산했다. 실제 큐의 대표 질의에서 행렬을 단일 벡터 연산으로 재계산한 교사 및 참조 조건부 학생 확률 최대 차이는 {ver.probability_max.max():.3g}이었다. 절대 3×10⁻⁶과 상대 5×10⁻⁵를 함께 허용했다. 모든 epoch의 2km 제한, E0 이웃, 선정 시점 및 E37 독립 순위도 검사했다.

## 9. 비용과 학습 곡선

두 RTX A6000에 27회를 교차 배치했다. 검증·벡터·순위 저장을 포함한 실행별 시간 합계는 {runs.seconds.sum() / 3600:.3f} GPU시간, 최대 PyTorch 할당은 {runs.MiB.max():.1f} MiB다. 별도 표본 모니터링의 평균 장치 이용률은 {gpu[2].mean():.1f}%이다. 초기 약 28초와 별도 후처리는 이 표본 범위 밖이다. 모델별 손실 절댓값으로 순위를 정할 수 없다.

{fig("loss", "Figure 2. Separate loss scales for each objective, all seeds.")}

{fig("representation", "Figure 3. Validation CE, Hit@1 and representation diagnostics, epochs 0–200.")}

## 10. 증강 검색

각 family의 평가 질의 18,000개를 원본 9,000개와 비교했다. 이 표에서 negative는 다른 원본의 평균, margin은 가장 가까운 오답과의 차이다. 동점은 행 번호 순이다.

{compact(cross.groupby("model").mean(numeric_only=True), "ce mrr hit1 hit5 hit10 positive negative margin")}

{table(cross.pivot_table(index="model", columns="family", values="ce"))}

Table 4. Cross-augmentation retrieval and family-specific CE.

VICReg의 Hit@1은 70.15%에서 89.20%로 올랐다. 같은 조건에서 G는 0.3052에서 0.2522까지 떨어졌다. 증강 식별의 순위와 실제 공간 대응의 순위는 일치하지 않는다.

## 11. 실제 기하 대응

기본은 중심 거리 2km 이상 Top-5다. 각 질의에서 유효 후보를 평균하고 지표별로 유효 질의를 평균했다. 건물 5m IoU, 도로 세 지표 평균, POI KDE에 각각 1/3을 준 G를 사용했다. 동시 부재는 지표에서 제외하고 일방 부재는 기하 대응 0으로 취급했다. 전체 해상도와 Standard·Non-local Top-1/5/10의 유효 질의 수는 [retrieval.csv](retrieval.csv)에 있다.

{compact(a.loc[main], "B2_mean B5_mean B10_mean Rbuf_mean axis_mean R50_mean KDE_mean")}

{fig("types", "Figure 4. Geographic and joint correspondence by entity type.")}

## 12. 의미 및 결합 대응

유효 속성의 유형별 총질량으로 나눈 셀·속성 분포의 Bhattacharyya 계수 $sum_{{x,c}}sqrt{{p(x,c)q(x,c)}}$를 사용했다. J는 125m 셀의 세 유형 평균이다. Cond는 이 값을 셀 점유 계수로 나눈다. 한쪽 속성 질량이 없거나 공통 점유가 없을 때 조건부 일치로 계산하지 않는다. J100은 별도 100m 격자다.

{compact(snap, "B4joint R4joint P4joint J J100 Global Cond Empty")}

Table 5. Joint, marginal and conditional correspondence. 결측·희소 구간은 [sparse.csv](sparse.csv)에 별도로 제시한다.

## 13. 통제 변형

값은 $1-cos$이다. A3_10은 시계방향 10°, P3_50은 도로 50m 이동, P4_90은 90° 회전, P11은 배치 변경이다. S1–3은 각각 건물·도로·POI 표지 순열이다. 교환 대상의 질량까지 고정한 별도 실험에서는 큰 두 범주의 작은 쪽 질량 절반에 해당하는 분포를 교환했다. 단순 순열과 달리 범주 총량도 보존한다.

{compact(pert, "A1_10 A2_10 A3_10 A5_10 P3_50 P4_90 P5_x P7 P11")}

{compact(pert, "S1 S2 S3 S6 exchangeB exchangeR exchangeP drop_mean drop_geo drop_sem")}

Table 6. Spatial and semantic sensitivity. 범주 교환에 둔감한 원인에는 단일 범주 장면도 포함된다. 강건성이 커져도 큰 변화 감지가 함께 감소하면 바람직하다고 볼 수 없다.

## 14. 잠재적 거짓 음성과 분리 압력

훈련 64개 질의를 RNG 402로 고정하고 같은 S1 첫 뷰와 원본 2,421개에 대해 사후 사전을 만들었다. 유효 거리에서 기하와 J의 평균이 질의별 상위 5%인 쌍을 잠재적 거짓 음성으로 표기했다. 이 정의는 평가에만 사용했다. 표의 grad는 평균 편미분, pull은 음의 편미분 비율이다.

{compact(r0, "init now independent t p y grad pull absgrad")}

Table 7. High-correspondence references at E200 under a common probe protocol. O1의 교사 확률은 사후 계산이다. O1은 이 집합에서 나머지보다 평균 **{ratio:.2f}배** 강한 양의 편미분을 보였다. 따라서 닮은 장소도 분리 압력을 받는다. 전체 네트워크는 파라미터를 공유하므로 이 값만으로 다음 업데이트가 각각의 유사도를 얼마나 낮췄는지는 알 수 없다. 임베딩 전체의 평균 cosine 이동도 영향을 준다.

{compact(press("highStrongO1"), "init now grad pull absgrad")}

Table 8. Same pairs in the high-correspondence and highest O1-pressure strata. E200의 O1 편미분도 상위 5%인 공통 쌍이다. [동일 쌍 표본](examples.csv)과 [전체 집계](pressure.csv)로 조건부 선택의 영향을 점검할 수 있다. O1 학습 사전은 원본·증강을 함께 쓰므로 이 사후 사전과 다르다.

훈련 질의 2216과 참조 16은 첫 seed의 E0에서 G=0.3642, J=0.5824였다. 동일한 두 장면에 O1은 +0.01698, O2는 −0.01823, O4는 +0.00190의 편미분을 부여했다. 이 예는 방향 전환이 가능함을 보인다. 반면 E200의 상위 대응군에서 O2가 유인한 쌍은 0.52%, O4는 0.81%였다. 소수의 큰 음수 때문에 평균이 음수여도 대다수 참조에는 여전히 분리 압력이 작용했다.

## 15. 교사와 학생의 실제 관계

{compact(queue, "Ht Hs Hfull KL JS overlap5 rel_realHigh rel_realRest rel_realPull")}

Table 9. Actual final minibatches per epoch, E5–200. Ht는 교사, Hs는 양성 제외 후 재정규화한 학생, Hfull은 양성 포함 학생의 엔트로피다. KL은 교사에서 조건부 학생 방향, overlap5는 ID로 질량을 합친 상위 5개 중 공통 비율이다. real 열은 마지막 배치 첫 행의 실제 키로 계산했다. realHigh와 realRest는 독립적 대응 상위 5%와 그 외의 키별 편미분이다. 키 중복과 유효 관측 부족 때문에 고정 사전의 결과와 정확히 같을 필요가 없다.

{compact(end.drop(index="O6"), "rel_init rel_stability rel_student rel_drift rel_teacherGeo rel_teacherJoint rel_top")}

Table 10. Teacher neighborhood retention, stability, student overlap, embedding drift and neighbor quality at E200. O7의 초기 이웃은 고정된다. O2는 이웃을 바꾸지만 그 자체는 대응 개선의 근거가 아니다.

{fig("distributions", "Figure 5. Actual dictionary entropy, divergence and concentration.")}
{fig("reference", "Figure 6. Matched training probes and teacher drift.")}

고정 사전에서 E200 O2 교사의 상위 한 장면 확률은 평균 0.795였다. 초기 이웃과의 중첩은 10.4%였고 교사의 상위 이웃 J는 0.479로 고정 교사 0.546보다 낮았다. 관계를 바꾸는 것과 관계를 개선하는 것은 구분된다. 실제 O1 큐 표본의 높은 대응군 평균 편미분은 0.002351, 나머지는 0.000575로 약 4.1배 차이다. 사후 사전의 2.96배와 방향은 일치한다.

## 16. 표현 붕괴와 지름길

{compact(end, "rank pr norm cka overlap init10 turnover lookup_var move")}

Table 11. Final centered spectral effective rank of normalized outputs, participation ratio, raw norm, linear CKA and overlap with Init. 정규화한 평가 벡터를 중심화한 후 공분산 고유값 비율의 엔트로피 지수를 사용했다. 한 점으로 수렴하지 않아도 필요한 정보가 사라질 수 있다.

{compact(e[(e.model == "O6") & e.epoch.isin([1, 10, 50, 100, 200])].groupby("epoch").mean(numeric_only=True), "inv var cov sd covrank dead rank")}

{compact(read("covariance").query("cp=='final'").groupby("n").mean(numeric_only=True), "inv var cov rank dead")}

Table 12. VICReg training components and frozen-checkpoint covariance probes. 배치 32의 중심화 공분산 순위 상한은 31이다. E200에서 훈련 원본과 고정 첫 뷰 2,048쌍을 실제 32·128·256 단위로 묶어 재측정했다. dead는 표준편차 0.01 미만이다. 전역 유효 순위가 유지되어 추가 대배치 재학습은 생략했다. 단순 경사 누적은 배치 간 공분산을 계산하지 못한다.

{compact(diag, "cosine sd count missing Bco Rco Pco")}

Table 13. Cosine distribution and Spearman correlations. 10만 무작위 평가 쌍에서 빈 장면을 제외하고 log 객체 수 차이 및 건물 결측률 차이의 음수와 비교했다. 높은 상관은 밀도 의존을 시사하지만 밀도가 지리적 정보인 점도 고려해야 한다.

## 17. 범주 임베딩

표 13의 Bco·Rco·Pco는 범주별 훈련 장면 존재 벡터 cosine과 lookup cosine 사이의 순위상관이다. MISSING/OOV/MASK를 제외했다. 관측 빈도와 임베딩 이동, 최근접 범주는 [범주별 표](look.csv), 네 특이값과 lookup 변화량은 [epoch별 표](epochs.csv)에 있다. 초기값 차이와 희소 범주의 변동이 있어 4차원 근접성을 의미 관계의 정답으로 해석하기 어렵다.

{fig("lookup", "Figure 7. Within-type POI category similarity before and after training.")}

Best-Retrieval 27개의 유형별 공출현 순위상관 단순 평균은 건물 0.016, 도로 −0.194, POI −0.098이었다. 고빈도·저빈도 차이와 공출현 자체의 불완전성을 감안해도 범주가 의미적으로 조직됐다는 일관된 증거는 약하다. 한편 O4에서 건물 용도 순열 민감도는 0.0210에서 0.0960으로 증가했다. 속성을 사용한다는 사실과 속성 관계를 잘 학습했다는 주장은 다르다.

## 18. Epoch별 실제 이웃

{compact(mean.loc[(["O1", "O2", "O4", "O6", "O7"], [0, 1, 5, 20, 50, 100, 200]), :], "ce G J turnover overlap")}

Table 14. Trajectories and neighbor turnover. turnover는 직전 Top-5에서 바뀐 비율, overlap은 E0와 공통 비율이다. 전 epoch의 임베딩과 검색을 저장했다.

{fig("performance", "Figure 8. Non-local top-five quality and turnover, all epochs.")}

{"".join(chr(10) + fig("track" + k, "Query 20. " + k + " at fixed epochs and all three validation optima.") + chr(10) for k in ["O1", "O2", "O4", "O6"])}

## 19. 선정 기준에 따른 차이

각 셀의 순서는 152973715 / 101 / 202다. best는 CE 최소, geometry는 G 최대, semantic은 J 최대다. 각자 검증용 원본 1,000개에서 결정했다. 세 선택 모두 E0를 제외하고 E1–200 중 이른 동률을 택했다.

{table(picked)}

{compact(read("posthoc").groupby("model").mean(numeric_only=True), "G_peak J_peak maxG maxJ rhoCE_G rhoCE_J")}

Table 15. Checkpoint comparison and retrospective evaluation peaks. 아래쪽 표는 E0 포함 평가 최고점의 평균 epoch 및 각 실행의 CE와 평가 대응 간 Spearman 상관이다. CE는 낮을수록 좋으므로 양의 상관이면 개선 방향이 반대다. 이 최고점은 선정에 쓰지 않았다.

{table(pa.set_index(["a", "metric"]).drop(columns="b"))}

Table 16. Paired change from O0 with 95% block intervals. 세 seed 모두에서 비교 가능한 질의별 차이를 먼저 평균했다. 2km 정사각형 블록을 3,000회 복원추출했다. G와 J의 모든 성분이 정의되는 질의만 남기므로 전체 평균 차와 다를 수 있다. 블록 간 의존, 고정 gallery, 반복 검증과 다중비교를 반영한 확증 검정은 아니다. [GS2·다른 체크포인트 대비 차이](paired.csv).

Best-Retrieval O4의 공통 질의 J 차이 95% 구간은 [−0.0070, −0.0033]이었다. 반면 O3의 Best-Semantic(E6, E6, E3)은 J가 +0.0065 [0.0054, 0.0077]이고 G가 −0.0068 [−0.0074, −0.0062]였다. O3 E6에서는 초기 이웃의 32.1%가 남았고 E200에는 10.1%가 남았다. 같은 구간에서 J가 0.6071에서 0.5309로 떨어졌다.

## 20. 고정 교사와 메모리 비교

Best-Retrieval에서 O2−O7의 G / J 차이는 **{delta("O2_best", "O7_best")}**, O2-M−O2는 {delta("O2-M_best", "O2_best")}, O4-M−O4는 {delta("O4-M_best", "O4_best")}였다. ID 중복 제거와 함께 키의 나이와 분모도 바뀌므로 차이를 중복의 단독 효과로 귀속할 수 없다. O7이 초기 관계를 유지하는 편이 EMA ReSSL보다 실제 대응에는 유리했다.

## 21. 실제 검색 사례

북쪽을 위로 맞춘 500m 창이다. 첫 열은 질의다. 범주 코드는 모든 패널에서 같은 색이며 회색은 결측이다. 지도는 첫 seed로 고정했다. #20은 미리 지정한 사례다. 다른 예시는 세 유형을 가진 유효 질의에서 G와 J 변화 평균의 5%와 95% 분위에 가장 가까운 장면이다. 평가는 모든 질의를 포함한다.

{fig("models", "Figure 9. Query 20 and non-local top-five scenes by objective.")}
{table(read("cases").set_index(["model", "ref"]))}

{fig("caseO2best", "Figure 10. ReSSL versus InfoNCE, lower and upper tails.")}
{fig("caseO4best", "Figure 11. SCE versus InfoNCE, lower and upper tails.")}
{fig("caseO4init", "Figure 12. SCE versus random initialization, lower and upper tails.")}

지표가 높아진 사례도 도로의 연속성이나 특정 건물 한 동의 대응을 보장하지 않는다. 특히 단일 도로 등급이 우세하면 겹치는 위치만 늘어도 J가 상승한다. 이 그림은 지표로 선택한 예시이며 별도의 사람 평가가 아니다.

## 22. 연구 판단

- **실제 검색.** O1의 O0 대비 G / J 변화는 {delta("O1_best")}다. O2는 {delta("O2_best")}, O6은 {delta("O6_best")}다. 명시적 음성 제거만으로 두 문제가 함께 해결되지 않았다. 초기 기하 대응을 지킨 채 GS2까지 넘는 학습 목적은 확인되지 않았다.
- **학습 원리.** O1에서 강하게 분리되는 유사 장면이 있고, 관계 목표가 편미분의 부호를 바꾸는 경우도 있다. O2의 초기 이웃 보존율과 실제 대응을 함께 보면 관계 갱신 자체가 유용한 지리적 학습을 의미하지 않는다. O7과의 비교에서도 동적 교사의 우위는 확인되지 않는다.
- **SCE.** O3·O4·O5는 양성 확률을 키울수록 O1에 가까운 과제를 푼다. 검색 결과까지 단조롭게 좋아진다는 근거는 없다. 학습이 필수라면 O3(λ=0.25)의 Best-Semantic을 첫 후보로 권한다. O0 대비 G / J 차이가 {delta("O3_semantic")}이며 이 조건은 O4의 같은 선정 기준보다 두 점추정치 모두 높았다. 이 선택에는 독립 검증 지표가 이미 개입했다. CE만 허용하면 O4가 높은 J를 보였지만 공통 질의 개선은 없었다.
- **학위논문.** 기하와 의미를 함께 다루는 기본 표현은 학습 없는 GS2를 권한다. 기하 자체는 G0-equal, J 중심은 GS1도 병기한다. 학습 목적을 비교할 때 O1을 재현 기준으로 두고 O3의 조기 선정과 O4의 CE 선정을 절충 실험으로 제시한다. 초기 대비 손실을 숨기거나 증강 CE로 실제 장면 유사성을 대체하지 않는다. 선택에 지리 지표를 쓰지 않는 조건에서 비학습 기준선을 대체할 증거는 부족하다. 후속 검증은 독립 지역과 전문가 쌍 평가에서 수행하는 것이 타당하다.

## 23. 재현과 산출물

[재현 절차](REPRODUCIBILITY.md) · [실행 요약](runs.csv) · [검산](verification.csv) · [모델별 원자료](models.csv) · [증강 평가](cross.csv) · [변형 분석](pert.csv) · [공분산](covariance.csv)

코드 python/supplementary/obj 및 R/supplementary/obj. 저장소 루트에서 `source python/supplementary/obj/env.sh` 실행 후 `python "$L/paper.py"`로 다시 렌더링한다. 체크포인트와 임베딩은 `{X}/runs/모델-seed/`에 저장했다. Inspector는 `ssh -N -L 8908:127.0.0.1:8908 dhnyu@songlab` 후 첫 절의 링크로 접속한다.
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
        "title=SEOUL 500 M   /   GS3-A · 학습 목적 비교",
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
