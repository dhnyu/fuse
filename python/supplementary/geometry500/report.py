import json
import base64
import os
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

d = Path(os.environ["F"])
w = Path(os.environ["W"])


def csv(name):
    return pd.read_csv(d / (name + ".csv"))


out = [
    "# 서울 500 m 공간장면의 기하 표현과 대조학습",
    "Geometry-only Scene Encoder · G0–G4　/　2026.12.27　/　EPSG:5186",
    "[통합 Inspector](http://127.0.0.1:8905/) · [주요 결과](comparison.csv) · [검증 기록](history.csv) · [개별 검정](paired.csv)",
]
add = out.append


def sec(title, body):
    i = sum(s.startswith("## ") for s in out) + 1
    add(f"## {i:02}　{title}")
    add(body)


def tab(a, title, n=4):
    add(
        "*Table — "
        + title
        + "*\n\n"
        + a.round(n).fillna("—").to_markdown(index=False, disable_numparse=True)
    )


def fig(k, title):
    ext = "jpg" if k.startswith("case") else "png"
    add(f"![{title}](figures/{k}.{ext})\n\n*Figure — {title}*")


sec(
    "Executive Summary",
    """**기하 배치 검색의 기본 표현으로 G0-equal을 권한다.** 건물·도로·POI의 Fourier 블록을 각각 단위화한 뒤 연결하는 771차원 고정 표현이다. 서울 9,000개 질의에서 2 km 이상 떨어진 상위 10개를 보면 기존 FM 대비 2 m 격자 건물 IoU가 0.1121에서 0.1356, 도로 배치 유사도가 0.3347에서 0.4868로 높아졌다. POI 위치가 가장 중요하면 원래 G0가 더 좋다. 축 방향은 학습한 G2가 더 잘 맞았다. 모든 지표를 지배하는 구성은 없다.

세 seed에서 9개 학습을 마쳤다. CL이 같은 장면의 식별 손실을 크게 낮추고 도로 축과 선형 겹침을 강화한 반면, 건물과 POI 대응은 같은 초기화보다 낮아졌다. 연구의 핵심은 어떤 기하 변화에 민감해지는지와 어떤 장소를 실제로 이웃으로 고르는지의 차이다.""",
)
sec(
    "기존 FM의 구조와 연구 가설",
    """FM은 객체별 상대 위치와 중심화한 기하, 의미 속성 및 국소 환경을 융합한 뒤 관계 attention, 유형별 attention pooling 및 raster 결합으로 256차원을 만든다. 서로 다른 건물 배열과 도로 방향이 높은 cosine을 얻는 사례가 있다. 객체 중심화 자체로 위치가 모두 사라졌다고 볼 수는 없다. 별도 위치 경로가 있기 때문이다. 이번 연구는 장면 기준 복소 위상을 집계 단계까지 보존하면 고정 좌표계에서 이웃 간 기하 대응이 높아지는지 확인한다. FM과의 비교에서는 입력 종류와 결합 방법까지 바뀐다.""",
)
sec(
    "Poly2Vec 및 논문·소스 감사",
    """[Siampou et al. (2025), Poly2Vec, ICML 원문](https://msiampou.github.io/assets/pdf/Poly2Vec_ICML.pdf)의 Eq. (2) 선형성, (3) affine 변환, (9)–(10) 선분과 polygon 분해를 확인했다. (10)의 보조점은 선분과 같은 길이의 직교변을 만든다. 그 좌표변환의 역행렬식 크기는 길이 제곱이다. 도로망에는 호 길이 측도를 채택했다. 같은 직선을 둘로 나눠도 적분량이 보존된다.

논문 reduced 886bc41의 methodology/02-modality-embeddings.typ §3.2와 05-methodology-training.typ, appendices/appendix-b.typ를 확인했다. 기하 부록 A는 8f6e833에서 삭제되어 직전 903eb6e의 appendix-a.typ 121–137행을 대조했다. 현행 부록 B의 도로 흡수, 속성 처리 및 Main 고정 질의를 따랐다. fuse reduced는 원격과 같은 94081aa이다. 실제 실행은 기존 서울 자료를 읽는 research/final-20261218의 d490991 기반이다. 사용자 변경을 보존하려고 checkout하지 않았다.

기존 python/sec_3_2_encoders_for_four_entity_modalities/modalities.py의 segment_fourier, geometry_fourier_features 및 geometry_reader.py, §3.5의 data.py ArtifactCatalog·apply_delta, optimization.py validation, contrastive.py local_infonce_sum을 기준으로 삼았다. 최종 FM의 실제 routed 설정이 root seed 152973715다. 현재 config에서 새로 생성되는 1740379704와 다르다.""",
)
sec(
    "Scene-level Fourier Encoder의 수학적 정의",
    """x = (x₅₁₈₆ − c_scene) / 500 로 변환한다. 장면의 남서·북동 경계는 각각 −0.5와 +0.5다. 각 유형 t의 측도 μₜ는 건물 면적, 도로 호 길이, POI의 단위 점질량이다. 겹치는 객체도 별개로 합한다.

> Fₜ(ω) = Σᵢ ∫ exp(−2πi ω·x) dμᵢ(x)
>
> xₜ = [log(1 + Dₜ), Re Fₜ/(Dₜ + ε), Im Fₜ/(Dₜ + ε)]
>
> Dₜ = Fₜ(0), ε = 10⁻¹², x = [xᴮ, xᴿ, xᴾ] ∈ ℝ⁷⁷¹

선분 변위 d, 중점 m이면 도로는 ‖d‖ sinc(ω·d) exp(−2πi ω·m)이다. sinc(u)=sin(πu)/(πu)이고 0에서는 1이다. 건물은 반시계 외곽과 시계 내곽을 따라 각 변에 i(ωₓdᵧ−ωᵧdₓ)/(2π‖ω‖²) × sinc(ω·d) × exp(−2πi ω·m)을 더한다. 발산정리로 면적분과 같다. POI는 각 좌표의 지수항을 합한다. 실제 복합 객체의 모든 부분과 구멍을 유지한다. 객체별 크기·위상을 따로 pooling하지 않는다.

DC는 건물 m²/250,000, 도로 m/500, POI 개수다. ρ의 공비는 100^(1/7), θ는 mπ/16, m=0,…,15다. 각 파장 λ=500/ρ는 조화 성분의 주기이며 지도 해상도와 다르다.""",
)
rho = np.geomspace(0.5, 50, 8)
tab(
    pd.DataFrame({"band": range(8), "cycles/window": rho, "wavelength m": 500 / rho}),
    "Physical wavelengths",
)
sec(
    "기존 구조와의 차이",
    """기존 객체 중심 Fourier 입력은 log magnitude와 cos/sin phase를 사용한다. 여기서는 중심화·위상 제거 없이 복소 적분을 직접 누적한다. 연산은 객체 순서에 무관하고 같은 유형의 개별 ID, 도로 연결 관계, 속성은 복원하지 않는다. 128개 주파수만 표본화하므로 임의의 다른 배치를 항상 분리하는 일대일 사상은 아니다.

G0는 그대로 L2 정규화한다. G0-equal은 비지 않은 블록을 각각 L2 정규화하고 연결 후 다시 단위화한다. 두 장면 모두 세 유형이 있으면 세 cosine 평균이고, 일부가 없으면 공통 유형 내적 합을 √(kᵢkⱼ)로 나눈다. k는 해당 장면의 유효 유형 수다. 입력 전체가 비어 있으면 영벡터의 점수를 0으로 둔다. 학습 모델의 bias나 PCA 중심화는 빈 장면을 동일한 비영벡터로 바꿀 수 있다.""",
)
sec(
    "수학적·수치적 검증",
    """객체 순서, 동시 전역 이동, 선분 분할, DC, 선형성, 구멍, 다중 폴리곤, 공백, 독립 선분 수치적분 및 사각형 폐형식을 검사했다. 절대오차 기준은 10⁻¹⁰이다. 위치·회전·크기 변경 시 건물과 도로 응답이 변하는 것도 확인했다. [오차 원표](math.json)

기존 S10 첫 shard의 평가 장면 100개에서 expm1(magnitude) × (cos φ + i sin φ)로 객체 계수를 복구하고 exp(−2πi ω·Δc/500)를 곱해 합쳤다. 건물은 최대 상대 오차 4.49%가 있어 학습에는 직접 적분만 사용했다. 상대 오차는 복소 벡터 L2 오차를 직접 적분 벡터 norm으로 나눴다. 작은 응답과 float32 삼각분할 상쇄가 가능한 설명이며 원인을 하나로 확정할 수 없다. POI는 기존 Fourier 캐시에서 건너뛰므로 위치에서 계산했다.

평가 9,000장 중 4,286장에서 건물 간 교차면적 10⁻⁶ m² 초과인 쌍이 총 37,597개였다. 요청한 객체 합산 정의 때문에 면적과 Fourier에 중복을 유지했다. 검색 평가는 점유 합집합을 사용했다.""",
)

