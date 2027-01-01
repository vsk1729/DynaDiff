"""Offline boundary condition and load history review."""
STYLE = """
#loadPanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#loadPanel h2{font-size:19px;margin:0 0 6px}
#loadPanel nav{margin:10px -4px;flex-wrap:wrap}
#loadPanel nav>*{max-width:96%}
#loadCount{margin-left:auto}
#loadRows{max-height:530px;overflow:auto}
#loadRows article{border-top:1px solid #dce5ee;display:grid;grid-template-columns:36% 1fr;
gap:16px;padding:14px 4px;font-size:14px;line-height:1.5}
#loadRows strong{font-size:14px;display:block;margin-top:5px}
#loadRows span{display:inline-block;font-weight:bold;padding:2px 7px;background:#e5eff9;color:#175795;border-radius:5px}
#loadRows .removed{background:#ffe4e4;color:#9c2635}
#loadRows .indirect{background:#d8f5f1;color:#125e59}
#loadRows .peak{color:#0b625c;font-weight:bold}
#loadPanel .notice{background:#fff1ce;color:#65420a;padding:5px}
@media(max-width:650px){#loadRows article{grid-template-columns:1fr;gap:6px}}
"""
PANEL = """
<section id="loadPanel">
<h2>Boundary conditions and loads</h2>
<div id="loadSummary"></div>
<small>Indirect changes come from referenced sets or curves. Peak Δ compares SF-scaled inputs over the shared X interval in deck units. Explicit membership only.</small>
<div id="loadScope"></div>
<nav><select id="loadGroup" aria-label="Load family"><option value="">All families</option></select>
<select id="loadStatus" aria-label="Change type"><option value="">All changes and warnings</option></select>
<input id="loadFind" type="search" placeholder="Keyword or ID" aria-label="Search loads">
<button id="loadReset">Reset</button><small id="loadCount" aria-live="polite"></small></nav>
<div id="loadRows"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.loads, group=el('loadGroup'), status=el('loadStatus'), query=el('loadFind'), body=el('loadRows');
 const show=v=>v==null?'—':String(v), fmt=v=>Number(v.toPrecision(6));
 el('loadSummary').textContent=Object.entries(r.counts).map(([k,v])=>v+' '+k).join(' · ')||'No supported cards';
 for(const [side,items] of Object.entries(r.skipped))for(const [k,v] of Object.entries(items))
   put(el('loadScope'),'small',side+' · '+v+' × '+k+' outside this review','notice');
 for(const [node,key] of [[group,'group'],[status,'status']])
   for(const v of [...new Set(r.records.map(x=>x[key]))].sort()) put(node,'option',v).value=v;
 function draw(){
   const term=query.value.trim().toLowerCase();
   const rows=r.records.filter(x=>(!group.value||group.value===x.group)&&(!status.value||status.value===x.status)
     &&(!term||JSON.stringify(x).toLowerCase().includes(term)));
   el('loadCount').textContent=rows.length+' of '+r.records.length+' records';
   body.textContent='';
   if(!rows.length)put(body,'small','No matching changes or warnings');
   let index=0;
   function more(){
     for(const x of rows.slice(index,index+100)){
       const card=put(body,'article',''),left=put(card,'div',''),right=put(card,'div','');
       put(left,'span',x.status+' · '+x.group,x.status);
       put(left,'strong',x.kind+' '+x.id);
       put(left,'small',show(x.baseline)+' → '+show(x.candidate));
       put(left,'small',Object.entries(x.context).map(([k,v])=>k.toUpperCase()+' '+v).join(' · '));
       for(const [k,[a,b]] of Object.entries(x.fields))put(right,'div',k.toUpperCase()+'  '+show(a)+' → '+show(b));
       for(const [k,s] of Object.entries(x.sets)){
         put(right,'div',k.toUpperCase()+' '+show(s.baseline)+' → '+show(s.candidate)+' · members '+show(s.baseline_count)+' → '+show(s.candidate_count));
         for(const key of ['lost','gained'])if(s[key])put(right,'div',key+' '+s[key]+' · '+s[key+'_examples'].map(show).join(', ')+(s[key]>10?' …':''));
       }
       for(const [k,c] of Object.entries(x.curves)){
         put(right,'div',k.toUpperCase()+' '+show(c.baseline)+' → '+show(c.candidate)+(c.changed?' · definition changed':''));
         if(c.peak)put(right,'div','Peak Δ '+fmt(c.peak.delta)+' at X = '+fmt(c.peak.x),'peak');
       }
       for(const warning of x.warnings)put(right,'div',warning,'notice');
     }
     index+=100;
     if(index<rows.length){const button=put(body,'button','Show more');button.onclick=()=>{button.remove();more()}}
   }
   more();body.scrollTop=0;
 }
 group.onchange=status.onchange=query.oninput=draw;
 el('loadReset').onclick=()=>{group.value=status.value=query.value='';draw()};
 draw();
})();
"""
