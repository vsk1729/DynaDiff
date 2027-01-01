"""Initial shell geometry screening independent of solver contact definitions."""
from collections import Counter
from dataclasses import dataclass
from heapq import nsmallest
from itertools import chain, combinations
from math import hypot, isfinite, ulp

from dynadiff_connectivity import point, tree, triangle_distance
from dynadiff_mass import cross, dot, sub
from dynadiff_match import corners
from dynadiff_quality import metrics

PRIORITY = ("new", "worsened", "added", "unassessed", "persistent", "improved", "resolved", "removed")


def edges(t):
    a,b,c = t
    return ((a,b), (b,c), (c,a))


def pierces(p, q, t):
    """Intersect segment with triangle plane, then check all three half spaces."""
    a,b,c = t
    normal = cross(sub(b,a), sub(c,a))
    x,y = dot(normal, sub(p,a)), dot(normal, sub(q,a))
    if (x > 0 and y > 0) or (x < 0 and y < 0) or x == y:
        return False
    hit = tuple(u+(v-u)*(x/(x-y)) for u,v in zip(p,q))
    return all(dot(cross(sub(v,u), sub(hit,u)), normal) >= 0 for u,v in edges(t))


def triangle_gap(a,b):
    """Interior piercings, vertex-face minima and interior edge-edge minima."""
    for source,target in ((a,b),(b,a)):
        if any(pierces(p,q,target) for p,q in edges(source)):
            return 0.
    best = min(triangle_distance(p,*target) for source,target in ((a,b),(b,a)) for p in source)
    if best == 0:
        return 0.
    for p,q in edges(a):
        u = sub(q,p)
        for r,s in edges(b):
            v,w = sub(s,r),sub(r,p)
            normal = cross(u,v)
            denom = dot(normal,normal)
            if not denom:
                continue  # Parallel edge minima include an endpoint.
            i = dot(cross(w,v),normal)
            j = dot(cross(w,u),normal)
            if 0 <= i <= denom and 0 <= j <= denom:
                best = min(best, abs(dot(w,normal))/hypot(*normal))
    return best


def thickness(deck, data, n):
    part = deck.get(("PART",data["pid"]),deck.get(("PART_CONTACT",data["pid"]),({},)))[0]
    sec = deck.get(("SECTION_SHELL",part.get("secid")),({},))[0]
    if sec.get("nloc") or sec.get("icomp") or sec.get("elform") in (12,13,14,15):
        return None
    values = [data.get(k, sec.get(k,sec.get("t1"))) for k in (f"t{i}" for i in range(1,n+1))]
    t = values[0]
    if isinstance(t,(int,float)) and isfinite(t) and t > 0 and all(v == t for v in values):
        return t


@dataclass(slots=True)
class Face:
    eid: int
    pid: int
    nodes: tuple
    triangles: tuple
    t: float | None
    eps: float
    bounds: tuple


def inventory(deck, expand, clearance):
    faces, invalid = {}, {}
    for (kind,eid),(raw,_) in deck.items():
        if kind != "ELEMENT_SHELL":
            continue
        data = expand(kind,raw)
        ids = tuple(corners(kind,data))
        pts = [point(deck,i,expand) if i else None for i in ids]
        if (any(data.get(f"n{i}") for i in range(5,9)) or len(pts) not in (3,4)
                or None in pts or metrics(pts)[1]):
            invalid[eid] = "Missing node, invalid or unsupported shell"
            continue
        t = thickness(deck,data,len(ids))
        eps = 32*max(ulp(x) for p in pts for x in p)
        pad = (clearance if clearance is not None else t or 0.)/2 + eps
        bounds = tuple((min(axis)-pad,max(axis)+pad) for axis in zip(*pts))
        triangles = tuple((pts[0],pts[i],pts[i+1]) for i in range(1,len(pts)-1))
        faces[eid] = Face(eid,data["pid"],ids,triangles,t,eps,bounds)
    return faces,invalid


def overlap(a,b):
    return all(lo <= high and low <= hi for (lo,hi),(low,high) in zip(a,b))


def candidates(left,right):
    """Walk two bounding-box trees, visiting each unordered pair once."""
    if not overlap(left[0],right[0]):
        return
    if left is right:
        if left[2]:
            a,b = left[2]
            yield from candidates(a,a)
            yield from candidates(a,b)
            yield from candidates(b,b)
            return
        pairs = combinations(left[1],2)
    elif left[2] or right[2]:
        if not left[2]:
            left,right = right,left
        for child in left[2]:
            yield from candidates(child,right)
        return
    else:
        pairs = ((x,y) for x in left[1] for y in right[1])
    for (a,i),(b,j) in pairs:
        if overlap(a,b):
            yield (i,j) if i < j else (j,i)


