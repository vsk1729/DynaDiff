"""Offline crash pulse and force comparison."""
from dynadiff_material_view import CHART, STYLE as BASE, chart_panel

STYLE = BASE.replace("#mat", "#hist") + """
#histPanel #histLegend{display:flex;gap:12px;flex-wrap:wrap}
#histPanel #histSummary{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
#histSummary div{background:#eff5fa;border-left:3px solid #128477;padding:10px;flex:1 1 170px}
#histSummary strong{display:block;font-size:16px;margin-top:5px}
#histPanel #histInfo{color:#164b73;font-weight:bold;margin:10px 0}
#histPanel input[type=search]{max-width:300px;padding:7px}
#histPanel button{padding:5px;color:#15598a}
#histPanel th{position:sticky;top:0;white-space:nowrap}
#histPanel td{white-space:nowrap}
#histDetails{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
#histDetails div{flex:1 1 140px;background:#e3f5ed;border-radius:5px;padding:9px}
#histDetails strong{display:block;font-size:17px;color:#12564c}
#histDetails>small{width:100%}
#histPanel table{font-variant-numeric:tabular-nums}
"""
PANEL = """
<section id="histPanel">
<h2>Crash pulses and forces</h2>
<small>NODOUT · acceleration &nbsp; RCFORC · contact force &nbsp; SECFORC · section force</small>
<div id="histInfo"></div>
<small id="histMethod"></small>
<select id="histPick" aria-label="History source"></select>
<select id="histView" aria-label="Pulse overlay" hidden></select>
""" + chart_panel("hist").replace("Input curves in deck units","History in run units").replace("Deck units","Run units") + """
<div id="histSummary"></div>
<input type="search" id="histQuery" placeholder="Find source or ID" aria-label="Find history">
<div id="histScores" hidden>
<h3>Signal similarity</h3>
<small id="histBasis"></small>
<div id="histDetails"></div>
<label>Rank channels by <select id="histRank">
<option value="nrmse">Highest normalized error</option>
<option value="inside_percent">Least time in corridor</option>
<option value="correlation">Lowest correlation</option>
<option value="lag">Largest absolute lag</option></select></label>
<div class="props"><table><thead><tr><th>Source</th><th>Axis</th><th>NRMSE</th><th>In corridor</th><th>r at zero</th><th>Best r</th><th>Lag</th><th>Δ |peak|</th><th>Δ peak time</th><th>RMSE</th></tr></thead>
<tbody id="histRanking"></tbody></table></div>
<small id="histCount"></small>
</div>
<h3>Peak and impulse comparison</h3>
<small>Baseline → candidate (change). Signed peaks use the earliest largest absolute value within the shared window.
Impulse uses signed force components only. Forces remain unfiltered.</small>
<div class="props"><table>
<thead><tr><th>Source</th><th>Axis</th><th>Peak</th><th>Time of peak</th><th>Impulse</th><th class="pulseCol">Δv</th><th class="pulseCol">Duration</th><th>Shared time</th><th>Status</th></tr></thead>
<tbody id="histRows"></tbody></table></div>
<small id="histNote"></small></section>
"""
SCRIPT = "(()=>{" + CHART + r"""
 const r=d.histories,pick=el('histPick'),plot=chart('hist'),query=el('histQuery'),role=el('histRole');
 const cfg=r.processing||{},view=el('histView'),enabled=!!cfg.time_unit;
 for(const th of document.querySelectorAll('#histPanel .pulseCol'))th.hidden=!enabled;
 if(enabled){
   const notes=[cfg.cfc?'NODOUT · CFC '+cfg.cfc:'Raw NODOUT','Time in '+cfg.time_unit,'Δv in '+cfg.velocity_unit];
   if(cfg.threshold)notes.push('Full-record duration at resultant threshold '+fmt(cfg.threshold));
   if(cfg.align_node!=null)notes.push('Time zero at node '+cfg.align_node+' · original times '+cfg.origins.map(fmt).join(' / '));
   el('histMethod').textContent=notes.join(' · ');
 }
 const sources=new Map(r.rows.filter(row=>row.curves).map(row=>[row.name,row]));
 for(const name of sources.keys())put(pick,'option',name).value=name;
 el('histInfo').textContent=r.baseline+' → '+r.candidate+' · '+r.rows.length+' sources · '+
   r.rows.filter(row=>row.status!=='unchanged').length+' changed · '+r.rows.filter(row=>row.note).length+' coverage notes';
 const summary=v=>v?fmt(v[0])+' → '+fmt(v[1])+' ('+signed(v[2])+')':'—';
 const rank=el('histRank'),sim=r.similarity,unit=cfg.time_unit||'run time';
 const percent=x=>x==null?'—':fmt(x)+'%';
 const normalized=s=>percent(s.nrmse==null?null:s.nrmse*100);
 if(sim){
   el('histScores').hidden=false;
   el('histBasis').textContent='Green band ±'+fmt(sim.corridor_percent)+'% of baseline absolute peak. Positive lag means the candidate trails. Only best r uses the lag shift. A dash indicates an undefined metric.';
 }
 function details(row){
   if(!sim)return;
   const root=el('histDetails'),s=row.similarity[role.value];
   root.textContent='';
   if(view.value){root.textContent='Switch to Compare runs to see channel scores.';return}
   if(!s){root.textContent='Scores need complete histories and a shared interval.';return}
   for(const [title,value] of [['Correlation at zero',fmt(s.correlation)],['Best r / lag',fmt(s.best_correlation)+' / '+signed(s.lag)],['NRMSE',normalized(s)],['Time in corridor',percent(s.inside_percent)]]){
     const card=put(root,'div','');put(card,'small',title);put(card,'strong',value);
   }
   put(root,'small','Band ±'+fmt(s.corridor_width)+' · '+s.grid_points+' grid points · step '+fmt(s.step)+' · lag search ±'+fmt(s.lag_limit)+' ('+unit+')');
 }
 function ranking(matches){
   if(!sim)return;
   const root=el('histRanking'),rows=[];root.textContent='';
   for(const row of matches)for(const [axis,s] of Object.entries(row.similarity)){
     const v=s[rank.value],key=v==null?Infinity:rank.value==='lag'?-Math.abs(v):rank.value==='nrmse'?-v:v;
     rows.push({row,axis,s,key});
   }
   rows.sort((a,b)=>a.key-b.key);
   for(const {row,axis,s} of rows.slice(0,200)){
     const tr=put(root,'tr',''),cell=put(tr,'td','');
     if(row.curves)put(cell,'button',row.name).onclick=()=>{
       select(row.name,axis);pick.scrollIntoView({block:'start'});
     };
     else cell.textContent=row.name;
     for(const v of [axis,normalized(s),percent(s.inside_percent),fmt(s.correlation),fmt(s.best_correlation),
       signed(s.lag),signed(s.peak_magnitude_error),signed(s.peak_time_error),fmt(s.rmse)])put(tr,'td',v);
   }
   el('histCount').textContent='Showing '+Math.min(200,rows.length)+' of '+rows.length+' comparable channels. Use the source search to narrow the list.';
 }
 function update(){
   const row=sources.get(pick.value),m=row.metrics[role.value],root=el('histSummary');
   details(row);root.textContent=row.note;
   if(view.value){root.textContent='Raw and filtered '+view.value+' · table compares runs';return}
   if(row.duration){
     const box=put(root,'div','');put(box,'small','Pulse duration · '+cfg.time_unit);put(box,'strong',summary(row.duration));
   }
   if(!m){put(root,'small',row.status+' · comparison unavailable');return}
   for(const [field,title] of [['peak','Signed peak'],['time','Time of peak'],['impulse','Impulse'],['delta_v','Velocity change · '+cfg.velocity_unit]]){
     if(!m[field])continue;
     const box=put(root,'div','');put(box,'small',title);put(box,'strong',summary(m[field]));
   }
 }
 const change=role.onchange;
 role.onchange=()=>{change();update()};
 function select(name,axis){
   pick.value=name;view.textContent='';
   put(view,'option','Compare runs').value='';
   for(const side of Object.keys(sources.get(name).overlays||{}))
     put(view,'option',side+' · raw vs CFC '+cfg.cfc).value=side;
   view.hidden=view.options.length===1;
   display(axis);
 }
 function display(axis){
   const row=sources.get(pick.value),raw=!!view.value;
   el('histMode').options[1].textContent=raw?'Filtered − raw':'Candidate − baseline';
   plot({curves:raw?row.overlays[view.value]:row.curves,time:true,raw,scores:raw?null:row.similarity});
   if(axis){role.value=axis;role.onchange()}else update()
 }
 view.onchange=()=>display(role.value);
 pick.onchange=()=>select(pick.value);select(pick.value);
 function list(){
   const root=el('histRows'),term=query.value.toLowerCase().trim();root.textContent='';
   const matches=r.rows.filter(row=>row.name.toLowerCase().includes(term));
   ranking(matches);
   for(const row of matches.slice(0,100)){
     for(const axis of ['X','Y','Z','Resultant']){
       const tr=put(root,'tr',''),cell=put(tr,'td',''),m=row.metrics[axis]||{};
       if(row.curves)put(cell,'button',row.name).onclick=()=>{
         select(row.name,axis);pick.scrollIntoView({block:'start'});
       };
       else cell.textContent=row.name;
       for(const v of [axis,summary(m.peak),summary(m.time),summary(m.impulse),
         ...(enabled?[summary(m.delta_v),summary(row.duration)]:[]),
         row.window?row.window.map(fmt).join(' → '):'—',row.status+' '+row.note])put(tr,'td',v);
     }
   }
   el('histNote').textContent='Showing '+Math.min(matches.length,100)+' of '+matches.length+
     ' matching sources. '+r.omitted+' plots omitted by the history limit. A dash indicates unavailable data.';
 }
 rank.onchange=query.oninput=list;list();
})();
"""
