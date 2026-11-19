#!/usr/bin/env python3
"""Bounded pre-contract investigation, independent of learned embeddings."""
import hashlib
import json
import sys
import tarfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from geoext_io import *


def run(out):
    threads()
    q = read_json(S11 / 'descriptor_acceptance/accepted/qc.json')
    def take(rows, label, n):
        return sorted(rows, key=lambda r: hashlib.sha256(
            ('geoext-phase-a-v1|' + label + '|' + r['scene_id']).encode()).hexdigest())[:n]
    rich = [r for r in q if r['counts']['road_count'] >= 60]
    gap = [r for r in q if r['counts']['road_count'] >= 20 and
           r['counts']['int_edge_count'] > r['counts']['con_edge_count'] and r['counts']['building_count'] <= 30]
    road_only = [r for r in q if r['counts']['road_count'] >= 3 and
                 r['counts']['building_count'] == r['counts']['poi_count'] == 0]
    ids = sorted({r['scene_id'] for r in take(rich, 'road-rich', 16) +
                  take(gap, 'small-B-intersection-surplus', 8) + take(road_only, 'road-only', 4)})
    results = []
    for spec in plan()['shards']:
        selected = sorted(set(ids) & set(spec['scene_ids']))
        if not selected:
            continue
        authenticate(spec)
        with tarfile.open(spec['path']) as t:
            e = table(t, TABLES['edges'][0], TABLES['edges'][1] + ['source_entity_type', 'destination_entity_type', 'shared_original_node_id'], selected).to_pandas()
            roads = table(t, TABLES['R'][0], TABLES['R'][1], selected).to_pandas()
            for sid in selected:
                x = e[(e.scene_id == sid) & (e.source_entity_type == 'R') &
                      (e.destination_entity_type == 'R') & (e.source_local_entity_id < e.destination_local_entity_id)]
                inter = (x.relation_mask & 8) != 0
                con = (x.relation_mask & 16) != 0
                r = roads[roads.scene_id == sid].set_index('local_entity_id')
                witnesses = []
                for edge in x[inter != con].to_dict('records')[:8]:
                    a, b = r.loc[edge['source_local_entity_id']], r.loc[edge['destination_local_entity_id']]
                    shared = sorted(set([str(a.F_NODE), str(a.T_NODE)]) & set([str(b.F_NODE), str(b.T_NODE)]))
                    witnesses.append({'a': int(a.name), 'b': int(b.name), 'mask': int(edge['relation_mask']),
                        'a_clipped': bool(a.is_clipped), 'b_clipped': bool(b.is_clipped),
                        'shared_source_endpoint_ids': shared, 'cached_shared_node': edge['shared_original_node_id']})
                results.append({'scene_id': sid, 'n_R': len(r), 'int_RR': int(inter.sum()),
                    'con_RR': int(con.sum()), 'int_not_con': int((inter & ~con).sum()),
                    'con_not_int': int((con & ~inter).sum()), 'road_clipped_count': int(r.is_clipped.sum()),
                    'witnesses': witnesses})
        print('road investigation', spec['branch_id'], len(selected), flush=True)
    lock = read_json(ROOT / 'config/s11_representation_analysis.lock.json')
    gallery = read_json(lock['parents']['gallery']['path'])['body']['rows']
    assert sorted(r['scene_id'] for r in gallery) == plan()['scene_ids']
    centers = np.array([[r['center_x'], r['center_y']] for r in gallery])
    block = np.floor(centers / 2000).astype(int)
    keys = [f'{x}:{y}' for x, y in block]
    fold = np.array([int(hashlib.sha256(('geoext-probe-block-v1|' + k).encode()).hexdigest(), 16) % 5 for k in keys])
    diagnostics = []
    for f in range(5):
        test = np.flatnonzero(fold == f)
        train = np.flatnonzero(fold != f)
        delta = np.abs(centers[train, None, :] - centers[None, test, :])
        distances = np.sqrt(np.square(np.maximum(delta - 500, 0)).sum(axis=2)).min(axis=1)
        diagnostics.append({'fold': f, 'test_scenes': len(test),
            'test_blocks': len({keys[i] for i in test}), 'prepurge_train': len(train),
            'train_after_full_footprint_purge': int((distances > 0).sum()),
            'train_after_250m_buffer': int((distances > 250).sum()),
            'train_after_500m_buffer': int((distances > 500).sum())})
    value = {'scope': 'exploratory bounded graph evidence, no embeddings', 'sample_scene_ids': ids,
        'strata_populations': {'road_rich': len(rich), 'small_B_surplus': len(gap), 'road_only': len(road_only)},
        'road_results': sorted(results, key=lambda r: r['scene_id']),
        'divergent_scenes': sum(r['int_not_con'] + r['con_not_int'] > 0 for r in results),
        'grade_separation_identity': 'not identifiable from these geometry/network columns; no bridge/tunnel inference',
        'spatial_blocks': {'crs': 5186, 'origin_m': [0, 0], 'size_m': 2000, 'blocks': len(set(keys)),
            'folds': diagnostics, 'status': 'PROVISIONAL: encoder pretraining not spatially held out; nested target-specific support unvalidated'}}
    write_json(Path(out) / 'phase_a.json', value)
    print(json.dumps({k: value[k] for k in ['divergent_scenes', 'strata_populations', 'spatial_blocks']}, indent=2))


if __name__ == '__main__':
    run(sys.argv[1])