def eligible(a,b,self_contact):
    return (self_contact or a.pid != b.pid) and not any(i in b.nodes for i in a.nodes)


def measure(a,b,clearance):
    gap = min(triangle_gap(x,y) for x in a.triangles for y in b.triangles)
    if not isfinite(gap):
        raise ValueError("unsupported coordinate magnitude in shell gap search")
    required = clearance
    if required is None and a.t is not None and b.t is not None:
        required = a.t/2+b.t/2
    eps = max(a.eps,b.eps)
    deficit = None if required is None else max(0.,required-gap)
    if gap <= eps:
        kind = "intersection/touch"
    elif required is None:
        kind = "unknown clearance"
    elif deficit > max(eps,32*ulp(required)):
        kind = "penetration"
    else:
        kind = "clear"
    return dict(kind=kind,pids=[a.pid,b.pid],thickness=[a.t,b.t],gap=gap,
                required=required,deficit=deficit)


def scan(inv, clearance, self_contact):
    faces,invalid = inv
    conflicts, checks = {},0
    if faces:
        index = tree([(f.bounds,i) for i,f in faces.items()])
        for i,j in candidates(index,index):
            a,b = faces[i],faces[j]
            if not eligible(a,b,self_contact):
                continue
            checks += 1
            item = measure(a,b,clearance)
            if item["kind"] in ("penetration","intersection/touch"):
                conflicts[i,j] = item
    audit = dict(shells=len(faces)+len(invalid),invalid=len(invalid),tested=checks,
                 unknown_thickness=sum(f.t is None for f in faces.values()),
                 conflicts=len(conflicts),invalid_examples=sorted(invalid)[:20])
    return conflicts,audit


def counterpart(inv,key,clearance,self_contact):
    faces,invalid = inv
    if any(i in invalid for i in key):
        return dict(kind="invalid shell")
    if any(i not in faces for i in key):
        return dict(kind="absent")
    a,b = (faces[i] for i in key)
    if not eligible(a,b,self_contact):
        return dict(kind="excluded pair",pids=[a.pid,b.pid])
    return measure(a,b,clearance)


def classify(a,b):
    kinds = a["kind"],b["kind"]
    if "absent" in kinds:
        return "added" if kinds[0] == "absent" else "removed"
    if any(k in ("invalid shell","unknown clearance","excluded pair") for k in kinds):
        return "unassessed"
    if "clear" in kinds:
        return "new" if kinds[0] == "clear" else "resolved"
    if kinds[0] != kinds[1]:
        return "worsened" if kinds[1] == "intersection/touch" else "improved"
    x,y = a["deficit"],b["deficit"]
    if x is None or y is None:
        return "persistent"
    if abs(x-y) <= 32*max(ulp(a["required"]),ulp(b["required"])):
        return "persistent"
    return "worsened" if y > x else "improved"


def compare_penetration(left,right,expand,clearance,self_contact,limit):
    if clearance is not None and (type(clearance) not in (float,int) or not isfinite(clearance) or clearance < 0):
        raise ValueError("clearance must be finite and nonnegative")
    if type(limit) is not int or limit < 0:
        raise ValueError("penetration limit must be a nonnegative integer")
    old,new = (inventory(deck,expand,clearance) for deck in (left,right))
    before,audit_a = scan(old,clearance,self_contact)
    after,audit_b = scan(new,clearance,self_contact)
    counts = Counter()

    def rows():
        for key in chain(before, (k for k in after if k not in before)):
            a = before.get(key) or counterpart(old,key,clearance,self_contact)
            b = after.get(key) or counterpart(new,key,clearance,self_contact)
            status = classify(a,b)
            counts[status] += 1
            yield dict(eids=key,status=status,baseline=a,candidate=b)

    def rank(r):
        side = r["candidate"] if r["status"] not in ("resolved","removed") else r["baseline"]
        return (PRIORITY.index(r["status"]),side["kind"] != "intersection/touch",
                -(side.get("deficit") or 0.),r["eids"])

    records = nsmallest(limit,rows(),key=rank) if limit else sorted(rows(),key=rank)
    return dict(clearance=clearance,self_contact=self_contact,limit=limit,counts=dict(counts),
                baseline=audit_a,candidate=audit_b,records=records,omitted=sum(counts.values())-len(records))


def print_penetration(report):
    print("Initial shell conflicts · geometric screen",report["counts"])
    for name in ("baseline","candidate"):
        s = report[name]
        print(f"  {name}: {s['conflicts']} conflicts, {s['invalid']} invalid, "
              f"{s['unknown_thickness']} without usable uniform thickness")
    for r in report["records"][:20]:
        print(f"  {r['status']} EIDs {r['eids']}", *(f"{s['kind']} gap={s.get('gap')} deficit={s.get('deficit')}"
              for s in (r["baseline"],r["candidate"])))
