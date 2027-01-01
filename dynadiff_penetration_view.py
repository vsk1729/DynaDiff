"""Offline, searchable shell geometry findings with links to the existing preview."""
STYLE = """
#penPanel{padding:16px;margin:16px 4px;overflow-wrap:anywhere}
#penPanel h2{font-size:20px;margin:0 0 4px}
#penPanel nav{margin:8px -4px}
#penPanel button,#penPanel input,#penPanel select{padding:7px;min-width:0;max-width:100%}
#penPanel button{color:#175a9b;font-size:13px;margin:2px}
#penPanel .penScroll{overflow:auto;max-height:460px}
#penPanel th{position:sticky;top:0}
#penPanel th,#penPanel td{padding:8px;font-size:13px;min-width:100px}
#penPanel td:nth-child(n+2){min-width:195px}
#penPanel td small{font:13px/1.5 monospace}
#penPanel .penAlert{color:#9e2b26;background:#ffefeb}
#penPanel .penOk{color:#00634e;background:#e5f6ef}
#penCaption{font-weight:bold;color:#17528d;margin:10px 0}
#penAudit{margin:6px 0}
#penFocus{color:#9e2b26}
#penPanel footer{margin:8px 0}
#penTotal{margin-right:auto}
@media(max-width:640px){#penPanel input,#penPanel select{flex-basis:calc(100% - 8px)}}
"""
PANEL = """
<section id="penPanel">
<h2>Initial shell conflicts</h2>
<small>Geometric screening in deck units. Intersection includes touching.
Deficit is the required minimum gap minus the measured distance, clipped at zero.
Contact options and solver initialization are outside this check.</small>
<div id="penCaption"></div><small id="penRule"></small><div id="penAudit"></div>
<nav><select id="penStatus" aria-label="Conflict status"><option value="">All statuses</option></select>
<select id="penKind" aria-label="Conflict type"><option value="">All findings</option>
<option value="intersection/touch">Intersections and touches</option><option value="penetration">Clearance violations</option></select>
<input type="search" id="penQuery" placeholder="Find EID or PID" aria-label="Search shell IDs or part IDs"></nav>
<div class="penScroll" id="penScroll"><table><thead><tr><th>Status</th><th>Baseline</th><th>Candidate</th></tr></thead>
<tbody id="penRows"></tbody></table></div>
<footer><small id="penTotal" aria-live="polite"></small><button id="penPrev">Previous</button><button id="penNext">Next</button></footer>
<small id="penFocus" aria-live="polite"></small>
</section>
"""
SCRIPT = r"""
(()=>{
 const report=d.penetration, status=el('penStatus'), kind=el('penKind'), search=el('penQuery');
 const scoped=!!report.baseline.interfaces;
 const fmt=v=>v==null?'—':String(+v.toPrecision(7));
 el('penCaption').textContent=report.baseline.conflicts+' → '+report.candidate.conflicts+' conflicting pairs · '+
   (report.counts.new||0)+' new · '+(report.counts.worsened||0)+' worsened · '+(report.counts.resolved||0)+' resolved';
 el('penRule').textContent=(report.clearance==null?(scoped?'Minimum gap = half the sum of effective contact thicknesses.':'Minimum gap = half the sum of uniform shell thicknesses.'):
   'Fixed minimum gap = '+fmt(report.clearance)+'.')+' '+(report.self_contact?'Includes same-PID pairs.':'Different PIDs only.')+
   ' Pairs sharing nodes are excluded.';
 for(const [name,s] of [['Baseline',report.baseline],['Candidate',report.candidate]]){
   if(scoped){
     const root=el('penAudit'),summary=put(root,'details','');
     const skipped=s.interfaces.filter(c=>c.warning).length;
     put(summary,'summary',name+' · '+s.interfaces.length+' interfaces · '+skipped+' skipped · '+s.invalid+' invalid shells');
     put(summary,'small','SSTHK = '+(s.ssthk??'unresolved'));
     for(const c of s.interfaces){
       put(summary,'div','CID '+c.cid+' · '+c.kind+' · '+c.source);
       put(summary,'small',c.warning||c.members+' shells · '+c.tested+' tested · '+c.excluded+' excluded nearby · '+c.conflicts+' conflicts · '+c.unknown_thickness+' shells with unknown thickness');
       put(summary,'small',Object.entries(c.settings).map(([k,v])=>k.toUpperCase()+'='+v).join(' · '));
     }
     if(skipped)put(root,'small',name+' · Coverage incomplete. Expand the interface list for details.','removed');
     for(const msg of s.warnings)put(root,'small',name+' · '+msg);
     continue;
   }
   put(el('penAudit'),'small',name+' · '+s.shells+' shells · '+s.tested+' nearby pairs tested · '+s.invalid+' invalid'+
    (s.invalid_examples.length?' (EIDs '+s.invalid_examples.join(', ')+')':'')+
    (report.clearance==null?' · '+s.unknown_thickness+' checked for intersection only':''));
 }
 if(report.omitted)put(el('penAudit'),'small',report.omitted+' rows omitted. Filters apply to retained rows. Use --penetration-limit 0 for all.');
 for(const k of Object.keys(report.counts).sort())put(status,'option',k+' ('+report.counts[k]+')').value=k;
 let rows=[],page=0;
 function evidence(tr,r,s,revision){
   const td=put(tr,'td','');
   put(td,'div',s.kind);
   if(s.pids)put(td,'small','PIDs '+s.pids.join(' / '));
   if(s.gap!=null){
     put(td,'small','Gap '+fmt(s.gap)+' · min '+fmt(s.required));
     put(td,'small','Deficit '+fmt(s.deficit));
     if(scoped)put(td,'small','Physical '+s.physical.map(fmt).join(' / ')+' · '+s.order);
     if(report.clearance==null)put(td,'small',scoped?'Contact '+s.thickness.map(fmt).join(' / '):'Thickness '+s.thickness.map(fmt).join(' / '));
   }
   if(s.kind==='absent'||s.kind==='interface absent')return;
   if(!el('model')){put(td,'small','EIDs '+r.eids.join(' / '));return}
   for(const id of r.eids){
     const btn=put(td,'button','EID '+id);
     btn.onclick=()=>{
       const detail={kind:'shell',id,revision};
       el('penFocus').textContent=document.dispatchEvent(new CustomEvent('penetrationLocate',{detail,cancelable:true}))?
         'EID '+id+' is outside the available preview.':'';
     };
   }
 }
 function draw(){
   const body=el('penRows');body.textContent='';el('penScroll').scrollTop=0;
   for(const r of rows.slice(page*30,page*30+30)){
     const tr=put(body,'tr','');
     const cell=put(tr,'td',r.status,['new','worsened','added'].includes(r.status)?'penAlert':
       ['improved','resolved'].includes(r.status)?'penOk':'');
     if(scoped)put(cell,'small','CID '+r.cid+' · '+r.kind.replace('CONTACT_AUTOMATIC_',''));
     evidence(tr,r,r.baseline,'old');evidence(tr,r,r.candidate,'new');
   }
   el('penTotal').textContent=rows.length?(page*30+1)+'–'+Math.min(page*30+30,rows.length)+' of '+rows.length:'No matching findings';
   el('penPrev').disabled=!page;el('penNext').disabled=page*30+30>=rows.length;
 }
 function filter(){
   const q=search.value.trim();page=0;
   rows=report.records.filter(r=>(!status.value||status.value===r.status)&&
     (!kind.value||[r.baseline.kind,r.candidate.kind].includes(kind.value))&&
     (!q||[r.cid,...r.eids,...(r.baseline.pids||[]),...(r.candidate.pids||[])].map(String).includes(q)));
   draw();
 }
 search.oninput=status.onchange=kind.onchange=filter;
 el('penPrev').onclick=()=>{page--;draw()};el('penNext').onclick=()=>{page++;draw()};filter();
})();
"""


class ContactPanel:
    """Share controls and 3D events with the independent geometric screen."""
    STYLE = STYLE.replace("#pen","#cp")
    PANEL = (PANEL.replace('id="pen','id="cp')
             .replace("Initial shell conflicts","Contact-aware shell conflicts")
             .replace("Contact options and solver initialization are outside this check.",
                      "Counts are per interface and EID pair. Scope changes reflect membership or exclusions. "
                      "This screen does not reproduce solver initialization.")
             .replace("Find EID or PID","Find CID, EID or PID")
             .replace("Search shell IDs or part IDs","Search contact, shell or part IDs"))
    SCRIPT = SCRIPT.replace("d.penetration,", "d.contact_penetration,").replace("el('pen","el('cp")
