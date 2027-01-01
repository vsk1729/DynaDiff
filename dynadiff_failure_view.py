"""Local failure review with the same curve controls as the material panel."""
from dynadiff_material_view import CHART, STYLE as MATERIAL_STYLE, chart_panel

STYLE = MATERIAL_STYLE.replace("#mat", "#fail") + """
#failPanel input[type=search]{width:auto;margin:4px 0}
#failWarnings{color:#933b0c}
#failSource{margin:8px 0}
#failCounts{margin:6px 0;color:#2058a2}
"""

PANEL = """
<section id="failPanel">
<h2>Failure and damage inputs</h2>
<small>Linked means the card stayed the same while a referenced curve or table changed.
Values describe deck inputs only. They do not predict failure.</small>
<div id="failCounts"></div>
<select id="failFilter" aria-label="Failure review filter">
<option value="all">All cards</option><option value="changed">Changed</option>
<option value="linked">Linked only</option><option value="warnings">Warnings</option>
</select>
<input type="search" id="failSearch" placeholder="MID, PID, keyword or file" aria-label="Search failure inputs">
<select id="failPick" aria-label="Failure card"></select>
<div id="failDetail">
<div id="failSource"></div><div id="failWarnings"></div>
""" + chart_panel("fail") + """
<details open><summary id="failSummary"></summary>
<div class="props"><table><thead><tr><th>Field</th><th>Baseline</th><th>Candidate</th><th>Change</th></tr></thead>
<tbody id="failRows"></tbody></table></div></details>
</div></section>
"""

SCRIPT = "(()=>{" + CHART + r"""
 const items=d.failure.items, pick=el('failPick'), filter=el('failFilter'), search=el('failSearch');
 const plot=chart('fail');
 function select(){
   const m=items[pick.value];
   el('failDetail').hidden=!m;
   if(!m)return;
   const src=el('failSource'), warnings=el('failWarnings'), rows=el('failRows');
   src.textContent=warnings.textContent=rows.textContent='';
   m.sources.forEach((s,i)=>put(src,'small',(i?'Candidate':'Baseline')+' · '+
      (s?s+' · PID '+(m.parts[i].join(', ')||'—')+' · '+m.elements[i]+' elements':'absent')));
   for(const w of m.warnings)put(warnings,'div',w);
   const edited=p=>JSON.stringify(p.baseline)!==JSON.stringify(p.candidate);
   let count=0;
   for(const [field,p] of Object.entries(m.properties).sort((a,b)=>edited(b[1])-edited(a[1]))){
     const row=put(rows,'tr','',edited(p)?'edited':'');
     if(edited(p))count++;
     for(const v of [field.toUpperCase(),p.baseline,p.candidate,signed(p.delta)])put(row,'td',fmt(v));
   }
   el('failSummary').textContent=count+' changed fields · '+Object.values(m.curves).filter(p=>p.changed).length+' changed series';
   plot(m);
 }
 function refresh(){
   pick.textContent='';
   items.forEach((m,i)=>{
     if(filter.value==='changed'&&m.status==='unchanged'||filter.value==='linked'&&m.status!=='linked'||
        filter.value==='warnings'&&!m.warnings.length)return;
     const label=m.status+' · MID '+m.mid+' · '+m.kind;
     if(![label,...m.parts,...m.sources].join(' ').toLowerCase().includes(search.value.trim().toLowerCase()))return;
     put(pick,'option',label).value=i;
   });
   el('failCounts').textContent=pick.length+' of '+items.length+' cards · '+
     items.filter(m=>m.status!=='unchanged').length+' changed · '+items.filter(m=>m.warnings.length).length+' with warnings';
   pick.hidden=!pick.length;
   select();
 }
 pick.onchange=select;filter.onchange=search.oninput=refresh;refresh();
})();
"""
