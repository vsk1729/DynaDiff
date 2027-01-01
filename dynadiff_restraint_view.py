"""Self-contained occupant and restraint input review."""
STYLE = """
#restPanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#restPanel h2{margin:0 0 4px;font-size:19px}
#restPanel nav{margin:10px -4px}
#restPanel nav>*{max-width:97%}
#restRows{max-height:520px;overflow:auto}
#restRows article{display:grid;grid-template-columns:36% 1fr;gap:14px;border-top:1px solid #dce5ee;padding:12px 4px;font-size:14px}
#restRows article>div{min-width:0}
#restRows h3{font-size:14px;margin:5px 0}
#restRows span{font-weight:bold;display:inline-block;padding:3px 7px;border-radius:5px;background:#edf3fa;font-size:12px}
#restRows .indirect{color:#12645d;background:#dff6f1}
#restRows .notice{background:#fff1ce;color:#69410a;padding:3px 7px}
#restRows details{margin:4px 0;padding:0}
#restRows .metric{color:#175a96;font-weight:bold}
@media(max-width:660px){#restRows article{grid-template-columns:1fr;gap:5px}}
"""
PANEL = """
<section id="restPanel">
<h2>Occupant and restraint inputs</h2>
<div id="restSummary"></div>
<small>Indirect changes follow linked inputs. Distances use deck coordinates. N1–N2 is the straight distance between belt nodes, independent of SLEN.</small>
<div id="restScope"></div>
<nav><select id="restGroup" aria-label="Restraint family"><option value="">All families</option></select>
<select id="restStatus" aria-label="Restraint change"><option value="">All statuses</option></select>
<input id="restFind" type="search" aria-label="Search restraints" placeholder="Find ID, keyword or field">
<button id="restReset">Reset</button></nav>
<div id="restRows"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.restraints,group=el('restGroup'),status=el('restStatus'),query=el('restFind'),body=el('restRows');
 const show=v=>v==null?'—':String(v),fmt=v=>v==null?'—':Number(v.toPrecision(7));
 el('restSummary').textContent=Object.entries(r.counts).map(([k,n])=>n+' '+k).join(' · ')||'No supported restraint inputs';
 for(const note of r.scope)put(el('restScope'),'small',note);
 for(const [node,key] of [[group,'group'],[status,'status']])
   for(const v of [...new Set(r.records.map(x=>x[key]))].sort())put(node,'option',v).value=v;
 function draw(){
   const term=query.value.trim().toLowerCase();
   const list=r.records.filter(x=>(!group.value||group.value===x.group)&&(!status.value||status.value===x.status)&&
     (!term||JSON.stringify(x).toLowerCase().includes(term)));
   body.textContent='';
   if(!list.length)put(body,'small','No matching review records');
   let start=0;
   function more(){
     for(const x of list.slice(start,start+100)){
       const article=put(body,'article',''),left=put(article,'div',''),right=put(article,'div','');
       put(left,'span',x.group+' · '+x.status,x.status);
       put(left,'h3',x.kind+' '+x.id);
       put(left,'small',show(x.baseline)+' → '+show(x.candidate));
       for(const [k,[a,b]] of Object.entries(x.fields))put(right,'div',k.toUpperCase()+'  '+show(a)+' → '+show(b));
       if(x.members)put(right,'div','Landmarks '+x.members.baseline+' → '+x.members.candidate+' · '+x.moved+' moved');
       for(const text of x.evidence)put(right,'div',text);
       if(x.chord)put(right,'div','N1–N2 distance '+fmt(x.chord.baseline)+' → '+fmt(x.chord.candidate),'metric');
       if(x.largest&&x.largest.length){
         const info=put(right,'details','');put(info,'summary','Largest landmark shifts');
         for(const point of x.largest)put(info,'div','Node '+point.nid+' · '+fmt(point.distance)+' · ΔXYZ '+point.delta.map(fmt).join(', '));
       }
       for(const note of x.warnings)put(right,'div',note,'notice');
     }
     start+=100;
     if(start<list.length){const b=put(body,'button','Show more');b.onclick=()=>{b.remove();more()}}
   }
   more();body.scrollTop=0;
 }
 group.onchange=status.onchange=query.oninput=draw;
 el('restReset').onclick=()=>{group.value=status.value=query.value='';draw()};
 draw();
})();
"""
