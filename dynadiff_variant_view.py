"""Offline multi-run KPI heatmap and channel detail."""
STYLE = """
#variants{padding:18px;overflow-wrap:anywhere}
#variants h2{margin:0 0 6px;font-size:21px}
#variants h3{font-size:17px;margin:18px 0 8px}
#variants .scroll{max-height:380px;overflow:auto}
#variants table{white-space:nowrap;font-variant-numeric:tabular-nums;border-collapse:separate;border-spacing:2px}
#variants th{position:sticky;top:0;z-index:2}
#variants td,#variants th{padding:8px 10px;text-align:right}
#variants tr>:first-child{text-align:left;position:sticky;left:0;background:#eef4fa;z-index:1}
#variants tr>th:first-child{z-index:3;background:#d9e7f3}
#variants button{display:block;background:none;border:0;width:100%;cursor:pointer;font:inherit;color:#153f64;text-align:right}
#variants button:hover{text-decoration:underline}
#variants button:focus{outline:2px solid #105f94}
#variants input,#variants select{padding:7px;max-width:100%;margin:4px 6px 6px 0}
#vDetail strong{font-size:17px}
#vDetail{background:#edf4fc;border-left:4px solid #206897;padding:12px;margin-top:12px;line-height:1.65}
#variants .good{color:#086142;font-weight:bold}
#variants .bad{color:#a6341c;font-weight:bold}
#vMeta{margin:10px 0;font-weight:bold;color:#21557d}
#vLegend{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
#vLegend span{border-radius:4px;padding:4px 8px;font-size:13px}
"""
PANEL = """
<section id="variants">
<h2>Design variant comparison</h2>
<div id="vMeta"></div><small id="vMethod"></small>
<div class="scroll"><table><thead><tr><th>Variant</th><th>Rank</th><th>Improved</th><th>Regressed</th>
<th>Within tolerance</th><th>Mean NRMSE</th><th>Coverage</th></tr></thead><tbody id="vRuns"></tbody></table></div>
<h3>KPI heatmap</h3>
<select id="vMetric" aria-label="Metric"><option value="goals">Configured goals</option>
<option value="peak">Absolute peak</option><option value="time">Peak time</option>
<option value="impulse">Signed impulse</option><option value="delta_v">Velocity change</option>
<option value="all">All metrics</option></select>
<select id="vDisplay" aria-label="Value display"><option value="percent">Change (%)</option>
<option value="delta">Change in run units</option><option value="value">Candidate value</option></select>
<input type="search" id="vQuery" placeholder="Find a source or axis" aria-label="Filter KPI rows">
<div id="vLegend"></div>
<div class="scroll"><table><thead id="vHead"></thead><tbody id="vCells"></tbody></table></div>
<small id="vCount"></small>
<div id="vDetail" aria-live="polite"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.variants,runs=r.runs,goals=Object.keys(r.goals).length;
 const metric=el('vMetric'),display=el('vDisplay'),query=el('vQuery'),detail=el('vDetail');
 const fmt=x=>x==null?'—':String(+x.toPrecision(6));
 const pct=x=>x==null?'—':fmt(x)+'%';
 const names=new Map();
 for(const v of runs)names.set(v.name,(names.get(v.name)||0)+1);
 const name=v=>names.get(v.name)>1?v.name+' (#'+v.id+')':v.name;
 const unit=r.time_unit;
 const coverage=v=>Object.entries(v.notes).map(([k,n])=>k+' '+n).concat(v.added.map(k=>'Added '+k)).join(' · ')||'Complete';
 el('vMeta').textContent='Baseline · '+r.baseline+'    /    '+runs.length+' variants    /    '+goals+' goals    /    Time in '+unit+
   (r.cfc?' · CFC '+r.cfc:' · unfiltered')+' · Δv in '+(r.accel_unit?'m/s':'acceleration × '+unit);
 el('vMethod').textContent=(goals?'Fewest regressions first, then most improvements, then lowest mean NRMSE. Tolerance ±'+pct(r.tolerance)+'. ':
   'Ranked by similarity to the baseline. No engineering goals assigned. ')+
   'Mean NRMSE uses nonzero baseline components. Unranked runs have coverage notes.';
 for(const v of runs){
   const tr=put(el('vRuns'),'tr','');
   put(tr,'td',name(v));put(tr,'td',fmt(v.rank));
   for(const key of ['improved','regressed','neutral'])
     put(tr,'td',goals?v[key]:'—',v[key]?(key==='improved'?'good':key==='regressed'?'bad':''):'');
   put(tr,'td',v.mean_nrmse==null?'—':pct(v.mean_nrmse*100));
   put(tr,'td',coverage(v),Object.keys(v.notes).length?'bad':'');
 }
 const head=put(el('vHead'),'tr','');
 for(const label of ['Channel / KPI','Baseline',...runs.map(name)])put(head,'th',label);
 if(!goals){metric.options[0].disabled=true;metric.value='peak'}
 const colors={'improved':'#bfebd9','regressed':'#ffcbbc','within tolerance':'#e6f1ed','changed':'#d5e7fe','unchanged':'#edf3fa','unavailable':'#efeff2'};
 for(const [label,color] of Object.entries(colors)){
   if(!goals&&['improved','regressed','within tolerance'].includes(label))continue;
   put(el('vLegend'),'span',label).style.background=color;
 }
 function inspect(k,v){
   const def=r.definitions[k],c=v.cells[k],s=v.scores[k.slice(0,k.lastIndexOf('/'))];
   detail.textContent='';
   put(detail,'strong',name(v)+' · '+k+' · '+(c?c.status:'unavailable'));
   if(!c){put(detail,'div',coverage(v)==='Complete'?'Undefined peak time':coverage(v));return}
   put(detail,'div','Baseline '+fmt(def.baseline)+' → '+fmt(c.value)+' · Δ '+fmt(c.delta)+' · '+pct(c.percent)+
     ' · Window '+def.window.map(fmt).join(' to ')+' '+unit);
   put(detail,'div','Correlation '+fmt(s.correlation)+' · Best r '+fmt(s.best_correlation)+' · Lag '+fmt(s.lag)+
     ' · NRMSE '+(s.nrmse==null?'—':pct(s.nrmse*100))+' · Inside ±'+pct(r.similarity.corridor_percent)+' corridor '+pct(s.inside_percent));
 }
 function draw(){
   const body=el('vCells');body.textContent='';detail.textContent='';
   const keys=Object.keys(r.definitions).filter(k=>k.toLowerCase().includes(query.value.toLowerCase().trim())&&
     (metric.value==='all'||(metric.value==='goals'?r.definitions[k].goal:k.endsWith('/'+metric.value))));
   for(const k of keys.slice(0,250)){
     const tr=put(body,'tr',''),def=r.definitions[k];
     put(tr,'td',k+(def.goal?' · '+def.goal:''));put(tr,'td',fmt(def.baseline));
     for(const v of runs){
       const cell=put(tr,'td',''),c=v.cells[k],status=c?c.status:'unavailable';
       cell.style.background=status==='changed'&&c.percent!=null?
         'rgba(63,136,213,'+(.09+.36*Math.min(1,Math.abs(c.percent)/50))+')':colors[status];
       const label=!c?'—':display.value==='percent'?pct(c.percent):fmt(c[display.value]);
       const btn=put(cell,'button',label);btn.title=status;btn.setAttribute('aria-label',name(v)+' '+k+' '+label+' '+status);
       btn.onclick=()=>inspect(k,v);
     }
   }
   el('vCount').textContent='Showing '+Math.min(keys.length,250)+' of '+keys.length+' rows. Select a cell for details. Blue deepens with absolute change up to 50%. Percentage change is undefined at a zero baseline.';
   if(keys.length)inspect(keys[0],runs[0]);else detail.textContent='No matching KPIs.';
 }
 query.oninput=metric.onchange=display.onchange=draw;draw();
})();
"""
