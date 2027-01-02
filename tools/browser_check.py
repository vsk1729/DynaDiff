"""Optional browser smoke test. Uses only synthetic DynaDiff data."""
import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dynadiff import compare
from dynadiff_report import render


CHECKS = """
function check(condition, message) {if(!condition) throw Error(message)}
const get=id=>document.getElementById(id);
function set(id,value){
  get(id).value=value;
  get(id).dispatchEvent(new Event('input'));
}
check(get('count').textContent.includes('2 of 2'), 'initial count');
get('coverage').open=true;
check(get('audit').textContent.includes('weld-links.k'),'include tree');
get('coverage').open=false;
set('area','Connections');
check(get('rows').children.length===3,'engineering area');
set('kind','SPOTWELD_SOLID');
check(get('rows').textContent.includes('#220')&&!get('rows').textContent.includes('#210'),'filter');
set('query','missing');
check(get('rows').children.length===0,'empty search');
get('clear').click();
check(get('rows').children.length===3,'reset');
set('query','210');
check(get('rows').children.length===2,'search');
get('clear').click();
check(document.documentElement.scrollWidth<=window.innerWidth,'overflow');
document.title='DynaDiff checks passed';
"""


MESH_CHECKS = """
const get=id=>document.getElementById(id), mesh=get('mesh');
const next=()=>new Promise(resolve=>requestAnimationFrame(resolve));
function check(ok,msg){if(!ok)throw Error(msg)}
async function testMesh(){
  await next();
  check(document.documentElement.scrollWidth<=window.innerWidth,'mesh overflow');
  const renderer=get('renderer').textContent;
  get('toggleTree').click();await next();
  check(document.documentElement.scrollWidth<=window.innerWidth,'tree overflow');
  const roots=get('branches').children;
  check(roots.length===2 && roots[0].textContent.includes('Mounting tab') &&
    !roots[1].textContent.includes('Mounting tab'),'revision branches');
  roots[0].querySelector('button').click();await next();
  check(get('pid').options[0].textContent.includes('3 PIDs'),'isolate file');
  const tabButton=Array.from(roots[0].querySelectorAll('button')).find(b=>b.textContent.includes('Mounting tab'));
  tabButton.click();await next();
  check(get('pid').value==='20','isolate tree leaf');
  get('showAll').click();get('toggleTree').click();await next();
  check(!get('pid').value && get('components').hidden,'tree reset');
  const start=mesh.toDataURL();
  async function colour(value){
    get('contour').value=value;get('contour').onchange();await next();
    check(document.documentElement.scrollWidth<=window.innerWidth,'legend overflow');
  }
  await colour('old');
  const before=mesh.toDataURL();
  check(before!==start && get('tLow').textContent==='1.2' && get('tHigh').textContent==='1.8','shared range');
  await colour('now');
  check(mesh.toDataURL()!==before && get('tLow').textContent==='1.2','candidate contour');
  await colour('delta');
  check(get('tLow').textContent==='-0.6' && get('tMid').textContent==='0' &&
    get('tHigh').textContent==='+0.6','signed contour scale');
  const pixels=mesh.getContext('2d').getImageData(0,0,mesh.width,mesh.height).data;
  function hasRGB(r,g,b){
    for(let i=0;i<pixels.length;i+=4)if(pixels[i]===r&&pixels[i+1]===g&&pixels[i+2]===b)return true;
    return false;
  }
  check(hasRGB(229,77,54)&&hasRGB(241,243,236)&&hasRGB(104,118,136),'increase, unchanged and N/A');
  await colour('changes');
  check(get('tLegend').hidden && mesh.toDataURL()===start,'restore change colours');
  get('topview').click();await next();
  check(mesh.toDataURL()!==start,'rotation');
  const search=get('partSearch'), picker=get('pid');
  function find(value){search.value=value;search.dispatchEvent(new Event('input'))}
  function key(key){search.dispatchEvent(new KeyboardEvent('keydown',{key}))}
  find('missing');
  check(picker.disabled && picker.length===1,'no matching parts');
  find('21');
  check(picker.options[1].value==='21','PID search');
  key('Enter');
  check(picker.value==='21','isolate plate');
  key('Escape');
  check(picker.length===5 && !picker.value && !search.value,'restore all parts');
  find('MoUntING');
  key('Enter');await next();
  check(picker.value==='20','isolate by title');
  const tab=mesh.toDataURL();
  function pickCenter(){
    const rect=mesh.getBoundingClientRect();
    for(const type of ['pointerdown','pointerup']){
      mesh.dispatchEvent(new PointerEvent(type,{clientX:rect.left+rect.width/2,clientY:rect.top+rect.height/2}));
    }
  }
  function plane(axis,value){
    const field=get('pos'+axis);
    field.value=value;field.dispatchEvent(new Event('change'));
  }
  await colour('delta');
  get('cuts').open=true;
  check(document.documentElement.scrollWidth<=window.innerWidth,'cut panel overflow');
  plane('X',34);await next();
  const slice=mesh.toDataURL();
  check(get('tHigh').textContent==='+0.6','range after isolation and clipping');
  check(slice!==tab && get('cutX').checked,'partial X cut');
  pickCenter();
  check(!get('inspect').textContent.includes('SHELL'),'cut side cannot be picked');
  get('sideX').value='-1';get('sideX').onchange();await next();
  pickCenter();
  check(get('inspect').textContent.includes('SHELL 701') &&
    get('inspect').textContent.includes('Change N/A'),'reverse plane picking and unmatched shell');
  plane('Y',-65);await next();
  check(mesh.toDataURL()!==slice && get('cutY').checked,'second plane');
  plane('Z',10);await next();
  const center=mesh.getContext('2d').getImageData(mesh.width/2,mesh.height/2,1,1).data;
  check(center[3]===0,'fully clipped centre');
  pickCenter();
  check(!get('inspect').textContent.includes('SHELL'),'fully clipped picking');
  check(get('cutTitle').textContent.includes('3 active'),'three active planes');
  get('resetCuts').click();get('cuts').open=false;await next();
  await colour('changes');
  check(mesh.toDataURL()===tab && !get('cutZ').checked,'reset cuts');
  pickCenter();
  check(get('inspect').textContent.includes('SHELL 701'),'pick removed tab');
  get('version').value='Candidate';get('version').onchange();await next();
  const empty=mesh.toDataURL();
  check(empty!==tab,'removed part');
  get('version').value='Baseline';get('version').onchange();await next();
  check(mesh.toDataURL()===tab,'restore baseline');
  get('bigger').click();await next();
  check(mesh.toDataURL()!==tab,'zoom');
  get('show-removed').click();await next();
  check(mesh.toDataURL()===empty,'layer toggle');
  check(renderer===get('renderer').textContent,'unexpected renderer change');
  document.title='DynaDiff checks passed';
}
testMesh().catch(err=>{document.title=String(err);throw err});
"""


