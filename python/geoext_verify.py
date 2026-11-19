"""Independent GeoExt scientific verifier.

Uses Python adjacency sets/BFS, Counter, math.fsum and explicit neighbor loops;
does not import R functions or producer statistical functions. Shared IO only.
Acceptance is correctness, never neural performance.
"""
from collections import Counter, defaultdict
import math
import os
from pathlib import Path
import shutil
import tarfile

import numpy as np
import pyarrow.parquet as pq

from geoext_io import ROOT, BASE, S11, read_json, write_json, sha, plan, tables, zarray, authenticate, inventory, git


def components(ids, pairs):
    adjacency = {i: set() for i in ids}
    for a,b in pairs:
        adjacency[a].add(b); adjacency[b].add(a)
    unseen=set(ids); sizes=[]
    while unseen:
        first=next(iter(unseen)); unseen.remove(first); stack=[first]; size=0
        while stack:
            i=stack.pop();size+=1
            for j in adjacency[i] & unseen:
                unseen.remove(j);stack.append(j)
        sizes.append(size)
    return adjacency,sizes


def independent_values(nodes, edges, B, P, context, f, w, h, dw, contract):
    types={r['local_entity_id']:r['entity_type'] for r in nodes}
    directed={(r['source_local_entity_id'],r['destination_local_entity_id']):int(r['relation_mask']) for r in edges}
    assert len(directed)==len(edges)
    hosts={}
    for (a,b),m in directed.items():
        assert a!=b and a in types and b in types and 1<=m<=31
        assert (b,a) in directed
        reverse=directed[b,a]
        for bit in [1,8,16]: assert bool(m&bit)==bool(reverse&bit)
        assert bool(m&2)==bool(reverse&4) and bool(m&4)==bool(reverse&2)
        if m&2:
            assert types[a]=='B' and types[b]=='P' and b not in hosts
            hosts[b]=a
        if m&4:assert types[a]=='P' and types[b]=='B'
        if m&8:assert types[a] in ['B','R'] and types[b] in ['B','R']
        if m&16:assert types[a]==types[b]=='R'
    for (a,b),m in directed.items():
        if m&1:assert a not in hosts and b not in hosts
    union={(a,b) for a,b in directed if a<b}
    adjacency,sizes=components(types,union)
    role={i:('Pin' if i in hosts else 'Pout') if t=='P' else t for i,t in types.items()}
    populations=Counter(role.values()); n=len(types)
    result={}
    def put(name,value):result['geoext_v1.'+name]=value
    for channel in contract['channels']:
        layer,t1,t2=channel.split('_');bit={'SN':1,'INT':8,'CON':16}[layer]
        matches=[(a,b) for a,b in union if directed[a,b]&bit and
                 sorted([role[a],role[b]])==sorted([t1,t2])]
        na,nb=populations[t1],populations[t2]
        den=na if t1==t2 else na+nb
        put('relation_endpoint_intensity.'+channel,2*len(matches)/den if na>0 and nb>0 else None)
    degrees=[len(adjacency[i]) for i in types]
    avg=math.fsum(degrees)/n if n else 0
    put('union_degree_sd',math.sqrt(math.fsum((d-avg)**2 for d in degrees)/n) if n>=2 else None)
    put('union_isolated_fraction',sum(d==0 for d in degrees)/n if n else None)
    put('union_lcc_fraction',max(sizes)/n if n else None)
    roads=[i for i,t in types.items() if t=='R']
    _,rsizes=components(roads,{p for p in union if directed[p]&16})
    put('road_con_lcc_fraction',max(rsizes)/len(roads) if roads else None)
    np_=sum(t=='P' for t in types.values());M=len(hosts)
    put('poi_contained_fraction',M/np_ if np_ else None)
    host_counts=Counter(hosts.values())
    put('contained_poi_same_host_probability',sum(v*(v-1) for v in host_counts.values())/(M*(M-1)) if M>=2 else None)
    gv=[]
    for b in B:
        known=b['A14'] is not None and math.isfinite(b['A14']) and b['A14']>0
        assert known == (not b['A14_is_unavailable'])
        if known:
            expect=b['A14']*b['observed_area_m2']/b['source_area_m2']
            assert math.isclose(expect,b['observed_gross_floor_area_m2'],rel_tol=1e-10,abs_tol=1e-6)
            gv.append(math.log1p(expect))
        else:assert b['observed_gross_floor_area_m2'] is None
    put('building_gfa_log_mean',math.fsum(gv)/len(gv) if gv else None)
    keys=contract['poi_vocabularies'][2];counts=Counter()
    for p in P:
        codes=[p[f'CLASS_L{k}_CODE'] for k in range(1,4)]
        if all(p[f'CLASS_L{k}_STATE']=='VALUE' and codes[k-1] for k in range(1,4)):
            key='/'.join(str(x) for x in codes)
            if key in keys:counts[key]+=1
    total=sum(counts.values());put('poi_l3_composition',[counts[k]/total for k in keys] if total else None)
    # Independent column/row pair loops; no producer TV routine.
    num_terms=[];den_terms=[]
    for row in range(w.shape[0]):
        for col in range(w.shape[1]):
            for rr,cc in [(row+1,col),(row,col+1)]:
                if rr>=w.shape[0] or cc>=w.shape[1]:continue
                weight=min(w[row,col],w[rr,cc])
                if weight>0:
                    den_terms.append(float(weight))
                    num_terms.append(float(weight)*.5*math.fsum(abs(float(a)-float(b)) for a,b in zip(f[:,row,col],f[:,rr,cc])))
    den=math.fsum(den_terms)
    put('landcover_neighbor_dissimilarity',math.fsum(num_terms)/den if den else None)
    scene_den=math.fsum(float(x) for x in dw.ravel())
    scene_mean=math.fsum(float(a)*float(b) for a,b in zip(h.ravel(),dw.ravel()) if b>0)/scene_den if scene_den else None
    for t in ['B','R','P']:
        lc=[r for r in context if r['entity_type']==t and r['lc_valid_support_ratio']>0]
        dem=[r['dem_mean_m'] for r in context if r['entity_type']==t and r['dem_valid_support_ratio']>0]
        put('entity_landcover_composition.'+t,[math.fsum(r[f'lc_fraction_{i:02d}'] for r in lc)/len(lc) for i in range(1,23)] if lc else None)
        put('entity_elevation_contrast.'+t,math.fsum(dem)/len(dem)-scene_mean if dem and scene_mean is not None else None)
    return result


