"""Interactive acceptance review for one or more solver runs."""
STYLE = """
#gates{padding:18px;overflow-wrap:anywhere}
#gates h2{font-size:21px;margin:0}
#gates h3{font-size:17px;margin:18px 0 8px}
#gates .strip{display:flex;flex-wrap:wrap;gap:9px;margin:14px 0}
#gates .strip div{padding:12px;border-radius:6px;flex:1 1 138px;font-weight:bold}
#gates .strip strong{display:block;font-size:21px}
#gates .PASS{color:#0a5844;background:#dbf3e9}
#gates .WARN{color:#794800;background:#fff0c4}
#gates .FAIL{color:#962f24;background:#ffe2db}
#gates .scroll{overflow:auto;max-height:450px}
#gates table{font-variant-numeric:tabular-nums;border-collapse:separate;border-spacing:3px}
#gates th{overflow-wrap:normal;min-width:96px;position:sticky;top:0;z-index:2;padding:9px}
#gates td{padding:9px;vertical-align:middle}
#gates #gateGrid td:first-child{position:sticky;left:0;background:#eef4fa;z-index:1;min-width:94px}
#gates button{border:0;color:inherit;background:none;cursor:pointer;text-align:left;width:100%;font:inherit;padding:2px;min-width:82px}
#gates button b{color:inherit;display:block;font-size:12px;letter-spacing:.4px}
#gates button:hover,#gates button:focus{outline:2px solid #1a6088}
#gates select,#gates input{max-width:100%;padding:7px;margin:6px 6px 6px 0}
#gateEvidence{background:#eef4fa;border-left:4px solid #215784;line-height:1.65;padding:12px;margin:10px 0}
#gateEvidence strong{font-size:16px}
"""
PANEL = """
<section id="gates">
<h2>Crash simulation acceptance</h2>
<div class="strip" id="gateSummary"></div>
<small id="gateMethod"></small>
<h3>Run checks</h3>
<select id="gateStatus" aria-label="Filter by run status">
<option value="">All runs</option><option>FAIL</option><option>WARN</option><option>PASS</option></select>
<input id="gateSearch" type="search" placeholder="Find a run" aria-label="Find a run">
<div class="scroll"><table><thead id="gateHead"></thead><tbody id="gateGrid"></tbody></table></div>
<small>Select a result to inspect the evidence. Times and absolute mass are in input units.</small>
<div id="gateEvidence" aria-live="polite"></div>
<h3>Project limits</h3>
<div class="scroll"><table><thead><tr><th>Check</th><th>Warn above</th><th>Fail above</th><th>Minimum</th></tr></thead>
<tbody id="gateLimits"></tbody></table></div>
<small>Termination requires a normal marker and no recognized errors. Missing required data fails the check.
A pass covers only the configured checks and recognized records.</small>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.gates,runs=r.runs,keys=runs[0].checks;
 const filter=el('gateStatus'),query=el('gateSearch'),detail=el('gateEvidence');
 const fmt=n=>n==null?'—':String(+n.toPrecision(9));
 const summary=el('gateSummary');
 function card(label,value,cls){
   const box=put(summary,'div',label,cls);put(box,'strong',value);
 }
 card('CI decision',r.blocked?'BLOCKED':'ACCEPTED',r.status);
 for(const status of ['FAIL','WARN','PASS'])card(status,runs.filter(v=>v.status===status).length,status);
 el('gateMethod').textContent=runs.length+' run(s) · Worst check determines run status · '+(r.fail_on_warn?'Warnings block CI':'Warnings allow CI to continue');
 const head=put(el('gateHead'),'tr','');put(head,'th','Run');
 for(const c of keys){
   put(head,'th',c.label);
   if(!c.limits)continue;
   const tr=put(el('gateLimits'),'tr','');put(tr,'td',c.label);
   for(const k of ['warn','fail','minimum'])put(tr,'td',fmt(c.limits[k]));
 }
 function select(run,c,i){
   detail.textContent='';
   put(detail,'strong',(i+1)+' · '+run.name+' · '+c.label+' · '+c.status);
   put(detail,'div',c.note);
   const l=c.limits;
   if(l)put(detail,'div','Measured '+fmt(c.value)+(c.time==null?'':' at time '+fmt(c.time))+
      (l.minimum!=null?' · Minimum '+fmt(l.minimum):' · Warn above '+fmt(l.warn)+' · Fail above '+fmt(l.fail)));
   put(detail,'small',run.samples+' GLSTAT samples read · Logs '+(run.files.map(f=>f.file).join(', ')||'unavailable'));
 }
 function draw(){
   const root=el('gateGrid');root.textContent='';detail.textContent='';
   let first=null;
   runs.forEach((run,i)=>{
     if((filter.value&&run.status!==filter.value)||!run.name.toLowerCase().includes(query.value.trim().toLowerCase()))return;
     const tr=put(root,'tr',''),label=put(tr,'td',(i+1)+' · '+run.name);
     put(label,'small',run.status);
     for(const c of run.checks){
       const btn=put(put(tr,'td','',c.status),'button','');
       put(btn,'b',c.status);put(btn,'span',fmt(c.value));
       btn.setAttribute('aria-label',run.name+' '+c.label+' '+c.status);
       btn.onclick=()=>select(run,c,i);
       if(!first||['PASS','WARN','FAIL'].indexOf(c.status)>['PASS','WARN','FAIL'].indexOf(first[1].status))first=[run,c,i];
     }
   });
   if(first)select(...first);else detail.textContent='No matching runs.';
 }
 filter.onchange=query.oninput=draw;draw();
})();
"""
