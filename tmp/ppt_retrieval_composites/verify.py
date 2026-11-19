"""Independent numeric, on-screen text, image and checksum verification."""
from pathlib import Path
import hashlib, json, math
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
from threadpoolctl import threadpool_limits

out = Path(__file__).resolve().parent
meta = json.loads((out/'selection_metadata.json').read_text())
ep = Path(meta['model']['embedding_path'])
em = json.loads(ep.read_text())
ids = em['body']['scene_ids']
X = np.load(ep.parent/'vectors.npy', allow_pickle=False)
errors, outputs = [], {}
with sync_playwright() as pw, threadpool_limits(limits=1):
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'])
    page = browser.new_page(viewport={'width':2560, 'height':1440})
    for group in meta['selections']:
        qi = ids.index(group['query_scene_id'])
        z = X @ X[qi]
        page.goto((out/f'query_{ids[qi]}_composite.html').as_uri())
        page.evaluate('document.fonts.ready')
        for k, r in enumerate(group['panels']):
            j = ids.index(r['scene_id'])
            # True double-precision cosine independently verifies stored float32 GEMV.
            x, y = X[qi].astype('float64'), X[j].astype('float64')
            cosine = float(np.dot(x,y)/(np.linalg.norm(x)*np.linalg.norm(y)))
            errors.append(abs(cosine-r['similarity']))
            assert errors[-1] < 1e-6
            d = math.dist(group['panels'][0]['center_epsg5186'], r['center_epsg5186'])
            assert abs(d-r['distance_m']) < 1e-9
            assert r['similarity_display'] == f'{r["similarity"]:.4f}'
            assert r['distance_display'] == (f'{d:.0f} m' if d < 1000 else f'{d/1000:.2f} km')
            el = page.locator('.card').nth(k)
            assert el.get_attribute('data-scene') == r['scene_id']
            assert el.locator('.role').inner_text() == r['role']
            assert el.locator('.scene-id').inner_text() == r['scene_id']
            assert el.locator('.location').inner_text() == r['location']
            assert el.locator('.metrics strong').all_inner_texts() == [r['similarity_display'], r['distance_display']]
            if 3 <= k <= 5:
                # Independent full candidate scan, with distances from accepted gallery.
                gallery = json.loads((ep.parents[2]/'gallery_manifest.json').read_text())['body']['rows']
                C = np.array([[x['center_x'],x['center_y']] for x in gallery])
                eligible = [i for i in range(len(ids)) if i != qi and math.dist(C[i],C[qi]) >= 2000]
                eligible.sort(key=lambda i:(-float(z[i]),ids[i]))
                target = float(z[eligible[0]]) + (k-2)*(float(z[eligible[-1]])-float(z[eligible[0]]))/4
                best = min(range(len(eligible)),key=lambda ii:(abs(float(z[eligible[ii]])-target),ii))
                assert j == eligible[best] and r['rank'] == best+1
                assert r['target_similarity'] == target
            if k == 6:
                assert r['rank'] == group['nonlocal_candidate_count']
        p = Path(group['output'])
        with Image.open(p) as im:
            assert im.size == (5120,2880)
            im.verify()
        outputs[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    browser.close()
for p, expected in meta['source_sha256'].items():
    assert hashlib.sha256(Path(p).read_bytes()).hexdigest() == expected
result = dict(status='PASS', panels=14, actual_dom_metadata_exact=True,
              distance_math_dist_tolerance_m=1e-9, max_float64_cosine_error=max(errors),
              output_sha256=outputs, sources_unchanged=True)
(out/'independent_validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