def equal(actual,expected):
    assert (actual is None)==(expected is None)
    if actual is not None:np.testing.assert_allclose(actual,expected,atol=1e-9,rtol=1e-10)


def sampled_recompute(out, dest, ids):
    contract=read_json(out/'contract.json')
    data=pq.read_table(dest/'descriptors.parquet').to_pylist()
    byid={r['scene_id']:r for r in data}; checked=[]
    for spec in plan()['shards']:
        selected=sorted(set(spec['scene_ids'])&set(ids))
        if not selected:continue
        authenticate(spec)
        with tarfile.open(spec['path']) as tar:
            batch=tables(tar,selected)
            grouped={}
            for k,tab in batch.items():
                grouped[k]=defaultdict(list)
                for row in tab.to_pylist():grouped[k][row['scene_id']].append(row)
            for sid in selected:
                index=grouped['raster_index'][sid][0]['zarr_index']
                f=zarray(tar,'landcover','class_fraction',index);w=zarray(tar,'landcover','valid_support_ratio',index)
                h=zarray(tar,'dem','raw_mean_m',index);dw=zarray(tar,'dem','valid_support_ratio',index)
                expected=independent_values(*[grouped[k][sid] for k in ['nodes','edges','B','P','context']], f,w,h,dw,contract)
                assert set(expected)==set(byid[sid])-{'scene_id'}
                for k,v in expected.items():equal(byid[sid][k],v)
                checked.append(sid)
    assert sorted(checked)==sorted(ids)
    write_json(dest/'independent_recomputation.json',{'status':'PASS','scene_ids':sorted(checked),'count':len(checked),
        'method':'independent Python adjacency/BFS/Counter/fsum/explicit-grid-loops; shared authenticated transport only','atol':1e-9,'rtol':1e-10})


