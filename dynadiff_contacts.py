"""Compare declared contact inputs without simulating contact search."""
from collections import Counter, defaultdict
from heapq import nsmallest

from dynadiff_impact import SURFACES

FRICTION = set("fs fd dc vc fsf vsf fricsf".split())
PENALTY = set("sfsa sfsb soft sofscl penchk penmax pstiff sldstf dtstif sbopt".split())
DOMAINS = {"PART": "PID", "SET_PART_LIST": "PID", "SET_SHELL_LIST": "shell",
           "SET_NODE_LIST": "node", "SET_SEGMENT": "segment"}
LIMIT = 250000


def finite_set(data):
    """Return distinct declared members. Zero padding is not a node on a triangle."""
    if "segments" in data:
        result = set()
        for row in data["segments"]:
            nodes = row[:4]
            if nodes[-1] in (None, 0, nodes[2]):
                nodes = nodes[:3]
            if not all(isinstance(n, int) and n > 0 for n in nodes):
                return None
            result.add(nodes)
        return result
    if "members" in data:
        values = data["members"]
        return set(values) if all(isinstance(n, int) and n > 0 for n in values) else None
    result, budget = set(), LIMIT
    for row in data.get("ranges", []):
        start, stop, *inc = row
        step = inc[0] if inc else 1
        if start < 1 or step < 1 or stop < start:
            return None
        budget -= (stop - start) // step + 1
        if budget < 0:
            return None
        result.update(range(start, stop + 1, step))
    return result


def resolver(deck):
    groups, contacts, parts = defaultdict(list), {}, set()
    for (kind, ident), (data, src) in deck.items():
        if kind.startswith("CONTACT_"):
            contacts[kind, ident] = (data, src)
        elif kind == "PART" or (kind.startswith("PART_") and "secid" in data and "mid" in data):
            parts.add(ident)
        elif kind.startswith("SET_"):
            base = kind.removesuffix("_GENERATE_INCREMENT").removesuffix("_GENERATE")
            if base in DOMAINS:
                if isinstance(ident, str) and " (repeat " in ident:
                    ident = int(ident.split()[0])
                groups[base, ident].append((data, src))
    cache = {}

    def resolve(group, sid):
        key = group, sid
        if key in cache:
            return cache[key]
        info = dict(group=group, id=sid, domain=DOMAINS.get(group), count=None,
                    source=None, warning=None, missing=0, examples=[])
        members = None
        if not group or not isinstance(sid, int) or sid <= 0:
            info["warning"] = "Implicit or unsupported surface"
        elif group == "PART":
            members = {sid}
        elif len(groups[key]) != 1:
            info["warning"] = "Ambiguous set" if groups[key] else "Missing or unsupported set"
        else:
            values, info["source"] = groups[key][0]
            members = finite_set(values)
            if members is None:
                info["warning"] = "Unsupported members or generated range exceeds limit"
        if members is not None:
            info["count"] = len(members)
            if not members:
                info["warning"] = "Empty explicit set"
            if info["domain"] == "PID":
                missing = members - parts
            elif group == "SET_SEGMENT":
                missing = {n for face in members for n in face if ("NODE", n) not in deck}
            else:
                entity = "NODE" if group == "SET_NODE_LIST" else "ELEMENT_SHELL"
                missing = {n for n in members if (entity, n) not in deck}
            info.update(missing=len(missing), examples=sorted(missing)[:10])
        cache[key] = info, members
        return cache[key]

    return contacts, resolve


def inventory(deck):
    contacts, resolve = resolver(deck)
    records, pids = {}, set()
    incomplete = False
    for key, (data, src) in contacts.items():
        kind, ident = key
        if kind == "CONTACT_EXCLUDE_INTERACTION":
            continue
        single = "SINGLE_SURFACE" in kind or kind in ("CONTACT_AUTOMATIC_SINGLE", "CONTACT_AUTOMATIC_GENERAL")
        sides, sets, issues = {}, {}, []
        if not isinstance(ident, int):
            issues.append("Matched by occurrence")
        for letter in "AB":
            field = "surf" + letter.lower()
            sid, typ = data.get(field), data.get(field+"typ")
            if letter == "B" and single and sid in (None, 0):
                continue
            info, members = resolve(SURFACES.get(typ), sid)
            sides[letter] = dict(info, type=typ)
            sets[letter] = members
            if members is None:
                incomplete = True
            elif info["domain"] == "PID":
                pids.update(members)
            if info["warning"]:
                issues.append(f"{letter} · {info['warning']}")
            if info["missing"]:
                noun = "node" if info["domain"] == "segment" else info["domain"]
                issues.append(f"{letter} · {info['missing']} undefined {noun} IDs")
            if data.get("s"+letter.lower()+"boxid"):
                issues.append(f"{letter} · box restriction not evaluated")
        records[key] = (dict(source=src, heading=data.get("heading"), sides=sides, issues=issues), sets)
    return records, pids, incomplete


def pairs(a, b=None):
    if b is None:
        return len(a) * (len(a)-1) // 2
    return len(a)*len(b) - len(a & b)


