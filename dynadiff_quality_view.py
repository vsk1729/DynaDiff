"""Offline quality summary and paginated shell details."""
STYLE = """
#qualityPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#qualityPanel h2{font-size:19px;margin:0 0 6px}
#qualityPanel nav,#qualityPanel footer{margin:8px -4px}
#qualityPanel .scroll{overflow:auto;max-height:445px}
#qualityPanel td,#qualityPanel th{padding:8px;min-width:105px;font-size:13px}
#qualityPanel td:first-child{min-width:130px}
#qualityPanel th{position:sticky;top:0}
#qualityPanel td small{font:13px/1.5 Arial,sans-serif}
#qualityPanel .bad{background:#fff0e4;color:#963619}
#qualityPanel .good{background:#e2f7ef;color:#00624c}
#qualityPanel button{padding:6px 10px}
#qualityPanel #qualityStats{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}
#qualityStats div{flex:1;min-width:120px;background:#eff4fa;border-radius:6px;padding:10px}
#qualityStats strong{font-size:21px}
#qualityTotal{margin-right:auto}
#qualityPanel #qualityNotice{background:#fff1cf;padding:8px}
"""
PANEL = """
<section id="qualityPanel">
<h2>Shell quality regression</h2>
<small>Full parsed shell meshes · Baseline → candidate · Angles in degrees, lengths in deck units</small>
<div id="qualityStats"></div>
<div class="scroll"><table><thead><tr><th>Check</th><th>Limit</th><th>Failing shells</th><th>Worst baseline</th><th>Worst candidate</th></tr></thead>
<tbody id="qualitySummary"></tbody></table></div>
<small>Aspect uses longest / shortest edge. Skew is maximum corner deviation from 60° or 90°.
Warpage uses the larger angle between face normals across the two quad diagonals.</small>
<p id="qualityNotice" hidden></p>
<nav><input id="qualityQuery" type="search" placeholder="EID, PID or check" aria-label="Find shell">
<select id="qualityFilter" aria-label="Quality status"><option value="">All review rows</option></select>
<select id="qualityMetric" aria-label="Quality check"><option value="">All checks</option></select></nav>
<div class="scroll" id="qualityScroll"><table><thead><tr><th>Shell / part</th><th>Result</th><th>Aspect</th>
<th>Warpage °</th><th>Skew °</th><th>Min edge</th></tr></thead><tbody id="qualityRows"></tbody></table></div>
<footer><small id="qualityTotal" aria-live="polite"></small><button id="qualityBack">Previous</button>
<button id="qualityNext">Next</button></footer>
<small id="qualityFocus" aria-live="polite"></small>
</section>
"""
SCRIPT = r"""
(()=>{
 const q=d.quality,a=q.baseline,b=q.candidate,filter=el('qualityFilter'),metric=el('qualityMetric'),
       query=el('qualityQuery'),size=30,names={aspect:'Aspect',warpage:'Warpage °',skew:'Skew °',min_edge:'Min edge'};
 const fmt=v=>v==null?'—':String(+v.toPrecision(7));
 const pair=(x,y)=>x+' → '+y;
 for(const [title,value,cls] of [['Shells',pair(a.total,b.total)],['Failing',pair(a.failed,b.failed)],
    ['New failures',q.counts['new failure']||0,'removed'],['Resolved',q.counts.resolved||0,'added'],
    ['Unassessed',pair(a.unassessed,b.unassessed)]]){
   const box=put(el('qualityStats'),'div','');put(box,'small',title);put(box,'strong',value,cls);
 }
 for(const [key,title] of Object.entries({...names,geometry:'Invalid shape'})){
   const row=put(el('qualitySummary'),'tr',''),limit=q.limits[key];
   const worst=s=>s.worst[key]?fmt(s.worst[key].value)+' · EID '+s.worst[key].eid:'—';
   for(const v of [title,key==='geometry'?'Always':limit==null?'Off':(key==='min_edge'?'≥ ':'≤ ')+fmt(limit),
        pair(a.checks[key]||0,b.checks[key]||0),worst(a),worst(b)])put(row,'td',v);
   put(metric,'option',title).value=key;
 }
 if(q.omitted||!b.total||a.unassessed||b.unassessed){
   const n=el('qualityNotice');n.hidden=false;
   n.textContent=[q.omitted?q.omitted+' detail rows omitted. Use --quality-limit 0 for all.':'',
      !b.total?'No candidate shells.':'',a.unassessed||b.unassessed?'Some shells could not be evaluated. Check missing nodes and element types.':''].join(' ');
 }
 for(const status of new Set(q.records.map(r=>r.status)))put(filter,'option',status).value=status;
 let page=0,rows=[];
 function draw(){
   const root=el('qualityRows');root.textContent='';el('qualityScroll').scrollTop=0;
   for(const r of rows.slice(page*size,(page+1)*size)){
     const tr=put(root,'tr',''),s=r.baseline,t=r.candidate,cell=put(tr,'td','');
     if(el('model')){
       const btn=put(cell,'button','EID '+r.eid);
       btn.title='Locate in 3D preview';
       btn.onclick=()=>{
         const event=new CustomEvent('qualityLocate',{detail:r.eid,cancelable:true});
         el('qualityFocus').textContent=document.dispatchEvent(event)?'EID '+r.eid+' is outside the available preview.':'';
       };
     }else put(cell,'div','EID '+r.eid);
     put(cell,'small','PID '+(s&&t&&s.pid!==t.pid?pair(s.pid,t.pid):(t||s).pid));
     put(cell,'small',pair(s?.source||'—',t?.source||'—'));
     const label=put(tr,'td',r.status,r.new_checks.length||r.status==='added failing'?'removed':r.status==='resolved'?'added':'');
     if(r.new_checks.length)put(label,'small','New · '+r.new_checks.map(k=>names[k]||k).join(', '));
     if(r.cleared_checks.length)put(label,'small','Cleared · '+r.cleared_checks.map(k=>names[k]||k).join(', '));
     if(s?.error)put(label,'small','Baseline · '+s.error);
     if(t?.error)put(label,'small','Candidate · '+t.error);
     for(const k of Object.keys(names)){
       const td=put(tr,'td',pair(fmt(s?.values?.[k]),fmt(t?.values?.[k])),
         t?.failed.includes(k)?'bad':r.cleared_checks.includes(k)?'good':'');
       if(r.worse.includes(k)||r.better.includes(k))
         put(td,'small','Δ '+(r.delta[k]>0?'+':'')+fmt(r.delta[k]),r.worse.includes(k)?'removed':'added');
     }
   }
   el('qualityTotal').textContent=rows.length?(page*size+1)+'–'+Math.min(rows.length,(page+1)*size)+' of '+rows.length:'No matching review rows';
   el('qualityBack').disabled=!page;el('qualityNext').disabled=(page+1)*size>=rows.length;
 }
 function apply(){
   page=0;const f=filter.value,m=metric.value,text=query.value.trim().toLowerCase();
   rows=q.records.filter(r=>{
     if(f&&f!==r.status)return false;
     const keys=[...r.worse,...r.better,...(r.baseline?.failed||[]),...(r.candidate?.failed||[])];
     return (!m||keys.includes(m))&&(!text||[r.eid,r.baseline?.pid,r.candidate?.pid,...keys.map(k=>names[k]||k)].join(' ').toLowerCase().includes(text));
   });draw();
 }
 query.oninput=filter.onchange=metric.onchange=apply;
 el('qualityBack').onclick=()=>{page--;draw()};el('qualityNext').onclick=()=>{page++;draw()};apply();
})();
"""
