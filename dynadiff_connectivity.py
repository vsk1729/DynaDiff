"""Nearest explicit tied surface candidates, independent of solver contact search."""
from collections import Counter, defaultdict
from math import dist, hypot, inf, isclose, isfinite

from dynadiff_mass import cross, dot, sub
from dynadiff_quality import metrics


def segment_distance(p, a, b):
    edge = sub(b, a)
    t = min(1., max(0., dot(sub(p, a), edge) / dot(edge, edge)))
    return hypot(*(x - t*y for x, y in zip(sub(p, a), edge)))


def triangle_distance(p, a, b, c):
    """Perpendicular distance inside the triangle, nearest edge elsewhere."""
    normal = cross(sub(b, a), sub(c, a))
    edges = ((a,b), (b,c), (c,a))
    if all(dot(cross(sub(y,x), sub(p,x)), normal) >= 0 for x,y in edges):
        return abs(dot(normal, sub(p,a))) / hypot(*normal)
    return min(segment_distance(p,x,y) for x,y in edges)


def tree(faces):
    """Median split along the widest bounding box axis."""
    bounds = tuple((min(f[0][i][0] for f in faces), max(f[0][i][1] for f in faces)) for i in range(3))
    if len(faces) <= 8:
        return bounds, faces, None
    axis = max(range(3), key=lambda i: bounds[i][1]-bounds[i][0])
    faces.sort(key=lambda f: sum(f[0][axis]))
    half = len(faces)//2
    return bounds, None, (tree(faces[:half]), tree(faces[half:]))


def nearest(index, point):
    best, hits = inf, []

    def bound(branch):
        return hypot(*(max(lo-x, x-hi, 0.) for x,(lo,hi) in zip(point, branch[0])))

    def walk(branch):
        nonlocal best, hits
        lower = bound(branch)
        if lower > best and not isclose(lower, best, rel_tol=1e-12):
            return
        if branch[2]:
            for child in sorted(branch[2], key=bound):
                walk(child)
            return
        for _, points, eid, pid, nodes in branch[1]:
            gap = triangle_distance(point, *points[:3])
            if len(points) == 4:
                gap = min(gap, triangle_distance(point, points[0], points[2], points[3]))
            if not isfinite(gap):
                raise ValueError("unsupported coordinate magnitude in tie search")
            if gap < best and not isclose(gap, best, rel_tol=1e-12):
                hits = []
            if gap < best or isclose(gap, best, rel_tol=1e-12):
                best = min(best, gap)
                hits.append((eid,pid,nodes))

    walk(index)
    hits.sort()
    return dict(gap=best, eid=hits[0][0], nodes=list(hits[0][2]), matches=len(hits),
                pids=sorted({pid for _,pid,_ in hits if pid is not None}))


def point(deck, nid, expand):
    node = deck.get(("NODE",nid))
    if node:
        data = expand("NODE",node[0])
        return tuple(data[k] for k in "xyz")


def surface(deck, expand, domain, members, shells):
    faces, invalid = [], 0
    if domain == "segment":
        targets = ((None, None, face) for face in sorted(members))
    else:
        ids = sorted(members) if domain == "shell" else (eid for pid in sorted(members) for eid in shells[pid])

        def shell_faces():
            for eid in ids:
                data = expand("ELEMENT_SHELL", deck["ELEMENT_SHELL",eid][0])
                nodes = tuple(data.get(k) for k in ("n1","n2","n3","n4"))
                if nodes[-1] in (None,0,nodes[2]):
                    nodes = nodes[:3]
                yield eid, data["pid"], nodes
        targets = shell_faces()
    for eid, pid, nodes in targets:
        coords = tuple(point(deck,n,expand) for n in nodes)
        if None in coords or metrics(coords)[1]:
            invalid += 1
            continue
        bounds = tuple((min(axis),max(axis)) for axis in zip(*coords))
        faces.append((bounds,coords,eid,pid,nodes))
    return (tree(faces) if faces else None), invalid


def tied(kind):
    return kind.startswith("CONTACT_") and ("_TIED" in kind or "_SPOTWELD" in kind)


