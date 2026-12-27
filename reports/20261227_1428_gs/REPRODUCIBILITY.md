# Seoul GS · 실행과 검증

2026-12-27 KST. 기준 commit 0847e21, 서울 geometry500 20261227_1232와 geoaug 20261227_1305의 원본 및 증강을 읽었다. 작업 시 수정 상태였던 AGENTS.md, README.md, blueprint는 변경하지 않았다. Python은 rgeo 환경의 PyTorch 2.12.0+cu130, 기존 edges.so와 coverage.so, Shapely로 공간 연산을 재사용했다. 도표는 R이다. 아래 명령은 fuse 루트에서 실행한다.

## 결과 열람

기본 환경을 불러오면 U는 /mnt/hdd002/dhnyu/fusedata/experiments/post_defense/gs/20261227_1428, V는 reports/20261227_1428_gs다. 기존 tmux gs_inspector에서 127.0.0.1:8907을 사용한다. 새 서버는 기존 서버가 종료되어 있고 포트가 비어 있을 때만 시작한다.

```bash
source python/supplementary/gs/env.sh
tmux new-session -d -s gs_inspector 'source python/supplementary/gs/env.sh; python -u "$J/viewer.py"'
python "$J/validate.py"
python "$J/check_viewer.py"
python "$J/check_html.py"
```

개인 PC에서 `ssh -N -L 8907:127.0.0.1:8907 dhnyu@songlab` 후 http://127.0.0.1:8907/ 에 접속한다. FINAL_REPORT.html은 단독으로 열 수 있다.

## 별도 실행

같은 입력 스냅샷과 기존 G5 가중치, 객체 bank, 순서, 기존 scene_index가 필요하다. 새 GS_RUN과 독립적인 tmux에서 실행한다. GPU 두 장을 모두 사용하며 기존 GPU 잠금을 획득하지 못하면 중단된다. 아래는 완료한 명령을 의존 순서로 정리한 것이다. 실제 실행에서는 별도 tmux로 독립 작업을 병렬화했다. 전체 재실행에는 약 121 GiB 이상이 필요하다.

```bash
set -eu
export GS_RUN="$(TZ=Asia/Seoul date +%Y%m%d_%H%M)_repeat"
source python/supplementary/gs/env.sh
mkdir -p "$V/figures"
python "$J/orig.py" >"$U/orig.log"
python "$J/identity.py"
python "$J/cache.py"
python "$J/cache.py" aug
python "$J/checks.py"
python "$J/difference.py"
python "$J/observations.py" aug
python "$J/extension.py"
python "$J/baseline.py" >"$U/base.log"
python "$J/train_gs.py" 1 smoke
bash "$J/run.sh"
python "$J/selection.py"
python "$J/diagnose.py"
python "$J/exchange.py"
python "$J/shortcut.py"
bash "$J/extra.sh"
bash "$J/finish.sh"
python "$J/report.py"
```

report.py는 이번 고정 결과의 서술과 표를 조판한다. 새 데이터나 새 설정에는 본문 수치와 사례를 재검토해야 한다. selection.md에 사전 선정 기준을 보존했다. done은 실행 완료 표시이며 기존 결과가 있으면 재학습을 건너뛴다. 중간 epoch의 pt는 online encoder 분석용이며 optimizer 복구용이 아니다.

## 산출물 해석

- U/parts는 P3 tar 이름을 딴 내부 pickle이다. B/R/P.pkl은 GeoAug의 WKB 행과 일치하는 원천 ID 및 코드다. *_bank.npy 축은 창, 원본 후 고정 view, 67개 범주, DC 포함 129개 주파수다. *_bank.csv는 ID별 B/R/P 최대 오차와 재절단 ID 대칭차 개수를 담는다. 훈련 grid 캐시의 증강 행은 사용하지 않는다. 원본 및 평가용 grid만 계산했다.
- U/runs/{A,B,D,Dp,Random,Ext}-{152973715,101,202}/0.pt … 200.pt. 예를 들어 Dp-152973715의 72.pt는 Best-CL, 15.pt는 Best-Semantic이다. G5 가중치는 GeoAug runs/G5-seed에서 읽는다. U/selected와 U/base의 rank는 Standard, Non-local 순이다. 지수는 Geometry500 evaluation.csv의 0 기반 행이다. 정확한 전체 Top-5 검색의 동점은 GPU 결과를 우선하며 CPU에서 E0, E37, 두 선정 epoch 및 E200을 독립 검산했다. E0부터 E200까지 전 후보 거리 조건을 전수 검사했다.
- results.csv는 모드와 K별 결과, means.csv는 Non-local K5의 seed 평균과 표본 표준편차, paired.csv는 공통 유효 query에서의 차이다. semantic/geometry가 모두 정의되지 않는 경우를 1로 채우지 않았다. epochs.csv의 rank는 1,024개 고정 행 추정이다. cross.csv는 평가용 FP32, 검증 CE와 실제 원본 검색은 FP64 similarity다. perturbation.csv의 null은 결합 제거, drop_mean은 S7이다. 모든 시험에서의 작은 음의 민감도는 부동소수점 반올림이다.
- U/spatial.bin은 후보 쌍의 외부 대응 지표 캐시다. epoch별 전체 cosine 행렬은 보관하지 않는다. U/gpu.csv, extragpu.csv는 3초별 장치 측정이며 내부 타이머와 범위가 다르다. 진단·검증 로그는 U 아래에 있다.
