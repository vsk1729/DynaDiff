"""Rank initial timestep estimates, independent of the bounded mesh preview."""
STYLE = """
#stepPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#stepPanel h2{font-size:19px;margin:0 0 6px}
#stepPanel nav,#stepPanel footer{margin:8px -4px}
#stepPanel .scroll{overflow:auto;max-height:430px}
#stepPanel td,#stepPanel th{padding:8px;min-width:95px;font-size:13px}
#stepPanel td:first-child{min-width:115px}
#stepPanel th{position:sticky;top:0}
#stepPanel td small{font:13px/1.5 Arial,sans-serif}
#stepPanel button{padding:6px 10px}
#stepPanel #stepStats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:8px;margin:10px 0}
#stepStats div{background:#eff4fa;border-radius:6px;padding:12px}
#stepStats strong{font-size:22px}
#stepTotal{margin-right:auto}
#stepPanel #stepWarnings{background:#fff1cf;padding:8px;margin:8px 0}
"""
PANEL = """
<section id="stepPanel">
<h2>Initial shell timestep</h2>
<small>Estimates in deck time units after TSSFAC, before mass scaling. Only supported shells contribute.
Check the solver output for the actual controlling element and added mass.</small>
<div id="stepStats"></div>
<div class="scroll"><table><thead><tr><th>Revision</th><th>Evaluated</th><th>TSSFAC</th><th>ISDO</th>
<th>DT2MS</th><th>Scaling</th><th>Target</th><th>Below</th></tr></thead><tbody id="stepControls"></tbody></table></div>
<div id="stepWarnings" hidden></div>
<nav><select id="stepOrder" aria-label="Timestep ranking"><option value="candidate">Candidate critical shells</option>
<option value="baseline">Baseline critical shells</option><option value="reductions">Largest % reductions</option>
<option value="newly_below">Newly below target</option></select>
<input id="stepQuery" type="search" placeholder="Find EID, PID or MID in ranking" aria-label="Search timestep ranking"></nav>
<div class="scroll" id="stepScroll"><table><thead><tr><th>Shell</th><th>Baseline</th><th>Candidate</th>
<th>Change</th><th>Length<br>old → new</th><th>Wave speed<br>old → new</th><th>Density factor<br>old → new</th></tr></thead>
<tbody id="stepRows"></tbody></table></div>
<footer><small id="stepTotal" aria-live="polite"></small><button id="stepPrev">Previous</button><button id="stepNext">Next</button></footer>
<small id="stepFocus" aria-live="polite"></small>
<small>Density factor is (target / estimate)² for shells below a supported negative DT2MS target.
This idealized local ratio cannot predict total added mass. Rankings use the full parsed shell mesh.</small>
</section>
"""
SCRIPT = r"""
(()=>{
 const t=d.timestep,order=el('stepOrder'),query=el('stepQuery'),warnings=el('stepWarnings');
 const fmt=x=>x==null?'—':typeof x==='number'?String(+x.toPrecision(6)):String(x);
 const time=x=>typeof x==='number'?x.toExponential(5).replace(/\.?0+e/,'e'):fmt(x);
 const pct=x=>x==null?'—':(x>0?'+':'')+fmt(x)+'%';
 function card(label,value,note,cls=''){
   const div=put(el('stepStats'),'div','');
   put(div,'small',label);put(div,'strong',value,cls);put(div,'small',note);
 }
 for(const [name,s] of [['Baseline',t.baseline],['Candidate',t.candidate]]){
   const c=s.controls,m=s.minimum,tr=put(el('stepControls'),'tr','');
   card(name+' minimum',time(m?.step),m?'EID '+m.eid+' · PID '+m.pid:'No estimate');
   for(const v of [name,s.evaluated+' / '+s.total,c.factor,c.isdo,time(c.dt2ms),c.mode,time(c.target),s.below])put(tr,'td',fmt(v));
   const notes=c.warnings.concat(Object.entries(s.issues).map(([k,n])=>n+' × '+k+' (e.g. EID '+s.issue_examples[k]+')'));
   if(!s.total)notes.push('No parsed shells');
   if(notes.length){warnings.hidden=false;put(warnings,'div',name+' · '+notes.join(' · '))}
 }
 const known=t.baseline.below!=null&&t.candidate.below!=null;
 card('Change in minimum',pct(t.minimum_change_pct),known?'Newly below target · '+t.counts.newly_below:'Target comparison unavailable',
      t.minimum_change_pct<0?'removed':'');
 let page=0,rows=[];const size=30;
 function draw(){
   const root=el('stepRows');root.textContent='';el('stepScroll').scrollTop=0;
   for(const r of rows.slice(page*size,(page+1)*size)){
     const tr=put(root,'tr',''),cell=put(tr,'td','');
     if(el('model')){
       const button=put(cell,'button','EID '+r.eid);
       button.title='Locate in 3D preview';
       button.onclick=()=>{
         const ev=new CustomEvent('timestepLocate',{detail:r.eid,cancelable:true});
         el('stepFocus').textContent=document.dispatchEvent(ev)?'EID '+r.eid+' is outside the available preview.':'';
       };
     }else put(cell,'div','EID '+r.eid);
     if(r.status!=='matched')put(cell,'small',r.status);
     for(const s of [r.baseline,r.candidate]){
       const td=put(tr,'td',time(s?.step),s?.below?'removed':'');
       if(s){put(td,'small','PID '+s.pid+' · MID '+s.mid);put(td,'small',s.source)}
       if(s?.below)put(td,'small','Below target','removed');
     }
     put(tr,'td',pct(r.change_pct),r.change_pct<0?'removed':r.change_pct>0?'added':'');
     for(const key of ['length','speed','density_ratio'])
       put(tr,'td',fmt(r.baseline?.[key])+' → '+fmt(r.candidate?.[key]));
   }
   const n=t.counts[order.value], kept=t.rankings[order.value].length;
   el('stepTotal').textContent=(order.value==='newly_below'&&!known?'Unavailable':
     rows.length?(page*size+1)+'–'+Math.min(rows.length,(page+1)*size)+' of '+rows.length:'No matching shells')+
     (kept<n?' · showing top '+kept+' of '+n+' before search':'');
   el('stepPrev').disabled=!page;el('stepNext').disabled=(page+1)*size>=rows.length;
 }
 function apply(){
   page=0;const q=query.value.trim();
   rows=t.rankings[order.value].filter(r=>!q||[r.eid,r.baseline?.pid,r.baseline?.mid,r.candidate?.pid,r.candidate?.mid].join(' ').includes(q));
   draw();
 }
 el('stepPrev').onclick=()=>{page--;draw()};el('stepNext').onclick=()=>{page++;draw()};
 query.oninput=order.onchange=apply;apply();
})();
"""
