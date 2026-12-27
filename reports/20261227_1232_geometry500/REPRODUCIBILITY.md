# 서울 기하 인코더 재현

## 재현 명령

아래는 새 실행용이다. 이미 완료한 경로를 덮어쓰지 않으려면 새 W와 F를 함께 사용한다. 기존 서버와 동시 서비스할 때는 Inspector의 포트를 구분한다. 원본 실행에서 사용한 초기 시간표와 seed는 order.py에 있다.

```bash
set -e
source python/supplementary/geometry500/env.sh
export W="$D/experiments/post_defense/geometry500/$(date +%Y%m%d_%H%M)_replay"
export F="reports/$(basename "$W")_geometry500"
mkdir -p "$W"/{parts,runs} "$F"/figures
cp reports/20261227_1232_geometry500/REPRODUCIBILITY.md "$F/"
gcc -O3 -march=native -ffast-math -fopenmp-simd -fPIC -shared "$C/edges.c" -lm -o "$W/edges.so"
g++ -O3 -fPIC -shared "$C/coverage.cpp" -o "$W/coverage.so"
python "$C/spectral.py"
python "$C/extract.py" smoke
python "$C/extract.py"
python "$C/order.py"
python "$C/audit.py"
python "$C/fit.py" 0 smoke
bash "$C/run.sh"
python "$C/spatial.py" smoke
python "$C/spatial.py"
python "$C/compare.py"
python "$C/perturb.py"
python "$C/summary.py"
python "$C/verify.py"
python "$C/perturb_view.py"
Rscript R/supplementary/geometry500/visualization.R
python "$C/serve.py" &
sleep 5
python "$C/check_ui.py"
python "$C/report.py"
python "$C/check_report.py"
```
