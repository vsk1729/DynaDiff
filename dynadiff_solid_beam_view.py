"""Solid and beam checks with links to the existing 3D preview."""
STYLE = """
#volumePanel{margin:16px 4px;padding:18px;overflow-wrap:anywhere}
#volumePanel h2{font-size:19px;margin:0 0 6px}
#volumePanel nav{margin:10px -4px}
#volumePanel nav>*{max-width:97%}
#volumeStats{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}
#volumeStats div{flex:1;min-width:190px;background:#eff4fa;padding:10px;border-radius:6px}
#volumeStats strong{font-size:16px}
#volumeRows{max-height:510px;overflow:auto}
#volumeRows article{display:grid;grid-template-columns:26% 1fr;gap:16px;border-top:1px solid #dce5ee;padding:11px 3px;font-size:14px}
#volumeRows article>div{min-width:0}
#volumeRows button{padding:4px 7px;margin:5px 0;color:#135da4;font-weight:bold}
#volumeRows span{font-weight:bold;display:inline-block;padding:3px 7px;border-radius:5px;background:#eef3fa;font-size:12px}
#volumeRows .bad{color:#972335;background:#ffeaec}
#volumeRows .good{color:#125d54;background:#dbf6ee}
#volumeRows .line{display:grid;grid-template-columns:42% 29% 29%;padding:3px 5px}
#volumeRows .line:first-child{color:#50637d;font-size:12px}
#volumeRows .review{background:#fff1ce;color:#724416;padding:5px}
@media(max-width:650px){#volumeRows article{grid-template-columns:1fr;gap:6px}}
"""
PANEL = """
<section id="volumePanel">
<h2>Solid and beam quality</h2>
<small>Initial geometry · Deck lengths and cubic volumes · N3 angle in degrees where supplied</small>
<div id="volumeStats"></div>
<small>Review nonpositive volume or sampled Jacobian, zero length and collinear orientation. Check intentional zero-length connectors against the formulation.</small>
<nav><select id="volumeFamily" aria-label="Element family"><option value="">Solids and beams</option>
<option value="solid">Solids</option><option value="beam">Beams</option></select>
<select id="volumeStatus" aria-label="Element quality status"><option value="">All review rows</option></select>
<input id="volumeSearch" type="search" placeholder="EID, PID, check or shape" aria-label="Search solid and beam checks">
<button id="volumeReset">Reset</button></nav>
<small id="volumeCount" aria-live="polite"></small>
<div id="volumeRows"></div><small id="volumeFocus" aria-live="polite"></small>
</section>
"""
SCRIPT = r"""
(()=>{
 const group=el('volumeFamily'),status=el('volumeStatus'),query=el('volumeSearch'),body=el('volumeRows');
 const labels={solid_aspect:'Edge ratio',solid_min_edge:'Shortest edge',min_volume:'Signed volume',
   min_jacobian:'Min scaled Jacobian',min_beam_length:'Beam length',min_orientation:'N3 angle °'};
 const fmt=v=>v==null?'—':Number(v.toPrecision(7)),rows=[];
 let omitted=0;
 for(const kind of ['solid','beam']){
   const f=d.quality[kind+'s'],a=f.baseline,b=f.candidate,box=put(el('volumeStats'),'div','');
   put(box,'strong',kind==='solid'?'Solids':'Beams');
   put(box,'div',a.total+' → '+b.total+' total · '+a.failed+' → '+b.failed+' failing');
   put(box,'small',(f.counts['new failure']||0)+' new failures · '+(f.counts.resolved||0)+' resolved · '+a.unassessed+' → '+b.unassessed+' unassessed');
   put(box,'small',Object.entries(f.limits).filter(([k,v])=>v!=null&&v>0).map(([k,v])=>labels[k]+(k==='solid_aspect'?' ≤ ':' ≥ ')+v).join(' · '));
   for(const row of f.records)rows.push({kind,...row});
   omitted+=f.omitted;
 }
 for(const value of new Set(rows.map(r=>r.status)))put(status,'option',value).value=value;
 function draw(){
   const term=query.value.trim().toLowerCase();
   const list=rows.filter(r=>{
     if(group.value&&group.value!==r.kind||status.value&&status.value!==r.status)return false;
     const sides=[r.baseline,r.candidate].filter(Boolean);
     const checks=[...r.worse,...r.better,...sides.flatMap(s=>s.failed)];
     return !term||[r.eid,...sides.flatMap(s=>[s.shape,s.pid,s.error,s.source,s.weld?'weld':'']),...checks,...checks.map(k=>labels[k])].join(' ').toLowerCase().includes(term);
   });
   el('volumeCount').textContent=list.length+' matching review rows'+(omitted?' · '+omitted+' omitted before filtering. Use --quality-limit 0 for all.':'');
   body.textContent='';el('volumeFocus').textContent='';
   let start=0;
   function more(){
     for(const r of list.slice(start,start+60)){
       const card=put(body,'article',''),left=put(card,'div',''),right=put(card,'div','');
       const a=r.baseline,b=r.candidate,s=b||a;
       put(left,'span',r.status,r.status==='resolved'?'good':s.failed.length&&b?'bad':'');
       const button=put(left,el('model')?'button':'div',r.kind.toUpperCase()+' '+r.eid);
       button.onclick=()=>{
         const event=new CustomEvent('elementQualityLocate',{detail:{kind:r.kind,id:r.eid,revision:b?'new':'old'},cancelable:true});
         el('volumeFocus').textContent=document.dispatchEvent(event)?'Element outside the available preview.':'';
       };
       put(left,'small',(s.shape||'unknown')+' · PID '+s.pid+(s.weld?' · weld candidate':''));
       put(left,'small',(a?.source||'—')+' → '+(b?.source||'—'));
       for(const [label,side] of [['Baseline',a],['Candidate',b]])if(side?.error)put(right,'div',label+' · '+side.error,'review');
       function line(name,x,y,cls=''){
         const div=put(right,'div','','line '+cls);
         for(const v of [name,x,y])put(div,'div',v);
       }
       line('Check','Baseline','Candidate');
       for(const k of Object.keys(d.quality[r.kind+'s'].limits))
         line(labels[k],fmt(a?.values?.[k]),fmt(b?.values?.[k]),b?.failed.includes(k)?'bad':r.cleared_checks.includes(k)?'good':'');
     }
     start+=60;
     if(start<list.length){const b=put(body,'button','Show more');b.onclick=()=>{b.remove();more()}}
   }
   more();body.scrollTop=0;
 }
 group.onchange=status.onchange=query.oninput=draw;
 el('volumeReset').onclick=()=>{group.value=status.value=query.value='';draw()};draw();
})();
"""
