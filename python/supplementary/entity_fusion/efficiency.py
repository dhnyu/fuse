"""Paired device measurements. No decoder or data transfer in the timed section."""

import time

import pandas as pd
import torch
from data import device, move
from dimensions import fixed_data, out, restore
from independent import restore as independent
from stages import data, fresh, prior, root, states


@torch.inference_mode()
def benchmark(dev):
    rows = []
    for v in prior + fresh:
        e, d = (restore if v in prior else independent)(v, states(v)["best"], dev)
        log = pd.read_csv((out if v in prior else root) / v / "history.csv")
        cost = {"training": log.seconds.sum(), "train_GB": log.GB.max()}
        if v.startswith("E8-48"):
            log64 = pd.read_csv(root / v.replace("48", "64") / "history.csv")
            cost["training_with_source"] = cost["training"] + log64.seconds.sum()
        for k in "BRP":
            b = move(fixed_data(k, "evaluation", slice(8192), e.cfg, data("evaluation", k)), dev)
            for key, net in [("encoder", e), ("decoder", d)]:
                mac = []
                hooks = []
                for name, mod in net.named_children():
                    cost[key + "_" + name] = sum(t.numel() for t in mod.parameters())
                for mod in net.modules():
                    if isinstance(mod, torch.nn.Linear):
                        hooks.append(
                            mod.register_forward_hook(
                                lambda layer, _, y, mac=mac: mac.append(layer.weight.numel())
                            )
                        )
                if net is e:
                    h = e(k, b)
                else:
                    d(h, k)
                for hook in hooks:
                    hook.remove()
                cost[key] = sum(t.numel() for t in net.parameters()) - (
                    48 if net is e and v in fresh else 0
                )
                cost[key + "_mac"] = sum(mac)
            del h
            cases = (
                [("fused", False, False)]
                if v in prior
                else [("GS", False, False), ("normalized", True, False)]
            )
            if v.startswith("E8-96"):
                cases.extend([("GST", False, True), ("normalizedT", True, True)])
            for stage, norm, t in cases:
                args = (k, b) if v in prior else (k, b, norm, t)
                for _ in range(10):
                    e(*args)
                torch.cuda.synchronize()
                torch.cuda.reset_peak_memory_stats()
                base = torch.cuda.memory_allocated()
                start = time.perf_counter()
                for _ in range(100):
                    e(*args)
                torch.cuda.synchronize()
                sec = time.perf_counter() - start
                rows.append(
                    dict(
                        model=v,
                        stage=stage,
                        kind=k,
                        bytes=4 * (e.cfg["entity"] + 16 * t),
                        fixed_type=48 * t,
                        per_sec=819200 / sec,
                        MB=(torch.cuda.max_memory_allocated() - base) / 1e6,
                        **cost,
                    )
                )
    return rows


if __name__ == "__main__":
    lock, dev = device(0)
    pd.DataFrame(benchmark(dev)).to_csv(root / "cost.csv", index=False)
