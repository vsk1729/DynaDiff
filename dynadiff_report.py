"""Self-contained HTML report. Deck data only enters the DOM as text."""
import json
from pathlib import Path


def render(result, baseline, candidate, tol):
    payload = dict(result, old=Path(baseline).name, new=Path(candidate).name, tol=tol)
    template = TEMPLATE
    if result.get("scene"):
        from dynadiff_view import STYLE, PANEL, SCRIPT
        from dynadiff_mesh import DECODER, encode_scene
        payload["scene"], mesh = encode_scene(result["scene"])
        binary = '<script type="application/octet-stream" id="meshData">' + mesh + '</script>'
        template = template.replace("</style>", STYLE + "</style>")
        template = template.replace('<details id="coverage">', PANEL + '<details id="coverage">')
        template = template.replace("</script></html>", "</script>" + binary + "<script>" + DECODER + SCRIPT + "</script></html>")
    panels = run_panels(result)
    if "risk" in result:
        import dynadiff_risk_view
        panels.append(dynadiff_risk_view)
    if "failure" in result:
        import dynadiff_failure_view
        panels.append(dynadiff_failure_view)
    if "connectivity" in result:
        import dynadiff_connectivity_view
        panels.append(dynadiff_connectivity_view)
    if "restraints" in result:
        import dynadiff_restraint_view
        panels.append(dynadiff_restraint_view)
    if "parameters" in result:
        import dynadiff_parameter_view
        panels.append(dynadiff_parameter_view)
    if "includes" in result:
        import dynadiff_include_view
        panels.append(dynadiff_include_view)
    if "loads" in result:
        import dynadiff_load_view
        panels.append(dynadiff_load_view)
    if "contact_penetration" in result:
        from dynadiff_penetration_view import ContactPanel
        panels.append(ContactPanel)
    if "penetration" in result:
        import dynadiff_penetration_view
        panels.append(dynadiff_penetration_view)
    if "deviation" in result:
        import dynadiff_deviation_view
        panels.append(dynadiff_deviation_view)
    if "alignment" in result:
        import dynadiff_alignment_view
        panels.append(dynadiff_alignment_view)
    if "match" in result:
        import dynadiff_match_view
        panels.append(dynadiff_match_view)
    if "integrity" in result:
        import dynadiff_integrity_view
        panels.append(dynadiff_integrity_view)
    if "timestep" in result:
        import dynadiff_timestep_view
        panels.append(dynadiff_timestep_view)
    if "quality" in result:
        import dynadiff_quality_view
        if any(result["quality"].get(f, {}).get("counts") for f in ("solids","beams")):
            import dynadiff_solid_beam_view
            panels.append(dynadiff_solid_beam_view)
        panels.append(dynadiff_quality_view)
    if "contacts" in result:
        import dynadiff_contact_view
        panels.append(dynadiff_contact_view)
    if "welds" in result:
        import dynadiff_weld_view
        panels.append(dynadiff_weld_view)
    if result.get("materials"):
        import dynadiff_material_view
        panels.append(dynadiff_material_view)
    for panel in panels:
        STYLE, PANEL, SCRIPT = panel.STYLE, panel.PANEL, panel.SCRIPT
        template = template.replace("</style>", STYLE + "</style>")
        anchor = '<section id="massReview" hidden>'
        template = template.replace(anchor, PANEL + anchor)
        template = template.replace("</script></html>", "</script><script>" + SCRIPT + "</script></html>")
    safe = json.dumps(payload, allow_nan=False).replace("<", r"\u003c")
    return template.replace("__REPORT__", safe)


