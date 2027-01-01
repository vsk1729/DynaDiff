"""Offline tied contact and weld endpoint evidence."""
STYLE = """
#tiePanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#tiePanel h2{margin:0 0 4px;font-size:19px}
#tiePanel a{color:#155a94}
#tiePanel nav{margin:10px -4px}
#tiePanel nav>*{max-width:97%}
#tieRows{max-height:480px;overflow:auto}
#tieRows article,#tieHead{display:grid;grid-template-columns:1.1fr 1fr 1fr;gap:12px;padding:11px 4px;border-top:1px solid #dce5ee;font-size:14px}
#tieRows article>div{min-width:0}
#tieHead{background:#ecf3f9;font-weight:bold}
#tieRows h3{font-size:14px;margin:5px 0}
#tieRows span{font-weight:bold;font-size:12px;display:inline-block;padding:3px 6px;border-radius:5px;background:#dfeefb;color:#164a81}
#tieRows .alert{background:#ffeaed;color:#952339}
#tieScope div{background:#fff1ce;color:#65420a;padding:4px 8px}
#tieRows .metric{font-weight:bold;color:#105e54}
#tieRows .mobile{display:none}
@media(max-width:670px){#tieRows article{grid-template-columns:1fr 1fr}#tieRows article>div:first-child{grid-column:1/-1}#tieHead{display:none}#tieRows .mobile{display:block}}
"""
PANEL = """
<section id="tiePanel">
<h2>Weld endpoints and tied surfaces</h2>
<div id="tieSummary"></div>
<small>Nearest declared faces in deck units. Review candidates against solver diagnostics. See <a href="#weldPanel">direct weld hosts</a> and <a href="#contactPanel">contact definitions</a>.</small>
<div id="tieScope"></div>
<nav><select id="tieMode" aria-label="Review mode"><option value="welds">Weld endpoint changes</option><option value="ties">Tied surface candidates</option></select>
<select id="tieStatus" aria-label="Change type"></select>
<input type="search" id="tieFind" placeholder="Search node, PID or weld ID" aria-label="Search connectivity">
<button id="tieReset">Reset</button></nav>
<small id="tieCount" aria-live="polite"></small>
<div id="tieHead"><div>Review item</div><div>Baseline</div><div>Candidate</div></div>
<div id="tieRows"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.connectivity,mode=el('tieMode'),status=el('tieStatus'),query=el('tieFind'),body=el('tieRows');
 const initial=r.endpoints.details?'welds':'ties',sides=['baseline','candidate'];
 const summary=k=>r.baseline[k]+' → '+r.candidate[k],ids=a=>a.length?a.join(', '):'none';
 el('tieSummary').textContent='Node/contact pairs '+summary('candidates')+' · Equal nearest faces '+summary('ambiguous')+
   (r.gap_limit==null?' · No gap limit':' · Above '+r.gap_limit+' units '+summary('over_limit'));
 for(const c of r.contacts)for(const side of sides)if(c[side])for(const msg of c[side].warnings)
   put(el('tieScope'),'div',side+' · '+c.kind+' '+c.id+' · '+msg);
 function draw(){
   const endpoints=mode.value==='welds',info=endpoints?r.endpoints:r,term=query.value.trim().toLowerCase();
   const rows=info.records.filter(x=>(!status.value||x.status===status.value)&&(!term||JSON.stringify(x).toLowerCase().includes(term)));
   el('tieCount').textContent=rows.length+' matching · '+info.details+' review records'+
     (info.details>info.records.length?' · filtered within first '+info.records.length+' records':'');
   body.textContent='';
   if(!rows.length)put(body,'small','No matching changes or flagged candidates');
   let start=0;
   function more(){
     for(const row of rows.slice(start,start+100)){
       const article=put(body,'article',''),title=put(article,'div','');
       put(title,'span',row.status,['removed','outside gap limit','lost all candidates','missing node'].includes(row.status)?'alert':'');
       put(title,'h3',row.kind+' '+row.id);
       put(title,'div','Node '+row.node);
       if(row.reasons)put(title,'small',row.reasons.join(' · '));
       for(const side of sides){
         const x=row[side],col=put(article,'div','');
         put(col,'small',side,'mobile');
         if(!x){put(col,'div',row.status==='unresolved'?'Unresolved':'Absent');continue}
         if(endpoints){
           put(col,'div','Direct PIDs · '+ids(x.hosts));
           put(col,'div','Tie candidates · '+x.ties,'metric');
           put(col,'div','Target PIDs · '+ids(x.pids));
           if(r.gap_limit!=null)put(col,'small','Within limit · '+x.within);
           if(x.missing)put(col,'span','Missing node','alert');
         }else{
           put(col,'div','Gap '+Number(x.gap.toPrecision(7)),x.over_limit?'alert':'metric');
           put(col,'div',x.eid==null?'Segment '+x.nodes.join(', '):'EID '+x.eid+' · PIDs '+ids(x.pids));
           put(col,'small',x.domain+' '+x.target);
           if(x.matches>1)put(col,'small',x.matches+' equally near faces');
           for(const w of x.welds)put(col,'small',w.kind+' '+w.id);
         }
       }
     }
     start+=100;
     if(start<rows.length){const b=put(body,'button','Show more');b.onclick=()=>{b.remove();more()}}
   }
   more();body.scrollTop=0;
 }
 function setup(){
   status.textContent='';put(status,'option','All changes').value='';
   const data=mode.value==='welds'?r.endpoints:r;
   for(const s of [...new Set(data.records.map(x=>x.status))].sort())put(status,'option',s).value=s;
   draw();
 }
 function reset(){query.value='';mode.value=initial;setup()}
 mode.onchange=setup;status.onchange=query.oninput=draw;el('tieReset').onclick=reset;reset();
})();
"""
