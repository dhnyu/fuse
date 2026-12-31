"""Build directed Stage 2 candidate inputs without fitting or persisting dense features."""

import numpy as np
import shapely as sh
from graph import Scene, settings


def relation_input(scene, graph_id, variant="C"):
    edges = scene.graph(*settings[graph_id])
    receiver, neighbor = edges.nonzero()
    values = {
        "receiver": receiver,
        "neighbor": neighbor,
        "mask": edges.data,
        "receiver_type": scene.t[receiver],
        "neighbor_type": scene.t[neighbor],
    }
    assert variant in "ABCD" and len(variant) == 1
    if variant != "A":
        values["minimum_m"] = sh.distance(scene.g[receiver], scene.g[neighbor])
    if variant in ["C", "D"]:
        delta = scene.xy[neighbor] - scene.xy[receiver]
        length = np.linalg.norm(delta, axis=1)
        values["representative_m"] = length
        values["direction_valid"] = length > 0
        if variant == "C":
            values["delta_m"] = delta
            values["direction"] = np.divide(
                delta,
                length[:, None],
                out=np.zeros_like(delta),
                where=length[:, None] > 0,
            )
        else:
            arg = delta[:, :, None] * (
                2 * np.pi / np.array([10.0, 25.0, 50.0, 100.0, 250.0, 500.0])
            )
            values["periodic"] = np.stack((np.cos(arg), np.sin(arg)), axis=-1).reshape(
                len(length), 24
            )
    return values


if __name__ == "__main__":
    for num in [5, 1, 1127]:
        s = Scene(num)
        for j in range(9):
            for variant in "ABCD":
                z = relation_input(s, j, variant)
                assert all(
                    len(a) == len(z["mask"]) and np.isfinite(a).all()
                    for a in z.values()
                )
                assert (z["receiver"] != z["neighbor"]).all()
                if variant == "C":
                    assert np.all(z["direction"][~z["direction_valid"]] == 0)
                    assert np.all(z["minimum_m"] >= 0)
    print("PASS")
