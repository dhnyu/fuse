"""Decoder-free scene-local export from the verified frozen E8-96 bank (EPSG:5186)."""
import json
from pathlib import Path
import numpy as np
import torch
from fuse_paths import path
from network import load_context_encoder,depths
from links import base,frame,offset
from isolated import Batch
from batches import relation
from inputs import array

def load_encoder(state="best", device="cpu", name=None, *, checkpoint=None):
    """The default reads the selected encoder export. A named experiment is an explicit comparison."""
    if checkpoint is None:
        if state not in ("init", "best", "final"):
            raise ValueError(state)
        if name is None:
            name = json.loads((base / "choice.json").read_text())["name"]
            checkpoint = path("FUSE_CHECKPOINT_ROOT", "stage2", name, state + "_encoder.pt")
        else:
            checkpoint = base / name / (state + "_encoder.pt")
    model = load_context_encoder(Path(checkpoint), device)
    if model.config["graph"] != 4 or not model.config["pre"]:
        raise ValueError("Stage 3 requires G4 and frozen E8-96 Trained")
    return model


def scene_rows(split, start, end):
    """Split-local half-open scene range, retaining empty scenes."""
    if split not in offset:
        raise ValueError(split)
    ptr = array(split, "ptr")
    if not 0 <= start < end < len(ptr):
        raise IndexError((split, start, end))
    return ptr[start:end+1]


@torch.inference_mode()
def entity_batch(split, start, end, device="cpu"):
    """Read h96 without computing context. IDs are zero-based, points in EPSG:5186."""
    ptr = scene_rows(split, start, end)
    lo, hi = int(ptr[0]), int(ptr[-1])
    h = torch.from_numpy(array(split, "h")[lo:hi]).to(device)
    ids = frame.scene_id.iloc[offset[split]+start:offset[split]+end].tolist()
    local = np.arange(lo, hi) - np.repeat(ptr[:-1], np.diff(ptr))
    return dict(geometry_embedding=h[:, :64], semantic_embedding=h[:, 64:],
                entity_embedding=h, scene_id=ids, ptr=torch.as_tensor(ptr-lo, device=device),
                local_entity_id=torch.as_tensor(local, device=device),
                entity_type=torch.from_numpy(array(split, "t")[lo:hi]).long().to(device),
                representative_point=torch.from_numpy(array(split, "xy")[lo:hi]).to(device))


@torch.inference_mode()
def encode_batch(encoder, split, start, end, mode="U"):
    """No graph crosses a scene boundary. ptr indexes the rows in this batch."""
    if mode not in ("U", "LOO"):
        raise ValueError(mode)
    if encoder.training:
        raise ValueError("Call eval() on the frozen encoder")
    device = next(encoder.parameters()).device
    result = entity_batch(split, start, end, device)
    h = result["entity_embedding"]
    if not len(h):
        c = h.new_empty((0, 32))
    elif mode == "U":
        a = int(scene_rows(split, start, end)[0])
        edge_ptr = array(split, "4ptr")
        edges = slice(edge_ptr[start], edge_ptr[end])
        i, j, bits, distance = [torch.from_numpy(array(split, "4"+k)[edges]).to(device)
                                for k in ("x", "y", "bit", "d")]
        i, j = i.long()-a, j.long()-a
        t = result["entity_type"]
        typ = torch.nn.functional.one_hot(t, 3).float()
        r = relation(i, j, bits, distance, result["representative_point"], typ)
        c = encoder(h, typ, torch.zeros_like(t, dtype=torch.bool), i, j, r)[0][-1]
    else:
        a = int(scene_rows(split, start, end)[0])
        depth = max(1, depths[encoder.arch])
        blocks = []
        for p in range(a, a + len(h), 128):
            anchors = np.arange(p, min(p+128, a+len(h)))
            blocks.append(Batch(split, anchors, depth, device=device).run(encoder, "LOO")[-1])
        c = torch.cat(blocks)
    result.update(context_embedding=c, contextualized_entity_embedding=torch.cat([h, c], 1))
    return result


def encode_scene(encoder, split, index, mode="U"):
    result = encode_batch(encoder, split, index, index+1, mode)
    result["scene_id"] = result["scene_id"][0]
    return result
