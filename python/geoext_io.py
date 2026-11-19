"""GeoExt V1 authenticated P3 transport; no encoder or alignment imports.

Current dissertation scene construction / raster observation contracts. Python
retains the existing Arrow/tar/Zarr transport; scientific vector functions are R.
"""
import gc
import hashlib
import json
import os
import subprocess
import tarfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from numcodecs import Blosc
from numcodecs import blosc

ROOT = Path(__file__).resolve().parents[1]
S11 = Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e')
S12 = Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s12_recovery/3c86147cd5c73e4047453653')
BASE = Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/geoext_v1')


def read_json(p):
    return json.loads(Path(p).read_text())


def write_json(p, value):
    Path(p).write_text(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                indent=2, allow_nan=False) + '\n')


def sha(p):
    p = Path(p)
    h = hashlib.sha256()
    if p.is_symlink():
        return hashlib.sha256(os.readlink(p).encode()).hexdigest()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''):
            h.update(b)
    return h.hexdigest()


def inventory(root, content=False):
    result = {}
    for base, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != '.git']
        for name in files:
            p = Path(base) / name
            s = p.lstat()
            row = {'size': s.st_size, 'mtime_ns': s.st_mtime_ns}
            if content:
                row['sha256'] = sha(p)
            result[str(p.relative_to(root))] = row
    return result


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True,
        env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}).strip()


def plan():
    p = read_json(S11 / 'descriptor_plan/plan/plan.json')
    assert p['scene_ids'] == sorted(set(p['scene_ids'])) and len(p['scene_ids']) == 9000
    assert sorted(s for a in p['shards'] for s in a['scene_ids']) == p['scene_ids']
    return p


def categories():
    lock = read_json(ROOT / 'config/s11_representation_analysis.lock.json')
    return read_json(lock['parents']['categories']['path'])['entries']


def vocabulary(level):
    return [r['category_key'] for r in sorted(
        (r for r in categories() if r['attribute'] == f'CLASS_L{level}'),
        key=lambda r: (int(r['source_order']), r['category_key'].encode()))]


def threads():
    pa.set_cpu_count(1)
    pa.set_io_thread_count(1)
    blosc.set_nthreads(1)


TABLES = {
    'nodes': ('relations/relation_node_index.parquet', ['local_entity_id', 'entity_type', 'source_entity_id']),
    'edges': ('relations/relation_edges.parquet', ['source_local_entity_id', 'destination_local_entity_id', 'relation_mask']),
    'B': ('vector/building_observed.parquet', ['local_entity_id', 'is_clipped', 'A14', 'A14_is_unavailable', 'source_area_m2', 'observed_area_m2', 'observed_gross_floor_area_m2']),
    'R': ('vector/road_observed.parquet', ['local_entity_id', 'is_clipped', 'F_NODE', 'T_NODE', 'source_f_node_endpoint_retained', 'source_t_node_endpoint_retained']),
    'P': ('vector/poi_observed.parquet', ['local_entity_id'] + [f'CLASS_L{k}_{field}' for k in range(1, 7) for field in ['CODE', 'STATE']]),
    'context': ('raster/object_raster_context.parquet', ['local_entity_id', 'entity_type', 'lc_valid_support_ratio', 'dem_valid_support_ratio', 'dem_mean_m', 'dem_sd_m'] + [f'lc_fraction_{i:02d}' for i in range(1, 23)]),
    'raster_index': ('raster/scene_raster_index.parquet', ['zarr_index', 'xmin', 'xmax', 'ymin', 'ymax', 'lc_height', 'lc_width', 'dem_height', 'dem_width', 'lc_pixel_width_m', 'dem_pixel_width_m', 'row_order', 'column_order']),
    'statistics': ('relations/scene_relation_statistics.parquet', ['node_count', 'building_count', 'road_count', 'poi_count', 'contained_poi_count', 'ordered_pair_count', 'sn_edge_count', 'cnt_edge_count', 'wit_edge_count', 'int_edge_count', 'con_edge_count'])
}


def table(tar, member, columns=None, ids=None):
    cols = None if columns is None else ['scene_id', 'split', *columns]
    result = pq.read_table(pa.BufferReader(tar.extractfile(member).read()), columns=cols)
    if ids is not None:
        result = result.filter(pc.is_in(result['scene_id'], value_set=pa.array(ids)))
        assert all(x == 'evaluation' for x in result['split'].to_pylist())
    return result


def tables(tar, ids):
    return {k: table(tar, name, cols, ids) for k, (name, cols) in TABLES.items()}


def zarray(tar, group, array, index):
    """Read the existing v2 one-scene chunk directly, without extracted stores."""
    prefix = f'raster/scene_{group}.zarr/{array}'
    meta = json.loads(tar.extractfile(prefix + '/.zarray').read())
    assert meta['zarr_format'] == 2 and meta['chunks'][0] == 1
    assert meta['filters'] is None and meta['order'] == 'C'
    assert meta['chunks'][1:] == meta['shape'][1:]
    chunk = '.'.join([str(index)] + ['0'] * (len(meta['shape']) - 1))
    assert meta['compressor']['id'] == 'blosc'
    codec = Blosc(**{k: v for k, v in meta['compressor'].items() if k != 'id'})
    raw = codec.decode(tar.extractfile(prefix + '/' + chunk).read())
    return np.frombuffer(raw, dtype=meta['dtype']).reshape(meta['chunks'])[0].astype(np.float64)


def authenticate(spec):
    assert sha(spec['path']) == spec['sha256'], 'P3 archive fingerprint'


def baseline(out):
    ds = ROOT.parent / 'dhnyu-masters-dissertation'
    lock = read_json(ROOT / 'config/s11_representation_analysis.lock.json')
    ex = read_json(ROOT / 'config/s11_execution.json')
    s10 = Path(lock['parents']['gallery']['path']).parent
    tracked = git(ROOT, 'ls-files').splitlines()
    value = {'fuse_head': git(ROOT, 'rev-parse', 'HEAD'), 'fuse_branch': git(ROOT, 'branch', '--show-current'),
        'dissertation_head': git(ds, 'rev-parse', 'HEAD'), 'dissertation_branch': git(ds, 'branch', '--show-current'),
        'dissertation': inventory(ds, True), 'tracked': {p: sha(ROOT / p) for p in tracked},
        'recolor_sha256': sha(ROOT / 'scripts/recolor_s11_balanced_scenes.py'),
        'artifact_metadata': {str(r): inventory(r) for r in [s10, S11, S12]}, 'parents': {}}
    for pin in [*lock['parents'].values(), *ex['p3_pins'].values()]:
        assert sha(pin['path']) == pin['sha256']
        value['parents'][pin['path']] = pin['sha256']
    for p in [S11 / 'descriptor_acceptance/accepted' / n for n in ['descriptors.parquet', 'dictionary.json', 'qc.json', 'validity.parquet']] + [S11 / 'descriptor_plan/plan/plan.json', S12 / 'receipt.json']:
        value['parents'][str(p)] = sha(p)
    assert not (Path(out) / 'baseline.json').exists()
    write_json(Path(out) / 'baseline.json', value)
    return value
