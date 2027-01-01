"""Inspect proposed mesh correspondence independently of the ordinary ID diff."""
STYLE = """
#matchPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#matchPanel h2{font-size:19px;margin:0 0 6px}
#matchPanel nav,#matchPanel footer{margin:8px -4px}
#matchPanel .scroll{overflow:auto;max-height:410px}
#matchPanel td,#matchPanel th{padding:8px;min-width:92px;font-size:13px}
#matchPanel td:first-child{min-width:95px}
#matchPanel td:nth-child(4){min-width:125px}
#matchPanel td:nth-child(2),#matchPanel td:nth-child(3){min-width:116px}
#matchPanel th{position:sticky;top:0}
#matchPanel button{padding:6px}
#matchPanel .edit{background:#fff1cf;color:#753a06}
#matchPanel #matchStats{font-weight:bold;color:#14528b;margin:6px 0}
#matchTotal{margin-right:auto}
"""
PANEL = """
<section id="matchPanel">
<h2>Mesh matching after renumbering</h2>
<div id="matchStats"></div>
<small>Proposed pairs by position, connectivity and complete part membership.
The ordinary diff and other checks still use original IDs. Edits apply to the paired cards only.</small>
<div class="scroll"><table><thead><tr><th>Kind</th><th>Old → new count</th><th>Matched</th>
<th>Renumbered</th><th>With edits</th><th>Ambiguous<br>old / new</th><th>Other unpaired<br>old / new</th></tr></thead>
<tbody id="matchSummary"></tbody></table></div>
<nav><input id="matchQuery" type="search" placeholder="ID, field or file" aria-label="Search mesh matches">
<select id="matchKind" aria-label="Entity family"><option value="">All kinds</option></select>
<select id="matchStatus" aria-label="Match status"><option value="">All results</option>
<option value="flagged">Unverified references</option><option value="edited">Matched with edits</option><option value="clean">Renumbered without card edits</option>
<option>renumbered</option><option>same ID</option><option>ambiguous</option><option>unmatched</option><option>unresolved</option></select></nav>
<div id="matchScroll" class="scroll"><table><thead><tr><th>Kind</th><th>Baseline ID</th><th>Candidate ID</th>
<th>Result</th><th>Evidence</th><th>Card edits</th></tr></thead><tbody id="matchRows"></tbody></table></div>
<footer><small id="matchTotal" aria-live="polite"></small><button id="matchPrev">Previous</button>
<button id="matchNext">Next</button></footer><small id="matchFocus" aria-live="polite"></small>
</section>
"""
SCRIPT = r"""
(()=>{
 const m=d.match,filter=el('matchStatus'),kind=el('matchKind'),query=el('matchQuery'),size=30;
 const short=k=>k.replace('ELEMENT_',''),fmt=x=>Array.isArray(x)?x.join(', '):x??'—';
 const label=(k,id)=>k==='NODE'?'NID '+id:k==='PART'?'PID '+id:'EID '+id;
 el('matchStats').textContent='Node radius '+m.tolerance+' in deck units'+
    (m.omitted?' · '+m.omitted+' rows omitted. Use --match-limit 0 for all.':'');
 for(const [k,c] of Object.entries(m.summary)){
   if(!c.baseline&&!c.candidate)continue;
   put(kind,'option',short(k)).value=k;
   const tr=put(el('matchSummary'),'tr','');
   for(const v of [short(k),c.baseline+' → '+c.candidate,c.matched,c.renumbered,c.edited,c.ambiguous.join(' / '),
     c.unmatched.map((x,i)=>x+c.unresolved[i]).join(' / ')])put(tr,'td',v);
 }
 let page=0,rows=[];
 function entity(tr,r,i){
   const td=put(tr,'td',''),id=i?r.candidate:r.baseline;
   if(id==null){td.textContent='—';return}
   if(el('model')&&r.kind.startsWith('ELEMENT_')){
     const button=put(td,'button',label(r.kind,id));
     button.title='Locate in '+(i?'candidate':'baseline')+' preview';
     button.onclick=()=>{
       const detail={kind:short(r.kind).toLowerCase(),id,revision:i?'new':'old'};
       el('matchFocus').textContent=document.dispatchEvent(new CustomEvent('matchLocate',{detail,cancelable:true}))?
         label(r.kind,id)+' is outside the available preview.':'';
     };
   }else td.textContent=label(r.kind,id);
   put(td,'small',r.sources[i]);
 }
 function draw(){
   const root=el('matchRows');root.textContent='';el('matchScroll').scrollTop=0;
   for(const r of rows.slice(page*size,(page+1)*size)){
     const tr=put(root,'tr','');
     put(tr,'td',short(r.kind));entity(tr,r,0);entity(tr,r,1);
     put(tr,'td',r.status,r.status==='ambiguous'?'removed':'');
     put(tr,'td',r.reason+(r.distance?' · Δ '+Number(r.distance.toPrecision(7)):''));
     const edits=Object.entries(r.fields),td=put(tr,'td',edits.length?'':'—',edits.length?'edit':'');
     for(const w of r.warnings)put(td,'small',w,'removed');
     for(const [field,pair] of edits)put(td,'div',field.toUpperCase()+' '+pair.map(fmt).join(' → '));
   }
   el('matchTotal').textContent=rows.length?(page*size+1)+'–'+Math.min(rows.length,(page+1)*size)+' of '+rows.length:'No matching rows';
   el('matchPrev').disabled=!page;el('matchNext').disabled=(page+1)*size>=rows.length;
 }
 function apply(){
   page=0;const q=query.value.trim().toLowerCase(),f=filter.value;
   rows=m.records.filter(r=>{
     if(kind.value&&r.kind!==kind.value)return false;
     const edited=Object.keys(r.fields).length>0;
     if(f==='edited'&&!edited)return false;
     if(f==='flagged'&&!r.warnings.length)return false;
     if(f==='clean'&&(edited||r.warnings.length||r.status!=='renumbered'))return false;
     if(f&&!['edited','clean','flagged'].includes(f)&&f!==r.status)return false;
     return !q||[r.baseline,r.candidate,r.kind,...r.sources,...Object.keys(r.fields)].join(' ').toLowerCase().includes(q);
   });draw();
 }
 query.oninput=filter.onchange=kind.onchange=apply;
 el('matchPrev').onclick=()=>{page--;draw()};el('matchNext').onclick=()=>{page++;draw()};apply();
})();
"""
