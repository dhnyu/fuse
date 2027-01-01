"""Resolve paths from the execution environment without opening a dataset."""
import os
from pathlib import Path

def path(variable,*parts,required=True):
    if not os.environ.get(variable):
        raise RuntimeError(f"Set {variable} using the experiment env.sh")
    p=Path(os.environ[variable]).joinpath(*parts)
    if not p.is_absolute():
        p=Path(os.environ["FUSE_ROOT"])/p
    if required and not p.exists():
        raise FileNotFoundError(f"{variable}: missing {p}")
    return p


def browser_target(component):
    """Store regression output in the current job, away from previous screenshots."""
    dest = path("FUSE_RESULT") / component
    dest.mkdir(exist_ok=True)
    port = int(os.environ["FUSE_PORT"])
    return f"http://127.0.0.1:{port}/", dest
