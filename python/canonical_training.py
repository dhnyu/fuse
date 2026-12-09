"""Two-update real prepared-data DDP smoke; never writes thesis checkpoints."""
import json, os, subprocess, sys
from pathlib import Path
from canonical_identity import identity, sha, publish


def smoke(request):
    from ablation10_pipeline import gpu_locks
    binding={'model':'VM-semantic','source':sha(__file__),'purpose':'two_updates_resume_smoke','dependencies':request.get('implementation'),'config':request.get('config')}
    root=Path(request['output_root'])/'training_smoke'/identity(binding)
    # Each attempt is isolated. Failed attempts are never adopted as completed.
    import tempfile
    root.mkdir(parents=True,exist_ok=True)
    attempt=Path(tempfile.mkdtemp(prefix='attempt_',dir=root))
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',NCCL_P2P_DISABLE='1',NCCL_DEBUG='WARN')
    with gpu_locks(), (attempt/'ddp.log').open('w') as log:
        command=[sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node=2',__file__,'worker',str(attempt)]
        process=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            status=process.wait(timeout=180)
        except BaseException:
            import signal
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.wait()
            raise
        if status:raise subprocess.CalledProcessError(status,command)
    result=json.loads((attempt/'result.json').read_text())
    return publish(request['output_root'],'training_smoke_completed',dict(binding,attempt=str(attempt)),result)


def worker(root):
    import torch
    import torch.distributed as dist
    from torch.nn.parallel import DistributedDataParallel as DDP
    import ablation10_runtime as rt
    from training_configuration import ExactScheduler
    from training_support import empty_queue,state_content_digest
    root=Path(root)
    v,rank,device,model=rt.initialize('VM-semantic')
    try:
        optimizer=torch.optim.AdamW(model.online.parameters(),lr=.001,weight_decay=v['config']['optimizer']['weight_decay'],betas=tuple(v['config']['optimizer']['betas']),eps=v['config']['optimizer']['eps'])
        scheduler=ExactScheduler(optimizer,.001);queue=empty_queue(device,8192,256)
        ddp=DDP(model.online,device_ids=[rank],find_unused_parameters=False,bucket_cap_mb=50)
        first=rt.update(ddp,model,v,optimizer,scheduler,queue,device,rank,1,0)
        cp=dict(online=model.online.state_dict(),target=model.target.state_dict(),optimizer=optimizer.state_dict(),queue=queue,update=scheduler.completed_updates,rng=rt.rng())
        path=root/f'rank{rank}.pt';torch.save(cp,path)
        before=state_content_digest(model.online.state_dict())
        restored=torch.load(path,map_location=device,weights_only=False)
        model.online.load_state_dict(restored['online']);model.target.load_state_dict(restored['target']);optimizer.load_state_dict(restored['optimizer'])
        scheduler=ExactScheduler(optimizer,.001,restored['update']);queue=restored['queue']
        # CPU RNG tensors must remain on CPU when restoring the captured state.
        restored['rng']['torch']=restored['rng']['torch'].cpu();restored['rng']['cuda']=restored['rng']['cuda'].cpu();rt.restore_rng(restored['rng'])
        assert before==state_content_digest(model.online.state_dict())
        second=rt.update(ddp,model,v,optimizer,scheduler,queue,device,rank,1,1)
        assert second['update']==2 and second['queue_count']==128
        validation=rt.validation(model.online,v,device,rank,1,limit=16)
        digests=[None]*2;dist.all_gather_object(digests,state_content_digest(queue));assert digests[0]==digests[1]
        if rank==0:
            (root/'result.json').write_text(json.dumps(dict(status='PASS',trace=[first,second],validation=validation,resume='save/load state then second optimizer update',world_size=2,queue_synchronized=True,peak_vram_bytes=torch.cuda.max_memory_allocated(),scope='real prepared cache; no raw preprocessing or full training')))
    finally:
        dist.destroy_process_group()


if __name__=='__main__':
    worker(sys.argv[2])
