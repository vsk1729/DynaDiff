"""Offline, bounded geometry preview of the two parsed deck snapshots."""
from collections import Counter
from itertools import chain
from math import dist

KINDS = {"ELEMENT_SHELL": 4, "ELEMENT_BEAM": 2, "ELEMENT_SOLID": 8}


def build_scene(left, right, changes, expand, limit=12000):
    """Keep changed elements before context. No geometric matching or interpolation."""
    moved = {c["id"] for c in changes if c["kind"] == "NODE" and
             c["status"] == "modified" and {"x", "y", "z"}.intersection(c["fields"])}
    counts = Counter()
    context, edited, vectors = [], [], []
    parts = []

    for deck in (left, right):
        mapping = {}
        for (kind, pid), (data, _) in deck.items():
            if kind == "PART" or (kind.startswith("PART_") and "secid" in data):
                section = deck.get(("SECTION_SHELL", data.get("secid")), ({},))[0]
                mapping[pid] = (data, section)
        parts.append(mapping)

    def coord(deck, nid):
        record = deck.get(("NODE", nid))
        if not record:
            return None
        node = expand("NODE", record[0])
        return [node[k] for k in "xyz"]

    def element(side, kind, data):
        pid = data["pid"]
        part, section = parts[side].get(pid, ({}, {}))
        ids = [data.get(f"n{i}") for i in range(1, KINDS[kind]+1)]
        if kind == "ELEMENT_SHELL" and ids[3] in (None, 0, ids[2]):
            ids.pop()
        t = []
        if kind == "ELEMENT_SHELL":
            for i in range(1, len(ids)+1):
                name = f"t{i}"
                t.append(data.get(name, section.get(name, section.get("t1"))))
        return dict(pid=pid, title=part.get("title", ""), ids=ids, t=t)

    def locate(side, obj):
        obj["p"] = [coord((left, right)[side], nid) for nid in obj["ids"]]
        return None not in obj["p"]

    for kind, eid in chain(left, (k for k in right if k not in left)):
        if kind not in KINDS:
            continue
        a, b = (expand(kind, deck.get((kind, eid), ({},))[0]) for deck in (left, right))
        old = element(0, kind, a) if a else None
        new = element(1, kind, b) if b else None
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
        if len(pool) >= limit:
            counts["omitted"] += 1
            continue
        if (old and not locate(0, old)) or (new and not locate(1, new)):
            counts["unresolved"] += 1
            continue
        pool.append(dict(kind=kind[8:].lower(), id=eid, flags=flags, old=old, new=new))
    counts["omitted"] += max(0, len(edited)+len(context)-limit)
    for nid in sorted(moved):
        if len(vectors) >= limit:
            break
        a, b = coord(left, nid), coord(right, nid)
        vectors.append(dict(id=nid, old=a, new=b, distance=dist(a, b)))
    counts["vectors omitted"] = len(moved)-len(vectors)
    if not (edited or context or moved or counts["unresolved"]):
        return None
    return dict(items=edited+context[:limit-len(edited)], vectors=vectors,
                warnings={k: v for k, v in counts.items() if v})


STYLE = """
#model{background:#101e32;color:#e2edf9;border-radius:12px;margin:16px 4px;overflow:hidden}
#model .bar{display:flex;align-items:center;flex-wrap:wrap;padding:10px 14px}
#model button,#model select{background:#203650;border:1px solid #455970;color:white;
max-width:100%;min-width:0;font:13px system-ui;padding:7px 10px;margin:3px;border-radius:5px}
#model button:hover{background:#38516c}#model h2{margin:0 auto 0 4px;font-size:16px}
#mesh{display:block;width:100%;height:clamp(310px,46vh,620px);touch-action:none;cursor:grab;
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
<div class="bar"><h2>3D comparison</h2>
<select id="version" aria-label="Geometry version"><option>Overlay</option><option>Baseline</option><option>Candidate</option></select>
<input id="partSearch" type="search" placeholder="Find PID or part name" aria-label="Find PID or part name" aria-controls="pid">
<select id="pid" aria-label="Part"><option value="">All parts</option></select>
<button id="home">Fit</button><button id="topview">Top</button><button id="sideview">Side</button>
<button id="bigger" aria-label="Zoom in">+</button><button id="smaller" aria-label="Zoom out">−</button>
<button id="full">Expand</button></div>
<div id="missing" hidden></div>
<canvas id="mesh" tabindex="0" aria-label="3D mesh. Use arrows to rotate and plus or minus to zoom."></canvas>
<div id="layers" class="bar"></div>
<div id="inspect" aria-live="polite">Select an element or a movement vector to inspect its IDs and values.</div>
<div id="hint">Drag to rotate · Shift + drag to pan · Scroll to zoom · Dashed outlines show previous positions. Distances use deck units.</div>
</div>
"""

