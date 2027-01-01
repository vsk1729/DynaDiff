"""Shell geometry and common quality comparison across element families."""
from collections import Counter, defaultdict
from itertools import chain
from math import atan2, degrees, hypot, isclose, isfinite
from heapq import heappush, heapreplace

from dynadiff_mass import cross, dot, sub

DEFAULTS = dict(aspect=5., warpage=15., skew=45., min_edge=None)
PRIORITY = ("new failure", "added failing", "unassessed", "persistent", "degraded",
            "resolved", "improved", "added", "removed", "changed")


def settings(overrides, limit):
    if type(limit) is not int or limit < 0:
        raise ValueError("quality limit must be a nonnegative integer")
    limits = DEFAULTS.copy()
    for name, value in overrides.items():
        if (name not in limits or type(value) not in (float, int) or not isfinite(value)
                or value < (1 if name == "aspect" else 0)
                or (name in ("skew", "warpage") and value > 180)):
            raise ValueError(f"invalid quality threshold {name}={value}")
        limits[name] = value
    return limits


def angle(x, y):
    return degrees(atan2(hypot(*cross(x, y)), dot(x, y)))


def metrics(points):
    """Normalize edge vectors to make degeneracy checks independent of units."""
    edges = [sub(points[(i+1) % len(points)], p) for i, p in enumerate(points)]
    lengths = [hypot(*v) for v in edges]
    short, long = min(lengths), max(lengths)
    if not isfinite(long):
        return None, "coordinate overflow"
    if not short:
        return None, "zero length edge"
    if not isfinite(long/short):
        return None, "aspect overflow"
    unit = [scaled(edge, s) for edge, s in zip(edges, lengths)]
    normals, skew = [], 0.
    ideal = 60 if len(points) == 3 else 90
    for i, edge in enumerate(unit):
        n = cross(unit[i-1], edge)
        size = hypot(*n)
        if size <= 1e-12:
            return None, "collinear corner"
        normals.append(scaled(n, size))
        corner = degrees(atan2(size, -dot(unit[i-1], edge)))
        skew = max(skew, abs(corner-ideal))
    warp = None
    if len(points) == 4:
        # Opposite corners give the two triangle normals for each diagonal.
        # Require consistent winding in the plane normal to the area vector.
        e = [scaled(edge, long) for edge in edges]
        reference = cross(sub(e[0], e[2]), sub(e[1], e[3]))
        if any(dot(n, reference) <= 0 for n in normals):
            return None, "folded or concave projection"
        warp = max(angle(normals[0], normals[2]), angle(normals[1], normals[3]))
        if warp < 1e-10:
            warp = 0.
    if skew < 1e-10:
        skew = 0.
    return dict(aspect=long/short, warpage=warp, skew=skew, min_edge=short), None


def scaled(v, length):
    return tuple(x/length for x in v)


def geometry(deck, key, expand):
    entry = deck.get(key)
    if not entry:
        return None
    data, src = entry
    shell = expand(key[0], data)
    nodes = [shell.get(n) for n in ("n1", "n2", "n3", "n4")]
    if nodes[-1] in (None, 0, nodes[2]):
        nodes.pop()
    info = dict(pid=shell["pid"], source=src, nodes=nodes, error=None, values=None, failed=[])
    if any(shell.get(n) for n in ("n5", "n6", "n7", "n8")):
        info["error"] = "higher-order shell"
        return info, None
    points = []
    for nid in nodes:
        record = deck.get(("NODE", nid))
        if not record:
            info["error"] = f"missing node {nid}"
            return info, None
        p = expand("NODE", record[0])
        points.append((p["x"], p["y"], p["z"]))
    return info, points


def equal(a, b, key):
    return isclose(a, b, rel_tol=1e-12, abs_tol=1e-10 if key in ("skew", "warpage") else 0.)


def assess(geometry, limits, reuse=None):
    if geometry is None:
        return None
    info, points = geometry
    if points is None:
        return info
    if reuse is not None:
        info.update(values=reuse["values"], error=reuse["error"], failed=reuse["failed"])
        return info
    values, error = metrics(points)
    info.update(values=values, error=error)
    if error:
        if not error.endswith("overflow"):
            info["failed"].append("geometry")
        return info
    for k, threshold in limits.items():
        v = values[k]
        if threshold is not None and v is not None and not equal(v, threshold, k):
            if (v < threshold if k == "min_edge" else v > threshold):
                info["failed"].append(k)
    return info


def unresolved(side):
    return side and side["values"] is None and not side["failed"]


