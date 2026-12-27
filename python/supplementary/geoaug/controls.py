import perturb as p
import bank as b
from bank import A, O, np, pickle, mp, features, ft


def augment(i):
    r = p.example(i)
    if i >= 0:
        src = b.around(p.coords[i])
        for k in range(1, 6):
            ds = (
                [5, 10, 15, 20, 30]
                + ([45, 90] if k in (3, 4) else [])
                + ([180] if k == 4 else [])
            )
            for d in ds:
                v, _, _ = b.sample(src, "evaluation", i, f"A{k}", 0, d)
                r[f"A{k}_{d}"] = features(ft(v))
    return r


if __name__ == "__main__":
    b.extra()
    p.raw = pickle.load(open(O / "evaluation.wkb", "rb"))
    p.truth = np.load(O / "evaluation.npy")[:, 0]
    ix = np.r_[
        -1,
        np.random.default_rng(204).choice(
            np.flatnonzero((np.load(O / "counts.npy")[:, :3] > 0).all(1)),
            256,
            replace=False,
        ),
    ]
    with mp.get_context("fork").Pool(18) as pool:
        reps = pool.map(augment, ix)
    pickle.dump(dict(zip(ix, reps)), open(A / "controls.pkl", "wb"))
