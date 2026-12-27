import bank as b
from bank import A, O, T, np, pd, mp


def case(i):
    src = b.around(b.xy[i])
    base = b.draw(src, None, "base")[2]
    signatures = []
    for k in ("S1", "S2", "S3"):
        views = [b.sample(src, "training", i, k, h)[2] for h in range(8)]
        signatures.append(
            np.array([[b.overlap(x, y) for y in views] for x in [base] + views])
        )
    return signatures


if __name__ == "__main__":
    b.extra()
    b.panel("training")
    with mp.get_context("fork").Pool(26) as pool:
        shares = np.stack(pool.map(case, range(2421), 4))
    v = pd.read_parquet(A / "training.parquet")
    stats = []
    for s in [152973715, 101, 202]:
        i, left, h = np.load(O / f"order{s}.npy").reshape(-1, 3).T
        for j, k in enumerate(["S1", "S2", "S3"]):
            m = v[v.strategy == k]
            angle = m.angle.to_numpy().reshape(-1, 8)
            scale = m.scale.to_numpy().reshape(-1, 8)
            for pair in ["OA", "AB"]:
                a = left if pair == "AB" else np.zeros_like(left)
                u = abs(angle[i, h - 1] - (angle[i, left - 1] if pair == "AB" else 0))
                r = scale[i, h - 1] / (scale[i, left - 1] if pair == "AB" else 1)
                t = shares[i, j, a, h - 1]
                stats.append(
                    dict(
                        seed=s,
                        aug=k,
                        pair=pair,
                        angle=u.mean(),
                        max_angle=u.max(),
                        over20=(u > 20).mean(),
                        scale=np.maximum(r, 1 / r).mean(),
                        max_scale=np.maximum(r, 1 / r).max(),
                        over120=(np.maximum(r, 1 / r) > 1.20).mean(),
                        jaccard=t.mean(),
                        median=np.median(t),
                    )
                )
    pd.DataFrame(stats).to_csv(T / "relative.csv", index=False)
