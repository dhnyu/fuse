import sys

import torch
from predict import evaluate, init_freq, score

if __name__ == "__main__":
    name = sys.argv[1]
    init_freq()
    for s in (
        ["west"] if name.endswith("block") else ["training", "validation", "evaluation"]
    ):
        evaluate([name], torch.device("cpu"), s)
        if s != "training":
            score(name, s)
