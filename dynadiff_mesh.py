"""DGM1 offline mesh transport. Little-endian, zero-based table references."""
from base64 import b64encode
from math import nan
from struct import Struct

NODE = Struct("<qddd")        # signed NID, XYZ in deck units
ITEM = Struct("<qBBB")        # signed EID, kind, flags, revision mask
SIDE = Struct("<IIB")         # part index, thickness index, corner count
VECTOR = Struct("<IId")       # baseline index, candidate index, distance
KINDS = ("shell", "beam", "solid")
FLAGS = ("thickness", "modified", "added", "removed", "context")
INDICES = {n: Struct(f"<{n}I") for n in (2, 3, 4, 8)}


def encode_scene(scene):
    """Return small JSON metadata and one base64 block for a single-file report."""
    nodes, parts, thickness = {}, {}, {(): 0}
    xyz, records = bytearray(), bytearray()

    def identifier(value):
        if not -(1 << 63) <= value < (1 << 63):
            raise ValueError("binary preview needs signed 64-bit node and element IDs, use --no-3d")
        return value

    def node(nid, point):
        key = (nid, *point)
        idx = nodes.setdefault(key, len(nodes))
        if idx * NODE.size == len(xyz):
            xyz.extend(NODE.pack(identifier(nid), *point))
        return idx

    def side(s):
        part = (s["pid"], s["file"], s["title"])
        pid = parts.setdefault(part, len(parts))
        tid = thickness.setdefault(tuple(s["t"]), len(thickness))
        n = len(s["ids"])
        records.extend(SIDE.pack(pid, tid, n))
        records.extend(INDICES[n].pack(*(node(i, p) for i, p in zip(s["ids"], s["p"]))))

    for item in scene["items"]:
        a, b = item["old"], item["new"]
        # Mask 4 represents two identical sides with a single stored record.
        mask = 4 if a == b else int(bool(a)) + 2 * int(bool(b))
        flags = sum(1 << FLAGS.index(flag) for flag in item["flags"])
        records.extend(ITEM.pack(identifier(item["id"]), KINDS.index(item["kind"]), flags, mask))
        if a:
            side(a)
        if mask & 2:
            side(b)

    for v in scene["vectors"]:
        records.extend(VECTOR.pack(node(v["id"], v["old"]), node(v["id"], v["new"]), v["distance"]))

    data = bytearray(Struct("<4sIIII").pack(b"DGM1", len(nodes), len(thickness),
                                           len(scene["items"]), len(scene["vectors"])))
    data.extend(xyz)
    for values in thickness:
        data.append(len(values))
        data.extend(Struct(f"<{len(values)}d").pack(*(nan if t is None else t for t in values)))
    data.extend(records)
    metadata = dict(parts=list(parts), warnings=scene["warnings"])
    if "locations" in scene:
        metadata["locations"] = scene["locations"]
    return metadata, b64encode(data).decode("ascii")


DECODER = r"""
function decodeMesh(metadata,tag){
  const text=tag.textContent;
  tag.remove();
  const bytes=new Uint8Array(text.length/4*3-(text.endsWith('==')?2:text.endsWith('=')?1:0));
  for(let i=0,j=0;i<text.length;i+=65536){
    const block=atob(text.slice(i,i+65536));
    for(let k=0;k<block.length;k++)bytes[j++]=block.charCodeAt(k);
  }
  const view=new DataView(bytes.buffer);
  let cursor=0;
  function u8(){return view.getUint8(cursor++)}
  function u32(){const n=view.getUint32(cursor,true);cursor+=4;return n}
  function real(){const n=view.getFloat64(cursor,true);cursor+=8;return n}
  function id(){
    const lo=u32(),hi=u32()|0,value=hi*4294967296+lo;
    return Number.isSafeInteger(value)?value:String(view.getBigInt64(cursor-8,true));
  }
  if(String.fromCharCode(u8(),u8(),u8(),u8())!=='DGM1')throw Error('Unsupported mesh format');
  const count=u32(),nt=u32(),ne=u32(),nv=u32();
  const points=[],ids=[],thickness=[],items=[],vectors=[];
  for(let i=0;i<count;i++){
    ids.push(id());points.push([real(),real(),real()]);
  }
  for(let i=0;i<nt;i++){
    const n=u8(),ts=[];
    for(let j=0;j<n;j++){const t=real();ts.push(Number.isNaN(t)?null:t)}
    thickness.push(ts);
  }
  function side(){
    const [pid,file,title]=metadata.parts[u32()],t=thickness[u32()],n=u8();
    const p=[],nodes=[];
    for(let j=0;j<n;j++){const k=u32();p.push(points[k]);nodes.push(ids[k])}
    return {pid,file,title,t,p,ids:nodes};
  }
  const kinds=['shell','beam','solid'],labels=['thickness','modified','added','removed','context'];
  for(let i=0;i<ne;i++){
    const eid=id(),kind=kinds[u8()],bits=u8(),mask=u8();
    const old=mask===2?null:side(),now=mask===4?old:mask&2?side():null;
    items.push({id:eid,kind,flags:labels.filter((_,j)=>bits&(1<<j)),old,new:now});
  }
  for(let i=0;i<nv;i++){
    const a=u32(),b=u32();
    vectors.push({id:ids[a],old:points[a],new:points[b],distance:real()});
  }
  if(cursor!==bytes.length)throw Error('Inconsistent mesh size');
  return {items,vectors,warnings:metadata.warnings};
}
"""
