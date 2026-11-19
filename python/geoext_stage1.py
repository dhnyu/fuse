"""GeoExt V1 Stage1 operator, staged outputs and independent acceptance.

Imports no model, retrieval ranking or probe implementation. P3 transport is
Python/Arrow, scientific vector/graph statistics are R pure functions.
"""
import argparse
from collections import Counter
import gc
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import tarfile
import tempfile
import time

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.stats import spearmanr

from geoext_io import ROOT, BASE, S11, read_json, write_json, sha, plan, tables, zarray, authenticate, threads
from geoext_raster import lc_neighbor_dissimilarity, dem_scene_mean

SOURCES = ['config/geoext_v1.json', 'R/geoext_descriptors.R', 'scripts/geoext_worker.R',
           'python/geoext_io.py', 'python/geoext_raster.py', 'python/geoext_stage1.py',
           'python/geoext_verify.py', 'scripts/geoext_phase_a.py',
           'tests/testthat/test-geoext-descriptors.R', 'tests/test_geoext_stage1.py',
           '_targets_geoext.R', 'targets/geoext_v1.R', 'R/geoext_orchestration.R']


def source_pins():
    return {p: sha(ROOT / p) for p in SOURCES}


def frozen(out):
    contract = read_json(out / 'contract.json')
    assert contract['status'] == 'FROZEN'
    assert sha(out / 'contract.json') == read_json(out / 'contract_freeze.json')['sha256'] == sha(ROOT / 'config/geoext_v1.json')
    return contract


def pilot_ids(out):
    previous = (ROOT / 'reports/20261008_1706_extended_descriptor_design_pilot_audit.md').read_text()
    ledger = previous.split('## Appendix 2.')[1].split('## Appendix 3.')[0]
    original = sorted(set(re.findall(r'scn_[a-f0-9]{24}', ledger)))
    assert len(original) == 30
    evidence = read_json(out / 'phase_a.json')
    divergent = [r['scene_id'] for r in evidence['road_results'] if r['int_not_con'] or r['con_not_int']]
    q = read_json(S11 / 'descriptor_acceptance/accepted/qc.json')
    partial = [r['scene_id'] for r in q if r['raster']['lc_partial_cells'] or r['raster']['dem_partial_cells']]
    # The accepted population may have no partial support; fixtures then test it.
    ids = sorted(set(original + divergent[:4] + sorted(partial)[:2]))
    write_json(out / 'pilot_selection.json', {'original_30': original, 'additional_divergence': divergent[:4],
               'additional_partial_support': sorted(partial)[:2], 'population_partial_support_scenes': len(partial), 'ids': ids})
    return ids


