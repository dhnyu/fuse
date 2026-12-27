"""FM500 measurements on saved original LC and DEM observations."""

import numpy as np
from reduced import R


def collect():
    global lc, dem, h, levels, grad, slopes
    data = []
    for i in range(9000):
        with np.load(R / "surface" / f"{i}.npz") as f:
            data.append([f[k] for k in ["label", "dem", "levels"]])
    lc, dem, levels = map(np.stack, zip(*data))
    h = dem.reshape(len(dem), -1).astype("d")
    levels = np.sqrt(levels / levels[:, :, 0].sum(1)[:, None, None])
    y, x = np.gradient(dem, 500 / 17, axis=(1, 2))
    grad = np.stack([x, -y], 1).reshape(len(h), -1)
    slopes = np.sort(np.hypot(x, y).reshape(len(h), -1))


def corr(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    x = np.where(m, x, np.nan)
    y = np.where(m, y, np.nan)
    x = x - np.nanmean(x, 1, keepdims=True)
    y = y - np.nanmean(y, 1, keepdims=True)
    den = np.sqrt(np.nansum(x * x, 1) * np.nansum(y * y, 1))
    return np.divide(
        np.nansum(x * y, 1), den, out=np.full(len(x), np.nan), where=den > 1.0e-6
    )


names = (
    ["composition", "LC100", "LC50", "agreement", "macroIoU"]
    + [f"IoU{i}" for i in range(1, 23)]
    + ["elevation", "spread", "centeredRMSE", "correlation", "slopeW1", "east", "north"]
)


def measure(i, j):
    result = []
    for p in [slice(1), slice(1, 26), slice(26, None)]:
        result.append((levels[i, :, p] * levels[j, :, p]).sum((1, 2)))
    a, b = lc[i].reshape(len(i), -1), lc[j].reshape(len(i), -1)
    valid = (a > 0) & (b > 0)
    same = (a == b) & valid

    def counts(x):
        return np.bincount(
            (x + np.arange(len(i))[:, None] * 23).ravel(), minlength=len(i) * 23
        ).reshape(len(i), 23)[:, 1:]

    inter = counts(a * same)
    union = counts(a * valid) + counts(b * valid) - inter
    ratio = np.divide(inter, union, out=np.full(inter.shape, np.nan), where=union > 0)
    result.extend([same.sum(1) / valid.sum(1), np.nanmean(ratio, 1), *ratio.T])
    x, y = h[i], h[j]
    result.extend(
        [
            abs(np.nanmean(x, 1) - np.nanmean(y, 1)),
            abs(np.nanstd(x, 1) - np.nanstd(y, 1)),
            np.nanstd(x - y, 1),
            corr(x, y),
            np.nanmean(abs(slopes[i] - slopes[j]), 1),
        ]
    )
    for a in [slice(289), slice(289, None)]:
        result.append(corr(grad[i, a], grad[j, a]))
    return np.stack(result, 1)
