"""Linked hierarchy and reverse dependency explorer for offline reports."""
STYLE = """
#incPanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#incPanel h2{font-size:19px;margin:0 0 4px}
#incPanel h3{font-size:15px;margin:0 0 5px}
#incPanel nav{margin:10px -4px}
#incPanel .trees,#incInfo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
#incPanel .tree{max-height:310px;overflow:auto;border:1px solid #dae4ec;border-radius:6px}
#incPanel .tree button{display:flex;width:100%;align-items:center;gap:6px;text-align:left;
border:0;border-bottom:1px solid #edf2f6;border-radius:0;padding:7px 9px;font-size:14px}
#incPanel .tree button[aria-pressed=true]{background:#e2f6f2;box-shadow:inset 3px 0 #078270}
#incPanel button:hover{background:#eef5fa}
#incPanel .tree span{flex:1;min-width:0}
#incPanel .tree em{font:600 12px Arial;padding:2px 5px;border-radius:4px;background:#f0f3f8}
#incPanel .indirect{color:#885100}
#incDetail{margin-top:13px;background:#f4f8fb;padding:12px;border-radius:6px;font-size:14px}
#incDetail button{padding:3px 6px;font-size:13px;margin:2px 4px 2px 0;color:#175991}
#incDetail .edge{padding:6px 0;border-top:1px solid #dce5ed;margin-top:6px}
#incScope div{background:#fff1ce;color:#684717;padding:4px 8px}
#incPanel .tree p{margin:10px;font-size:14px;color:#54697f}
@media(max-width:690px){#incPanel .trees,#incInfo{grid-template-columns:1fr}}
"""
PANEL = """
<section id="incPanel">
<h2>Include hierarchy and dependencies</h2>
<div id="incSummary"></div>
<small>Select a file to compare parents, entity ownership and references. Indirect marks a possible file dependency, without predicting solver effects.</small>
<div id="incScope"></div>
<nav><select id="incStatus" aria-label="Include status"><option value="">All files</option></select>
<input id="incFind" type="search" placeholder="Find a file or change tag" aria-label="Search included files">
<button id="incReset">Reset</button></nav>
<div class="trees"><div><h3>Baseline</h3><div class="tree" id="incOld"></div></div>
<div><h3>Candidate</h3><div class="tree" id="incNew"></div></div></div>
<div id="incDetail" aria-live="polite"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.includes, files=new Map(r.files.map(f=>[f.path,f])), sides=['baseline','candidate'];
 const status=el('incStatus'),find=el('incFind'),detail=el('incDetail'),buttons=new Map();
 const label=p=>p==='.'?'Deck root':p;
 const initial=(r.files.find(f=>f.tags.includes('content'))||r.files.find(f=>f.status!=='unchanged')||r.files[0]).path;
 let selected=initial;
 el('incSummary').textContent=Object.entries(r.counts).map(([k,v])=>v+' '+k).join(' · ')+
   ' · Records relocated '+r.moves.reduce((sum,m)=>sum+m.count,0);
 for(const s of Object.keys(r.counts))put(status,'option',s).value=s;
 for(const side of sides){
   const missing=Object.entries(r.unresolved[side]).map(([k,v])=>k+' × '+v);
   if(missing.length)put(el('incScope'),'div',side+' · unresolved or ambiguous references · '+missing.join(', '));
   if(r.unsupported[side].length)put(el('incScope'),'div',side+' · not expanded · '+r.unsupported[side].join(', '));
 }
 function jump(parent,path){
   const button=put(parent,'button',label(path));
   button.onclick=()=>{status.value=find.value='';draw(path);
     for(const b of buttons.get(path)||[])b.scrollIntoView({block:'nearest'})};
 }
 function inspect(path){
   for(const b of buttons.get(selected)||[])b.setAttribute('aria-pressed','false');
   selected=path;detail.textContent='';
   if(path===undefined){put(detail,'small','No matching files');return}
   for(const b of buttons.get(path))b.setAttribute('aria-pressed','true');
   const row=files.get(path);
   put(detail,'h3',[label(path),row.status,...row.tags].join(' · '));
   const info=put(detail,'div','');info.id='incInfo';
   for(const side of sides){
     const f=row[side],col=put(info,'div','');
     put(col,'small',side==='baseline'?'Baseline':'Candidate');
     if(!f){put(col,'div','Absent');continue}
     put(col,'div',f.entities+' records · '+f.edits+' edits');
     for(const key of ['parents','children'])if(f[key].length){
       const line=put(col,'div',key+' ');for(const p of f[key])jump(line,p);
     }
     for(const [kind,dir] of f.search)put(col,'div',kind+' · '+dir);
     const route=row.routes&&row.routes[side];
     if(route)jump(put(col,'div',route.relation+' '),route.via);
   }
   for(const m of r.moves)if(m.baseline===path||m.candidate===path){
     const line=put(detail,'div',m.count+' relocated · ','edge');
     jump(line,m.baseline);put(line,'span',' → ');jump(line,m.candidate);
     put(line,'small',m.examples.join(', '));
   }
   for(const e of r.dependencies)if(e.consumer===path||e.provider===path){
     const uses=e.consumer===path, line=put(detail,'div',uses?'References ':'Referenced by ','edge');
     jump(line,uses?e.provider:e.consumer);
     put(line,'span',e.group+' · '+(e.baseline?e.baseline.count:0)+' → '+(e.candidate?e.candidate.count:0));
     for(const side of sides)if(e[side])put(line,'small',side+' · '+e[side].examples.join(', '));
   }
 }
 function draw(prefer){
   buttons.clear();
   const term=find.value.trim().toLowerCase();
   for(const side of sides){
     const tree=el(side==='baseline'?'incOld':'incNew');tree.textContent='';
     for(const item of d.audit[side].includes){
       const path=item.depth?item.path:'.',row=files.get(path);
       if(status.value&&row.status!==status.value)continue;
       if(term&&![item.path,...row.tags].join(' ').toLowerCase().includes(term))continue;
       const b=put(tree,'button','');b.setAttribute('aria-pressed','false');
       b.style.paddingLeft=(10+Math.min(item.depth,7)*14)+'px';
       const name=put(b,'span',item.path);
       if(item.line)put(name,'small','Parent line '+item.line+' · depth '+item.depth);
       put(b,'em',row.status,row.status);b.onclick=()=>inspect(path);
       if(!buttons.has(path))buttons.set(path,[]);
       buttons.get(path).push(b);
     }
     if(!tree.children.length)put(tree,'p','No matching files');
   }
   inspect(buttons.has(prefer)?prefer:buttons.keys().next().value);
 }
 status.onchange=find.oninput=()=>draw(selected);
 el('incReset').onclick=()=>{status.value=find.value='';draw(initial)};
 draw(initial);
})();
"""
