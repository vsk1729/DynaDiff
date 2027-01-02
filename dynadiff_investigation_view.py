"""Offline solver evidence browser."""
STYLE = """
#investigation{padding:18px;margin:16px 0;overflow-wrap:anywhere}
#investigation h2{font-size:21px;margin:0}
#investigation h3{font-size:16px;margin:12px 0 5px}
#investigation strong{font-size:16px}
#invMeta{font-weight:bold;color:#154872;margin:5px 0}
#invNotes{color:#914209}
#investigation .controls{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
#invLayout{display:grid;grid-template-columns:minmax(0,36%) minmax(0,1fr);gap:14px}
#invList{overflow:auto;max-height:460px}
#invList button{display:block;width:100%;text-align:left;margin:0 0 5px;border-left:4px solid #5381aa}
#invList button.urgent{border-left-color:#bc4134}
#invList button[aria-pressed=true]{background:#e5f1ff;box-shadow:inset 0 0 0 1px #236295}
#invList span{display:block;font-size:13px}
#invDetail{background:#f3f7fb;padding:14px;min-width:0;border-radius:6px}
#invDetail .entry{padding:8px 10px;margin-top:5px;background:white;border-left:3px solid #9eb5cb}
#invDetail .edited{border-left-color:#db831a;background:#fff4df}
#invDetail .note{color:#903e1c;font-weight:bold;margin:5px 0}
#invLocate{background:#13578c;color:white;margin-top:9px;padding:7px 13px}
#invDetail code{display:block;white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:740px){#invLayout{grid-template-columns:100%}#invList{max-height:185px}}
"""
PANEL = """
<section id="investigation">
<h2>Solver investigation</h2><div id="invMeta"></div>
<small>Ranked observations and related candidate deck edits. Verify the run and ID mapping before drawing conclusions.</small>
<div id="invNotes"></div>
<div class="controls">
<select id="invCategory" aria-label="Observation type"><option value="">All observations</option></select>
<input type="search" id="invQuery" placeholder="Find a part, ID, message or keyword" aria-label="Search solver evidence">
<label><input type="checkbox" id="invEdits" style="min-width:0"> Linked edits only</label>
</div>
<small id="invCount"></small>
<div id="invLayout"><div id="invList"></div><div id="invDetail" aria-live="polite"></div></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.investigation,category=el('invCategory'),query=el('invQuery'),edits=el('invEdits');
 const list=el('invList'),detail=el('invDetail');
 const fmt=v=>v==null?'—':typeof v==='number'?String(+v.toPrecision(8)):JSON.stringify(v);
 el('invMeta').textContent=r.baseline+' → '+r.candidate+' · '+r.total+' observations · '+
   (r.hg_limit==null?'No hourglass limit set':'Hourglass review above '+fmt(r.hg_limit)+'%');
 for(const w of r.warnings)put(el('invNotes'),'small',w);
 for(const c of new Set(r.findings.map(x=>x.category)))put(category,'option',c);
 function show(f,button){
   for(const b of list.children)b.setAttribute('aria-pressed',String(b===button));
   detail.textContent='';
   put(detail,'strong',f.observed);
   put(detail,'small',f.source+' · '+f.status+(f.count?' · '+f.count+' occurrence(s)':''));
   const loc=d.scene?.locations?.[f.rank];
   if(loc?.indices.length){
     const button=put(detail,'button','Locate in 3D');
     button.id='invLocate';button.onclick=()=>document.dispatchEvent(new CustomEvent('investigationLocate',{detail:f.rank}));
     put(detail,'small',loc.indices.length+' of '+loc.total+' candidate elements in preview');
   }else if(d.scene&&f.links.some(l=>l.kind.startsWith('ELEMENT_')||l.kind==='PART'||l.kind.startsWith('PART_'))){
     put(detail,'div','No mapped geometry in preview. Check nodes and preview limit.','note');
   }
   if(f.initial_jacobian)put(detail,'div','Initial minimum scaled Jacobian '+f.initial_jacobian.map(fmt).join(' → '));
   for(const note of f.notes)put(detail,'div',note,'note');
   put(detail,'h3','What to inspect');put(detail,'div',f.action);
   if(!f.links.length)return;
   put(detail,'h3','Candidate references'+(f.title?' · '+f.title:''));
   for(const link of f.links){
     const edit=link.change,box=put(detail,'div','','entry'+(edit?' edited':''));
     put(box,'strong',link.kind+' '+link.id+(edit?' · '+edit.status:''));
     put(box,'small',edit&&edit.baseline?edit.baseline+' → '+link.source:link.source);
     if(edit)for(const [k,pair] of Object.entries(edit.fields))put(box,'code',k+'   '+pair.map(fmt).join(' → '));
   }
 }
 function draw(){
   list.textContent='';detail.textContent='';
   const term=query.value.trim().toLowerCase();
   let n=0;
   for(const f of r.findings){
     if(category.value&&category.value!==f.category)continue;
     if(edits.checked&&!f.links.some(l=>l.change))continue;
     if(term&&![f.category,f.observed,f.source,f.title,f.pid,...f.links.map(l=>l.kind+' '+l.id+' '+l.source)].join(' ').toLowerCase().includes(term))continue;
     if(++n>250)continue;
     const b=put(list,'button','',f.priority<2?'urgent':'');
     put(b,'strong',f.rank+' · '+f.category);
     put(b,'span',f.observed);b.onclick=()=>show(f,b);if(n===1)show(f,b);
   }
   el('invCount').textContent='Showing '+Math.min(n,250)+' of '+n+' matches · '+r.omitted+' omitted by report limit';
   if(!n)detail.textContent='No matching observations.';
 }
 query.oninput=category.onchange=edits.onchange=draw;draw();
})();
"""
