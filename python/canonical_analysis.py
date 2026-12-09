"""Current dissertation 4.3/4.4, Appendices B/C: canonical numerical producers.
Integrated from the user's read-only 2026-11-22 descriptor-comparison v2,
representation_refresh_variogram and representation_supplementary implementations.
Q requires all Top-K descriptors valid and a positive exact eligible-population
Random expectation; MC direction is Q_B - Q_A on matched queries.
"""
import os
for _key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMBA_NUM_THREADS'):os.environ[_key]='1'
import json
from pathlib import Path
import numpy as np,pandas as pd
from scipy.spatial.distance import cdist,pdist
from canonical_identity import sha,identity,publish
MODELS=('FM','fm_semantic_context','RM','VM-all','VM-all-context','vm_all_semantic_context','VM-geographic','VM-geographic-context','VM-semantic','VM-semantic-context')


def store(request,stage,binding):
    import importlib.metadata as md
    binding=dict(binding,validate_reference=request.get('validate_reference',True),sources=request.get('implementation'),environment={p:md.version(p) for p in ('numpy','scipy','scikit-learn','numba','umap-learn')})
    references={'descriptor_Q':'tables/descriptor_Q_summary.csv','contrasts':'tables/paired_deltaQ_summary.csv','umap':'umap/umap_coordinates.parquet','spatial':'spatial_autocorrelation/embedding_pca_geographic_moran.csv','variogram':'tables/variogram_bin_statistics.csv'}
    if stage in references and request.get('reference'):
        reference=Path(request['reference'])/references[stage];binding['reference_sha256']=sha(reference)
    root=Path(request['output_root'])/stage/identity(binding);root.mkdir(parents=True,exist_ok=True)
    return root,binding

def finish(request,stage,root,binding,**result):
    files=[dict(path=str(p),sha256=sha(p)) for p in sorted(root.rglob('*')) if p.is_file()]
    return publish(request['output_root'],stage,binding,dict(files=files,**result))

def load_inputs(request):
    cfg=request['config'];study=Path(cfg['study_root']);descroot=Path(cfg['descriptor_root'])
    accepted=json.loads((study/'analysis/manifest.json').read_text())
    for f in accepted['files']:
        if sha(f['path'])!=f['sha256']:raise ValueError('Accepted analysis checksum mismatch')
    dm=json.loads((descroot/'manifest.json').read_text())
    for f,h in dm['files'].items():
        if sha(descroot/f)!=h:raise ValueError('Descriptor checksum mismatch')
    ids=pd.read_csv(study/'scene_ids.csv');names=ids.scene_id.tolist()
    if len(names)!=9000 or names!=sorted(set(names)):raise ValueError('Full thesis gallery contract')
    pins={str(study/'analysis/manifest.json'):sha(study/'analysis/manifest.json'),str(study/'scene_ids.csv'):sha(study/'scene_ids.csv'),str(descroot/'descriptors.parquet'):sha(descroot/'descriptors.parquet'),str(descroot/'dictionary.json'):sha(descroot/'dictionary.json')}
    embeddings={}
    for name in MODELS:
        meta=json.loads((study/name/'embeddings.json').read_text());p=study/name/'embeddings.npy'
        if sha(p)!=meta['sha256'] or sha(study/'scene_ids.csv')!=meta['scene_ids_sha256']:raise ValueError('Embedding provenance mismatch')
        embeddings[name]=str(p);pins[str(p)]=sha(p)
    return publish(cfg['output_root'],'analysis_inputs',dict(inputs=pins,sources=request.get('implementation')),dict(study=str(study),descriptor_root=str(descroot),embeddings=embeddings,scene_ids=str(study/'scene_ids.csv'),scope='all 9000 original evaluation scenes, immutable selected embeddings'))

def inputs(request):
    r=json.loads(Path(request['inputs']).read_text())['result'];ids=pd.read_csv(r['scene_ids']);names=ids.scene_id.tolist();centers=ids[['center_x','center_y']].to_numpy(float)
    desc=pd.read_parquet(Path(r['descriptor_root'])/'descriptors.parquet').set_index('scene_id').loc[names]
    dictionary=json.loads((Path(r['descriptor_root'])/'dictionary.json').read_text())
    return r,names,centers,desc,dictionary

