"""Compare explicit deck references and shared-node mesh topology."""
from collections import Counter, defaultdict
from heapq import nsmallest

from dynadiff_contacts import finite_set
from dynadiff_impact import MESH, family, graph

SETS = {"SET_NODE_LIST": "NODE", "SET_PART_LIST": "PART",
        "SET_SHELL_LIST": "ELEMENT_SHELL", "SET_SEGMENT": "NODE",
        "SET_BEAM": "ELEMENT_BEAM", "SET_SOLID": "ELEMENT_SOLID"}
NAMES = tuple(f"n{i}" for i in range(1, 9))


def base_set(kind):
    return kind.removesuffix("_GENERATE_INCREMENT").removesuffix("_GENERATE")


def definitions(deck):
    groups = defaultdict(set)
    for (kind, ident), (data, _) in deck.items():
        if kind in MESH or kind == "NODE" or not isinstance(ident, int):
            continue
        if kind.startswith("MAT_ADD_"):
            continue
        if kind.startswith("PART_") and "mid" in data and "secid" in data:
            groups["PART"].add(ident)
        group = family(kind)
        if group:
            groups[group].add(ident)
        if kind.startswith("SET_"):
            groups[base_set(kind)].add(ident)
    return groups


def references(deck, add, skipped):
    declared = definitions(deck)

    def check(key, field, group, target):
        if not isinstance(target, int) or target <= 0:
            return
        if group in MESH or group == "NODE":
            found = (group, target) in deck
        else:
            found = target in declared[group]
        if group == "DEFINE_CURVE" and field == "lcss" and ("DEFINE_TABLE", target) in deck:
            found = True
        if not found:
            add("missing reference", key, field, group, target)

    edges, parts, _, _ = graph(deck)
    for (group, target), links in edges.items():
        for owner, kind, field, _ in links:
            check((kind, owner[1]), field, group, target)
    del edges
    for key, (data, _) in deck.items():
        kind, ident = key
        if kind in MESH or kind == "NODE":
            continue
        if kind == "PART" or (kind.startswith("PART_") and "mid" in data and "secid" in data):
            for field, target in (("mid", "MID"), ("secid", "SECID")):
                if not data.get(field):
                    add("missing reference", key, field, target, 0)
        if kind == "ELEMENT_MASS":
            check(key, "nid", "NODE", data.get("nid"))
        base = base_set(kind)
        if base in SETS and (isinstance(ident, int) or " (repeat " in str(ident)):
            members = finite_set(data)
            if members is None:
                skipped["unresolved or oversized sets"] += 1
            else:
                if base == "SET_SEGMENT":
                    members = {n for face in members for n in face}
                for target in members:
                    check(key, "members", SETS[base], target)
        elif kind in ("SPOTWELD", "SPOTWELD_PAIR", "ELEMENT_SEATBELT"):
            for field in ("n1", "n2"):
                check(key, field, "NODE", data.get(field))
            if kind == "ELEMENT_SEATBELT":
                check(key, "pid", "PART", data.get("pid"))
        elif kind.startswith("MAT_ADD_"):
            check(key, "mid", "MID", ident)
        elif kind == "DATABASE_HISTORY_NODE":
            for nid in data.get("members", []):
                check(key, "members", "NODE", nid)
        elif kind in ("BOUNDARY_SPC_NODE", "BOUNDARY_SPC", "INITIAL_VELOCITY_NODE", "LOAD_NODE_POINT"):
            token = str(ident).split("/")[0].split()[0]
            if token.isdigit():
                check(key, "nid", "NODE", int(token))
        elif kind == "DEFINE_TABLE":
            for name, value in data.items():
                if name.split(".")[-1] == "lcid":
                    check(key, name, "DEFINE_CURVE", value)
    return parts


def topology(deck, expand, add, parts):
    # Node ownership plus union by size. Only real, defined nodes join elements.
    parent, size, owner, orientation = {}, {}, {}, set()
    duplicates, first = defaultdict(list), {}

    def find(key):
        while key != parent[key]:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def join(a, b):
        a, b = find(a), find(b)
        if a != b:
            if size[a] < size[b]:
                a, b = b, a
            parent[b] = a
            size[a] += size[b]

    for key, (raw, _) in deck.items():
        kind, eid = key
        if kind not in MESH:
            continue
        data = expand(kind, raw)
        if data["pid"] not in parts:
            add("missing reference", key, "pid", "PART", data["pid"])
        parent[key], size[key] = key, 1
        nodes = []
        for name in NAMES:
            n = data.get(name)
            if not n:
                if name in ("n1", "n2") or (name == "n3" and kind == "ELEMENT_SHELL"):
                    add("missing reference", key, name, "NODE", 0)
                continue
            if ("NODE", n) not in deck:
                add("missing reference", key, name, "NODE", n)
            if kind == "ELEMENT_BEAM" and name == "n3":
                orientation.add(n)
                continue
            if kind == "ELEMENT_SHELL" and name == "n4" and n == data["n3"]:
                continue
            nodes.append(n)
            if ("NODE", n) in deck:
                previous = owner.setdefault(n, key)
                if previous != key:
                    join(previous, key)
        signature = (kind, tuple(sorted(nodes)))
        if signature in first:
            duplicates[signature].append(eid)
        else:
            first[signature] = eid
    for signature, rest in duplicates.items():
        ids = sorted([first[signature], *rest])
        for eid in ids[1:]:
            add("duplicate connectivity", (signature[0], eid), "same nodes", signature[0], ids[0])
    del first, duplicates
    for key in deck:
        if key[0] == "NODE" and key[1] not in owner and key[1] not in orientation:
            add("mesh orphan", key, "", "", None)
    del owner, orientation
    anchors = {}
    for key in parent:
        root = find(key)
        anchors[root] = min(key, anchors.get(root, key))
    components = {anchor: dict(kind=anchor[0], eid=anchor[1], elements=size[root],
                               source=deck[anchor][1], pids=set()) for root, anchor in anchors.items()}
    for key in parent:
        parent[key] = find(key)
        anchor = anchors[parent[key]]
        components[anchor]["pids"].add(expand(key[0], deck[key][0])["pid"])
    # Change from union-find parents to stable representative element keys.
    for key in parent:
        parent[key] = anchors[parent[key]]
    for item in components.values():
        item["pids"] = sorted(item["pids"])
    return parent, components


