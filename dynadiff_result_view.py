"""GLSTAT and MATSUM review using the shared offline curve viewer."""
from dynadiff_material_view import CHART, STYLE as BASE, chart_panel

STYLE = BASE.replace("#mat","#res")+"""
#resPanel h3{margin:14px 0 6px;font-size:16px}
#resPanel input[type=search]{width:min(100%,320px);padding:7px;margin-bottom:8px}
#resPanel button{padding:4px 7px;color:#15598a}
#resPanel .clip{max-height:330px;overflow:auto}
#resPanel th{position:sticky;top:0}
#resPanel #resStats{color:#154776;font-weight:bold;margin:8px 0}
#resPanel #resPick{font-weight:bold}
#resPanel #resLegend{display:flex;flex-wrap:wrap;gap:10px}
#resPanel select{max-width:100%}
#resPanel .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin:12px 0}
#resPanel .cards div{padding:10px;background:#eff5fa;border-radius:6px;border-left:3px solid #128477}
#resPanel strong{font-size:18px}
"""
PANEL = """
<section id="resPanel">
<h2>Energy and mass comparison</h2>
<small id="resFiles"></small><div id="resWarnings"></div>
<div class="cards" id="resCards"></div>
<select id="resPick" aria-label="Global or part histories"></select>
"""+chart_panel("res").replace("Input curves in deck units","Result histories in run units").replace("Deck units","Run units")+"""
<h3>GLSTAT · values at the last shared time</h3>
<div class="clip"><table><thead><tr><th>Channel</th><th>Time</th><th>Baseline</th><th>Candidate</th><th>Delta</th></tr></thead>
<tbody id="resGlobals"></tbody></table></div>
<small>Balance residual = change in total energy minus change in external work since each run’s first sample.
Energy ratio uses reported values. Check units, time origins and output settings.</small>
<h3>MATSUM · part comparison</h3>
<select id="resMetric" aria-label="Part comparison metric">
<option value="internal energy">Internal energy change</option>
<option value="hourglass energy">Hourglass energy at end</option>
<option value="added mass">Added mass at end</option>
<option value="kinetic energy">Kinetic energy at end</option></select>
<div id="resStats"></div>
<input type="search" id="resQuery" placeholder="Find part ID or name" aria-label="Find MATSUM part">
<div class="clip"><table><thead><tr><th>Part</th><th>Baseline</th><th>Candidate</th><th>Delta</th><th>History</th></tr></thead>
<tbody id="resParts"></tbody></table></div>
<small id="resNote"></small>
</section>
"""
SCRIPT = "(()=>{" + CHART + r"""
 const r=d.results,pick=el('resPick'),plot=chart('res'),query=el('resQuery');
 const names=p=>[...new Set(p.names.filter(Boolean))].join(' → ');
 const global=Object.keys(r.curves).length>0;
 const sources=new Map();
 if(global)sources.set('global',r.curves);
 for(const p of r.parts)if(p.curves)sources.set(String(p.pid),p.curves);
 if(global)put(pick,'option','GLSTAT · global').value='global';
 for(const p of r.parts)if(p.curves)put(pick,'option','Part '+p.pid+' · '+names(p)).value=p.pid;
 function select(id,role){
   pick.value=id;plot({curves:sources.get(id),time:true});
   if(role){el('resRole').value=role;el('resRole').onchange()}
 }
 function jump(id,role){
   select(id,role);pick.scrollIntoView({block:'start'});
 }
 pick.onchange=()=>select(pick.value);
 select(pick.value);
 el('resFiles').textContent=[r.baseline,r.candidate].map(s=>s.name+' · '+Object.entries(s.files).map(([k,v])=>
   k+' '+v.samples+' samples ['+fmt(v.start)+', '+fmt(v.end)+']').join(' · ')).join('    →    ');
 const warnings=[...r.warnings];
 for(const [name,run] of [['Baseline',r.baseline],['Candidate',r.candidate]])
   for(const message of run.warnings)warnings.push(name+' · '+message);
 if(warnings.length){
   const det=put(el('resWarnings'),'details','');put(det,'summary',warnings.length+' coverage notes','removed');
   for(const message of warnings)put(det,'small',message);
 }
 for(const [key,pair] of Object.entries(r.curves)){
   const row=put(el('resGlobals'),'tr','');
   const btn=put(put(row,'td',''),'button',key);
   btn.onclick=()=>jump('global',key);
   for(const v of [pair.overlap?.[1],pair.end?.[0],pair.end?.[1],signed(pair.delta)])put(row,'td',fmt(v));
   if(pair.end&&['internal energy','energy ratio','hourglass energy','added mass'].includes(key)){
     const box=put(el('resCards'),'div','');put(box,'small',key.toUpperCase());
     put(box,'strong',pair.end.map(fmt).join(' → '));put(box,'small','Δ '+signed(pair.delta)+' at time '+fmt(pair.overlap[1]));
   }
 }
 el('resStats').textContent=r.window?'Time '+r.window.map(fmt).join(' → ')+' · ranked by absolute delta':'No shared part interval';
 function list(){
   const key=el('resMetric').value,term=query.value.trim().toLowerCase(),root=el('resParts');root.textContent='';
   const matches=r.parts.filter(p=>(p.pid+' '+names(p)).toLowerCase().includes(term));
   const score=p=>p.metrics[key].delta==null?-1:Math.abs(p.metrics[key].delta);
   matches.sort((a,b)=>score(b)-score(a)||a.pid-b.pid);
   for(const p of matches.slice(0,150)){
     const m=p.metrics[key];
     const tr=put(root,'tr',''),td=put(tr,'td','');
     if(p.curves&&key in p.curves)put(td,'button',p.pid).onclick=()=>jump(String(p.pid),key);
     else td.textContent=p.pid;
     put(td,'small',names(p));
     for(const x of [m.baseline,m.candidate,signed(m.delta),p.status])put(tr,'td',fmt(x));
   }
   el('resNote').textContent='Showing '+Math.min(150,matches.length)+' of '+matches.length+' matching IDs. '+
     (r.omitted?r.omitted+' histories omitted by the plot limit. ':'')+'A dash indicates unavailable data.';
 }
 el('resMetric').onchange=query.oninput=list;list();
})();
"""
