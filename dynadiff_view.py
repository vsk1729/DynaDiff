"""Offline, bounded geometry preview of the two parsed deck snapshots."""
from collections import Counter
from itertools import chain
from math import dist

KINDS = {"ELEMENT_SHELL": 4, "ELEMENT_BEAM": 2, "ELEMENT_SOLID": 8}


def solver_targets(investigation):
    """Use only references verified by the investigation's candidate trace."""
    elements, parts = {}, {}
    for finding in (investigation or {}).get("findings", []):
        for link in finding["links"]:
            kind, ident = link["kind"], link["id"]
            if kind in KINDS:
                elements.setdefault((kind, ident), []).append(finding["rank"])
                break
            if kind == "PART" or kind.startswith("PART_"):
                parts.setdefault(ident, []).append(finding["rank"])
                break
    return elements, parts


def build_scene(left, right, changes, expand, limit=12000, linked=None, investigation=None):
    """Prioritize verified solver references, edits, impact links, then context."""
    targets, hot_parts = solver_targets(investigation)
    first, extra = [], []
    # Direct elements take precedence even when unchanged and late in the deck.
    direct_keys = sorted(targets, key=lambda key: targets[key][0])
    represented = set()
    totals = Counter()
    moved = {c["id"] for c in changes if c["kind"] == "NODE" and
             c["status"] == "modified" and {"x", "y", "z"}.intersection(c["fields"])}
    counts = Counter()
    context, edited, affected, vectors = [], [], [], []
    parts = []

    for deck in (left, right):
        mapping = {}
        for (kind, pid), (data, source) in deck.items():
            if kind == "PART" or (kind.startswith("PART_") and "secid" in data):
                section = deck.get(("SECTION_SHELL", data.get("secid")), ({},))[0]
                mapping[pid] = (data, section, source)
        parts.append(mapping)

    # Reuse coordinate triples across adjacent elements and both revisions.
    positions = ({}, {})

    def coord(side, nid):
        cache = positions[side]
        if nid in cache:
            return cache[nid]
        deck = (left, right)[side]
        record = deck.get(("NODE", nid))
        if not record:
            return None
        node = expand("NODE", record[0])
        point = [node[k] for k in "xyz"]
        other = positions[1-side].get(nid)
        cache[nid] = other if point == other else point
        return cache[nid]

    def element(side, kind, data, source):
        pid = data["pid"]
        part, section, origin = parts[side].get(pid, ({}, {}, source))
        ids = [data.get(f"n{i}") for i in range(1, KINDS[kind]+1)]
        if kind == "ELEMENT_SHELL" and ids[3] in (None, 0, ids[2]):
            ids.pop()
        t = []
        if kind == "ELEMENT_SHELL":
            for i in range(1, len(ids)+1):
                name = f"t{i}"
                t.append(data.get(name, section.get(name, section.get("t1"))))
        return dict(pid=pid, file=origin.rsplit(":", 1)[0], title=part.get("title", ""), ids=ids, t=t)

    def locate(side, obj):
        obj["p"] = [coord(side, nid) for nid in obj["ids"]]
        return None not in obj["p"]

    keys = chain(left, (k for k in right if k not in left))
    if targets:
        keys = chain(direct_keys, (k for k in keys if k not in targets))
    for kind, eid in keys:
        if kind not in KINDS:
            continue
        a, b = (expand(kind, deck.get((kind, eid), ({},))[0]) for deck in (left, right))
        old = element(0, kind, a, left[kind, eid][1]) if a else None
        new = element(1, kind, b, right[kind, eid][1]) if b else None
        flags = []
        if not a or not b:
            flags.append("added" if b else "removed")
        else:
            if any(x != y for x, y in zip(old["t"], new["t"])):
                flags.append("thickness")
            if (a != b and any(a.get(k) != b.get(k) for k in a.keys() | b.keys()
                               if k not in ("t1", "t2", "t3", "t4"))) or (
                    moved.intersection(new["ids"]) or
                    parts[0].get(old["pid"], ({},))[0] != parts[1].get(new["pid"], ({},))[0]):
                flags.append("modified")
        if not flags:
            flags.append("context")
        pool = context if flags == ["context"] else edited
        if pool is context and linked and ((old and old["pid"] in linked[0])
                                           or (new and new["pid"] in linked[1])):
            pool = affected
        direct = targets.get((kind, eid)) if targets and new else None
        part = hot_parts.get(new["pid"]) if hot_parts and new else None
        if direct or part:
            if direct:
                totals.update(direct)
            if part:
                totals.update(part)
            pool = first if direct or new["pid"] not in represented else extra
        if len(pool) >= limit:
            counts["omitted"] += 1
            continue
        if (old and not locate(0, old)) or (new and not locate(1, new)):
            counts["unresolved"] += 1
            continue
        if part:
            represented.add(new["pid"])
        if old == new:
            new = old
        pool.append(dict(kind=kind[8:].lower(), id=eid, flags=flags, old=old, new=new))

    def ranks(item):
        key = ("ELEMENT_"+item["kind"].upper(),item["id"])
        return targets.get(key, []) + hot_parts.get(item["new"]["pid"], [])

    pools = first, extra, edited, affected, context
    counts["omitted"] += max(0, sum(map(len,pools))-limit)
    for nid in sorted(moved):
        if len(vectors) >= limit:
            break
        a, b = coord(0, nid), coord(1, nid)
        vectors.append(dict(id=nid, old=a, new=b, distance=dist(a, b)))
    counts["vectors omitted"] = len(moved)-len(vectors)
    if not (any(pools) or moved or counts["unresolved"]):
        return None
    items = []
    for pool in pools:
        items.extend(pool[:limit-len(items)])
    result = dict(items=items, vectors=vectors, warnings={k:v for k,v in counts.items() if v})
    if totals:
        locations = {rank:dict(total=n, indices=[]) for rank,n in totals.items()}
        for i,item in enumerate(items):
            if item["new"]:
                for rank in ranks(item):
                    locations[rank]["indices"].append(i)
        result["locations"] = locations
    return result


