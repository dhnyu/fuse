function drawPicker(){
 const c=$('picker'), ctx=c.getContext('2d'), xy=sceneStats.map(s=>s.slice(6));
 const minX=Math.min(...xy.map(a=>a[0])),maxY=Math.max(...xy.map(a=>a[1]));
 const scale=Math.min((c.width-24)/(Math.max(...xy.map(a=>a[0]))-minX),(c.height-24)/(maxY-Math.min(...xy.map(a=>a[1]))));
 const pts=xy.map(([x,y])=>[12+(x-minX)*scale,12+(maxY-y)*scale]);
 ctx.clearRect(0,0,c.width,c.height);
 pts.forEach(([x,y],i)=>{ctx.fillStyle=i===queryIndex?'#e24523':'#22586aaa';ctx.fillRect(x-1,y-1,3,3)});
 const [x,y]=pts[queryIndex];ctx.beginPath();ctx.arc(x,y,9,0,2*Math.PI);ctx.strokeStyle='#cc3311';ctx.lineWidth=3;ctx.stroke();
 c.onclick=e=>{const a=c.getBoundingClientRect(),u=(e.clientX-a.left)*c.width/a.width,v=(e.clientY-a.top)*c.height/a.height;
 const d=pts.map(([x,y])=>(x-u)**2+(y-v)**2);go(d.indexOf(Math.min(...d))+1)};
}
function countLabel(i){
 const [b,r,p,c,d,h]=sceneStats[i-1];
 return '<div class="countLabel">Buildings '+b+' · Road segments '+r+' · POIs '+p+'<br>Coverage '+(100*c).toFixed(1)+'% · Roads '+d.toFixed(2)+' km/km² · POIs '+h.toFixed(0)+'/km²</div>';
}
