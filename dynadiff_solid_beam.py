"""Initial shape screening for eight-slot solids and two-endpoint beams."""
from itertools import combinations, product
from math import atan2, degrees, dist, hypot, isfinite, sqrt

from dynadiff_mass import BRICK, cross, dot, sub
from dynadiff_quality import equal, scaled, summarize

DEFAULTS = dict(solid_aspect=5., solid_min_edge=None, min_jacobian=0.,
                min_volume=None, min_beam_length=None, min_orientation=0.)
EDGES = {
    "tet4": tuple(combinations(range(4),2)),
    "hex8": ((0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)),
    "wedge6": ((0,1),(1,2),(2,0),(3,4),(4,5),(5,3),(0,3),(1,4),(2,5)),
    "pyramid5": ((0,1),(1,2),(2,3),(3,0),(0,4),(1,4),(2,4),(3,4)),
}


def split_limits(overrides):
    extra = DEFAULTS.copy()
    shell = {}
    for k,v in overrides.items():
        if k not in extra:
            shell[k] = v
            continue
        if (type(v) not in (int,float) or not isfinite(v) or v < (1 if k == "solid_aspect" else 0)
                or (k == "min_jacobian" and v > 1) or (k == "min_orientation" and v > 90)):
            raise ValueError(f"invalid quality threshold {k}={v}")
        extra[k] = v
    return shell, extra


def topology(n):
    if len(set(n)) == 8:
        return "hex8"
    if len(set(n[:4])) == 4 and len(set(n[3:])) == 1:
        return "tet4"
    if len(set(n)) == 5 and len(set(n[4:])) == 1:
        return "pyramid5"
    if len(set(n)) == 6 and n[2] == n[3] and n[6] == n[7]:
        return "wedge6"
    return None


def gradients(r,s,t):
    return tuple(zip(*((x*(1+y*s)*(1+z*t)/8, y*(1+x*r)*(1+z*t)/8,
                        z*(1+x*r)*(1+y*s)/8) for x,y,z in BRICK)))


GAUSS = tuple(gradients(*p) for p in product((-1/sqrt(3),1/sqrt(3)),repeat=3))
CENTER = gradients(0,0,0)
CORNERS = tuple(gradients(*p) for p in BRICK)


def jacobian(u,v,w):
    det = dot(cross(u,v),w)
    lengths = [hypot(*e) for e in (u,v,w)]
    if not isfinite(det) or not all(map(isfinite,lengths)):
        raise ArithmeticError
    if not all(lengths):
        return det, 0.
    a,b,c = (scaled(e,s) for e,s in zip((u,v,w),lengths))
    return det, max(-1.,min(1.,dot(cross(a,b),c)))


def shape(points, kind):
    unique = points[:4] if kind=="tet4" else points[:5] if kind=="pyramid5" else points
    if kind == "wedge6":
        unique = [points[i] for i in (0,1,2,4,5,6)]
    edges = [dist(unique[i],unique[j]) for i,j in EDGES[kind]]
    short, long = min(edges),max(edges)
    if not isfinite(long):
        raise ArithmeticError
    if kind == "tet4":
        # Even corner permutations preserve signed orientation.
        samples = [jacobian(*(sub(points[j],points[i]) for j in others))
                   for i,*others in ((0,1,2,3),(1,0,3,2),(2,3,0,1),(3,2,1,0))]
        volume = samples[0][0]/6
    else:
        coords = tuple(zip(*(sub(p,points[0]) for p in points)))
        def sample(grad):
            return jacobian(*(tuple(dot(row,axis) for axis in coords) for row in grad))
        samples = [sample(g) for g in GAUSS]
        volume = sum(det for det,_ in samples)
        samples.append(sample(CENTER))
        # Collapsed reference edges have singular derivatives by construction.
        if kind == "hex8":
            samples.extend(sample(g) for g in CORNERS)
    if not all(isfinite(v) for pair in samples for v in pair) or not isfinite(volume):
        raise ArithmeticError
    return dict(solid_min_edge=short,solid_aspect=long/short if short else None,
                min_volume=volume,min_jacobian=min(v for _,v in samples))


def beam(points):
    axis = sub(points[1],points[0])
    length, angle = hypot(*axis), None
    if len(points)==3 and length:
        ref = sub(points[2],points[0])
        size = hypot(*ref)
        if not isfinite(size):
            raise ArithmeticError
        if size:
            u,v = scaled(axis,length),scaled(ref,size)
            sine = hypot(*cross(u,v))
            angle = 0. if sine <= 1e-12 else degrees(atan2(sine,abs(dot(u,v))))
        else:
            angle = 0.
    return dict(min_beam_length=length,min_orientation=angle)


def assess(deck,key,expand,limits):
    entry = deck.get(key)
    if not entry:
        return None
    data,source = entry
    solid = key[0]=="ELEMENT_SOLID"
    nodes = [data[f"n{i}"] for i in range(1,9 if solid else 3)]
    if not solid and data.get("n3"):
        nodes.append(data["n3"])
    kind = topology(nodes) if solid else "beam"
    result = dict(pid=data["pid"],source=source,nodes=nodes,shape=kind,error=None,
                  failed=[],values=None,weld=bool(data.get("weld_mid")))
    if not kind:
        result["error"] = "unsupported repeated-node solid"
        return result
    points = []
    for nid in nodes:
        record = deck.get(("NODE",nid))
        if not record:
            result["error"] = f"missing node {nid}"
            return result
        node = expand("NODE",record[0])
        points.append(tuple(node[c] for c in "xyz"))
    try:
        values = shape(points,kind) if solid else beam(points)
        if any(v is not None and not isfinite(v) for v in values.values()):
            raise ArithmeticError
    except ArithmeticError:
        result["error"] = "coordinate range overflow"
        return result
    result["values"] = values
    for name,value in values.items():
        if value is None:
            continue
        threshold = limits[name]
        if name != "solid_aspect" and value <= 0:
            result["failed"].append(name)
        elif threshold is not None and not equal(value,threshold,name):
            if (value > threshold if name=="solid_aspect" else value < threshold):
                result["failed"].append(name)
    return result


def compare_families(left,right,expand,limits,limit):
    result = {}
    for label,kind,names in (
        ("solids","ELEMENT_SOLID",("solid_aspect","solid_min_edge","min_volume","min_jacobian")),
        ("beams","ELEMENT_BEAM",("min_beam_length","min_orientation")),
    ):
        bounds = {k:limits[k] for k in names}
        def evaluate(key):
            a = assess(left,key,expand,bounds)
            if left.get(key) == right.get(key) and a and all(
                    left.get(("NODE",n)) == right.get(("NODE",n)) for n in a["nodes"]):
                return a,a
            return a,assess(right,key,expand,bounds)
        neutral = {k for k in names if bounds[k] is None}
        result[label] = summarize(left,right,kind,evaluate,bounds,limit,
                                  set(names)-{"solid_aspect"},neutral)
    return result