SCRIPT = r"""
(()=>{
const $=id=>document.getElementById(id), scene=d.scene, canvas=$('mesh'), ctx=canvas.getContext('2d');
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
function filterParts(){
  const query=search.value.trim().toLowerCase(), previous=picker.value;
  const results=parts.filter(part=>part.index.includes(query));
  picker.length=1;
  picker.options[0].textContent=!query?'All parts':results.length?'All parts · '+results.length+(results.length===1?' match':' matches'):'No matching parts';
  const options=document.createDocumentFragment();
  for(const part of results)options.append(new Option(part.label,part.id));
  picker.append(options);
  picker.disabled=!results.length;
  if(previous && results.some(part=>String(part.id)===previous))picker.value=previous;
  if(previous!==picker.value)fit();
}
search.oninput=filterParts;
search.onkeydown=e=>{
  if(e.key==='Enter' && picker.length===2){picker.selectedIndex=1;fit()}
  if(e.key==='Escape'){e.preventDefault();search.value='';picker.selectedIndex=0;filterParts();fit()}
};
filterParts();
for(const [key,color] of Object.entries(colors)){
  const label=document.createElement('label'),box=document.createElement('input');
  box.type='checkbox';box.checked=true;box.style.accentColor=color;box.id='show-'+key;
  const count=key==='moved'?scene.vectors.length:scene.items.filter(e=>e.flags.includes(key)).length;
  box.onchange=()=>{box.checked?enabled.add(key):enabled.delete(key);clear();schedule()};
  label.style.color=color;label.append(box, ' '+(key==='moved'?'Moved nodes':key[0].toUpperCase()+key.slice(1))+' '+count);
  $('layers').append(label);
}
const issues=Object.entries(scene.warnings).map(([k,v])=>v+' '+k);
if(issues.length){$('missing').hidden=false;$('missing').textContent='Partial geometry · '+issues.join(' · ')}
const matches=s=>s&&(!$('pid').value||String(s.pid)===$('pid').value);
let nodes;
function fit(){
  const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x);
  nodes=new Set();
  function bound(p){p.forEach((v,i)=>{lo[i]=Math.min(lo[i],v);hi[i]=Math.max(hi[i],v)})}
  for(const e of scene.items) for(const s of [e.old,e.new]) if(matches(s)){
    s.p.forEach(bound);s.ids.forEach(i=>nodes.add(i));
  }
  for(const n of scene.vectors) if(!$('pid').value||nodes.has(n.id)){bound(n.old);bound(n.new)}
  center=lo.map((v,i)=>(v+hi[i])/2||0);
  extent=hi.map((v,i)=>Number.isFinite(v)?v-lo[i]:0);
  angle=.43;tilt=.55;zoom=1;dx=dy=0;clear();schedule()
}
function clear(){selected=null;$('inspect').textContent='Select an element or a movement vector to inspect its IDs and values.'}
function schedule(){if(!frame) frame=requestAnimationFrame(drawScene)}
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
  function append(e,s,color,ghost){
    if(!matches(s))return;
    const pts=s.p.map(project);
    const polygons=e.kind==='solid'?[[0,1,2,3],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]:[pts.map((_,i)=>i)];
    for(const idx of polygons){
      const p=idx.map(i=>pts[i]);
      (ghost?ghosts:faces).push({p,e,color,z:p.reduce((a,v)=>a+v[2],0)/p.length});
    }
  }
  for(const e of scene.items){
    const key=e.flags.find(f=>enabled.has(f));if(!key)continue;
    const s=mode==='Baseline'?e.old:mode==='Candidate'?e.new:e.new||e.old;
    append(e,s,colors[key],false);
    if(mode==='Overlay'&&e.old&&e.new&&e.flags.includes('modified'))append(e,e.old,'#cfdeee',true);
  }
  faces.sort((a,b)=>a.z-b.z);
  for(const f of faces.concat(ghosts)){
    const {p,e,color}=f,ghost=color==='#cfdeee',line=p.length===2;
    const path=new Path2D();path.moveTo(p[0][0],p[0][1]);
    for(const v of p.slice(1)) path.lineTo(v[0],v[1]);
    if(!line)path.closePath();
    ctx.setLineDash(ghost?[4,5]:[]);ctx.globalAlpha=ghost ? 0.52 : 1;
    if(!line&&!ghost){
      const a=p[0],b=p[1],c=p[2],u=b.map((v,i)=>v-a[i]),v=c.map((t,i)=>t-a[i]);
      u[2]*=scale;v[2]*=scale;
      const n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      const light=Math.abs((.3*n[0]-.6*n[1]+.74*n[2])/(Math.hypot(...n)||1));
      ctx.fillStyle=color;ctx.fill(path);ctx.fillStyle='rgba(4,17,32,'+(.38-.36*light)+')';ctx.fill(path);
    }
    ctx.lineWidth=selected===e?3:line?4:1;ctx.strokeStyle=selected===e?'white':line||ghost?color:'#142337';ctx.stroke(path);
    if(!ghost)targets.push({e,path,line});
  }
  ctx.setLineDash([]);ctx.globalAlpha=1;
  if(enabled.has('moved'))for(const e of scene.vectors){
    if($('pid').value&&!nodes.has(e.id))continue;
    const a=project(e.old),b=project(e.new),p=new Path2D();
    const end=mode==='Baseline'?a:b;
    if(mode==='Overlay'){p.moveTo(a[0],a[1]);p.lineTo(b[0],b[1]);p.moveTo(a[0]+3,a[1]);p.arc(a[0],a[1],3,0,7)}
    ctx.strokeStyle=selected===e?'white':colors.moved;ctx.lineWidth=2;ctx.stroke(p);
    const dot=new Path2D();dot.arc(end[0],end[1],selected===e?7:5,0,7);ctx.fillStyle=ctx.strokeStyle;ctx.fill(dot);
    targets.push({e,path:p,line:true},{e,path:dot,line:false});
  }
  ctx.font='bold 12px sans-serif';
  ['X','Y','Z'].forEach((s,i)=>{
    const a=rot(+(i===0),+(i===1),+(i===2)),x=46,y=h-45;
    ctx.strokeStyle=ctx.fillStyle=['#ff8791','#63e3a6','#71c1ff'][i];ctx.lineWidth=2;
    ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+a[0]*25,y+a[1]*25);ctx.stroke();
    ctx.fillText(s,x+a[0]*34-4,y+a[1]*34+4)
  });
  if(!targets.length){ctx.fillStyle='white';ctx.fillText('No visible geometry',w/2-52,h/2)}
}
function inspect(x,y){
  const r=canvas.width/canvas.clientWidth;ctx.lineWidth=10;
  const hit=targets.slice().reverse().find(t=>t.line?ctx.isPointInStroke(t.path,x*r,y*r):ctx.isPointInPath(t.path,x*r,y*r));
  clear();if(hit){
    const e=selected=hit.e;
    const desc=s=>!s?'absent':'PID '+s.pid+' '+s.title+' · nodes '+s.ids.join(', ')+(s.t.length?' · t ['+s.t.map(t=>t==null?'?':t).join(', ')+']':'');
    $('inspect').textContent=e.kind?e.kind.toUpperCase()+' '+e.id+' · '+e.flags.join(', ')+' | '+desc(e.old)+' → '+desc(e.new):
      'NODE '+e.id+' · ['+e.old+'] → ['+e.new+'] · distance '+Number(e.distance.toPrecision(6));
  }schedule()
}
canvas.onpointerdown=e=>{if(e.isTrusted)canvas.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY,pan:e.shiftKey||e.button===2,total:0}};
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onpointermove=e=>{
  if(!drag)return;
  const x=e.clientX-drag.x,y=e.clientY-drag.y;
  drag.total+=Math.abs(x)+Math.abs(y);drag.x=e.clientX;drag.y=e.clientY;
  if(drag.pan){dx+=x;dy+=y}else{angle+=x*.009;tilt+=y*.009}schedule()
};
canvas.onpointerup=e=>{if(drag&&drag.total<4)inspect(e.offsetX,e.offsetY);drag=null};
canvas.onpointercancel=()=>drag=null;
function magnify(f){zoom=Math.min(100,Math.max(.05,zoom*f));schedule()}
canvas.onwheel=e=>{e.preventDefault();magnify(e.deltaY<0?1.15:1/1.15)};
canvas.onkeydown=e=>{
  const keys={ArrowRight:[.1,0],ArrowLeft:[-.1,0],ArrowUp:[0,-.1],ArrowDown:[0,.1]};
  if(e.key==='+'||e.key==='-') magnify(e.key==='+'?1.2:1/1.2);
  if(keys[e.key]){e.preventDefault();angle+=keys[e.key][0];tilt+=keys[e.key][1];schedule()}
};
$('home').onclick=fit;$('pid').onchange=fit;$('version').onchange=()=>{clear();schedule()};
$('topview').onclick=()=>{angle=0;tilt=Math.PI/2;schedule()};
$('sideview').onclick=()=>{angle=0;tilt=0;schedule()};
$('bigger').onclick=()=>magnify(1.3);$('smaller').onclick=()=>magnify(1/1.3);
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('model').requestFullscreen();
if(!document.fullscreenEnabled)$('full').hidden=true;
window.addEventListener('resize',schedule);document.addEventListener('fullscreenchange',schedule);fit();
})();
"""
