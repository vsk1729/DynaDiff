"""Offline contact explorer. All deck text is inserted via textContent."""
STYLE = """
#contactPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#contactPanel h2{font-size:19px;margin:0 0 6px}
#contactPanel h3{font-size:16px;margin:10px 0 4px}
#contactPanel nav{margin:8px -4px}
#contactPanel #contactPick{max-width:100%;width:100%}
#contactPanel .sides{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:10px}
#contactPanel .side{background:#f2f6fa;padding:8px 14px;border-radius:7px;min-width:0}
#contactPanel .side h3{margin:0 0 5px}
#contactPanel .issues{color:#873d05;background:#fff1d9;padding:5px;margin:4px 0}
#contactPanel #contactStats{font-weight:bold;color:#14528b}
#contactPanel .scroll{overflow:auto;max-height:290px}
#contactPanel td,#contactPanel th{min-width:75px;padding:7px}
#contactPanel summary{font-size:14px}
#contactPanel details{margin:5px 0;padding:7px}
"""

PANEL = """
<section id="contactPanel">
<h2>Contact interaction review</h2>
<div id="contactStats"></div>
<div id="contactScope"></div>
<small>Explicit selections in the input deck. Pair counts describe possible combinations only.
Geometry, activation and solver contact search are outside this check.</small>
<nav><input id="contactQuery" type="search" placeholder="Contact ID, title, field or changed member" aria-label="Search contacts">
<select id="contactFilter" aria-label="Filter contacts"><option value="">All contacts</option>
<option value="loss">Membership loss</option><option value="gain">Membership gain</option>
<option value="friction">Friction</option><option value="penalty">Penalty</option>
<option value="review">Review flags</option><option value="modified">Modified</option>
<option value="removed">Removed</option><option value="added">Added</option></select></nav>
<select id="contactPick" aria-label="Select contact"></select>
<div id="contactBody" aria-live="polite"></div>
</section>
"""

SCRIPT = r"""
(()=>{
 const c=d.contacts, query=el('contactQuery'), filter=el('contactFilter'), pick=el('contactPick'),
       body=el('contactBody'), scope=el('contactScope');
 const fmt=v=>Array.isArray(v)?'('+v.join(', ')+')':v??'—';
 function ids(parent,label,items,cls){
   if(!items.length)return;
   const text=items.slice(0,40).map(fmt).join(', ');
   put(parent,'div',label+' ('+items.length+') · '+text+(items.length>40?' … full list in JSON':''),cls);
 }
 el('contactStats').textContent='Records '+c.baseline+' → '+c.candidate+' · '+(c.counts.modified||0)+
   ' modified · '+c.records.filter(r=>r.tags.includes('loss')).length+' with membership loss';
 if(c.lost_pids===null)put(scope,'small','Deck-wide PID comparison unavailable because a surface is unresolved or changed domain.','issues');
 else{
   ids(scope,'PIDs absent from all revised explicit part selections',c.lost_pids,'removed');
   ids(scope,'New PIDs across explicit part selections',c.gained_pids,'added');
 }
 let matches=[];
 function show(){
   body.textContent='';
   const r=matches[pick.selectedIndex];
   if(!r){put(body,'p','No matching contacts');return}
   const revisions=[r.baseline,r.candidate];
   put(body,'h3',r.kind+' · '+r.id);
   put(body,'small',revisions.map(s=>s?s.source:'absent').join(' → '));
   if(r.tags.length)put(body,'div',r.tags.join(' · '));
   revisions.forEach((s,i)=>{
     if(s&&s.issues.length)put(body,'small',(i?'Candidate':'Baseline')+' · '+s.issues.join(' / '),'issues');
   });
   if(r.pairs){
     const p=r.pairs;
     put(body,'p','Potential PID pairs '+p.baseline+' → '+p.candidate+' · '+p.lost+' lost · '+p.gained+' gained');
   }
   if(r.pair_examples)for(const key of ['lost','gained']){
     const examples=r.pair_examples[key];
     if(examples.length)put(body,'small','PID pairs '+key+' · '+examples.map(p=>p.join(r.sides.B?' → ':' ↔ ')).join(', ')+
       (examples.length<r.pairs[key]?' …':''));
   }
   const grid=put(body,'div','','sides');
   for(const [letter,delta] of Object.entries(r.sides)){
     const box=put(grid,'div','','side');
     put(box,'h3','Side '+letter);
     revisions.forEach((s,i)=>{
       const v=s?.sides[letter];
       put(box,'div',(i?'Candidate':'Baseline')+' · '+(v?(v.group||'Type '+fmt(v.type))+' '+fmt(v.id)+
         ' · '+(v.count===null?'unresolved':v.count+(v.count===1?' member':' members')):'absent'));
       if(v?.source)put(box,'small',v.source);
       if(v?.examples.length)put(box,'small','Undefined IDs · '+v.examples.join(', '),'removed');
     });
     if(!delta)put(box,'small','No comparable membership');
     else{
       ids(box,'Lost '+delta.domain,delta.lost,'removed');
       ids(box,'Gained '+delta.domain,delta.gained,'added');
       if(!delta.lost.length&&!delta.gained.length)put(box,'small','No membership change');
     }
   }
   if(!Object.keys(r.fields).length){
     put(body,'small','No direct contact field edits');return;
   }
   put(body,'h3','Contact fields');
   const table=put(put(body,'div','','scroll'),'table','');
   const head=put(table,'tr','');
   for(const name of ['Field','Baseline','Candidate'])put(head,'th',name);
   for(const [k,p] of Object.entries(r.fields)){
     const tr=put(table,'tr','');
     for(const v of [k.toUpperCase(),...p])put(tr,'td',fmt(v));
   }
 }
 function apply(){
   const f=filter.value, q=query.value.trim().toLowerCase();
   matches=c.records.filter(r=>{
     if(f&&r.status!==f&&!r.tags.includes(f))return false;
     if(!q)return true;
     const title=[r.kind,r.id,r.baseline?.heading,r.candidate?.heading,...Object.keys(r.fields)].join(' ');
     return title.toLowerCase().includes(q)||Object.values(r.sides).some(s=>s&&
       [s.lost,s.gained].some(list=>list.some(x=>String(fmt(x)).includes(q))));
   });
   pick.textContent='';pick.hidden=!matches.length;
   for(const r of matches)put(pick,'option',r.id+' · '+(r.candidate?.heading||r.baseline?.heading||r.kind)+' · '+r.status);
   show();
 }
 query.oninput=filter.onchange=apply;pick.onchange=show;apply();
})();
"""
