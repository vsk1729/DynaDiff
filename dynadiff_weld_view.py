"""Offline, paginated connectivity review."""
STYLE = """
#weldPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#weldPanel h2{font-size:19px;margin:0 0 6px}
#weldPanel details{padding:0;margin:10px 0}
#weldPanel nav,#weldPanel footer{margin:8px -4px}
#weldPanel td,#weldPanel th{min-width:110px;padding:8px;font-size:13px}
#weldPanel td:first-child{min-width:132px}
#weldPanel small{font:13px/1.45 Arial,sans-serif}
#weldPanel .flag{color:#903a04;background:#fff1d9;padding:3px;margin-top:4px}
#weldPanel .wscroll{overflow:auto;max-height:460px}
#weldPanel th{position:sticky;top:0}
#weldPanel #weldTotal{margin:0 auto 0 0}
#weldPanel #weldStats{color:#14528b;font-weight:bold;margin-bottom:5px}
"""

PANEL = """
<section id="weldPanel">
<h2>Spotweld connectivity</h2>
<div id="weldStats"></div>
<small>Direct shared nodes on shells and non-weld solids only. Contacts and ties are outside this check.
Flags prompt review. Lengths use deck units.</small>
<details open><summary>Host PID pairs · two-node records with one host per end</summary>
<small>Counts include duplicates. Missing nodes and ambiguous or absent hosts are excluded.</small>
<div class="wscroll"><table><thead><tr><th>PID pair</th><th>Baseline</th><th>Candidate</th><th>Change</th></tr></thead>
<tbody id="weldPairs"></tbody></table></div></details>
<nav><input id="weldQuery" type="search" placeholder="Search weld, node, PID or flag" aria-label="Search welds">
<select id="weldFilter" aria-label="Show welds"><option value="all">All welds</option>
<option value="new">New flags</option><option value="flag">Candidate flags</option>
<option value="host">Host PID changes</option><option>modified</option><option>added</option>
<option>removed</option><option>unchanged</option></select></nav>
<div class="wscroll" id="weldScroll"><table><thead><tr><th>Weld</th><th>Baseline · node → PID</th>
<th>Candidate · node → PID</th><th>Changes</th></tr></thead><tbody id="weldRows"></tbody></table></div>
<footer><small id="weldTotal" aria-live="polite"></small>
<button id="weldBack">Previous</button><button id="weldNext">Next</button></footer>
</section>
"""

SCRIPT = r"""
(()=>{
 const w=d.welds, filter=el('weldFilter'), search=el('weldQuery'), size=30;
 const num=x=>+x.toPrecision(6);
 el('weldStats').textContent='Records '+w.baseline+' → '+w.candidate+'   ·   Flagged '+w.flagged.join(' → ')+
   '   ·   '+w.records.filter(r=>r.new_flags.length).length+' with new flags';
 for(const p of w.pairs){
   const tr=put(el('weldPairs'),'tr','');
   for(const v of [p.pids.join(' ↔ '),p.baseline,p.candidate,(p.delta>0?'+':'')+p.delta])put(tr,'td',v);
 }
 if(!w.pairs.length)el('weldPairs').closest('details').hidden=true;
 function side(tr,s){
   const td=put(tr,'td',s?'':'—');
   if(!s)return;
   s.nodes.forEach((n,i)=>put(td,'div',n+' → '+(s.hosts[i].join(', ')||'—')+(s.missing.includes(n)?' (missing)':'')));
   if(s.length!=null)put(td,'small','Length '+num(s.length));
   if(s.pid!=null)put(td,'small','Weld PID '+s.pid+' · MID '+s.mid+' · SECID '+(s.secid??'—'));
   put(td,'small',s.source);
   if(s.peers.length)put(td,'small','Also '+s.peers.join(', ')+(s.multiplicity>6?' …':''));
   if(s.issues.length)put(td,'small',s.issues.join(' · '),'flag');
 }
 let page=0, matches=[];
 function draw(){
   const root=el('weldRows');root.textContent='';el('weldScroll').scrollTop=0;
   for(const r of matches.slice(page*size,(page+1)*size)){
     const tr=put(root,'tr',''), name=put(tr,'td',r.kind.replace('SPOTWELD_','')+' '+r.id);
     put(name,'div',r.status,r.status);
     side(tr,r.baseline);side(tr,r.candidate);
     const td=put(tr,'td',r.reasons.join(' · '));
     for(const m of r.motion)put(td,'small','Node '+m.node+' moved '+num(m.distance));
     if(r.status==='modified')for(const [field,values] of Object.entries(r.fields))
       put(td,'small',field.toUpperCase()+' '+values.map(v=>v??'—').join(' → '));
   }
   el('weldTotal').textContent=matches.length? (page*size+1)+'–'+Math.min(matches.length,(page+1)*size)+' of '+matches.length:'No matching welds';
   el('weldBack').disabled=!page;el('weldNext').disabled=(page+1)*size>=matches.length;
 }
 function apply(){
   const f=filter.value,q=search.value.trim().toLowerCase();page=0;
   matches=w.records.filter(r=>{
     if(!(f==='all'||f===r.status||(f==='new'&&r.new_flags.length)||(f==='flag'&&r.candidate?.issues.length)||
        (f==='host'&&r.reasons.includes('host PIDs'))))return false;
     if(!q)return true;
     const terms=[r.kind,r.id,...r.reasons];
     for(const s of [r.baseline,r.candidate])if(s)terms.push(s.pid,s.mid,s.source,...s.nodes,...s.hosts.flat(),...s.issues);
     return terms.join(' ').toLowerCase().includes(q);
   });draw();
 }
 el('weldBack').onclick=()=>{page--;draw()};el('weldNext').onclick=()=>{page++;draw()};
 search.oninput=filter.onchange=apply;apply();
})();
"""
