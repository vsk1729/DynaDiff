"""Conservative, one-to-one mesh correspondence alongside the original ID diff."""
from collections import Counter, defaultdict
from heapq import heappush, heapreplace
from itertools import product
from math import dist, floor, isfinite

from dynadiff_impact import MESH

KINDS = ("PART", "ELEMENT_SHELL", "ELEMENT_BEAM", "ELEMENT_SOLID", "NODE")
OFFSETS = tuple(product((-1, 0, 1), repeat=3))


def spatial_matches(left, right, radius):
    """No greedy assignment. Require exactly one neighbor in each direction."""
    if not radius:
        def unique(points):
            index = {}
            for ident, point in points.items():
                index[point] = ident if point not in index else None
            return index
        a, b = unique(left), unique(right)
        mapping = {i:b[p] for p,i in a.items() if i is not None and b.get(p) is not None}
        return (mapping, {i for i,p in left.items() if p in b and i not in mapping},
                {i for i,p in right.items() if p in a and (b[p] is None or a[p] is None)})

    def cell(p):
        try:
            return tuple(floor(x/radius) for x in p)
        except OverflowError:
            raise ValueError("match tolerance too small for coordinate range") from None

    def neighbors(a, b):
        grid = defaultdict(list)
        for bid, point in b.items():
            grid[cell(point)].append(bid)
        result = {}
        for aid, point in a.items():
            key = cell(point)
            hits = []
            x, y, z = key
            for i,j,k in OFFSETS:
                for bid in grid.get((x+i, y+j, z+k), ()):
                    if dist(point, b[bid]) <= radius:
                        hits.append(bid)
                        if len(hits) == 2:
                            break
                if len(hits) == 2:
                    break
            result[aid] = hits
        return result

    forward, reverse = neighbors(left, right), neighbors(right, left)
    mapping = {i: ids[0] for i, ids in forward.items()
               if len(ids) == 1 and len(reverse[ids[0]]) == 1}
    paired = set(mapping.values())
    return (mapping, {i for i, v in forward.items() if v and i not in mapping},
            {i for i, v in reverse.items() if v and i not in paired})


def corners(kind, data):
    count = 2 if kind == "ELEMENT_BEAM" else 8
    nodes = [data.get(f"n{i}") for i in range(1, count+1)]
    if kind == "ELEMENT_SHELL":
        if nodes[3] in (0, None, nodes[2]):
            nodes[3] = None
        nodes = nodes[:3] + [n for n in nodes[3:] if n]
    return nodes


def elements(deck, expand, node_map):
    buckets, totals = defaultdict(list), Counter()
    unresolved = {}
    for key, (raw, _) in deck.items():
        kind, eid = key
        if kind not in MESH:
            continue
        data = expand(kind, raw)
        totals[data["pid"]] += 1
        ids = corners(kind, data)
        if not all(ids) or (kind == "ELEMENT_SHELL" and len(ids) < 3):
            unresolved[key] = "Incomplete connectivity"
        elif any(i not in node_map for i in ids):
            unresolved[key] = "Missing or unpaired node"
        else:
            signature = kind, tuple(sorted(node_map[i] for i in ids))
            buckets[signature].append(eid)
    return buckets, totals, unresolved


def correspondence(left, right, expand, mapping):
    old, ca, missing_a = elements(left, expand, mapping)
    # Candidate nodes are already in the comparison coordinate system of IDs.
    new, cb, missing_b = elements(right, expand, {j:j for j in mapping.values()})
    pairs, support = {}, Counter()
    for signature, ids in old.items():
        other = new.get(signature)
        if not other:
            continue
        kind = signature[0]
        if len(ids) != 1 or len(other) != 1:
            for group, missing in ((ids, missing_a), (other, missing_b)):
                for eid in group:
                    missing[kind,eid] = "Duplicate connectivity"
            continue
        a, b = (kind, ids[0]), (kind, other[0])
        pairs[a] = b[1]
        pid = expand(kind, left[a][0])["pid"]
        new_pid = expand(kind, right[b][0])["pid"]
        support[pid, new_pid] += 1
    parts = {i:j for (i,j), n in support.items() if ca[i] == n == cb[j]
             and ("PART", i) in left and ("PART", j) in right}
    return pairs, parts, (ca, cb), (missing_a, missing_b)


def changes(kind, a, b, nodes, parts):
    """Compare direct card values after translating only supported references."""
    old, new = a.copy(), b.copy()
    edits, warnings = {}, []
    if kind in MESH:
        x = [nodes[i] for i in corners(kind, old)]
        y = corners(kind, new)
        if x != y:
            edits["node order"] = [x, y]
        for i in range(1, 9):
            if kind == "ELEMENT_BEAM" and i == 3:
                continue
            old.pop(f"n{i}", None)
            new.pop(f"n{i}", None)
        if kind == "ELEMENT_BEAM":
            ref = old.get("n3")
            if ref:
                if ref in nodes:
                    old["n3"] = nodes[ref]
                else:
                    warnings.append("Unverified orientation node")
        pid = old.pop("pid")
        target = new.pop("pid")
        if pid not in parts:
            warnings.append(f"Unverified PID {pid} → {target}")
            if pid != target:
                edits["pid"] = [pid, target]
        elif parts[pid] != target:
            edits["pid"] = [parts[pid], target]
    for k in sorted(old.keys() | new.keys()):
        if old.get(k) != new.get(k):
            edits[k] = [old.get(k), new.get(k)]
    return edits, warnings


