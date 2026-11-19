"""Recompose existing scene PNGs only; no retrieval or geographic processing.
Reference: thesis results/03-spatial-scene-retrieval.typ, Retrieval Protocol.
Preserve this presentation's existing selection, including cosine-spaced examples.
"""
from pathlib import Path
import hashlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont, ImageChops
from bs4 import BeautifulSoup
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
COLORS = {'self': '#505050', 'standard': '#26834A', 'nonlocal': '#BF3D3D'}
MODES = {'self': '질의 장면', 'standard': 'Standard', 'nonlocal': 'Non-local'}
W, H = 5120, 2880
CW, CH, MAP = 1200, 1340, 960
FONTS = {s: ImageFont.truetype(FONT, s, index=1) for s in (46, 50, 54)}
assert FONTS[46].getname() == ('Noto Sans CJK KR', 'Regular')
CMAP = TTFont(FONT, fontNumber=1).getBestCmap()

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def render(selection):
    q = selection['query_scene_id']
    html = BeautifulSoup((ROOT / f'query_{q}_composite.html').read_text(), 'html.parser')
    source_cards = html.select('article.card')
    panels = selection['panels']
    assert len(source_cards) == len(panels) == 7
    assert [c['data-scene'] for c in source_cards] == [p['scene_id'] for p in panels]
    canvas = Image.new('RGB', (W, H), 'white')
    draw = ImageDraw.Draw(canvas)
    records = []
    map_checks = []
    for i, (p, source) in enumerate(zip(panels, source_cards)):
        assert source.select_one('.location').text == p['location']
        assert source.select_one('.role').text == p['role']
        assert [x.text for x in source.select('.metrics strong')] == [p['similarity_display'], p['distance_display']]
        assert f"{p['similarity']:.4f}" == p['similarity_display']
        expected_distance = f"{p['distance_m']:.0f} m" if p['distance_m'] < 1000 else f"{p['distance_m']/1000:.2f} km"
        assert expected_distance == p['distance_display']
        assert source.select_one('.map img')['src'] == f"panels/{p['scene_id']}.svg"
        assert sha(ROOT / source.select_one('.map img')['src']) == p['svg_sha256']
        if i == 0:
            x, y = 88, (H - CH)//2
            assert p['rank'] is None and p['mode'] == 'self'
        else:
            x, y = 1336 + ((i-1)%3)*1248, 76 + ((i-1)//3)*1388
            assert source.select_one('.rank').text == f"Rank {p['rank']:,} / {p['candidate_count']:,}"
        color = COLORS[p['mode']]
        draw.rectangle((x, y, x+CW-1, y+CH-1), outline=color, width=5)
        texts = []
        def line(text, top, size, fill='#202020'):
            assert all(ord(c) in CMAP for c in text if not c.isspace())
            font = FONTS[size]
            box = draw.textbbox((0, 0), text, font=font)
            assert box[2]-box[0] <= CW-100, (text, box)
            px = x + (CW - draw.textlength(text, font=font))/2
            py = y + top - box[1]
            draw.text((px, py), text, font=font, fill=fill)
            assert y <= py+box[1] < py+box[3] < y+CH
            texts.append(text)
        line(MODES[p['mode']], 30, 46, color)
        line(p['location'], 94, 54)
        path = ROOT / 'panels' / (p['scene_id']+'.png')
        original = Image.open(path).convert('RGB')
        assert original.size == (1600, 1600)
        display = original.resize((MAP, MAP), Image.Resampling.LANCZOS)
        mx, my = x+(CW-MAP)//2, y+170
        canvas.paste(display, (mx, my))
        map_checks.append(((mx, my, mx+MAP, my+MAP), display))
        line('코사인 유사도 '+p['similarity_display'], 1164, 50)
        line('질의 장면과의 거리 '+p['distance_display'], 1227, 46)
        if p['rank'] is not None:
            line(f"순위 {p['rank']:,} / {p['candidate_count']:,}", 1287, 46)
        records.append({'scene_id':p['scene_id'], 'mode':p['mode'], 'texts':texts, 'map_sha256':sha(path), 'map_box':[mx,my,mx+MAP,my+MAP]})
    out = ROOT / f'query_{q}_presentation.png'
    assert not out.exists(), f'Refusing overwrite: {out}'
    canvas.save(out, dpi=(300,300))
    loaded = Image.open(out)
    assert loaded.size == (W,H) and loaded.mode == 'RGB'
    for box, expected in map_checks:
        assert ImageChops.difference(loaded.crop(box), expected).getbbox() is None
    return {'file':str(out), 'pixels':[W,H], 'bytes':out.stat().st_size, 'scene_count':len(records), 'cards':records, 'checks':'HTML/JSON values and order, SVG hash, Korean glyph coverage, text bounds, exported map pixels: PASS'}

if __name__ == '__main__':
    metadata = json.loads((ROOT/'selection_metadata.json').read_text())
    results = [render(s) for s in metadata['selections']]
    inventory = json.loads((ROOT/'presentation_source_inventory.json').read_text())
    assert all(sha(ROOT/name) == info['sha256'] for name,info in inventory.items())
    report = {'created_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(), 'font':FONTS[46].getname(), 'font_file':FONT, 'border_colors':COLORS, 'source_file_count':len(inventory), 'all_original_files_unchanged':True, 'outputs':results}
    (ROOT/'presentation_validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({k:v for k,v in report.items() if k != 'outputs'}, ensure_ascii=False))
    for result in results:
        print(result['file'], result['pixels'], result['bytes'])
