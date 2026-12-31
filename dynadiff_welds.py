"""Compare weld input records and explicit shared-node mesh incidence."""
from collections import Counter, defaultdict
from math import dist

CONSTRAINTS = {"SPOTWELD", "SPOTWELD_PAIR"}
ELEMENTS = {"ELEMENT_BEAM", "ELEMENT_SOLID"}
HOSTS = {"ELEMENT_SHELL", "ELEMENT_SOLID"}
NAMES = tuple(f"n{i}" for i in range(1, 9))


def snapshot(deck, expand):
    records, hosts, copies = {}, {}, defaultdict(list)
    for key, (data, source) in deck.items():
        kind, ident = key
        if kind not in CONSTRAINTS and not (kind in ELEMENTS and "weld_mid" in data):
            continue
        nodes = [data[k] for k in NAMES[:8 if kind == "ELEMENT_SOLID" else 2]]
        for node in nodes:
            hosts.setdefault(node, set())
        copies[tuple(sorted(nodes))].append(key)
        records[key] = dict(nodes=nodes, source=source, pid=data.get("pid"),
                            mid=data.get("weld_mid"), secid=data.get("weld_secid"),
                            basis=data.get("weld_basis"), issues=[])
    # Index only nodes used by welds. Exclude weld solids from their own supports.
    if records:
        for (kind, _), (raw, _) in deck.items():
            if kind not in HOSTS or (kind == "ELEMENT_SOLID" and "weld_mid" in raw):
                continue
            mesh = expand(kind, raw)
            for k in NAMES:
                nid = mesh.get(k)
                if nid and nid in hosts:
                    hosts[nid].add(mesh["pid"])
    pairs = Counter()
    for group in copies.values():
        group.sort()
    for key, entry in records.items():
        nodes, issues = entry["nodes"], entry["issues"]
        entry["hosts"] = [sorted(hosts[n]) for n in nodes]
        points = []
        for n in nodes:
            record = deck.get(("NODE", n))
            point = expand("NODE", record[0]) if record else None
            points.append([point[k] for k in "xyz"] if point else None)
        entry["points"] = points
        entry["missing"] = sorted({n for n, p in zip(nodes, points) if p is None})
        if entry["missing"]:
            issues.append("missing node")
        if len(set(nodes)) < len(nodes):
            issues.append("repeated node")
        entry["length"] = None
        if len(nodes) == 2 and not entry["missing"]:
            entry["length"] = dist(*points)
            if entry["length"] == 0:
                issues.append("coincident endpoints")
        if any(not h for h in entry["hosts"]):
            issues.append("no direct host")
        if any(len(h) > 1 for h in entry["hosts"]):
            issues.append("multiple host PIDs")
        if entry["basis"] and "review" in entry["basis"]:
            issues.append("review section")
        group = copies[tuple(sorted(nodes))]
        entry["multiplicity"] = len(group)
        # Bound references even when a corrupt deck repeats a pair many times.
        entry["peers"] = [f"{k.replace('ELEMENT_', 'SPOTWELD_')} {i}"
                          for k, i in group[:6] if (k, i) != key][:5]
        if len(group) > 1:
            issues.append("duplicate connectivity")
        if len(nodes) == 2 and not entry["missing"] and all(len(h) == 1 for h in entry["hosts"]):
            pair = tuple(sorted(h[0] for h in entry["hosts"]))
            pairs[pair] += 1
            if pair[0] == pair[1]:
                issues.append("same host PID")
    return records, pairs


def compare_welds(left, right, expand, changes):
    before, p = snapshot(left, expand)
    after, q = snapshot(right, expand)
    changed = {(c["kind"], c["id"]): c["fields"] for c in changes}
    moved = {ident for (kind, ident), fields in changed.items()
             if kind == "NODE" and fields.keys() & {"x", "y", "z"}}
    rows = []
    for key in sorted(before.keys() | after.keys()):
        kind, ident = key
        label = kind.replace("ELEMENT_", "SPOTWELD_")
        a, b = before.get(key), after.get(key)
        reasons, motion = [], []
        fields = changed.get((label, ident), {})
        if not a:
            status = "added"
            if key in left:
                reasons.append("gained weld classification")
        elif not b:
            status = "removed"
            if key in right:
                reasons.append("lost weld classification")
        else:
            if a["nodes"] != b["nodes"]:
                reasons.append("order" if sorted(a["nodes"]) == sorted(b["nodes"]) else "rewired")
            old_hosts = dict(zip(a["nodes"], a["hosts"]))
            new_hosts = dict(zip(b["nodes"], b["hosts"]))
            common = old_hosts.keys() & new_hosts.keys()
            if (any(old_hosts[n] != new_hosts[n] for n in common)
                    or sorted(a["hosts"]) != sorted(b["hosts"])):
                reasons.append("host PIDs")
            for n in sorted((common & moved) - set(a["missing"]) - set(b["missing"])):
                x, y = (side["points"][side["nodes"].index(n)] for side in (a, b))
                motion.append(dict(node=n, distance=dist(x, y)))
            if motion:
                reasons.append("node motion")
            if a["missing"] != b["missing"]:
                reasons.append("node availability")
            if a["multiplicity"] != b["multiplicity"]:
                reasons.append("multiplicity")
            elif a["peers"] != b["peers"]:
                reasons.append("duplicate peers")
            if fields.keys() - set(NAMES[:8 if kind == "ELEMENT_SOLID" else 2]):
                reasons.append("record properties")
            if kind in ELEMENTS:
                for ref, name in [(("MAT_100", b["mid"]), "material"),
                                  ((kind.replace("ELEMENT", "SECTION"), b["secid"]), "section")]:
                    if ref in changed and changed[ref].keys() - {"title"}:
                        reasons.append(name)
            status = "modified" if reasons else "unchanged"
        added_flags = sorted(set(b["issues"] if b else []) - set(a["issues"] if a else []))
        rows.append(dict(kind=label, motion=motion, new_flags=added_flags, id=ident,
                         status=status, reasons=reasons, fields=fields,
                         baseline=a, candidate=b))
    rows.sort(key=lambda r: (r["status"] == "unchanged", not bool((r["candidate"] or {}).get("issues"))))
    return dict(baseline=len(before), candidate=len(after), counts=dict(Counter(r["status"] for r in rows)),
                flagged=[sum(bool(e["issues"]) for e in side.values()) for side in (before, after)],
                pairs=[dict(pids=list(pair), baseline=p[pair], candidate=q[pair], delta=q[pair]-p[pair])
                       for pair in sorted(p.keys() | q.keys())], records=rows)


def print_welds(review):
    print(f"Weld records {review['baseline']} -> {review['candidate']}, "
          f"flagged {review['flagged'][0]} -> {review['flagged'][1]}")
    for pair in review["pairs"]:
        if pair["delta"]:
            print(f"  PID pair {pair['pids']}  {pair['baseline']} -> {pair['candidate']}")
    for row in review["records"]:
        issues = (row["candidate"] or {}).get("issues", [])
        if row["status"] != "unchanged" or issues:
            peers = (row["candidate"] or {}).get("peers", [])
            detail = row["reasons"] + issues + peers
            print(f"  {row['kind']} {row['id']} {row['status']}  " + ", ".join(detail))