def snapshot(deck, expand, welds, side, limit, interfaces):
    contacts = {key:value for key,value in interfaces.items() if tied(key[0])}
    if not contacts:
        return {}, {}
    targets, by_pid, weld_nodes = set(), defaultdict(set), defaultdict(list)
    for row in welds:
        data = row[side]
        if data:
            for nid, hosts in zip(data["nodes"],data["hosts"]):
                weld_nodes[nid].append(dict(kind=row["kind"], id=row["id"], hosts=hosts))
                if data["pid"]:
                    by_pid[data["pid"]].add(nid)
    for meta, groups in contacts.values():
        if meta["sides"].get("B",{}).get("domain") == "PID":
            targets.update(groups.get("B") or ())
    shells = defaultdict(list)
    if targets:
        for (kind,eid),(raw,_) in deck.items():
            if kind == "ELEMENT_SHELL":
                pid = expand(kind,raw)["pid"]
                if pid in targets:
                    shells[pid].append(eid)
    cache, rows, scope = {}, {}, {}
    for key,(meta,groups) in contacts.items():
        sides = meta["sides"]
        info = scope[key] = dict(source=meta["source"], warnings=list(meta["issues"]), assessed=False)
        if not key[0].startswith(("CONTACT_TIED_NODES_TO_SURFACE", "CONTACT_TIED_SURFACE_TO_SURFACE",
                                  "CONTACT_TIED_SHELL_EDGE_TO_SURFACE","CONTACT_SPOTWELD")):
            info["warnings"].append("Unsupported tied formulation")
            continue
        if any(note != "Matched by occurrence" for note in meta["issues"]):
            continue
        a,b = sides["A"], sides.get("B")
        if not b or b["domain"] not in ("shell","segment","PID"):
            info["warnings"].append("Expected explicit B shell, segment or part surface")
            continue
        if a["domain"] == "node":
            nodes = groups["A"]
        elif a["domain"] == "PID":
            nodes = {n for pid in groups["A"] for n in by_pid[pid]}
            info["warnings"].append("A parts restricted to recognized weld element nodes")
            if not nodes:
                continue
        else:
            info["warnings"].append("Expected A node set or weld parts")
            continue
        if b["domain"] == "PID" and any(not shells[p] for p in groups["B"]):
            info["warnings"].append("B part without parsed shells")
            continue
        target = b["group"], b["id"]
        if target not in cache:
            cache[target] = surface(deck, expand, b["domain"], groups["B"], shells)
        index, invalid = cache[target]
        if not index or invalid:
            info["warnings"].append(f"Incomplete B surface · {invalid} invalid faces")
            continue
        info.update(assessed=True, count=len(nodes))
        for nid in nodes:
            pos = point(deck,nid,expand)
            if not pos:
                info["warnings"].append(f"Missing source node {nid}")
                info["assessed"] = False
                continue
            hit = nearest(index, pos)
            hit.update(welds=weld_nodes.get(nid,[]), over_limit=limit is not None and hit["gap"] > limit,
                       target=b["id"], domain=b["group"])
            rows[key,nid] = hit
    return rows, scope


def endpoints(welds, old_rows, new_rows, incomplete):
    """Combine direct and declared evidence by weld ID and node across all ties."""
    def index(rows):
        by_node = defaultdict(list)
        for (key,nid), hit in rows.items():
            if hit["welds"]:
                by_node[nid].append((key, hit))
        return by_node

    def evidence(entry, ties, nid):
        if not entry or nid not in entry["nodes"]:
            return None
        hosts = entry["hosts"][entry["nodes"].index(nid)]
        candidates = ties.get(nid, ())
        return dict(hosts=hosts, ties=len(candidates),
                    within=sum(not hit["over_limit"] for _,hit in candidates),
                    pids=sorted({pid for _,hit in candidates for pid in hit["pids"]}),
                    missing=nid in entry["missing"])

    old, new = index(old_rows), index(new_rows)
    counts, records = Counter(), []
    for row in welds:
        for nid in sorted({n for side in ("baseline","candidate") for n in (row[side] or {}).get("nodes",[])}):
            x = evidence(row["baseline"],old,nid)
            y = evidence(row["candidate"],new,nid)
            if x == y:
                continue
            if not y:
                status = "endpoint removed"
            elif not x:
                status = "endpoint added"
            elif y["missing"]:
                status = "missing node"
            elif not y["hosts"] and not y["ties"] and (x["hosts"] or x["ties"]):
                status = "coverage incomplete" if incomplete else "lost all candidates"
            elif not y["hosts"] and y["ties"] and not y["within"]:
                status = "outside gap limit"
            else:
                status = "evidence changed"
            counts[status] += 1
            records.append(dict(kind=row["kind"],id=row["id"],node=nid,status=status,
                                baseline=x,candidate=y))
    records.sort(key=lambda r:r["status"] not in ("lost all candidates","missing node","outside gap limit"))
    return dict(counts=dict(counts),details=len(records),records=records)


