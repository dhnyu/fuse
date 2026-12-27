# 서울 500 m 장면 기하 증강 재현

기준 저장소 3ca9b15와 기존 geometry500/20261227_1232의 측정값·공유 라이브러리·P3/P4/P5 및 rgeo 환경을 사용한다. 아래는 새 실험을 위한 순서다. 최초 실행자와 다른 경로에서 재현할 때 env.sh의 A와 T를 새 디렉터리로 지정하고 서비스 포트를 조정한다. 완료된 자료에 대고 재생성하지 않는다.

```bash
source python/supplementary/geoaug/env.sh
python "$C/bank.py" source
python "$C/bank.py" check
python "$C/edge.py"
python "$C/bank.py" build
python "$C/legacy.py"
python "$C/study.py"
python "$C/preflight.py"
python "$C/relative.py"
python "$C/controls.py"
python "$C/learn.py" 0 smoke
tmux new -d -s ga_learn "bash $C/run.sh"
tmux new -d -s ga_eval "source $C/env.sh; python $C/evaluate.py"
tmux new -d -s ga_geo "source $C/env.sh; python $C/geometry.py"
tmux new -d -s geoaug_inspector "source $C/env.sh; python $C/server.py"
```

각 run의 done은 200 epoch 보존 후 작성된다. ga_eval과 ga_geo가 정상 종료했고 pair_cache.npz와 모든 tested 파일을 확인한 뒤 다음 단계로 진행한다.

```bash
python "$C/verify.py"
python "$C/combine.py"
Rscript R/supplementary/geoaug/visualization.R
python "$C/ui.py" final
python "$C/report_aug.py"
python "$C/package_report.py"
python "$C/check.py"
```

메모리 매핑된 emb.npy는 [201,9000,128] float32 원시 출력이다. nn.npy는 [201,9000,10] int16 행 번호다. cosine은 선택 행들을 float64 단위 벡터로 바꾸어 계산한다. 0.pt부터 200.pt에는 online 가중치를 보존했다. optimizer를 이어서 학습하는 용도가 아니다. 검증 손실 최소값은 runs.csv와 done에서 조회한다. seed별 순서는 이전 order*.npy를 유지하고 OA에서는 왼쪽 인덱스만 0으로 대체했다.

원본 복소수와 A0는 기존 저장소에 있다. 새 전략별 복소수는 A/{training,validation,evaluation}.npy, 입력 특징은 *_features.npy, 장면과 연산별 기록은 같은 이름의 parquet이다. P5 원본 델타를 복원한 지도는 *.a0에 저장한다. 학습 은행 난수는 분할·행·연산·view 번호로 고정하고 모델 seed와 분리했다. study.csv의 group은 질의 집단이며 전체 갤러리 식별 지표는 all 행에 기록했다. 정규화 각주와 공통 검증 정의는 본문을 따른다.
