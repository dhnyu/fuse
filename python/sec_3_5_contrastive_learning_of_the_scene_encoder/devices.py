import contextlib, fcntl
from pathlib import Path


@contextlib.contextmanager
def gpu_locks():
    with contextlib.ExitStack() as stack:
        for i in (0, 1):
            p = Path("/mnt/hdd002/dhnyu/fusedata/runtime/gpu_locks") / f"gpu{i}.lock"
            f = stack.enter_context(p.open("a+"))
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