def feature(desc,spec):
    vals=desc[spec['id']].tolist();ok=np.array([v is not None and not(np.isscalar(v) and pd.isna(v)) for v in vals]);dim=1 if spec['kind']=='scalar' else len(spec['category_keys'])
    a=np.full((len(vals),dim),np.nan)
    for i in np.flatnonzero(ok):a[i]=vals[i]
    return a,ok

def ranking_analysis(request):
    r,ids,xy,_,_=inputs(request);cfg=request['retrieval'];root,binding=store(request,'rankings',dict(inputs=sha(request['inputs']),retrieval=cfg));lookup={s:i for i,s in enumerate(ids)};rows=[];reused=True
    for model,path in r['embeddings'].items():
        x=np.load(path);n=len(x)
        for mode in ('standard','nonlocal'):
            if cfg==dict(nonlocal_m=2000,top_k=10):
                frame=pd.read_parquet(Path(r['study'])/'analysis'/f'{model}_{mode}_top10.parquet').sort_values(['query_scene_id','rank']);ix=np.array([lookup[s] for s in frame.candidate_scene_id]).reshape(n,10)
            else:
                reused=False;blocks=[]
                for start in range(0,n,128):
                    score=x[start:start+128]@x.T;distance=np.linalg.norm(xy[start:start+128,None]-xy[None,:],axis=2);score[np.arange(len(score)),np.arange(start,start+len(score))]=-np.inf
                    if mode=='nonlocal':score[distance<cfg['nonlocal_m']]=-np.inf
                    order=np.argsort(-score,axis=1,kind='stable')[:,:cfg['top_k']]
                    if not np.isfinite(np.take_along_axis(score,order,axis=1)).all():raise ValueError('Insufficient retrieval candidates')
                    blocks.append(order)
                ix=np.concatenate(blocks)
            np.save(root/f'{model}_{mode}.npy',ix);rows.append(dict(model=model,mode=mode,path=str(root/f'{model}_{mode}.npy')))
    return finish(request,'rankings',root,binding,rankings=rows,reuse='verified accepted full rankings' if reused else 'computed block cosine, lexical ties',queries=len(ids))

def random_analysis(request):
    _,ids,xy,desc,dictionary=inputs(request);threshold=request['nonlocal_m'];root,binding=store(request,'random_expectation',dict(inputs=sha(request['inputs']),nonlocal_m=threshold));rows=[]
    for spec in dictionary:
        a,ok=feature(desc,spec);den=np.full(len(ids),np.nan);support=np.zeros(len(ids),int)
        for start in range(0,len(ids),128):
            stop=min(start+128,len(ids));dist=cdist(a[start:stop],a);eligible=cdist(xy[start:stop],xy)>=threshold;eligible[np.arange(stop-start),np.arange(start,stop)]=False
            valid=eligible&ok[None,:]&ok[start:stop,None];support[start:stop]=valid.sum(1)
            den[start:stop]=np.divide(np.where(valid,dist,0).sum(1),support[start:stop],out=np.full(stop-start,np.nan),where=support[start:stop]>0)
        rows.extend(dict(query_scene_id=s,descriptor=spec['id'],random_mean_difference=den[i],random_valid_candidate_count=int(support[i])) for i,s in enumerate(ids))
    pd.DataFrame(rows).to_parquet(root/'random.parquet',index=False)
    return finish(request,'random_expectation',root,binding,table=str(root/'random.parquet'),definition='Exact mean over eligible valid candidates; not a Monte Carlo sample')