math = json.loads((d / "math.json").read_text())
tab(
    pd.DataFrame(
        [(k, "%.3e" % v) for k, v in math.items() if not k.endswith("sensitivity")],
        columns=["identity", "max absolute error"],
    ),
    "Numerical invariants",
)
tab(
    csv("translation")
    .groupby("channel")[["max_error", "relative"]]
    .agg(["median", "max"])
    .reset_index(),
    "Translation of stored coefficients",
    9,
)
sec(
    "자료와 기존 증강의 효과",
    """서울 500 m 훈련 정격자 2,421개와 validation 1,000개, evaluation 9,000개의 서로 다른 ID를 사용했다. 공식 P3 원본 관측 및 P4 Main K=8의 제거·기하 delta만 적용하고 P5에서 각 원본당 두 질의를 불러왔다. positive ID, 공식 index, EPSG와 장면 크기를 확인했다. 객체 속성·환경·LC·DEM은 입력에 없다. 평가 좌표가 훈련과 공간적으로 독립이라는 가정은 하지 않았다.

훈련 19,368개 view의 모든 조합에서 입력 차이 최대 절댓값 <10⁻⁸인 쌍은 6.93%다. 빈 장면까지 포함한 값이다. 훈련 중 흡수된 도로 28,321건을 원래 수신 도로에 묶어 재적분한 최대 차이는 8.89×10⁻¹⁵였다. 흡수 후 별도의 단순화·jitter가 있어야 경로 자체가 바뀐다. 기존 증강 강도는 그대로 유지했다. 훈련 원본의 평균 제곱 norm 중 POI가 약 62.4%를 차지했다. 유형 균등 조건을 별도로 둔 이유다.

아래는 훈련 장면 기준이다. ov는 원본–뷰, positive는 같은 장면의 두 뷰, negative는 정렬된 장면 순서를 한 행 순환시킨 다른 장면의 뷰다. 부재 유형 cosine은 0이다. 실제 학습 음성 집합과 다르다. [대역별 복소 변화](frequency.csv)""",
)
tab(
    csv("augmentation").query('split=="training"')[
        [
            "channel",
            "empty",
            "energy",
            "dc",
            "dc_abs",
            "same",
            "ov",
            "positive5",
            "positive50",
            "positive95",
            "negative50",
        ]
    ],
    "Input energy, absolute DC change and cosine percentiles",
    6,
)
sec(
    "G0–G4 아키텍처와 파라미터",
    """G0–G4에 동일 771차원 입력을 사용했다. 좌표 스케일과 DC 처리 외에는 열별 표준화를 하지 않았다. 희소 고주파를 크게 증폭하지 않기 위해서다. G1만 훈련 원본 평균을 빼고 PCA를 적합했다. 128성분의 설명분산은 87.36%이며 12.64%의 분산이 남는다. 검색 점수의 감소율과 동일하지 않다.

|Model|Structure|Parameters|Retrieval dim|
|---|---|---:|---:|
|G0|세 채널 직접 연결|0|771|
|G1|PCA · 훈련 원본 적합|신경망 0|128|
|G2|Linear 771→128|98,816|128|
|G3|771→256, LayerNorm, GELU, 256→128|231,040|128|
|G4-Z|G3와 동일한 backbone|231,040|128|
|G4-Q|Z→128, GELU, 128→64|255,808 합계|64|

G4가 더 가진 24,768개는 head다. EMA 복제는 비학습이고 위 수에는 포함하지 않았다. 모든 Init은 각 실행의 첫 update 직전 상태다. 세 seed 모두 G3와 G4 초기 backbone hash와 실제 Z가 일치했다.""",
)
sec(
    "학습 프로토콜과 계산 비용",
    """원래 FM의 rotating padding 11개, batch 32, 76 update/epoch, 균등 비복원 2개 view, 양방향 InfoNCE τ=0.1, EMA 0.999 및 queue 8,192개를 사용했다. 양쪽 current key와 queue에서 같은 ID 또는 중심 거리 750 m 미만을 제외한다. 별도 IP·복원·객체 feature masking은 없다. 단일 장치에서 전역 배치를 벡터화하고 실행을 두 GPU에 분산했다. 첫 step과 queue가 찬 step에서 기존 local_infonce_sum으로 대조했다.

AdamW β=(0.9,0.999), ε=10⁻⁸, weight decay 0.0001, clipping 1, 760 update warm-up으로 0.001에 도달하고 15,200까지 cosine 감쇠한다. 매 5 epoch 원본 gallery에서 projection 전 validation CE를 최소화했다. 차이 0.0001 미만은 hardest-negative margin, 이후 이른 epoch 순이다. 기존 patience 4회, 최대 200 epoch를 적용했다. G4-Q도 Z에서 선정한 같은 checkpoint다. G0 평가 재식별 진단은 사전에 계산했지만 학습·선정에 쓰지 않았다.

두 RTX A6000에서 12:37:29–12:38:52 KST, wall 83초, 9회 합계 151.67 실행초(약 0.042 GPU·h), 총 1,545 epoch였다. 단계 시간은 검증을 포함하고 원자료 추출과 후속 평가는 제외한다. 최대 torch 할당 217.96 MiB, 1초 간격 장치 사용률 평균 39.5%와 35.7%다. 작은 네트워크와 사전 계산한 771차원 입력에 해당한다.

E3부터 epoch 말마다 queue의 고유 ID는 2,421개, 중복 key 비율은 70.45%다. 두 뷰를 모두 저장해 가장 오래된 key는 최대 128 update 전이다. 평균 유효 음성은 8,225.59개, 동일 ID가 허용된 건수는 0이었다. 격자 내부 면적 중첩은 없다. 원천 객체 ID를 공유하는 장면 5,738쌍 중 103쌍은 750 m 이상이라 허용된다. 공식 구현에는 별도 공유 객체 배제 규칙이 없다. queue에서 이런 key는 질의당 평균 0.288개다. 실제 false negative 개수를 뜻하지 않는다.""",
)
tab(
    csv("runs")[["model", "seed", "device", "epochs", "best", "seconds", "MiB"]],
    "Training runs and selected epochs",
)
sec(
    "Learning curves",
    """CE와 margin은 소수의 순위 역전이 발생하기 전에도 변한다. G2·G3은 대체로 예산 끝까지 개선했으며 G4의 선정 시기는 E90–105다. 초기 G3–G4의 가중치는 같아도 학습 종료 시점까지 동일한 대조는 아니다.""",
)
fig("learning", "Training loss and validation metrics across all nine runs")
sec(
    "Validation 및 evaluation 재식별",
    """검증 2,000/1,000, 평가 18,000/9,000 query/gallery다. L2 cosine의 안정 내림차순으로 동점은 scene ID 순이다. CE는 온도 0.1, margin은 정답에서 최상위 오답 cosine을 뺀 값이다. FM의 가용 validation.npz에는 동일 ID의 256차원 원본과 질의가 있다. E60 Hit@1은 직접 재계산과 ablation10_20261119의 validation_summary.csv 모두 99.85%다. 과거 요약의 99.95%는 이 checkpoint 수치와 일치하지 않는다. FM 평가용 18,000개 증강 질의 임베딩은 재사용할 수 없어 FM의 평가 재식별 수치는 비워 뒀다.

훈련·검증·평가에서 세 유형 모두 없는 장면은 95·35·373개다. G0의 평가 Hit@1은 95.74%이며 빈 원본과 그 질의를 제외하면 99.88%다. 이미 구별이 쉬운 상황에서 CE와 margin은 학습으로 대폭 달라졌다. 동일 입력에 대한 동점 처리와 부동소수점 오차의 영향 때문에 Hit@1의 작은 차이를 실질적 우위로 해석하지 않는다.""",
)
idn = csv("identification")
for split in ["validation", "evaluation"]:
    tab(
        idn[idn.split == split]
        .groupby("model")[
            ["hit1", "hit5", "hit10", "mrr", "ce", "margin", "positive", "negative"]
        ]
        .mean()
        .reset_index(),
        split.title() + " · source retrieval",
        5,
    )