def classify(a, b, *, lower_is_worse=("min_edge",), neutral=()):
    worse, better, delta = [], [], {}
    changed = False
    old, new = (set(s["failed"]) if s else set() for s in (a, b))
    if a and b and a["values"] and b["values"]:
        for k, x in a["values"].items():
            y = b["values"][k]
            if x is None or y is None:
                continue
            delta[k] = y-x if isfinite(y-x) else None
            if not equal(x, y, k):
                changed = True
                if k not in neutral:
                    (worse if (y < x if k in lower_is_worse else y > x) else better).append(k)
    if unresolved(a) or unresolved(b):
        status = "unassessed"
    elif not a:
        status = "added failing" if new else "added"
    elif not b:
        status = "removed"
    elif new-old:
        status = "new failure"
    elif new:
        status = "persistent"
    elif old:
        status = "resolved"
    elif worse:
        status = "degraded"
    elif better:
        status = "improved"
    elif changed or a.get("shape") != b.get("shape") or len(a["nodes"]) != len(b["nodes"]):
        status = "changed"
    else:
        return None
    comparable = a and b and status != "unassessed"
    return dict(status=status, baseline=a, candidate=b, delta=delta, worse=worse, better=better,
                new_checks=sorted(new-old) if comparable else [],
                cleared_checks=sorted(old-new) if comparable else [])


def compare_quality(left, right, expand, overrides, limit, *, full=True):
    from dynadiff_solid_beam import compare_families, split_limits
    shell, extra = split_limits(overrides)
    limits = settings(shell, limit)

    def evaluate(key):
        x, y = geometry(left, key, expand), geometry(right, key, expand)
        a = assess(x, limits)
        b = assess(y, limits, a if x and y and x[1] == y[1] else None)
        return a,b

    result = summarize(left,right,"ELEMENT_SHELL",evaluate,limits,limit)
    if full:
        result.update(compare_families(left,right,expand,extra,limit))
    return result


def summarize(left,right,kind,evaluate,limits,limit,lower_is_worse=("min_edge",),neutral=()):
    summaries = [dict(total=0, failed=0, unassessed=0, checks=Counter(), worst={}) for _ in range(2)]
    counts, parts, records = Counter(), defaultdict(Counter), []
    for key in chain(left, (k for k in right if k[0] == kind and k not in left)):
        if key[0] != kind:
            continue
        eid = key[1]
        a, b = evaluate(key)
        for s, side in zip(summaries, (a, b)):
            if not side:
                continue
            s["total"] += 1
            if unresolved(side):
                s["unassessed"] += 1
            if side["failed"]:
                s["failed"] += 1
                s["checks"].update(side["failed"])
            for k, value in (side["values"] or {}).items():
                if value is None:
                    continue
                previous = s["worst"].get(k)
                if not previous or (value < previous["value"] if k in lower_is_worse else value > previous["value"]):
                    s["worst"][k] = dict(value=value, eid=eid, pid=side["pid"])
        row = classify(a, b, lower_is_worse=lower_is_worse, neutral=neutral)
        status = row["status"] if row else "unchanged"
        counts[status] += 1
        parts[(b or a)["pid"]][status] += 1
        if row:
            rank = (-PRIORITY.index(status), -eid)
            if not limit or len(records) < limit:
                heappush(records, (rank, row))
            elif rank > records[0][0]:
                heapreplace(records, (rank, row))
    rows = [dict(eid=-rank[1], **row) for rank, row in sorted(records, reverse=True)]
    return dict(baseline=summaries[0], candidate=summaries[1], counts=dict(counts),
                parts={str(pid): dict(c) for pid, c in sorted(parts.items())}, limits=limits,
                omitted=sum(counts.values())-counts["unchanged"]-len(rows), records=rows)


def print_quality(report):
    print_family(report, "Shell")
    for key in ("solids","beams"):
        if key in report:
            print_family(report[key], key[:-1].title())


def print_family(report, name):
    a, b = report["baseline"], report["candidate"]
    print(f"{name} quality: {a['total']} -> {b['total']} elements, {a['failed']} -> {b['failed']} failing, "
          f"{a['unassessed']} -> {b['unassessed']} unassessed")
    print("  " + ", ".join(f"{k} {v}" for k, v in report["counts"].items()))
    for r in report["records"][:20]:
        side = r["candidate"] or r["baseline"]
        detail = side["error"] or ", ".join(r["new_checks"] or r["worse"] or side["failed"] or r["better"])
        print(f"  EID {r['eid']} PID {side['pid']} {r['status']} {detail}")
        if name != "Shell":
            for label in ("baseline", "candidate"):
                entry = r[label]
                if entry:
                    values = ", ".join(f"{k}={v:.6g}" for k,v in (entry["values"] or {}).items() if v is not None)
                    print(f"    {label} · {entry['source']} · {entry['error'] or values}")
    if report["omitted"] or len(report["records"]) > 20:
        print("  Showing first 20 available rows. Use --quality-limit 0 --json for full details.")
