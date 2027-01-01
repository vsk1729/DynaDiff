"""Offline rule summary with links to supporting checks."""
STYLE = """
#riskPanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#riskPanel h2{font-size:19px;margin:0 0 5px}
#riskLead{display:flex;align-items:center;flex-wrap:wrap;gap:16px}
#riskLead>div:last-child{flex:1;min-width:min(240px,100%)}
#riskBadge{padding:12px 22px;border-radius:8px;text-align:center;background:#edf3f9}
#riskBadge strong{font-size:27px}
#riskBadge.urgent,#riskPanel .urgent{color:#9c2635;background:#ffeaec}
#riskBadge.high,#riskPanel .high{color:#884000;background:#fff0d9}
#riskBadge.medium,#riskPanel .medium{color:#2058a2;background:#e8f0ff}
#riskPanel nav{margin:12px -4px 6px}
#riskPanel #riskCount{margin-left:auto}
#riskWarnings{background:#fff3d7;padding:8px 12px;margin:10px 0}
#riskList{max-height:480px;overflow:auto}
#riskList article{display:grid;grid-template-columns:96px 1fr minmax(125px,28%);gap:12px;align-items:start;
padding:12px 3px;border-top:1px solid #dce5ee}
#riskList article>div{min-width:0}
#riskList span{display:inline-block;padding:4px 8px;border-radius:5px;font-weight:bold;background:#e9eff6}
#riskList h3{font-size:15px;margin:0 0 3px}
#riskList a{color:#14528b;font-weight:bold;font-size:14px}
#riskList small{margin-top:3px}
@media(max-width:620px){#riskList article{grid-template-columns:1fr;gap:5px}#riskPanel #riskCount{margin:4px}}
"""
PANEL = """
<section id="riskPanel">
<div id="riskLead"><div id="riskBadge"></div>
<div><h2>Engineering change priorities</h2><div id="riskFirst"></div>
<small>Highest triggered rule · Review priority only. This score cannot predict failure or certify a deck.
Always check the full diff, including changes outside the rules.</small></div></div>
<div id="riskWarnings" hidden></div>
<nav><select id="riskArea" aria-label="Review area"><option value="">All review areas</option></select>
<select id="riskPriority" aria-label="Priority"><option value="">All priorities</option>
<option>urgent</option><option>high</option><option>medium</option><option>low</option></select>
<button id="riskReset">Reset</button><small id="riskCount" aria-live="polite"></small></nav>
<div id="riskList"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.risk,area=el('riskArea'),filter=el('riskPriority'),list=el('riskList'),badge=el('riskBadge');
 const links={'Mesh quality':'qualityPanel',Integrity:'integrityPanel',Welds:'weldPanel',
   Materials:'matPanel',Contacts:'contactPanel',Mass:'massReview',Timestep:'stepPanel',Thickness:'query'};
 badge.className=r.priority;put(badge,'strong',r.score+' / 100');put(badge,'div',r.priority);
 el('riskFirst').textContent=r.findings.length?'Review first · '+r.findings[0].reason:'No scored change found';
 for(const warning of r.warnings){el('riskWarnings').hidden=false;put(el('riskWarnings'),'small',warning)}
 for(const [key,value] of Object.entries(r.areas)){
   put(area,'option',key+' · '+(value==null?'unscored':value)).value=key;
 }
 function show(){
   list.textContent='';list.scrollTop=0;
   const rows=r.findings.filter(item=>(!area.value||item.area===area.value)&&(!filter.value||item.priority===filter.value));
   el('riskCount').textContent=rows.length+' of '+r.findings.length+' triggered rules';
   if(!rows.length)put(list,'small',r.areas[area.value]===null?'Area unscored. Check review scope.':'No matching rules');
   for(const item of rows){
     const card=put(list,'article',''),status=put(card,'div','');
     put(status,'span',item.score+' · '+item.priority,item.priority);
     put(status,'small',item.area);
     const info=put(card,'div','');
     put(info,'h3',item.reason+' ('+item.count+')');
     for(const example of item.examples)put(info,'small',example);
     const action=put(card,'div','');put(action,'small',item.action);
     const id=links[item.area],direct=id==='query'||!el(id)||item.rule==='material_removed';
     put(action,'a',direct?'Open full diff':'Open '+item.area.toLowerCase()).href='#'+(direct?'query':id);
   }
 }
 filter.onchange=area.onchange=show;
 el('riskReset').onclick=()=>{area.value=filter.value='';show()};show();
})();
"""