STYLE = """
#model{background:#101e32;color:#e2edf9;border-radius:12px;margin:16px 4px;overflow:hidden}
#solverKey{padding:6px 15px;font-size:13px;overflow-wrap:anywhere}
#solverSwatch{display:inline-block;width:52px;height:11px;margin-right:8px;border-radius:2px}
#model .bar{display:flex;align-items:center;flex-wrap:wrap;padding:10px 14px}
#model button,#model select{background:#203650;border:1px solid #455970;color:white;
max-width:100%;min-width:0;font:13px system-ui;padding:7px 10px;margin:3px;border-radius:5px}
#model button:hover{background:#38516c}#model h2{margin:0 auto 0 4px;font-size:16px}
#workspace{display:flex;align-items:stretch}
#components{width:245px;flex:none;background:#13263c;padding:8px;overflow:auto;max-height:clamp(310px,46vh,620px)}
#components details{margin:0;padding:3px 0 3px 7px;background:transparent;border-left:1px solid #40566c;border-radius:0}
#components summary{color:#9de4da;font-size:13px;overflow-wrap:anywhere}
#components button{display:block;text-align:left;background:transparent;border:0;margin:1px;padding:5px;overflow-wrap:anywhere}
#components button:hover,#components button[aria-pressed=true]{background:#315475}
#components #showAll{color:#97ccff}
#cuts{background:#172b43;margin:0;padding:8px 18px;font-size:13px}
#cuts summary{color:#9de4da}
#cuts .cutRow{display:grid;grid-template-columns:42px 85px 1fr minmax(68px,18%);align-items:center;gap:4px}
#cuts .cutRow label{margin:0}
#cuts input[type=range],#cuts input[type=number]{width:100%;padding:5px;color:#142337;accent-color:#69daca}
#tLegend{flex:1 1 240px;min-width:0;margin:0 8px;font-size:12px;color:#d3e1f0}
#tRamp{height:9px;border-radius:3px;margin:3px 0}
#tLabels{display:grid;grid-template-columns:1fr 1fr 1fr;overflow-wrap:anywhere}
#tMid{text-align:center}#tHigh{text-align:right}
#tNA{display:inline-block;width:10px;height:10px;background:#687688;margin:0 4px 0 12px}
#layers.filterOnly label:not(.movement){color:#d3e1f0!important}
#layers.filterOnly:before{content:"Visibility";margin-right:14px;font-size:13px}
#renderer{font:12px system-ui;color:#9de4da;margin-left:12px}
@media(max-width:760px){#workspace{display:block}#components{width:100%;max-height:160px}}
#mesh{display:block;min-width:0;width:100%;height:clamp(310px,46vh,620px);touch-action:none;cursor:grab;
background:radial-gradient(ellipse at 50% 45%,#263d57,#14253a 85%)}
#model label{margin:3px 10px 3px 0;font-size:13px;cursor:pointer}
#model #partSearch{flex:0 1 175px;width:175px;margin:3px;padding:7px 10px;color:#142337;font:13px system-ui}
#model input{min-width:0;width:14px;vertical-align:middle}
#inspect,#hint,#missing{padding:0 18px 12px;font-size:13px;overflow-wrap:anywhere}
#inspect{font:14px/1.5 monospace;color:white}#hint{color:#b0c8e2}#missing{color:#ffcf85}
#model:fullscreen{overflow:auto}#model:fullscreen #mesh{height:70vh}
"""

PANEL = """
<div id="model">
<div class="bar"><h2>3D comparison<span id="renderer">Canvas</span></h2><button id="toggleTree" aria-expanded="false" aria-controls="components">Components</button>
<select id="version" aria-label="Geometry version"><option>Overlay</option><option>Baseline</option><option>Candidate</option></select>
<input id="partSearch" type="search" placeholder="Find PID or part name" aria-label="Find PID or part name" aria-controls="pid">
<select id="pid" aria-label="Part"><option value="">All parts</option></select>
<label id="detailOption" hidden><input type="checkbox" id="autoDetail" checked> Reduce detail in motion</label>
<button id="home">Fit</button><button id="topview">Top</button><button id="sideview">Side</button>
<button id="bigger" aria-label="Zoom in">+</button><button id="smaller" aria-label="Zoom out">−</button>
<button id="full">Expand</button></div>
<div id="missing" hidden></div>
<div class="bar"><label for="contour">Colour by</label>
<select id="contour"><option value="changes">Change type</option>
<option value="old">Baseline thickness</option><option value="now">Candidate thickness</option>
<option value="delta">Thickness change</option></select>
<span id="impactKey" hidden style="color:#ffad49">Orange · linked PIDs in this preview</span>
<div id="tLegend" hidden aria-live="polite"><span id="tCaption"></span><span id="tNA"></span>N/A
<div id="tScale"><div id="tRamp"></div><div id="tLabels"><span id="tLow"></span><span id="tMid"></span><span id="tHigh"></span></div></div></div></div>
<div id="solverKey" hidden>
<span id="solverSwatch"></span><span id="solverScale"></span>
<button id="solverReset" hidden>Show context</button>
<button id="solverBack" hidden>Back to investigation</button></div>
<details id="cuts"><summary id="cutTitle">Clipping planes</summary>
<div id="cutRows"></div>
<button id="resetCuts">Reset planes</button> Keep the indicated side in deck coordinates.</details>
<div id="workspace">
<aside id="components" hidden aria-label="Component hierarchy">
<button id="showAll">Show all parts</button><div id="branches"></div></aside>
<canvas id="mesh" tabindex="0" aria-label="3D mesh. Use arrows to rotate and plus or minus to zoom."></canvas></div>
<div id="layers" class="bar"></div>
<div id="inspect" aria-live="polite">Select an element or a movement vector to inspect its IDs and values.</div>
<div id="hint">Drag to rotate · Shift + drag to pan · Scroll to zoom · Dashed outlines show previous positions. Distances use deck units.</div>
</div>
"""