IMPACT_CHECKS = """
const get=id=>document.getElementById(id), select=get('impactRoot');
function check(ok,msg){if(!ok)throw Error(msg)}
async function trace(index){
  select.selectedIndex=index;select.dispatchEvent(new Event('change'));
  await new Promise(resolve=>requestAnimationFrame(resolve));
  return get('impactResult').textContent;
}
(async()=>{
  check(!get('impact').hidden && select.options.length===5,'trace selector');
  check((await trace(0)).includes('85 elements'),'unique total');
  const curve=await trace(1);
  check(curve.includes('71 elements') && curve.includes('LCSS') && curve.includes('SURFA'),'curve chain');
  const image=get('mesh').toDataURL();
  check((await trace(3)).includes('14 elements'),'section count');
  check(get('mesh').toDataURL()!==image && get('contour').value==='impact','highlight');
  check((await trace(4)).includes('BOUNDARY_SPC_SET'),'node set reference');
  check(get('impactKey').textContent.includes('No linked mesh'),'no invented PID');
  check(document.documentElement.scrollWidth<=window.innerWidth,'impact overflow');
  document.title='DynaDiff checks passed';
})().catch(e=>{document.title=String(e);throw e});
"""


MASS_CHECKS = """
const get=id=>document.getElementById(id);
function check(ok,msg){if(!ok)throw Error(msg)}
check(!get('massReview').hidden,'mass section');
if(d.mass.partial){
  check(!get('massWarning').hidden && get('massWarning').textContent.includes('ELEMENT_SEATBELT'),'exclusions');
}else{
  check(get('massWarning').hidden,'unexpected warning');
  check(get('massStats').textContent.includes('+0.036125'),'mass delta');
  const part=get('massPart');
  part.value='11';part.dispatchEvent(new Event('change'));
  check(get('massData').textContent.includes('Ixy') && get('massData').textContent.includes('198'),'part CG and inertia');
  get('massBreakdown').open=true;
  get('massMaterials').open=true;
  check(get('massMaterials').textContent.includes('MID 31'),'materials');
}
check(document.documentElement.scrollWidth<=window.innerWidth,'mass overflow');
document.title='DynaDiff checks passed';
"""


MATERIAL_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok){if(!ok)throw Error("Material check failed")}
 function choose(id,index){
   get(id).selectedIndex=index;
   get(id).dispatchEvent(new Event("change"));
 }
 check(get("matPeak").textContent.includes("+30 at X = 0.1"));
 check(get("matChart").width>200 && document.documentElement.scrollWidth<=innerWidth);
 choose("matMode",1);
 get("matProbe").value=0;
 get("matProbe").dispatchEvent(new Event("input"));
 check(get("matRead").textContent.includes("ΔY = 0"));
 choose("matRole",1);
 check(get("matPeak").textContent.includes("+0.05"));
 choose("matPick",1);
 check(get("matPeak").textContent.includes("+25") && get("matLegend").textContent.includes("Inline"));
 document.title="DynaDiff checks passed";
})();
"""


WELD_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok){if(!ok)throw Error("Weld review check failed")}
 const rows=get("weldRows"), filter=get("weldFilter"), query=get("weldQuery");
 check(rows.children.length===5 && get("weldPairs").children.length===2);
 check(document.documentElement.scrollWidth<=innerWidth);
 filter.value="new";filter.dispatchEvent(new Event("change"));
 check(rows.children.length===3);
 query.value="duplicate";query.dispatchEvent(new Event("input"));
 check(rows.children.length===2 && rows.textContent.includes("303"));
 query.value="";query.dispatchEvent(new Event("input"));
 filter.value="removed";filter.dispatchEvent(new Event("change"));
 check(rows.children.length===1 && rows.textContent.includes("302"));
 document.title="DynaDiff checks passed";
})();
"""


CONTACT_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok){if(!ok)throw Error("Contact review check failed")}
 const body=get("contactBody"), filter=get("contactFilter"), query=get("contactQuery");
 check(get("contactPick").options.length===3 && body.textContent.includes("Lost PID (2) · 11, 12"));
 check(document.documentElement.scrollWidth<=innerWidth);
 filter.value="penalty";filter.dispatchEvent(new Event("change"));
 check(get("contactPick").options.length===1 && body.textContent.includes("SOFSCL"));
 query.value="no match";query.dispatchEvent(new Event("input"));
 check(body.textContent.includes("No matching"));
 filter.value="loss";query.value="12";query.dispatchEvent(new Event("input"));
 check(body.textContent.includes("2 lost") && body.textContent.includes("1 gained"));
 document.title="DynaDiff checks passed";
})();
"""


QUALITY_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Quality check failed "+msg)}
 const rows=get("qualityRows"),filter=get("qualityFilter"),metric=get("qualityMetric");
 check(rows.children.length===4&&rows.textContent.includes("101"),"rows");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 filter.value="new failure";filter.dispatchEvent(new Event("change"));
 check(rows.children.length===2,"failures");
 metric.value="warpage";metric.dispatchEvent(new Event("change"));
 check(rows.children.length===1,"warpage");
 rows.querySelector("button").click();
 check(get("inspect").textContent.includes("SHELL 101"),"locate");
 metric.value="";filter.value="resolved";filter.dispatchEvent(new Event("change"));
 check(rows.textContent.includes("104"),"repair");
 document.title="DynaDiff checks passed";
})();
"""