def match_decks(left, right, expand, radius, limit):
    if type(radius) not in (float, int) or not isfinite(radius) or radius < 0:
        raise ValueError("match tolerance must be finite and nonnegative")
    if type(limit) is not int or limit < 0:
        raise ValueError("match limit must be a nonnegative integer")

    def points(deck):
        result = {}
        for (kind, nid), (raw, _) in deck.items():
            if kind == "NODE":
                p = expand(kind, raw)
                result[nid] = p["x"], p["y"], p["z"]
        return result

    a, b = points(left), points(right)
    nodes, hits_a, hits_b = spatial_matches(a, b, radius)
    elements_map, parts, totals, unresolved = correspondence(left, right, expand, nodes)
    paired = {"NODE": set(nodes.values()), "PART": set(parts.values())}
    for (kind, _), eid in elements_map.items():
        paired.setdefault(kind, set()).add(eid)
    summary = {k: dict(baseline=0, candidate=0, matched=0, renumbered=0, edited=0, flagged=0,
                       ambiguous=[0,0], unmatched=[0,0], unresolved=[0,0]) for k in KINDS}
    heaps = defaultdict(list)

    def retain(kind, rank, row):
        heap = heaps[kind]
        item = (-rank, -(row["baseline"] is None), -(row["baseline"] if row["baseline"] is not None
                                                     else row["candidate"]), row)
        if not limit or len(heap) < limit:
            heappush(heap, item)
        elif item[:3] > heap[0][:3]:
            heapreplace(heap, item)

    for side, deck in enumerate((left, right)):
        for key, (raw, src) in deck.items():
            kind, ident = key
            if kind not in summary or not isinstance(ident, int):
                continue
            counts = summary[kind]
            counts["candidate" if side else "baseline"] += 1
            if side and ident in paired.get(kind, ()):
                continue
            other = None
            if not side:
                other = (nodes.get(ident) if kind == "NODE" else parts.get(ident) if kind == "PART"
                         else elements_map.get(key))
            row = dict(kind=kind, baseline=ident if not side else None, candidate=ident if side else other,
                       sources=[None, None], fields={}, warnings=[])
            row["sources"][side] = src
            if other is not None:
                data, source = right[kind,other]
                row["sources"][1] = source
                fields, warnings = changes(kind, expand(kind, raw), expand(kind, data), nodes, parts)
                row["warnings"] = warnings
                counts["flagged"] += int(bool(warnings))
                counts["matched"] += 1
                counts["renumbered"] += int(ident != other)
                counts["edited"] += int(bool(fields))
                row.update(fields=fields, status="renumbered" if ident != other else "same ID")
                if kind == "NODE":
                    row.update(distance=dist(a[ident], b[other]), reason="Unique position" if a[ident] == b[other] else "Within radius")
                elif kind == "PART":
                    row.update(reason=f"Complete membership ({totals[0][ident]})")
                else:
                    row.update(reason="Unique mapped connectivity")
                rank = 0 if fields or warnings else 2 if ident != other else 3
            else:
                status, reason = "unmatched", "No corresponding connectivity"
                if kind == "NODE":
                    if ident in (hits_a,hits_b)[side]:
                        status, reason = "ambiguous", "Non-unique coordinate neighborhood"
                    else:
                        reason = "Outside match tolerance"
                elif kind == "PART":
                    status = "unresolved"
                    reason = ("Incomplete or split element membership" if totals[side][ident]
                              else "No supported mesh")
                elif key in unresolved[side]:
                    reason = unresolved[side][key]
                    status = "ambiguous" if reason == "Duplicate connectivity" else "unresolved"
                counts[status][side] += 1
                row.update(status=status, reason=reason)
                rank = 1
            retain(kind, rank, row)
    records = [r for kind in KINDS for *_, r in sorted(heaps[kind], reverse=True)]
    total = sum(s["baseline"]+s["candidate"]-s["matched"] for s in summary.values())
    return dict(tolerance=radius, limit=limit, summary=summary, records=records, omitted=total-len(records))


def print_matches(report):
    print("Mesh correspondence · original ID diff retained")
    for kind, item in report["summary"].items():
        if item["baseline"] or item["candidate"]:
            print(f"  {kind} {item['baseline']} -> {item['candidate']}  matched {item['matched']}  "
                  f"renumbered {item['renumbered']}  with edits {item['edited']}  "
                  f"ambiguous {item['ambiguous']}")
    for row in [r for r in report["records"] if r["fields"] or r["warnings"] or r["status"] != "same ID"][:20]:
        print(f"  {row['kind']} {row['baseline']} -> {row['candidate']}  {row['status']}  "
              f"{row['reason']}", *row["fields"], *row["warnings"])