def preservation(out):
    baseline=read_json(out/'baseline.json');ds=ROOT.parent/'dhnyu-masters-dissertation'
    result={'dissertation_contents':inventory(ds,True)==baseline['dissertation'],
        'dissertation_HEAD':git(ds,'rev-parse','HEAD')==baseline['dissertation_head'],
        'dissertation_branch':git(ds,'branch','--show-current')==baseline['dissertation_branch'],
        'dissertation_clean':git(ds,'status','--porcelain=v1')=='',
        'fuse_HEAD':git(ROOT,'rev-parse','HEAD')==baseline['fuse_head'],
        'fuse_branch':git(ROOT,'branch','--show-current')==baseline['fuse_branch'],
        'existing_tracked_sources':all(sha(ROOT/p)==v for p,v in baseline['tracked'].items()),
        'recolor_unchanged':sha(ROOT/'scripts/recolor_s11_balanced_scenes.py')==baseline['recolor_sha256'],
        'S10_S11_S12_file_metadata':all(inventory(Path(p))==v for p,v in baseline['artifact_metadata'].items()),
        'accepted_parent_hashes':all(sha(p)==v for p,v in baseline['parents'].items())}
    assert all(result.values()),result
    return result


def verify(out,dest):
    manifest=read_json(dest/'manifest.json');contract=read_json(out/'contract.json')
    assert sha(out/'contract.json')==manifest['contract_sha256']==sha(ROOT/'config/geoext_v1.json')
    assert manifest['source_pins']=={p:sha(ROOT/p) for p in manifest['source_pins']}
    assert all(sha(dest/p)==h for p,h in manifest['payload_hashes'].items())
    vals=pq.read_table(dest/'descriptors.parquet').to_pylist();sup=pq.read_table(dest/'validity_support.parquet').to_pylist()
    ids=[r['scene_id'] for r in vals]
    assert ids==manifest['scene_ids']==sorted(set(ids))
    if dest.name=='production':assert ids==plan()['scene_ids'] and len(ids)==9000
    dictionary=read_json(dest/'dictionary.json')
    assert dictionary['channels']==contract['channels'] and dictionary['L3_order']==contract['poi_vocabularies'][2]
    assert len(dictionary['L3_order'])==358 and len(contract['core_families'])==12
    assert len(sup)==len(ids)*len(dictionary['columns'])
    sindex={(r['scene_id'],r['descriptor']):r for r in sup};assert len(sindex)==len(sup)
    for row in vals:
        assert sorted(set(row)-{'scene_id'})==dictionary['columns']
        for k in dictionary['columns']:
            s=sindex[row['scene_id'],k];v=row[k]
            assert s['valid']==(v is not None)==(s['null_reason'] is None)
            assert s['total_count']>=s['valid_count']>=0
            if v is None:continue
            assert np.isfinite(v).all()
            if isinstance(v,list):
                assert len(v)==(358 if k.endswith('poi_l3_composition') else 22)
                assert min(v)>=0 and max(v)<=1+1e-6 and abs(math.fsum(v)-1)<=1e-6
            elif any(token in k for token in ['fraction','probability','dissimilarity']):assert 0<=v<=1+1e-6
            elif not 'elevation_contrast' in k:assert v>=0
    records=read_json(dest/'scene_qc.json');assert [r['scene_id'] for r in records]==ids
    oldqc={r['scene_id']:r for r in read_json(S11/'descriptor_acceptance/accepted/qc.json')}
    old={r['scene_id']:r for r in pq.read_table(S11/'descriptor_acceptance/accepted/descriptors.parquet').to_pylist()}
    for r in records:
        q=r['qc'];c=oldqc[r['scene_id']]['counts'];N=q['N']
        assert q['B']+q['R']+q['P']==N and q['Pout']+q['Pin']==q['P']
        assert q['union_degree_sum']==2*q['E']==c['ordered_pair_count']
        assert q['cnt_count']==q['wit_count']==q['Pin']==c['contained_poi_count']
        assert q['sn_events']*2==c['sn_edge_count'] and q['int_events']*2==c['int_edge_count'] and q['con_events']*2==c['con_edge_count']
        assert q['N']==c['node_count'] and q['R']==c['road_count'] and q['B']==c['building_count'] and q['P']==c['poi_count']
        assert (1<=q['union_largest_component']<=N and 1<=q['union_components']<=N) if N else q['union_largest_component']==q['union_components']==0
        equal(2*q['E']/N if N else None,old[r['scene_id']]['mean_relational_degree'])
        events=[q['sn_events'],q['Pin'],q['int_events'],q['con_events']];total=sum(events)
        equal([x/total for x in events] if total else None,old[r['scene_id']]['relation_composition'])
        d=r['descriptors']
        assert (d['geoext_v1.union_degree_sd']['value'] is not None)==(N>=2)
        assert (d['geoext_v1.contained_poi_same_host_probability']['value'] is not None)==(q['Pin']>=2)
        for channel in contract['channels']:
            e=q['endpoint_events'][channel];_,a,b=channel.split('_');eligible=e['n_a']>0 and e['n_b']>0
            target=d['geoext_v1.relation_endpoint_intensity.'+channel]
            assert eligible==(target['value'] is not None)
            assert 0<=e['m']<=e['possible_pairs']
            equal(target['value'],2*e['m']/(e['n_a'] if a==b else e['n_a']+e['n_b']) if eligible else None)
        assert sum(q['poi_L3_counts'])==q['poi_path_support'][2]['known']
    checks=preservation(out)
    write_json(dest/'verification.json',{'status':'PASS','scene_count':len(ids),'structural_checks':'all rows',
        'contract_sha256':manifest['contract_sha256'],'parent_preservation':checks})


