#!/usr/bin/env python
"""Actual Chromium checks against authoritative Parquet rows and original pixels."""
import argparse,json,time,hashlib,datetime
from pathlib import Path
import numpy as np,pandas as pd
from PIL import Image
from playwright.sync_api import sync_playwright
from build import STUDY,LEGACY,MODELS,read,sha
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:18774/');p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
settings=read(args.root/'comparison.json');catalog=read(args.root/'index.json');rows=[dict(zip(catalog['columns'],r)) for r in catalog['rows']];ids=[r['scene_id'] for r in rows]
expected={(m,mode):pd.read_parquet(STUDY/'analysis'/f'{m}_{mode}_top10.parquet').set_index(['query_scene_id','rank']) for m in MODELS for mode in ['standard','nonlocal']}
results={'cases':[],'actions':{},'page_errors':[],'pixel_checks':[],'url':args.url,'root':str(args.root),'started':datetime.datetime.now().astimezone().isoformat()}
def save(): (args.output/'ui_validation.json').write_text(json.dumps(results,indent=2))
def ready(page,q=None,mode=None,rank=None):
 page.wait_for_function('([q,m,r])=>window.comparisonState?.ready&&(!q||comparisonState.query===q)&&(!m||comparisonState.mode===m)&&(!r||comparisonState.rank===r)',arg=[q,mode,rank],timeout=45000)
 assert page.locator('#error').is_hidden(),page.locator('#error').inner_text()
