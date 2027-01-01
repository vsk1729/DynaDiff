"""Reusable offline solver diagnostics panel."""
import json

STYLE = """
#diagPanel{padding:18px;margin:12px 0;overflow-wrap:anywhere}
#diagPanel h2{margin:0 0 12px;font-size:20px}
#diagRuns{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}
#diagRuns article{padding:12px;background:#edf5fa;border-left:4px solid #227992;border-radius:5px;min-width:0}
#diagRuns article.failed{background:#fff1ee;border-color:#bc352a}
#diagRuns h3{margin:0;font-size:16px}
#diagPanel nav{margin:10px -4px}
#diagPanel input,#diagPanel select{padding:8px;min-width:0}
#diagPanel details{padding:0;margin:6px 0;background:transparent}
#diagPanel summary{font-size:13px}
#diagPanel .scroll{overflow:auto;max-height:530px}
#diagPanel td,#diagPanel th{font-size:13px;padding:9px;min-width:110px}
#diagPanel td:nth-child(n+3){min-width:180px}
#diagPanel td small{font-size:13px}
#diagPanel th{position:sticky;top:0}
#diagPanel footer{margin:10px 0}
#diagStats{font-weight:bold;color:#15598a}
#diagCount{margin-right:auto}
#diagPanel td.hot{background:#fff1ee;color:#9d241b}
@media(max-width:620px){#diagRuns{grid-template-columns:1fr}#diagPanel nav>*{flex-basis:calc(100% - 8px)}}
"""
PANEL = """
<section id="diagPanel">
<h2>Solver diagnostics</h2>
<div id="diagRuns"></div>
<div id="diagStats"></div>
<div id="diagWarnings"></div>
<small>Values are reported in run units. Counts are occurrences per log family. Open a file and line number to read the excerpt.</small>
<nav><select id="diagStatus" aria-label="Diagnostic change"><option value="">All changes</option></select>
<select id="diagSeverity" aria-label="Diagnostic severity"><option value="">All severities</option></select>
<select id="diagCategory" aria-label="Diagnostic category"><option value="">All categories</option></select>
<input type="search" id="diagQuery" placeholder="Code, ID, file or text" aria-label="Search diagnostics"></nav>
<div id="diagScroll" class="scroll"><table><thead><tr><th>Change</th><th>Diagnostic</th><th>Baseline</th><th>Candidate</th></tr></thead>
<tbody id="diagRows"></tbody></table></div>
<footer><small id="diagCount" aria-live="polite"></small><button id="diagPrev">Previous</button><button id="diagNext">Next</button></footer>
<small>Missing records can reflect an early stop or different output settings. Check coverage and raw logs before closing an issue.</small>
</section>
"""

SCRIPT = r"""
(()=>{
 const r=d.diagnostics, q=el('diagQuery'), fmt=v=>String(+v.toPrecision(7));
 for(const [label,run] of [['Baseline',r.baseline],['Candidate',r.candidate]]){
   const card=put(el('diagRuns'),'article','',run.termination==='error'?'failed':'');
   put(card,'h3',label+' · '+run.name);
   put(card,'div',run.termination.toUpperCase()+' termination · '+run.observations+' observations');
   const det=put(card,'details','');
   put(det,'summary',run.files.length+(run.files.length===1?' source file':' source files'));
   for(const f of run.files)put(det,'small',f.file+' · '+f.lines+' lines · '+f.termination+
       (f.cycles?' · '+f.cycles+' DT samples · last time '+fmt(f.last_time):''));
 }
 el('diagStats').textContent=Object.entries(r.counts).map(([k,n])=>n+' '+k).join(' · ')||'No recognized findings';
 for(const message of r.warnings)put(el('diagWarnings'),'small',message,'removed');
 if(r.omitted)put(el('diagWarnings'),'small',r.omitted+' groups omitted. Use --diagnostic-limit 0 for all.');
 const filters=['status','severity','category'].map(k=>{
   const select=el('diag'+k[0].toUpperCase()+k.slice(1));
   for(const value of [...new Set(r.records.map(x=>x[k]))].sort())put(select,'option',value);
   select.onchange=apply;return [select,k];
 });
 let page=0,rows=[];
 function cell(tr,s){
   const td=put(tr,'td',s?'':'—');
   if(!s)return;
   put(td,'div',s.mode?s.mode+' '+fmt(s.value):s.count+' occurrence'+(s.count===1?'':'s'));
   if(s.mode)put(td,'small',s.count+(s.count===1?' sample':' samples'));
   const det=put(td,'details','');put(det,'summary',s.source);put(det,'div',s.example);
 }
 function draw(){
   const body=el('diagRows');body.textContent='';el('diagScroll').scrollTop=0;
   for(const row of rows.slice(page*30,page*30+30)){
     const tr=put(body,'tr',''), bad=row.status==='new'||(row.status==='increased'&&row.severity!=='metric')||
       (row.status==='decreased'&&row.category==='timestep'&&row.severity==='metric');
     const state=put(tr,'td',row.status,bad?'hot':'');
     if(row.delta!=null&&row.delta!==0)put(state,'small','Δ '+fmt(row.delta));
     const info=put(tr,'td',row.severity+' '+row.code);
     put(info,'small',row.category+' · '+row.family);
     put(info,'small',(row.candidate||row.baseline).example.slice(0,110));
     cell(tr,row.baseline);cell(tr,row.candidate);
   }
   el('diagCount').textContent=rows.length?(page*30+1)+'–'+Math.min(rows.length,page*30+30)+' of '+rows.length:'No matching records';
   el('diagPrev').disabled=!page;el('diagNext').disabled=page*30+30>=rows.length;
 }
 function apply(){
   const term=q.value.trim().toLowerCase();page=0;
   rows=r.records.filter(x=>filters.every(([s,k])=>!s.value||x[k]===s.value)&&
      (!term||[x.family,x.code,x.baseline?.source,x.candidate?.source,x.baseline?.example,x.candidate?.example].join(' ').toLowerCase().includes(term)));
   draw();
 }
 q.oninput=apply;el('diagPrev').onclick=()=>{page--;draw()};el('diagNext').onclick=()=>{page++;draw()};apply();
})();
"""


def standalone(report):
    from dynadiff_report import TEMPLATE
    head = TEMPLATE.split("</style>",1)[0].replace("Deck comparison","Solver diagnostics")
    data = json.dumps({"diagnostics":report},allow_nan=False).replace("<",r"\u003c")
    return head+STYLE+"""</style><header><div><b>DynaDiff</b> &nbsp; / &nbsp; LS-DYNA
<h1>Solver run comparison</h1></div></header><main>"""+PANEL+"""</main>
<script type="application/json" id="data">"""+data+"""</script>
<script>
const el=id=>document.getElementById(id),d=JSON.parse(el('data').textContent);
function put(parent,tag,text,cls=''){
 const node=document.createElement(tag);node.textContent=text;node.className=cls;parent.append(node);return node;
}
"""+SCRIPT+"</script></html>"