TIMESTEP_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Timestep check failed "+msg)}
 const rows=get("stepRows"),order=get("stepOrder"),query=get("stepQuery");
 check(rows.children.length===3&&get("stepStats").textContent.includes("-40%"),"minimum");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 order.value="newly_below";order.dispatchEvent(new Event("change"));
 check(rows.children.length===1&&rows.textContent.includes("102"),"newly below");
 rows.querySelector("button").click();
 check(get("inspect").textContent.includes("SHELL 102"),"locate");
 order.value="baseline";order.dispatchEvent(new Event("change"));
 check(rows.children[0].textContent.includes("101"),"baseline");
 query.value="103";query.dispatchEvent(new Event("input"));
 check(rows.children.length===1&&rows.textContent.includes("103"),"filter");
 document.title="DynaDiff checks passed";
})();
"""


INTEGRITY_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Integrity check failed "+msg)}
 const rows=get("integrityRows"),status=get("integrityStatus"),type=get("integrityType");
 check(rows.children.length===6&&get("integrityCaption").textContent.includes("Splits 1"),"totals");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 get("integrityTopology").open=true;
 check(get("integrityParts").children.length===3,"components");
 type.value="duplicate connectivity";type.dispatchEvent(new Event("change"));
 check(rows.children.length===1,"duplicate");
 rows.querySelector("button").click();
 check(get("inspect").textContent.includes("SHELL 105"),"locate");
 type.value="";status.value="resolved";status.dispatchEvent(new Event("change"));
 check(rows.children.length===1&&rows.textContent.includes("99"),"resolved");
 document.title="DynaDiff checks passed";
})();
"""


MATCH_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Matching check failed "+msg)}
 const rows=get("matchRows"),status=get("matchStatus"),kind=get("matchKind");
 check(rows.children.length===14,"totals");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 status.value="ambiguous";status.dispatchEvent(new Event("change"));
 check(rows.children.length===4,"ambiguous");
 status.value="edited";status.dispatchEvent(new Event("change"));
 check(rows.children.length===2&&rows.textContent.includes("MID"),"edits");
 kind.value="ELEMENT_SHELL";kind.dispatchEvent(new Event("change"));
 check(rows.children.length===1&&rows.textContent.includes("NODE ORDER"),"shell");
 const buttons=rows.querySelectorAll("button");
 buttons[0].click();
 check(get("version").value==="Baseline"&&get("inspect").textContent.includes("SHELL 102"),"baseline");
 buttons[1].click();
 check(get("version").value==="Candidate"&&get("inspect").textContent.includes("SHELL 902"),"candidate");
 document.title="DynaDiff checks passed";
})();
"""


RISK_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Risk check failed "+msg)}
 const list=get("riskList"),area=get("riskArea"),priority=get("riskPriority");
 check(get("riskBadge").textContent.includes("95 / 100")&&list.children.length===9,"score");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(list.querySelector("a").getAttribute("href")==="#weldPanel","weld link");
 priority.value="urgent";priority.dispatchEvent(new Event("change"));
 check(list.children.length===2,"urgent");
 area.value="Contacts";area.dispatchEvent(new Event("change"));
 check(list.children.length===1&&list.textContent.includes("PID [20]"),"indirect contact");
 get("riskReset").click();
 check(list.children.length===9&&list.textContent.includes("302"),"reset");
 document.title="DynaDiff checks passed";
})();
"""


LOAD_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Load check failed "+msg)}
 const rows=get("loadRows"),group=get("loadGroup"),status=get("loadStatus"),query=get("loadFind");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(rows.children.length===6&&rows.textContent.includes("Peak Δ -4"),"motion");
 status.value="indirect";status.dispatchEvent(new Event("change"));
 check(rows.children.length===3,"indirect");
 group.value="Loads";group.dispatchEvent(new Event("change"));
 check(rows.children.length===1&&rows.textContent.includes("lost 1 · 2")&&rows.textContent.includes("Peak Δ 8"),"set and curve");
 query.value="absent";query.dispatchEvent(new Event("input"));
 check(!rows.querySelector("article"),"empty");
 get("loadReset").click();
 check(rows.children.length===6,"reset");
 document.title="DynaDiff checks passed";
})();
"""

INCLUDE_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Include check failed "+msg)}
 const detail=get("incDetail"),status=get("incStatus"),find=get("incFind");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(detail.textContent.includes("steel.k")&&detail.textContent.includes("Referenced by parts.k"),"material");
 status.value="indirect";status.dispatchEvent(new Event("change"));
 check(get("incNew").children.length===2,"status");
 get("incReset").click();
 find.value="sections.k";find.dispatchEvent(new Event("input"));
 check(detail.textContent.includes("SECTION_SHELL 20"),"relocation");
 [...detail.querySelectorAll("button")].find(b=>b.textContent==="properties.k").click();
 check(get("incNew").querySelector("[aria-pressed=true]").textContent.includes("properties.k"),"jump");
 get("incReset").click();
 document.title="DynaDiff checks passed";
})();
"""

