"""Stream preprocessed entities as flat batches, preserving row identity."""

from data import frame, kinds, move, raw, take
from encoder import load_entity_encoder


def replay(checkpoint, split, device="cpu", size=8192):
    net = load_entity_encoder(checkpoint, device)
    scenes = frame(split).scene_id.to_numpy()
    for k in kinds:
        a = raw(split, k)
        for start in range(0, len(a["xy"]), size):
            r = take(a, slice(start, start + size))
            yield {
                "scene_id": scenes[r["scene"].numpy()],
                "entity_id": r["local"],
                "kind": k,
                "xy": r["xy"],
                "h": net.encode_type(k, move(r, device))["fused"].cpu(),
            }
