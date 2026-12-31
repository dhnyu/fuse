import json
import unittest

import numpy as np
import pandas as pd
from correct import legacy, splits
from data import raw
from fixed import POIInputs
from taxonomy import base, book, depth, fields, keys, levels, path, paths


class Tests(unittest.TestCase):
    def test_dictionary(self):
        fixed = POIInputs(6)
        out = fixed.source(keys.tolist())
        self.assertEqual(len(set(paths)), 2320)
        self.assertEqual(len(book), 2329)
        self.assertTrue((out["valid"].sum(1) == depth).all())
        for j in levels:
            valid = fields[f"CLASS_L{j}_LABEL"].map(lambda x: x not in ("", "-")).values
            np.testing.assert_array_equal(out["valid"][:, j - 1], valid)
            pairs = {}
            for i in np.flatnonzero(valid):
                p = paths[i][:j]
                v = out["official"][i, j - 1]
                self.assertEqual(p, pairs.setdefault(v, p))
            self.assertEqual(len(pairs), len({p[:j] for p in paths if len(p) >= j}))
        with self.assertRaises(ValueError):
            fixed.source(["UNKNOWN"])
        with self.assertRaises(ValueError):
            path(dict(book.iloc[46], label3="-"))

    def test_counterexamples(self):
        fixed = POIInputs(6)
        x = fixed.source(["203046020000", "203046020200"])
        self.assertNotEqual(*x["official"][:, 3])
        self.assertTrue(x["terminal"][0, 4])
        self.assertTrue(x["valid"][1, 4])
        self.assertFalse(x["valid"][0, 4])
        self.assertEqual(x["lookup"][0, 4], -1)
        blank = fixed.source(book[book.label5 == ""].POI_CL_DC)
        self.assertFalse(blank["terminal"][0, 4] or blank["valid"][0, 4])
        self.assertTrue(fixed.source([keys[28]])["valid"].all())

    def test_all(self):
        old, _, missing = legacy()
        f = POIInputs(6)
        vocab = json.loads((base / "training_vocab.json").read_text())
        for s, count in zip(splits, [1044741, 416037, 3824184]):
            rows = np.load(base / f"{s}_rows.npy")
            cached = np.load(base / f"{s}_tokens.npy", mmap_mode="r")
            original = raw(s, "P")["cat"].numpy()
            expected = np.full((len(keys), 6), -1, dtype=np.int16)
            for i in np.unique(rows):
                for j in range(depth[i]):
                    target = list(map(list, paths[i][: j + 1]))
                    expected[i, j] = vocab[j].index(target) if target in vocab[j] else -2
            np.testing.assert_array_equal(cached, expected[rows])
            np.testing.assert_array_equal(original, old[rows])
            self.assertEqual(int(((original != missing).sum(1) < depth[rows]).sum()), count)
            for j in range(0, len(rows), 100000):
                sl = slice(j, j + 100000)
                r = f.batch(s, sl)
                np.testing.assert_array_equal(r["valid"], cached[sl] != -1)
                np.testing.assert_array_equal(r["supervise"], cached[sl] >= 0)
                np.testing.assert_array_equal(r["lookup"][r["supervise"]], cached[sl][r["supervise"]])
                self.assertFalse((r["valid"] & r["terminal"]).any())
            if s == "training":
                self.assertFalse((cached == -2).any())
        a = pd.read_csv(base / "frequency.csv")
        d = pd.read_csv(base / "depth.csv")
        for s in splits:
            for unit in ["obs", "unique"]:
                x = d[(d.split == s) & (d.unit == unit)]
                np.testing.assert_array_equal(a.groupby("cap")[s + "_" + unit].sum(), x.total)
                np.testing.assert_array_equal(x[[f"d{i}" for i in levels]].sum(1), x.total)
                self.assertTrue((x.delta >= 0).all())


if __name__ == "__main__":
    unittest.main()