PARAMETER_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Parameter check failed "+msg)}
 const rows=get("paramRows"),status=get("paramStatus"),search=get("paramSearch");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(rows.children.length===7,"parameters");
 status.value="indirect";status.dispatchEvent(new Event("change"));
 check(rows.children.length===3&&rows.textContent.includes("1.32"),"indirect");
 [...rows.querySelectorAll("button")].find(b=>b.textContent==="GAUGE").click();
 check(rows.children.length===1&&rows.textContent.includes("defines THICK"),"input");
 get("paramReset").click();
 search.value="MAT_024";search.dispatchEvent(new Event("input"));
 check(rows.children.length===1&&rows.textContent.includes("265"),"search");
 get("paramReset").click();
 document.title="DynaDiff checks passed";
})();
"""

RESTRAINT_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Restraint check failed "+msg)}
 const rows=get("restRows"),status=get("restStatus"),group=get("restGroup"),query=get("restFind");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(rows.children.length===5&&rows.textContent.includes("maximum 5 at node 2"),"landmarks");
 status.value="indirect";status.dispatchEvent(new Event("change"));
 check(rows.children.length===4,"indirect");
 group.value="Seatbelts";group.dispatchEvent(new Event("change"));
 check(rows.children.length===1&&rows.textContent.includes("103.0776"),"chord");
 get("restReset").click();query.value="airbag";query.dispatchEvent(new Event("input"));
 check(rows.children.length===1&&rows.textContent.includes("peak Δ 20"),"airbag");
 get("restReset").click();
 document.title="DynaDiff checks passed";
})();
"""

CONNECTIVITY_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Connectivity check failed "+msg)}
 const rows=get("tieRows"),mode=get("tieMode"),status=get("tieStatus"),query=get("tieFind");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(rows.children.length===3&&rows.textContent.includes("lost all candidates"),"endpoint");
 status.value="outside gap limit";status.dispatchEvent(new Event("change"));
 check(rows.children.length===1&&rows.textContent.includes("201"),"threshold");
 mode.value="ties";mode.dispatchEvent(new Event("change"));
 check(rows.children.length===3&&rows.textContent.includes("Gap 1.2"),"gap");
 query.value="202";query.dispatchEvent(new Event("input"));
 check(rows.children.length===1&&rows.textContent.includes("Node 12"),"search");
 get("tieReset").click();
 check(mode.value==="welds"&&rows.children.length===3,"reset");
 document.title="DynaDiff checks passed";
})();
"""

SOLID_BEAM_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error("Solid and beam check failed "+msg)}
 const rows=get("volumeRows"),group=get("volumeFamily"),status=get("volumeStatus"),query=get("volumeSearch");
 check(document.documentElement.scrollWidth<=innerWidth,"width");
 check(rows.children.length===5&&rows.textContent.includes("5.5"),"volume");
 group.value="beam";group.dispatchEvent(new Event("change"));
 status.value="new failure";status.dispatchEvent(new Event("change"));
 check(rows.children.length===2,"status");
 query.value="202";query.dispatchEvent(new Event("input"));
 check(rows.children.length===1&&rows.textContent.includes("0.25"),"length");
 rows.querySelector("button").click();
 check(get("inspect").textContent.includes("BEAM 202"),"beam focus");
 get("volumeReset").click();
 rows.querySelector("button").click();
 check(get("inspect").textContent.includes("SOLID 101"),"solid focus");
 window.scrollTo(0,0);document.title="DynaDiff checks passed";
})();
"""

FAILURE_CHECKS = """
(()=>{
 const get=id=>document.getElementById(id);
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(get('failPick').length===3 && get('failSource').textContent.includes('PID 10'),'usage');
 check(get('failPeak').textContent.includes('-0.09') && get('failRead').textContent.includes('0.25'),'peak');
 get('failMode').selectedIndex=1;get('failMode').onchange();
 check(get('failChart').width>0,'chart');
 get('failFilter').value='linked';get('failFilter').onchange();
 check(get('failPick').length===1,'linked');
 get('failSearch').value='erosion';get('failSearch').oninput();
 check(get('failDetail').hidden,'empty filter');
 get('failFilter').value='all';get('failFilter').onchange();
 check(get('failRows').textContent.includes('EFFEPS') && get('failPlot').hidden,'fields');
 check(document.documentElement.scrollWidth<=innerWidth,'overflow');
 document.title='DynaDiff checks passed';
})();
"""


ALIGNMENT_CHECKS = """
(()=>{
 const body=el('alignRows'), status=el('alignStatus'), query=el('alignQuery');
 if(body.children.length!==2 || !body.textContent.includes('MID 30 → 31'))throw Error('alignment edits');
 status.value='remesh candidate';status.onchange();
 if(body.children.length!==1 || !body.textContent.includes('1 → 4'))throw Error('remesh');
 body.querySelector('summary').click();
 if(!body.querySelector('details').open)throw Error('matrix');
 query.value='110';query.oninput();
 if(body.children.length)throw Error('filter');
 status.value='';status.onchange();
 if(body.children.length!==1 || document.documentElement.scrollWidth>innerWidth)throw Error('layout');
 document.title='DynaDiff checks passed';
})();
"""


DEVIATION_CHECKS = """
(()=>{
 const canvas=el('devCanvas'), side=el('devSide'), cap=el('devMax');
 function verify(ok,msg){if(!ok)throw Error(msg)}
 requestAnimationFrame(()=>{
   verify(el('devSummary').textContent.includes('80 shells'),'candidate count');
   const ctx=canvas.getContext('2d'), pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
   let hot=0,cool=0;
   for(let i=0;i<pixels.length;i+=4){
     if(pixels[i]>185&&pixels[i+1]<95)hot++;
     if(pixels[i+2]>155&&pixels[i]<60)cool++;
   }
   verify(hot>10&&cool>10,'colour ramp');
   el('devRows').querySelectorAll('button')[1].click();
   verify(el('devInfo').textContent.includes('nearest EID'),'inspection');
   cap.value='0.3';cap.oninput();
   verify(el('devHigh').textContent==='0.3','rescale');
   side.value='0';side.onchange();
   el('devTop').click();el('devWire').click();el('devIn').click();
   requestAnimationFrame(()=>{
     verify(el('devSummary').textContent.includes('40 shells'),'baseline count');
     verify(el('devWire').getAttribute('aria-pressed')==='false','wire');
     verify(document.documentElement.scrollWidth<=innerWidth,'overflow');
     document.title='DynaDiff checks passed';
   });
 });
})();
"""


