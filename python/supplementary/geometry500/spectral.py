import ctypes as ct
import os
from pathlib import Path

import numpy as np
import shapely as sh

rho = np.geomspace(0.5, 50, 8)
theta = np.arange(16) * np.pi / 16
w = np.stack([np.outer(rho, v).ravel() for v in (np.cos(theta), np.sin(theta))])
kernel = ct.CDLL(str(Path(os.environ["W"]) / "edges.so")).sum_edges
kernel.argtypes = [ct.c_int, ct.c_int] + [
    np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
] * 3
kernel.restype = None


def coeff(g, j, center):
    # DC first. Polygons include exterior CCW and interior CW.
    if not len(g):
        return np.zeros(129, complex)
    if j == 0:
        g = sh.orient_polygons(g)
        dc = sh.area(g).sum() / 500**2
        lines = sh.get_rings(sh.get_parts(g))
    elif j == 1:
        dc = sh.length(g).sum() / 500
        lines = sh.get_parts(g)
    else:
        dc = len(g)
        lines = g
    xy, ids = sh.get_coordinates(lines, return_index=True)
    xy = (xy - center) / 500
    if j == 2:
        assert len(xy) == dc
        edges = np.c_[xy, xy]
    else:
        edges = np.c_[xy[:-1], xy[1:]][ids[:-1] == ids[1:]]
    out = np.zeros((2, 128))
    kernel(j, len(edges), np.ascontiguousarray(edges), w, out)
    return np.r_[dc, out[0] + 1j * out[1]]


def ft(groups, center=(0, 0)):
    return np.stack([coeff(g, j, center) for j, g in enumerate(groups)])


def features(z):
    dc = z[..., :1].real
    r = z[..., 1:] / (dc + 1e-12)
    return np.concatenate([np.log1p(dc), r.real, r.imag], -1).reshape(
        *z.shape[:-2], 771
    )


def synthetic():
    b = sh.Polygon(
        [(-60, 0), (20, 10), (30, 80), (-60, 100)], [[(-20, 20), (-10, 30), (0, 20)]]
    )
    return [
        np.array([b, sh.box(90, -120, 130, -10)]),
        np.array([sh.LineString([(-100, 0), (130, 50)])]),
        sh.points([[15, 7], [-80, 1]]),
    ]


if __name__ == "__main__":
    import json

    from scipy.integrate import quad_vec
    from shapely.affinity import rotate, scale

    a = synthetic()
    b, r, p = a
    z = ft(a)
    v = np.array([8.0, -10.0])
    shifted = [sh.transform(g, lambda x: x + v) for g in a]
    err = {}

    def check(k, x, y):
        err[k] = float(np.max(abs(x - y)))
        assert err[k] < 1e-10, (k, err[k])

    check(
        "dc", z[:, 0], np.array([sh.area(b).sum() / 250000, np.hypot(230, 50) / 500, 2])
    )
    check("linear", z[0], sum(coeff([i], 0, 0) for i in b))
    check("order", z, ft([g[::-1] for g in a]))
    check("joint_shift", z, ft(shifted, v))
    check("shift", ft(shifted)[:, 1:], z[:, 1:] * np.exp(-2j * np.pi * (v @ w) / 500))
    check(
        "split",
        z[1],
        coeff(
            [
                sh.LineString([(-100, 0), (15, 25)]),
                sh.LineString([(15, 25), (130, 50)]),
            ],
            1,
            0,
        ),
    )
    check("multi", z[0], coeff([sh.MultiPolygon(b)], 0, 0))
    check(
        "hole",
        coeff([b[0]], 0, 0),
        coeff([sh.Polygon(b[0].exterior)], 0, 0)
        - coeff([sh.Polygon(b[0].interiors[0])], 0, 0),
    )
    check(
        "rectangle",
        coeff([b[1]], 0, 0)[1:],
        0.08
        * 0.22
        * np.sinc(w[0] * 0.08)
        * np.sinc(w[1] * 0.22)
        * np.exp(-2j * np.pi * np.array([0.22, -0.13]) @ w),
    )
    check(
        "quadrature",
        z[1, 1:],
        quad_vec(
            lambda t: np.hypot(0.46, 0.1)
            * np.exp(-2j * np.pi * (np.array([-0.2 + 0.46 * t, 0.1 * t]) @ w)),
            0,
            1,
        )[0],
    )
    check("empty", features(ft([[], [], []])), 0.0)
    for j in (0, 1):
        for k, g in [
            ("shift", shifted[j]),
            ("rotate", [rotate(q, 40) for q in a[j]]),
            ("scale", [scale(q, 0.7, 0.7) for q in a[j]]),
        ]:
            d = np.linalg.norm(coeff(g, j, 0) - z[j])
            assert d > 1e-4
            err[f"{j}_{k}_sensitivity"] = float(d)
    print(err)
    Path(os.environ["F"], "math.json").write_text(json.dumps(err, indent=2))
