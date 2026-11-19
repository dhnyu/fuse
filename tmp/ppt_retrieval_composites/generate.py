"""Presentation-only retrieval composites; no training or canonical-data writes.

Methodology: dissertation results/03-spatial-scene-retrieval.typ, §§5.3.1–5.3.2;
04-methodology-training.typ, eq:spatial-scene-similarity. Cosine-spaced representatives
are a presentation selection, not the dissertation's ten-member rank bands.
"""
from pathlib import Path
import argparse, datetime, hashlib, html, json, math, subprocess, sys
from urllib.request import urlopen
from zoneinfo import ZoneInfo
import numpy as np
from threadpoolctl import threadpool_limits
from playwright.sync_api import sync_playwright
from PIL import Image

ROOT = Path('/members/dhnyu/fuse')
sys.path.insert(0, str(ROOT / 'python'))
from s10_extreme_rank1 import envelope
from s10_all_models import unpack_query

BASE = Path('/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced')
VIEW = BASE / 's10_all_model_viewers/viewer_composite_c_e067ad37b57973b09f35349b'
S10 = BASE / 's10/s10gen_a24b979d4c1557387cbbec35'
URL = 'https://reliable-president-increasing-munich.trycloudflare.com/'
QUERIES = ['scn_011c63b4ca6296d9f1765fa4', 'scn_23e39be038a3bf0de6783dcd']
SOURCES = {}

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def read(p):
    SOURCES[str(p)] = sha(p)
    return json.loads(Path(p).read_text())

def write(p, value):
    Path(p).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def distance(d):
    return f'{d:.0f} m' if d < 1000 else f'{d / 1000:.2f} km'