SCRIPT = r"""
(()=>{
const $=id=>document.getElementById(id), scene=decodeMesh(d.scene,$('meshData')), canvas=$('mesh'), ctx=canvas.getContext('2d');
const colors={modified:'#50b5ff',moved:'#ffda54',removed:'#ff6476',added:'#49dfad',thickness:'#c291ff',context:'#829cb5'};
const enabled=new Set(Object.keys(colors)), names=new Map();
let angle,tilt,zoom,dx,dy,center,extent,selected,targets=[],drag,frame;
for(const item of scene.items) for(const s of [item.old,item.new]) if(s){
  if(!names.has(s.pid))names.set(s.pid,new Set());
  if(s.title)names.get(s.pid).add(s.title);
}
const parts=Array.from(names).sort((a,b)=>a[0]-b[0]).map(([id,titles])=>{
  const label=id+'  '+Array.from(titles).join(' / ');
  return {id,label,index:label.toLowerCase()};
});
const search=$('partSearch'), picker=$('pid');
const tree=$('branches');
let group=null, activeBranch=null, isolated=null;
function resetGroup(){
  if(isolated)resetFocus();
  if(group)picker.options[0].textContent='All parts';
  group=null;
  if(activeBranch)activeBranch.setAttribute('aria-pressed','false');
  activeBranch=null;
}
function choose(ids,button){
  resetGroup();
  picker.value='';
  if(ids.size===1)picker.value=String(ids.values().next().value);
  else {
    group=ids;
    picker.options[0].textContent='File group · '+ids.size+' PIDs';
  }
  activeBranch=button;
  button.setAttribute('aria-pressed','true');
  fit();
}
function showAll(){
  resetGroup();search.value='';picker.value='';filterParts();fit();
}
$('showAll').onclick=showAll;
function renderTree(results){
  tree.textContent='';
  const labels=new Map(results.map(p=>[p.id,p.label]));
  function action(parent,label,ids){
    const b=document.createElement('button');
    b.textContent=label;b.setAttribute('aria-pressed','false');
    b.onclick=()=>choose(ids,b);parent.append(b);
  }
  for(const [side,revision] of [['old','baseline'],['new','candidate']]){
    const folders=new Map(),stack=[];
    for(const {path,depth} of d.audit[revision].includes){
      const folder={path,children:[],pids:new Map(),ids:new Set()};
      if(depth)stack[depth-1].children.push(folder);
      stack[depth]=folder;folders.set(path,folder);
    }
    for(const item of scene.items){
      const s=item[side];
      if(!s||!labels.has(s.pid))continue;
      const folder=folders.get(s.file)||stack[0];
      folder.pids.set(s.pid,(folder.pids.get(s.pid)||0)+1);
    }
    function branch(folder,level){
      const box=document.createElement('details'),title=document.createElement('summary');
      box.append(title);box.open=level<2||!!search.value;
      for(const child of folder.children){
        const nested=branch(child,level+1);
        if(child.ids.size)box.append(nested);
        for(const id of child.ids)folder.ids.add(id);
      }
      for(const [id,count] of Array.from(folder.pids).sort((a,b)=>a[0]-b[0])){
        folder.ids.add(id);
        action(box,labels.get(id)+' · '+count,new Set([id]));
      }
      title.textContent=(level?'':(side==='old'?'Baseline · ':'Candidate · '))+folder.path;
      if(folder.ids.size){
        const row=document.createElement('div');
        action(row,'Isolate file ('+folder.ids.size+' PIDs)',folder.ids);
        box.insertBefore(row,title.nextSibling);
      }
      return box;
    }
    if(stack[0]){
      const root=branch(stack[0],0);
      if(stack[0].ids.size)tree.append(root);
    }
  }
  if(!tree.childElementCount)tree.textContent='No matching components';
}
$('toggleTree').onclick=()=>{
  const panel=$('components');
  panel.hidden=!panel.hidden;
  $('toggleTree').setAttribute('aria-expanded',String(!panel.hidden));
  if(!panel.hidden&&!tree.childElementCount)renderTree(parts.filter(p=>p.index.includes(search.value.trim().toLowerCase())));
  schedule();
};
function filterParts(){
  const query=search.value.trim().toLowerCase(), previous=picker.value;
  const wasGroup=!!group||!!isolated;
  resetGroup();
  const results=parts.filter(part=>part.index.includes(query));
  picker.length=1;
  picker.options[0].textContent=!query?'All parts':results.length?'All parts · '+results.length+(results.length===1?' match':' matches'):'No matching parts';
  const options=document.createDocumentFragment();
  for(const part of results)options.append(new Option(part.label,part.id));
  picker.append(options);
  picker.disabled=!results.length;
  if(previous && results.some(part=>String(part.id)===previous))picker.value=previous;
  if(!$('components').hidden)renderTree(results);else tree.textContent='';
  if(wasGroup||previous!==picker.value)fit();
}
search.oninput=filterParts;
search.onkeydown=e=>{
  if(e.key==='Enter' && picker.length===2){resetGroup();picker.selectedIndex=1;fit()}
  if(e.key==='Escape'){e.preventDefault();showAll()}
};
filterParts();
for(const [key,color] of Object.entries(colors)){
  const label=document.createElement('label'),box=document.createElement('input');
  box.type='checkbox';box.checked=true;box.style.accentColor=color;box.id='show-'+key;
  const count=key==='moved'?scene.vectors.length:scene.items.filter(e=>e.flags.includes(key)).length;
  box.onchange=()=>{box.checked?enabled.add(key):enabled.delete(key);clear();schedule()};
  if(key==='moved')label.className='movement';
  label.style.color=color;label.append(box, ' '+(key==='moved'?'Moved nodes':key[0].toUpperCase()+key.slice(1))+' '+count);
  $('layers').append(label);
}
const issues=Object.entries(scene.warnings).map(([k,v])=>v+' '+k);
if(issues.length){$('missing').hidden=false;$('missing').textContent='Partial geometry · '+issues.join(' · ')}
const matches=s=>s&&(group?group.has(s.pid):!picker.value||String(s.pid)===picker.value);
// Clip in deck coordinates before projection, GPU upload and hit testing.
const cuts=[];
function clip(points,segment=false){
  for(const {axis,sign,value} of cuts){
    const out=[];
    let a=segment?points[0]:points[points.length-1];
    let da=sign*(a[axis]-value);
    if(segment&&da<=0)out.push(a);
    for(let i=segment?1:0;i<points.length;i++){
      const b=points[i],db=sign*(b[axis]-value);
      if((da<0&&db>0)||(da>0&&db<0)){
        const t=da/(da-db);
        out.push(a.map((v,j)=>j===axis?value:v+(b[j]-v)*t));
      }
      if(db<=0)out.push(b);
      a=b;da=db;
    }
    if(out.length<(segment?2:3))return [];
    points=out;
  }
  return points;
}
function inside(p){return cuts.every(c=>c.sign*(p[c.axis]-c.value)<=0)}
function initCuts(lo,hi){
  const rows=[];
  function update(){
    cuts.length=0;
    for(const row of rows)if(row.on.checked)cuts.push(row);
    $('cutTitle').textContent='Clipping planes'+(cuts.length?' · '+cuts.length+' active':'');
    targets=[];clear(false);schedule();
  }
  for(const [axis,name] of Array.from('XYZ').entries()){
    const div=document.createElement('div');
    div.className='cutRow';
    div.innerHTML='<label><input type="checkbox"> '+name+'</label>'+
      '<select aria-label="Keep side of '+name+'"><option value="1">Lower</option><option value="-1">Upper</option></select>'+
      '<input type="range" step="any" aria-label="'+name+' plane slider">'+
      '<input type="number" step="any" aria-label="'+name+' plane coordinate">';
    const [on,side,slider,number]=div.querySelectorAll('input,select');
    on.id='cut'+name;number.id='pos'+name;side.id='side'+name;
    const min=Number.isFinite(lo[axis])?lo[axis]:0,max=Number.isFinite(hi[axis])?hi[axis]:0;
    slider.min=number.min=min;slider.max=number.max=max;
    slider.disabled=min===max;
    const row={axis,on,reset(){
      on.checked=false;side.value='1';row.sign=1;
      row.value=min/2+max/2;slider.value=number.value=row.value;
    }};
    row.reset();rows.push(row);
    on.onchange=update;
    side.onchange=()=>{row.sign=Number(side.value);on.checked=true;update()};
    slider.oninput=()=>{
      navigate();
      row.value=slider.valueAsNumber;number.value=row.value;on.checked=true;update();
    };
    number.onchange=()=>{
      if(!Number.isFinite(number.valueAsNumber)){number.value=row.value;return}
      row.value=Math.max(min,Math.min(max,number.valueAsNumber));
      slider.value=number.value=row.value;on.checked=true;update();
    };
    $('cutRows').append(div);
  }
  $('resetCuts').onclick=()=>{rows.forEach(row=>row.reset());update()};
}
let nodes;
function fit(){
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x);
  nodes=new Set();
  function bound(p){p.forEach((v,i)=>{lo[i]=Math.min(lo[i],v);hi[i]=Math.max(hi[i],v)})}
  const solver=solverLayers.has(contour.value);
  for(const e of isolated||scene.items) for(const s of solver?[e.new]:[e.old,e.new]) if(matches(s)){
    s.p.forEach(bound);s.ids.forEach(i=>nodes.add(i));
  }
  if(!solver)for(const n of scene.vectors) if((!group&&!picker.value)||nodes.has(n.id)){bound(n.old);bound(n.new)}
  if(!$('cutRows').childElementCount)initCuts(lo,hi);
  center=lo.map((v,i)=>(v+hi[i])/2||0);
  extent=hi.map((v,i)=>Number.isFinite(v)?v-lo[i]:0);
  angle=.43;tilt=.55;zoom=1;dx=dy=0;clear();schedule()
}
function clear(rebuild=true){if(rebuild)batch=null;selected=null;$('inspect').textContent='Select an element or a movement vector to inspect its IDs and values.'}
function schedule(){if(!frame) frame=requestAnimationFrame(drawScene)}
// One scalar per shell. Keep the scale stable across revisions, filters and cuts.
const contour=$('contour'), noValue='#687688';
const absolute=['#4654af','#16b4a5','#ffe46b'], signed=['#3288ed','#f1f3ec','#e54d36'];
function meanT(s){
  if(!s||!s.t.length||!s.t.every(t=>Number.isFinite(t)&&t>0))return null;
  return s.t.reduce((sum,t)=>sum+t/s.t.length,0);
}
function displayT(v,sign=false){
  return v==null?'N/A':(sign&&v>0?'+':'')+Number(v.toPrecision(7));
}
const values=new Map();
let low=Infinity,high=-Infinity,span=-1;
for(const e of scene.items)if(e.kind==='shell'){
  const old=meanT(e.old),now=meanT(e.new);
  const delta=old==null||now==null?null:now-old;
  values.set(e,{old,now,delta});
  for(const t of [old,now])if(t!=null){low=Math.min(low,t);high=Math.max(high,t)}
  if(delta!=null)span=Math.max(span,Math.abs(delta));
}
function ramp(palette,t){
  const i=t<.5?0:1,weight=t*2-i;
  return '#'+[1,3,5].map(j=>{
    const a=parseInt(palette[i].slice(j,j+2),16),b=parseInt(palette[i+1].slice(j,j+2),16);
    return Math.round(a+(b-a)*weight).toString(16).padStart(2,'0');
  }).join('');
}
// Solver evidence is indexed by preview item, not by a possibly rounded JS element ID.
const locations=d.scene.locations||{},solverLayers=new Map();
const solverModes=new Map([
  ['Negative volume','negative'],['Timestep','limiter'],['Hourglass','hourglass']
]);
const solverColors={negative:'#ff3948',limiter:'#ffb52c',evidence:'#52d8ff'};
const heat=['#26b8bc','#ffe06b','#fc482a'];
let maxHG=0,maxRatio=0;
for(const f of d.investigation?.findings||[]){
  const loc=locations[f.rank];if(!loc?.indices.length)continue;
  const mode=solverModes.get(f.category)||'evidence';
  if(!solverLayers.has(mode))solverLayers.set(mode,new Map());
  const layer=solverLayers.get(mode);
  for(const i of loc.indices){
    const e=scene.items[i];
    if(!layer.has(e))layer.set(e,f);
  }
  if(mode==='hourglass'){
    maxHG=Math.max(maxHG,Math.abs(f.value));
    if(f.ratio!=null)maxRatio=Math.max(maxRatio,f.ratio);
  }
}
if(maxRatio>0)solverLayers.set('hgRatio',solverLayers.get('hourglass'));
const solverLabels={hgRatio:'Part hourglass ratio',negative:'Negative volume',limiter:'Timestep limiters',hourglass:'Part hourglass energy',evidence:'Other solver messages'};
for(const [mode,label] of Object.entries(solverLabels)){
  if(solverLayers.has(mode))contour.append(new Option(label,mode));
}
function solverLegend(){
  const mode=contour.value,layer=solverLayers.get(mode);
  $('solverKey').hidden=!layer;
  $('solverReset').hidden=!isolated;
  $('solverBack').hidden=!layer;
  if(!layer)return;
  const swatch=$('solverSwatch');
  const ratio=mode==='hgRatio';
  swatch.style.background=ratio||mode==='hourglass'?'linear-gradient(to right,'+heat.join(',')+')':solverColors[mode];
  const title=ratio?'Peak |hourglass| / peak |internal| by PID · 0 to '+displayT(maxRatio)+'%':
    mode==='hourglass'?'Peak |hourglass energy| by PID · 0 to '+displayT(maxHG)+' run units':solverLabels[mode];
  $('solverScale').textContent=title+' · Candidate input mesh · '+layer.size+' mapped elements in preview · Grey = no value'+
    (!isolated&&['negative','limiter'].includes(mode)?' · Select a ring to isolate (up to 150 markers)':'');
}
function resetFocus(){
  isolated=null;
  $('solverReset').hidden=true;
}
function focusFinding(rank){
  const loc=locations[rank],f=d.investigation.findings.find(x=>x.rank===rank);
  if(!f||!loc?.indices.length)return;
  resetGroup();search.value='';picker.value='';filterParts();$('resetCuts').click();
  contour.value=solverModes.get(f.category)||'evidence';contour.onchange();
  isolated=new Set(loc.indices.map(i=>scene.items[i]));
  fit();solverLegend();
  $('inspect').textContent='#'+rank+' · '+f.observed+' · '+loc.indices.length+' of '+loc.total+' candidate elements shown';
  $('model').scrollIntoView({block:'center'});
}
document.addEventListener('investigationLocate',event=>focusFinding(event.detail));
$('solverReset').onclick=()=>{resetFocus();showAll();solverLegend()};
$('solverBack').onclick=()=>{
  const back=()=>$('investigation').scrollIntoView({block:'center'});
  if(document.fullscreenElement)document.exitFullscreen().then(back);else back();
};
let impactPids=null;
function linkedPart(e,mode){
  if(!impactPids)return false;
  return (mode!=='Candidate'&&e.old&&impactPids[0].has(e.old.pid))||
         (mode!=='Baseline'&&e.new&&impactPids[1].has(e.new.pid));
}
function selectImpact(){
  const root=d.impact.roots[$('impactRoot').value];
  impactPids=['baseline','candidate'].map(side=>new Set(root?
    (root[side]?root[side].pids:[]):d.impact.summary[side].parts.map(p=>p.pid)));
  contour.value='impact';contour.onchange();
}
function fieldColor(e,key){
  const layer=solverLayers.get(contour.value);
  if(layer){
    const f=layer.get(e);if(!f)return '#586e86';
    if(contour.value==='hgRatio')return f.ratio==null?'#586e86':ramp(heat,f.ratio/maxRatio);
    return contour.value==='hourglass'?ramp(heat,maxHG?Math.abs(f.value)/maxHG:0):solverColors[contour.value];
  }
  if(contour.value==='changes')return colors[key];
  const data=values.get(e),v=data&&data[contour.value];
  if(v==null)return noValue;
  if(contour.value==='delta')return ramp(signed,span>0 ? .5+.5*v/span : .5);
  return ramp(absolute,high>low?(v-low)/(high-low):.5);
}
function describeT(e){
  const data=values.get(e);
  return data?' | Mean t '+displayT(data.old)+' → '+displayT(data.now)+' · Change '+displayT(data.delta,true):'';
}
contour.onchange=()=>{
  const field=contour.value,delta=field==='delta',palette=delta?signed:absolute;
  const min=delta?-span:low,max=delta?span:high;
  const solver=solverLayers.has(field),wasFocused=!!isolated;
  resetFocus();
  if(solver)$('version').value='Candidate';
  solverLegend();
  $('layers').style.display=solver?'none':'';
  $('tLegend').hidden=solver||field==='changes'||field==='impact';
  $('impactKey').hidden=field!=='impact';
  $('tScale').hidden=min>max;
  $('tCaption').textContent=min>max?'No usable shell values in preview':
    (delta?'Candidate minus baseline':field==='old'?'Baseline mean':'Candidate mean')+' · deck units';
  $('tRamp').style.background=min===max?palette[1]:'linear-gradient(to right,'+palette.join(',')+')';
  $('tLow').textContent=min===max?'':displayT(min);
  $('tMid').textContent=displayT(delta?0:min/2+max/2);
  $('tHigh').textContent=min===max?'':displayT(max,delta);
  $('layers').classList.toggle('filterOnly',field!=='changes');
  if(solver||wasFocused)fit();else {clear();schedule()}
};
function makeRenderer(){
  const surface=document.createElement('canvas');
  const gl=surface.getContext('webgl',{antialias:false,depth:true,alpha:true});
  if(!gl||!gl.getContextAttributes().depth)return null;
  surface.addEventListener('webglcontextlost',()=>{gpu=null;schedule()});
  const program=gl.createProgram();
  function shader(type,source){
    const sh=gl.createShader(type);
    gl.shaderSource(sh,source);gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
    gl.attachShader(program,sh);gl.deleteShader(sh);
  }
  shader(gl.VERTEX_SHADER,`
    attribute vec3 point, normal, tint, code;
    uniform mat3 rotation;
    uniform vec3 scale;
    uniform vec2 offset;
    uniform bool picking, contourMode, wire;
    varying highp vec3 localPoint;
    varying lowp vec3 color;
    void main(){
      localPoint=point;
      vec3 p=rotation*point;
      gl_Position=vec4(p*scale+vec3(offset,0.),1.);
      float light=abs(dot(rotation*normal,vec3(.30,-.60,.74)));
      color=picking?code:(wire?vec3(.075,.137,.216):(contourMode?tint:tint*(.62+.36*light)));
    }`);
  shader(gl.FRAGMENT_SHADER,`
    precision mediump float;
    varying lowp vec3 color;
    uniform highp vec3 limits, directions;
    varying highp vec3 localPoint;
    void main(){
      if(any(greaterThan((localPoint-limits)*directions,vec3(0.))))discard;
      gl_FragColor=vec4(color,1.);
    }`);
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const uniform=name=>gl.getUniformLocation(program,name);
  const rotation=uniform('rotation'),scale=uniform('scale'),offset=uniform('offset'),picking=uniform('picking');
  const contourMode=uniform('contourMode');
  const limits=uniform('limits'),directions=uniform('directions'),wire=uniform('wire');
  const locations=['point','normal','tint','code'].map(name=>gl.getAttribLocation(program,name));
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.disable(gl.DITHER);
  const vertexBuffer=gl.createBuffer(),indexBuffer=gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,vertexBuffer);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indexBuffer);
  for(const loc of locations)gl.enableVertexAttribArray(loc);
  let cached=null,chunks=[];
  // Four vertices per quad, 24 bytes each. Each chunk uses local 16-bit indices.
  function upload(mesh,detail){
    if(cached===mesh)return;
    if(mesh.length>0xffffff)throw Error('WebGL picking capacity exceeded');
    const blocks=[];
    let vertices=0,indicesTotal=0;
    for(let start=0;start<mesh.length;){
      const end=Math.min(start+16384,start<detail?detail:mesh.length);
      let n=0;
      for(let i=start;i<end;i++)n+=mesh[i].indices.length;
      const triangles=(n-2*(end-start))*3;
      blocks.push({start,end,base:vertices*24,offset:indicesTotal*2,triangles,edges:2*n});
      vertices+=n;indicesTotal+=triangles+2*n;start=end;
    }
    gl.bufferData(gl.ARRAY_BUFFER,vertices*24,gl.STATIC_DRAW);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indicesTotal*2,gl.STATIC_DRAW);
    const raw=new ArrayBuffer(65536*24),xyz=new Float32Array(raw),bytes=new Uint8Array(raw);
    const index=new Uint16Array(16384*14);
    for(const block of blocks){
      let count=0,t=0,line=block.triangles;
      for(let i=block.start;i<block.end;i++){
        const {s,color,indices}=mesh[i],n=indices.length,id=i+1;
        const a=s.p[indices[0]],b=s.p[indices[1]],c=s.p[indices[2]];
        const ux=b[0]-a[0],uy=b[1]-a[1],uz=b[2]-a[2];
        const vx=c[0]-a[0],vy=c[1]-a[1],vz=c[2]-a[2];
        const nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
        const m=127/(Math.hypot(nx,ny,nz)||1),rgb=parseInt(color.slice(1),16);
        for(let j=0;j<n;j++){
          const p=s.p[indices[j]],k=(count+j)*6,o=k*4;
          for(let axis=0;axis<3;axis++)xyz[k+axis]=p[axis]-center[axis];
          bytes[o+12]=Math.round(nx*m);bytes[o+13]=Math.round(ny*m);bytes[o+14]=Math.round(nz*m);
          bytes[o+16]=rgb>>16;bytes[o+17]=rgb>>8;bytes[o+18]=rgb;
          bytes[o+20]=id;bytes[o+21]=id>>8;bytes[o+22]=id>>16;
          index[line++]=count+j;index[line++]=count+(j+1)%n;
          if(j>=2){index[t++]=count;index[t++]=count+j-1;index[t++]=count+j}
        }
        count+=n;
      }
      gl.bufferSubData(gl.ARRAY_BUFFER,block.base,bytes.subarray(0,count*24));
      gl.bufferSubData(gl.ELEMENT_ARRAY_BUFFER,block.offset,index.subarray(0,line));
    }
    cached=mesh;chunks=blocks;
  }
  function paint(pick,limit){
    const bound=[0,0,0],sign=[0,0,0];
    for(const c of cuts){bound[c.axis]=c.value-center[c.axis];sign[c.axis]=c.sign}
    gl.uniform3fv(limits,bound);gl.uniform3fv(directions,sign);
    gl.uniform1i(picking,pick?1:0);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    for(const edges of [false,true]){
      gl.uniform1i(wire,edges?1:0);
      if(!edges){gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1)}
      else gl.disable(gl.POLYGON_OFFSET_FILL);
      for(const {start,base,offset,triangles,edges:lines} of chunks){
        if(start>=limit)break;
        gl.vertexAttribPointer(locations[0],3,gl.FLOAT,false,24,base);
        gl.vertexAttribPointer(locations[1],3,gl.BYTE,true,24,base+12);
        gl.vertexAttribPointer(locations[2],3,gl.UNSIGNED_BYTE,true,24,base+16);
        gl.vertexAttribPointer(locations[3],3,gl.UNSIGNED_BYTE,true,24,base+20);
        if(edges)gl.drawElements(gl.LINES,lines,gl.UNSIGNED_SHORT,offset+triangles*2);
        else gl.drawElements(gl.TRIANGLES,triangles,gl.UNSIGNED_SHORT,offset);
      }
    }
    if(gl.getError()!==gl.NO_ERROR||gl.isContextLost())throw Error('WebGL drawing failed');
  }
  return {
    draw(mesh,rot,k,w,h,detail,limit){
      if(surface.width!==canvas.width||surface.height!==canvas.height){
        surface.width=canvas.width;surface.height=canvas.height;
      }
      gl.viewport(0,0,surface.width,surface.height);
      upload(mesh,detail);
      gl.uniform1i(contourMode,contour.value==='changes'?0:1);
      gl.uniformMatrix3fv(rotation,false,[...rot(1,0,0),...rot(0,1,0),...rot(0,0,1)]);
      gl.uniform3f(scale,2*k/w,-2*k/h,-1/(Math.hypot(...extent)||1));
      gl.uniform2f(offset,2*dx/w,-2*dy/h);
      paint(false,limit);ctx.drawImage(surface,0,0,w,h);
    },
    pick(x,y){
      const pixel=new Uint8Array(4);
      paint(true,cached.length);
      gl.readPixels(Math.floor(x),surface.height-1-Math.floor(y),1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
      const f=cached[pixel[0]+256*pixel[1]+65536*pixel[2]-1];return f&&f.e;
    }
  };
}
let gpu=null,batch=null,settle=0,moving=false,canvasHit=null;
const shapes={2:[[0,1]],3:[[0,1,2]],4:[[0,1,2,3]],8:[[0,1,2,3],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]};
$('autoDetail').onchange=()=>{moving=false;clearTimeout(settle);schedule()};
function navigate(){
  moving=true;clearTimeout(settle);
  settle=setTimeout(()=>{moving=false;schedule()},200);
  schedule();
}
// Move all changed faces and a deterministic sample of context to a contiguous prefix.
function prepareDetail(mesh,budget){
  if(mesh.length<=30000)return mesh.length;
  let kept=0;
  for(let i=0;i<mesh.length;i++)if(mesh[i].linked||!mesh[i].e.flags.includes('context')){
    const face=mesh[i];mesh[i]=mesh[kept];mesh[kept++]=face;
  }
  const count=Math.min(budget,mesh.length-kept);
  let state=1337;
  for(let i=0;i<count;i++){
    // Jitter within each stratum to avoid periodic gaps on structured grids.
    state=(Math.imul(state,1664525)+1013904223)>>>0;
    const j=kept+Math.floor((i+state/4294967296)*(mesh.length-kept)/count);
    const face=mesh[j];mesh[j]=mesh[kept+i];mesh[kept+i]=face;
  }
  return kept+count;
}
try{gpu=makeRenderer()}catch(err){console.warn(err)}
function drawScene(){
  frame=null;const w=canvas.clientWidth,h=canvas.clientHeight,r=Math.min(2,window.devicePixelRatio||1);
  canvas.width=w*r;canvas.height=h*r;ctx.scale(r,r);targets=[];
  // Fit the projected bounding box at the reset angles. Keep scale stable during rotation.
  const [x,y,z]=extent, width=.91*x+.42*y, height=.22*x+.48*y+.86*z;
  const scale=Math.min(w*.83/(width||1),h*.81/(height||1))*zoom;
  const ca=Math.cos(angle),sa=Math.sin(angle),ct=Math.cos(tilt),st=Math.sin(tilt);
  function rot(x,y,z){const u=x*sa+y*ca;return [x*ca-y*sa,-u*st-z*ct,-u*ct+z*st]}
  function project(p){
    const v=rot(...p.map((x,i)=>x-center[i]));return [w/2+dx+scale*v[0],h/2+dy+scale*v[1],v[2]]
  }
  const mode=$('version').value,faces=[],ghosts=[];
  if(!batch){
    batch={mesh:[],lines:[],ghosts:[]};
    function append(e,s,color,ghost,linked=false){
      if(!matches(s))return;
      const bucket=ghost?batch.ghosts:e.kind==='beam'?batch.lines:batch.mesh;
      for(const indices of shapes[s.p.length])bucket.push({e,s,color,indices,linked});
    }
    const layer=solverLayers.get(contour.value);
    for(const e of isolated||scene.items){
      const key=layer?e.flags[0]:e.flags.find(f=>enabled.has(f));if(!key)continue;
      const s=mode==='Baseline'?e.old:mode==='Candidate'?e.new:e.new||e.old;
      const impact=contour.value==='impact',linked=impact&&linkedPart(e,mode);
      append(e,s,impact?(linked?'#ffad49':'#667b90'):fieldColor(e,key),false,linked||!!layer?.has(e));
      if(mode==='Overlay'&&e.old&&e.new&&e.flags.includes('modified'))append(e,e.old,'#cfdeee',true);
    }
    batch.detail=prepareDetail(batch.mesh,gpu?12000:6000);
    $('detailOption').hidden=batch.detail===batch.mesh.length;
  }
  if(contour.value==='impact'){
    $('impactKey').textContent=batch.mesh.some(f=>f.linked)||batch.lines.some(f=>f.linked)?
      'Orange · linked PIDs in this preview':'No linked mesh in this preview or filter';
  }
  const limit=moving&&$('autoDetail').checked?batch.detail:batch.mesh.length;
  const reduced=limit<batch.mesh.length;
  canvas.dataset.faces=limit;
  canvas.dataset.detail=reduced?'reduced':'full';
  if(gpu&&batch.mesh.length){
    try{gpu.draw(batch.mesh,rot,scale,w,h,batch.detail,limit)}
    catch(err){console.warn(err);gpu=null}
  }
  $('renderer').textContent=(gpu?'WebGL':'Canvas')+(reduced?' · reduced detail':'');
  function projectFace({e,s,color,indices},dest){
    const points=cuts.length?clip(indices.map(i=>s.p[i]),indices.length===2):null;
    if(points&&!points.length)return;
    const p=points?points.map(project):indices.map(i=>project(s.p[i]));
    dest.push({p,e,color,z:p.reduce((a,v)=>a+v[2],0)/p.length});
  }
  // Stream large Canvas surfaces in depth order. Retain indices for picking,
  // not a million projected polygons and native Path2D instances.
  canvasHit=null;
  const streamed=!gpu&&batch.mesh.length>30000;
  if(streamed){
    const mesh=batch.mesh,depth=new Float64Array(limit),order=new Uint32Array(limit);
    for(let i=0;i<limit;i++){
      const {s,indices}=mesh[i];
      let z=0;
      for(const j of indices){
        const v=s.p[j];
        z+=-(v[0]*sa+v[1]*ca)*ct+v[2]*st;
      }
      depth[i]=z/indices.length;order[i]=i;
    }
    order.sort((a,b)=>depth[a]-depth[b]);
    const points=[];
    function trace(face,x,y){
      const {s,indices}=face;
      const polygon=cuts.length?clip(indices.map(j=>s.p[j])):null;
      const n=polygon?polygon.length:indices.length;
      if(!n)return false;
      let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
      for(let j=0;j<n;j++){
        const v=polygon?polygon[j]:s.p[indices[j]];
        const a=v[0]-center[0],b=v[1]-center[1],c=v[2]-center[2];
        const u=w/2+dx+scale*(a*ca-b*sa),t=h/2+dy-scale*((a*sa+b*ca)*st+c*ct);
        points[j*2]=u;points[j*2+1]=t;
        left=Math.min(left,u);right=Math.max(right,u);top=Math.min(top,t);bottom=Math.max(bottom,t);
      }
      if(right<0||left>w||bottom<0||top>h)return false;
      if(x!==undefined&&(x<left||x>right||y<top||y>bottom))return false;
      // At subpixel scale, a context face becomes a small mark while navigating.
      if(reduced&&x===undefined&&right-left<2&&bottom-top<2&&face.e.flags.includes('context')){
        ctx.fillStyle=face.color;ctx.fillRect(Math.floor(left),Math.floor(top),2,2);return;
      }
      ctx.beginPath();ctx.moveTo(points[0],points[1]);
      for(let j=1;j<n;j++)ctx.lineTo(points[j*2],points[j*2+1]);
      ctx.closePath();
      if(x!==undefined)return ctx.isPointInPath(x*r,y*r);
      ctx.fillStyle=face.color;ctx.fill();
      if(selected===face.e||right-left>3||bottom-top>3){
        ctx.strokeStyle=selected===face.e?'white':'#142337';
        ctx.lineWidth=selected===face.e?3:1;ctx.stroke();
      }
    }
    for(const i of order)trace(mesh[i]);
    canvasHit=(x,y)=>{
      for(let i=order.length-1;i>=0;i--){
        const f=mesh[order[i]];
        if(trace(f,x,y))return f.e;
      }
    };
  }
  if(!streamed&&(!gpu||selected))for(let i=0;i<limit;i++){
    const f=batch.mesh[i];
    if(!gpu||f.e===selected)projectFace(f,faces);
  }
  for(const f of batch.lines)projectFace(f,faces);
  for(const f of batch.ghosts)projectFace(f,ghosts);
  faces.sort((a,b)=>a.z-b.z);
  for(const f of faces.concat(ghosts)){
    const {p,e,color}=f,ghost=color==='#cfdeee',line=p.length===2;
    const path=new Path2D();path.moveTo(p[0][0],p[0][1]);
    for(const v of p.slice(1)) path.lineTo(v[0],v[1]);
    if(!line)path.closePath();
    ctx.setLineDash(ghost?[4,5]:[]);ctx.globalAlpha=ghost ? 0.52 : 1;
    if(!gpu&&!line&&!ghost){
      const a=p[0],b=p[1],c=p[2],u=b.map((v,i)=>v-a[i]),v=c.map((t,i)=>t-a[i]);
      u[2]*=scale;v[2]*=scale;
      const n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      const light=Math.abs((.3*n[0]-.6*n[1]+.74*n[2])/(Math.hypot(...n)||1));
      ctx.fillStyle=color;ctx.fill(path);
      if(contour.value==='changes'){ctx.fillStyle='rgba(4,17,32,'+(.38-.36*light)+')';ctx.fill(path)}
    }
    ctx.lineWidth=selected===e?3:line?4:1;ctx.strokeStyle=selected===e?'white':line||ghost?color:'#142337';ctx.stroke(path);
    if(!ghost&&(!gpu||line))targets.push({e,path,line});
  }
  ctx.setLineDash([]);ctx.globalAlpha=1;
  if(!solverLayers.has(contour.value)&&enabled.has('moved'))for(const e of scene.vectors){
    if((group||picker.value)&&!nodes.has(e.id))continue;
    const end=mode==='Baseline'?e.old:e.new;
    ctx.strokeStyle=selected===e?'white':colors.moved;ctx.lineWidth=2;
    if(mode==='Overlay'){
      const segment=clip([e.old,e.new],true);
      if(segment.length){
        const [a,b]=segment.map(project),p=new Path2D();
        p.moveTo(a[0],a[1]);p.lineTo(b[0],b[1]);
        if(inside(e.old)){p.moveTo(a[0]+3,a[1]);p.arc(a[0],a[1],3,0,7)}
        ctx.stroke(p);targets.push({e,path:p,line:true});
      }
    }
    if(inside(end)){
      const q=project(end),dot=new Path2D();
      dot.arc(q[0],q[1],selected===e?7:5,0,7);ctx.fillStyle=ctx.strokeStyle;ctx.fill(dot);
      targets.push({e,path:dot,line:false});
    }
  }
  // Screen-space markers stay visible even when a reported solid is buried.
  if(!isolated&&['negative','limiter'].includes(contour.value)){
    const labels=[];
    let count=0;
    for(const [e,f] of solverLayers.get(contour.value)){
      if(!matches(e.new)||!f.links[0]?.kind.startsWith('ELEMENT_'))continue;
      const points=e.new.p,mid=[0,0,0];
      for(const p of points)for(let i=0;i<3;i++)mid[i]+=p[i]/points.length;
      if(!inside(mid))continue;
      const [mx,my]=project(mid);
      if(mx<0||my<0||mx>w||my>h)continue;
      if(++count>150)break;
      const ring=new Path2D();
      ring.arc(mx,my,9,0,Math.PI*2);
      const tint=solverColors[contour.value];
      ctx.strokeStyle='#101e32';ctx.lineWidth=6;ctx.stroke(ring);
      ctx.strokeStyle=tint;ctx.lineWidth=3;ctx.stroke(ring);
      targets.push({e,path:ring,line:false,rank:f.rank});
      if(labels.length>=5)continue;
      ctx.font='bold 12px sans-serif';
      const label=e.kind.toUpperCase()+' '+e.id,bw=ctx.measureText(label).width+16;
      const lx=Math.max(2,Math.min(w-bw-2,mx-bw/2)),ly=my>49?my-43:my+19;
      if(labels.some(([a,b,c])=>lx<a+c&&lx+bw>a&&Math.abs(ly-b)<25))continue;
      labels.push([lx,ly,bw]);
      ctx.fillStyle='#101e32';ctx.fillRect(lx,ly,bw,22);
      ctx.fillStyle=tint;ctx.fillRect(lx,ly,3,22);
      ctx.fillStyle='white';ctx.fillText(label,lx+8,ly+15);
    }
  }
  ctx.font='bold 12px sans-serif';
  ['X','Y','Z'].forEach((s,i)=>{
    const a=rot(+(i===0),+(i===1),+(i===2)),x=46,y=h-45;
    ctx.strokeStyle=ctx.fillStyle=['#ff8791','#63e3a6','#71c1ff'][i];ctx.lineWidth=2;
    ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+a[0]*25,y+a[1]*25);ctx.stroke();
    ctx.fillText(s,x+a[0]*34-4,y+a[1]*34+4)
  });
  if(!targets.length&&!batch.mesh.length&&!cuts.length){ctx.fillStyle='white';ctx.fillText('No visible geometry',w/2-52,h/2)}
}
const locateLabels={penetrationLocate:'Penetration',elementQualityLocate:'Quality',qualityLocate:'Quality',timestepLocate:'Timestep',integrityLocate:'Integrity',matchLocate:'Match'};
for(const action of Object.keys(locateLabels))document.addEventListener(action,event=>{
  const {kind,id,revision}=action==='elementQualityLocate'||action==='integrityLocate'||action==='matchLocate'||action==='penetrationLocate'?event.detail:{kind:'shell',id:event.detail};
  const e=scene.items.find(item=>item.kind===kind&&item.id===id);
  if(!e||(revision&&!e[revision]))return;
  event.preventDefault();
  if(solverLayers.has(contour.value)){contour.value='changes';contour.onchange()}
  showAll();$('resetCuts').click();$('version').value=revision?(revision==='old'?'Baseline':'Candidate'):'Overlay';
  for(const flag of e.flags)if(!enabled.has(flag)&&$('show-'+flag))$('show-'+flag).click();
  const points=revision?e[revision].p:[e.old,e.new].filter(Boolean).flatMap(side=>side.p);
  const lo=[0,1,2].map(i=>Math.min(...points.map(p=>p[i])));
  const hi=[0,1,2].map(i=>Math.max(...points.map(p=>p[i])));
  center=lo.map((v,i)=>(v+hi[i])/2);
  const span=Math.hypot(...hi.map((v,i)=>v-lo[i]));
  if(span)zoom=Math.max(1,Math.hypot(...extent)/(2*span));
  selected=e;
  $('inspect').textContent=e.kind.toUpperCase()+' '+e.id+' · PID '+(e[revision]||e.new||e.old).pid+' · '+locateLabels[action]+' review';
  $('model').scrollIntoView({block:'center'});schedule();
});
function inspect(x,y){
  if(moving||frame){
    moving=false;clearTimeout(settle);cancelAnimationFrame(frame);drawScene();
  }
  const r=canvas.width/canvas.clientWidth;ctx.lineWidth=10;
  const hit=targets.slice().reverse().find(t=>t.line?ctx.isPointInStroke(t.path,x*r,y*r):ctx.isPointInPath(t.path,x*r,y*r));
  if(hit?.rank){focusFinding(hit.rank);return}
  let e=hit?hit.e:canvasHit&&canvasHit(x,y);
  if(!e&&gpu&&batch&&batch.mesh.length){
    try{e=gpu.pick(x*r,y*canvas.height/canvas.clientHeight)}
    catch(err){console.warn(err);gpu=null}
  }
  selected=null;
  if(!e)clear(false);
  if(e){
    selected=e;
    const desc=s=>!s?'absent':'PID '+s.pid+' '+s.title+' · nodes '+s.ids.join(', ')+(s.t.length?' · t ['+s.t.map(t=>t==null?'?':t).join(', ')+']':'');
    $('inspect').textContent=e.kind?e.kind.toUpperCase()+' '+e.id+' · '+e.flags.join(', ')+' | '+desc(e.old)+' → '+desc(e.new)+describeT(e):
      'NODE '+e.id+' · ['+e.old+'] → ['+e.new+'] · distance '+Number(e.distance.toPrecision(6));
    const finding=solverLayers.get(contour.value)?.get(e);
    if(finding)$('inspect').textContent+=' · #'+finding.rank+' · '+finding.observed;
  }schedule()
}
canvas.onpointerdown=e=>{if(e.isTrusted)canvas.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY,pan:e.shiftKey||e.button===2,total:0}};
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onpointermove=e=>{
  if(!drag)return;
  const x=e.clientX-drag.x,y=e.clientY-drag.y;
  drag.total+=Math.abs(x)+Math.abs(y);drag.x=e.clientX;drag.y=e.clientY;
  if(drag.pan){dx+=x;dy+=y}else{angle+=x*.009;tilt+=y*.009}navigate()
};
canvas.onpointerup=e=>{if(drag&&drag.total<4)inspect(e.offsetX,e.offsetY);drag=null};
canvas.onpointercancel=()=>drag=null;
function magnify(f){zoom=Math.min(100,Math.max(.05,zoom*f));navigate()}
canvas.onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.15:1/1.15)};
canvas.onkeydown=e=>{
  const keys={ArrowRight:[.1,0],ArrowLeft:[-.1,0],ArrowUp:[0,-.1],ArrowDown:[0,.1]};
  if(e.key==='+'||e.key==='-') magnify(e.key==='+'?1.2:1/1.2);
  if(keys[e.key]){e.preventDefault();angle+=keys[e.key][0];tilt+=keys[e.key][1];navigate()}
};
$('home').onclick=fit;picker.onchange=()=>{resetGroup();fit()};$('version').onchange=()=>{
  if(solverLayers.has(contour.value)&&$('version').value!=='Candidate'){
    contour.value='changes';contour.onchange();fit();
  }else{clear();schedule()}
};
$('topview').onclick=()=>{angle=0;tilt=Math.PI/2;schedule()};
$('sideview').onclick=()=>{angle=0;tilt=0;schedule()};
$('bigger').onclick=()=>magnify(1.3);$('smaller').onclick=()=>magnify(1/1.3);
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('model').requestFullscreen();
if(!document.fullscreenEnabled)$('full').hidden=true;
if(d.impact&&d.impact.roots.length){
  contour.append(new Option('Linked parts','impact'));
  $('impactRoot').addEventListener('change',selectImpact);
  if(Object.values(d.impact.summary).some(v=>v.parts.length))selectImpact();
}
window.addEventListener('resize',schedule);document.addEventListener('fullscreenchange',schedule);fit();
if(solverLayers.has('negative')){contour.value='negative';contour.onchange()}
})();
"""
