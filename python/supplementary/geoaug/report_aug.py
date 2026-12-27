import os
import subprocess
import base64
from pathlib import Path
from bs4 import BeautifulSoup
import pandas as pd

d = Path(os.environ["T"])
a = Path(os.environ["A"])


def read(k):
    return pd.read_csv(d / (k + ".csv"))


study = read("study").query("group=='all' and strength==0")
main = read("geo").query("mode=='nonlocal' and group=='all' and K==10")
h = read("history")
runs = read("runs")
cross = read("cross").query("state=='best' and pair=='OA'")
models = ["G3", "G5", "G6", "G7", "G8", "G9", "G10"]
allm = [
    "FM-Init",
    "FM",
    "G0",
    "G0-equal",
    "G1",
    "G2",
    "G4-Z",
    "G4-Q",
    "G3-Init",
] + models
keys = ["B2", "Rbuf", "axis", "R50", "KDE"]
scores = main.query("state=='best'").groupby("model")[keys].mean().loc[allm]
tr = read("trajectory")
out = [
    "# 장면 단위 기하 증강과 대조학습의 효과",
    "서울 500 m　/　Geometry-only G3, G5–G10　/　2026.12.27",
    "[증강](http://127.0.0.1:8906/?tab=aug)　[모델 비교](http://127.0.0.1:8906/?tab=models)　[Epoch별 검색](http://127.0.0.1:8906/?tab=epoch)　[보고서 묶음](report_bundle.zip)",
]
add = out.append


def sec(k, s):
    idx = sum(t.startswith("## ") for t in out) + 1
    add(f"## {idx:02}　{k}")
    add(s)


def tab(x, name):
    add(
        "*Table — "
        + name
        + "*\n\n"
        + x.round(4).fillna("—").to_markdown(index=False, disable_numparse=True)
    )


def fig(k, name):
    p = next((d / "figures").glob(k + ".*"))
    add(f"![{name}](figures/{p.name})\n\n*Figure — {name}*")


