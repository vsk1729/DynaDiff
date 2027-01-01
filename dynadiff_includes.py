"""Compare resolved include occurrences, entity sources and cross-file references."""
from collections import Counter, defaultdict, deque

from dynadiff_impact import MESH, family, graph


def owner(source, root):
    path = source.rsplit(":", 1)[0]
    return "." if path == root else path


def hierarchy(entries):
    files, stack = {}, []
    for entry in entries:
        depth = entry["depth"]
        path = entry["path"] if depth else "."
        del stack[depth:]
        info = files.setdefault(path, dict(parents=[], children=[], search=[], entities=0,
                                           edits=0, incoming=0, outgoing=0))
        if stack:
            parent = stack[-1]
            files[parent]["children"].append(path)
            info["parents"].append(parent)
        info["search"].extend(entry["search"])
        stack.append(path)
    return files


def dependencies(deck, files, root, expand):
    """Group reference counts by consumer, provider and target family."""
    edges = defaultdict(lambda: dict(count=0, examples=[]))
    unresolved, providers = Counter(), defaultdict(list)
    families = {}
    for (kind, ident), (data, src) in deck.items():
        path = owner(src, root)
        files[path]["entities"] += 1
        if kind == "NODE" or kind in MESH or not isinstance(ident, int) or kind.startswith("MAT_ADD_"):
            continue
        if kind not in families:
            families[kind] = family(kind)
        group = families[kind]
        if kind.startswith("PART_") and "mid" in data and "secid" in data:
            group = "PART"
        if group:
            providers[group, ident].append(path)

    def link(src, dst, group, ident, kind, key, field):
        if dst is None:
            unresolved[group] += 1
        elif src != dst:
            edge = edges[src, dst, group]
            edge["count"] += 1
            if len(edge["examples"]) < 5:
                edge["examples"].append(f"{kind} {key}.{field} → {group} {ident}")

    refs = graph(deck)[0]
    for (group, ident), consumers in refs.items():
        targets = providers.get((group, ident), [])
        dst = targets[0] if len(targets) == 1 else None
        for key, kind, field, src in consumers:
            link(owner(src, root), dst, group, ident, kind, key[1], field)
    # Avoid storing a separate graph node for each element or mesh node.
    slots = tuple(f"n{i}" for i in range(1, 9))
    for (kind, eid), (raw, src) in deck.items():
        if kind not in MESH:
            continue
        data, path = expand(kind, raw), owner(src, root)
        pid = data["pid"]
        targets = providers.get(("PART", pid), [])
        link(path, targets[0] if len(targets) == 1 else None, "PART", pid, kind, eid, "pid")
        for field in slots:
            nid = data.get(field)
            if nid:
                node = deck.get(("NODE", nid))
                link(path, owner(node[1], root) if node else None, "NODE", nid, kind, eid, field)
    return edges, dict(unresolved)


def propagation(files, edges, changed):
    """Follow reverse references and include parents, retaining one shortest route."""
    reverse = defaultdict(set)
    for consumer, provider, _ in edges:
        reverse[provider].add(consumer)
    routes = {}
    queue = deque(sorted(changed.intersection(files)))
    seen = set(queue)
    while queue:
        path = queue.popleft()
        parents = set(files[path]["parents"])
        for target in sorted(parents | reverse[path]):
            if target not in seen:
                seen.add(target)
                queue.append(target)
                routes[target] = dict(via=path, relation="includes" if target in parents else "references")
    return routes


