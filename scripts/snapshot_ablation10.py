#!/usr/bin/env python
"""Freeze bound training code and final study tooling without rewriting inputs."""
import datetime,json,platform,shutil,subprocess,sys
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import torch,numpy,pandas,scipy
from ablation10_runtime import ROOT,config,check_sources,sha,save_json

binding=check_sources();cfg=config();out=Path(cfg['output_root'])
paths=set(binding['sources'])
for pattern in ('python/ablation10_*.py','scripts/*ablation10*','scripts/retrieval10/*',
                'tests/python/test_ablation*.py','tests/python/test_training_family_*.py'):
 paths.update(str(p.relative_to(ROOT)) for p in ROOT.glob(pattern) if p.is_file())
paths.update(('R/ablation10_targets.R','targets/ablation10.R','_targets_ablation10.R',
              'tools/targets-network/ablation10_phases.yml','tools/targets-network/render_targets_network.R',
              'scripts/serve_viewer_hub_fast.py','config/retrieval_lc_official_palette.json'))
now=datetime.datetime.now(ZoneInfo('Asia/Seoul'));dest=out/f'source_snapshot_{now:%Y%m%d_%H%M%S}'
dest.mkdir()
for rel in sorted(paths):
 if rel in binding['sources']:assert sha(ROOT/rel)==binding['sources'][rel]
 target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,target)
environment={
 'pip_packages.txt':[sys.executable,'-m','pip','list','--format=freeze'],
 'r_environment.txt':['Rscript','-e','print(sessionInfo()); for(p in c("targets","crew","yaml","jsonlite")) cat(p,as.character(packageVersion(p)),"\\n")'],
 'gpu_environment.txt':['nvidia-smi','--query-gpu=name,uuid,driver_version,memory.total','--format=csv'],
}
for name,command in environment.items():(dest/name).write_text(subprocess.check_output(command,text=True))
inputs=[out/'inputs.json',out/'scene_ids.csv']
inputs += [Path(cfg['prepared_cache'])/n for n in ('acceptance.json','production_cache_manifest.json','canonical_cache_plan.json')]
inputs += [Path(cfg['s10_root'])/n for n in ('model_manifest.json','original_inputs/manifest.json','geometry_features/manifest.json')]
inputs += [Path(cfg['parent_study'])/n for n in ('inputs.json','scene_ids.csv','analysis/manifest.json','final_verification.json')]
inputs += [Path(cfg['interrupted_study'])/n for n in ('inputs.json','interruption_audit_20261119_0316.json')]
descriptor=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted')
inputs += [descriptor/n for n in ('manifest.json','dictionary.json')]
inventory={str(p):dict(sha256=sha(p),bytes=p.stat().st_size) for p in inputs}
save_json(dest/'input_manifests.json',inventory,True)
manifest=dict(time=now.isoformat(),python=sys.version,executable=sys.executable,platform=platform.platform(),
 versions=dict(torch=torch.__version__,cuda=torch.version.cuda,numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__),
 git_base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
 git_branch=subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),
 input_binding_sha256=sha(out/'inputs.json'),files={rel:sha(dest/rel) for rel in sorted(paths)},
 environment_files={name:sha(dest/name) for name in environment},input_manifests_sha256=sha(dest/'input_manifests.json'),
 note='Includes uncommitted source; no commit or push performed. Model/data payloads and credentials excluded.')
save_json(dest/'manifest.json',manifest,True);print(dest)