PENETRATION_CHECKS = """
(()=>{
 const body=el('penRows'),status=el('penStatus'),query=el('penQuery'),kind=el('penKind');
 function verify(ok,msg){if(!ok)throw Error(msg)}
 verify(body.children.length===5,'pair count');
 status.value='new';status.onchange();
 verify(body.children.length===2,'new conflicts');
 kind.value='intersection/touch';kind.onchange();
 verify(body.children.length===1&&body.textContent.includes('EID 203'),'intersection');
 query.value='100';query.oninput();
 verify(!body.children.length,'filter');
 query.value='';query.oninput();
 body.querySelector('td:last-child button:last-child').click();
 verify(el('version').value==='Candidate'&&el('inspect').textContent.includes('SHELL 203'),'candidate locate');
 body.querySelector('td:nth-child(2) button').click();
 verify(el('version').value==='Baseline'&&el('inspect').textContent.includes('SHELL 103'),'baseline locate');
 verify(document.documentElement.scrollWidth<=innerWidth,'overflow');
 document.title='DynaDiff checks passed';
})();
"""


CONTACT_PENETRATION_CHECKS = """
(()=>{
 const body=el('cpRows'),status=el('cpStatus'),query=el('cpQuery');
 function verify(ok,msg){if(!ok)throw Error(msg)}
 verify(body.children.length===5&&body.textContent.includes('1.6'),'contact findings');
 status.value='left scope';status.onchange();
 verify(body.children.length===2&&body.textContent.includes('CEID 90'),'excluded pairs');
 query.value='51';query.oninput();
 verify(body.children.length===2,'CID search');
 query.value='203';query.oninput();
 verify(body.children.length===1,'EID search');
 body.querySelector('td:nth-child(2) button').click();
 verify(el('version').value==='Baseline'&&el('inspect').textContent.includes('SHELL 103'),'locate');
 verify(document.documentElement.scrollWidth<=innerWidth,'overflow');
 document.title='DynaDiff checks passed';
})();
"""


DIAGNOSTIC_CHECKS = """
(()=>{
 const body=el('diagRows'),status=el('diagStatus'),search=el('diagQuery'),cat=el('diagCategory');
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(body.children.length===10&&el('diagRuns').textContent.includes('ERROR termination'),'run status');
 status.value='new';status.onchange();check(body.children.length===3,'new records');
 search.value='93001';search.oninput();check(body.children.length===1,'code search');
 body.querySelector('summary').click();
 check(body.querySelector('details').open,'excerpt');
 status.value='';search.value='';cat.value='timestep';cat.onchange();
 check(body.children.length===4&&body.textContent.includes('cycle DT'),'time step metrics');
 check(document.documentElement.scrollWidth<=innerWidth,'layout');
 document.title='DynaDiff checks passed';
})();
"""


def diagnostic_fixture():
    from dynadiff_diagnostics import compare_diagnostics
    from dynadiff_diagnostic_view import standalone
    folder = Path(__file__).resolve().parents[1]/"examples"/"diagnostics"
    page = standalone(compare_diagnostics(folder/"base",folder/"revised"))
    return page.replace("</html>", "<script>"+DIAGNOSTIC_CHECKS+"</script></html>")


LOCALIZATION_CHECKS = """
(async()=>{
 const nav=el('invList'),mesh=el('mesh'),field=el('contour'),version=el('version');
 const next=()=>new Promise(resolve=>requestAnimationFrame(resolve));
 function check(ok,msg){if(!ok)throw Error(msg)}
 function pixels(r,g,b){
   const ctx=mesh.getContext('2d'),data=ctx.getImageData(0,0,mesh.width,mesh.height).data;
   let count=0;
   for(let i=0;i<data.length;i+=4)if(Math.abs(data[i]-r)<3&&Math.abs(data[i+1]-g)<3&&Math.abs(data[i+2]-b)<3)count++;
   return count;
 }
 await next();
 check(field.value==='negative'&&version.value==='Candidate','solver default');
 const rect=mesh.getBoundingClientRect(),ratio=mesh.width/rect.width;
 const data=mesh.getContext('2d').getImageData(0,0,mesh.width,mesh.height).data;
 const red=(x,y)=>{
   const i=4*(Math.round(y)*mesh.width+Math.round(x));
   return data[i]===255&&data[i+1]===57&&data[i+2]===72;
 };
 let marker;
 for(let y=10;!marker&&y<mesh.height-10;y++)for(let x=10;x<mesh.width-10;x++){
   if(red(x-9*ratio,y)&&red(x+9*ratio,y)&&red(x,y-9*ratio)&&red(x,y+9*ratio)){
     marker={clientX:rect.left+x/ratio,clientY:rect.top+y/ratio};break;
   }
 }
 check(marker,'negative-volume marker');
 for(const type of ['pointerdown','pointerup'])mesh.dispatchEvent(new PointerEvent(type,marker));
 await next();check(mesh.dataset.faces==='6'&&!el('solverReset').hidden,'click marker');
 el('solverReset').click();await next();
 el('cutX').click();el('show-modified').click();
 el('invLocate').click();await next();
 check(!el('cutX').checked&&mesh.dataset.faces==='6'&&pixels(255,57,72)>150,'negative solid');
 check(el('inspect').textContent.includes('101')&&!el('solverReset').hidden,'focused finding');
 nav.children[1].click();check(!el('invLocate'),'no location for termination');
 nav.children[2].click();el('invLocate').click();await next();
 check(field.value==='hourglass'&&mesh.dataset.faces==='39'&&pixels(252,72,42)>150,'hot part');
 el('solverReset').click();await next();
 check(mesh.dataset.faces==='273'&&el('solverReset').hidden,'context restored');
 field.value='hgRatio';field.onchange();await next();
 check(el('solverScale').textContent.includes('9%'),'ratio legend');
 nav.children[3].click();el('invLocate').click();await next();
 check(field.value==='limiter'&&pixels(255,181,44)>150,'timestep solid');
 check(document.documentElement.scrollWidth<=innerWidth,'solver layout');
 version.value='Baseline';version.onchange();await next();
 check(field.value==='changes'&&el('solverKey').hidden,'baseline reset');
 document.title='DynaDiff checks passed';
})().catch(error=>{document.title='DynaDiff error '+error.message;throw error});
"""


