'use strict';
// All maps/charts are supplied by the same deterministic Python SVG renderer.
// This module changes neither scene selection nor retrieval evidence.
window.FusePublication = (() => {
 function download(blob,name){const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 function svgExport(svg,name){download(new Blob([svg],{type:'image/svg+xml;charset=utf-8'}),name)}
 function crc32(bytes){let crc=0xffffffff;for(const byte of bytes){crc^=byte;for(let k=0;k<8;k++)crc=(crc>>>1)^((crc&1)?0xedb88320:0)}return (crc^0xffffffff)>>>0}
 async function png(svg,name,width){
  const image=new Image(),url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
  try{image.src=url;await image.decode();const canvas=document.createElement('canvas');canvas.width=width;canvas.height=Math.round(width*image.naturalHeight/image.naturalWidth);const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.imageSmoothingEnabled=false;ctx.drawImage(image,0,0,canvas.width,canvas.height);
   const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));if(!blob)throw Error('PNG export failed');
   // PNG pHYs: 300 dpi = 11811 pixels/metre; browser defaults otherwise say 96 dpi.
   const bytes=new Uint8Array(await blob.arrayBuffer()),chunk=new Uint8Array(21),view=new DataView(chunk.buffer);view.setUint32(0,9);chunk.set([112,72,89,115],4);view.setUint32(8,11811);view.setUint32(12,11811);chunk[16]=1;view.setUint32(17,crc32(chunk.slice(4,17)));
   const parts=[bytes.slice(0,33),chunk];let pos=33;
   while(pos<bytes.length){const n=new DataView(bytes.buffer,bytes.byteOffset+pos,4).getUint32(0)+12;const type=String.fromCharCode(...bytes.slice(pos+4,pos+8));if(type!=='pHYs')parts.push(bytes.slice(pos,pos+n));pos+=n}
   download(new Blob(parts,{type:'image/png'}),name);
  }finally{URL.revokeObjectURL(url)}
 }
 function map(s){return `<div class="publication-map" aria-label="Unified spatial scene">${s.publication.svg}</div><div class="publication-note">500 m × 500 m · EPSG:5186 · north up</div><button class="publication-save-map" data-scene="${esc(s.scene_id)}">Export scene PNG · 300 DPI</button>`}
 function panel(s){
  const host=document.createElement('section');host.className='publication-supplement';
  host.innerHTML='<h3>Supplementary POI Graph</h3><div class="publication-icicle">'+s.publication.icicle_svg+'</div><button class="publication-open">Inspect full hierarchy</button> <button class="publication-svg">Export SVG</button> <button class="publication-save">Export PNG · 300 DPI</button> <button class="publication-data">Hierarchy JSON</button><details><summary>Global publication legends</summary>'+['building_A9','road_lanes','poi_L1_L2','landcover','dem'].map(k=>`<p><a href="legends/legend_${k}.png" target="_blank" rel="noopener">${{building_A9:'Building A9',road_lanes:'Road LANES',poi_L1_L2:'POI L1 / L2',landcover:'Land cover',dem:'DEM elevation'}[k]}</a> · <a href="legends/legend_${k}.svg" download>Legend SVG</a></p>`).join('')+'<p><a href="legends/category_display_mapping.json" download>Full display mapping</a> · <a href="english_categories.json" download>English translation metadata</a></p><p>'+Array.from({length:17},(_,i)=>`<a href="legends/legend_building_A9_full_${String(i+1).padStart(2,'0')}.png" target="_blank" rel="noopener">A9 page ${i+1}</a>`).join(' · ')+'</p></details>';
  if(typeof publicationCatalog!=='undefined'&&publicationCatalog.poi_audit){
   const note=document.createElement('p');note.innerHTML='English labels include 18 audited corrections. Some candidates remain unverified. <a href="poi_audit/translation_audit.csv" download>Translation audit</a> · <a href="poi_audit/canonical_check.json" download>Source-label ambiguities</a>';host.append(note);
  }
  host.querySelector('.publication-svg').onclick=()=>svgExport(s.publication.icicle_svg,`supplementary_poi_graph_${s.scene_id}.svg`);
  host.querySelector('.publication-save').onclick=()=>png(s.publication.icicle_svg,`supplementary_poi_graph_${s.scene_id}.png`,2400).catch(bandFail);
  host.querySelector('.publication-data').onclick=()=>download(new Blob([JSON.stringify({scene_id:s.scene_id,hierarchy:s.publication.hierarchy,observations:s.publication.raw_poi_classification},null,2)],{type:'application/json'}),`supplementary_poi_graph_${s.scene_id}.json`);
  host.querySelector('.publication-open').onclick=()=>{
   const dialog=document.createElement('dialog');dialog.className='publication-dialog';dialog.innerHTML='<button class="publication-close">Close</button><h2>Supplementary POI Graph</h2><div class="publication-expanded">'+s.publication.icicle_svg+'</div><p>Hover over a node for its full classification path, count and percentage of the scene. Blank areas below a terminal node mean the classification path ended. NULL, EMPTY and SOURCE_NA remain separate unavailable nodes. The table retains every observed category.</p><div class="publication-paths"></div>';
   const table=document.createElement('table');table.innerHTML='<thead><tr><th>Classification path</th><th>POIs</th><th>Scene %</th></tr></thead>';const body=document.createElement('tbody');
   function add(n,path){for(const child of n.children){const labels=[...path,child.label];const row=document.createElement('tr');for(const text of [labels.join(' / '),child.count,child.percentage.toFixed(2)]){const td=document.createElement('td');td.textContent=text;row.append(td)}body.append(row);add(child,labels)}}add(s.publication.hierarchy,[]);table.append(body);dialog.querySelector('.publication-paths').append(table);document.body.append(dialog);dialog.querySelector('button').onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();dialog.showModal();
  };
  return host;
 }
 function bind(){document.querySelectorAll('.publication-save-map').forEach(button=>button.onclick=()=>{const s=scenes.find(x=>x.scene_id===button.dataset.scene);png(s.publication.svg,`scene_${s.scene_id}.png`,1200).catch(bandFail)})}
 return {map,panel,bind,png,svgExport};
})();
