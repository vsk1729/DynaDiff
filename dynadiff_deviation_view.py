"""Offline depth-buffered shell inspection. Colours represent per-shell sample maxima."""
STYLE = """
#devPanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#devPanel h2{font-size:20px;margin:0 0 4px}
#devPanel nav{margin:8px -4px}
#devPanel button,#devPanel select,#devPanel input{padding:7px;min-width:0;max-width:100%}
#devPanel input{width:100px;flex:none}
#devPanel button{font-size:14px}
@media(max-width:640px){#devPanel select{flex-basis:calc(100% - 8px)}}
#devCanvas{width:100%;height:clamp(300px,48vh,540px);display:block;touch-action:none;cursor:grab;border-radius:8px;background:#102038}
#devPanel .devBar{height:10px;border-radius:6px;background:linear-gradient(90deg,#234baf,#008fba,#22bd99,#f7d64a,#f58731,#d33247)}
#devPanel .devScale{display:flex;justify-content:space-between;font:13px monospace;margin:5px 0}
#devSummary{color:#154776;font-weight:bold;margin:8px 0}
#devInfo{padding:10px 12px;background:#edf4fa;border-left:3px solid #2262a8;margin-top:9px;font:14px/1.6 monospace}
#devPanel .devScroll{overflow:auto;max-height:240px}
#devPanel td,#devPanel th{padding:6px;min-width:85px}
#devPanel details{padding:0;margin:12px 0}
"""
PANEL = """
<section id="devPanel">
<h2>Shell deviation heatmap</h2>
<small>Unsigned distance to the opposite midsurface in deck units. Each shell shows its largest sampled gap.
The two directions can differ. The map measures geometry only. It does not show crash displacement.</small>
<nav><select id="devPair" aria-label="Shell part pair"></select>
<select id="devSide" aria-label="Measurement direction"><option value="1">Candidate → baseline</option>
<option value="0">Baseline → candidate</option></select></nav>
<div id="devSummary" aria-live="polite"></div>
<small id="devNote"></small>
<div id="devPlot">
<nav><button id="devReset">Fit view</button><button id="devTop">XY</button><button id="devFront">XZ</button>
<button id="devEnd">YZ</button><button id="devOut" aria-label="Zoom out">−</button>
<button id="devIn" aria-label="Zoom in">+</button><button id="devWire" aria-pressed="true">Edges on</button>
<label>Scale max <input id="devMax" type="number" min="0" step="any" placeholder="Auto"></label></nav>
<canvas id="devCanvas" aria-label="Rotatable 3D shell gap map"></canvas>
<div class="devScale"><span>0</span><span id="devMid"></span><span id="devHigh"></span></div>
<div class="devBar"></div>
<small>Drag to orbit · Shift-drag to pan · Scroll to zoom · Select a shell to inspect · Both directions share a scale. Red includes values at or above the scale maximum.</small>
</div>
<div id="devInfo" aria-live="polite"></div>
<details id="devList"><summary>Largest retained gaps</summary><div class="devScroll"><table>
<thead><tr><th>Source EID</th><th>Gap</th><th>Nearest EID</th><th>Tied faces</th></tr></thead>
<tbody id="devRows"></tbody></table></div></details>
</section>
"""
SCRIPT = r"""
(()=>{
 const report=d.deviation, pair=el('devPair'), side=el('devSide'), cap=el('devMax');
 const canvas=el('devCanvas'),ctx=canvas.getContext('2d'),fmt=n=>String(+n.toPrecision(6));
 const palette=[[35,75,175],[0,143,186],[34,189,153],[247,214,74],[245,135,49],[211,50,71]];
 let cells=[],selected=-1,center,span,scale,az,tilt,zoom,pick,drag,frame,wire=true,dx=0,dy=0;
 function colour(v){
   const t=5*Math.min(1,v/scale),i=Math.min(4,Math.floor(t));
   return palette[i].map((c,j)=>c+(t-i)*(palette[i+1][j]-c));
 }
 function schedule(){if(!frame)frame=requestAnimationFrame(draw)}
 function inspect(i){
   selected=i;
   const c=cells[i];
   el('devInfo').textContent=c?'EID '+c.eid+' · gap '+fmt(c.gap)+' · nearest EID '+c.nearest+
     (c.ties>1?' ('+c.ties+' tied faces)':'')+(c.probe?' · peak XYZ ['+c.probe.map(fmt).join(', ')+']':''):'Select a shell';
   schedule();
 }
 function draw(){
   frame=0;
   if(el('devPlot').hidden||!cells.length)return;
   const w=canvas.width=Math.max(1,Math.round(canvas.clientWidth)),h=canvas.height=Math.max(1,Math.round(canvas.clientHeight));
   const image=ctx.createImageData(w,h),rgba=image.data,depth=new Float64Array(w*h).fill(-Infinity);
   pick=new Int32Array(w*h).fill(-1);
   const ca=Math.cos(az),sa=Math.sin(az),ct=Math.cos(tilt),st=Math.sin(tilt),s=.91*zoom*Math.min(w,h)/span;
   function project(p){
     const x=p[0]-center[0],y=p[1]-center[1],z=p[2]-center[2],v=x*sa+y*ca;
     return [w/2+dx+s*(x*ca-y*sa),h/2+dy-s*(v*ct+z*st),z*ct-v*st];
   }
   function triangle(a,b,c,id,rgb){
     const x0=Math.max(0,Math.floor(Math.min(a[0],b[0],c[0]))),x1=Math.min(w-1,Math.ceil(Math.max(a[0],b[0],c[0])));
     const y0=Math.max(0,Math.floor(Math.min(a[1],b[1],c[1]))),y1=Math.min(h-1,Math.ceil(Math.max(a[1],b[1],c[1])));
     const bx=b[0]-a[0],by=b[1]-a[1],cx=c[0]-a[0],cy=c[1]-a[1],det=bx*cy-by*cx;
     if(Math.abs(det)<1e-9)return;
     for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
       const dx=x+.5-a[0],dy=y+.5-a[1],u=(dx*cy-dy*cx)/det,v=(dy*bx-dx*by)/det;
       if(u<0||v<0||u+v>1)continue;
       const z=a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]),k=y*w+x;
       if(z<=depth[k])continue;
       depth[k]=z;pick[k]=id;
       rgba[4*k]=rgb[0];rgba[4*k+1]=rgb[1];rgba[4*k+2]=rgb[2];rgba[4*k+3]=255;
     }
   }
   cells.forEach((cell,i)=>{
     const p=cell.points.map(project),rgb=colour(cell.gap);
     triangle(p[0],p[1],p[2],i,rgb);
     if(p.length===4)triangle(p[0],p[2],p[3],i,rgb);
   });
   for(let k=0;k<pick.length;k++){
     const id=pick[k];
     if(id<0||(!wire&&id!==selected))continue;
     if(id!==pick[k-1]||id!==pick[k+1]||id!==pick[k-w]||id!==pick[k+w]){
       const factor=id===selected?1:.58;
       for(let j=0;j<3;j++)rgba[4*k+j]=id===selected?255:rgba[4*k+j]*factor;
     }
   }
   ctx.putImageData(image,0,0);
   ctx.fillStyle='#d7e7fa';ctx.font='13px sans-serif';
   ctx.fillText((side.value==='1'?'Candidate':'Baseline')+' · '+cells.length+' shells',14,23);
   for(const [i,name,tint] of [[0,'X','#ff8177'],[1,'Y','#80e9b7'],[2,'Z','#76c4ff']]){
     const p=center.slice();p[i]+=24/s;
     const [x,y]=project(p),u=x-w/2-dx,v=y-h/2-dy;
     ctx.strokeStyle=ctx.fillStyle=tint;ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(44,h-44);
     ctx.lineTo(44+u,h-44+v);ctx.stroke();ctx.fillText(name,40+1.36*u,h-40+1.36*v);
   }
 }
 function fit(){
   const low=[Infinity,Infinity,Infinity],high=low.map(x=>-x);
   for(const c of cells)for(const p of c.points)p.forEach((x,i)=>{low[i]=Math.min(low[i],x);high[i]=Math.max(high[i],x)});
   center=low.map((x,i)=>(x+high[i])/2);span=Math.hypot(...low.map((x,i)=>high[i]-x))||1;
   az=-.32;tilt=.55;zoom=1;dx=dy=0;schedule();
 }
 function rescale(){
   const maximum=Math.max(...report.pairs[pair.value].directions.map(x=>x.maximum));
   let extent=0;
   for(const r of report.pairs[pair.value].directions)for(const c of r.cells)
     for(const p of c.points)extent=Math.max(extent,Math.abs(p[0]),Math.abs(p[1]),Math.abs(p[2]));
   scale=cap.valueAsNumber>0&&Number.isFinite(cap.valueAsNumber)?cap.valueAsNumber:Math.max(maximum,extent*32*Number.EPSILON)||1;
   el('devMid').textContent=fmt(scale/2);el('devHigh').textContent=fmt(scale);schedule();
 }
 function refresh(){
   const item=report.pairs[pair.value],r=item?.directions[+side.value];
   cells=r?.cells||[];pick=null;
   el('devPlot').hidden=!report.geometry||!cells.length;
   el('devList').hidden=el('devInfo').hidden=!cells.length;
   side.disabled=!r;
   el('devSummary').textContent=r?r.count+' shells · max '+fmt(r.maximum)+' at EID '+r.peak_eid+' · RMS of shell peaks '+fmt(r.rms):
     item?.warning||'No unambiguous shell pairs. Review alignment or supply a PID pair in a common frame.';
   el('devNote').textContent=r?[r.omitted?r.omitted+' smaller or tied gaps omitted by preview limit.':'',
     report.geometry?'':'Geometry disabled. Showing numeric results only.'].join(' '):'';
   const body=el('devRows');body.textContent='';
   if(!cells.length)return;
   cells.slice(0,20).forEach((c,i)=>{
     const tr=put(body,'tr',''),td=put(tr,'td','');
     put(td,'button',c.eid).onclick=()=>inspect(i);
     for(const value of [fmt(c.gap),c.nearest,c.ties])put(tr,'td',value);
   });
   inspect(0);
   if(report.geometry){fit();rescale()}
 }
 report.pairs.forEach((p,i)=>put(pair,'option','PID '+p.baseline+' → '+p.candidate+' · '+p.mode).value=i);
 pair.hidden=!report.pairs.length;
 pair.onchange=side.onchange=refresh;cap.oninput=rescale;
 el('devReset').onclick=fit;
 for(const [id,a,t] of [['Top',0,0],['Front',0,Math.PI/2],['End',-Math.PI/2,Math.PI/2]])
   el('dev'+id).onclick=()=>{az=a;tilt=t;zoom=1;dx=dy=0;schedule()};
 function magnify(f){zoom=Math.min(25,Math.max(.25,zoom*f));schedule()}
 el('devIn').onclick=()=>magnify(1.25);el('devOut').onclick=()=>magnify(.8);
 el('devWire').onclick=e=>{wire=!wire;e.target.textContent=wire?'Edges on':'Edges off';e.target.setAttribute('aria-pressed',wire);schedule()};
 canvas.onwheel=e=>{e.preventDefault();magnify(e.deltaY>0 ? .9 : 1.1)};
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,az,tilt,dx,dy,e.shiftKey]};
 canvas.onpointermove=e=>{
   if(!drag)return;
   if(drag[6]){dx=drag[4]+e.clientX-drag[0];dy=drag[5]+e.clientY-drag[1];schedule();return}
   az=drag[2]+(e.clientX-drag[0])*.009;tilt=drag[3]+(e.clientY-drag[1])*.009;schedule();
 };
 canvas.onpointerup=e=>{
   if(drag&&pick&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<4){
     const box=canvas.getBoundingClientRect(),x=Math.floor(e.clientX-box.left),y=Math.floor(e.clientY-box.top);
     if(x>=0&&x<canvas.width&&y>=0&&y<canvas.height)inspect(pick[y*canvas.width+x]);
   }
   drag=null;
 };
 canvas.onpointercancel=()=>{drag=null};
 window.addEventListener('resize',schedule);refresh();
})();
"""
