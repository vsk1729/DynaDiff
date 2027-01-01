"""Compare declared restraint inputs and explicitly selected dummy landmarks."""
from collections import Counter, defaultdict
from functools import lru_cache
from heapq import nlargest, nsmallest
import math

from dynadiff_contacts import finite_set
from dynadiff_materials import curve, overlay

BELT = "ELEMENT_SEATBELT"
BELT_CURVES = {"llcid", "ulcid", "ptlcid", "lcfl", "lcnffd", "lcnffs"}
BAG_CURVES = {"lcid", "lciddr", "lct", "lcmt", "lcdt", "lcc23", "lca23", "lccp23",
              "lcap23", "lcefr", "lcbf", "lcidm", "lcidt", "lcidm0"}
NODE_FIELDS = ("n1", "n2", "n3", "n4", "n5", "n6", "nid1", "nid2", "nid3", "sbrnid", "pnode")


def family(kind):
    if "SEATBELT" in kind or kind == "DATABASE_SBTOUT":
        return "Seatbelts"
    if "AIRBAG" in kind or kind.startswith("DATABASE_ABSTAT"):
        return "Airbags"
    if kind.startswith(("CONSTRAINED_JOINT_", "CONSTRAINED_NODAL_RIGID_BODY")):
        return "Joints and rigid bodies"


def position(deck, nid, expand):
    raw = deck.get(("NODE", nid))
    if raw:
        data = expand("NODE", raw[0])
        return tuple(data[c] for c in "xyz")


def movement(nid, a, b, tol):
    if a is None or b is None:
        return None
    delta = [y-x for x,y in zip(a,b)]
    if max(map(abs,delta)) <= tol:
        return None
    return dict(nid=nid, delta=delta, distance=math.dist(a,b))


def dummy(matches):
    if len(matches) != 1:
        return None, "missing or repeated node set"
    data, src = matches[0]
    members = finite_set(data)
    if members is None or not ("members" in data or "ranges" in data):
        return None, "unresolved or oversized node set"
    return dict(source=src, members=members), None


def landmarks(left, right, sid, expand, tol, sets):
    a, wa = dummy(sets[0][str(sid)])
    b, wb = dummy(sets[1][str(sid)])
    warnings = [f"{side} · {w}" for side,w in (("baseline",wa),("candidate",wb)) if w]
    row = dict(group="Dummy", kind="SET_NODE_LIST", id=sid, status="unchanged",
               baseline=a and a["source"], candidate=b and b["source"], warnings=warnings,
               fields={}, curves={}, evidence=[])
    if not a or not b:
        row["status"] = "unresolved"
        return row
    x,y = a["members"], b["members"]
    row["members"] = dict(baseline=len(x), candidate=len(y), lost=len(x-y), gained=len(y-x),
                          lost_examples=nsmallest(10,x-y), gained_examples=nsmallest(10,y-x))
    if x != y:
        row["status"] = "modified"
        row["evidence"].append(f"Lost {len(x-y)} {row['members']['lost_examples']} · gained {len(y-x)} {row['members']['gained_examples']}")
    for side, deck, ids in (("baseline",left,x),("candidate",right,y)):
        missing = [i for i in ids if ("NODE",i) not in deck]
        if missing:
            warnings.append(f"{side} · {len(missing)} missing nodes {nsmallest(5,missing)}")
    count = 0
    def shifts():
        nonlocal count
        for nid in x & y:
            change = movement(nid, position(left,nid,expand), position(right,nid,expand), tol)
            if change:
                count += 1
                yield change
    row["largest"] = nlargest(10, shifts(), key=lambda r:(r["distance"], -r["nid"]))
    row["moved"] = count
    if count:
        peak = row["largest"][0]
        row["evidence"].append(f"{count} moved · maximum {peak['distance']:.6g} at node {peak['nid']} · ΔXYZ {peak['delta']}")
        if x == y:
            row["status"] = "indirect"
    return row


