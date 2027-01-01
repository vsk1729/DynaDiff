"""Inspect part fits separately from the original ID-based review."""
STYLE = """
#alignPanel{margin:16px 4px;padding:16px;overflow-wrap:anywhere}
#alignPanel h2{font-size:19px;margin:0 0 6px}
#alignPanel nav{margin:10px -4px}
#alignPanel .scroll{overflow:auto;max-height:420px}
#alignPanel th{position:sticky;top:0}
#alignPanel td,#alignPanel th{min-width:98px;padding:8px;font-size:13px}
#alignPanel td:last-child{min-width:185px}
#alignPanel details{padding:0;margin:6px 0}
#alignPanel summary{cursor:pointer}
#alignCount{font-weight:bold;color:#14528b}
"""
PANEL = """
<section id="alignPanel">
<h2>Rigid alignment and shell remeshing</h2>
<small>Advisory part pairs in deck units. Transform baseline points by R × point + translation.
Remesh candidates use sampled gaps in both directions. Review normals, properties and contacts separately.</small>
<nav><input type="search" id="alignQuery" placeholder="PID or edited field" aria-label="Find aligned parts">
<select id="alignStatus" aria-label="Alignment result"><option value="">All results</option></select>
<span id="alignCount" aria-live="polite"></span></nav>
<div class="scroll"><table><thead><tr><th>PID pair</th><th>Result</th><th>Elements</th><th>Rotation</th>
<th>Max gap</th><th>Evidence and PART edits</th></tr></thead><tbody id="alignRows"></tbody></table></div>
<small>Counts include each unpaired part separately. The ID comparison and 3D preview retain the original positions.</small>
</section>
"""
SCRIPT = r"""
(()=>{
 const report=d.alignment, status=el('alignStatus'), query=el('alignQuery'), root=el('alignRows');
 const fmt=v=>v==null?'—':String(+v.toPrecision(7)), vec=v=>v.map(fmt).join(', ');
 for(const [key,n] of Object.entries(report.counts))put(status,'option',key+' ('+n+')').value=key;
 function show(){
   root.textContent='';
   const q=query.value.trim().toLowerCase();
   for(const r of report.records){
     if(status.value && status.value!==r.status)continue;
     if(q&&![r.baseline,r.candidate,...r.alternatives,...Object.keys(r.edits||{})].join(' ').toLowerCase().includes(q))continue;
     const row=put(root,'tr','');
     put(row,'td',(r.baseline??'—')+' → '+(r.candidate??'—'));
     put(row,'td',r.status,r.status==='ambiguous'?'removed':'modified');
     put(row,'td',r.elements?r.elements.join(' → '):'—');
     put(row,'td',r.rotation?fmt(r.degrees)+'°':'—');
     put(row,'td',fmt(r.maximum));
     const info=put(row,'td',r.reason||'');
     if(r.alternatives.length)put(info,'small','Possible PID · '+r.alternatives.join(', '));
     if(!r.rotation)continue;
     for(const [k,v] of Object.entries(r.edits))put(info,'div',k.toUpperCase()+' '+v.map(x=>x??'—').join(' → '),'removed');
     put(info,'small','Translation · '+vec(r.translation));
     const detail=put(info,'details','');
     put(detail,'summary','Fit details');
     put(detail,'div','Nodes · '+r.nodes.join(' → '));
     if(r.areas[0]!=null)put(detail,'div','Area · '+r.areas.map(fmt).join(' → '));
     put(detail,'div',r.samples+' samples · RMS '+fmt(r.rms));
     put(detail,'small','Rotation matrix');
     for(const line of r.rotation)put(detail,'div',vec(line));
   }
   el('alignCount').textContent=root.children.length+' of '+report.records.length+' rows · tolerance '+fmt(report.tolerance);
 }
 status.onchange=query.oninput=show;show();
})();
"""