sec(
    "Controlled Spatial Perturbation",
    """세 유형이 모두 있는 평가 장면 256개를 고정 난수 204로 추출했고 구멍이 있는 건물·선·두 점을 포함한 합성 장면도 사용했다. S=1−cosine이다. P1 입력 역순, P2 장면 중심까지 같은 전역 이동, P9 직선부를 최대 5 m로 세분한 평균 변화는 10⁻¹⁵ 미만이다.

P3은 사방 중 100 m 이동 가능한 도로가 가장 많은 방향을 택하고 그 도로들만 원본과 모든 거리 조건에 동일하게 넣었다. 선택된 도로 전체를 이동하므로 자르거나 길이를 바꾸지 않는다. 외곽 도로까지 포함한 원 장면과는 분모가 다르다. P4 회전, P5 반사, P6 내부 건물 쌍의 경계상자 중점 교환(247장), P7 중점 고정 가로 1.25·세로 0.8배, P8 POI 균등 재배치, P10 최소 건물 하나 제거(255장)와 꼭짓점 ±0.4 m 흔들기, P11 각 객체가 창에 들어가는 범위에서 독립 이동을 적용했다. P10은 총량 변경을 허용했고 흔들기에서 경계 제한·invalid 원복을 사용했다. 나머지는 유형별 총량과 유효성을 검사했다. 새 중첩이나 비현실적인 교차는 발생할 수 있다.

G0는 도로 5 m 이동 0.0024, 100 m 이동 0.0771, 90° 회전 0.2790, 전면 재배치 0.2011이다. G2는 각각 0.0552, 0.5982, 0.9888, 0.9709다. 학습은 작은 이동에도 반응을 키운다. 방향 변화를 잘 구별해도 위치 오차를 허용해야 하는 검색에서는 비용이 된다. 건물 위치 교환과 면적 보존 형태 변환 신호는 상대적으로 작았다.""",
)
for k, t in [
    ("distance", "Controlled road translation"),
    ("sensitivity", "Transformation sensitivity"),
    ("distributions", "Distributions over actual scenes"),
]:
    fig(k, t)