def compare_includes(left, right, report, expand):
    sides = ("baseline", "candidate")
    audits = [report["audit"][s]["includes"] for s in sides]
    roots = [entries[0]["path"] for entries in audits]
    a, b = [hierarchy(entries) for entries in audits]
    old, missing_a = dependencies(left, a, roots[0], expand)
    new, missing_b = dependencies(right, b, roots[1], expand)
    moves = {}
    for key, (_, src) in left.items():
        other = right.get(key)
        if other is None:
            continue
        if src == other[1] and roots[0] == roots[1]:
            continue
        x, y = owner(src, roots[0]), owner(other[1], roots[1])
        if x == y:
            continue
        a[x]["outgoing"] += 1
        b[y]["incoming"] += 1
        move = moves.setdefault((x, y), dict(baseline=x, candidate=y, count=0, examples=[]))
        move["count"] += 1
        if len(move["examples"]) < 5:
            move["examples"].append(f"{key[0]} {key[1]}")
    for change in report["changes"]:
        for side, files, root in zip(sides, (a,b), roots):
            if change[side]:
                files[owner(change[side], root)]["edits"] += 1

    links, relinked = [], set()
    for key in sorted(old.keys() | new.keys()):
        src, dst, group = key
        x, y = old.get(key), new.get(key)
        status = ("added" if not x else "removed" if not y else
                  "modified" if x["count"] != y["count"] else "unchanged")
        links.append(dict(consumer=src, provider=dst, group=group, baseline=x, candidate=y, status=status))
        if status != "unchanged":
            relinked.add(src)

    records, direct = [], set()
    for path in sorted(a.keys() | b.keys()):
        x, y = a.get(path), b.get(path)
        tags = []
        if x and y:
            if Counter(x["parents"]) != Counter(y["parents"]):
                tags.append("parents")
            if Counter(x["children"]) != Counter(y["children"]):
                tags.append("children")
            elif x["children"] != y["children"]:
                tags.append("order")
            if x["search"] != y["search"]:
                tags.append("search paths")
            if x["edits"] or y["edits"]:
                tags.append("content")
            if x["outgoing"] or y["incoming"]:
                tags.append("ownership")
            if path in relinked:
                tags.append("dependencies")
        status = "added" if not x else "removed" if not y else "modified" if tags else "unchanged"
        if status != "unchanged":
            direct.add(path)
        records.append(dict(path=path, status=status, tags=tags, baseline=x, candidate=y))
    via_a, via_b = propagation(a, old, direct), propagation(b, new, direct)
    counts = Counter()
    for row in records:
        path = row["path"]
        if path in via_a or path in via_b:
            row.update(status="indirect", routes=dict(baseline=via_a.get(path), candidate=via_b.get(path)))
        counts[row["status"]] += 1
    unsupported = {}
    for side in sides:
        coverage = report["audit"][side]["coverage"]
        unsupported[side] = sorted({k for stats in coverage.values() for k in stats
                                    if k.startswith("INCLUDE") and k not in
                                    ("INCLUDE", "INCLUDE_PATH", "INCLUDE_PATH_RELATIVE")})
    return dict(changed=bool(direct), counts=dict(counts), files=records, dependencies=links,
                moves=[moves[k] for k in sorted(moves)], unsupported=unsupported,
                unresolved=dict(baseline=missing_a, candidate=missing_b))


def print_includes(result):
    print("Include review ·", result["counts"], "· . = deck root")
    for row in result["files"]:
        if row["status"] == "unchanged":
            continue
        print(" ", row["status"], row["path"], ", ".join(row["tags"]))
        for side in ("baseline", "candidate"):
            info = row[side]
            if info:
                route = row.get("routes", {}).get(side)
                via = f" · {route['relation']} {route['via']}" if route else ""
                print(f"    {side} · parents {info['parents']} · children {info['children']} · "
                      f"{info['edits']} edits{via}")
                for kind, directory in info["search"]:
                    print(f"      *{kind} · {directory}")
    for move in result["moves"]:
        print(f"  Moved {move['count']} · {move['baseline']} → {move['candidate']} · {move['examples']}")
    for edge in result["dependencies"]:
        counts = [(edge[s] or {}).get("count", 0) for s in ("baseline", "candidate")]
        print(f"  {edge['consumer']} → {edge['provider']} · {edge['group']} {counts[0]} → {counts[1]}")
    for side in ("baseline", "candidate"):
        for name in ("unresolved", "unsupported"):
            if result[name][side]:
                print("  Review scope ·", side, name, result[name][side])
