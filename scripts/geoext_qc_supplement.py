#!/usr/bin/env python3
"""Descriptor-only supplementary population QC; never reads embeddings.

Original composition comparisons are coordinate associations and cross-scale
profile differences, not an invented geographic aggregate or neural alignment.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from geoext_io import *
from scipy.stats import rankdata


def coordinate_correlations(x, profiles):
    mask=np.array([v is not None for v in profiles]) & np.isfinite(x)
    n=int(mask.sum())
    if n<3:return {'n':n,'max_abs_rho':None}
    matrix=np.column_stack([x[mask],np.stack([v for v,use in zip(profiles,mask) if use])])
    rank=rankdata(matrix,axis=0);rank-=rank.mean(axis=0)
    den=np.sqrt(np.square(rank).sum(axis=0))
    if den[0]==0:return {'n':n,'max_abs_rho':None}
    good=np.flatnonzero(den[1:]>0)
    rho=(rank[:,0]@rank[:,1:])/np.where(den[0]*den[1:]>0,den[0]*den[1:],np.nan)
    if not len(good):return {'n':n,'max_abs_rho':None}
    top=sorted(good,key=lambda i:abs(rho[i]),reverse=True)[:3]
    return {'n':n,'max_abs_rho':float(max(abs(rho[good]))),'top_coordinates_zero_based':[{'index':int(i),'rho':float(rho[i])} for i in top],
            'caveat':'descriptive, correlated coordinates/multiple comparisons; no discovery claim or descriptor selection'}


def run(out):
    directory=out/'production'
    rows=pq.read_table(directory/'descriptors.parquet').to_pylist();ids=[r['scene_id'] for r in rows]
    old={r['scene_id']:r for r in pq.read_table(S11/'descriptor_acceptance/accepted/descriptors.parquet').to_pylist()}
    contract=read_json(out/'contract.json');qc=read_json(directory/'scene_qc.json')
    profiles=['relation_composition','building_use_composition','building_structure_composition','road_type_composition',
              'road_hierarchy_composition','poi_l2_composition','landcover_composition']
    associations={}
    for k in rows[0]:
        if k=='scene_id':continue
        values=[r[k] for r in rows]
        first=next((v for v in values if v is not None),None)
        if isinstance(first,list):continue
        x=np.array([np.nan if v is None else v for v in values],float)
        associations[k]={c:coordinate_correlations(x,[old[s][c] for s in ids]) for c in profiles}
    def describe(v):
        return {'n':len(v),'quantiles_0_25_50_75_100':np.quantile(v,[0,.25,.5,.75,1]).tolist() if v else None}
    cross={}
    for t in ['B','R','P']:
        distances=[sum(abs(a-b) for a,b in zip(r['geoext_v1.entity_landcover_composition.'+t],old[r['scene_id']]['landcover_composition']))
                   for r in rows if r['geoext_v1.entity_landcover_composition.'+t] is not None and old[r['scene_id']]['landcover_composition'] is not None]
        cross[t]=describe(distances)
    l2=vocabulary(2);parents=['/'.join(k.split('/')[:2]) for k in contract['poi_vocabularies'][2]]
    assert set(parents)<=set(l2)
    l3_l2_difference=[]
    for r in rows:
        v=r['geoext_v1.poi_l3_composition'];ov=old[r['scene_id']]['poi_l2_composition']
        if v is None or ov is None:continue
        agg={k:0. for k in l2}
        for p,value in zip(parents,v):agg[p]+=value
        l3_l2_difference.append(sum(abs(agg[k]-value) for k,value in zip(l2,ov)))
    support=pq.read_table(directory/'validity_support.parquet').to_pylist(); strata={}
    for r in support:
        n=r['valid_count'];bin_='0' if n==0 else '1' if n==1 else '2-4' if n<5 else '5-9' if n<10 else '10+'
        d=strata.setdefault(r['descriptor'],{k:0 for k in ['0','1','2-4','5-9','10+']});d[bin_]+=1
    entity_partial={t:{k:sum(r['qc']['entity_context'][t][k] for r in qc) for k in ['lc_partial','dem_partial','lc_valid','dem_valid']} for t in ['B','R','P']}
    source_checks={'scenes':0,'CON_pairs':0,'INT_without_CON_pairs':0,'status':'PASS'}
    sampled=set(read_json(out/'pilot_selection.json')['ids'])
    for spec in plan()['shards']:
        selected=sorted(sampled & set(spec['scene_ids']))
        if not selected:continue
        authenticate(spec)
        with tarfile.open(spec['path']) as tar:
            ed=table(tar,TABLES['edges'][0],TABLES['edges'][1],selected).to_pylist()
            ro=table(tar,TABLES['R'][0],TABLES['R'][1],selected).to_pylist()
        road={(r['scene_id'],r['local_entity_id']):r for r in ro}
        for edge in ed:
            sid=edge['scene_id'];a=edge['source_local_entity_id'];b=edge['destination_local_entity_id'];m=edge['relation_mask']
            if a>=b or (sid,a) not in road or (sid,b) not in road:continue
            ra,rb=road[sid,a],road[sid,b]
            retained_a={str(ra[f'{end}_NODE']) for end,field in [('F','source_f_node_endpoint_retained'),('T','source_t_node_endpoint_retained')] if ra[field]}
            retained_b={str(rb[f'{end}_NODE']) for end,field in [('F','source_f_node_endpoint_retained'),('T','source_t_node_endpoint_retained')] if rb[field]}
            if m&16:
                assert retained_a&retained_b,'CON without shared retained original node'
                source_checks['CON_pairs']+=1
            if m&8 and not m&16:
                assert not retained_a&retained_b,'retained shared-node INT should have CON'
                source_checks['INT_without_CON_pairs']+=1
        source_checks['scenes']+=len(selected)
    # Validate outer target support with full window purging; inner tuning and
    # encoder pretraining geography are deliberately still provisional.
    lock=read_json(ROOT/'config/s11_representation_analysis.lock.json')
    gallery={r['scene_id']:r for r in read_json(lock['parents']['gallery']['path'])['body']['rows']}
    centers=np.array([[gallery[s]['center_x'],gallery[s]['center_y']] for s in ids]);blocks=np.floor(centers/2000).astype(int)
    import hashlib
    fold=np.array([int(hashlib.sha256(f'geoext-probe-block-v1|{x}:{y}'.encode()).hexdigest(),16)%5 for x,y in blocks])
    fold_support=[]
    for f in range(5):
        test=np.flatnonzero(fold==f);train=np.flatnonzero(fold!=f)
        distance=np.sqrt(np.square(np.maximum(np.abs(centers[train,None,:]-centers[None,test,:])-500,0)).sum(axis=2)).min(axis=1)
        record={'fold':f,'descriptor_support':{}}
        for k in rows[0]:
            if k=='scene_id':continue
            valid=np.array([r[k] is not None for r in rows])
            record['descriptor_support'][k]={'test_valid':int(valid[test].sum()),'train_valid_after_purge':int(valid[train][distance>0].sum()),
                'train_valid_250m':int(valid[train][distance>250].sum()),'train_valid_500m':int(valid[train][distance>500].sum())}
        fold_support.append(record)
    result={'status':'PASS','scope':'new descriptor QC only; no learned representation data',
        'source_sha256':sha(__file__),'descriptor_sha256':sha(directory/'descriptors.parquet'),'original_descriptor_sha256':sha(S11/'descriptor_acceptance/accepted/descriptors.parquet'),
        'scalar_vs_original_full_composition_coordinates':associations,'entity_vs_scene_LC_L1_difference':cross,
        'L3_aggregated_L2_vs_original_L2_L1_difference':describe(l3_l2_difference),
        'valid_count_reporting_strata_not_exclusion_gates':strata,'entity_partial_support_counts_tolerance_1e_6':entity_partial,
        'independent_retained_source_node_checks':source_checks,
        'outer_fold_target_support':fold_support,'future_probe_protocol':'PROVISIONAL: inner-fold category/target support and nested spatial tuning not validated; no probes fitted'}
    write_json(directory/'supplementary_qc.json',result)
    print('SUPPLEMENTARY_QC_PASS',len(rows),'scenes',len(associations),'scalars')


if __name__=='__main__':run(Path(sys.argv[1]))
