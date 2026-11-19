'use strict';
// Stored rankings only. Shared Composite C rendering is reused verbatim.
let comparisonConfig,agreementCounts,currentRankings,currentItems=[],descriptorRevision=0;
const retrievalCache=new ByteLRU(3*1024*1024,12),descriptorCache=new ByteLRU(5*1024*1024,12);
const independentRanks=new Map(),visibleModels=new Set();
window.comparisonState={ready:false,query:0,rank:1,mode:'standard',items:[],renderMs:0};
function notice(message){$('error').textContent=message;$('error').hidden=false}
function ranksOptions(selected){return Array.from({length:10},(_,i)=>`<option value="${i+1}" ${i+1===selected?'selected':''}>Rank ${i+1}</option>`).join('')}
async function storedRankings(q,mode){
 const shard=comparisonConfig.shards[mode][Math.floor((q-1)/100)],raw=await retrievalCache.get(shard.path,()=>checked(shard.path,shard.sha256));
 if(raw.byteLength!==100*8*10*24)throw Error('Ranking shard size');
 const dv=new DataView(raw),result=[];
 for(let m=0;m<8;m++){const a=[];for(let r=0;r<10;r++){
  const p=(((q-1)%100)*80+m*10+r)*24,index=dv.getUint16(p,true),flags=dv.getUint16(p+2,true),similarity=dv.getFloat32(p+4,true),distance=dv.getFloat64(p+8,true);
  if(index<1||index>9000||index===q||!Number.isFinite(similarity)||(mode==='nonlocal'&&distance<2000))throw Error('Invalid stored candidate');
  a.push({scene_index:index,gallery_scene_id:rowFor(index).scene_id,rank:r+1,similarity,geographic_distance_m:distance,flags,duplicate_eligible:dv.getUint16(p+16,true)});
 }result.push(a)}return result;
}
function candidateGroups(items){const groups=new Map();items.forEach((x,i)=>{if(!groups.has(x.gallery_scene_id))groups.set(x.gallery_scene_id,[]);groups.get(x.gallery_scene_id).push(comparisonConfig.models[i])});return groups}
function setBrowseOrder(){
 const kind=$('agreementFilter').value,counts=agreementCounts[$('mode').value];displayOrder=config.queries.filter((r,i)=>kind==='all'||(kind==='different'?counts[i]===8:kind==='same'?counts[i]===1:counts[i]<8)).map(r=>r.query_index);
 $('position').max=Math.max(1,displayOrder.length);filters();updateNavigation();
}
function syncURL(){const url=new URL(location);for(const k of ['model','pos','order'])url.searchParams.delete(k);url.searchParams.set('scene',rowFor(queryIndex+1).scene_id);url.searchParams.set('mode',$('mode').value);url.searchParams.set('rank',$('rank').value);url.searchParams.set('filter',$('agreementFilter').value);url.searchParams.delete('ranks');if(independentRanks.size)url.searchParams.set('ranks',JSON.stringify(Object.fromEntries(independentRanks)));history.replaceState(null,'',url)}
function updateNavigation(){
 if(!navigationReady)return;const q=queryIndex+1,pos=displayOrder.indexOf(q);$('prev').disabled=pos<=0;$('next').disabled=pos<0||pos===displayOrder.length-1;$('random').disabled=!displayOrder.length;
 $('position').value=pos<0?'':pos+1;$('global').value=q;$('caseTitle').textContent=`Query ${q} / 9,000 · ${$('mode').value==='nonlocal'?'Non-local ≥ 2 km':'Standard'} · ${pos<0?'outside current filter':`selection ${pos+1} / ${displayOrder.length}`}`;
 $('identity').textContent=rowFor(q).scene_id;syncURL();
}
function filters(){const text=$('search').value.trim().toLowerCase();filtered=displayOrder.filter(i=>{const r=rowFor(i);return !text||[r.scene_id,r.sigungu,r.dong].some(x=>(x||'').toLowerCase().includes(text))});$('matchCount').textContent=`${filtered.length.toLocaleString()} search matches · ${displayOrder.length.toLocaleString()} in filter`;$('searchResults').replaceChildren();
 for(const i of filtered.slice(0,30)){const r=rowFor(i),b=document.createElement('button');b.textContent=`${i} · ${r.scene_id} · ${r.sigungu||''} ${r.dong||''}`;b.onclick=()=>go(i);$('searchResults').append(b)}
}
function requestRender(){const task=render(),expected=serial;task.catch(e=>{if(serial===expected)failure(e)})}
function go(i){if(!navigationReady)return;if(!Number.isInteger(i)||i<1||i>9000){notice('Enter a query index from 1 to 9,000.');return}queryIndex=i-1;requestRender()}
const modelPairs=[['FM','RM'],['VM-all','VM-all-context'],['VM-geographic','VM-geographic-context'],['VM-semantic','VM-semantic-context']];
function toggleVisibility(){
 let row=1;for(const pair of modelPairs){let any=false;pair.forEach((model,col)=>{const el=document.querySelector(`#comparison>[data-model="${model}"]`);if(!el)return;el.hidden=!visibleModels.has(model);el.style.setProperty('--pair-row',row);el.style.setProperty('--pair-column',col+2);any ||= !el.hidden});if(any)row++}
}
function focusModels(key){visibleModels.clear();const groups={references:modelPairs[0],all:modelPairs[1],geographic:modelPairs[2],semantic:modelPairs[3]};for(const m of (groups[key]||comparisonConfig.models))visibleModels.add(m);document.querySelectorAll('[data-visible]').forEach(e=>e.checked=visibleModels.has(e.dataset.visible));toggleVisibility()}
function pairedSummary(rankings){return modelPairs.slice(1).map(([plain,context])=>{const a=rankings[comparisonConfig.models.indexOf(plain)],b=rankings[comparisonConfig.models.indexOf(context)],overlap=k=>a.slice(0,k).filter(x=>b.slice(0,k).some(y=>x.gallery_scene_id===y.gallery_scene_id)).length;return `${plain} ↔ context: Rank-1 ${a[0].gallery_scene_id===b[0].gallery_scene_id?'same':'different'} · ${(a[0].geographic_distance_m/1000).toFixed(3)} / ${(b[0].geographic_distance_m/1000).toFixed(3)} km · overlap ${overlap(5)}/5, ${overlap(10)}/10`}).join('\n')}