def descriptor_analysis(request):
    r,ids,_,desc,dictionary=inputs(request);ranking=json.loads(Path(request['rankings']).read_text())['result'];baseline=json.loads(Path(request['random']).read_text())['result'];random=pd.read_parquet(baseline['table']);root,binding=store(request,'descriptor_Q',dict(inputs=sha(request['inputs']),rankings=sha(request['rankings']),random=sha(request['random'])))
    rows=[];summ=[]
    for ranking in ranking['rankings']:
        if ranking['mode']!='nonlocal':continue
        model=ranking['model'];ix=np.load(ranking['path']);k=ix.shape[1]
        for spec in dictionary:
            a,ok=feature(desc,spec);delta=np.linalg.norm(a[:,None]-a[ix],axis=2);valid=np.isfinite(delta).sum(1);mean=np.divide(np.nansum(delta,axis=1),valid,out=np.full(len(ids),np.nan),where=valid>0)
            den=random[random.descriptor==spec['id']].set_index('query_scene_id').loc[ids].random_mean_difference.to_numpy();q=np.divide(mean,den,out=np.full(len(ids),np.nan),where=den>0);good=(valid==k)&np.isfinite(q);q[~good]=np.nan
            rows.append(pd.DataFrame(dict(query_scene_id=ids,model=model,descriptor=spec['id'],Q=q,top10_valid_count=valid,random_expected_mean_difference=den)))
            v=q[good];summ.append(dict(model=model,descriptor=spec['id'],valid_queries=int(good.sum()),median_Q=float(np.median(v)),q1=float(np.quantile(v,.25)),q3=float(np.quantile(v,.75)),mean_Q=float(v.mean())))
    table=pd.concat(rows,ignore_index=True);table.to_parquet(root/'query_Q.parquet',index=False);summary=pd.DataFrame(summ);summary.to_csv(root/'summary.csv',index=False)
    ref=Path(request['reference'])/'tables/descriptor_Q_summary.csv';expected=pd.read_csv(ref).set_index(['model','descriptor']);actual=summary.set_index(['model','descriptor']).loc[expected.index]
    error=float(np.max(np.abs(actual.median_Q.to_numpy()-expected.median_Q.to_numpy())))
    if request.get('validate_reference',True) and error>1e-10:raise ValueError('Thesis Q regression mismatch '+str(error))
    return finish(request,'descriptor_Q',root,binding,table=str(root/'query_Q.parquet'),summary=str(root/'summary.csv'),reference=sha(ref),max_median_Q_error=error)

def contrasts_analysis(request):
    data=json.loads(Path(request['q']).read_text())['result'];q=pd.read_parquet(data['table']);root,binding=store(request,'contrasts',dict(q=sha(request['q']),contrasts=request['contrasts']));rows=[]
    for name,ma,mb in request['contrasts']:
        a=q[q.model==ma].set_index(['query_scene_id','descriptor']);b=q[q.model==mb].set_index(['query_scene_id','descriptor']).loc[a.index];delta=b.Q-a.Q
        for key in q.descriptor.unique():
            v=delta.xs(key,level='descriptor').dropna().to_numpy();rows.append(dict(contrast=name,model_a=ma,model_b=mb,descriptor=key,matched_n=len(v),median_paired_deltaQ=np.median(v),q1=np.quantile(v,.25),q3=np.quantile(v,.75),mean_paired_deltaQ=v.mean(),fraction_deltaQ_lt0=np.mean(v<0),fraction_deltaQ_gt0=np.mean(v>0)))
    result=pd.DataFrame(rows);result.to_csv(root/'paired_deltaQ.csv',index=False)
    ref=Path(request['reference'])/'tables/paired_deltaQ_summary.csv';expected=pd.read_csv(ref);expected['contrast']=expected.contrast.str.replace('C','MC',regex=False);expected=expected.set_index(['contrast','descriptor']);actual=result.set_index(['contrast','descriptor']).loc[expected.index]
    error=float(np.max(np.abs(actual.median_paired_deltaQ.to_numpy()-expected.median_paired_deltaQ.to_numpy())))
    if request.get('validate_reference',True) and (error>1e-10 or not np.array_equal(actual.matched_n,expected.matched_n)):raise ValueError('MC1–MC8 paired regression mismatch')
    return finish(request,'contrasts',root,binding,table=str(root/'paired_deltaQ.csv'),comparisons=len(rows),max_median_delta_error=error,definition='Q_B - Q_A; per-descriptor finite matched queries')