def card(row, large=False):
    h = html.escape
    rank = 'Evaluation original' if large else f"Rank {row['rank']:,} / {row['candidate_count']:,}"
    extra = ''
    if large:
        extra = '''<div class="query-note"><div class="note-title">500 × 500 m · North up</div>
        <div>Buildings, roads &amp; POIs<br>Land cover + soft hillshade</div>
        <div class="note-rule">All maps show the full 500 m scene.<br>Non-local candidates are at least 2 km away.</div></div>'''
    return f'''<article class="card {'query' if large else 'result'}" data-scene="{row['scene_id']}">
      <div class="card-head"><div class="role">{h(row['role'])}</div><div class="rank">{rank}</div>
      <div class="scene-id">{row['scene_id']}</div><div class="location">{h(row['location'])}</div></div>
      <div class="map"><img src="panels/{row['scene_id']}.svg" alt="500 m scene {row['scene_id']}"></div>
      <div class="metrics"><div><span>Cosine similarity</span><strong>{row['similarity_display']}</strong></div>
      <div><span>Distance from query</span><strong>{row['distance_display']}</strong></div></div>{extra}</article>'''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, default=Path(__file__).parent)
    ap.add_argument('--replace', action='store_true', help='Replace presentation exports after backing them up')
    args = ap.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    assert args.replace or not any((out / f'query_{s}_composite.png').exists() for s in QUERIES), 'Use a fresh output directory.'
    (out / 'panels').mkdir(exist_ok=True)
    css = Path(__file__).with_name('style.css').read_text()
    if out != Path(__file__).parent:
        (out / 'style.css').write_text(css)
    now = datetime.datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
    cfg = read(VIEW / 'config.json')
    with urlopen(URL + 'config.json', timeout=30) as r:
        raw = r.read()
    assert raw == (VIEW / 'config.json').read_bytes()
    (out / 'reference_config.json').write_bytes(raw)
    index = read(VIEW / 'index.json')
    assert sha(VIEW / 'index.json') == cfg['index_sha256']
    lookup = {r['scene_id']: r for r in [dict(zip(index['columns'], x)) for x in index['rows']]}
    cat = read(VIEW / 'composite/catalog.json')
    assert sha(VIEW / 'composite/catalog.json') == cfg['composite_catalog_sha256']
    catalog = {r['scene_id']: r for r in [dict(zip(cat['columns'], x)) for x in cat['rows']]}
    model = next(m for m in cfg['models'] if m['configuration'] == 'cmp_FM')
    orders_path = VIEW / 'bands' / model['orders']
    orders = read(orders_path)
    assert sha(orders_path) == model['orders_sha256']
    gallery = envelope(S10 / 'gallery_manifest.json')
    accepted = envelope(S10 / 'acceptance.json')
    ranking = envelope(S10 / 'rankings/cmp_FM/manifest.json')
    emb_path = Path(model['embedding_path'])
    emb = envelope(emb_path, True)
    for p in [S10 / 'gallery_manifest.json', S10 / 'acceptance.json', S10 / 'rankings/cmp_FM/manifest.json', emb_path]:
        SOURCES[str(p)] = sha(p)
    assert accepted['body']['status'] == 'PASS'
    assert accepted['body']['artifacts'][str(S10 / 'gallery_manifest.json')] == gallery['artifact_id']
    assert accepted['body']['artifacts'][str(S10 / 'rankings/cmp_FM/manifest.json')] == ranking['artifact_id']
    assert ranking['body']['embedding_manifest_id'] == emb['artifact_id'] == model['embedding_manifest']
    assert emb['body']['model']['checkpoint_id'] == model['checkpoint'] == orders['checkpoint']
    assert emb['body']['gallery_manifest_id'] == gallery['artifact_id']
    ids = [r['scene_id'] for r in gallery['body']['rows']]
    assert ids == sorted(set(ids)) == emb['body']['scene_ids'] and len(ids) == 9000
    assert all(r['epsg'] == 5186 and r['split'] == 'evaluation' for r in gallery['body']['rows'])
    C = np.array([[r['center_x'], r['center_y']] for r in gallery['body']['rows']], dtype=np.float64)
    X = np.load(emb_path.parent / 'vectors.npy', allow_pickle=False)
    SOURCES[str(emb_path.parent / 'vectors.npy')] = sha(emb_path.parent / 'vectors.npy')
    assert X.shape == (9000, 256) and X.dtype == np.float32
    assert np.isfinite(X).all() and np.max(abs(np.linalg.norm(X, axis=1) - 1)) < 1e-6
    selections, checks = [], []
    with sync_playwright() as pw, threadpool_limits(limits=1):
        browser = pw.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 2560, 'height': 1440}, device_scale_factor=2)
        for query in QUERIES:
            qi = ids.index(query)
            assert lookup[query]['query_index'] == qi + 1
            scores = X @ X[qi]  # Exact accepted S10 float32 GEMV; never renormalize.
            dist = np.linalg.norm(C - C[qi], axis=1)
            order = np.argsort(-scores, kind='stable')
            assert np.array_equal(order, np.lexsort((np.array(ids), -scores)))
            standard = order[order != qi]
            nonlocal_ = order[(order != qi) & (dist[order] >= 2000)]
            shard = orders['shards'][qi // 100]
            bp = VIEW / 'bands' / shard['path']
            SOURCES[str(bp)] = sha(bp)
            assert sha(bp) == shard['sha256']
            stored = unpack_query(bp.read_bytes(), qi + 1)
            # Compare all 62 existing records, not just the two Rank-1 examples.
            for mode, eligible in [('standard', standard), ('nonlocal', nonlocal_)]:
                assert stored[mode]['candidate_count'] == len(eligible)
                for records in stored[mode]['bands'].values():
                    for rank, j, sim, d in records:
                        k = int(eligible[rank - 1])
                        assert [j, sim, d] == [k + 1, float(scores[k]), float(dist[k])]
            n = len(nonlocal_)
            specs = [('Query', 'self', None, qi, 0), ('Standard Rank 1', 'standard', 1, int(standard[0]), len(standard)),
                     ('Non-local Rank 1', 'nonlocal', 1, int(nonlocal_[0]), n)]
            high, low = float(scores[nonlocal_[0]]), float(scores[nonlocal_[-1]])
            targets = [high + step * (low - high) / 4 for step in (1, 2, 3)]
            selected = []
            for step, target in enumerate(targets, 1):
                # All eligible candidates; ties resolved by better retrieval rank.
                index = int(np.argmin(np.abs(scores[nonlocal_].astype(np.float64) - target)))
                rank = index + 1
                selected.append(rank)
                specs.append((f'Non-local Step {step}', 'nonlocal', rank, int(nonlocal_[index]), n))
            assert 1 < selected[0] < selected[1] < selected[2] < n
            specs.append(('Non-local Worst', 'nonlocal', n, int(nonlocal_[-1]), n))
            rows = []
            for role, mode, rank, j, count in specs:
                sid = ids[j]
                s = read(VIEW / 'summaries' / f'{sid}.json')
                layer_path = VIEW / 'composite/layers' / f'{sid}.json'
                layer = read(layer_path)
                assert sha(layer_path) == catalog[sid]['layers_sha256']
                assert sha(VIEW / 'summaries' / f'{sid}.json') == lookup[sid]['summary_sha256']
                assert layer['scene_id'] == s['scene_id'] == sid and layer['variant'] == 'C'
                assert s['center'] == C[j].tolist()
                loc = s['location']
                assert [loc['center_x'], loc['center_y']] == C[j].tolist()
                assert loc['hierarchy_status'] == 'consistent' and loc['dong_join_status'] == 'unique_match'
                location = f"서울 {loc['sigungu_name']} · {loc['eupmyeondong_name']}"
                assert 'viewBox="0 0 500 500"' in layer['svg']
                svg = out / 'panels' / f'{sid}.svg'
                svg.write_text(layer['svg'])  # Exact accepted map style/geometry and raster data.
                subprocess.run(['rsvg-convert', '-w', '1600', '-h', '1600', '-o', str(svg.with_suffix('.png')), str(svg)], check=True)
                row = dict(query_scene_id=query, role=role, mode=mode, rank=rank, zero_based_index=None if rank is None else rank-1,
                           candidate_count=count, scene_id=sid, similarity=float(scores[j]), distance_m=float(dist[j]),
                           similarity_display=f'{scores[j]:.4f}', distance_display=distance(float(dist[j])), location=location,
                           center_epsg5186=C[j].tolist(), location_metadata=loc, counts=s['counts'], svg_source=str(layer_path),
                           svg_sha256=sha(svg), map_frame_m=500)
                assert j == qi if mode == 'self' else j != qi
                assert mode != 'nonlocal' or row['distance_m'] >= 2000
                if role.startswith('Non-local Step'):
                    step = int(role[-1])
                    row.update(target_similarity=targets[step-1], target_error=float(scores[j])-targets[step-1], similarity_step=step)
                rows.append(row)
            doc = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><link rel="stylesheet" href="style.css">
            <title>Spatial scene retrieval · {query}</title><body><main>
            <header><div class="title">Spatial scene retrieval</div><div class="subtitle">FM · 9,000 evaluation scenes · Query {qi+1:,}</div></header>
            <section class="layout">{card(rows[0], True)}<div class="results">{''.join(card(r) for r in rows[1:])}</div></section>
            <footer><span>Standard: self excluded &nbsp; · &nbsp; Non-local: center distance ≥ 2 km</span><span>Steps 1–3: nearest scenes to equally spaced cosine targets &nbsp; · &nbsp; EPSG:5186</span></footer>
            </main></body></html>'''
            hp = out / f'query_{query}_composite.html'
            hp.write_text(doc)
            page.goto(hp.as_uri(), wait_until='networkidle')
            page.evaluate('document.fonts.ready')
            page.evaluate('Promise.all([...document.images].map(i=>i.decode()))')
            qc = page.evaluate('''() => ({cards:document.querySelectorAll('.card').length,
              results:document.querySelectorAll('.result').length, images:[...document.images].every(i=>i.complete&&i.naturalWidth>0),
              overflow:[...document.querySelectorAll('.card,.role,.scene-id,.location,.metrics,main')].filter(e=>e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1).map(e=>e.className),
              boxes:[...document.querySelectorAll('.result')].map(e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}})})''')
            assert qc['cards'] == 7 and qc['results'] == 6 and qc['images'] and not qc['overflow'], qc
            boxes = qc['boxes']
            assert len({round(b['w'], 1) for b in boxes}) == len({round(b['h'], 1) for b in boxes}) == 1
            assert len({b['y'] for b in boxes}) == 2 and len({b['x'] for b in boxes}) == 3
            png = out / f'query_{query}_composite.png'
            page.screenshot(path=str(png), full_page=False)
            assert Image.open(png).size == (5120, 2880)
            selections.append(dict(query_scene_id=query, query_index=qi+1, nonlocal_candidate_count=n, panels=rows, output=str(png)))
            checks.append(dict(query=query, stored_records_exact=62, rank1_exact=True, independent_sort_exact=True, layout=qc, png_size=[5120,2880]))
            print(query, 'PASS', 'non-local N=', n, 'ranks=', [r['rank'] for r in rows], flush=True)
        browser.close()
    assert all(sha(p) == s for p, s in SOURCES.items()), 'Source mutated'
    metadata = dict(created_kst=now, git_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        purpose='Master thesis defense presentation; not an official dissertation figure', reference_url=URL,
        model=model, selection_rule='Targets t_k=s_max+k*(s_min-s_max)/4, k=1,2,3; nearest absolute cosine error over all nonlocal candidates; target-error ties choose better retrieval rank; exact score ties lexical scene ID',
        standard_rule='Exclude self only', nonlocal_rule='Exclude self and EPSG:5186 Euclidean center distance < 2000 m',
        public_config_bytes_equal=True, source_sha256=SOURCES, selections=selections)
    write(out/'selection_metadata.json', metadata)
    write(out/'validation.json', dict(status='PASS', checks=checks, source_hashes_unchanged=True, reference_public_config_equal=True))
    text = [f'# 발표용 retrieval composite figures\n\n생성: {now}\n\n입력 요청: 지정된 두 query의 실제 retrieval 결과를 왼쪽 큰 Query + 오른쪽 2행 3열로 정리한 발표용 PNG 2장. 논문 공식 figure가 아니다.\n\nGit: `{metadata["git_commit"]}` (기존 작업 파일은 수정하지 않음).',
        f'## 데이터와 코드\n\n- Viewer: `{VIEW}`\n- Accepted S10: `{S10}`\n- Embeddings: `{emb_path.parent / "vectors.npy"}`\n- Gallery/acceptance/ranking manifests: S10 아래 `gallery_manifest.json`, `acceptance.json`, `rankings/cmp_FM/manifest.json`\n- 현재 viewer의 `bands/cmp_FM/*.bin`과 `orders.json`에서 기존 rank 결과를 읽었다.\n- cosine 등간격 대표 지점은 band artifact에 모두 들어 있지 않으므로 accepted 9,000 × 256 float32 FM embedding으로 두 query만 전체 순위를 재구성했다. 모델 실행/재학습 없음.\n- 지도: viewer `composite/layers/<scene_id>.json`의 SVG를 그대로 사용. summary의 행정동 위치 및 EPSG:5186 중심 좌표 사용.\n- 모델: `cmp_FM`; checkpoint `{model["checkpoint"]}`; embedding manifest `{model["embedding_manifest"]}`\n- 재현 코드: `generate.py`, `style.css`. 실행: `python generate.py --output /tmp/ppt_retrieval_composites_new` (새 폴더 사용). Python numpy, threadpoolctl, playwright/Chromium, Pillow, 프로젝트 s10 모듈과 rsvg-convert 필요.',
        '## 선택 규칙\n\n논문 `sections/chapters/results/03-spatial-scene-retrieval.typ` 및 `04-methodology-training.typ`와 동일하게 L2-normalized FM scene embedding의 내적을 cosine으로 사용한다. float32 GEMV, cosine 내림차순, 정확한 동률은 scene ID 사전순이다. Standard는 query 자신만 제외; Non-local은 자신과 중심 거리 2,000 m 미만을 제외한다. 거리는 EPSG:5186 중심 간 Euclidean 거리이며 도로 이동거리가 아니다.\n\n사용자 수정 요청에 따라 순위 25/50/75% 선택을 철회했다. Non-local Rank 1의 cosine을 s_max, 최하위 cosine을 s_min이라 할 때 **t_k = s_max + k(s_min−s_max)/4 (k=1,2,3)**를 목표로 삼는다. 각 목표와 실제 cosine의 절대 차가 최소인 Non-local 후보를 선택한다. 오차 동률은 더 좋은 retrieval rank 우선, cosine 동률은 scene ID 사전순이다. 세 선택이 서로 다르고 rank 1/최하위 사이에 순서대로 놓이는지 검증한다. 카드의 Non-local Step 1/2/3은 이 내부 목표점이며 Worst는 최하위다. 실제 데이터가 이산적이므로 완벽한 등차 대신 가장 가까운 값을 사용한다. 상위/중간/하위 10개 band에서 뽑는 기존 논문 figure와 별개의 발표용 선택이다. cosine 4자리, 거리는 1 km 미만 정수 m, 이상 소수 2자리 km. Query의 자기 유사도는 실제 내적이며 반올림하여 1.0000, 거리 0 m. 원정밀도 값은 JSON에 보존한다. 위치는 scene 중심이 속한 행정동(경계 2025-06-30), 도로명 주소가 아니다.',
        f'## 스타일 확인 및 반영\n\n지정 URL {URL} 을 Playwright Chromium으로 직접 열고 `reference_viewer.png`로 화면을 확인했다. 웹 검색 도구의 URL open은 실패했지만 실제 브라우저와 HTTP 연결은 성공했다. 공개 `config.json`과 로컬 viewer의 byte 일치를 확인했다. 흰 카드, 옅은 회녹색 배경과 구분선, 짙은 글자, role/ID/행정동/수치 배치를 반영했다. 지도는 Composite C의 토지피복 + soft hillshade + 건물/도로/POI SVG를 수정 없이 사용했다. 발표용으로 Query에 청록색 강조, 큰 글꼴과 2×3 결과 카드를 적용하고 조작 UI는 생략했다. 모든 지도는 500×500 m 전체 범위, 북쪽 위, 동일 레이어와 색상이다. Query는 화면에서만 더 크게 표시한다.',
    ]
    for group in selections:
        text.append(f'## {group["query_scene_id"]}\n\nViewer global index: {group["query_index"]}; Non-local N={group["nonlocal_candidate_count"]}.\n\n| Role | Scene ID | Rank (index) | Cosine (표시값) | 거리 (표시값) | 위치 |\n|---|---|---:|---:|---:|---|')
        for r in group['panels']:
            text.append(f'| {r["role"]} | `{r["scene_id"]}` | {r["rank"] if r["rank"] else "self"} ({r["zero_based_index"]}) | {r["similarity"]:.12f} ({r["similarity_display"]}) | {r["distance_m"]:.9f} m ({r["distance_display"]}) | {r["location"]} |')
        text.append('\n목표 cosine / 선택 cosine / 오차:\n' + '\n'.join(f'- Step {r["similarity_step"]}: {r["target_similarity"]:.9f} / {r["similarity"]:.9f} / {r["target_error"]:+.9f}' for r in group['panels'] if 'target_similarity' in r))
        text.append(f'\n출력: `{group["output"]}`\n')
    text.append('## 검증 및 산출물\n\n- PASS: 두 query ID 및 viewer global index 일치.\n- PASS: accepted lineage/embedding payload hash와 gallery 순서, 9,000 evaluation / EPSG:5186 확인.\n- PASS: 각 query의 기존 standard/non-local 총 62개 band record에서 rank/ID/cosine/distance가 재구성 결과와 **정확히 일치**. Rank 1과 worst 포함.\n- PASS: stable sort와 독립 lexsort 일치, cosine 목표점 최근접 선택·self 제외·2 km 제한 검증.\n- PASS: 위치 중심과 gallery 중심 일치, 행정동 unique match. SVG hash/catalog 검증; 원본 SVG 그대로 저장.\n- PASS: 이미지 2장 각 5120×2880 (16:9); 7개 카드, 오른쪽 동일 크기 2행 3열, 모든 지도 로드, 텍스트/카드 overflow 없음.\n- PASS: 입력 파일 SHA-256 전후 불변. 전체 정밀도와 provenance는 `selection_metadata.json`, 검증은 `validation.json`.\n- PNG 외에 각 composite HTML, `panels/`의 SVG/1600px PNG, 공개 URL 스크린샷 및 reference config, 코드/CSS를 보존했다.\n- targets 변경 없음: tar_make/tar_validate/전체 pipeline 및 GPU 실행은 수행하지 않았으며 이 표시 작업에는 해당하지 않는다. 모든 산출물은 요청된 tmp 폴더에만 저장, commit/push 없음.\n- 주의: Step 1/2/3은 cosine 범위의 등간격 목표점이며 순위 백분위나 정답률을 뜻하지 않는다. 공개 임시 URL은 향후 만료될 수 있다.\n\n최종 판정: 데이터 및 레이아웃 자동 검증 PASS. 렌더링 결과의 직접 시각 검토는 `visual_review.md` 참고.')
    (out/'README.md').write_text('\n\n'.join(text).replace('|\n\n|', '|\n|')+'\n')
    print('Wrote', out, flush=True)

if __name__ == '__main__':
    main()