def compare_restraints(left, right, changes, expand, dummy_sets, tol):
    dummy_sets = tuple(dummy_sets)
    if any(type(s) is not int or s < 1 for s in dummy_sets):
        raise ValueError("dummy set IDs must be positive integers")
    # Index all requested sets in one pass per revision, even for many landmark groups.
    keys, sets = set(), [defaultdict(list), defaultdict(list)]
    requested = {str(sid) for sid in dummy_sets}
    for deck, groups in zip((left,right),sets):
        for key in deck:
            kind, ident = key
            if kind in ("NODE", "ELEMENT_SHELL", "ELEMENT_BEAM", "ELEMENT_SOLID"):
                continue
            if family(kind):
                keys.add(key)
            elif requested and kind in ("SET_NODE_LIST","SET_NODE_LIST_GENERATE","SET_NODE_LIST_GENERATE_INCREMENT"):
                token = str(ident).split()[0]
                if token in requested:
                    groups[token].append(deck[key])
    rows = [landmarks(left,right,s,expand,tol,sets) for s in sorted(set(dummy_sets))]
    scope = ["Joints and rigid bodies can also belong to vehicle systems."]
    if not dummy_sets:
        scope.append("Select --dummy-set NSID to review dummy node motion.")
    direct = {(c["kind"],c["id"]):c for c in changes if family(c["kind"])}
    # Compare explicit links one hop at a time. Belt elements and retractors can reference each other.
    links = {
        BELT: {"sbrid": BELT+"_RETRACTOR"},
        BELT+"_RETRACTOR": {"sbid": BELT, **{f"sid{i}": BELT+"_SENSOR" for i in range(1,5)}},
        BELT+"_PRETENSIONER": {"sbrid": BELT+"_RETRACTOR",
                               **{f"sbsid{i}": BELT+"_SENSOR" for i in range(1,5)}},
        BELT+"_SLIPRING": {"sbid1": BELT, "sbid2": BELT},
    }

    @lru_cache(None)
    def history(x,y):
        a,b = curve(left,x) if x else None, curve(right,y) if y else None
        pair = overlay(a,b)
        problems = [f"{side} · {data['warning']}" for side,data in (("baseline",a),("candidate",b))
                    if data and data["warning"]]
        if a and b and not problems and not pair["overlap"]:
            problems.append("No shared curve interval")
        return dict(baseline=x, candidate=y, peak=pair["peak"], overlap=pair["overlap"],
                    changed=(a and a["points"]) != (b and b["points"]), warnings=problems)

    counts = Counter(row["status"] for row in rows)
    for kind, ident in sorted(keys, key=lambda k:(k[0],str(k[1]))):
        key = kind, ident
        a,src = left.get(key,({},None))
        b,dst = right.get(key,({},None))
        group = family(kind)
        change = direct.get(key, {})
        status = change.get("status","unchanged")
        evidence, warnings, curves = [], [], {}
        row = dict(kind=kind, id=ident, group=group, status=status, baseline=src, candidate=dst,
                   fields=change.get("fields",{}), evidence=evidence, warnings=warnings, curves=curves)
        if any("line[1]" in d or "present" in d for d in (a,b)):
            warnings.append("Text-only block · inspect the ordinary diff")
            counts[status] += 1
            rows.append(row)
            continue
        for field, target in links.get(kind,{}).items():
            for side, deck, data in (("baseline",left,a),("candidate",right,b)):
                ref = data.get(field)
                if ref and (target,ref) not in deck:
                    warnings.append(f"{side} · unresolved {field.upper()} → {target} {ref}")
            ref = a.get(field)
            if ref and ref == b.get(field) and (target,ref) in direct:
                evidence.append(f"{field.upper()} → {target} {ref} · {direct[target,ref]['status']}")
        if group in ("Seatbelts","Airbags") or kind.startswith("CONSTRAINED_JOINT_STIFFNESS"):
            roles = BELT_CURVES if group == "Seatbelts" else BAG_CURVES
            if group == "Joints and rigid bodies":
                roles = {k for k in a.keys() | b.keys() if k.startswith(("lcid","dlcid"))}
            for field in sorted(roles & (a.keys() | b.keys())):
                x,y = a.get(field),b.get(field)
                if not (x or y):
                    continue
                info = history(x,y)
                curves[field] = info
                warnings.extend(f"{field.upper()} · {note}" for note in info["warnings"])
                if info["changed"] or x != y:
                    peak = info["peak"]
                    note = f" · peak Δ {peak['delta']:.6g} at X={peak['x']:.6g}" if peak else ""
                    evidence.append(f"{field.upper()} {x} → {y}{note}")
        if kind.startswith((BELT, "CONSTRAINED_JOINT_", "CONSTRAINED_NODAL_RIGID_BODY")):
            points = [{},{}]
            for field in NODE_FIELDS:
                if not (a.get(field) or b.get(field)):
                    continue
                for i,(deck,data,side) in enumerate(((left,a,"baseline"),(right,b,"candidate"))):
                    nid = data.get(field)
                    if nid:
                        points[i][field] = position(deck,nid,expand)
                        if points[i][field] is None:
                            warnings.append(f"{side} · missing {field.upper()} node {nid}")
                if a.get(field) == b.get(field):
                    shift = movement(a.get(field),points[0].get(field),points[1].get(field),tol)
                    if shift:
                        evidence.append(f"{field.upper()} node {shift['nid']} moved {shift['distance']:.6g} · ΔXYZ {shift['delta']}")
            if kind == BELT:
                lengths = [math.dist(p["n1"],p["n2"]) if p.get("n1") and p.get("n2") else None for p in points]
                row["chord"] = dict(baseline=lengths[0],candidate=lengths[1],
                                    delta=lengths[1]-lengths[0] if None not in lengths else None)
        if status == "unchanged" and evidence:
            row["status"] = "indirect"
        counts[row["status"]] += 1
        if row["status"] != "unchanged" or warnings:
            rows.append(row)
    return dict(counts=dict(counts), scope=scope, records=rows)


def print_restraints(review):
    print("Occupant and restraint inputs ·", review["counts"])
    for note in review["scope"]:
        print(" ",note)
    for r in review["records"]:
        print(f"  {r['status']} · {r['group']} · {r['kind']} {r['id']}")
        for message in r["evidence"] + r["warnings"]:
            print("    ",message)
        if "chord" in r:
            print("    N1–N2 distance",r["chord"]["baseline"],"→",r["chord"]["candidate"])