sec(
    "실제 장면 간 기하학적 대응",
    """서울 9,000개 원본 전체를 질의와 gallery로 사용했다. Standard는 자기 자신을, Non-local은 중심 거리 2 km 미만을 제외했다. Fourier 입력과 독립적으로 두 창을 중심과 북쪽에 맞췄다. 이동·회전 최적화는 없다. 모든 점수가 클수록 좋다. Random은 난수 2512로 고른 무작위 이웃이다. FM과 FM-Init은 벡터 속성·배경 및 raster도 사용한 기존 서울 reference다. 확인한 M123은 전국 250 m atlas 1,546,559행으로 동일 표본에 연결할 수 없었다.

- B2/B5/B10은 2/5/10 m pixel 중심에서 건물 점유 합집합의 IoU다.
- Rbuf는 2 m 격자에서 선까지 거리 ≤5 m의 점유 IoU다. axis는 방향을 π 주기로 접은 길이 가중 18구간 히스토그램 cosine이다. 서로 반대인 진행 방향은 구별하지 않는다.
- R50은 같은 도로 버퍼의 50 m 셀별 점유비 100개 간 cosine이다. 이전 전국 연구의 Road50 수치와 직접 비교하지 않는다.
- KDE는 10 m histogram에 σ=20 m Gaussian을 적용한 POI 밀도면 cosine이다. 두 쪽 모두 비면 지표에서 제외하고 한쪽만 비면 0이다. 유효 query–neighbor 쌍을 평균한 다음 seed를 균등 평균했다. n_ 열이 지표별 유효 쌍 수다.

G0는 기존 FM보다 7개 지표가 모두 높았다. 건물·도로·POI가 다 있는 질의에서도 같은 방향이다. G0-equal은 POI 기여를 줄이며 건물과 도로를 개선했다. B-only·R-only·P-only는 각 유형에서 높지만 다른 유형의 점수를 잃었다. PCA는 전체 패널에서는 G0에 근접하며 세 유형이 있는 질의에서는 세부 정보 손실이 드러난다.""",
)
geo = csv("geographic")
cols = ["B2", "B5", "B10", "Rbuf", "axis", "R50", "KDE"]
focus = ["Random", "FM-Init", "FM", "G0", "G0-equal", "G1", "G2", "G3", "G4-Z", "G4-Q"]
main = geo.query('mode=="nonlocal" and K==10')
for g in ["all", "all_types"]:
    a = main[main.group == g].groupby("model")[cols]
    tab(a.mean().reset_index(), "Non-local Top-10 · " + g)
    if g == "all":
        tab(a.std().dropna().reset_index(), "Sample SD · three training seeds", 5)
