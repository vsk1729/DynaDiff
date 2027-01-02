"""Offline material review panel. User-supplied text stays in text nodes."""
STYLE = """
#matPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#matPanel h2{font-size:19px;margin:0 0 8px}
#matPanel select{margin:3px 5px 5px 0;max-width:100%}
#matPanel canvas{width:100%;height:260px;display:block}
#matPanel input{width:100%;margin:0;accent-color:#2263ac}
#matPanel output{display:block;color:#14528b;font: bold 14px/1.7 monospace}
#matPanel details{padding:0;margin:12px 0 0}
#matPanel td{min-width:75px;padding:7px 10px}
#matPanel th{padding:7px 10px}
#matPanel tr.edited{background:#fff4df}
#matPanel .props{overflow:auto;max-height:330px}
#matPanel .baseLine{color:#1859ab}
#matPanel .newLine{color:#aa4709}
#matPanel #matPeak{margin:8px 0;font-weight:bold}
"""


def chart_panel(prefix):
    return """<select id="matRole" aria-label="Curve role"></select>
<select id="matMode" aria-label="Plot mode"><option>Overlay</option><option>Candidate − baseline</option></select>
<div id="matPlot">
<p id="matPeak"></p>
<div id="matLegend"></div>
<canvas id="matChart" aria-label="Input curves in deck units"></canvas>
<input id="matProbe" type="range" min="0" value="0" aria-label="Inspect shared X knots">
<output id="matRead"></output>
<small>Deck units · Linear interpolation on the shared interval only. Use the slider to inspect knots.</small>
</div>
""".replace('id="mat', 'id="' + prefix)


PANEL = """
<section id="matPanel">
<h2>Material properties and curves</h2>
<select id="matPick" aria-label="Material"></select>
<small id="matSource"></small>
""" + chart_panel("mat") + """
<details open><summary id="matSummary">Properties</summary>
<div class="props"><table><thead><tr><th>Field</th><th>Baseline</th><th>Candidate</th><th>Change</th></tr></thead>
<tbody id="matRows"></tbody></table></div></details>
</section>
"""

