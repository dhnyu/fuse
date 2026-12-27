import bank as b
import spatial as sp
from bank import O, A, ft, np, sh, pickle, mp

labels = (
    [("A0", None)]
    + [(f"A{k}", d) for k in range(1, 6) for d in [None, 5, 10, 15, 20]]
    + [(f"S{k}", None) for k in range(1, 4)]
)


def case(i):
    src = b.around(b.xy[i])
    z = [b.orig[i]]
    sp.raw = [raw[i]]
    sp.xy = [b.xy[i]]
    for k, d in labels:
        for h in range(2):
            if k == "A0":
                v = a0[i][h]
                y = ft([sh.from_wkb(x) for x in v], b.xy[i])
                assert np.allclose(y, old[i, h + 1])
            else:
                g, m, u = b.sample(src, "validation", i, k, h, d)
                v = [sh.to_wkb(x) for x in g]
                y = ft(g)
                if k[0] == "S":
                    assert np.allclose(y, new[i, int(k[1]) - 1, h])
            z.append(y)
            sp.raw.append(v)
            sp.xy.append(b.xy[i] if k == "A0" else np.zeros(2))
    arr = [np.stack(x) for x in zip(*(sp.one(j) for j in range(len(z))))]
    q = np.arange(1, len(z), 2)
    return np.stack(z), sp.measure(
        arr[:7], np.r_[q * 0, q * 0, q], np.r_[q, q + 1, q + 1]
    ).reshape(3, -1, 7)


if __name__ == "__main__":
    b.extra()
    b.panel("validation")
    old = np.load(O / "validation.npy")
    new = np.load(A / "validation.npy")
    raw = pickle.load(open(O / "validation.wkb", "rb"))
    a0 = pickle.load(open(A / "validation.a0", "rb"))
    case(0)
    with mp.get_context("fork").Pool(36) as pool:
        z, m = zip(*pool.map(case, range(1000), 2))
    np.save(A / "study.npy", np.stack(z))
    np.save(A / "shape.npy", np.stack(m))
