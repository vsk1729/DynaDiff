"""Failure input review. No solver defaults, extrapolation or damage prediction."""
from collections import Counter, defaultdict

from dynadiff_impact import family, MESH, PID
from dynadiff_materials import numeric, overlay, resolve_link

ADD = {"MAT_ADD_DAMAGE_GISSMO", "MAT_ADD_DAMAGE_GISSMO_STOCHASTIC",
       "MAT_ADD_EROSION", "MAT_ADD_EROSION_OLD", "MAT_ADD_DAMAGE_DIEM",
       "MAT_ADD_GENERALIZED_DAMAGE"}
FIELDS = {
    "MAT_003": "fs",
    "MAT_015": "dtf spall d1/beta d2/wc d3/dc d4/gamma d5 erod efmin numint dmodel",
    "MAT_024": "fail tdel",
    "MAT_081": "eppf tdel eppfr lcdm numint",
    "MAT_089": "eftx lcfail numint",
    "MAT_098": "psfail",
    "MAT_100": "dt tfail",
    "MAT_123": "fail tdel epsthin epsmaj numint",
    "MAT_187": "numint incdam lcid_d epfail incfail",
    "MAT_224": "numint lcf lcg lch lci failopt numavg ncyfail erode lcps",
}
LINKS = ("lcsdg", "lcregd", "lcreg", "lcsrs", "lcsoft", "lcdlim",
         "lcfld", "lceps12", "lceps13", "lcepsmx", "lcdm", "lcfail", "lcid_d")


def inventory(deck):
    cards, parts, counts, bases = {}, defaultdict(list), Counter(), defaultdict(list)
    for (kind, key), (data, source) in deck.items():
        if kind in MESH:
            counts[PID.unpack_from(data)[0] if isinstance(data, bytes) else data.get("pid")] += 1
        elif kind == "PART" or kind.startswith("PART_"):
            if "mid" in data:
                parts[data["mid"]].append(key)
        elif kind.startswith("MAT_"):
            if not kind.startswith("MAT_ADD_") and family(kind) == "MID":
                bases[key].append(kind)
            if (kind not in ADD and kind not in FIELDS) or str(key).startswith("block "):
                continue
            selected = {k: v for k, v in data.items() if k != "title" and
                        (kind in ADD or k in FIELDS[kind].split() or
                         (kind == "MAT_100" and k.startswith("card2.")))}
            cards[kind, key] = selected, source
    return cards, parts, counts, bases


def inspect(deck, inv, key):
    kind, mid = key
    cards, parts, counts, bases = inv
    if key not in cards:
        return {}, None, {}, [], 0, []
    fields, source = cards[key]
    warnings, curves = [], {}
    if not isinstance(mid, int):
        warnings.append("Repeated or unresolved material ID. Part attribution unavailable")
    elif len(bases[mid]) != 1:
        warnings.append("Missing or ambiguous base material")
    for name, value in fields.items():
        if isinstance(value, str) and "&" in value:
            warnings.append(f"{name.upper()} unresolved parameter")
    for field in LINKS:
        cid = fields.get(field)
        if cid:
            curves.update(resolve_link(deck, field, cid, field == "lcsdg"))
    for role, line in curves.items():
        if line["warning"]:
            warnings.append(f"{role.upper()} {line['label']} · {line['warning']}")
    pids = sorted(parts[mid], key=str) if isinstance(mid, int) else []
    return fields, source, curves, pids, sum(counts[p] for p in pids), warnings


def signature(line):
    if line:
        return line["points"], line["warning"], line.get("lcid")


def compare_failure(left, right):
    old, new = inventory(left), inventory(right)
    items = []
    for key in sorted(old[0].keys() | new[0].keys(), key=str):
        kind, mid = key
        a, src, ca, pa, na, wa = inspect(left, old, key)
        b, dst, cb, pb, nb, wb = inspect(right, new, key)
        if not a and not b and kind not in ADD:
            continue
        fields, curves = {}, {}
        warnings = ["Baseline · " + w for w in wa] + ["Candidate · " + w for w in wb]
        for name in sorted(a.keys() | b.keys()):
            x, y = a.get(name), b.get(name)
            delta = y-x if numeric(x) and numeric(y) and name not in LINKS else None
            fields[name] = dict(baseline=x, candidate=y, delta=delta if numeric(delta) else None)
        for role in sorted(ca.keys() | cb.keys()):
            x, y = ca.get(role), cb.get(role)
            pair = curves[role] = overlay(x, y)
            pair["changed"] = signature(x) != signature(y)
            if pair["peak"]:
                for label, func in (("minimum", min), ("maximum", max)):
                    pos, value = func(pair["difference"], key=lambda p: p[1])
                    pair[label] = dict(x=pos, delta=value)
            elif x and y and not x["warning"] and not y["warning"]:
                warnings.append(f"{role.upper()} no comparable interval")
        if not src:
            status = "added"
        elif not dst:
            status = "removed"
        elif a != b:
            status = "modified"
        elif any(p["changed"] for p in curves.values()):
            status = "linked"
        elif pa != pb or na != nb:
            status = "usage"
        else:
            status = "unchanged"
        items.append(dict(kind=kind, mid=mid, status=status, properties=fields, curves=curves,
                          sources=[src, dst], parts=[pa, pb], elements=[na, nb], warnings=warnings))
    items.sort(key=lambda m: (m["status"] == "unchanged", m["status"] != "linked"))
    return dict(counts=dict(Counter(m["status"] for m in items)), items=items)


def print_failure(report):
    print(f"Failure input review: {len(report['items'])} cards")
    for item in report["items"]:
        if item["status"] == "unchanged" and not item["warnings"]:
            continue
        print(f"  {item['kind']} MID {item['mid']} {item['status']}  PID {item['parts']}  elements {item['elements']}")
        for field, p in item["properties"].items():
            if p["baseline"] != p["candidate"]:
                print(f"    {field.upper()} {p['baseline']} -> {p['candidate']}")
        for role, pair in item["curves"].items():
            if pair["changed"]:
                peak = pair["peak"]
                print("   ", role.upper(), f"peak delta {peak['delta']:+.6g} at X={peak['x']:.6g}"
                      if peak else "no comparable interval")
        for message in item["warnings"]:
            print("    Warning:", message)