def compute_shard(spec, ids, out):
    threads()
    start = time.monotonic()
    authenticate(spec)
    metrics = {'branch_id': spec['branch_id'], 'archive_bytes': Path(spec['path']).stat().st_size, 'selected_scenes': len(ids)}
    with tempfile.TemporaryDirectory(prefix='gx_extract_', dir=out) as tmp:
        directory = Path(tmp)
        with tarfile.open(spec['path'], 'r:') as tar:
            names = tar.getnames()
            assert len(names) == len(set(names))
            batch = tables(tar, ids)
            metrics['selected_arrow_bytes'] = sum(t.nbytes for t in batch.values())
            for name, table in batch.items():
                pq.write_table(table, directory / (name + '.parquet'))
            index = batch['raster_index'].to_pylist()
            assert sorted(r['scene_id'] for r in index) == ids
            raster = {}
            for r in index:
                assert r['xmax'] - r['xmin'] == r['ymax'] - r['ymin'] == 500
                assert r['lc_height'] == r['lc_width'] == 100 and r['dem_height'] == r['dem_width'] == 17
                assert r['lc_pixel_width_m'] == 5 and abs(r['dem_pixel_width_m'] - 500 / 17) < 1e-12
                assert r['row_order'] == 'north_to_south' and r['column_order'] == 'west_to_east'
                z = r['zarr_index']
                f = zarray(tar, 'landcover', 'class_fraction', z)
                w = zarray(tar, 'landcover', 'valid_support_ratio', z)
                h = zarray(tar, 'dem', 'raw_mean_m', z)
                dw = zarray(tar, 'dem', 'valid_support_ratio', z)
                assert f.shape == (22, 100, 100) and w.shape == (100, 100) and h.shape == dw.shape == (17, 17)
                assert np.array_equal(zarray(tar, 'landcover', 'valid_mask', z) > 0, w > 0)
                assert np.array_equal(zarray(tar, 'dem', 'valid_mask', z) > 0, dw > 0)
                raster[r['scene_id']] = {'scene_mean': dem_scene_mean(h, dw), 'lc': lc_neighbor_dissimilarity(f, w),
                    'lc_partial_cells': int(np.count_nonzero((w > 0) & (w < 1))),
                    'lc_zero_cells': int(np.count_nonzero(w == 0)), 'lc_support_sum': float(w.sum()),
                    'dem_partial_cells': int(np.count_nonzero((dw > 0) & (dw < 1))),
                    'dem_support_sum': float(dw.sum())}
        write_json(directory / 'selection.json', {'scene_ids': ids})
        write_json(directory / 'raster.json', raster)
        del batch
        gc.collect()
        env = {**os.environ, 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'ARROW_NUM_THREADS': '1'}
        subprocess.run(['Rscript', str(ROOT / 'scripts/geoext_worker.R'), str(directory), str(out / 'contract.json'), str(directory / 'vectors.json')],
                       cwd=ROOT, env=env, check=True)
        rows = read_json(directory / 'vectors.json')
        assert [r['scene_id'] for r in rows] == ids
        for row in rows:
            rr = raster[row['scene_id']]
            row['descriptors']['geoext_v1.landcover_neighbor_dissimilarity'] = rr.pop('lc')
            row['qc']['raster'] = rr
    metrics['wall_s'] = time.monotonic() - start
    metrics['python_peak_rss_mib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    metrics['child_peak_rss_mib'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    assert max(metrics['python_peak_rss_mib'], metrics['child_peak_rss_mib']) < 4096, '4GiB per-process resource budget'
    return rows, metrics


def write_products(directory, records, contract):
    records.sort(key=lambda r: r['scene_id'])
    assert len({r['scene_id'] for r in records}) == len(records)
    columns = sorted(records[0]['descriptors'])
    assert all(sorted(r['descriptors']) == columns for r in records)
    value_columns = {'scene_id': pa.array([r['scene_id'] for r in records])}
    supports = []
    for k in columns:
        is_composition = k == 'geoext_v1.poi_l3_composition' or '.entity_landcover_composition.' in k
        value_columns[k] = pa.array([r['descriptors'][k]['value'] for r in records], type=pa.list_(pa.float64()) if is_composition else pa.float64())
        for r in records:
            d = r['descriptors'][k]
            assert d['total_count'] >= d['valid_count'] >= 0
            assert (d['value'] is None) == (d['null_reason'] is not None)
            supports.append({'scene_id': r['scene_id'], 'descriptor': k, 'valid': d['value'] is not None,
                             **{n: d[n] for n in ['total_count', 'valid_count', 'null_reason', 'numerator', 'denominator']}})
    pq.write_table(pa.table(value_columns), directory / 'descriptors.parquet', compression='zstd')
    pq.write_table(pa.Table.from_pylist(supports), directory / 'validity_support.parquet', compression='zstd')
    write_json(directory / 'dictionary.json', {'namespace': 'geoext_v1', 'families': contract['core_families'], 'columns': columns,
                                             'channels': contract['channels'], 'L3_order': contract['poi_vocabularies'][2]})
    # Nested QC has scientific numerator/population/support controls; original 22 untouched.
    write_json(directory / 'scene_qc.json', records)
    return columns


def correlation(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 3 or len(np.unique(a[mask])) < 2 or len(np.unique(b[mask])) < 2:
        return {'n': int(mask.sum()), 'rho': None}
    return {'n': int(mask.sum()), 'rho': float(spearmanr(a[mask], b[mask]).statistic)}


def population_qc(directory, records):
    old = pq.read_table(S11 / 'descriptor_acceptance/accepted/descriptors.parquet').to_pandas().set_index('scene_id')
    ids = [r['scene_id'] for r in records]
    old = old.loc[ids]
    controls = {k: np.array([r['qc'][k] for r in records], float) for k in ['N', 'B', 'R', 'P', 'Pout', 'Pin', 'E']}
    for t in ['B', 'R']:
        controls[t + '_clipped_fraction'] = np.array([r['qc'][t + '_clipped'] / r['qc'][t] if r['qc'][t] else np.nan for r in records])
    scalar = {}; stats = {}; rare = {}
    for k in records[0]['descriptors']:
        values = [r['descriptors'][k]['value'] for r in records]
        defined = [v for v in values if v is not None]
        is_vec = k == 'geoext_v1.poi_l3_composition' or '.entity_landcover_composition.' in k
        summary = {'valid': len(defined), 'null': len(records) - len(defined),
                   'null_reasons': dict(Counter(r['descriptors'][k]['null_reason'] for r in records if r['descriptors'][k]['value'] is None)),
                   'support_quantiles': np.quantile([r['descriptors'][k]['valid_count'] for r in records], [0,.25,.5,.75,1]).tolist()}
        if not is_vec:
            x = np.array([np.nan if v is None else v for v in values], float); scalar[k] = x
            summary.update({'distinct': len(set(defined)), 'variance': float(np.var(defined)) if defined else None,
                'quantiles': np.quantile(defined, [0,.01,.05,.25,.5,.75,.95,.99,1]).tolist() if defined else None,
                'zero_count': sum(v == 0 for v in defined), 'count_clip_correlations': {n: correlation(x, y) for n, y in controls.items()},
                'original_scalar_correlations': {c: correlation(x, old[c].to_numpy()) for c in old.columns if c not in ['relation_composition','building_use_composition','building_structure_composition','road_type_composition','road_hierarchy_composition','poi_l2_composition','landcover_composition']},
                'sparse_N_le20': {'n': int(sum(r['qc']['N'] <= 20 and v is not None for r,v in zip(records, values))), 'zero': int(sum(r['qc']['N'] <= 20 and v is not None and v == 0 for r,v in zip(records, values)))}})
        else:
            arr = np.array(defined); width = 358 if k.endswith('poi_l3_composition') else 22
            assert not defined or arr.shape[1] == width
            summary.update({'width': width, 'distinct_profiles': len({tuple(v) for v in defined}),
                'mean_profile': arr.mean(axis=0).tolist() if defined else None,
                'coordinate_variance': arr.var(axis=0).tolist() if defined else None})
            # Profile comparisons to original compositions use a meaningful scalar
            # reduction (entropy / cross-scale L1 distance), explicitly QC-only.
            ent = np.array([np.nan if v is None else -sum(z*np.log(z) for z in v if z>0) for v in values])
            summary['entropy_count_correlations_QC_only'] = {n: correlation(ent, y) for n,y in controls.items()}
            old_key = 'poi_l2_composition' if k.endswith('poi_l3_composition') else 'landcover_composition'
            old_ent = np.array([np.nan if v is None else -sum(z*np.log(z) for z in v if z>0) for v in old[old_key]])
            summary['entropy_original_composition_correlation_QC_only'] = correlation(ent, old_ent)
        stats[k] = summary
    pairs = [{'a': a, 'b': b, **correlation(scalar[a], scalar[b])} for i,a in enumerate(sorted(scalar)) for b in sorted(scalar)[i+1:]]
    l3_counts = np.sum([r['qc']['poi_L3_counts'] for r in records], axis=0)
    rare = {'L3_total_counts': l3_counts.tolist(), 'L3_scene_support': [sum(r['qc']['poi_L3_counts'][i]>0 for r in records) for i in range(358)],
        'L1_L6_support': [{key: sum(r['qc']['poi_path_support'][k][key] for r in records) for key in ['known','missing','unknown']} for k in range(6)]}
    write_json(directory / 'population_qc.json', {'scene_count': len(records), 'descriptors': stats, 'scalar_redundancy': pairs,
        'semantic_support': rare, 'INT_CON_divergence_scenes': sum(r['qc']['INT_R_R_without_CON']+r['qc']['CON_R_R_without_INT']>0 for r in records),
        'INT_without_CON_pairs': sum(r['qc']['INT_R_R_without_CON'] for r in records),
        'CON_without_INT_pairs': sum(r['qc']['CON_R_R_without_INT'] for r in records),
        'GFA_known_buildings': sum(r['qc']['gfa_known'] for r in records),
        'GFA_total_buildings': sum(r['qc']['B'] for r in records),
        'classification':'retain all frozen values; high redundancy/low support flags affect interpretation, not computation; no embedding criteria'})


def run(out, mode):
    contract = frozen(out)
    if mode == 'accept':
        from geoext_verify import accept
        return accept(out)
    ids = pilot_ids(out) if mode == 'pilot' else plan()['scene_ids']
    if mode == 'produce':
        receipt = read_json(out / 'pilot/receipt.json')
        assert receipt['status'] == 'PASS' and receipt['source_pins'] == source_pins()
        assert receipt['contract_sha256'] == sha(out / 'contract.json')
    dest = out / ('pilot' if mode == 'pilot' else 'production')
    assert not dest.exists(), 'refuse to overwrite an existing computation'
    dest.mkdir()
    results = []; metrics = []; start = time.monotonic()
    for spec in plan()['shards']:
        selected = sorted(set(spec['scene_ids']) & set(ids))
        if not selected: continue
        rows, metric = compute_shard(spec, selected, out)
        results.extend(rows); metrics.append(metric)
        print(mode, spec['branch_id'], len(results), 'scenes', round(metric['wall_s'],2), 's', flush=True)
    results.sort(key=lambda r:r['scene_id'])
    assert [r['scene_id'] for r in results] == ids
    columns = write_products(dest, results, contract)
    population_qc(dest, results)
    write_json(dest / 'resources.json', {'workers':1, 'internal_threads':1, 'memory_budget_mib_per_process':4096,
        'shards':metrics,'wall_s':time.monotonic()-start})
    write_json(dest / 'manifest.json', {'namespace':'geoext_v1','scene_count':len(ids), 'scene_ids':ids,
        'contract_sha256':sha(out/'contract.json'),'source_pins':source_pins(),
        'parents':read_json(out/'baseline.json')['parents'], 'P3_shards':[s for s in plan()['shards'] if set(s['scene_ids'])&set(ids)],
        'payload_hashes':{p.name:sha(p) for p in sorted(dest.iterdir()) if p.is_file()},'columns':columns})
    if mode == 'pilot':
        from geoext_verify import verify, sampled_recompute
        verify(out, dest)
        sampled_recompute(out, dest, ids)
        # Repeated independent reader/producer execution: exact normalized records.
        repeated=[]
        for spec in plan()['shards']:
            selected=sorted(set(spec['scene_ids'])&set(ids))
            if selected: repeated.extend(compute_shard(spec,selected,out)[0])
        assert sorted(repeated,key=lambda r:r['scene_id']) == results, 'non-deterministic pilot'
        write_json(dest/'receipt.json', {'status':'PASS','scene_count':len(ids),'contract_sha256':sha(out/'contract.json'),
            'source_pins':source_pins(),'independent_recomputation':'all pilot scenes','repeat_exact':True})
    return dest / 'manifest.json'


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['pilot','produce','accept']);parser.add_argument('root',type=Path)
    args=parser.parse_args()
    try:
        print(run(args.root,args.mode))
    except Exception as exc:
        write_json(args.root/('failure_'+args.mode+'_'+str(time.time_ns())+'.json'),{'stage':args.mode,'error':repr(exc),'status':'FAIL'})
        raise