def verify(page,pixels=False):
 state=page.evaluate('window.comparisonState');q=state['query'];mode=state['mode'];dom=page.locator('#comparison>.column').evaluate_all('es=>es.map(e=>({scene:e.dataset.scene,rank:e.dataset.rank,visual:e.querySelector(".composite-map").firstElementChild.dataset.scene}))')
 assert len(dom)==11 and dom[0]['scene']==ids[q-1]
 for i,m in enumerate(MODELS,1):
  item=state['items'][i];row=expected[m,mode].loc[(ids[q-1],item['rank'])]
  assert item['gallery_scene_id']==row.candidate_scene_id==dom[i]['scene']==dom[i]['visual']
  assert item['similarity']==float(row.cosine_similarity) and item['geographic_distance_m']==float(row.geographic_distance_m)
  assert int(dom[i]['rank'])==item['rank']
 if pixels:
  fmt=read(args.root/'config.json').get('composite_main_format','png')
  for i,item in enumerate(state['items']):
   im=page.locator('#comparison>.column').nth(i).locator('.composite-map>img')
   digest=im.evaluate('''async im=>{const c=document.createElement('canvas');c.width=c.height=500;c.getContext('2d').drawImage(im,0,0);return [...new Uint8Array(await crypto.subtle.digest('SHA-256',c.getContext('2d').getImageData(0,0,500,500).data))].map(v=>v.toString(16).padStart(2,'0')).join('')}''')
   path=LEGACY/'composite/main'/f"{item['gallery_scene_id']}.{fmt}";assert digest==hashlib.sha256(Image.open(path).convert('RGBA').tobytes()).hexdigest();results['pixel_checks'].append({'scene':item['gallery_scene_id'],'rgba_sha256':digest})
 results['cases'].append({'query':q,'mode':mode,'shared_rank':state['rank'],'render_ms':state['renderMs'],'candidate_ids':[x['gallery_scene_id'] for x in state['items'][1:]]});save()
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,args=['--no-sandbox']);ctx=browser.new_context(viewport={'width':1800,'height':1100});page=ctx.new_page();page.on('pageerror',lambda e:results['page_errors'].append(str(e)))
 page.goto(args.url);ready(page,1,'standard',1);verify(page,True)
 boxes=page.locator('.composite-map').evaluate_all('es=>es.map(e=>{const b=e.getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height}})');assert len(set(round(x['y']) for x in boxes))>=4;assert all(abs(x['w']-x['h'])<1 for x in boxes);assert max(x['w'] for x in boxes)-min(x['w'] for x in boxes)<2
 page.screenshot(path=str(args.output/'desktop.png'),full_page=True)
 rng=np.random.default_rng(20261116);queries=list(dict.fromkeys([1,9000,2,3,29,8,5,*map(int,rng.integers(1,9001,5))]))
 for mode in ['standard','nonlocal']:
  page.select_option('#mode',mode);ready(page,mode=mode)
  for q in queries:page.evaluate('go',q);ready(page,q,mode);verify(page)
  page.evaluate('go',29);ready(page,29,mode)
  for rank in range(1,11):page.select_option('#rank',str(rank));ready(page,29,mode,rank);verify(page)
 results['actions']['first_last_random_both_modes_all_ranks']=True
 page.select_option('#rank','1');ready(page,rank=1);page.select_option('[data-model-rank="RM"]','7');ready(page);state=page.evaluate('comparisonState');assert [x.get('rank') for x in state['items'][1:]]==[1,1,7,1,1,1,1,1,1,1];verify(page)
 url=page.url;page.reload();ready(page,29,'nonlocal',1);assert page.evaluate('comparisonState.items[3].rank')==7;page.click('#resetRanks');ready(page);assert page.evaluate('comparisonState.items.slice(1).every(x=>x.rank===1)');results['actions']['independent_rank_reset_deep_link']=True
 page.locator('.visibility').evaluate('x=>x.open=true');page.uncheck('[data-visible="RM"]');assert page.locator('[data-model="RM"]').is_hidden();page.check('[data-visible="RM"]');assert page.locator('[data-model="RM"]').is_visible();results['actions']['visibility']=True
 for key,names in [('references',['FM','fm_semantic_context','RM']),('all',['VM-all','VM-all-context','vm_all_semantic_context']),('geographic',['VM-geographic','VM-geographic-context']),('semantic',['VM-semantic','VM-semantic-context']),('placement_fm',['FM','fm_semantic_context']),('placement_vm',['VM-all-context','vm_all_semantic_context'])]:
  page.select_option('#comparisonFocus',key)
  assert set(page.locator('#comparison>[data-model]:visible').evaluate_all('es=>es.map(e=>e.dataset.model)'))==set(names)
  assert page.locator('.query-column').is_visible()
  assert page.locator('#pairSummary').get_attribute('open') is not None
 page.select_option('#comparisonFocus','full');assert page.locator('#comparison>[data-model]:visible').count()==10
 assert len(page.locator('#pairedAgreement').text_content().splitlines())==5
 assert page.evaluate('difference(null,3,{kind:"scalar"})') is None
 results['actions']['focused_pairs_full_display_missing_descriptors']=True
 assert 'FM-context(1/2)' in page.locator('[data-model="fm_semantic_context"] h2').inner_text()
 assert 'VM-all-context(1/2)' in page.locator('[data-model="vm_all_semantic_context"] h2').inner_text()
 for mode in ['standard','nonlocal']:
  page.select_option('#mode',mode);ready(page,mode=mode)
  counts=read(args.root/'comparison_data/navigation.json')[mode]
  for choice in ['different','shared','same']:
   eligible=[i+1 for i,n in enumerate(counts) if (n==10 if choice=='different' else n==1 if choice=='same' else n<10)]
   page.select_option('#agreementFilter',choice)
   if eligible:
    ready(page);verify(page)
    actual=page.evaluate('new Set(currentRankings.map(x=>x[0].gallery_scene_id)).size')
    assert actual==10 if choice=='different' else actual==1 if choice=='same' else actual<10
   else:assert page.locator('#error').is_visible() and page.locator('#random').is_disabled()
  page.select_option('#agreementFilter','all');page.evaluate('go',settings['examples'][mode]['ties']);ready(page);page.check('#showTies');assert page.locator('.tie-warning[data-flags]:visible').count()==10;assert page.evaluate('comparisonState.items.slice(1).some(x=>x.flags>0)');verify(page)
 results['actions']['agreement_filters_empty_filter_and_ties']=True
 page.fill('#search',ids[-1]);page.click('#searchGo');ready(page,9000);verify(page);page.click('#prev');ready(page,8999);page.click('#next');ready(page,9000)
 page.fill('#global','1');page.click('#globalGo');ready(page,1);page.click('#random');ready(page);verify(page)
 before=page.evaluate('comparisonState.query');page.fill('#search','invalid_scene_identifier');page.click('#searchGo');assert page.locator('#error').is_visible();assert page.evaluate('comparisonState.query')==before
 page.fill('#global','9001');page.click('#globalGo');assert page.locator('#error').is_visible();page.evaluate('go',1200);ready(page,1200);results['actions']['search_previous_next_random_invalid_id_index']=True
 page.fill('#search','공항동');page.wait_for_timeout(200);assert page.locator('#searchResults button').count()>0;page.fill('#search','')
 # Same original renderer, layers and on-demand detailed scene panels.
 page.uncheck('[data-layer="P"]');page.wait_for_function('document.querySelectorAll(".composite-map>svg").length===11');assert page.locator('.composite-map [data-composite-layer="P"]:not([visibility="hidden"])').count()==0
 page.uncheck('[data-layer="LC"]');page.uncheck('[data-layer="H"]');page.wait_for_timeout(100);page.check('[data-layer="P"]');page.check('[data-layer="LC"]');page.check('[data-layer="H"]');page.wait_for_function('document.querySelectorAll(".composite-map>img").length===11')
 frame=page.locator('.composite-map').first;frame.hover();page.mouse.wheel(0,-100);page.wait_for_timeout(100);assert page.evaluate('view.scale')>1
 transforms=page.locator('.composite-map>img').evaluate_all('es=>es.map(e=>e.style.transform)');assert len(set(transforms))==1;page.click('#resetZoom');assert page.evaluate('view.scale')==1
 page.locator('.detail-host').first.evaluate('x=>x.open=true');page.wait_for_function('document.querySelector(".detail-host").dataset.loaded==="true"');assert page.locator('.detail-host').first.locator('[data-raster="DEM"] img').count()>=1;page.locator('.detail-host').first.evaluate('x=>x.open=false');results['actions']['layers_linked_zoom_details']=True
 page.locator('#descriptorPanel').evaluate('x=>x.open=true');page.wait_for_function('document.querySelectorAll("[data-descriptor]").length===22');assert page.locator('#descriptorContent h3').all_text_contents()==['Scene composition','Intrinsic geometry','Spatial configuration','Relational structure','Semantic attributes','Environmental context']
 d=read(Path(read(STUDY/'analysis/manifest.json')['descriptor_definition']))
 raw=pd.read_parquet(Path(read(STUDY/'analysis/manifest.json')['descriptor_definition']).parent/'descriptors.parquet').set_index('scene_id')
 state=page.evaluate('comparisonState');vals=page.evaluate('async()=>Promise.all(currentItems.map(x=>descriptorValues(x.scene_index)))')
 for j,desc in enumerate(d):
  for i in range(1,11):
   q=raw.loc[state['items'][0]['gallery_scene_id'],desc['id']];c=raw.loc[state['items'][i]['gallery_scene_id'],desc['id']]
   actual=page.evaluate('([q,c,j])=>difference(q,c,comparisonConfig.dictionary[j])',[vals[0][j],vals[i][j],j])
   if vals[0][j] is None or vals[i][j] is None:assert actual is None
   else:assert np.isclose(actual,abs(q-c) if desc['kind']=='scalar' else np.linalg.norm(np.asarray(q)-np.asarray(c)),atol=1e-10)
 results['actions']['all_22_descriptor_differences_and_full_vectors']=True
 page.evaluate('()=>{for(let i=50;i<80;i++)go(i);document.querySelector("#mode").value="standard";document.querySelector("#mode").dispatchEvent(new Event("change"));document.querySelector("#rank").value="10";document.querySelector("#rank").dispatchEvent(new Event("change"));go(8999)}');ready(page,8999,'standard',10);page.wait_for_function('document.querySelector("#descriptorContent").dataset.query==="8999"');verify(page);results['actions']['rapid_navigation_sync']=True
 page.locator('#descriptorPanel').evaluate('x=>x.open=false');page.locator('.visibility').evaluate('x=>x.open=false')
 for width,height in [(900,1100),(390,844)]:
  page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(100);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2');assert page.locator('#comparison>.column:visible').count()==11
  bb=page.locator('.composite-map').evaluate_all('es=>es.map(e=>({w:e.getBoundingClientRect().width,h:e.getBoundingClientRect().height}))');assert all(abs(x['w']-x['h'])<1 for x in bb);page.screenshot(path=str(args.output/f'responsive_{width}.png'),full_page=True)
 results['actions']['desktop_tablet_mobile']=True
 sizes=page.evaluate('({main:mainImageCache.map.size,summary:summaryCache.map.size,rank:retrievalCache.map.size,descriptor:descriptorCache.map.size})');assert sizes['main']<=16 and sizes['summary']<=96 and sizes['rank']<=12 and sizes['descriptor']<=12;results['cache_entries']=sizes
 # Missing ranking data must show an error and recover after the resource returns.
 page.route('**/comparison_data/standard_000.bin',lambda route:route.abort())
 page.goto(args.url+'?query=1');page.wait_for_selector('#error:visible')
 page.unroute('**/comparison_data/standard_000.bin');page.reload();ready(page,1)
 verify(page);results['actions']['missing_ranking_resource_recovery']=True
 page.goto(args.url+'?scene=does_not_exist');page.wait_for_selector('#error:visible');assert 'Unknown scene' in page.locator('#error').inner_text()
 page.goto(args.url+'?rank=11');page.wait_for_selector('#error:visible');assert 'Invalid' in page.locator('#error').inner_text();results['actions']['invalid_deep_links']=True
 page.goto(args.url+'legacy/');page.wait_for_function('inspection.thumbsReady>0',timeout=45000);assert page.locator('#model option').count()==28;results['actions']['legacy_ui_preserved']=True
 assert not results['page_errors'],results['page_errors'];browser.close()
ms=[x['render_ms'] for x in results['cases']];results.update(status='PASS',validated_ui_cases=len(ms),render_ms={'median':float(np.median(ms)),'p95':float(np.quantile(ms,.95)),'max':float(max(ms))},script_sha256=sha(__file__),finished=datetime.datetime.now().astimezone().isoformat());save();print(json.dumps({k:v for k,v in results.items() if k not in ['cases','pixel_checks']}))
