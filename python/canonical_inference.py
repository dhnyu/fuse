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


def infer(request):
    """Fresh selected checkpoint → original validation-scene pre-head embeddings."""
    import numpy as np,pandas as pd,torch
    import ablation10_runtime as rt
    from ablation10_models import encoder,encoder_input
    from canonical_training import load_training_values
    from training_support import to_device
    from ablation10_pipeline import gpu_locks
    selected=json.loads(Path(request['selected']).read_text())
    if selected['status']!='complete' or selected.get('legacy') is not False:raise ValueError('Fresh complete checkpoint required')
    if sha(selected['checkpoint'])!=selected['sha256']:raise ValueError('Checkpoint checksum mismatch')
    cfg=selected['binding']['training'];v=load_training_values(cfg,selected['binding'].get('prepared_dataset'))
    inference=request.get('inference',dict(split='validation',scenes=cfg['validation_scenes']))
    if inference['split'] not in ('validation','evaluation'):raise ValueError('Unsupported inference split')
    binding=dict(checkpoint=selected['sha256'],config=cfg,inference=inference,sources=request.get('implementation'))
    from canonical_identity import identity
    fresh=selected['binding'].get('prepared_dataset')
    if fresh:binding['prepared_dataset_sha256']=sha(fresh)
    if inference['split']=='evaluation' and not fresh:
        import yaml
        legacy=yaml.safe_load(Path('config/ablation10.yml').read_text())
        binding['original_manifest_sha256']=sha(Path(legacy['s10_root'])/'original_inputs/manifest.json')
    root=Path(request['output_root'])/'fresh_inference'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    rows=[];vectors=[]
    with gpu_locks(),torch.inference_mode():
        device=rt.configure_process(v['config'],0)
        model=encoder(v['model_config'],v['vocabulary_sizes'],cfg['model']).to(device)
        model.load_state_dict(torch.load(selected['checkpoint'],map_location='cpu',weights_only=False)['online_model'],strict=True);model.eval()
        if inference['split']=='evaluation' and fresh:
            from ablation10_models import original_batch
            ids=v['data'].result['evaluation_ids'][:inference['scenes']]
            if v['data'].result.get('dataset_release'):centers={r['scene_id']:r['center'] for r in v['data'].result['centers']}
            else:
                obs=json.loads(Path(v['data'].result['observations']).read_text())
                centers={r['scene_id']:r['center'] for r in obs['result']['records']}
        elif inference['split']=='evaluation':
            import yaml,pandas as pd
            from ablation10_models import original_batch
            from retrieval_geometry import GeometryReader
            legacy=yaml.safe_load(Path('config/ablation10.yml').read_text());s10=Path(legacy['s10_root'])
            original=json.loads((s10/'original_inputs/manifest.json').read_text())
            ids=pd.read_csv(Path(legacy['output_root'])/'scene_ids.csv').scene_id.tolist()[:inference['scenes']]
            hashes={r['path']:r['sha256'] for r in original['files']}
            gm=None
            if v['geometry_cache'] is not None:
                gm=GeometryReader(s10/'geometry_features/manifest.json',original,v['model_config']['model']['geometry'],dict(device='cuda:0',inference_seed=20260916,batch_size=1))
            binding['original_manifest_sha256']=sha(s10/'original_inputs/manifest.json')
        else:ids=v['data'].validation_scenes[:inference['scenes']]
        for sid in ids:
            if inference['split']=='evaluation' and fresh:
                sample=v['data'].sample('evaluation_original',sid,None)
                sample['scene_center_5186']=torch.tensor(centers[sid],dtype=torch.float64)
                batch,_=original_batch(sample,cfg['model'],v['vocabulary'])
                batch['scene_center_5186']=torch.tensor([centers[sid]],dtype=torch.float64)
                g=None if v['geometry_cache'] is None else v['geometry_cache']._get('evaluation_original',sid,sample['view_id'])
            elif inference['split']=='evaluation':
                path=s10/'original_inputs'/f'{sid}.pt'
                if sha(path)!=hashes[path.name]:raise ValueError('Original evaluation input checksum mismatch')
                sample=torch.load(path,map_location='cpu',weights_only=False)
                batch,_=original_batch(sample,cfg['model'],v['vocabulary']);g=None if gm is None else gm.get(sample)
            else:batch,g=rt.assemble(v,[('validation_gallery',sid,None)])
            geom=None if g is None else tuple(x.to(device) for x in g)
            z=model(to_device(encoder_input(batch,cfg['model']),device),geom)['scene_embedding']
            z=torch.nn.functional.normalize(z,dim=1).cpu().numpy()[0]
            if not np.isfinite(z).all():raise ValueError('Nonfinite embedding')
            xy=centers[sid] if fresh and inference['split']=='evaluation' else batch['scene_center_5186'][0].tolist();rows.append(dict(scene_id=sid,center_x=xy[0],center_y=xy[1]));vectors.append(z)
    x=np.stack(vectors)
    order=np.argsort([r['scene_id'] for r in rows]);x=x[order];rows=[rows[i] for i in order]
    stage=root/'embeddings.stage.npy';np.save(stage,x)
    final=root/'embeddings.npy'
    if final.exists() and not np.array_equal(np.load(final),x):raise ValueError('Fresh inference output collision')
    stage.replace(final)
    ids=root/'scene_ids.csv';pd.DataFrame(rows).to_csv(ids,index=False)
    return publish(request['output_root'],'fresh_embeddings',binding,dict(legacy=False,embeddings=str(final),scene_ids=str(ids),sha256=sha(final),shape=list(x.shape),scope='unaugmented '+inference['split']+' originals with accepted thesis preprocessing',model=cfg['model']))
