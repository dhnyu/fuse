#!/usr/bin/env python3
"""Presentation-only recoloring of the frozen 12-scene SVG.

Thesis: sections/chapters/results/04-representation-analysis.typ,
sec:representation-space-structure, fig:representation-and-scene-illustration.
No equation or scientific computation changes: only LC display opacity.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

NS = '{http://www.w3.org/2000/svg}'
ET.register_namespace('', NS[1:-1])
ET.register_namespace('xlink', 'http://www.w3.org/1999/xlink')
BASE = Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_visualization_only')
SOURCE = BASE / '20260924_0102_main_umap_ai_lcdem_balanced_selection'
STEM = 'main_umap_ai_lc_dem_vivid'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        raise FileExistsError(out)
    before = {p: sha(p) for p in SOURCE.iterdir() if p.is_file()}
    original = ET.parse(SOURCE / 'main_umap_ai_lc_dem_v4.svg')
    doc = copy.deepcopy(original)
    scenes = doc.getroot().findall(NS + 'svg')
    assert len(scenes) == 12
    for scene in scenes:
        layers = scene.findall(NS + 'image')
        assert len(layers) == 2 and layers[1].get('opacity') == '0.5'
        layers[1].set('opacity', '0.95')
    # Exact XML comparison after reverting the sole permitted presentation edit.
    reverted = copy.deepcopy(doc)
    for scene in reverted.getroot().findall(NS + 'svg'):
        scene.findall(NS + 'image')[1].set('opacity', '0.5')
    assert ET.tostring(reverted.getroot()) == ET.tostring(original.getroot())
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.staging_vivid_', dir=out.parent) as tmp:
        stage = Path(tmp)
        svg = stage / (STEM + '.svg')
        doc.write(svg, encoding='utf-8', xml_declaration=True)
        subprocess.run(['rsvg-convert', '--format=pdf', '--output', str(stage / (STEM + '.pdf')), str(svg)], check=True)
        for name, flags in [(STEM, ['-r', '300']), ('preview', ['-scale-to', '1800'])]:
            subprocess.run(['pdftoppm', '-singlefile', '-png', *flags, str(stage / (STEM + '.pdf')), str(stage / name)], check=True)
        shutil.copyfile(SOURCE / 'scene_selection.csv', stage / 'scene_selection.csv')
        metadata = json.loads((SOURCE / 'figure_metadata.json').read_text())
        metadata.update(source_figure=str(SOURCE / 'main_umap_ai_lc_dem_v4.svg'),
                        source_figure_sha256=before[SOURCE / 'main_umap_ai_lc_dem_v4.svg'],
                        layer_order=['DEM hillshade', 'LC opacity 0.95', 'buildings', 'roads', 'POIs'],
                        presentation_change={'landcover_opacity': {'before': 0.5, 'after': 0.95},
                                             'reference_url': 'https://technologies-ata-neither-periodic.trycloudflare.com/',
                                             'reference_match': 'Same official LC palette; stronger opacity. Not an exact Composite C reproduction: original raw-metre DEM and vector style retained.'})
        (stage / 'figure_metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
        assert all(sha(p) == h for p, h in before.items())
        assert sha(stage / 'scene_selection.csv') == before[SOURCE / 'scene_selection.csv']
        for name in [STEM + '.svg', STEM + '.pdf', STEM + '.png', 'preview.png']:
            assert (stage / name).stat().st_size > 1000
        validation = {'status': 'PASS', 'scene_count': 12,
                      'only_12_lc_opacity_attributes_changed': True,
                      'original_files_sha256_unchanged': True,
                      'selection_csv_bytes_unchanged': True,
                      'all_geometry_UMAP_rasters_layout_text_unchanged': True,
                      'source_script_sha256': sha(Path(__file__)),
                      'payload_sha256': {p.name: sha(p) for p in stage.iterdir() if p.is_file()}}
        (stage / 'validation.json').write_text(json.dumps(validation, indent=2) + '\n')
        # Publish only after rendering and preservation checks pass.
        stage.rename(out)
    print(out)


if __name__ == '__main__':
    main()
