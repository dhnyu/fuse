# 서울 500m · GS3-A 손실 비교 재현

기준 커밋 research/final-20261218 6a4f29c. fuse reduced 94081aa와 논문 reduced 886bc41을 참조했다. 저장소 루트에서 기존 rgeo 환경, 두 GPU와 이전 Geometry500·GeoAug·GS 저장소가 필요하다. GS 입력 및 학습 순서를 새로 샘플링하지 않는다.

```bash
source python/supplementary/obj/env.sh
echo "$X" "$U" "$O" "$Y"
# 기존 보고서를 덮어쓰지 않도록 별도 식별자와 빈 GPU를 사용
tmux new -ds obj_replay 'OBJ_RUN=$(TZ=Asia/Seoul date +%Y%m%d_%H%M) bash python/supplementary/obj/reproduce.sh'
# 원본 결과 서비스가 종료된 경우에만 실행
tmux new -ds obj_inspector 'source python/supplementary/obj/env.sh; python "$L/objserve.py"'
python "$L/browser.py" full
```

- X는 /mnt/hdd002/dhnyu/fusedata/experiments/post_defense/obj/20261227_1511 이다. U는 같은 상위 디렉터리의 gs/20261227_1428, O는 geometry500/20261227_1232다. 새 실험은 X 아래에만 쓰며 보고서 경로는 Y다.
- 원본 ID는 O/{training,validation,evaluation}.csv 행 인덱스(0 기반)다. U의 keys.json, *_bank.npy, *_orig.npy와 O/order{seed}.npy를 사용한다. restore.py는 P3와 P5의 scene_id, local_entity_id를 연결한다. A0는 X/{validation,evaluation}.npy다. S1/S2/S3는 종전 입력을 그대로 쓴다.
- 각 runs/모델-seed/ 아래 E.pt는 온라인 encoder state_dict, zE.npy는 정규화 전 평가 벡터, rE.npz는 Top-5 ID·점수 및 Top-10 ID, ids.npy와 cos.npy는 Top-5 누적본이다. tE.npy는 훈련 원본·첫 증강의 온라인 벡터와 원본 교사 벡터다. O6의 마지막 슬롯은 온라인 원본의 복사본이다. queueE.npz는 E≥1 마지막 배치의 첫 행이다. optimizer와 모든 step의 큐를 복구하는 파일은 없다. 완료된 실행은 건너뛰고 중단된 실행은 해당 seed의 E0부터 다시 계산한다.
- run_obj.py에서 학습 전에 검증 규칙을 정의했다. Init은 E0, best는 A0·S1·S2·S3의 평균 검증 CE 최소, geometry는 G 최대, semantic은 J 최대, Final은 E200이다. 세 극값의 후보는 E1–200이며 같은 값이면 이른 epoch다. evaluation 최고점은 posthoc.csv에만 별도 표시한다.
- assess.py는 GS의 공간 지표 캐시를 전용 복사본으로 확장한다. grid.py와 train_pairs.py가 저장하는 값은 독립 관측 공간 지표다. 임베딩 유사도 전체 행렬은 저장하지 않는다. relations.py의 고정 사전과 실제 큐를 구분한다. O6에는 관계 target이 없어 해당 진단을 해석하지 않는다. O1의 t는 사후 설명용 분포로 학습 가중치가 0이다.
- 재검산은 check_obj.py, verify.py, assess.py, browser.py를 사용한다. 학습 가중치는 seed별 GS3-A와 같으며 CUDA·라이브러리 변경 시 bit 단위 재현을 보장하지 않는다. 통계는 2km 블록, 고정 gallery, 동일 질의, 반복 3,000회, RNG 177이다. 개별 모델의 반복 시점 및 다중 지표 비교는 탐색적 해석으로 제한한다.