def compare_connectivity(left,right,expand,welds,limit,detail_limit,inventories):
    if limit is not None and (type(limit) not in (float,int) or not isfinite(limit) or limit < 0):
        raise ValueError("tie gap must be finite and nonnegative")
    if type(detail_limit) is not int or detail_limit < 0:
        raise ValueError("connectivity limit must be a nonnegative integer")
    a, old = snapshot(left,expand,welds,"baseline",limit,inventories[0][0])
    b, new = snapshot(right,expand,welds,"candidate",limit,inventories[1][0])
    contacts, records, counts = [], [], Counter()
    for key in sorted(old.keys() | new.keys(), key=lambda k:(k[0],str(k[1]))):
        contacts.append(dict(kind=key[0], id=key[1], baseline=old.get(key), candidate=new.get(key)))
    for key,nid in sorted(a.keys() | b.keys(), key=lambda k:(k[0][0],str(k[0][1]),k[1])):
        x,y = a.get((key,nid)), b.get((key,nid))
        reasons = []
        if any(key in s and not s[key]["assessed"] for s in (old,new)):
            status = "unresolved"
        elif not x or not y:
            status = "added" if y else "removed"
        else:
            if any(x[k] != y[k] for k in ("eid","nodes","pids","target","domain")):
                reasons.append("target changed")
            if x["welds"] != y["welds"]:
                reasons.append("weld or direct host changed")
            if x["matches"] != y["matches"]:
                reasons.append("multiplicity changed")
            if not isclose(x["gap"],y["gap"],rel_tol=1e-12):
                reasons.append("gap changed")
            if x["over_limit"] != y["over_limit"]:
                reasons.append("new over limit" if y["over_limit"] else "back within limit")
            status = "modified" if reasons else "unchanged"
        counts[status] += 1
        if status == "unchanged" and not (y["over_limit"] or y["matches"] > 1):
            continue
        records.append(dict(kind=key[0],id=key[1],node=nid,status=status,reasons=reasons,
                            baseline=x,candidate=y))
    records.sort(key=lambda r:(r["status"]=="unchanged",r["status"]!="removed",
                               "new over limit" not in r["reasons"]))
    def totals(rows):
        return dict(candidates=len(rows), weld_nodes=sum(bool(v["welds"]) for v in rows.values()),
                    ambiguous=sum(v["matches"]>1 for v in rows.values()),
                    over_limit=sum(v["over_limit"] for v in rows.values()) if limit is not None else None)
    changes = endpoints(welds,a,b,any(not v["assessed"] for v in new.values()))
    changes["records"] = changes["records"][:detail_limit or None]
    return dict(endpoints=changes,baseline=totals(a),candidate=totals(b),counts=dict(counts),contacts=contacts,
                gap_limit=limit,detail_limit=detail_limit,details=len(records),records=records[:detail_limit or None])


def print_connectivity(report):
    print("Tied surface candidates ·", report["counts"])
    print("Weld endpoint changes ·", report["endpoints"]["counts"])
    for item in report["endpoints"]["records"]:
        print(f"  {item['kind']} {item['id']} · node {item['node']} · {item['status']}")
    for contact in report["contacts"]:
        for side in ("baseline","candidate"):
            for note in (contact[side] or {}).get("warnings",[]):
                print(f"  {side} · {contact['kind']} {contact['id']} · {note}")
    for row in report["records"]:
        print(f"  {row['kind']} {row['id']} · node {row['node']} · {row['status']}", *row["reasons"])
        for side in ("baseline","candidate"):
            hit = row[side]
            if hit:
                print(f"    {side} · gap {hit['gap']:.6g} · PID {hit['pids']} · face {hit['nodes']} · welds {hit['welds']}")
    if any(info["details"] > len(info["records"]) for info in (report, report["endpoints"])):
        print("  Details truncated. Use --connectivity-limit 0 for all.")
