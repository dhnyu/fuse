'use strict';
// Presentation adapter only. The ten-model ranking/navigation code is unchanged.
let publicationCatalog;
const publicationMaps=new ByteLRU(32*1024*1024,32);
async function initPublication(){publicationCatalog=(await checked('publication_catalog.json',document.body.dataset.publicationSha)).value;}
const originalSummary=summary;
summary=async function(id){return {...await originalSummary(id),publication:true};};
mainVisual=async function(id){
 const sid=rowFor(id).scene_id,pin=publicationCatalog.scenes[sid];
 const x=await publicationMaps.get(sid,()=>checked('publication_maps/'+sid+'.json',pin.map));
 if(x.scene_id!==sid)throw Error('Publication scene binding');
 const doc=new DOMParser().parseFromString(x.svg,'image/svg+xml');
 if(doc.querySelector('parsererror'))throw Error('Publication SVG');
 const svg=doc.documentElement;svg.dataset.scene=sid;
 svg.querySelectorAll('[data-layer]').forEach(n=>{const key=n.dataset.layer==='DEM'?'H':n.dataset.layer;if(!compositeFlags[key])n.setAttribute('visibility','hidden');});
 return svg;
};
const originalHeavy=heavy;
heavy=async function(row,s){
 const [original,publication]=await Promise.all([originalHeavy(row,s),checked('publication_scenes/'+s.scene_id+'.json',publicationCatalog.scenes[s.scene_id].detail)]);
 if(publication.value.scene_id!==s.scene_id||JSON.stringify(publication.value.center)!==JSON.stringify(s.center)||publication.value.svg!==original.svg)throw Error('Publication geometry binding');
 const full={...original,...publication.value};
 const pin=publicationCatalog.scenes[s.scene_id];
 if(pin.poi_graph){
  const graph=(await checked('poi_graphs/'+s.scene_id+'.json',pin.poi_graph)).value;
  if(graph.scene_id!==s.scene_id||graph.parent_detail_sha256!==pin.detail||graph.hierarchy.count!==full.counts.poi)throw Error('Audited POI graph binding');
  full.publication={...full.publication,hierarchy:graph.hierarchy,icicle_svg:graph.icicle_svg};
 }
 return full;
};
bandFail=e=>failure(e);
const originalDetails=openDetails;
openDetails=function(s,row,i){
 const host=document.createElement('div'),button=document.createElement('button'),mapButton=document.createElement('button');
 button.textContent='Supplementary POI Graph · legends';mapButton.textContent='Export scene PNG · 300 DPI';
 mapButton.onclick=async()=>{try{const x=await publicationMaps.get(s.scene_id,()=>checked('publication_maps/'+s.scene_id+'.json',publicationCatalog.scenes[s.scene_id].map));await FusePublication.png(x.svg,'scene_'+s.scene_id+'.png',1200);}catch(e){failure(e)}};
 button.onclick=async()=>{button.disabled=true;try{const full=await heavy(row,s);host.append(FusePublication.panel(full));button.remove();}catch(e){button.disabled=false;failure(e)}};
 host.append(mapButton,button,originalDetails(s,row,i));return host;
};
const originalRasterBlock=rasterBlock;
rasterBlock=function(s,kind){return originalRasterBlock(s,kind).replace('DEM · stored 17 × 17 standardized means','DEM · accepted 17 × 17 mean elevation (m)').replace('Standardized DEM','Elevation (m)');};
S10Locations.block=function(s){
 const r=s.location;if(!r||r.scene_id!==s.scene_id||r.center_x!==s.center[0]||r.center_y!==s.center[1])throw Error('Location binding');
 return `<div class="scene-location"><div>District ${esc(r.sigungu_code||r.sigungu_join_status)} · Administrative dong ${esc(r.eupmyeondong_code||r.dong_join_status)}</div><div>Lon ${r.longitude.toFixed(5)} · Lat ${r.latitude.toFixed(5)}</div><small>Scene center · EPSG:5186 · X ${s.center[0].toFixed(1)} / Y ${s.center[1].toFixed(1)}</small></div>`;
};
