"""Offline parameter comparison and input tracing."""
STYLE = """
#paramPanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#paramPanel h2{font-size:19px;margin:0 0 5px}
#paramPanel nav{margin:10px -4px}
#paramPanel nav>*{max-width:97%}
#paramRows{max-height:520px;overflow:auto}
#paramRows article{display:grid;grid-template-columns:22% 1fr 1fr;gap:14px;border-top:1px solid #dce5ee;padding:13px 3px;font-size:14px}
#paramRows article>div{min-width:0}
#paramRows h3{font-size:15px;margin:4px 0}
#paramRows code{font:14px monospace}
#paramRows span{padding:3px 7px;font-weight:bold;font-size:12px;background:#edf3fa;border-radius:4px;display:inline-block}
#paramRows .indirect{color:#15615c;background:#dcf6f1}
#paramRows button{margin:2px;padding:3px 6px;font-size:12px;color:#135da4}
#paramRows details{margin:5px 0 0;padding:0}
#paramRows summary{font-size:13px}
#paramRows .value{color:#16589b;font-size:18px;font-weight:bold}
@media(max-width:670px){#paramRows article{grid-template-columns:1fr 1fr;gap:8px}#paramRows article>div:first-child{grid-column:1/-1}}
"""
PANEL = """
<section id="paramPanel">
<h2>Parameters and expressions</h2>
<div id="paramSummary"></div>
<small>Indirect means the formula stayed the same and its result changed. Select an input to trace its definition. Values are in deck units.</small>
<nav><select id="paramStatus" aria-label="Parameter status"><option value="">All parameters</option></select>
<input type="search" id="paramSearch" placeholder="Name, formula or use" aria-label="Search parameters">
<button id="paramReset">Reset</button></nav>
<div id="paramRows"></div>
</section>
"""
SCRIPT = r"""
(()=>{
 const r=d.parameters,filter=el('paramStatus'),search=el('paramSearch'),body=el('paramRows');
 el('paramSummary').textContent=Object.entries(r.counts).map(([k,v])=>v+' '+k).join(' · ')||'No parameter definitions';
 for(const s of Object.keys(r.counts))put(filter,'option',s).value=s;
 const rows=[...r.records].sort((a,b)=>(a.status==='unchanged')-(b.status==='unchanged'));
 function draw(exact){
   const term=search.value.trim().toLowerCase();
   const list=rows.filter(x=>exact?x.key===exact:(!filter.value||filter.value===x.status)&&
     (!term||JSON.stringify(x).toLowerCase().includes(term)));
   body.textContent='';
   if(!list.length)put(body,'small','No matching parameters');
   let start=0;
   function more(){
     for(const row of list.slice(start,start+80)){
       const a=put(body,'article',''),title=put(a,'div','');
       put(title,'span',row.status,row.status);put(title,'h3',row.key);
       put(title,'small',(row.candidate||row.baseline).directive);
       for(const side of ['baseline','candidate']){
         const info=row[side],col=put(a,'div','');
         put(col,'small',side==='baseline'?'Baseline':'Candidate');
         if(!info){put(col,'div','Absent');continue}
         put(col,'div',info.value,'value');put(col,'code',info.raw);
         put(col,'small',info.source);
         if(info.inputs.length){
           const links=put(col,'div','Inputs ');
           for(const key of info.inputs){
             put(links,'button',key).onclick=()=>{filter.value='';search.value=key;draw(key)};
           }
         }
         if(info.uses){
           const uses=put(col,'details','');
           put(uses,'summary','Uses '+info.uses+' · showing '+info.examples.length);
           for(const note of info.examples)put(uses,'small',note);
         }
       }
     }
     start+=80;
     if(start<list.length){const b=put(body,'button','Show more');b.onclick=()=>{b.remove();more()}}
   }
   more();body.scrollTop=0;
 }
 filter.onchange=search.oninput=()=>draw();
 el('paramReset').onclick=()=>{filter.value=search.value='';draw()};
 draw();
})();
"""
