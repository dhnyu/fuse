"""Select only from validation histories. Each subprocess acquires its own GPU lock."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
from batches import config, key
from links import base
# Keep the Stage 2.1-B selection set fixed when new depths are added.
depths = ("C0", "C1a", "C1b", "C2", "C3", "C3-3L", "C4", "C5", "C5-3L")


def ready(name):
    return (base / name / "done").is_file()


def choose(names):
    while not all(map(ready, names)):
        time.sleep(3)
    return min(
        names, key=lambda v: pd.read_csv(base / v / "history.csv").val_loss.min()
    )


def available(gpu):
    return (
        subprocess.run(
            ["tmux", "has-session", "-t", f"=context{gpu}"],
            capture_output=True,
            check=False,
        ).returncode
        != 0
    )


def run(names):
    jobs = {}
    todo = [v for v in names if not ready(v)]
    while jobs or todo:
        for gpu, p in list(jobs.items()):
            if p.poll() is not None:
                assert p.returncode == 0, (gpu, p.returncode)
                del jobs[gpu]
        for gpu in [0, 1]:
            if todo and gpu not in jobs and available(gpu):
                name = todo.pop(0)
                print("start", name, gpu)
                jobs[gpu] = subprocess.Popen(
                    [
                        sys.executable,
                        str(Path(__file__).with_name("train.py")),
                        str(gpu),
                        name,
                    ]
                )
        time.sleep(1)


if __name__ == "__main__":
    arch = config(choose([key(a) for a in depths if not a.startswith(("C0", "C1"))]))[
        "arch"
    ]
    att = config(choose([key(a) for a in depths if a.startswith(("C4", "C5"))]))["arch"]
    print("arch", arch, "attention", att)
    names = [key(arch, g) for g in (0, 4, 8)]
    run(names)
    graph = config(choose(names + [key(arch)]))["graph"]
    (base / "choice.json").write_text(
        json.dumps({"arch": arch, "attention": att, "graph": graph})
    )
    names = [key(arch, graph, l) for l in range(3)] + [
        key(arch, graph, pre=0),
        key(arch, graph, region="block"),
        key("C0", graph, region="block"),
    ]
    for s in (101, 202):
        names += list(
            dict.fromkeys([key(att, rs=s), key(arch, rs=s), key(arch, graph, rs=s)])
        )
    run(names)
    (base / "complete").touch()