def localization_fixture():
    from examples.localization_demo import generate
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/"rail"
        generate(root)
        a,b = root/"base",root/"revised"
        data = compare(a/"model.k",b/"model.k",investigate=(a,b),hg_limit=5,geometry=True)
    return render(data,a/"model.k",b/"model.k",0).replace("</html>", "<script>"+LOCALIZATION_CHECKS+"</script></html>")


INVESTIGATION_CHECKS = """
(()=>{
 const list=el('invList'),category=el('invCategory'),query=el('invQuery'),details=el('invDetail');
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(list.children.length===6&&details.textContent.includes('NODE 7'),'investigation');
 check(details.textContent.includes('MAT_024 30')&&details.textContent.includes('1 → -1'),'references');
 category.value='Hourglass';category.onchange();
 check(list.children.length===2&&details.textContent.includes('SECTION_SHELL 2'),'energy');
 const edits=el('invEdits');edits.checked=true;edits.onchange();
 check(list.children.length===2,'material and section edits');
 category.value='Termination';category.onchange();check(!list.children.length,'linked edits');
 category.value='Timestep';category.onchange();query.value='MAT_024 30';query.oninput();
 check(list.children.length===1&&details.textContent.includes('d3hsp:4'),'timestep');
 query.value='unmatched';query.oninput();check(!list.children.length,'search');
 check(document.documentElement.scrollWidth<=innerWidth,'layout');
 document.title='DynaDiff checks passed';
})();
"""


def investigation_fixture():
    root = Path(__file__).resolve().parents[1]/"examples"/"investigation"
    a,b = root/"base",root/"revised"
    data = compare(a/"model.k",b/"model.k",investigate=(a,b),hg_limit=5)
    return render(data,a/"model.k",b/"model.k",0).replace("</html>", "<script>"+INVESTIGATION_CHECKS+"</script></html>")


GATE_CHECKS = """
(()=>{
 const grid=el('gateGrid'),status=el('gateStatus'),search=el('gateSearch');
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(grid.children.length===3&&el('gateSummary').textContent.includes('BLOCKED'),'acceptance');
 check(el('gateEvidence').textContent.includes('Abnormal termination'),'termination');
 status.value='WARN';status.onchange();
 check(grid.children.length===1&&grid.textContent.includes('revision'),'status filter');
 grid.querySelectorAll('button')[3].click();
 check(el('gateEvidence').textContent.includes('at time 20'),'peak evidence');
 search.value='aborted';search.oninput();check(!grid.children.length,'combined filters');
 status.value='';status.onchange();check(grid.children.length===1,'search');
 check(document.documentElement.scrollWidth<=innerWidth,'gate layout');
 document.title='DynaDiff checks passed';
})();
"""


def gate_fixture():
    from dynadiff_gates import evaluate_runs, load_config
    from dynadiff_report import render_runs
    folder = Path(__file__).resolve().parents[1]/"examples"/"gates"
    data = evaluate_runs([folder/n for n in ("reference","revision","aborted")],load_config(folder/"limits.json"))
    return render_runs({"gates":data}).replace("</html>", "<script>"+GATE_CHECKS+"</script></html>")


VARIANT_CHECKS = """
(()=>{
 const metric=el('vMetric'),display=el('vDisplay'),query=el('vQuery'),cells=el('vCells');
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(el('vRuns').children.length===5&&cells.children.length===2,'ranking');
 check(el('vRuns').textContent.includes('short coverage'),'coverage');
 cells.children[1].querySelectorAll('button')[2].click();
 check(el('vDetail').textContent.includes('regressed'),'select tradeoff');
 metric.value='impulse';metric.onchange();display.value='value';display.onchange();
 check(cells.textContent.includes('1880'),'force integral');
 query.value='nodout';query.oninput();check(!cells.children.length,'filter');
 metric.value='delta_v';metric.onchange();check(cells.textContent.includes('-0.5'),'velocity change');
 check(document.documentElement.scrollWidth<=innerWidth,'variant layout');
 document.title='DynaDiff checks passed';
})();
"""


def variant_fixture():
    from dynadiff_variants import compare_variants
    from dynadiff_report import render_runs
    from examples.variant_demo import generate
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)/"runs"
        generate(folder)
        data = compare_variants(folder/"baseline", [folder/n for n in ("balanced","softer","stiffer","repeat","partial")],
                                goals=["NODOUT 101/X/peak=lower","SECFORC 71/X/peak=lower"],
                                tolerance=2,time_unit="ms",accel_unit="m/s2")
    return render_runs({"variants":data}).replace("</html>", "<script>"+VARIANT_CHECKS+"</script></html>")