TEMPLATE = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>DynaDiff | Deck comparison</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f9;color:#172b43;font:15px/1.5 Arial,'DejaVu Sans',sans-serif}
main,header>div{max-width:1220px;margin:auto;padding:24px 4%}header{background:#13283f;color:white}
b{color:#6de1cf;letter-spacing:2px}h1{font-size:clamp(20px,3vw,30px);margin:10px 0;overflow-wrap:anywhere}
#stats,nav,footer{display:flex;flex-wrap:wrap;align-items:center}
#stats>*,nav>*,footer>*{margin:4px}#stats div{background:white;padding:14px 18px;border-radius:8px;flex:1;border-top:3px solid #587089}
strong{display:block;font-size:26px}#stats .added{border-color:#008467}#stats .removed{border-color:#be4147}
#stats .modified{border-color:#276dc5}.added{color:#00684f}.removed{color:#a42c35}.modified{color:#2058a2}
nav,footer{margin:20px 0}input,select,button{background:white;padding:10px;border:1px solid #bccbd9;
border-radius:6px;color:inherit;font:inherit;max-width:100%}input{flex:1;min-width:180px}
button{cursor:pointer}button:disabled{opacity:.45;cursor:default}#count{margin-right:auto}
section{overflow:auto;border-radius:8px;background:white}table{border-collapse:collapse;text-align:left;width:100%}
th,td{padding:11px 14px;border-bottom:1px solid #e0e6ec;vertical-align:top}th{background:#e3ebf3}
td{font:14px/1.5 monospace;overflow-wrap:anywhere;min-width:94px}td:first-child{min-width:175px}
small{display:block;color:#55647a}#warning{background:#fff0c9;padding:12px;overflow-wrap:anywhere}
#stats{align-items:stretch}td.modified,td.removed,td.added{white-space:nowrap}
@media(max-width:620px){#stats div{flex:1 1 40%;padding:10px;font-size:13px}th,td{padding:9px}nav select{flex:1}nav input{flex-basis:100%}header>div,main{padding:16px 3%}}
select{max-width:min(100%,285px)}
details{background:white;margin:14px 4px;padding:12px 16px;border-radius:8px}
summary{cursor:pointer;font-weight:bold;color:#2058a2}
#audit{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}
#audit div{min-width:0;overflow-wrap:anywhere}
#audit p{margin:8px 0;font:14px/1.5 monospace}
#audit ul{padding-left:18px;color:#335676;font-size:14px}
#audit h3{margin:16px 0 4px}
td:first-child{min-width:200px}td{max-width:340px;white-space:pre-wrap}
td small{font:12px/1.5 system-ui,sans-serif}
td.modified,td.removed,td.added{white-space:nowrap}
@media(max-width:620px){select{max-width:100%}td:first-child{min-width:160px}nav select{min-width:130px}}
#impact{padding:14px 18px;margin:16px 4px;background:white;overflow-wrap:anywhere}
#impact h2{font-size:18px;margin:0 0 6px}#impact h3{font-size:15px;margin:10px 0}
#impact p{margin:6px 0;font-size:14px}#impact select{max-width:100%;margin:6px 0}
#impactResult{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:12px}
#impactResult>div{min-width:0;background:#f2f6fb;padding:2px 12px 10px;border-radius:6px;max-height:320px;overflow:auto}
#impactResult details{padding:8px;background:white;margin:8px 0}
#massReview{background:white;margin:16px 4px;padding:14px 18px;overflow-wrap:anywhere}
#massReview h2{margin:0 0 4px;font-size:18px}
#massStats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr));gap:10px;margin-top:10px}
#massStats>div{padding:12px;background:#f1f5fa;border-radius:8px}
#massStats>div:last-child{background:#e0f6f2;color:#085852}
#massStats strong{font-size:21px}
#massReview details{margin:8px 0 0;padding:8px 0;border-top:1px solid #d9e4ed;border-radius:0}
#massReview select{margin:10px 0;max-width:100%}
.massScroll{overflow:auto;max-height:360px;margin:6px 0}
.massScroll td,.massScroll th{padding:8px;text-align:right;font-size:13px}
.massScroll th{position:sticky;top:0}
.massScroll td:first-child,.massScroll th:first-child{text-align:left;min-width:135px}
#massWarning{background:#fff0c9;padding:12px;margin-top:8px;color:#693e00}
#massWarning b{color:inherit;letter-spacing:normal}
</style>
<header><div><b>DynaDiff</b> &nbsp; / &nbsp; LS-DYNA deck review
<h1 id="files"></h1><span id="scope"></span></div></header>
<main><noscript>Enable JavaScript to view this offline report.</noscript>
<div id="stats"></div><p id="warning" hidden></p>
<section id="massReview" hidden>
<h2>Mass, centre of gravity and inertia</h2><small id="massScope"></small>
<div id="massWarning" hidden></div><div id="massStats"></div>
<details open><summary>Mass properties by part or assembly</summary>
<select id="massPart" aria-label="Mass properties for"><option value="">All supported contributions</option></select>
<small>Global axes through each revision’s own CG. Change is candidate minus baseline.</small>
<div id="massData"></div></details>
<details id="massBreakdown"><summary>Part mass changes · largest absolute change first</summary></details>
<details id="massMaterials"><summary>Structural mass by material and separate added mass</summary></details>
</section>
<section id="impact" hidden><h2>Engineering change impact</h2>
<p id="reach"></p><select id="impactRoot" aria-label="Trace a changed definition"><option value="">All linked parts</option></select>
<small id="impactFields"></small><div id="impactResult"></div>
<small>Reference scope only. Counts include connected shell, beam and solid records across the deck.
An explicit override can leave a linked element unchanged. Check comparison coverage for unsupported inputs.</small>
</section>
<details id="coverage"><summary>Comparison coverage and include tree</summary>
<p>Core uses dedicated readers. Keyed records match by ID or a combination of fields.
Layout and text blocks match by occurrence within each keyword. Only changed members appear in set differences.</p>
<div id="audit"></div></details>
<nav><input type="search" id="query" aria-label="Search changes" placeholder="Search ID, field, value or file">
<select id="area" aria-label="Engineering area"><option value="">All areas</option></select>
<select id="kind" aria-label="Entity type"><option value="">All entities</option></select>
<select id="status" aria-label="Change type"><option value="">All changes</option>
<option>modified</option><option>added</option><option>removed</option></select>
<button id="clear">Reset</button></nav>
<section><table><thead><tr><th>Entity / ID</th><th>Change</th><th>Field</th>
<th>Baseline</th><th>Candidate</th></tr></thead><tbody id="rows"></tbody></table></section>
<footer><span aria-live="polite" id="count"></span><button id="prev">Previous</button>
<button id="next">Next</button></footer></main>
<script type="application/json" id="data">__REPORT__</script>
<script>
const d=JSON.parse(document.getElementById('data').textContent);
const el=id=>document.getElementById(id);
function put(parent,tag,text,cls=''){
  const node=document.createElement(tag);
  node.textContent=text; node.className=cls; parent.append(node); return node;
}
el('files').textContent=d.old+' vs '+d.new;
el('scope').textContent='Node tolerance per axis '+d.tol+' in deck units';
const warnings=Object.entries(d.skipped).flatMap(([side,cards])=>
  Object.entries(cards).map(([key,n])=>side+' '+key+' × '+n));
if(warnings.length){
  el('warning').hidden=false;
  el('warning').textContent='Review required. Text comparison only — '+warnings.join(', ');
}
for(const [side,a] of Object.entries(d.audit||{})){
  const col=put(el('audit'),'div','');
  put(col,'h3',side==='baseline'?'Baseline':'Candidate');
  for(const [mode,cards] of Object.entries(a.coverage)){
    const count=Object.values(cards).reduce((n,v)=>n+v,0);
    if(!count) continue;
    const sub=put(col,'details','');
    put(sub,'summary',mode+' · '+count+' blocks');
    const list=put(sub,'ul','');
    for(const key of Object.keys(cards).sort()) if(cards[key]) put(list,'li','*'+key+' × '+cards[key]);
  }
  for(const [why,n] of Object.entries(a.reasons)) put(col,'small',why+' × '+n);
  put(col,'h3','Includes');
  for(const item of a.includes){
    const line=put(col,'p',(item.depth?'↳ ':'')+item.path);
    line.style.paddingLeft=Math.min(item.depth,6)*12+'px';
  }
}
if(d.mass){
  const m=d.mass,a=m.baseline,b=m.candidate,delta=m.delta;
  const fmt=(x,sign=false)=>x==null?'N/A':(sign&&x>0?'+':'')+Number(x.toPrecision(7));
  const kg=(v,sign=false)=>v==null?'N/A':fmt(v,sign)+' kg';
  el('massReview').hidden=false;
  el('massScope').textContent='Initial geometry estimate · input '+m.input_units+
    ' · excludes solver mass scaling. Beam inertia uses a line model.';
  if(m.partial){
    const warning=el('massWarning');warning.hidden=false;
    put(warning,'b','Partial coverage · compare supported contributions only');
    for(const [side,v] of [['Baseline',a],['Candidate',b]]){
      if(v.mass_kg==null)put(warning,'div',side+' · no supported positive mass');
      if(v.fallback_blocks)put(warning,'div',side+' · '+v.fallback_blocks+' text-only blocks');
      for(const [reason,issue] of Object.entries(v.issues)){
        put(warning,'div',side+' · '+issue.count+' × '+reason+' · first #'+issue.first_id+' at '+issue.source);
      }
    }
  }
  for(const [name,v] of [['Baseline',a],['Candidate',b],['Change',delta]]){
    const tile=put(el('massStats'),'div',name);
    put(tile,'strong',kg(v.mass_kg,v===delta));
    put(tile,'small',v===delta?(v.mass_percent==null?'Percentage unavailable':fmt(v.mass_percent,true)+'%'):
      'Added mass '+kg(v.added_kg));
  }
  function table(parent,heading){
    const wrap=put(parent,'div','','massScroll'),t=put(wrap,'table','');
    const tr=put(put(t,'thead',''),'tr','');
    for(const name of heading)put(tr,'th',name);
    return put(t,'tbody','');
  }
  function line(body,cells){
    const row=put(body,'tr','');
    for(const text of cells)put(row,'td',text);
  }
  const selector=el('massPart');
  const pids=Object.keys(delta.parts).sort((i,j)=>Math.abs(delta.parts[j].mass_kg)-Math.abs(delta.parts[i].mass_kg));
  const parts=table(el('massBreakdown'),['Part','Baseline (kg)','Candidate (kg)','Change (kg)','Excluded A / B']);
  for(const id of pids){
    const x=a.parts[id],y=b.parts[id],name='PID '+id+' · '+((y||x).title||'Untitled');
    selector.append(new Option(name,id));
    line(parts,[name,x?fmt(x.mass_kg):'Absent',y?fmt(y.mass_kg):'Absent',
      fmt(delta.parts[id].mass_kg,true),(x?x.excluded:0)+' / '+(y?y.excluded:0)]);
  }
  const mats=table(el('massMaterials'),['Material','Baseline (kg)','Candidate (kg)','Change (kg)']);
  for(const mid of Object.keys(delta.materials_kg)){
    line(mats,['MID '+mid,fmt(a.materials_kg[mid]||0),fmt(b.materials_kg[mid]||0),fmt(delta.materials_kg[mid],true)]);
  }
  line(mats,['Added mass',fmt(a.added_kg),fmt(b.added_kg),fmt(delta.added_kg,true)]);
  function properties(){
    const id=selector.value,rows=[a,b,delta].map(side=>id?side.parts[id]:side);
    el('massData').textContent='';
    const body=table(el('massData'),['Property','Baseline','Candidate','Change']);
    const prop=(name,read)=>line(body,[name,...rows.map((v,i)=>v?fmt(read(v),i===2):'Absent')]);
    prop('Mass (kg)',v=>v.mass_kg);
    prop('Added mass (kg)',v=>v.added_kg);
    for(const [i,label] of Array.from('XYZ').entries())prop('CG '+label+' (mm)',v=>v.cg_mm&&v.cg_mm[i]);
    for(const [i,j] of [[0,0],[1,1],[2,2],[0,1],[0,2],[1,2]]){
      prop('I'+'xyz'[i]+'xyz'[j]+' (kg·m²)',v=>v.inertia_kg_m2&&v.inertia_kg_m2[i][j]);
    }
  }
  selector.onchange=properties;properties();
}
if(d.impact){
  const {roots,summary,untraced}=d.impact, picker=el('impactRoot');
  el('impact').hidden=false;
  el('reach').textContent=roots.length+' changed definitions · '+untraced+' changes outside trace scope';
  for(const [i,root] of roots.entries()){
    picker.append(new Option(root.kind+' '+root.id+' · '+root.status,i));
  }
  picker.disabled=!roots.length;
  function review(){
    const root=roots[picker.value], result=el('impactResult');
    result.textContent='';
    el('impactFields').textContent=root?'Changed fields · '+root.fields.join(', '):
      'Totals count each PID once. Select a definition for its reference paths.';
    for(const side of ['baseline','candidate']){
      const col=put(result,'div',''),all=summary[side],item=root&&root[side];
      const label=side==='baseline'?'Baseline':'Candidate';
      if(root&&!item){put(col,'h3',label+' · definition absent');continue}
      const ids=item?new Set(item.pids):null;
      const parts=ids?all.parts.filter(p=>ids.has(p.pid)):all.parts;
      put(col,'h3',label+' · '+parts.length+' PIDs · '+(item||all).elements.toLocaleString()+' elements');
      if(item){
        put(col,'small','Definition · '+item.source);
        for(const link of item.links){
          const row=put(col,'p',link.via.join(' ')+' → '+link.kind+' '+link.id+' · '+link.field.toUpperCase());
          put(row,'small',link.source);
        }
        if(!parts.length&&!item.links.length)put(col,'p','No supported references found.');
      }
      if(parts.length){
        const panel=put(col,'details','');
        put(panel,'summary','Linked parts and sample element IDs');
        panel.open=parts.length<=4;
        for(const part of parts){
          const line=put(panel,'p','PID '+part.pid+' · '+(part.title||'Untitled'));
          put(line,'small',part.source||'Missing part definition');
          put(line,'small',Object.entries(part.counts).map(([k,n])=>k.slice(8)+' × '+n).join(' · ')||'No supported mesh');
          if(part.sample.length)put(line,'small','Sample · '+part.sample.map(([k,i])=>k.slice(8)+' '+i).join(', '));
        }
      }
    }
  }
  picker.addEventListener('change',review);review();
}
function area(k){
  if(/SEATBELT|AIRBAG|SENSOR|RETRACTOR/.test(k)) return 'Restraints';
  if(/SPOTWELD|CONSTRAINED|JOINT/.test(k)) return 'Connections';
  if(/^(CONTACT|RIGIDWALL)/.test(k)) return 'Contacts and walls';
  if(/^(BOUNDARY|LOAD|INITIAL)/.test(k)) return 'Loads and conditions';
  if(/^(CONTROL|DAMPING|HOURGLASS)/.test(k)) return 'Solver controls';
  if(/^(MAT_|EOS|SECTION|PART)/.test(k)) return 'Parts and materials';
  if(k.startsWith('DATABASE')) return 'Output requests';
  if(/^(NODE|ELEMENT)/.test(k)) return 'Mesh';
  if(/^(SET|DEFINE|PARAMETER)/.test(k)) return 'Definitions and sets';
  return 'Other';
}
for(const name of Array.from(new Set(d.changes.map(c=>area(c.kind)))).sort()) put(el('area'),'option',name);
for(const s of ['total','modified','added','removed']){
  const box=put(el('stats'),'div',s==='total'?'Changed entities':s[0].toUpperCase()+s.slice(1),s);
  put(box,'strong',s==='total'?d.changes.length:d.changes.filter(c=>c.status===s).length);
}
for(const kind of new Set(d.changes.map(c=>c.kind))) put(el('kind'),'option',kind);
let offset=0, matches=[];
const size=50;
function filter(){
  const q=el('query').value.toLowerCase().trim();
  matches=d.changes.filter(c=>(!el('area').value||area(c.kind)===el('area').value)
    &&(!el('kind').value||el('kind').value===c.kind)
    &&(!el('status').value||el('status').value===c.status)
    &&(!q||JSON.stringify(c).toLowerCase().includes(q)));
  offset=0; draw();
}
function draw(){
  const rows=el('rows'); rows.textContent='';
  for(const c of matches.slice(offset,offset+size)){
    const fields=Object.entries(c.fields);
    fields.forEach(([name,values],i)=>{
      const row=put(rows,'tr','');
      if(i===0){
        const entity=put(row,'td',c.kind+' #'+c.id); entity.rowSpan=fields.length;
        if(c.mode) put(entity,'small',c.mode);
        if(c.weld) put(entity,'small',c.weld[0]===c.weld[1]?c.weld[0]:c.weld.map(x=>x||'—').join(' → '));
        put(row,'td',c.status,c.status).rowSpan=fields.length;
      }
      put(row,'td', ['members','segments','ranges'].includes(name)&&c.status==='modified'?name+' (out / in)':name);
      values.forEach((v,j)=>{
        const cell=put(row,'td',v===null?'—':Array.isArray(v)?v.map(x=>Array.isArray(x)?JSON.stringify(x):x).join(', '):v);
        const src=j?c.candidate:c.baseline;
        if(i===0&&src) put(cell,'small',src);
      });
    });
  }
  el('count').textContent=matches.length?
    (offset+1)+'–'+Math.min(offset+size,matches.length)+' of '+matches.length+' entities':
    d.changes.length?'No matching changes':'No changes found in compared data';
  el('prev').disabled=offset===0; el('next').disabled=offset+size>=matches.length;
}
for(const id of ['query','area','kind','status']) el(id).oninput=filter;
el('clear').onclick=()=>{for(const id of ['query','area','kind','status']) el(id).value='';filter()};
el('prev').onclick=()=>{offset-=size;draw()};
el('next').onclick=()=>{offset+=size;draw()};
filter();
</script></html>"""


def run_panels(result):
    panels = []
    if "investigation" in result:
        import dynadiff_investigation_view
        panels.append(dynadiff_investigation_view)
    if "gates" in result:
        import dynadiff_gate_view
        panels.append(dynadiff_gate_view)
    if "variants" in result:
        import dynadiff_variant_view
        panels.append(dynadiff_variant_view)
    if "histories" in result:
        import dynadiff_history_view
        panels.append(dynadiff_history_view)
    if "results" in result:
        import dynadiff_result_view
        panels.append(dynadiff_result_view)
    if "diagnostics" in result:
        import dynadiff_diagnostic_view
        panels.append(dynadiff_diagnostic_view)
    return panels


def render_runs(runs):
    panels = run_panels(runs)
    head = TEMPLATE.split("</style>",1)[0].replace("Deck comparison","Solver run comparison")
    data = json.dumps(runs,allow_nan=False).replace("<",r"\u003c")
    return head+"".join(p.STYLE for p in panels)+"""</style><header><div><b>DynaDiff</b> &nbsp; / &nbsp; LS-DYNA
<h1>Solver run comparison</h1></div></header><main>"""+"".join(p.PANEL for p in panels)+"""</main>
<script type="application/json" id="data">"""+data+"""</script>
<script>
const el=id=>document.getElementById(id),d=JSON.parse(el('data').textContent);
function put(parent,tag,text,cls=''){
 const node=document.createElement(tag);node.textContent=text;node.className=cls;parent.append(node);return node;
}
"""+"".join(p.SCRIPT for p in panels)+"</script></html>"
