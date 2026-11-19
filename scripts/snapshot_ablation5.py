#!/usr/bin/env python
"""Freeze the uncommitted study implementation without editing source or old data."""
import datetime,hashlib,json,platform,shutil,subprocess,sys
from pathlib import Path
import yaml,torch,numpy,pandas,scipy
root=Path(__file__).resolve().parents[1]
c=yaml.safe_load((root/'config/ablation5.yml').read_text());out=Path(c['output_root'])
binding=json.loads((out/'inputs.json').read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
paths=set(binding['sources'])
paths.update(['python/ablation5_pipeline.py','python/ablation5_analysis.py','python/ablation5_figures.py',
 'scripts/ablation5.py','scripts/ablation5_worker.py','scripts/run_ablation5.R','scripts/verify_ablation5.py',
 'scripts/snapshot_ablation5.py','targets/ablation5.R','R/ablation5_targets.R','_targets_ablation5.R',
 'tests/python/test_ablation5.py','tests/python/test_training_family_encoder.py','tests/python/test_training_family_projection.py',
 'tools/targets-network/ablation5_phases.yml','config/retrieval_lc_official_palette.json'])
now=datetime.datetime.now().astimezone();dest=out/f"source_snapshot_{now.strftime('%Y%m%d_%H%M%S')}";dest.mkdir()
for rel in sorted(paths):
 if rel in binding['sources']:assert sha(root/rel)==binding['sources'][rel]
 target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/rel,target)
manifest=dict(time=now.isoformat(),python=sys.version,executable=sys.executable,platform=platform.platform(),
 versions=dict(torch=torch.__version__,cuda=torch.version.cuda,numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__),
 git_base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),
 git_branch=subprocess.check_output(['git','branch','--show-current'],cwd=root,text=True).strip(),
 files={rel:sha(dest/rel) for rel in sorted(paths)})
(dest/'pip_packages.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','list','--format=freeze'],text=True))
(dest/'r_environment.txt').write_text(subprocess.check_output(['Rscript','-e', 'print(sessionInfo()); for(p in c("targets","crew","yaml","jsonlite")) cat(p,as.character(packageVersion(p)),"\\n")'],text=True))
manifest['environment_files']={name:sha(dest/name) for name in ('pip_packages.txt','r_environment.txt')}
(dest/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(dest)
