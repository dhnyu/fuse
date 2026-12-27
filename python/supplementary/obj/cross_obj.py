import sys

import pandas as pd
import torch
from assess import Y, cp, epochs, ready
from run_obj import Encoder, challenge, cols, device, metrics

dev = device(int(sys.argv[1]))
with torch.no_grad():
    x = challenge("evaluation", dev)
    net = Encoder("A", 101).to(dev)
    for d in ready():
        if (d / "cross.csv").exists():
            continue
        rows = []
        for c, e in zip(cp, epochs(d)):
            net.load_state_dict(torch.load(d / f"{e}.pt", map_location=dev))
            y = torch.cat([net(z) for z in x.split(1000)])
            rows.extend(
                [
                    [d.name + "_" + c, k, *a]
                    for k, a in zip(["A0", "S1", "S2", "S3"], metrics(y))
                ]
            )
        pd.DataFrame(rows, columns=["model", "family", *cols]).to_csv(
            d / "cross.csv", index=False
        )
        print(d.name)
    pd.concat([pd.read_csv(d / "cross.csv") for d in ready()]).to_csv(
        Y / "cross.csv", index=False
    )