def accept(out):
    dest=out/'production';verify(out,dest)
    all_ids=plan()['scene_ids'];selection=read_json(out/'pilot_selection.json')['ids']
    # Independent sample includes all pilot witnesses plus descriptor extrema/nulls
    # and a deterministic hash sample, chosen without any embedding results.
    import hashlib
    vals=pq.read_table(dest/'descriptors.parquet').to_pylist()
    extra=sorted(all_ids,key=lambda s:hashlib.sha256(('geoext-independent-v1|'+s).encode()).hexdigest())[:12]
    for k in vals[0]:
        if k=='scene_id' or isinstance(next((r[k] for r in vals if r[k] is not None),None),list):continue
        valid=[r for r in vals if r[k] is not None]
        if valid:extra.extend([min(valid,key=lambda r:r[k])['scene_id'],max(valid,key=lambda r:r[k])['scene_id']])
    sampled_recompute(out,dest,sorted(set(selection+extra)))
    for spec in plan()['shards']:authenticate(spec)
    checks=preservation(out)
    # Reproducibility is established by exact repeated end-to-end pilot and
    # independent held-out/extreme recomputation, not by duplicating production.
    pilot=read_json(out/'pilot/receipt.json');assert pilot['repeat_exact'] and pilot['status']=='PASS'
    manifest=read_json(dest/'manifest.json')
    result_id='gxv1_'+sha(dest/'descriptors.parquet')[:24]
    publication=BASE/'accepted'/result_id
    assert not publication.exists()
    publication.parent.mkdir(parents=True,exist_ok=True)
    receipt={'status':'PASS','decision':'GEOEXT_V1_STAGE1_ACCEPTED','result_id':result_id,'scene_count':9000,
        'core_family_count':12,'channel_count':len(read_json(out/'contract.json')['channels']),
        'INT_R_R_promoted':True,'contract_sha256':sha(out/'contract.json'),
        'descriptor_sha256':sha(dest/'descriptors.parquet'),'independent_sample_count':read_json(dest/'independent_recomputation.json')['count'],
        'source_pins':manifest['source_pins'],'parent_preservation':checks,'future_probe_protocol':'PROVISIONAL',
        'excluded_stage2':'no alignment, probes, model comparisons, inference or publication performed'}
    write_json(dest/'acceptance.json',receipt)
    for name in ['contract.json','contract_freeze.json','phase_a.json','baseline.json','pilot_selection.json']:
        shutil.copy2(out/name,dest/name)
    # Final checksummed publication inventory includes independent receipts.
    write_json(dest/'publication_manifest.json',{'result_id':result_id,'files':{p.name:sha(p) for p in dest.iterdir() if p.is_file()},'source_manifest_sha256':sha(dest/'manifest.json')})
    stage=publication.parent/('.staging_'+result_id)
    assert not stage.exists()
    shutil.copytree(dest,stage)
    for name,h in read_json(stage/'publication_manifest.json')['files'].items():assert sha(stage/name)==h
    os.rename(stage,publication)
    write_json(out/'publication.json',{'accepted_root':str(publication),'acceptance_sha256':sha(publication/'acceptance.json')})
    return publication/'acceptance.json'
