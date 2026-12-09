import hashlib, json, os, sys
from pathlib import Path
def sha(p):
    with open(p, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def identity(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def publish(root, stage, binding, value):
    import importlib.metadata
    binding = dict(binding, environment={'python':sys.version,'executable':sys.executable,'packages':{k:importlib.metadata.version(k) for k in ('numpy','torch','pandas','pyyaml')}}, implementation=sha(__file__))
    dest = Path(root) / stage / identity(binding) / 'receipt.json'
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(schema_version=1, binding=binding, result=value, status='complete')
    if dest.exists():
        if json.loads(dest.read_text()) != payload:
            raise RuntimeError('Immutable output collision: ' + str(dest))
    else:
        temp = dest.with_name(f'.{os.getpid()}.tmp')
        temp.write_text(json.dumps(payload, indent=2, allow_nan=False))
        os.link(temp, dest)  # exclusive, atomic publish; never overwrite
        temp.unlink()
    return str(dest)

def effective(study, name):
    value = json.loads((study/name/'effective_configuration.json').read_text())
    while 'parent_configuration' in value:
        value = value['parent_configuration']
    return value['routed']

def adopt(request):
    c, name = request['config'], request['model']
    study = Path(c['study_root'])
    routed = effective(study, name)
    if routed['scientific'] != c['scientific']:
        raise ValueError('Legacy scientific configuration mismatch; fresh training required')
    t=routed['training']
    expected={'global_batch_size':32,'world_size':2,'per_rank_batch_size':16,'maximum_epochs':200}
    if any(t['training'][k]!=v for k,v in expected.items()):
        raise ValueError('Legacy training configuration mismatch')
    if t['queue']['capacity']!=8192 or t['optimizer']['weight_decay']!=1e-4 or t['optimizer']['gradient_clip']['maximum_norm']!=1 or t['validation']['interval_epochs']!=5 or t['validation']['patience_events']!=4:
        raise ValueError('Legacy training configuration mismatch')
    selected = json.loads((study/name/'selected.json').read_text())
    embeddings = json.loads((study/name/'embeddings.json').read_text())
    files = [study/name/'effective_configuration.json', study/name/'selected.json', study/name/'embeddings.json', Path(selected['checkpoint']), study/name/'embeddings.npy', study/'scene_ids.csv']
    hashes = {str(p): sha(p) for p in files}
    if hashes[selected['checkpoint']] != selected['sha256']:
        raise ValueError('Checkpoint checksum mismatch')
    if hashes[str(study/name/'embeddings.npy')] != embeddings['sha256']:
        raise ValueError('Embedding checksum mismatch')
    if hashes[str(study/'scene_ids.csv')] != embeddings['scene_ids_sha256']:
        raise ValueError('Scene split checksum mismatch')
    binding = dict(model=name, scientific=c['scientific'], files=hashes, schema=1)
    return publish(c['output_root'], 'adopt', binding, dict(legacy=True, evidence='historical receipts and exact payload hashes; not a fresh training run', routed=routed, checkpoint=selected['checkpoint'], embeddings=str(study/name/'embeddings.npy'), scene_ids=str(study/'scene_ids.csv')))


def local_sources(names):
    """Conservative local import closure; excludes unrelated evaluation modules."""
    import ast
    root=Path(__file__).resolve().parent
    pending=list(names);seen=set()
    while pending:
        name=pending.pop()
        path=root/(name+'.py')
        if name in seen or not path.is_file():continue
        seen.add(name)
        tree=ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):pending.extend(a.name.split('.')[0] for a in node.names)
            elif isinstance(node,ast.ImportFrom) and node.module:pending.append(node.module.split('.')[0])
    return [str((root/(name+'.py')).relative_to(root.parent)) for name in sorted(seen)]
