"""Lossless NGII dictionary. Node identity is the sequence of (code,label) pairs."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc

base = Path(os.environ["PH"])
data = Path(os.environ["D"])
book = pd.read_csv(base / "official.csv", dtype=str, keep_default_na=False)
assert len(book) == 2329 and book.POI_CL_DC.is_unique
levels = range(1, 7)


def state(x):
    if x is None:
        return "NULL"
    x = x.strip()
    if not x:
        return "EMPTY"
    if x.upper() == "NA":
        return "SOURCE_NA"
    return "TERMINAL_DASH" if x == "-" else "VALUE"


def path(row):
    out = []
    ended = False
    for j in levels:
        label = row[f"label{j}"]
        if state(label) != "VALUE":
            ended = True
            continue
        if ended or not row[f"code{j}"]:
            raise ValueError("Invalid interior gap")
        out.append((row[f"code{j}"], label))
    return tuple(out)


paths = [path(r) for r in book.to_dict("records")]
depth = np.array(list(map(len, paths)), np.int8)
keys = pd.Index(book.POI_CL_DC)
fields = {}
for j in levels:
    fields[f"CLASS_L{j}_LABEL"] = book[f"label{j}"]
    fields[f"CLASS_L{j}_CODE"] = book[f"code{j}"]
    fields[f"CLASS_L{j}_STATE"] = book[f"label{j}"].map(state)


def validate(t):
    """Compare every field to the official lookup for each POI_CL_DC."""
    ix = pc.index_in(t["POI_CL_DC"], value_set=pa.array(keys))
    if ix.null_count:
        raise ValueError("Unmapped source code")
    for name, y in fields.items():
        expected = pa.array(y).take(ix)
        if name.endswith("_STATE"):
            expected = pc.if_else(pc.equal(expected, "EMPTY"), "NULL", expected)
        got = pc.fill_null(t[name], "")
        if not pc.all(pc.equal(expected, got)).as_py():
            i = pc.index(pc.equal(expected, got), False).as_py()
            raise ValueError((name, t["POI_CL_DC"][i], got[i], expected[i]))
    return ix.to_numpy().astype("int16")


def tokens(dictionary):
    """-1 is structural absence, -2 is an observed value outside train vocabulary."""
    maps = [{tuple(map(tuple, v)): i for i, v in enumerate(lev)} for lev in dictionary]
    return np.array(
        [[m.get(p[:j], -2) if len(p) >= j else -1 for j, m in enumerate(maps, 1)] for p in paths],
        dtype=np.int16,
    )
