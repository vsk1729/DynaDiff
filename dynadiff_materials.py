"""Compare explicit input ordinates independently of solver processing."""
from bisect import bisect_left
from collections import defaultdict
from math import isfinite

from dynadiff_impact import CURVES, family


def numeric(value):
    return isinstance(value, (float, int)) and isfinite(value)


def series(label, points=(), warning=None):
    points = list(points)
    if warning:
        points = []
    elif not points or any(len(p) != 2 or not all(map(numeric, p)) for p in points):
        points, warning = [], "Missing or nonnumeric point data"
    elif len(points) < 2 or any(a[0] >= b[0] for a, b in zip(points, points[1:])):
        warning = "Need at least two points with strictly increasing X"
    return dict(label=label, points=points, warning=warning)


def curve(deck, cid):
    label = f"LCID {cid}"
    if not numeric(cid) or cid <= 0 or ("DEFINE_CURVE", cid) not in deck:
        return series(label, warning="Missing or unsupported curve reference")
    data, source = deck["DEFINE_CURVE", cid]
    label += f" · {source}"
    sx, sy, ox, oy = [data.get(k, default) for k, default in
                      (("sfa", 1), ("sfo", 1), ("offa", 0), ("offo", 0))]
    if not all(map(numeric, (sx, sy, ox, oy))) or not sx or not sy or data.get("dattyp"):
        return series(label, warning="Unsupported scale, offset or DATtyp")
    points = []
    for field, pair in data.items():
        if field.startswith("point["):
            if len(pair) != 2 or not all(map(numeric, pair)):
                return series(label, warning="Unresolved point")
            x, y = pair
            points.append([(x + ox) * sx, (y + oy) * sy])
    return series(label, points)


def resolve_link(deck, field, cid, allow_table=False):
    result = {}
    table = deck.get(("DEFINE_TABLE", cid))
    if table and allow_table:
        rows, source = table
        label = f"Table {cid} · {source}"
        if (("DEFINE_CURVE", cid) in deck or rows.get("sfa", 1) != 1
                or rows.get("offa", 0) != 0 or not numeric(cid) or cid <= 0):
            result[field] = series(label, warning="Ambiguous or unsupported table")
            return result
        pairs = {}
        for key, value in rows.items():
            prefix, _, name = key.rpartition(".")
            if name in ("value", "lcid"):
                pairs.setdefault(prefix.split(".")[0], {})[name] = value
        rates = [r.get("value") for r in pairs.values()]
        if not rates or not all(map(numeric, rates)) or len(set(rates)) != len(rates):
            result[field] = series(label, warning="Missing or duplicate table values")
            return result
        for rate, row in zip(rates, pairs.values()):
            item = curve(deck, row.get("lcid"))
            if field == "lcsdg":
                item["lcid"] = row.get("lcid")
            item["label"] = label + " · " + item["label"]
            result[f"{field} @ {int(rate) if rate == int(rate) else rate}"] = item
    else:
        result[field] = curve(deck, cid)
    return result


def links(deck, kind, data):
    result = {}
    for field in CURVES.get(kind, ()):
        cid = data.get(field)
        if not cid:
            continue
        result.update(resolve_link(deck, field, cid, field == "lcss"))
    if kind in ("MAT_024", "MAT_123") and not data.get("lcss"):
        stress = "ess" if kind == "MAT_024" else "es"
        points = [[data.get(f"eps{i}"), data.get(f"{stress}{i}")] for i in range(1, 9)
                  if f"eps{i}" in data or f"{stress}{i}" in data]
        if points:
            result["lcss"] = series("Inline EPS / " + stress.upper(), points)
    return result


def ordinate(points, x):
    index = bisect_left(points, x, key=lambda pair: pair[0])
    x1, y1 = points[index]
    if x == x1:
        return y1
    x0, y0 = points[index - 1]
    return y0 + (y1 - y0) * ((x - x0) / (x1 - x0))


def overlay(a, b):
    review = dict(baseline=a, candidate=b, peak=None, overlap=None)
    if not a or not b or a["warning"] or b["warning"]:
        return review
    left, right = a["points"], b["points"]
    lo, hi = max(left[0][0], right[0][0]), min(left[-1][0], right[-1][0])
    if lo >= hi:
        return review
    knots = sorted({x for points in (left, right) for x, _ in points if lo <= x <= hi})
    delta = [[x, ordinate(right, x) - ordinate(left, x)] for x in knots]
    if not all(numeric(y) for _, y in delta):
        return review
    x, y = max(delta, key=lambda pair: abs(pair[1]))
    review.update(overlap=[lo, hi], peak=dict(x=x, delta=y, absolute=abs(y)), difference=delta)
    return review


def catalog(deck):
    materials, parts = {}, defaultdict(list)
    for (kind, ident), (data, source) in deck.items():
        if kind == "PART":
            parts[data.get("mid")].append(ident)
        elif kind.startswith("MAT_") and family(kind) == "MID":
            materials[kind, ident] = (data, source, links(deck, kind, data))
    return materials, parts


def compare_materials(left, right):
    old, before = catalog(left)
    new, after = catalog(right)
    items = []
    for kind, mid in sorted(old.keys() | new.keys(), key=lambda k: (k[0], isinstance(k[1], str), k[1])):
        a, src, ca = old.get((kind, mid), ({}, None, {}))
        b, dst, cb = new.get((kind, mid), ({}, None, {}))
        props = {}
        for field in sorted(a.keys() | b.keys()):
            x, y = a.get(field), b.get(field)
            diff = None
            if numeric(x) and numeric(y) and field not in CURVES.get(kind, ()):
                if numeric(y - x):
                    diff = y - x
            props[field] = dict(baseline=x, candidate=y, delta=diff)
        curves = {k: overlay(ca.get(k), cb.get(k)) for k in sorted(ca.keys() | cb.keys())}
        pids = [sorted(before[mid]) if src else [], sorted(after[mid]) if dst else []]
        changed = (not src or not dst or a != b or pids[0] != pids[1] or ca.keys() != cb.keys()
                   or any(ca[k]["points"] != cb[k]["points"] or
                          ca[k]["warning"] != cb[k]["warning"] for k in ca))
        items.append(dict(kind=kind, mid=mid, title=b.get("title") or a.get("title"),
                          changed=changed, sources=[src, dst], parts=pids,
                          properties=props, curves=curves))
    return sorted(items, key=lambda item: not item["changed"])


def print_materials(items):
    print(f"Material review: {len(items)} cards")
    for item in items:
        for role, pair in item["curves"].items():
            peak = pair["peak"]
            info = (f"peak delta {peak['delta']:+.6g} at X={peak['x']:.6g}" if peak
                    else "no comparable interval")
            warnings = [s["warning"] for s in (pair["baseline"], pair["candidate"])
                        if s and s["warning"]]
            print(f"  {item['kind']} MID {item['mid']} {role.upper()}  {info}", *warnings)
