"""Review explicit references and connected components offline."""
STYLE = """
#integrityPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#integrityPanel h2{font-size:19px;margin:0 0 6px}
#integrityPanel nav,#integrityPanel footer{margin:8px -4px}
#integrityPanel .scroll{overflow:auto;max-height:420px}
#integrityPanel td,#integrityPanel th{padding:8px;min-width:110px;font-size:13px}
#integrityPanel th{position:sticky;top:0}
#integrityPanel button{padding:6px}
#integrityPanel details{padding:0;margin:10px 0}
#integrityStats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(145px,100%),1fr));gap:8px;margin:10px 0}
#integrityStats div{background:#eff4fa;border-radius:6px;padding:10px}
#integrityStats strong{font-size:22px}
#integrityTotal{margin-right:auto}
#integrityNotice{background:#fff1cf;padding:8px}
"""
PANEL = """
<section id="integrityPanel">
<h2>Deck integrity</h2>
<small>Baseline → candidate · Explicit references and shared nodes on shells, beams and solids.
Mesh orphans and separate components may be intentional. Check constraints and contact definitions.</small>
<div id="integrityStats"></div>
<p id="integrityNotice" hidden></p>
<details id="integrityTopology"><summary id="integrityCaption"></summary>
<small>Components are identified by a representative element. Splits and merges follow retained element IDs.</small>
<div class="scroll"><table><thead><tr><th>Revision</th><th>Representative</th><th>Elements</th>
<th>Part IDs</th><th>Matches in other deck</th></tr></thead><tbody id="integrityParts"></tbody></table></div>
</details>
<nav><input id="integrityQuery" type="search" aria-label="Search findings" placeholder="Find an ID, field or file">
<select id="integrityStatus" aria-label="Finding status"><option value="">All findings</option>
<option>new</option><option>existing</option><option>resolved</option></select>
<select id="integrityType" aria-label="Check"><option value="">All checks</option>
<option>missing reference</option><option>duplicate connectivity</option><option>mesh orphan</option></select></nav>
<div class="scroll" id="integrityScroll"><table><thead><tr><th>Status</th><th>Check</th><th>Record</th><th>Field / target</th>
<th>Baseline</th><th>Candidate</th></tr></thead><tbody id="integrityRows"></tbody></table></div>
<footer><small id="integrityTotal" aria-live="polite"></small><button id="integrityPrev">Previous</button>
<button id="integrityNext">Next</button></footer>
<small id="integrityFocus" aria-live="polite"></small>
</section>
"""
SCRIPT = r"""
(()=>{
 const v=d.integrity,a=v.baseline,b=v.candidate,filter=el('integrityStatus'),type=el('integrityType'),
       query=el('integrityQuery'),size=30,notes=[];
 for(const [name,num,cls] of [['Findings',a.total+' → '+b.total],['New',v.counts.new||0,'removed'],
     ['Existing',v.counts.existing||0],['Resolved',v.counts.resolved||0,'added'],
     ['Components',a.component_count+' → '+b.component_count]]){
   const box=put(el('integrityStats'),'div','');put(box,'small',name);put(box,'strong',num,cls);
 }
 el('integrityCaption').textContent='Mesh connectivity · Splits '+v.splits+' · Merges '+v.merges;
 function record(tr,kind,id){
   const cell=put(tr,'td',''),label=kind+' '+id;
   if(el('model')&&['ELEMENT_SHELL','ELEMENT_BEAM','ELEMENT_SOLID'].includes(kind)){
     const button=put(cell,'button',label.replace('ELEMENT_',''));
     button.title='Locate in 3D preview';
     button.onclick=()=>{
       const detail={kind:kind.slice(8).toLowerCase(),id};
       const event=new CustomEvent('integrityLocate',{detail,cancelable:true});
       el('integrityFocus').textContent=document.dispatchEvent(event)?label+' is outside the available preview.':'';
     };
   }else cell.textContent=label;
 }
 for(const [name,side] of [['Baseline',a],['Candidate',b]]){
   for(const [k,n] of Object.entries(side.skipped))notes.push(name+' · '+k+' × '+n);
   if(side.components.length<side.component_count)notes.push(name+' · showing '+side.components.length+' largest components');
   for(const c of side.components){
     const tr=put(el('integrityParts'),'tr','');
     put(tr,'td',name);record(tr,c.kind,c.eid);put(tr,'td',c.elements);
     put(tr,'td',c.pids.join(', '));
     const text=c.matches.map(([kind,id])=>kind.replace('ELEMENT_','')+' '+id).join(', ');
     put(tr,'td',(c.matches.length>1?(side===a?'Split · ':'Merge · '):'')+(text||'No retained EIDs'));
   }
 }
 if(v.omitted)notes.push(v.omitted+' findings omitted. Use --integrity-limit 0 for all.');
 if(notes.length){el('integrityNotice').hidden=false;el('integrityNotice').textContent=notes.join(' / ')}
 let page=0,rows=[];
 function draw(){
   const root=el('integrityRows');root.textContent='';el('integrityScroll').scrollTop=0;
   for(const r of rows.slice(page*size,(page+1)*size)){
     const tr=put(root,'tr','');
     put(tr,'td',r.status,r.status==='new'?'removed':r.status==='resolved'?'added':'');
     put(tr,'td',r.check);record(tr,r.kind,r.id);
     put(tr,'td',r.target?r.field+' → '+r.target+' '+r.value:'—');
     put(tr,'td',r.baseline||'—');put(tr,'td',r.candidate||'—');
   }
   el('integrityTotal').textContent=rows.length?(page*size+1)+'–'+Math.min(rows.length,(page+1)*size)+' of '+rows.length:'No matching findings';
   el('integrityPrev').disabled=!page;el('integrityNext').disabled=(page+1)*size>=rows.length;
 }
 function apply(){
   page=0;const q=query.value.trim().toLowerCase();
   rows=v.records.filter(r=>(!filter.value||filter.value===r.status)&&(!type.value||type.value===r.check)&&
     (!q||Object.values(r).join(' ').toLowerCase().includes(q)));draw();
 }
 query.oninput=filter.onchange=type.onchange=apply;
 el('integrityPrev').onclick=()=>{page--;draw()};el('integrityNext').onclick=()=>{page++;draw()};apply();
})();
"""