def pair_examples(source, other, limit=10):
    """Sample the set difference in disjoint groups, avoiding quadratic work."""
    examples = []
    if len(source) == 1:
        lost = source[0] - other[0]
        if not lost:
            return examples
        sample = nsmallest(limit+1, source[0])
        for x in nsmallest(limit, lost):
            for y in sample:
                if x != y and (y not in lost or x < y):
                    examples.append(sorted((x, y)))
                    if len(examples) == limit:
                        return examples
    else:
        a, b = source
        c, d = other
        for left, right in ((a-c, b), (a & c, b-d)):
            if not left or not right:
                continue
            sample = nsmallest(limit+1, right)
            for x in nsmallest(limit+1, left):
                for y in sample:
                    if x != y:
                        examples.append([x, y])
                        if len(examples) == limit:
                            return examples
    return examples


def interactions(old, new):
    """Count potential PID combinations without materializing a Cartesian product."""
    valid = [r for r in (old, new) if r]
    keys = list(valid[0][1])
    if any(list(sets) != keys or any(s["domain"] != "PID" or s["count"] is None
                                    for s in meta["sides"].values()) for meta, sets in valid):
        return None, None
    a, b = [list(r[1].values()) if r else [set() for _ in keys] for r in (old, new)]
    common = pairs(*(x & y for x, y in zip(a, b)))
    left, right = pairs(*a), pairs(*b)
    counts = dict(baseline=left, candidate=right, lost=left-common, gained=right-common)
    examples = dict(lost=pair_examples(a, b) if left > common else [],
                    gained=pair_examples(b, a) if right > common else [])
    return counts, examples


def compare_contacts(left, right, changes, *, inventories=None):
    if inventories is None:
        inventories = inventory(left), inventory(right)
    (before, p, incomplete_a), (after, q, incomplete_b) = inventories
    direct = {(c["kind"], c["id"]): c["fields"] for c in changes if c["kind"].startswith("CONTACT_")}
    rows = []
    for key in sorted(before.keys() | after.keys(), key=lambda k: (k[0], str(k[1]))):
        a, b = before.get(key), after.get(key)
        fields, sides, tags = direct.get(key, {}), {}, []
        if a and b:
            if FRICTION.intersection(fields):
                tags.append("friction")
            if PENALTY.intersection(fields):
                tags.append("penalty")
        for letter in "AB":
            refs = [r[0]["sides"].get(letter) if r else None for r in (a, b)]
            if not any(refs):
                continue
            if refs[0] and refs[1] and any(refs[0][k] != refs[1][k]
                                           for k in ("warning", "missing", "examples")):
                tags.append("definition change")
            domains = {s["domain"] for s in refs if s}
            if len(domains) != 1 or any(s and s["count"] is None for s in refs):
                sides[letter] = None
                tags.append("unresolved" if len(domains) == 1 else "domain change")
                continue
            x, y = [r[1].get(letter, set()) if r else set() for r in (a, b)]
            sides[letter] = dict(domain=domains.pop(), lost=sorted(x-y), gained=sorted(y-x))
            if sides[letter]["lost"]:
                tags.append("loss")
            if sides[letter]["gained"]:
                tags.append("gain")
        if (a and a[0]["issues"]) or (b and b[0]["issues"]):
            tags.append("review")
        changed = fields or set(tags).intersection({"loss", "gain", "definition change", "domain change"})
        status = "added" if not a else "removed" if not b else "modified" if changed else "unchanged"
        counts, examples = interactions(a, b)
        rows.append(dict(kind=key[0], id=key[1], status=status, fields=fields,
                         tags=sorted(set(tags)), sides=sides, pairs=counts, pair_examples=examples,
                         baseline=a and a[0], candidate=b and b[0]))
    rows.sort(key=lambda r: (r["status"] == "unchanged", "loss" not in r["tags"]))
    partial = incomplete_a or incomplete_b or any("domain change" in r["tags"] for r in rows)
    return dict(baseline=len(before), candidate=len(after), counts=dict(Counter(r["status"] for r in rows)),
                lost_pids=None if partial else sorted(p-q),
                gained_pids=None if partial else sorted(q-p), records=rows)


def print_contacts(review):
    print(f"Contact records {review['baseline']} -> {review['candidate']}")
    for field in ("lost_pids", "gained_pids"):
        ids = review[field]
        print(" ", field, "unresolved" if ids is None else f"{len(ids)} {ids[:10]}")
    for row in review["records"]:
        if row["status"] != "unchanged" or row["tags"]:
            print(f"  {row['kind']} {row['id']} {row['status']}", *row["tags"])
            for letter, side in row["sides"].items():
                if side and (side["lost"] or side["gained"]):
                    print(f"    {letter} {side['domain']} lost {len(side['lost'])} "
                          f"{side['lost'][:10]}, gained {len(side['gained'])} {side['gained'][:10]}")
            for name in ("baseline", "candidate"):
                if row[name] and row[name]["issues"]:
                    print("   ", name, *row[name]["issues"])