fig("geo", "Independent geometry metrics, non-local Top-10")
tab(
    geo[(geo.group == "all") & geo.model.isin(focus)]
    .groupby(["mode", "K", "model"])[cols]
    .mean()
    .reset_index(),
    "Standard and non-local rankings by K",
)
tab(
    main[main.model.isin(focus) & main.group.isin(["sparse", "observed", "empty"])]
    .groupby(["group", "N", "model"])[cols]
    .mean()
    .reset_index(),
    "Sparse (1–20 objects), observed and empty queries",
)
add(
    "빈 질의는 기하 근거가 없어 이웃을 해석할 수 없다. 영벡터는 정렬된 ID 앞쪽으로 몰릴 수 있다. G0-equal과 단일 유형도 해당 유형이 비면 같은 주의가 필요하다. 빈 장면끼리 1점을 부여하지 않았다."
)
sec(
    "Representation diagnostics",
    """아래 norm은 정규화 전이다. 기존 FM은 단위화된 산출물만 사용했다. cosine 분포는 ID 정렬에서 313행 순환한 표본이다. 단위 표현의 중심화 공분산 고윳값 비율을 p라 하면 effective rank=exp(−Σ p log p), participation ratio=1/Σp²다. G2와 G3의 유효 순위가 증가했고 표현 전체가 상수로 붕괴한 정황은 없다. 단독 재식별이 공간적 대응을 보증하지 않듯 높은 rank만으로도 검색 품질을 판단하기 어렵다.""",
)
tab(
    csv("representation")
    .groupby("model")[["dim", "norm", "rank", "pr", "pc95", "cos", "sd", "p05", "p95"]]
    .mean()
    .reset_index(),
    "Geometry of the normalized embedding space",
)
fig("rank", "Effective rank of the evaluation gallery")
tab(
    csv("changes").groupby("model")[["cka", "overlap", "cos"]].mean().reset_index(),
    "Linear CKA, non-local Top-10 overlap and paired cosine vs initialization",
)
add(
    "256개 통제 표본에서 한 유형 또는 대역을 0으로 두고 1−cosine을 재계산했다. G0의 P 제거는 0.403, B 제거는 0.077이다. G2의 도로 제거는 0.485로 G0 0.119보다 크다. 10 m 파장 제거도 G0 0.0043에서 G2 0.0388로 커진다. 이는 입력 제거 민감도이고 상호작용을 분리한 인과적 기여율은 아니다."
)
fig("frequency", "Channel and frequency ablations without retraining")
sec(
    "Inspector 실제 사례",
    """seed 152973715의 Non-local Top-3을 보여 준다. 첫 칸은 질의이고 노란 바탕은 여러 모델에서 공통으로 검색된 후보이다. 30개 이상 건물, 10개 이상 도로, 50개 이상 POI가 있는 질의에서 두 모델 Top-10 차이의 양·음 극단을 사후 선택했다. 표는 seed 평균이며 그림과 이웃 수가 다르다. 성공 빈도 추정에는 사용할 수 없다.""",
)
ex = csv("examples")
tab(ex.drop(columns=["id"]), "Selected retrieval contrasts")
for j, label in enumerate(
    [
        "Road layout gain over FM",
        "Road layout loss against FM",
        "Footprint agreement",
        "POI concentration",
        "Road axis alignment",
    ]
):
    a = ex.iloc[j]
    add(
        f"[Query {a.row} · {a.id}](http://127.0.0.1:8905/?q={a.row})　{a.model} {a.metric} {a.score:.4f}, {a.ref} {a.base:.4f}"
    )
    fig("case" + str(j), label)