def inspect(deck, expand, fallback):
    issues = {}
    skipped = Counter({"text fallback blocks": sum(fallback.values())}) if fallback else Counter()

    def add(code, key, field, target, value):
        issues[code, key[0], key[1], field, target, value] = deck[key][1]

    parts = references(deck, add, skipped)
    mapping, components = topology(deck, expand, add, parts)
    summary = dict(checks=dict(Counter(k[0] for k in issues)), total=len(issues),
                   mesh_elements=len(mapping), component_count=len(components), skipped=dict(skipped))
    return issues, mapping, components, summary


def compare_integrity(left, right, expand, fallback, limit):
    if type(limit) is not int or limit < 0:
        raise ValueError("integrity limit must be a nonnegative integer")
    old, previous, a, baseline = inspect(left, expand, fallback["baseline"])
    new, current, b, candidate = inspect(right, expand, fallback["candidate"])
    forward, reverse = defaultdict(set), defaultdict(set)
    for key, origin in previous.items():
        if key in current:
            destination = current[key]
            forward[origin].add(destination)
            reverse[destination].add(origin)
    del previous, current

    for summary, groups, links in ((baseline,a,forward), (candidate,b,reverse)):
        ordered = sorted(groups, key=lambda k: (-groups[k]["elements"], k))
        summary["components"] = [dict(groups[k], matches=sorted(links.get(k, ())))
                                 for k in ordered[:limit or None]]
    splits = sum(len(dest) > 1 for dest in forward.values())
    merges = sum(len(src) > 1 for src in reverse.values())
    changes = []
    for label, links, source, target in (("split", forward, a, b), ("merge", reverse, b, a)):
        for anchor in sorted(links):
            if len(links[anchor]) > 1:
                changes.append(dict(event=label, component=source[anchor],
                                    related=[target[k] for k in sorted(links[anchor])]))
    counts, checks = Counter(), defaultdict(Counter)

    def findings():
        for status, side in (("new", new), ("existing", new), ("resolved", old)):
            for key in side:
                if status == "resolved" and key in new:
                    continue
                if status != "resolved" and (key in old) != (status == "existing"):
                    continue
                counts[status] += 1
                checks[status][key[0]] += 1
                yield status, key

    def order(item):
        status, (code, kind, ident, field, group, value) = item
        return (("new","resolved","existing").index(status),
                ("missing reference","duplicate connectivity","mesh orphan").index(code),
                kind, str(ident), field, group, value)

    ordered = nsmallest(limit, findings(), key=order) if limit else sorted(findings(), key=order)
    rows = []
    for status, key in ordered:
        code, kind, ident, field, group, value = key
        rows.append(dict(status=status, check=code, kind=kind, id=ident, field=field,
                         target=group, value=value, baseline=old.get(key), candidate=new.get(key)))
    return dict(baseline=baseline, candidate=candidate, counts=dict(counts), checks=dict(checks),
                splits=splits, merges=merges, topology=changes[:limit or None], records=rows,
                omitted=sum(counts.values())-len(rows), limit=limit)


def print_integrity(review):
    a, b = review["baseline"], review["candidate"]
    print(f"Integrity findings {a['total']} -> {b['total']}  {review['counts']}")
    print(f"Mesh components {a['component_count']} -> {b['component_count']}  "
          f"splits {review['splits']}  merges {review['merges']}")
    for side in ("baseline","candidate"):
        if review[side]["skipped"]:
            print("  Incomplete coverage", side, review[side]["skipped"])
    for row in review["records"][:20]:
        target = f"{row['field']} -> {row['target']} {row['value']}" if row["target"] else ""
        print(f"  {row['status']} {row['check']} {row['kind']} {row['id']} {target} "
              f"[{row['candidate'] or row['baseline']}]")
    if review["omitted"] or len(review["records"]) > 20:
        print("  Use --integrity-limit 0 --json for all findings.")
