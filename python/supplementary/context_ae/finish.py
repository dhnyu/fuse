"""Resume missing panel results with bounded CPU parallelism."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root = Path(os.environ["CX"])
folder = Path(__file__).parent


def process(t):
    d, k = t
    prefix = "probe" + k if k else "search"
    path = d / "inference" / (prefix + ".csv")
    if path.exists():
        return
    for j in range(4):
        if k:
            cmd = [
                sys.executable,
                "-X",
                "faulthandler",
                str(folder / "readouts.py"),
                d.name,
                k,
            ]
        else:
            cmd = [
                sys.executable,
                "-X",
                "faulthandler",
                "-c",
                f"import search_context;search_context.run({d.name!r})",
            ]
        with open(d / (prefix + ".retry.log"), "a") as log:
            p = subprocess.run(cmd, check=False, stdout=log, stderr=subprocess.STDOUT)
        print(d.name, k, p.returncode, flush=True)
        if p.returncode == 0 and path.exists():
            return
    raise RuntimeError(t)


if __name__ == "__main__":
    tasks = []
    for k in ["", "B", "R", "P"]:
        for d in sorted(root.glob("C*all")):
            if k == "P" and "gpu" in sys.argv:
                continue
            tasks.append((d, k))
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(process, tasks))