def umap_analysis(request):
    import umap,numba
    numba.set_num_threads(1);r,*_=inputs(request);x=np.load(r['embeddings']['FM']);cfg=request['umap'];root,binding=store(request,'umap',dict(inputs=sha(request['inputs']),umap=cfg));coords=umap.UMAP(**cfg).fit_transform(x)
    ids=pd.read_csv(r['scene_ids']).scene_id;pd.DataFrame(dict(scene_id=ids,UMAP_1=coords[:,0],UMAP_2=coords[:,1])).to_parquet(root/'coordinates.parquet',index=False)
    ref=pd.read_parquet(Path(request['reference'])/'umap/umap_coordinates.parquet')[['UMAP_1','UMAP_2']].to_numpy();exact=np.array_equal(coords,ref)
    if request.get('validate_reference',True) and not exact:raise ValueError('Fresh UMAP differs from accepted current dissertation coordinates')
    return finish(request,'umap',root,binding,table=str(root/'coordinates.parquet'),reference_exact=exact)

def spatial_analysis(request):
    from scipy.spatial import cKDTree
    from scipy import sparse
    from sklearn.decomposition import PCA
    r,ids,geo,_,_=inputs(request);x=np.load(r['embeddings']['FM']).astype(float);cfg=request['spatial'];root,binding=store(request,'spatial',dict(inputs=sha(request['inputs']),spatial=cfg));pca=PCA(n_components=256,svd_solver='full',whiten=False);scores=pca.fit_transform(x);Y=scores[:,:cfg['components']];Z=Y-Y.mean(0);den=np.sum(Z*Z,axis=0);records=[];tree=cKDTree(geo)
    for k in cfg['neighbors']:
        dd,_=tree.query(geo,k=k+1,workers=1);neighbors=[]
        for i in range(len(geo)):
            js=np.asarray(tree.query_ball_point(geo[i],np.nextafter(dd[i,-1],np.inf)),dtype=int);js=js[js!=i];d=np.linalg.norm(geo[js]-geo[i],axis=1);neighbors.append(js[np.lexsort((js,d))[:k]])
        A=sparse.csr_matrix((np.ones(len(geo)*k),(np.repeat(np.arange(len(geo)),k),np.asarray(neighbors).ravel())),shape=(len(geo),len(geo)));A=A.maximum(A.T);A.setdiag(0);A.eliminate_zeros();A.data[:]=1;W=sparse.diags(1/np.asarray(A.sum(1)).ravel())@A
        observed=len(geo)/W.sum()*np.sum(Z*(W@Z),axis=0)/den;rng=np.random.Generator(np.random.PCG64(cfg['seed']));perm=[]
        for _ in range(cfg['permutations']):
            P=Z[rng.permutation(len(geo))];perm.append(np.sum(P*(W@P),axis=0)/den)
        perm=np.asarray(perm)
        for i,value in enumerate(observed):records.append(dict(k=k,variable=f'PC{i+1}',observed=value,explained_variance_ratio=pca.explained_variance_ratio_[i],p_upper=(1+np.sum(perm[:,i]>=value))/(len(perm)+1)))
    frame=pd.DataFrame(records);frame.to_csv(root/'moran.csv',index=False);ref=pd.read_csv(Path(request['reference'])/'spatial_autocorrelation/embedding_pca_geographic_moran.csv').set_index(['k','variable']);a=frame.set_index(['k','variable']);expected=ref.reindex(a.index);error=float(np.nanmax(np.abs(a.observed-expected.observed))) if request.get('validate_reference',True) else None
    if request.get('validate_reference',True) and error>1e-10:raise ValueError('PCA/Moran regression mismatch '+str(error))
    return finish(request,'spatial',root,binding,table=str(root/'moran.csv'),max_moran_error=error)