add(
    "같은 도로 배치 지표에서 #20은 G0가 앞서지만 #4759는 FM에 못 미친다. #3191은 선 방향을 우선할 때 학습된 G2가 나을 수 있는 예다. 교차로나 경로의 연결성 자체는 axis·R50에서 검증하지 않았다."
)
sec(
    "Init 대비 학습 효과",
    """동일 seed별 동일 query에서 유효한 이웃의 평균을 구하고 모든 seed에서 공통으로 유효한 비어 있지 않은 질의에 대해 개선량을 계산했다. 2 km 격자 단위로 2,000회 재표집한 탐색적 95% 구간이다. 앞 표의 쌍 가중 평균과 분모가 다르다. 갤러리는 고정하며 다중비교를 보정하지 않았다. 공간적으로 일부 중첩된 장면, 고정 seed, 기존 평가 패널의 반복 사용으로 일반화에는 한계가 있다.

G2는 동일 초기화 대비 도로 방향 +0.0511, 버퍼 +0.0126과 동시에 건물 −0.0302, KDE −0.0740을 보였다. G3는 R50 +0.0206, 건물 −0.0213이었다. 선형 인코더는 축 방향에, 비선형은 배치와 건물에 상대적인 강점이 있다. 기존 증강은 판별 신호를 제공하지만 실제 도로망이 그대로인 흡수와 단순 객체의 무변화는 지도 배치 학습의 범위를 제한한다.""",
)
paired = csv("paired")
tab(
    paired[
        paired.ref.str.contains("Init")
        & paired.metric.isin(["B2", "Rbuf", "axis", "R50", "KDE"])
    ],
    "Within-seed differences · positive favours model",
)
sec(
    "Projection head의 효과",
    """G4에서는 **투영 전 Z**를 검색에 권한다. Q는 같은 장면을 찾는 CE가 1.014로 Z의 1.195보다 낮았으나 다른 장소 간 기하 지표 7개가 모두 낮았다. G3와 비교하면 Z의 건물·POI 대응은 조금 높으며, 도로 버퍼·축·배치는 낮다. Z가 학습 중 투영층을 거쳤다는 사실과 선정 epoch·출력 차원의 차이가 섞이므로 구조 한 가지의 인과효과로 단정하지 않는다.""",
)
tab(
    paired[paired.model.eq("G4-Z") & paired.ref.isin(["G3", "G4-Q"])],
    "Projection and backbone comparisons",
)
sec(
    "종합 결론과 후속 연구",
    """1. **현재 기하 검색에는 학습이 필수적이지 않다.** 세 유형의 균형과 해석 가능성을 우선해 G0-equal을 기본으로 선택한다. 원시 G0와 동일한 입력으로 구현할 수 있고 이후 선정된 가중치는 없다. POI에 비중을 둘 때는 G0, 128차원 제약이면 G1, 축 방향에 집중하면 G2를 고려한다.
2. 선분 분할과 순서에는 불변이고 위치·방향·크기에는 반응한다. 작은 건물 형태 차이는 상대적으로 약하다. 복소 합은 객체 ID와 연결성을 잃고 고주파를 유한하게 표본화하므로 모든 배치를 고유하게 표현하지는 않는다.
3. CL은 분산을 넓히고 도로의 국지 방향과 완충 영역 겹침을 개선했다. G0·PCA·Init보다 모두 우수한 학습 구성은 없다. 현재 CL을 기하 전체의 표준으로 채택할 근거는 부족하다.
4. 학위논문에는 객체 중심 표현과 장면 수준 선형 합산의 비교, 재식별과 실제 장소 검색의 불일치를 독립 결과로 제시할 가치가 있다. 다음 단계에서는 별도 지역에서 동결 평가 후 의미·LC·DEM을 독립 블록으로 추가해 기하 개선이 유지되는지 검토할 수 있다. 이번 실행에는 포함하지 않았다.""",
)
sec(
    "재현과 산출물",
    """기존 실행 자료는 외부 연구 저장소에 유지한다. 서버에서 아래 SSH 터널을 연 뒤 [Inspector](http://127.0.0.1:8905/)에 접속한다. 0–8999번 행 또는 scene ID를 입력한다. 256건의 표본에서 이동·회전·반사 전후와 seed 평균 민감도도 비교할 수 있다. 브라우저와 저장 순위·cosine 대조 768건을 검증했다.

```bash
ssh -N -L 8905:127.0.0.1:8905 dhnyu@songlab
```

fuse 루트에서 rgeo 환경을 사용한다. 현재 W는 /mnt/hdd002/dhnyu/fusedata/experiments/post_defense/geometry500/20261227_1232, F는 reports/20261227_1232_geometry500이다. W의 split.npy는 원본 및 고정 view의 복소 계수, split_features.npy는 최종 입력이다. split은 training, validation, evaluation 중 하나다. runs/모델-seed 아래 init.pt, best.pt, final.pt가 있고 vectors와 ranks에 실제 검색 배열이 있다. 원자료와 학습 체크포인트는 Git에서 제외한다.

[실행 순서](REPRODUCIBILITY.md) · [체크포인트 지문](checkpoints.csv) · [입력 지문](inputs.json) · [평가표](geographic.csv) · [공간 통제](perturbations.csv) · [선정 이력](history.csv) · [Inspector 점검](browser.json)""",
)
add((d / "REPRODUCIBILITY.md").read_text().split("## 재현 명령")[-1])
add(" · ".join(f"[{p.stem}]({p.name})" for p in sorted(d.glob("*.csv"))))
md = "\n\n".join(out) + "\n"
(d / "FINAL_REPORT.md").write_text(md)
html = BeautifulSoup(
    subprocess.check_output(
        ["pandoc", "-f", "gfm", "-t", "html5", "--wrap=none"], input=md.encode()
    ).decode(),
    "html.parser",
)
nav = ""
for i, h in enumerate(html.select("h2"), 1):
    h["id"] = f"s{i}"
    nav += f'<a href="#s{i}">{h.text}</a>'