PULSE_CHECKS = """
(()=>{
 const view=el('histView'),mode=el('histMode'),summary=el('histSummary');
 function check(ok,msg){if(!ok)throw Error(msg)}
 const rank=el('histRank'),rows=el('histRanking'),detail=el('histDetails');
 check(!el('histScores').hidden&&rows.children.length===4,'similarity channels');
 check(detail.textContent.includes('NRMSE'),'similarity scores');
 rank.value='lag';rank.onchange();
 rows.querySelector('button').click();
 mode.selectedIndex=1;mode.onchange();
 check(!mode.disabled,'corridor delta');
 const search=el('histQuery');search.value='missing';search.oninput();
 check(!rows.children.length,'similarity filter');search.value='';search.oninput();
 check(view.options.length===3&&summary.textContent.includes('m/s'),'pulse units');
 check(summary.textContent.includes('duration'),'pulse duration');
 for(const side of ['baseline','candidate']){
   view.value=side;view.onchange();
   check(el('histLegend').textContent.includes('Raw')&&el('histLegend').textContent.includes('CFC 60'),'overlay');
   mode.selectedIndex=1;mode.onchange();
   check(!mode.disabled&&el('histRead').textContent.includes('Time ='),'probe');
 }
 view.value='';view.onchange();
 check(summary.textContent.includes('Velocity change')&&mode.selectedIndex===0,'restore');
 check(document.documentElement.scrollWidth<=innerWidth,'pulse layout');
 document.title='DynaDiff checks passed';
})();
"""


def pulse_fixture():
    from dynadiff_histories import compare_histories
    from dynadiff_report import render_runs
    from examples.pulse_demo import generate
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)/"runs"
        generate(folder)
        data = compare_histories(folder/"base", folder/"revised", cfc=60, time_unit="ms",
                                 accel_unit="m/s2", align_node=101, pulse_threshold=5, similarity=True)
    return render_runs({"histories":data}).replace("</html>", "<script>"+PULSE_CHECKS+"</script></html>")


HISTORY_CHECKS = """
(()=>{
 const body=el('histRows'),search=el('histQuery'),role=el('histRole'),mode=el('histMode');
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(body.children.length===16&&el('histSummary').textContent.includes('-30'),'pulse summary');
 check(el('histChart').width>0&&el('histRead').textContent.includes('Time = 20'),'peak');
 search.value='side B';search.oninput();check(body.children.length===4,'filter');
 body.querySelector('button').click();
 check(el('histSummary').textContent.includes('-320'),'impulse');
 role.value='Resultant';role.onchange();
 mode.selectedIndex=1;mode.onchange();
 check(!el('histSummary').textContent.includes('Impulse')&&!mode.disabled,'resultant');
 check(document.documentElement.scrollWidth<=innerWidth,'layout');
 document.title='DynaDiff checks passed';
})();
"""


def history_fixture():
    from dynadiff_histories import compare_histories
    from dynadiff_report import render_runs
    folder = Path(__file__).resolve().parents[1]/"examples"/"histories"
    page = render_runs({"histories":compare_histories(folder/"base", folder/"revised")})
    return page.replace("</html>", "<script>"+HISTORY_CHECKS+"</script></html>")


RESULT_CHECKS = """
(()=>{
 const body=el('resParts'),search=el('resQuery'),role=el('resRole'),mode=el('resMode');
 function check(ok,msg){if(!ok)throw Error(msg)}
 check(body.children.length===3&&el('resCards').children.length===4,'energy summary');
 check(el('resChart').width>0&&el('resRead').textContent.includes('Time = 56'),'peak');
 role.value='added mass';role.onchange();
 mode.selectedIndex=1;mode.onchange();
 check(el('resPeak').textContent.includes('0.17'),'mass delta');
 search.value='rail';search.oninput();check(body.children.length===1,'filter');
 body.querySelector('button').click();
 check(el('resPick').value==='10'&&role.value==='internal energy','part histories');
 const metric=el('resMetric');metric.value='added mass';metric.onchange();
 check(body.textContent.includes('0.085'),'part mass');
 check(document.documentElement.scrollWidth<=innerWidth,'layout');
 document.title='DynaDiff checks passed';
})();
"""


def result_fixture():
    from dynadiff_results import compare_results
    from dynadiff_report import render_runs
    folder = Path(__file__).resolve().parents[1]/"examples"/"results"
    page = render_runs({"results":compare_results(folder/"base",folder/"revised")})
    return page.replace("</html>", "<script>"+RESULT_CHECKS+"</script></html>")


