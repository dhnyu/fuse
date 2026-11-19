#!/usr/bin/env python
"""Verify the deployed tunnel using HTTP payloads and actual Chromium actions."""
import argparse,json,time,hashlib
from pathlib import Path
from urllib.request import urlopen
import pandas as pd
from playwright.sync_api import sync_playwright
from build import STUDY,MODELS,read,sha,write
p=argparse.ArgumentParser();p.add_argument('--deployment',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
d=read(a.deployment);url=d['public_url'];root=Path(d['root']);records=[]
for route in ['index.html','comparison.json','compare.js','comparison_data/nonlocal_000.bin','legacy/index.html','five-model/index.html']:
 with urlopen(url+'/'+route,timeout=30) as response:
  data=response.read();assert response.status==200 and data==(root/route).read_bytes();records.append({'path':route,'status':200,'bytes':len(data)})
catalog=read(root/'index.json');ids=[dict(zip(catalog['columns'],r))['scene_id'] for r in catalog['rows']];expected={(m,mode):pd.read_parquet(STUDY/'analysis'/f'{m}_{mode}_top10.parquet').set_index(['query_scene_id','rank']) for m in MODELS for mode in ['standard','nonlocal']}
cases=[];errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1800,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)));start=time.monotonic();page.goto(url+'/',wait_until='domcontentloaded',timeout=45000);page.wait_for_function('window.comparisonState?.ready',timeout=45000);initial_ms=1000*(time.monotonic()-start)
 for q,mode,rank in [(1,'standard',1),(9000,'nonlocal',10),(29,'standard',1),(3,'standard',1)]:
  page.select_option('#mode',mode);page.select_option('#rank',str(rank));page.fill('#global',str(q));page.click('#globalGo');page.wait_for_function('([q,m,r])=>comparisonState.ready&&comparisonState.query===q&&comparisonState.mode===m&&comparisonState.rank===r',arg=[q,mode,rank],timeout=45000)
  assert page.locator('#error').is_hidden();state=page.evaluate('comparisonState');dom=page.locator('#comparison>.column').evaluate_all('es=>es.map(e=>({scene:e.dataset.scene,visual:e.querySelector(".composite-map").firstElementChild.dataset.scene}))');assert len(dom)==11
  for i,m in enumerate(MODELS,1):
   ref=expected[m,mode].loc[(ids[q-1],rank)];item=state['items'][i];assert item['gallery_scene_id']==ref.candidate_scene_id==dom[i]['scene']==dom[i]['visual'];assert item['similarity']==float(ref.cosine_similarity) and item['geographic_distance_m']==float(ref.geographic_distance_m)
  cases.append({'query':q,'mode':mode,'rank':rank,'render_ms':state['renderMs']})
 page.screenshot(path=str(a.output/'public_desktop.png'),full_page=True)
 page.locator('#descriptorPanel').evaluate('e=>e.open=true');page.wait_for_function('document.querySelectorAll("[data-descriptor]").length===22',timeout=45000)
 page.goto(url+'/legacy/');page.wait_for_function('inspection.thumbsReady>0',timeout=45000);assert page.locator('#model option').count()==28;assert not errors;browser.close()
result={'status':'PASS','url':url,'initial_page_to_ready_ms':initial_ms,'http':records,'ui_cases':cases,'descriptor_rows':22,'legacy_models':28,'page_errors':errors,'script_sha256':sha(__file__)};write(a.output/'public_validation.json',result);print(json.dumps(result))
