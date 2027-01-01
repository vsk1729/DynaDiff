"""Review declared load cases and their explicit set and curve dependencies."""
from collections import Counter, defaultdict
from functools import lru_cache
from heapq import nsmallest

from dynadiff_contacts import finite_set
from dynadiff_materials import curve, numeric, overlay, series

GROUPS = {
    "Supports": "BOUNDARY_SPC BOUNDARY_SPC_NODE BOUNDARY_SPC_SET",
    "Prescribed motion": "BOUNDARY_PRESCRIBED_MOTION_NODE BOUNDARY_PRESCRIBED_MOTION_SET BOUNDARY_PRESCRIBED_MOTION_RIGID",
    "Initial velocity": "INITIAL_VELOCITY INITIAL_VELOCITY_NODE INITIAL_VELOCITY_RIGID_BODY INITIAL_VELOCITY_GENERATION",
    "Loads": "LOAD_NODE_POINT LOAD_NODE_SET LOAD_RIGID_BODY LOAD_BODY_X LOAD_BODY_Y LOAD_BODY_Z LOAD_SEGMENT_SET LOAD_SHELL_SET",
    "Rigid walls": "RIGIDWALL_PLANAR RIGIDWALL_PLANAR_MOVING",
}
GROUP = {k: group for group, names in GROUPS.items() for k in names.split()}
SETS = {"nsid": "SET_NODE_LIST", "nsidex": "SET_NODE_LIST",
        "esid": "SET_SHELL_LIST", "ssid": "SET_SEGMENT"}


def index(deck):
    cards, sets, skipped = {}, defaultdict(list), Counter()
    for (kind, ident), (data, source) in deck.items():
        if kind.startswith("SET_"):
            base = kind.removesuffix("_GENERATE_INCREMENT").removesuffix("_GENERATE")
            if base in SETS.values():
                sets[base, str(ident).split()[0]].append(data)
        elif kind.startswith(("BOUNDARY_", "LOAD_", "INITIAL_VELOCITY", "RIGIDWALL_")):
            if kind not in GROUP or "line[1]" in data or "present" in data:
                skipped[kind] += 1
                continue
            fields = {k:v for k,v in data.items() if k not in ("heading", "title")}
            # The generic parser removes fields used as identity keys.
            key = str(ident).split()[0]
            if kind in ("BOUNDARY_SPC_SET", "INITIAL_VELOCITY") and key.isdigit():
                fields.setdefault("nsid", int(key))
            if "/" in key:
                target, dof = map(int, key.split("/"))
                name = "nsid" if kind.endswith("_SET") else "pid" if "RIGID" in kind else "nid"
                fields.update({name:target, "dof":dof})
            cards[kind, ident] = fields, source
    return cards, sets, dict(skipped)


def members(sets, base, sid):
    if sid is None:
        return set()
    rows = sets.get((base, str(sid)), [])
    if len(rows) != 1:
        return None
    return finite_set(rows[0])


def scaled(deck, cid, sf):
    if cid is None:
        return None
    data = curve(deck, cid)
    if data["warning"]:
        return data
    if not numeric(sf):
        return series(data["label"], warning="Unresolved SF")
    return series(data["label"], [[x, y * sf] for x,y in data["points"]])


