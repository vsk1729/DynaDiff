"""Advisory part registration using proper rotations and two-sided geometry checks."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from math import acos, degrees, dist, fsum, hypot, isfinite, sqrt

from dynadiff_connectivity import nearest, point, tree
from dynadiff_impact import MESH
from dynadiff_mass import cross, dot, sub
from dynadiff_match import corners, spatial_matches
from dynadiff_quality import metrics, scaled


def center(points):
    return tuple(fsum(axis)/len(points) for axis in zip(*points))


def frames(points, origin, radius, tol):
    """Keep tied extreme directions so symmetric parts cannot win by ID order."""
    result = []
    for p in points:
        length = dist(origin, p)
        if length < radius-2*tol:
            continue
        x = scaled(sub(p, origin), length)
        normals = [cross(x, sub(q, origin)) for q in points]
        height = max(hypot(*v) for v in normals)
        if height <= max(2*tol, radius*1e-12):
            raise ValueError("Collinear or poorly resolved anchors")
        for v in normals:
            if hypot(*v) >= height-2*tol:
                z = scaled(v, hypot(*v))
                # Collinear samples on a straight boundary can define the same basis.
                if any(dist(x, u) < 1e-12 and dist(z, w) < 1e-12 for u,_,w in result):
                    continue
                result.append((x, cross(z, x), z))
                if len(result) > 32:
                    raise ValueError("Too many tied orientations")
    return result


def describe(deck, expand, cells, tol):
    nodes, triangles, areas = {}, [], []
    shell = all(k == "ELEMENT_SHELL" for k, _ in cells)
    for kind, ids in cells:
        for nid in ids:
            if nid not in nodes:
                p = point(deck, nid, expand) if nid else None
                if p is None or not all(map(isfinite, p)):
                    raise ValueError("Missing or invalid node")
                nodes[nid] = p
        if kind == "ELEMENT_SHELL":
            pts = [nodes[i] for i in ids]
            if len(pts) not in (3, 4) or metrics(pts)[1]:
                raise ValueError("Invalid or unsupported shell")
            if shell:
                for i in range(1, len(pts)-1):
                    a, b, c = pts[0], pts[i], pts[i+1]
                    triangles.append((a,b,c))
                    areas.append(hypot(*cross(sub(b,a), sub(c,a)))/2)
    if len(set(nodes.values())) != len(nodes):
        raise ValueError("Coincident nodes")
    area = fsum(areas)
    if shell:
        if not area or not isfinite(area):
            raise ValueError("Invalid shell area")
        centers = [center(t) for t in triangles]
        origin = tuple(fsum((w/area)*c[i] for w,c in zip(areas, centers)) for i in range(3))
    else:
        origin = center(nodes.values())
    radius = max(dist(origin, p) for p in nodes.values())
    if not isfinite(radius) or radius <= 2*tol:
        raise ValueError("Part too small for tolerance")
    return dict(nodes=nodes, cells=cells, origin=origin, area=area, radius=radius,
                frames=frames(nodes.values(), origin, radius, tol), triangles=triangles)


def inventory(deck, expand, tol):
    groups, parts, issues = defaultdict(list), {}, {}
    for (kind, eid), (raw, _) in deck.items():
        if kind in MESH:
            data = expand(kind, raw)
            groups[data["pid"]].append((kind, tuple(corners(kind, data))))
    for pid, cells in sorted(groups.items()):
        if ("PART", pid) not in deck:
            issues[pid] = "Missing standard PART"
            continue
        try:
            parts[pid] = describe(deck, expand, cells, tol)
        except ValueError as exc:
            issues[pid] = str(exc)
    return parts, issues


def transform(matrix, offset, p):
    return tuple(dot(row, p)+v for row,v in zip(matrix, offset))


def samples(triangles):
    for a,b,c in triangles:
        yield center((a,b,c))
        yield center((a,b))
        yield center((b,c))
        yield center((c,a))


def gaps(points, triangles, tol):
    faces = [(tuple((min(axis),max(axis)) for axis in zip(*t)), t, i, None, ())
             for i,t in enumerate(triangles)]
    index = tree(faces)
    result = []
    for p in points:
        gap = nearest(index, p)["gap"]
        if gap > tol:
            return None
        result.append(gap)
    return result


def connectivity(cells, mapping):
    return Counter((kind, tuple(sorted(mapping[i] for i in ids))) for kind,ids in cells)


def verify(a, b, matrix, offset, tol):
    moved = {i: transform(matrix, offset, p) for i,p in a["nodes"].items()}
    target = b["nodes"]
    if len(moved) == len(target) and len(a["cells"]) == len(b["cells"]):
        pairs = spatial_matches(moved, target, tol)[0]
        if (len(pairs) == len(moved) and
                connectivity(a["cells"], pairs) == connectivity(b["cells"], {i:i for i in target})):
            return "rigid", [dist(p, target[pairs[i]]) for i,p in moved.items()]
    if not a["area"] or not b["area"]:
        return None
    triangles = [tuple(transform(matrix, offset, p) for p in t) for t in a["triangles"]]
    forward = gaps([*moved.values(), *samples(triangles)], b["triangles"], tol)
    if forward:
        reverse = gaps([*target.values(), *samples(b["triangles"])], triangles, tol)
        if reverse:
            return "remesh candidate", forward+reverse


def fit(a, b, tol):
    if bool(a["area"]) != bool(b["area"]):
        return []
    if abs(a["area"]-b["area"]) > 0.01*max(a["area"], b["area"]):
        return []
    # Fix one source basis. Each possible corresponding target basis gives one rotation.
    columns = list(zip(*a["frames"][0]))
    fits = []
    for frame in b["frames"]:
        matrix = tuple(tuple(dot(row, col) for col in columns) for row in zip(*frame))
        offset = sub(b["origin"], tuple(dot(row, a["origin"]) for row in matrix))
        result = verify(a, b, matrix, offset, tol)
        if result:
            status, errors = result
            cosine = (sum(matrix[i][i] for i in range(3))-1)/2
            fits.append(dict(status=status, rotation=matrix, translation=offset,
                             degrees=degrees(acos(min(1, max(-1, cosine)))), samples=len(errors),
                             maximum=max(errors), rms=sqrt(fsum(e*e for e in errors)/len(errors))))
            if len(fits) == 2:
                break
    return fits


def align_parts(left, right, expand, tol):
    if type(tol) not in (float, int) or not isfinite(tol) or tol <= 0:
        raise ValueError("alignment tolerance must be positive and finite")
    old, issues_a = inventory(left, expand, tol)
    new, issues_b = inventory(right, expand, tol)
    index = sorted((part["radius"], pid) for pid,part in new.items())
    radii = [r for r,_ in index]
    forward, reverse = defaultdict(dict), defaultdict(list)
    for i,a in old.items():
        lo = bisect_left(radii, a["radius"]-2*tol)
        hi = bisect_right(radii, a["radius"]+2*tol)
        for _,j in index[lo:hi]:
            fits = fit(a, new[j], tol)
            if fits:
                forward[i][j] = fits
                reverse[j].append(i)
    records, paired = [], set()
    for side, (parts, issues, links) in enumerate(((old, issues_a, forward), (new, issues_b, reverse))):
        for pid in sorted(parts.keys() | issues.keys()):
            if side and pid in paired:
                continue
            ids = sorted(links[pid])
            row = dict(baseline=None if side else pid, candidate=pid if side else None, alternatives=ids)
            if pid in issues:
                row.update(status="unresolved", reason=issues[pid])
            elif not ids:
                row.update(status="unmatched", reason="No verified fit")
            elif (side or len(ids) != 1 or len(reverse[ids[0]]) != 1
                  or len(forward[pid][ids[0]]) != 1):
                row.update(status="ambiguous", reason="Multiple parts or orientations fit")
            else:
                j = ids[0]
                paired.add(j)
                row.update(links[pid][j][0], candidate=j, alternatives=[])
                row["elements"] = [len(old[pid]["cells"]), len(new[j]["cells"])]
                row["nodes"] = [len(old[pid]["nodes"]), len(new[j]["nodes"])]
                row["areas"] = [old[pid]["area"] or None, new[j]["area"] or None]
                x, y = left["PART",pid][0], right["PART",j][0]
                row["edits"] = {k:[x.get(k),y.get(k)] for k in sorted(x.keys() | y.keys())
                                if x.get(k) != y.get(k)}
            records.append(row)
    return dict(tolerance=tol, counts=dict(Counter(r["status"] for r in records)), records=records)


def print_alignment(report):
    print("Part alignment · advisory geometry review")
    for r in report["records"]:
        detail = (f"{r['degrees']:.6g} degrees, translation {r['translation']}, max gap {r['maximum']:.6g}"
                  if "rotation" in r else f"{r['reason']} {r['alternatives']}")
        print(f"  PID {r['baseline']} -> {r['candidate']}  {r['status']}  {detail}")
