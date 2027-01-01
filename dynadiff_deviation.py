"""Directional sampled distances between shell midsurfaces in a common frame."""
from collections import defaultdict
from functools import lru_cache
from heapq import heappush, heapreplace
from math import hypot, sqrt

from dynadiff_alignment import samples, transform
from dynadiff_connectivity import nearest, point, tree
from dynadiff_match import corners
from dynadiff_quality import metrics


def shells(deck, expand, wanted):
    groups = defaultdict(list)
    for (kind, eid), (raw, _) in deck.items():
        if kind == "ELEMENT_SHELL":
            data = expand(kind, raw)
            if data["pid"] in wanted:
                groups[data["pid"]].append((eid, corners(kind, data)))
    return groups


def faces(deck, expand, cells, registration=None):
    if not cells:
        raise ValueError("No supported shells")
    result = []
    for eid, ids in cells:
        pts = [point(deck, nid, expand) if nid else None for nid in ids]
        if None in pts or len(pts) not in (3, 4) or metrics(pts)[1]:
            raise ValueError(f"Missing node or invalid shell EID {eid}")
        if registration:
            pts = [transform(registration["rotation"], registration["translation"], p) for p in pts]
            if metrics(pts)[1]:
                raise ValueError(f"Unusable aligned shell EID {eid}")
        bounds = tuple((min(axis),max(axis)) for axis in zip(*pts))
        result.append((bounds, pts, eid, None, ids))
    return result


def probes(pts):
    yield from pts
    yield from samples([(pts[0], pts[i], pts[i+1]) for i in range(1,len(pts)-1)])


def direction(source, target, geometry, heap, limit, pair, side):
    index = tree(target.copy())
    # Adjacent shells often share vertices and edge midpoints.
    @lru_cache(maxsize=4096)
    def lookup(p):
        return nearest(index,p)

    count, norm, peak = 0, 0., None
    for _, pts, eid, _, _ in source:
        gap, hit = max(((lookup(p), p) for p in probes(pts)), key=lambda v:v[0]["gap"])
        value = gap["gap"]
        count += 1
        norm = hypot(norm, value)
        cell = dict(eid=eid, gap=value, nearest=gap["eid"], ties=gap["matches"])
        if geometry:
            cell.update(points=pts, probe=hit)
        if peak is None or (value,-eid) > (peak["gap"],-peak["eid"]):
            peak = cell
        entry = (value,-pair,-eid,cell)
        if len(heap) < limit:
            heappush(heap, entry)
        elif entry[:3] > heap[0][:3]:
            heapreplace(heap, entry)
    return dict(direction=side, count=count, rms=norm/sqrt(count), maximum=peak["gap"],
                peak_eid=peak["eid"], cells=[])


def compare_deviation(left, right, expand, alignment, pairs, geometry, limit):
    jobs = []
    if pairs:
        for pair in pairs:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2 or any(type(pid) is not int or pid <= 0 for pid in pair):
                raise ValueError("deviation pair requires two positive integer PIDs")
            jobs.append((*pair,None))
        jobs = list(dict.fromkeys(jobs))
    elif alignment is not None:
        jobs = [(r["baseline"],r["candidate"],r) for r in alignment["records"]
                if "rotation" in r and r["areas"][0] is not None]
    else:
        raise ValueError("--deviation requires --align-parts TOL or --deviation-pair OLD NEW")
    old = shells(left, expand, {a for a,_,_ in jobs})
    new = shells(right, expand, {b for _,b,_ in jobs})
    results, heaps = [], ([],[])
    for i,(a,b,registration) in enumerate(jobs):
        item = dict(baseline=a, candidate=b, mode=registration["status"] if registration else "as supplied",
                    directions=[])
        results.append(item)
        try:
            x = faces(left, expand, old[a], registration)
        except ValueError as exc:
            item["warning"] = f"Baseline · {exc}"
            continue
        try:
            y = faces(right, expand, new[b])
        except ValueError as exc:
            item["warning"] = f"Candidate · {exc}"
            continue
        for j,(source,target,side) in enumerate(((x,y,"baseline"),(y,x,"candidate"))):
            item["directions"].append(direction(source,target,geometry,heaps[j],limit,i,side))
    for j,heap in enumerate(heaps):
        for _,key,_,cell in sorted(heap,reverse=True):
            results[-key]["directions"][j]["cells"].append(cell)
    for item in results:
        for side in item["directions"]:
            side["omitted"] = side["count"]-len(side["cells"])
    return dict(pairs=results, limit=limit, geometry=geometry, automatic=not pairs)


def print_deviation(report):
    print("Shell deviation · unsigned sampled peak gaps in deck units")
    if not report["pairs"]:
        print("  No unambiguous aligned shell pairs")
    for item in report["pairs"]:
        print(f"  PID {item['baseline']} -> {item['candidate']}  {item['mode']}", item.get("warning",""))
        for side in item["directions"]:
            print(f"    {side['direction']}  max {side['maximum']:.7g} at EID {side['peak_eid']}  "
                  f"RMS {side['rms']:.7g}  {side['count']} shells  {side['omitted']} omitted")