sec(
    "Executive Summary",
    f"""**공간 배치 검색에는 G0-equal을 유지한다.** 장면 중심 Fourier 계수의 건물·도로·POI 블록을 각각 단위화한 뒤 연결하는 고정 표현이다. 2 km 이상 떨어진 상위 10개에서 건물 IoU는 {scores.at["G0-equal", "B2"]:.4f}, 도로 배치는 {scores.at["G0-equal", "R50"]:.4f}였다. 신규 학습 여섯 모델의 각 지표 최댓값은 {scores.loc[models[1:], "B2"].max():.4f}, {scores.loc[models[1:], "R50"].max():.4f}였다. POI 밀도 대응에는 G0, 도로 축에는 G2가 더 적합하다.

S3 평가 질의의 Hit@1은 Init 35.93%, G3 39.22%, G5 78.32%, G8 80.77%였다. 그러나 G8의 실제 R50은 0.4118로 Init 0.4355보다 낮았다. 새 증강은 같은 장소를 알아보는 과제를 어렵게 만들었다. 학습 후 회전·축척 차이에 대한 강건성을 얻었지만, 원본 장면끼리 비교할 때 작은 위치 차이까지 구별해야 하는 과제에서는 비용이 따랐다. G5의 Non-local Top-5 R50은 E0 0.4523에서 E8 0.4805로 올라갔다. 검증 CE로 선택된 E143·175·200에서는 평균 0.4443이었다. 이 관찰로 평가 자료에 맞춰 선정 epoch를 바꾸지 않았다.""",
)
sec(
    "기존 실험에서 남은 문제",
    """기준 커밋 3ca9b15의 geometry500 보고서와 spectral.py, fit.py, spatial.py, compare.py 및 Inspector를 대조했다. 학위논문 reduced 886bc41의 §3.2와 §3.5는 객체별 기하와 같은 장소의 변형 관측을 설명한다. 이번 실험은 선행 G0–G4의 장면 단위 합산을 고정했다. 기존 P4의 도로 흡수는 선적분을 거의 바꾸지 않았다. 기존 G3의 도로 대응 개선과 건물·POI 저하가 약한 변형 때문인지가 출발점이다. 이전 G3는 A0 검증만으로 선정했으므로 새 공통 기준으로 재선정한 G3와 구분한다.""",
)
sec(
    "검증할 가설과 비교 구조",
    """중간 수준의 축척·방향·객체 변화에도 전체 구성이 비슷하다면 같은 장소로 인식할 수 있다는 가설을 검증한다. 동시에 북쪽을 고정한 두 장소의 검색에서는 바로 그 방향과 위치가 중요하다. 전자는 동일 장면 식별, 후자는 원본 간 기하 대응으로 분리했다. G5/G6는 S1, G7/G9는 S2, G8/G10은 S3의 공통 은행을 쓴다. 각 쌍의 앞 모델은 원본–증강(OA), 뒤 모델은 독립 증강–증강(AB)이다. 기존 G3는 A0의 AB다.""",
)
sec(
    "좌표변환과 원천 GIS 감사",
    """EPSG:5186에서 장면 중심을 뺀 좌표에 x′ = s R(θ)x 를 적용한다. A1은 s ∈ [1.05,1.20], A2는 [0.80,0.95], A3·A4는 각각 −20°에서 −5°, 5°에서 20°까지 균등분포다. 세 유형에 같은 변환을 쓴다. A5는 절단 뒤 유형별로 r ∼ U(0.05,0.20)을 뽑아 min(n−1, floor(nr+0.5))개를 비복원 삭제한다. 빈 유형은 비어 있고 singleton은 유지된다. 도로도 길이 자체가 사라진다. 다중 부분은 원천 객체 단위다.

bank.py는 510 m 반폭으로 원천 후보를 가져와 최종 사각형의 역상과 교차하는 객체만 골라 한 번에 변환하고 자른다. 기본 극한에서 역상 반폭은 250(cos20°+sin20°)/0.8 = 400.54 m, 중심에서의 최대 반경은 441.95 m다. 추가 시험은 회전과 축척을 단독 적용한다. 중심이 서울 경계에 가까우면 400 m 버퍼만으로 전 방향 보장이 어렵다. 보수적인 401 m 반폭 정사각형이 버퍼를 벗어난 장면은 훈련 44, 검증 22, 평가 192개였다. edge.py에서 반폭 402 m와 반경 444 m의 교집합으로 확인하고, 동일 원천의 버퍼 밖 건물 123개·도로 16개·POI 183개를 보충했다. 관측 중심과 split은 그대로다.

원자료는 study_data의 seoul_B/R/P, 보충분은 main_data/korea_B/R/P로 POI는 5179에서 변환했다. 원본 캐시와 별도로 무변환 절단을 12,421장 검산했다. 건물 계수 최대 절대차는 3.73×10⁻⁷ 미만, 도로는 약 0.00594였다. POI는 경계에 매우 가까운 점이 캐시에 빠진 예가 있었고, 10⁻⁶을 넘는 차이가 훈련 66, 검증 29, 평가 249장에서 나타났다. 최대 51개 차이의 원인을 전부 확정하지 못했다. 원본과 A0는 기존 관측 그대로, 신규는 GIS 재절단이므로 A5에도 미세한 관측 차이가 섞일 수 있다. 산출물의 *_check.csv에 보존했다.""",
)
sec(
    "같은 장소에서 본 변환",
    """이전 실험의 공개 사례 #20을 결과와 무관하게 고정했다. 원본 / A / B 순서다. 고정 강도의 A1–A4는 결정론적이라 A와 B가 동일하다. 실제 학습은 연속 강도를 독립 추출한다. S1은 다섯 연산의 균등 추출, S2는 네 기하 연산 중 하나에 확률 0.5로 삭제 추가, S3는 축척·회전·삭제 모두 적용이다. Inspector에서 유입 객체를 별도로 표시할 수 있다.""",
)
fig(
    "views",
    "Original and paired observations • A0–A5 at 15 where applicable, then S1–S3",
)
fig(
    "strength",
    "Clockwise rotation at 5, 10, 15 and 20 degrees • fixed strength within each row",
)
sec(
    "학습 전 증강 진단",
    """검증 1,000장 전체에서 A0–A5, S1–S3의 두 view를 계산했다. 아래 cosine과 기하 대응은 원본–첫 view 또는 첫–둘째 view다. OA의 Hit@1은 두 변형 질의를 원본에, AB는 둘째를 첫째에 검색했다. 빈 벡터의 내적은 0이며 동점은 행 번호 순이다. 회전과 축척 변화로 정밀한 겹침은 줄어든다. 삭제만으로는 변화가 작다. A3·A4는 회전 방향이 달라도 유사한 손실을 보인다. 고정 강도별 결과 및 희소 장면(총 1–20개)은 [study.csv](study.csv)에 있다.""",
)
tab(
    study[
        ["aug", "pair", "cos_q50", "equal_q50", "identical", "rawhit1", "eqhit1", *keys]
    ],
    "Validation preservation and training-free identification",
)
fig("positive", "Cosine distributions by entity type • intervals include empty blocks")
fig(
    "frequency",
    "Absolute change in normalized complex coefficients • radial bins 1–3, 4–6, 7–8",
)
tab(
    study.query("pair=='OA'")[
        ["aug", "Bdc", "Rdc", "Pdc", "mag", "phase", "low", "mid", "high"]
    ],
    "Absolute mass differences in m², m and counts, magnitude and wrapped phase in radians",
)
add(
    "주파수별 정규화 복소 차이의 절대량은 원래 신호 크기에 의존한다. phase는 두 계수 곱의 크기가 10⁻¹²보다 큰 항에만 정의했다. 높은 주파수의 절대 변화가 작아도 위상 안정성을 뜻하지 않는다. identical은 입력 최대 절대차 10⁻⁸ 미만이다."
)
sec(
    "양성 쌍의 실제 난이도",
    """훈련 첫 seed의 첫 epoch 순서로 양성과 배치·누적 큐의 거리 허용 음성을 복원했다. 아래 음성은 G0에서 같은 키 구성에 대한 분포이며 학습 중 갱신된 EMA 내적은 아니다. Non-local은 훈련 원본 내 2 km 이상 상위 10개다. A0의 높은 유사도가 완화됐지만 S3의 AB는 원본 장면을 공유해도 상대각이 40° 가까이 벌어진다. S3 AB에서는 약 39%가 20°보다 큰 상대 회전이고, 객체 집합의 평균 Jaccard는 0.525다. 변환이 강해질수록 동등하다고 간주할 수 있는 배치의 범위도 넓어진다.""",
)
tab(
    read("pairs").query("model=='G0' and pair=='AB'")[
        ["aug", "comparison", "p05", "p50", "p95", "same_pair"]
    ],
    "First-epoch positives, allowed negatives and non-local neighbours • same_pair refers to positives",
)
tab(
    read("relative")
    .groupby(["aug", "pair"])
    .mean(numeric_only=True)
    .drop(columns="seed")
    .reset_index(),
    "Actual 200-epoch sampling • absolute angle, larger/smaller scale and source ID Jaccard",
)
add(
    "Jaccard는 동일 원천 객체 집합의 교집합/합집합이며 양쪽 모두 비면 0으로 두었다. over20은 상대각 20° 초과, over120은 큰 축척/작은 축척 1.2 초과 비율이다. [bank.csv](bank.csv)의 loss는 삭제 직전 대비 면적·길이·개수 감소율이며 삭제 미적용 view도 포함한다."
)
sec(
    "고정 구조와 계산 비용",
    f"""장면 좌표를 500으로 나누고 건물 면적분, 도로 호길이 적분, 점 Dirac 응답을 유형 안에서 복소수로 더한다. 구멍은 역방향 링으로 빼고 중첩 면적은 각 객체에 센다. 좌표 보간 없이 원래 edges.so를 호출한다. ρ는 0.5–50 기하 간격 8개, θ는 [0,π) 16개다. 각 유형은 log(1+DC)와 F/(DC+10⁻¹²)의 실수부·허수부를 연결한다. DC는 m²/250000, m/500, 점 수다. 입력 771 → Linear 256 → LayerNorm → GELU → Linear 128, 총 231,040개다. G0-equal은 각 257차원 블록을 먼저 L2 정규화한다. G1은 기존 훈련 원본으로만 적합한 PCA 128이다.

훈련 2,421장당 전략별 8개, 검증 1,000장·평가 9,000장당 각 2개로 신규 view는 118,104개다. 기존 order 배열과 seed별 G3 초기 해시를 재사용했다. 32개씩 순환 패딩 76 step, AdamW 0.001, decay 0.0001, clip 1, 10 epoch warm-up 뒤 cosine, 대칭 InfoNCE τ=0.1, EMA 0.999, 양방향 키 8192개, 750 m 미만과 자신을 제외했다. 기존 구현은 공유 객체를 별도로 배제하지 않는다. 확대 관측으로 원천 객체가 공유될 가능성이 남아 있다. IP나 projection은 없다.

2초 간격 nvidia-smi 표본에서 GPU 0·1의 평균 사용률은 각각 42.6%, 38.5%였다. A6000 두 장에서 21회 × 200 epoch, 총 319,200 update. 실행별 소요 합 {runs.seconds.sum():.1f}초, 최대 PyTorch 할당 {runs.MiB.max():.1f} MiB. 기록과 검색, 디스크 동기화 포함이며 GPU 연산 시간과 다르다. {(a / "start").read_text().strip()}부터 {(a / "end").read_text().strip() if (a / "end").exists() else "진행 중"}까지다.""",
)
tab(
    runs[["model", "seed", "best", "virtual", "seconds", "MiB"]],
    "Validation-selected epochs and hypothetical early stopping",
)
sec(
    "200 epoch 학습 경로",
    "E0는 첫 갱신 전이다. 공식 선정은 A0/S1/S2/S3의 원본 갤러리 CE를 동일 가중 평균하고 E1–200 중 최솟값, 동률은 가장 이른 시점이다. G5의 세 번째 seed와 G8의 첫 seed는 E200 경계에서 선택됐다. 기존 5 epoch 간격, 허용폭 0.0001, patience 4를 같은 공통 CE에 적용한 가상 종료도 따로 계산했다. 종료 없이 끝까지 학습했다.",
)
fig(
    "learning",
    "Loss, identification and separation • every epoch, means over three seeds",
)
sec(
    "기존 및 신규 증강 검색",
    "각 세트 원본 9,000개, 증강 질의 18,000개다. 373개 원본은 세 유형이 모두 비어 있어 순위 동점과 유입의 영향을 받는다. 모든 모형에서 같은 질의, temperature 0.1, 원본 cosine, 거리 제외 없이 평가했다. FM은 새 기하 입력만으로 대응되는 변형 관측을 만들 수 없어 원본 간 검색에만 포함했다.",
)
tab(
    cross.groupby("model")[
        ["hit1", "hit5", "hit10", "mrr", "ce", "positive", "negative", "margin"]
    ]
    .mean()
    .reset_index(),
    "Evaluation identification • four equal query families, margin against hardest negative",
)
sec(
    "교차 증강 일반화",
    "행은 학습 모델, 열은 평가 시의 변형이다. A0에 강한 모델이라도 결합 변환에는 약할 수 있다. [cross.csv](cross.csv)에 AB, OA와 마지막 epoch를 구분했다.",
)
fig("cross", "Cross-augmentation Hit@1 • transformed query versus original")
tab(
    cross.pivot_table(index="model", columns="aug", values="ce").reset_index(),
    "Cross-augmentation retrieval CE • lower is better",
)
sec(
    "실제 장소의 기하 대응",
    """아래 값은 북쪽을 맞춘 500 m 창에서 2 km 이상 떨어진 상위 10개를 검색한 결과다. Fourier에 의존하지 않는 geometry500의 spatial.py를 사용했다. B2는 2 m 격자 중심의 건물 합집합 IoU, Rbuf는 반경 5 m 도로 버퍼의 2 m IoU, axis는 길이 가중 18개 무방향 축 히스토그램 cosine이다. R50은 50 m 셀별 도로 버퍼 점유율 cosine, KDE는 10 m 셀의 POI 수에 σ=20 m 평활을 적용한 cosine이다. 전국 Road50과 정의가 다르다.

양쪽 모두 비어 정의되지 않는 쌍은 제외하고 한쪽만 비면 0이다. 유효 쌍 평균을 seed별로 계산했다. FM은 속성 및 래스터까지 입력한 참고군이다. G2·G4는 기존 A0 선정 모델이다. Standard 및 Non-local, K=1·5·10과 B5·B10, 실제 분모는 [geo.csv](geo.csv)에 있다.""",
)
tab(scores.reset_index(), "Non-local top 10 • all 9,000 queries, higher is better")
tab(
    read("geo")
    .query("mode=='nonlocal' and group=='all_types' and K==10 and state=='best'")
    .groupby("model")[keys]
    .mean()
    .loc[allm]
    .reset_index(),
    "Non-local top 10 • queries containing all three types, gallery unchanged",
)
sec(
    "통제된 공간 변화",
    """선행 실험에서 세 유형이 모두 있는 장면 256개를 seed 204로 추출한 표본을 유지했다. P1 객체 순서, P2 동시 평행이동, P3 도로 이동, P4 회전, P5 반사, P6 건물 위치 교환, P7 면적 보존 형태 변화, P8 점 재배치, P9 분할, P10 소량 제거·jitter, P11 전체 재배치다. P3는 100 m까지 이동 가능한 공통 도로만 사용했다. A 계열은 원천을 다시 잘라 경계 유입·유출도 포함한다. 방향별 ± 회전, 180°, 확대·축소 및 삭제 30%까지의 평균·분위수를 [controls.csv](controls.csv)에 수록했다. 유효 표본 수는 변환마다 다르다.""",
)
co = (
    read("controls")
    .query("state=='best'")
    .pivot_table(index="model", columns="test", values="mean")
)
tab(
    co.loc[
        ["G0-equal", "G3-Init"] + models,
        ["A3_5", "A3_20", "A3_45", "A3_90", "A2_10", "A5_20", "P3_100", "P11"],
    ].reset_index(),
    "Sensitivity • one minus cosine, mean over eligible scenes",
)
fig("controls", "Sensitivity within and beyond the training range")
add(
    "G5에서 작은 회전에 비해 90° 회전과 전체 재배치에는 큰 거리가 남는다. 이 차이는 큰 변환을 구별할 수 있다는 근거다. 작은 이동에 둔감해진 표현이 고정 축의 도로를 더 정밀하게 찾는다는 뜻까지 담지는 않는다. 특히 재절단 변환의 차이를 각도만의 효과로 분리할 수 없다."
)
sec(
    "표현공간의 변화",
    """단위 벡터를 평균 중심화하고 공분산 고유값 비중의 entropy를 지수화해 effective rank를 구했다. cos와 분위수는 313행 순환 대응 표본이다. drift는 같은 장면의 Init 대비 1−cosine이다. 활성 차원과 이웃 변화가 함께 관측되어 전체 장면이 같은 벡터로 수렴한 증거는 없다. 동일한 빈 입력의 동점은 별개다.""",
)
fig("space", "Effective rank, raw norm, pair cosine, drift and neighbour retention")
tab(
    read("zero")
    .query("state=='best'")
    .pivot_table(index="model", columns="channel", values="delta")
    .loc[["G0-equal", "G3-Init"] + models]
    .reset_index(),
    "Input deletion sensitivity • larger indicates a larger representation change",
)
add(
    "신규 전략에서는 G3보다 고주파 블록을 빼도 변화가 작다. 도로 입력 전체 제거에는 여전히 반응한다. 고주파 의존 감소와 도로 중심 학습 완화를 동일시하기 어렵다. 입력 삭제는 상호작용과 분포 이탈을 포함하며 인과적 중요도는 아니다."
)
sec(
    "매 epoch 실제 이웃 변화",
    """저장된 각 상태에서 원본 전체를 임베딩하고 3,000행 단위로 9,000개 전체와 배정밀도 내적을 계산했다. 2 km 미만은 제외하고 동점은 행 순서로 처리했다. 대칭 쌍별 독립 지표를 재사용했다. turnover는 직전 Top-5 중 교체된 비율이다. 아래 peak는 세 seed 평균에서 관측된 사후 최대 시점이며 체크포인트 선택에 쓰지 않았다. rhoCE는 seed별 검증 CE와 실제 점수의 시점 간 Spearman 상관 평균이다. 양수이면 손실이 작아질 때 점수도 작아지는 경향이다.""",
)
fig("geography", "Epoch-wise exact non-local top-5 retrieval • all queries")
tab(
    tr[tr.metric.isin(["B2", "R50", "KDE"])].drop(columns="maximum"),
    "Descriptive peaks including epoch zero, validation-selected results and CE alignment",
)
fig("epochs", "Query 20 • G5, seed 152973715, epoch 0 through 200 including best")
sec(
    "Init · Best · Final",
    "같은 평가 자료에서 비교하되 공식 Best는 검증 CE에만 의존한다. Top-5 경로와 Top-10 요약을 구분해야 한다. G3의 후반 도로 개선은 공통 검증에 의한 이른 선택에서 일부만 드러난다. 신규 G5의 도로 배치는 초기에 상승하고 장기 학습에서 하락한다. 건물과 POI는 첫 epoch부터 저하되는 경향이 있다.",
)
tab(
    main[main.model.isin(models + ["G3-Init"])]
    .groupby(["model", "state"])[keys]
    .mean()
    .reset_index(),
    "Non-local top 10 • common validation versus epoch 200",
)
sec(
    "Seed 일관성과 대응 비교",
    """훈련 seed는 152973715, 101, 202다. 각 모델에서 원본에 해당 유형이 존재하며 모든 seed에서 유효한 공통 질의를 짝지었다. 질의별 Top-10 평균 차이를 seed 평균한 뒤 EPSG:5186 좌표를 2 km 블록으로 묶어 복원 추출 3,000회로 구간을 구했다. 주 표의 유효 쌍 평균과 분모가 다르다. 예를 들어 도로가 있는 공통 질의 7,739개(185블록)에서 G5의 Init 대비 R50 차이는 −0.0192 [−0.0230, −0.0160]이었다. 세 seed 모두 하락했다. 반면 도로 축은 +0.0030 [−0.0003, +0.0061]로 0을 포함했다. 고정 갤러리, 표본화된 세 seed, 반복 관측한 평가 집합에 조건부인 탐색적 구간이며 다중비교 보정이나 지역 외 검증을 대체하지 않는다.""",
)
fig("change", "Matched differences from G3-Init with spatial block intervals")
tab(
    main.query("state=='best' and model in @models")
    .groupby("model")[keys]
    .std()
    .reset_index(),
    "Sample standard deviation across seeds",
)
pp = read("paired")
tab(
    pp[
        ((pp.model == "G5") & (pp.ref == "G6"))
        | ((pp.model == "G7") & (pp.ref == "G9"))
        | ((pp.model == "G8") & (pp.ref == "G10"))
    ]
    .pivot(index="model", columns="metric", values="delta")
    .reset_index(),
    "Original–Aug minus Aug–Aug • G5−G6, G7−G9 and G8−G10",
)
add(
    "OA는 AB보다 상대 변환의 범위가 좁고 공통 객체가 더 많다. 이 설계에서는 도로 겹침·배치와 POI에 대체로 유리했다. S1에서 S3로 갈수록 강건성을 얻는 대신 원래 배치를 잃는 경향이 있다. 개별 변환 단독 학습은 없으므로 결합 전략 차이를 특정 연산 하나에 귀속하지 않는다."
)
sec(
    "같은 질의에서 관찰한 성공과 실패",
    "첫 seed의 기존 사례 #20으로 모든 주 비교 모델을 표시했다. 성공·실패는 세 유형이 있는 질의 중 G5 Best와 Init의 질의별 R50 Top-10 차이가 최대·최소인 사례를 대칭적으로 골랐다. 두 극단 모두 희소하다. #1986은 건물 1·도로 2·점 3개로 G5 상위 세 장에서 오른쪽 아래 사선 도로가 다시 나타난다. #2119는 건물 4·도로 2·점 6개로 좌상단의 짧은 도로 일부가 Init 이웃에 잘 맞았지만 G5에서 그 위치가 달라졌다. 소수의 점유 셀이 R50에 큰 영향을 주므로 평균적인 예가 아니다. 지도는 그중 앞 5개만 표시한다. 건물은 회청색, 도로는 주황색, POI는 녹색이다.",
)
fig("models", "Same query, same non-local gallery • selected checkpoints")
for r in read("cases").itertuples():
    fig(
        r.case,
        f"Query {r.row} • change in road layout {r.delta:+.4f} • G0-equal, Init, G3, G5",
    )
