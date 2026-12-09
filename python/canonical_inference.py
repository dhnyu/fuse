import hashlib, json, os, sys
from pathlib import Path
from canonical_identity import sha, publish

def regression(request):
    import numpy as np
    import pandas as pd
    import torch
    import yaml
    from ablation10_models import encoder, encoder_input
    from ablation10_runtime import parameters
    from ablation10_pipeline import gpu_locks
    from model_data import build_vocabulary, validate_vocabulary_contract
    from retrieval_geometry import GeometryReader
    from ablation10_models import original_batch
    from training_support import to_device
    adopted = json.loads(Path(request['adopted']).read_text())
    r = adopted['result']; name = adopted['binding']['model']
    c = yaml.safe_load(Path('config/ablation10.yml').read_text())
    routed, roots, _ = parameters(name)
    # Identity remains grounded in historical effective configuration.
    if routed['scientific'] != r['routed']['scientific']:
        raise ValueError('Runtime/effective scientific mismatch')
    torch.set_num_threads(1)
    os.environ['CUBLAS_WORKSPACE_CONFIG'] = ':4096:8'
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    s10 = Path(c['s10_root']); original = json.loads((s10/'original_inputs/manifest.json').read_text())
    vocab = build_vocabulary(roots['categories']); device = torch.device('cuda:0')
    gm = None
    if name in ('FM','VM-all','VM-all-context','VM-geographic','VM-geographic-context','vm_all_semantic_context','fm_semantic_context'):
        gm = GeometryReader(s10/'geometry_features/manifest.json', original, routed['model']['model']['geometry'], dict(device='cuda:0', inference_seed=20260916, batch_size=1))
    ids = pd.read_csv(r['scene_ids']).scene_id.tolist()
    indices = np.linspace(0, len(ids)-1, 6, dtype=int)
    saved = np.load(r['embeddings'], allow_pickle=False)
    hashes = {x['path']:x['sha256'] for x in original['files']}
    records = []
    with gpu_locks(), torch.inference_mode():
        model = encoder(routed['model'], validate_vocabulary_contract(vocab), name).to(device)
        model.load_state_dict(torch.load(r['checkpoint'], map_location='cpu', weights_only=False)['online_model'], strict=True)
        model.eval()
        for i in indices:
            path = s10/'original_inputs'/f'{ids[i]}.pt'
            if sha(path) != hashes[path.name]:
                raise ValueError('Original input checksum mismatch')
            sample = torch.load(path, map_location='cpu', weights_only=False)
            batch, _ = original_batch(sample, name, vocab)
            geometry = None if gm is None else tuple(t.to(device) for t in gm.get(sample))
            z = model(to_device(encoder_input(batch,name),device),geometry)['scene_embedding']
            z = torch.nn.functional.normalize(z,dim=1).cpu().numpy()[0]
            delta = float(np.max(np.abs(z-saved[i])))
            # Match the existing ablation10 inference compatibility tolerance.
            if not np.allclose(z,saved[i],atol=1e-6,rtol=1e-5):
                raise ValueError(f'Inference mismatch {name} {ids[i]} {delta}')
            records.append(dict(scene_id=ids[i], max_absolute_difference=delta, input_sha256=hashes[path.name]))
    return publish(request['output_root'], 'regression', dict(parent=sha(request['adopted']), source=sha(__file__), dependencies=request.get('implementation'), indices=indices.tolist()), dict(model=name, scenes=records, atol=1e-6, rtol=1e-5, scope='six index-spaced actual scenes; geographic strata not established'))