def variogram_analysis(request):
    r,*_=inputs(request);x=np.load(r['embeddings']['FM']).astype(float);geo=pd.read_csv(r['scene_ids'])[['center_x','center_y']].to_numpy(float);root,binding=store(request,'variogram',dict(inputs=sha(request['inputs']),bins=request['variogram']));distance=pdist(geo);gamma=.5*pdist(x,metric='sqeuclidean');edges=np.r_[request['variogram']['edges_m'],np.inf];rows=[]
    for lo,hi in zip(edges[:-1],edges[1:]):
        mask=(distance>=lo)&(distance<hi);v=gamma[mask];d=distance[mask]
        if not len(v):continue
        rows.append(dict(lower_m=lo,upper_m=hi,pair_count=len(v),mean_distance_m=d.mean(),mean_semivariance=v.mean(),q1_semivariance=np.quantile(v,.25),median_semivariance=np.median(v),q3_semivariance=np.quantile(v,.75)))
    frame=pd.DataFrame(rows);frame.to_csv(root/'bins.csv',index=False);ref=pd.read_csv(Path(request['reference'])/'tables/variogram_bin_statistics.csv');error=float(np.max(np.abs(frame.mean_semivariance-ref.mean_semivariance))) if request.get('validate_reference',True) else None
    if request.get('validate_reference',True) and (not np.array_equal(frame.pair_count,ref.pair_count) or error>1e-12):raise ValueError('All-pairs variogram regression mismatch')
    return finish(request,'variogram',root,binding,table=str(root/'bins.csv'),pairs=len(gamma),max_mean_error=error)


def figure_analysis(request):
    """Reproduce approved thesis figures only after numerical parents pass regression.
    A palette override renders numerical summary charts in a separate namespace.
    """
    import shutil
    binding=dict(parents={k:sha(request[k]) for k in ('q','contrasts','umap','spatial','variogram')},visualization=request['visualization'])
    root,binding=store(request,'research_outputs',binding)
    approved=[]
    for directory in (Path(request['reference_umap'])/'figures',Path(request['reference_q'])/'figures'):
        for source in sorted(directory.glob('*.svg')) if request.get('validate_reference',True) else []:
            destination=root/(directory.parent.name+'_'+source.name)
            if not destination.exists():shutil.copyfile(source,destination)
            if sha(destination)!=sha(source):raise ValueError('Approved figure copy mismatch')
            approved.append(dict(source=str(source),sha256=sha(source),output=str(destination),mode='reused approved dissertation SVG after numerical regression'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    matplotlib.rcParams['svg.hashsalt']=identity(binding)
    def save_figure(fig,path):
        temp=path.with_suffix('.stage.svg');fig.savefig(temp,metadata={'Date':None})
        if path.exists():
            if sha(temp)!=sha(path):raise ValueError('Generated SVG collision')
            temp.unlink()
        else:temp.replace(path)
    q=json.loads(Path(request['q']).read_text())['result'];c=json.loads(Path(request['contrasts']).read_text())['result'];v=json.loads(Path(request['variogram']).read_text())['result']
    summaries=[('descriptor_Q',pd.read_csv(q['summary']).pivot(index='model',columns='descriptor',values='median_Q'),request['visualization']['palette']),('MC1_MC8',pd.read_csv(c['table']).pivot(index='contrast',columns='descriptor',values='median_paired_deltaQ'),request['visualization']['contrast_palette'])]
    for name,frame,palette in summaries:
        fig,ax=plt.subplots(figsize=(13,5),layout='constrained');im=ax.imshow(frame.to_numpy(),cmap=palette,aspect='auto');ax.set_xticks(range(len(frame.columns)),frame.columns,rotation=90,fontsize=7);ax.set_yticks(range(len(frame.index)),frame.index);fig.colorbar(im,ax=ax);save_figure(fig,root/(name+'.svg'));plt.close(fig)
    frame=pd.read_csv(v['table']);fig,ax=plt.subplots();ax.plot(frame.mean_distance_m,frame.mean_semivariance,marker='o');ax.set(xlabel='EPSG:5186 distance (m)',ylabel='Semivariance');save_figure(fig,root/'variogram_summary.svg');plt.close(fig)
    return finish(request,'research_outputs',root,binding,approved_figures=approved,scope='Verified approved thesis SVG reuse plus generated numeric summaries; no new encoder inference')