for t in html.select("table"):
    t.wrap(html.new_tag("div", attrs={"class": "scroll"}))
for im in html.select("img"):
    path = d / im["src"]
    im["src"] = (
        "data:image/"
        + ("jpeg" if path.suffix == ".jpg" else "png")
        + ";base64,"
        + base64.b64encode(path.read_bytes()).decode()
    )
    im.wrap(html.new_tag("button", attrs={"class": "zoom", "title": "확대"}))
assert i == 19 and len(html.select("img")) == 12
css = """*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#213949;font:16px/1.85 system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}nav{position:fixed;inset:0 auto 0 0;background:#102e41;width:272px;overflow:auto;padding:26px 16px}nav a{display:block;color:#d8ebef;padding:6px;font-size:13px}nav a:hover{background:#21615f}main{margin-left:272px;max-width:1550px;padding:4vw 5vw}h1{font-size:clamp(29px,3.8vw,59px);line-height:1.2;letter-spacing:-.04em}h2{margin-top:64px;border-top:3px solid #108274;padding-top:18px;line-height:1.45}a,strong{color:#00685f}a{text-decoration:none}a:hover{text-decoration:underline}em{font-size:14px;color:#44647d}pre,blockquote{margin:18px 0;padding:16px 23px;background:white;overflow:auto;border-left:4px solid #e7a048}table{font:14px/1.55 system-ui;font-variant-numeric:tabular-nums;white-space:nowrap;border-collapse:collapse;width:100%;background:white}td,th{padding:9px;text-align:right}th{position:sticky;top:0;background:#174858;color:white}td:first-child{text-align:left;font-weight:650}tr:nth-child(even){background:#e6eff5}tr:hover{background:#c5efe5}.scroll{max-height:70vh;overflow:auto}.zoom{padding:0;border:none;background:none;width:100%}.zoom img{width:100%;cursor:zoom-in}dialog{padding:0;border:none;max-width:97vw;max-height:95vh}dialog img{cursor:zoom-out;display:block}dialog::backdrop{background:#071f32de}dialog button{position:fixed;top:3vh;right:3vw;background:#103448;color:white;padding:10px;border:none;cursor:pointer}@media(max-width:880px){nav{position:relative;max-height:180px;width:auto}main{margin:0}}@media print{nav,dialog{display:none}main{margin:0}.scroll{max-height:none}td,th{padding:3px;font-size:8px}}"""
js = """<dialog><button>닫기 ×</button></dialog><script>
const box=document.querySelector('dialog');document.querySelectorAll('.zoom').forEach(b=>b.onclick=()=>{box.append(b.firstElementChild.cloneNode());box.showModal();box.scrollTo(0,0)});box.onclick=()=>box.close();box.onclose=()=>box.querySelector('img').remove()
</script>"""
(d / "FINAL_REPORT.html").write_text(
    '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>서울 500 m · Geometry-only Scene Encoder</title><style>'
    + css
    + "</style><nav>"
    + nav
    + "</nav><main>"
    + str(html)
    + "</main>"
    + js
    + "</html>"
)