def fixture(mesh=False, impact=False, mass=None, materials=False, welds=False, contacts=False,
            quality=False, timestep=False, integrity=False, match=False, risk=False, loads=False, includes=False, parameters=False, restraints=False, connectivity=False, solid_beam=False, failure=False, alignment=False, deviation=False, penetration=False, contact_penetration=False):
    folder = Path(__file__).resolve().parents[1] / "examples"
    a, b = folder/"weld-a.k", folder/"weld-b.k"
    if mesh:
        a, b = folder/"view/base.k", folder/"view/revised.k"
    if impact:
        a, b = folder/"impact/base.k", folder/"impact/revised.k"
    if mass:
        example = "impact" if mass == "mass" else "crash"
        a, b = folder/example/"base.k", folder/example/"revised.k"
    if materials:
        a, b = folder/"materials/base.k", folder/"materials/revised.k"
    if welds:
        a, b = folder/"connectivity/base.k", folder/"connectivity/revised.k"
    if contacts:
        a, b = folder/"contacts/base.k", folder/"contacts/revised.k"
    if quality:
        a, b = folder/"quality/base.k", folder/"quality/revised.k"
    if timestep:
        a, b = folder/"timestep/base.k", folder/"timestep/revised.k"
    if integrity:
        a, b = folder/"integrity/base.k", folder/"integrity/revised.k"
    if match:
        a, b = folder/"matching/base.k", folder/"matching/revised.k"
    if risk:
        a,b = folder/"risk/base.k", folder/"risk/revised.k"
    if loads:
        a,b = folder/"loads/base.k", folder/"loads/revised.k"
    if includes:
        a,b = folder/"includes/base/main.k", folder/"includes/revised/main.k"
    if parameters:
        a,b = folder/"parameters/base.k", folder/"parameters/revised.k"
    if restraints:
        a,b = folder/"restraints/base.k", folder/"restraints/revised.k"
    if connectivity:
        a,b = folder/"ties/base.k", folder/"ties/revised.k"
    if solid_beam:
        a,b = folder/"solid-beam/base.k", folder/"solid-beam/revised.k"
    if failure:
        a,b = folder/"failure/base.k", folder/"failure/revised.k"
    if alignment:
        a,b = folder/"alignment/base.k", folder/"alignment/revised.k"
    if deviation:
        a,b = folder/"deviation/base.k", folder/"deviation/revised.k"
    if penetration:
        a,b = folder/"penetration/base.k", folder/"penetration/revised.k"
    if contact_penetration:
        a,b = folder/"contact-penetration/base.k", folder/"contact-penetration/revised.k"
    result = compare(a, b, contact_penetration=contact_penetration, penetration=penetration, align_parts=0.6 if deviation else 0.001 if alignment else None,
                     deviation=deviation, failure=failure, tie_gap=0.5 if connectivity else None,
                     restraints=restraints, dummy_sets=[40] if restraints else (),
                     parameters=parameters, includes=includes, loads=loads, risk=risk, match=match, integrity=integrity, timestep=timestep, geometry=mesh, impact=impact, materials=materials,
                     quality_limits={"min_edge": 2} if quality else {"min_beam_length":0.5} if solid_beam else None,
                     welds=welds, contacts=contacts,
                     mass_units="tonne-mm" if mass or risk else None)
    report = render(result, a, b, 0)
    checks = MASS_CHECKS if mass else IMPACT_CHECKS if impact else MESH_CHECKS if mesh else CHECKS
    if materials:
        checks = MATERIAL_CHECKS
    if welds:
        checks = WELD_CHECKS
    if contacts:
        checks = CONTACT_CHECKS
    if quality:
        checks = QUALITY_CHECKS
    if timestep:
        checks = TIMESTEP_CHECKS
    if integrity:
        checks = INTEGRITY_CHECKS
    if match:
        checks = MATCH_CHECKS
    if risk:
        checks = RISK_CHECKS
    if loads:
        checks = LOAD_CHECKS
    if includes:
        checks = INCLUDE_CHECKS
    if parameters:
        checks = PARAMETER_CHECKS
    if restraints:
        checks = RESTRAINT_CHECKS
    if connectivity:
        checks = CONNECTIVITY_CHECKS
    if solid_beam:
        checks = SOLID_BEAM_CHECKS
    if failure:
        checks = FAILURE_CHECKS
    if alignment:
        checks = ALIGNMENT_CHECKS
    if deviation:
        checks = DEVIATION_CHECKS
    if penetration:
        checks = PENETRATION_CHECKS
    if contact_penetration:
        checks = CONTACT_PENETRATION_CHECKS
    return report.replace("</html>", "<script>" + checks + "</script></html>")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser()
    parser.add_argument("--require-webgl", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as engine:
        file = Path(temp)/"test.html"
        browser = engine.chromium.launch(args=["--enable-unsafe-swiftshader"])
        for width, mode in [(w, m) for w in (390, 1100) for m in ("table", "auto", "canvas", "impact", "mass", "partial", "materials", "welds", "contacts", "quality", "timestep", "integrity", "match", "risk", "loads", "includes", "parameters", "restraints", "connectivity", "solid_beam", "failure", "alignment", "deviation", "penetration", "contact_penetration", "diagnostics", "results", "histories", "pulse", "variants", "gates", "investigation", "localization")]:
            mesh = mode not in ("investigation", "gates", "variants", "pulse", "histories", "results", "diagnostics", "table", "partial", "materials", "contacts")
            mass = mode if mode in ("mass", "partial") else None
            file.write_text(localization_fixture() if mode == "localization" else investigation_fixture() if mode == "investigation" else gate_fixture() if mode == "gates" else variant_fixture() if mode == "variants" else pulse_fixture() if mode == "pulse" else history_fixture() if mode == "histories" else result_fixture() if mode == "results" else diagnostic_fixture() if mode == "diagnostics" else fixture(mesh, mode == "impact", mass, mode == "materials", mode == "welds", mode == "contacts", mode == "quality", mode == "timestep", mode == "integrity", mode == "match", mode == "risk", mode == "loads", mode == "includes", mode == "parameters", mode == "restraints", mode == "connectivity", mode == "solid_beam", mode == "failure", mode == "alignment", mode == "deviation", mode == "penetration", mode == "contact_penetration"), encoding="utf8")
            page = browser.new_page(viewport={"width": width, "height": 780})
            if mode == "canvas":
                page.add_init_script("""
                  const getContext=HTMLCanvasElement.prototype.getContext;
                  HTMLCanvasElement.prototype.getContext=function(type,...args){
                    return type==='webgl'?null:getContext.call(this,type,...args);
                  };
                """)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(file.as_uri())
            page.wait_for_function("document.title === 'DynaDiff checks passed'", timeout=5000)
            if mesh:
                renderer = page.locator("#renderer").text_content()
                if mode == "canvas" or args.require_webgl:
                    assert renderer == ("Canvas" if mode == "canvas" else "WebGL"), renderer
            if errors or page.title() != "DynaDiff checks passed":
                raise AssertionError((width, errors, page.title()))
            page.close()
        browser.close()
