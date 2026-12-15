"""Wait for selected checkpoint. Abort on dead trainer or stale progress."""

from supplementary.fm_sum import *
import subprocess, time, sys

r = ROOT / "model_runs/FM-Sum"
last = 0
while not (r / "selected.json").exists():
    if subprocess.run(["tmux", "has-session", "-t", "fm-sum-1215"], capture_output=True).returncode:
        raise RuntimeError("training session stopped")
    if (r / "training.jsonl").exists():
        trace = (r / "training.jsonl").read_text().splitlines()
        if time.time() - (r / "training.jsonl").stat().st_mtime > 600:
            raise RuntimeError("stalled training")
        if (r / "validation_history.json").exists():
            v = read(r / "validation_history.json")[-1]
            if last != v["completed_epoch"]:
                last = v["completed_epoch"]
                print(
                    last,
                    round(v["validation_retrieval_loss"], 6),
                    round(v["mean_source_separation_margin"], 5),
                    flush=True,
                )
    time.sleep(10)
while subprocess.run(["tmux", "has-session", "-t", "fm-sum-1215"], capture_output=True).returncode == 0:
    time.sleep(2)
print(read(r / "selected.json"), flush=True)
subprocess.run(["bash", "scripts/fm_sum_evaluate.sh"], check=True)