CHART = r"""
 const fmt=n=>n==null?'—':typeof n==='number'?String(+n.toPrecision(7)):String(n);
 const signed=n=>n>0?'+'+fmt(n):fmt(n);
 function atTime(points,t){
   let lo=0,hi=points.length-1;
   while(lo<hi){const i=(lo+hi)>>1;if(points[i][0]<t)lo=i+1;else hi=i}
   const [x,y]=points[lo];if(x===t)return y;
   const [a,b]=points[lo-1];return b+(y-b)*((t-a)/(x-a));
 }
 function chart(prefix){
 const get=name=>el(prefix+name);
 const role=get('Role'), mode=get('Mode'), slider=get('Probe'),
       canvas=get('Chart'), ctx=canvas.getContext('2d');
 let item, pair;
 function draw(){
   if(!pair)return;
   const diff=pair.difference||[], knot=diff[+slider.value], delta=mode.selectedIndex===1;
   const series=delta?[ [diff,'#00756b',false] ]:[
     [pair.baseline?.points||[],'#1859ab',true],[pair.candidate?.points||[],'#c45109',false]];
   const w=canvas.clientWidth,h=canvas.clientHeight,scale=window.devicePixelRatio||1;
   canvas.width=w*scale;canvas.height=h*scale;ctx.scale(scale,scale);
   let x0=Infinity,x1=-Infinity,y0=delta?0:Infinity,y1=delta?0:-Infinity;
   for(const [pts] of series)for(const [x,y] of pts){
     x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);
   }
   const width=item.scores?.[role.value]?.corridor_width;
   let band=[];
   if(width!=null&&diff.length){
     const base=pair.baseline.points;
     band=diff.map(([t])=>[t,delta?0:atTime(base,t)]);
     for(const [,y] of band){y0=Math.min(y0,y-width);y1=Math.max(y1,y+width)}
   }
   canvas.style.display=x0===Infinity?'none':'block';
   if(x0===Infinity||!w)return;
   if(x0===x1){x0--;x1++}if(y0===y1){y0--;y1++}
   const X=x=>72+(w-106)*(x-x0)/(x1-x0), Y=y=>h-34-(h-52)*(y-y0)/(y1-y0);
   ctx.font='12px Arial';ctx.fillStyle='#465c74';ctx.strokeStyle='#dce4ed';
   const ticks=w<500?2:5;
   for(let i=0;i<=ticks;i++){
     const x=x0+(x1-x0)*i/ticks, y=y0+(y1-y0)*i/ticks;
     ctx.beginPath();ctx.moveTo(72,Y(y));ctx.lineTo(w-34,Y(y));ctx.stroke();
     ctx.textAlign='right';ctx.fillText(+y.toPrecision(5),66,Y(y)+4,62);
     ctx.textAlign='center';ctx.fillText(+x.toPrecision(5),X(x),h-10,63);
   }
   if(band.length){
     ctx.beginPath();
     for(const [t,y] of band)ctx.lineTo(X(t),Y(y+width));
     for(const [t,y] of band.reverse())ctx.lineTo(X(t),Y(y-width));
     ctx.closePath();ctx.fillStyle='rgba(28,158,106,.18)';ctx.fill();
   }
   for(const [pts,color,dashed] of series.reverse()){
     ctx.strokeStyle=ctx.fillStyle=color;ctx.lineWidth=2.4;ctx.setLineDash(dashed?[7,4]:[]);
     ctx.beginPath();for(const [x,y] of pts)ctx.lineTo(X(x),Y(y));ctx.stroke();
     if(pts.length<150)for(const [x,y] of pts){
       ctx.beginPath();ctx.arc(X(x),Y(y),3,0,Math.PI*2);ctx.fill();
     }
   }
   if(knot){
     ctx.setLineDash([3,3]);ctx.lineWidth=1;ctx.strokeStyle='#13283f';
     ctx.beginPath();ctx.moveTo(X(knot[0]),10);ctx.lineTo(X(knot[0]),h-31);ctx.stroke();
     get('Read').textContent=(item.time?'Time = ':'X = ')+fmt(knot[0])+'   ·   ΔY = '+signed(knot[1]);
   }
 }
 function plot(selected){
   item=selected;
   pair=item.curves[role.value];
   get('Plot').hidden=role.hidden=mode.hidden=!pair;
   if(!pair)return;
   const peak=pair.peak, legend=get('Legend');
   mode.selectedIndex=0; mode.disabled=slider.hidden=!peak;
   slider.max=peak?pair.difference.length-1:0;
   slider.value=peak?pair.difference.findIndex(p=>p[0]===peak.x):0;
   get('Read').textContent='';legend.textContent='';
   const axes=item.time?'Time → '+role.value:item.kind==='MAT_024'&&role.value.startsWith('lcss')?'Plastic strain → stress':
      item.kind==='MAT_024'&&role.value==='lcsr'?'Strain rate → multiplier':'X → Y';
   get('Peak').textContent=axes+(peak?'   ·   Peak ΔY '+signed(peak.delta)+(item.time?' at time ':' at X = ')+fmt(peak.x):
      '   ·   No comparable interval');
   if(pair.minimum)get('Peak').textContent+=' · Min ΔY '+signed(pair.minimum.delta)+' at '+fmt(pair.minimum.x)
     +' · Max ΔY '+signed(pair.maximum.delta)+' at '+fmt(pair.maximum.x);
   for(const [s,name,cls] of [[pair.baseline,'┄ Baseline','baseLine'],[pair.candidate,'━ Candidate','newLine']]){
     put(legend,'small',(item.raw?name.slice(0,1):name)+'   '+(s?s.label+(s.warning?' · '+s.warning:''):'absent'),cls);
   }
   canvas.style.display='block';draw();
 }
 role.onchange=()=>plot(item);
 slider.oninput=mode.onchange=draw;
 window.addEventListener('resize',draw);
 return selected=>{
   role.textContent='';
   for(const key of Object.keys(selected.curves).sort((a,b)=>Number(!!selected.curves[b].changed)-Number(!!selected.curves[a].changed)||b.startsWith('lcss')-a.startsWith('lcss')))
     put(role,'option',key.toUpperCase()).value=key;
   plot(selected);
 };
 }
"""

SCRIPT = "(()=>{" + CHART + r"""
 const pick=el('matPick');
 let item;
 const plot=chart('mat');
 function select(){
   item=d.materials[pick.selectedIndex];
   el('matSource').textContent=item.sources.map((s,i)=>(s||'absent')+
      (item.parts[i].length?' · PID '+item.parts[i].join(', '):'')).join('  →  ');
   const rows=el('matRows');rows.textContent='';
   let count=0;
   const edited=p=>JSON.stringify(p.baseline)!==JSON.stringify(p.candidate);
   for(const [field,p] of Object.entries(item.properties).sort((a,b)=>edited(b[1])-edited(a[1]))){
     const row=put(rows,'tr','',edited(p)?'edited':'');
     if(edited(p))count++;
     for(const v of [field.toUpperCase(),p.baseline,p.candidate,signed(p.delta)])put(row,'td',fmt(v));
   }
   el('matSummary').textContent='Properties · '+count+' changed fields';
   plot(item);
 }
 for(const m of d.materials)put(pick,'option',(m.changed?'● ':'')+'MID '+m.mid+' · '+m.kind+(m.title?' · '+m.title:''));
 pick.onchange=select;
 select();
})();
"""