function scaleBars(){document.querySelectorAll('.scale-bar').forEach(el=>el.textContent=`${(100/view.scale).toFixed(view.scale===1?0:1)} m`)}
const originalZoom=updateZoom;
updateZoom=function(){originalZoom();scaleBars()};
async function render(){
 if(!navigationReady)return;const token=++serial;++descriptorRevision;const start=performance.now(),q=queryIndex+1,mode=$('mode').value,rank=+$('rank').value;
 inspection.started=start;inspection.mainReady=0;window.comparisonState.ready=false;$('error').hidden=true;$('progress').textContent='Loading stored rankings and original scenes…';$('comparison').replaceChildren();$('descriptorContent').replaceChildren();updateNavigation();
 const rankings=await storedRankings(q,mode);if(token!==serial)return;currentRankings=rankings;
 const items=[{scene_index:q,gallery_scene_id:rowFor(q).scene_id},...comparisonConfig.models.map((m,i)=>rankings[i][(independentRanks.get(m)||rank)-1])];
 const groups=candidateGroups(items.slice(1)),rank1=candidateGroups(rankings.map(r=>r[0]));
 $('agreement').textContent=`Rank-1: ${rank1.size} distinct candidates · `+[...rank1.values()].map(g=>g.join(' = ')).join(' | ');
 $('pairedAgreement').textContent=pairedSummary(rankings);
 summaryCache.pins=new Set(items.map(x=>x.gallery_scene_id));mainImageCache.pins=summaryCache.pins;layerCache.pins=summaryCache.pins;
 const layerStamp=layerSerial,unique=[...new Set(items.map(x=>x.scene_index))];const metadata=new Map(await Promise.all(unique.map(async i=>[i,await summary(i)])));
 if(token!==serial)return;const visuals=await Promise.all(items.map(x=>mainVisual(x.scene_index)));if(token!==serial)return;
 const fragment=document.createDocumentFragment();
 items.forEach((item,i)=>{
  const s=metadata.get(item.scene_index),model=i?comparisonConfig.models[i-1]:'Query',el=document.createElement('section');el.className='column';if(!i)el.classList.add('query-column');el.dataset.scene=s.scene_id;el.dataset.sceneIndex=item.scene_index;el.dataset.rank=item.rank||'';if(i)el.dataset.model=model;
  const group=i?(model==='FM'||model==='RM'?'Reference':model.includes('geographic')?'Geographic modalities':model.includes('semantic')?'Semantic / environmental modalities':'All modalities'):'Query';
  const meta=i?`Rank ${item.rank} · cos ${item.similarity.toFixed(6)} · ${(item.geographic_distance_m/1000).toFixed(3)} km`:'Fixed evaluation original · 500 × 500 m';
  el.innerHTML=`<div class="column-head"><div class="pair-label">${group}</div><h2>${esc(model)}</h2><div class="rank-meta" title="${i?`${item.geographic_distance_m} m; cosine ${item.similarity}`:meta}">${meta}</div><div class="scene-id">${esc(s.scene_id)}</div>${i?`<label class="rank-select">Panel rank <select data-model-rank="${esc(model)}" aria-label="${esc(model)} rank"><option value="0" ${independentRanks.has(model)?'':'selected'}>Shared (${rank})</option>${ranksOptions(independentRanks.get(model)||0)}</select></label>`:''}<span class="shared-badge" title="${i?esc(groups.get(s.scene_id).join(' = ')):''}">${i&&groups.get(s.scene_id).length>1?'Same candidate: '+groups.get(s.scene_id).join(' = '):''}</span></div>`;
  el.insertAdjacentHTML('beforeend',S10Locations.block(s));const box=document.createElement('div');box.className='row';box.innerHTML='<div class="row-title">Composite C · LC + soft hillshade + vectors</div><div class="scene-map"><div class="map-frame composite-map"></div><div class="scale-bar">100 m</div></div>';
  // The scale bar is a sibling of the visual so layer replacement preserves it.
  const frame=box.querySelector('.composite-map');frame.append(visuals[i]);el.append(box);
  el.insertAdjacentHTML('beforeend',bandRow('Attributes & spatial relations',`<div class="summary">${Object.entries(s.counts).map(([k,v])=>`<div><b>${v}</b>${esc(k)}</div>`).join('')}<div><b>${s.ordered_edges}</b>ordered edges</div></div>`));
  if(i){const warning=document.createElement('div');warning.className='tie-warning';warning.dataset.flags=item.flags;warning.textContent=item.flags?`Tie: ${item.flags&1?'equal saved cosine; ':''}${item.flags&2?`${item.duplicate_eligible} eligible scenes share an embedding; `:''}rank uses lexical scene ID.`:'No tie detected in saved Top-10 / duplicate groups.';el.append(warning)}
  el.append(openDetails(s,rowFor(item.scene_index),i));fragment.append(el);
 });
 if(token!==serial)return;$('comparison').replaceChildren(fragment);currentItems=items;scenes=items.map(x=>metadata.get(x.scene_index));rows=items.slice(1);toggleVisibility();
 document.querySelectorAll('[data-model-rank]').forEach(s=>s.onchange=()=>{const value=+s.value;if(value)independentRanks.set(s.dataset.modelRank,value);else independentRanks.delete(s.dataset.modelRank);requestRender()});
 if(layerStamp!==layerSerial)await refreshLayers(token);if(token!==serial)return;view={scale:1,dx:0,dy:0};bindVectorInteraction();syncURL();
 await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));if(token!==serial)return;
 inspection.mainReady=performance.now();window.comparisonState={ready:true,query:q,rank,mode,items:items.map(x=>({...x})),renderMs:performance.now()-start};$('progress').textContent='All nine panels ready · details and descriptors load on demand';
 if($('descriptorPanel').open)await renderDescriptors();
}
async function descriptorValues(index){const shard=comparisonConfig.descriptor_shards[Math.floor((index-1)/100)],data=await descriptorCache.get(shard.path,()=>checked(shard.path,shard.sha256));return data[(index-1)%100]}
function fmt(x){return x===null?'N/A':Number(x).toLocaleString('en-US',{maximumSignificantDigits:6})}
function difference(q,c,d){if(q===null||c===null)return null;if(d.kind==='scalar')return Math.abs(q-c);let sum=0;for(let i=0;i<d.category_keys.length;i++)sum+=((q[i]||0)-(c[i]||0))**2;return Math.sqrt(sum)}
function valueHTML(value,d){if(value===null)return 'N/A';if(d.kind==='scalar')return fmt(value);return `<details><summary>Complete composition (${d.category_keys.length} categories)</summary><div class="composition-values">${d.category_keys.map((key,i)=>value[i]?`<span>${esc(key)}: ${fmt(value[i])}</span>`:'').join('')}<span>All unlisted categories = 0.</span></div></details>`}
async function renderDescriptors(){
 if(!window.comparisonState.ready)return;const token=++descriptorRevision,sceneToken=serial,items=currentItems.slice();$('descriptorContent').textContent='Loading descriptors…';
 const values=await Promise.all(items.map(x=>descriptorValues(x.scene_index)));if(token!==descriptorRevision||sceneToken!==serial)return;
 const familyNames={composition:'Scene composition',geometry:'Intrinsic geometry',configuration:'Spatial configuration',relations:'Relational structure',semantics:'Semantic attributes',environment:'Environmental context'};
 const families=[...new Set(comparisonConfig.dictionary.map(d=>d.family))];let html='';
 for(const family of families){html+=`<h3>${esc(familyNames[family]||family)}</h3><div class="descriptor-scroll"><table class="descriptor-table"><thead><tr><th>Descriptor</th><th>Query</th>${comparisonConfig.models.map(m=>`<th>${esc(m)} value / difference</th>`).join('')}</tr></thead><tbody>`;
 comparisonConfig.dictionary.forEach((d,j)=>{if(d.family!==family)return;html+=`<tr data-descriptor="${esc(d.id)}"><td><span class="descriptor-title">${esc(d.id.replaceAll('_',' '))}</span><br>${esc(d.units)}<div class="descriptor-definition">${esc(d.definition)}</div></td><td>${valueHTML(values[0][j],d)}</td>${values.slice(1).map(v=>`<td>${valueHTML(v[j],d)}<div>Δ ${d.kind==='scalar'?'absolute':'full-vector L2'}: <b>${fmt(difference(values[0][j],v[j],d))}</b></div></td>`).join('')}</tr>`});html+='</tbody></table></div>';
 }$('descriptorContent').innerHTML=html;$('descriptorContent').dataset.query=String(queryIndex+1);
}
async function init(){
 document.body.classList.add('show-ties');
 comparisonConfig=(await checked('comparison.json',document.body.dataset.comparisonSha)).value;
 config=(await checked('config.json',comparisonConfig.legacy_config_sha256)).value;
 catalog=(await checked('index.json',config.index_sha256)).value;config.queries=catalog.rows.map(a=>Object.fromEntries(catalog.columns.map((k,i)=>[k,a[i]])));
 compositeCatalog=(await checked('composite/catalog.json',config.composite_catalog_sha256)).value;compositeRows=new Map(compositeCatalog.rows.map(a=>{const r=Object.fromEntries(compositeCatalog.columns.map((k,i)=>[k,a[i]]));return [r.scene_id,r]}));
 if(config.queries.length!==9000||comparisonConfig.models.join('|')!=='FM|RM|VM-all-context|VM-geographic-context|VM-semantic|VM-all|VM-geographic|VM-semantic-context')throw Error('Eight-model registry / population');
 agreementCounts=(await checked(comparisonConfig.navigation.path,comparisonConfig.navigation.sha256)).value;
 $('comparisonFocus').onchange=()=>focusModels($('comparisonFocus').value);
 $('rank').innerHTML=ranksOptions(1);comparisonConfig.models.forEach(m=>{visibleModels.add(m);const label=document.createElement('label');label.innerHTML=`<input type="checkbox" data-visible="${esc(m)}" checked>${esc(m)}`;$('visibilityControls').append(label)});
 const params=new URL(location).searchParams,mode=params.get('mode')||'standard',rank=Number(params.get('rank')||1),filter=params.get('filter')||'all';
 if(!['standard','nonlocal'].includes(mode)||!Number.isInteger(rank)||rank<1||rank>10||!['all','different','shared','same'].includes(filter))throw Error('Invalid setting, rank or filter in URL');
 $('mode').value=mode;$('rank').value=rank;$('agreementFilter').value=filter;
 if(params.has('ranks')){for(const [m,r] of Object.entries(JSON.parse(params.get('ranks')))){if(!comparisonConfig.models.includes(m)||!Number.isInteger(r)||r<1||r>10)throw Error('Invalid panel rank');independentRanks.set(m,r)}}
 const scene=params.get('scene');queryIndex=scene?config.queries.findIndex(r=>r.scene_id===scene):Number(params.get('query')||1)-1;
 if(!Number.isInteger(queryIndex)||queryIndex<0||queryIndex>=9000)throw Error('Unknown scene ID or invalid query index in URL');
 navigationReady=true;setBrowseOrder();
 $('prev').onclick=()=>go(displayOrder[displayOrder.indexOf(queryIndex+1)-1]);$('next').onclick=()=>go(displayOrder[displayOrder.indexOf(queryIndex+1)+1]);$('random').onclick=()=>{if(displayOrder.length)go(displayOrder[Math.floor(Math.random()*displayOrder.length)])};
 $('globalGo').onclick=()=>go(+$('global').value);$('global').onchange=$('globalGo').onclick;$('positionGo').onclick=()=>go(displayOrder[+$('position').value-1]);$('position').onchange=$('positionGo').onclick;
 $('search').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(filters,100)};$('searchGo').onclick=()=>{const q=config.queries.find(r=>r.scene_id===$('search').value.trim());if(q)go(q.query_index);else notice('Unknown scene ID. Select a search result or enter an exact evaluation scene ID.')};$('search').onkeydown=e=>{if(e.key==='Enter')$('searchGo').click()};
 $('mode').onchange=()=>{setBrowseOrder();requestRender()};$('rank').onchange=()=>{independentRanks.clear();requestRender()};$('resetRanks').onclick=()=>{independentRanks.clear();requestRender()};
 $('agreementFilter').onchange=()=>{$('error').hidden=true;setBrowseOrder();if(displayOrder.length&&!displayOrder.includes(queryIndex+1))go(displayOrder[0]);else if(!displayOrder.length)notice('No queries satisfy this Rank-1 agreement filter. The current query remains visible.')};
 document.querySelectorAll('[data-visible]').forEach(x=>x.onchange=()=>{if(x.checked)visibleModels.add(x.dataset.visible);else visibleModels.delete(x.dataset.visible);toggleVisibility()});$('showTies').onchange=()=>document.body.classList.toggle('show-ties',$('showTies').checked);
 document.querySelectorAll('[data-layer]').forEach(x=>x.onchange=()=>{compositeFlags[x.dataset.layer]=x.checked;refreshLayers().catch(failure)});$('resetZoom').onclick=()=>{view={scale:1,dx:0,dy:0};updateZoom()};$('descriptorPanel').ontoggle=()=>{if($('descriptorPanel').open)renderDescriptors().catch(failure)};
 window.addEventListener('resize',()=>document.querySelectorAll('.lc-canvas').forEach(c=>drawLC(c).catch(failure)));
 $('provenanceText').textContent=`Eight-model study: ${comparisonConfig.provenance.study}\nExactly 9,000 common evaluation originals. Stored Top-10 only; no browser model inference or cosine ranking. Standard excludes self; Non-local additionally excludes distance <2,000m in EPSG:5186.\n${comparisonConfig.provenance.tie_policy}\n${comparisonConfig.provenance.descriptor_rule}\nCosine magnitudes are not calibrated across independently trained models. Agreement/disagreement is descriptive, not accuracy.\nExact-tie diagnostics cover saved Top-10 score ties and eligible members of known exact-embedding groups. They do not modify rankings or exhaustively test other candidates outside Top-10.\nThe existing Composite C rendering, official LC palette, full B/R/P observations, linked zoom/pan, location panels and lazy details are reused. LC/hillshade toggles are display-only. DEM details are standardized values, not metres.\nVM-all and VM-all-context retain entity environmental inputs. Semantic-context intentionally receives spatial information from SN/CNT/WIT/INT/CON, without direct location/geometry embeddings. Paired differences are descriptive and confounded by parameter counts and training seeds. VM-semantic retains the existing semantic attributes including footprint/GFA scalars. Legacy 28-model Inspector is preserved under /legacy/.`;
 await render();
}
init().catch(failure);
