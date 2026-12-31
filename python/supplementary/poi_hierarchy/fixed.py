"""Stage 1.1-A. Always join POI_CL_DC, never load the historical category tensor."""

import json

import numpy as np
from taxonomy import base, depth, fields, keys, levels, paths, tokens


class POIInputs:
    """Known indices start at 0. Unknowns map to K. Absent slots have no lookup."""

    def __init__(self, cap=5):
        if cap not in levels:
            raise ValueError(cap)
        dictionary = json.loads((base / "training_vocab.json").read_text())[:cap]
        self.unk = np.array([len(v) for v in dictionary], np.int16)
        self.ids = tokens(dictionary)
        self.official = tokens(
            [sorted({p[:j] for p in paths if len(p) >= j}) for j in range(1, cap + 1)]
        )
        self.terminal = np.stack(
            [fields[f"CLASS_L{j}_STATE"].values == "TERMINAL_DASH" for j in range(1, cap + 1)], 1
        )

    def encode(self, rows):
        if np.any(rows < 0) or np.any(rows >= len(keys)):
            raise ValueError("Unknown POI_CL_DC")
        t = self.ids[rows]
        valid = t != -1
        return {
            "lookup": np.where(t == -2, self.unk, t),
            "valid": valid,
            "supervise": t >= 0,
            "official": self.official[rows],
            "terminal": self.terminal[rows],
            "source_depth": depth[rows],
            "row": rows,
        }

    def source(self, codes):
        return self.encode(keys.get_indexer(codes))

    def batch(self, split, index):
        if split not in ("training", "validation", "evaluation"):
            raise ValueError(split)
        return self.encode(np.load(base / f"{split}_rows.npy", mmap_mode="r")[index])