sec(
    "종합 판단과 학위논문 권고",
    """1. **양성 난이도**　A0와 달리 변환 쌍의 cosine은 명확히 낮아졌다. 삭제 단독은 비교적 약했다. 축척과 회전은 전체 구성을 대략 보존하더라도 정밀한 footprint와 도로 대응을 크게 낮춘다. 새로운 양성이 더 유익하다는 가설은 이 사실만으로 성립하지 않는다.
2. **학습 효과**　새 모델은 기존 G3 장기 학습의 건물·POI 손실을 일부 줄였으나 공통 CE로 고른 G3와 비교하면 이점이 줄어든다. Init, G0, G0-equal, PCA를 다섯 지표에서 함께 앞서는 학습 모델은 없었다. G5의 기하 교란 강건성과 실제 검색의 차이가 분명하다.
3. **채택**　기본은 G0-equal, 압축이 필요하면 G1, 학습 비교군은 변환과 pair 구성이 단순하고 도로 대응이 비교적 안정적인 S1 원본–증강 G5의 공통 CE Best를 권한다. G5를 유일한 최적 학습 모델로 확정할 근거는 없다. 같은 장소의 관측 변화에 대한 불변성과 서로 다른 장소의 정렬된 기하 대응을 별도 연구 질문으로 둔다.
4. **후속 검증**　도로 배치가 일찍 정점에 도달한 관찰에 따라 새 분할에서 짧은 학습 예산과 더 좁은 각도·축척 범위를 사전 지정해 검증할 가치가 있다. 이번 평가에서 최대인 epoch로 바꾸거나 지역 외 일반화를 주장하지 않는다.""",
)
sec(
    "재현과 근거",
    f"""[실행 순서](REPRODUCIBILITY.md) · [전체 이력](history.csv) · [대응 비교](paired.csv) · [검산](verification.csv)

외부 경로 `{a}` 아래 runs/모델-seed/에 0.pt–200.pt, emb.npy, nn.npy, history.csv, done이 있다. done의 best로 파일을 찾고 final은 200.pt다. 평가 순서는 geometry500/20261227_1232/evaluation.csv와 같다. 4,221개 상태에서 거리 제한을 모두 확인하고 상태마다 무작위 12개 질의는 독립 재계산했다. 64개 표본 입력의 체크포인트 재추론 및 Inspector 응답과 저장된 결과도 대조했다.

```bash
ssh -N -L 8906:127.0.0.1:8906 dhnyu@songlab
```""",
)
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
assert i == 20 and len(html.select("img")) == 14
css = """*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#213949;font:16px/1.85 system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}nav{position:fixed;inset:0 auto 0 0;background:#102e41;width:272px;overflow:auto;padding:26px 16px}nav a{display:block;color:#d8ebef;padding:6px;font-size:13px}nav a:hover{background:#21615f}main{margin-left:272px;max-width:1550px;padding:4vw 5vw}h1{font-size:clamp(29px,3.8vw,59px);line-height:1.2;letter-spacing:-.04em}h2{margin-top:64px;border-top:3px solid #108274;padding-top:18px;line-height:1.45}a,strong{color:#00685f}a{text-decoration:none}a:hover{text-decoration:underline}em{font-size:14px;color:#44647d}pre,blockquote{margin:18px 0;padding:16px 23px;background:white;overflow:auto;border-left:4px solid #e7a048}table{font:14px/1.55 system-ui;font-variant-numeric:tabular-nums;white-space:nowrap;border-collapse:collapse;width:100%;background:white}td,th{padding:9px;text-align:right}th{position:sticky;top:0;background:#174858;color:white}td:first-child{text-align:left;font-weight:650}tr:nth-child(even){background:#e6eff5}tr:hover{background:#c5efe5}.scroll{max-height:70vh;overflow:auto}.zoom{padding:0;border:none;background:none;width:100%}.zoom img{width:100%;cursor:zoom-in}dialog{padding:0;border:none;max-width:97vw;max-height:95vh}dialog img{cursor:zoom-out;display:block}dialog::backdrop{background:#071f32de}dialog button{position:fixed;top:3vh;right:3vw;background:#103448;color:white;padding:10px;border:none;cursor:pointer}@media(max-width:880px){nav{position:relative;max-height:180px;width:auto}main{margin:0}}@media print{nav,dialog{display:none}main{margin:0}.scroll{max-height:none}td,th{padding:3px;font-size:8px}}"""
js = """<dialog><button>닫기 ×</button></dialog><script>
const box=document.querySelector('dialog');document.querySelectorAll('.zoom').forEach(b=>b.onclick=()=>{box.append(b.firstElementChild.cloneNode());box.showModal();box.scrollTo(0,0)});box.onclick=()=>box.close();box.onclose=()=>box.querySelector('img').remove()
</script>"""
(d / "FINAL_REPORT.html").write_text(
    '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>서울 500 m · 장면 기하 증강과 이웃 변화</title><style>'
    + css
    + "</style><nav>"
    + nav
    + "</nav><main>"
    + str(html)
    + "</main>"
    + js
    + "</html>"
)
