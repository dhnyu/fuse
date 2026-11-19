"""Fractional-grid statistics on accepted model inputs, no spatial resampling.

Dissertation environmental encoder / config/raster_observation.yml. NumPy is
used for the existing Python Zarr transport's in-memory arrays; no source GIS IO.
"""
import numpy as np


def lc_neighbor_dissimilarity(f, w):
    f = np.asarray(f, dtype=np.float64)
    w = np.asarray(w, dtype=np.float64)
    assert f.ndim == 3 and f.shape[1:] == w.shape
    assert np.isfinite(w).all() and np.all((w >= 0) & (w <= 1))
    assert np.isfinite(f).all() and np.all((f >= 0) & (f <= 1 + 1e-6))
    assert np.all(f[:, w == 0] == 0)
    assert np.all(np.abs(f[:, w > 0].sum(axis=0) - 1) <= 1e-6)
    wh = np.minimum(w[:, :-1], w[:, 1:])
    wv = np.minimum(w[:-1, :], w[1:, :])
    dh = np.abs(f[:, :, :-1] - f[:, :, 1:]).sum(axis=0) * .5
    dv = np.abs(f[:, :-1, :] - f[:, 1:, :]).sum(axis=0) * .5
    numerator = float((wh * dh).sum() + (wv * dv).sum())
    denominator = float(wh.sum() + wv.sum())
    value = numerator / denominator if denominator > 0 else None
    if value is not None:
        assert -1e-12 <= value <= 1 + 1e-6
    return {'value': value, 'total_count': int(wh.size + wv.size),
            'valid_count': int(np.count_nonzero(wh) + np.count_nonzero(wv)),
            'null_reason': None if value is not None else 'no_valid_raster_support',
            'numerator': numerator, 'denominator': denominator}


def dem_scene_mean(h, w):
    h = np.asarray(h, dtype=np.float64)
    w = np.asarray(w, dtype=np.float64)
    assert h.shape == w.shape
    assert np.isfinite(w).all() and np.all((w >= 0) & (w <= 1))
    assert np.isfinite(h).all() and np.all(h[w == 0] == -32767)
    assert np.all(h[w > 0] != -32767)
    return float((h[w > 0] * w[w > 0]).sum() / w.sum()) if w.sum() > 0 else None