def compare_loads(left, right):
    old, before, skip_a = index(left)
    new, after, skip_b = index(right)

    @lru_cache(None)
    def membership(base, a, b):
        x, y = members(before, base, a), members(after, base, b)
        info = dict(baseline=a, candidate=b, kind=base)
        for label, values in (("baseline", x), ("candidate", y)):
            info[label + "_count"] = len(values) if values is not None else None
        if x is not None and y is not None:
            for label, values in (("lost", x-y), ("gained", y-x)):
                info[label] = len(values)
                info[label + "_examples"] = nsmallest(10, values)
        return info

    @lru_cache(None)
    def history(a, b, sf_a, sf_b):
        x, y = scaled(left, a, sf_a), scaled(right, b, sf_b)
        pair = overlay(x, y)
        info = dict(baseline=a, candidate=b, peak=pair["peak"], overlap=pair["overlap"])
        for label, data in (("baseline", x), ("candidate", y)):
            if data and data["warning"]:
                info[label + "_warning"] = data["warning"]
        # Compare definitions too, including options outside the plotted ordinates.
        def definition(deck, cid):
            fields = deck.get(("DEFINE_CURVE", cid), ({}, None))[0]
            return {k:v for k,v in fields.items() if k not in ("title", "heading")}
        info["changed"] = definition(left, a) != definition(right, b)
        return info

    records, counts = [], Counter()
    for kind, ident in sorted(old.keys() | new.keys(), key=lambda k:(k[0], str(k[1]))):
        a, src = old.get((kind, ident), ({}, None))
        b, dst = new.get((kind, ident), ({}, None))
        fields = {k:[a.get(k), b.get(k)] for k in sorted(a.keys() | b.keys())
                  if a.get(k) != b.get(k)}
        tags, warnings, targets, curves = [], [], {}, {}
        for field, base in SETS.items():
            x, y = a.get(field) or None, b.get(field) or None
            if x is None and y is None:
                continue
            info = targets[field] = membership(base, x, y)
            if "lost" not in info:
                if (info["baseline_count"] is None) != (info["candidate_count"] is None):
                    tags.append(field.upper() + " availability")
                warnings.append(f"{field.upper()} missing, repeated or unsupported set")
            elif info["lost"] or info["gained"]:
                tags.append(field.upper() + " membership")
            if (src and not x) or (dst and not y):
                warnings.append(f"{field.upper()} implicit scope excluded from counts")
        for field in ("lcid", "lciddr"):
            x, y = a.get(field) or None, b.get(field) or None
            if not (x or y):
                continue
            info = curves[field] = history(x, y, a.get("sf", 1), b.get("sf", 1))
            if info["changed"]:
                tags.append(field.upper() + " definition")
            for side in ("baseline", "candidate"):
                if side + "_warning" in info:
                    warnings.append(f"{side} {field.upper()} · {info[side + '_warning']}")
            if x and y and not info["overlap"] and not any(k.endswith("_warning") for k in info):
                warnings.append(field.upper() + " has no shared interval")
        status = ("added" if not src else "removed" if not dst else "modified" if fields
                  else "indirect" if tags else "unchanged")
        counts[status] += 1
        if status == "unchanged" and not warnings:
            continue
        context = {k:v for k,v in (b if dst else a).items()
                   if k in ("nid", "pid", "dof", "vad", "cid", "sf", "icid", "styp", "vid")
                   or (k.startswith("dof") and v)}
        records.append(dict(context=context, kind=kind, id=ident, group=GROUP[kind], status=status,
                            baseline=src, candidate=dst, fields=fields, tags=tags,
                            sets=targets, curves=curves, warnings=warnings))
    return dict(counts=dict(counts), records=records, skipped=dict(baseline=skip_a, candidate=skip_b))


def print_loads(report):
    print("Boundary conditions and loads ·", report["counts"])
    for row in report["records"]:
        print(f"  {row['status']} · {row['kind']} {row['id']} · {row['candidate'] or row['baseline']}")
        if row["context"]:
            print("    ", " · ".join(f"{k.upper()} {v}" for k,v in row["context"].items()))
        for name, (a,b) in row["fields"].items():
            print(f"    {name.upper()} {a} → {b}")
        for name, info in row["sets"].items():
            if "lost" in info:
                print(f"    {name.upper()} lost {info['lost']} {info['lost_examples']} "
                      f"gained {info['gained']} {info['gained_examples']}")
        for name, info in row["curves"].items():
            peak = info["peak"]
            note = f"scaled peak Δ {peak['delta']:.6g} at X={peak['x']:.6g}" if peak else "no peak"
            print(f"    {name.upper()} {info['baseline']} → {info['candidate']} · {note}")
        for warning in row["warnings"]:
            print("    Review ·", warning)
    for side, skipped in report["skipped"].items():
        if skipped:
            print(f"  Outside load review · {side} · {skipped}")
