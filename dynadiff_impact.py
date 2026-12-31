"""Trace explicit, typed input references independently in each deck."""
from collections import Counter, defaultdict, deque
from struct import Struct

from dynadiff_cards import resolve, RawCard

MESH = {"ELEMENT_SHELL", "ELEMENT_SOLID", "ELEMENT_BEAM"}
SETS = {"SET_NODE_LIST", "SET_PART_LIST", "SET_SHELL_LIST", "SET_SEGMENT"}
SURFACES = {0: "SET_SEGMENT", 1: "SET_SHELL_LIST", 2: "SET_PART_LIST",
            3: "PART", 4: "SET_NODE_LIST"}
CURVES = {
    "MAT_024": ("lcss", "lcsr"), "MAT_123": ("lcss", "lcsr"),
    "MAT_057": ("lcid",), "MAT_ADD_DAMAGE_GISSMO": ("lcsdg", "lcregd", "lcsrs"),
    "LOAD_NODE_SET": ("lcid",), "LOAD_NODE_POINT": ("lcid",),
    "LOAD_RIGID_BODY": ("lcid",), "BOUNDARY_PRESCRIBED_MOTION_SET": ("lcid",),
    "BOUNDARY_PRESCRIBED_MOTION_NODE": ("lcid",),
    "BOUNDARY_PRESCRIBED_MOTION_RIGID": ("lcid",),
}
PID = Struct("<q")


def family(kind):
    """Use the parser's actual identifier column, not a numeric ID alone."""
    if kind in ("MAT_024", "MAT_100"):
        return "MID"
    if kind in ("SECTION_SHELL", "SECTION_BEAM", "SECTION_SOLID"):
        return "SECID"
    if kind in ("PART", "DEFINE_CURVE"):
        return kind
    base = kind.removesuffix("_GENERATE_INCREMENT").removesuffix("_GENERATE")
    if base in SETS:
        return base
    if kind.startswith(("MAT_", "SECTION_", "PART_")):
        try:
            layout = resolve(kind)[1]
        except RawCard:
            return None
        if layout and layout[0]:
            name = layout[0][0][0]
            if kind.startswith("MAT_") and name == "mid":
                return "MID"
            if kind.startswith("SECTION_") and name == "secid":
                return "SECID"
    return None


def graph(deck):
    """Reverse links from a referenced entity to the records consuming it."""
    edges = defaultdict(list)
    parts, counts, samples, families = {}, defaultdict(Counter), defaultdict(list), {}

    for (kind, ident), (data, src) in deck.items():
        if kind == "NODE":
            continue
        if kind in MESH:
            pid = PID.unpack_from(data)[0] if isinstance(data, bytes) else data["pid"]
            counts[pid][kind] += 1
            if len(samples[pid]) < 5:
                samples[pid].append([kind, ident])
            continue
        if kind not in families:
            families[kind] = family(kind)
        target = (families[kind] or kind, ident)

        def link(group, value, field):
            if isinstance(value, int) and value > 0:
                edges[group, value].append((target, kind, field, src))

        if kind == "PART" or (kind.startswith("PART_") and isinstance(ident, int)
                              and "mid" in data and "secid" in data):
            target = ("PART", ident)
            parts[ident] = (data.get("title", ""), src)
            link("MID", data.get("mid"), "mid")
            link("SECID", data.get("secid"), "secid")
        if kind in CURVES:
            for field in CURVES[kind]:
                link("DEFINE_CURVE", data.get(field), field)
        if kind == "SET_PART_LIST":
            for pid in sorted(set(data.get("members", []))):
                link("PART", pid, "members")
        if kind.startswith("CONTACT_"):
            for field in ("surfa", "surfb"):
                group = SURFACES.get(data.get(field+"typ"))
                if group:
                    link(group, data.get(field), field)
        if kind.startswith(("RIGIDWALL_", "BOUNDARY_", "CONSTRAINED_", "LOAD_")):
            for field in ("nsid", "nsidex"):
                link("SET_NODE_LIST", data.get(field), field)
            # The parser moves identity fields out of the data dictionary.
            if kind == "BOUNDARY_SPC_SET":
                sid = str(ident).split(" (repeat")[0]
                if sid.isdigit():
                    link("SET_NODE_LIST", int(sid), "nsid")
            if kind in ("LOAD_NODE_SET", "BOUNDARY_PRESCRIBED_MOTION_SET",
                        "CONSTRAINED_EXTRA_NODES_SET") and "/" in str(ident):
                keys = str(ident).split(" (repeat")[0].split("/")
                index = 1 if kind == "CONSTRAINED_EXTRA_NODES_SET" else 0
                if keys[index].isdigit():
                    link("SET_NODE_LIST", int(keys[index]), "nsid")
    return edges, parts, counts, samples


def analyze(left, right, changes):
    """Keep source-specific links and deduplicate mesh counts by PID per revision."""
    roots = []
    for c in changes:
        kind, ident = c["kind"], c["id"]
        if not isinstance(ident, int):
            continue
        group = family(kind)
        if not group and kind.startswith("PART_"):
            if any("secid" in deck.get((kind, ident), ({},))[0] for deck in (left, right)):
                group = "PART"
        if group:
            roots.append((group, dict(kind=kind, id=ident, status=c["status"],
                                      fields=list(c["fields"]))))
    summary = {}
    for side, deck in (("baseline", left), ("candidate", right)):
        edges, parts, counts, samples = graph(deck) if roots else ({}, {}, {}, {})
        union = set()
        for group, entry in roots:
            kind, ident = entry["kind"], entry["id"]
            record = deck.get((kind, ident))
            if record is None:
                entry[side] = None
                continue
            source = (group, ident)
            queue, seen, pids, links = deque([source]), {source}, set(), []
            if group == "PART":
                pids.add(ident)
            if kind == "SET_PART_LIST":
                # Members are in scope for this root only. Never fan out from
                # one changed member to all the other parts of a contact set.
                pids.update(i for i in record[0].get("members", []) if i > 0)
            while queue:
                node = queue.popleft()
                for target, keyword, field, location in edges.get(node, ()):
                    links.append(dict(via=list(node), kind=keyword, id=target[1],
                                      field=field, source=location))
                    if target[0] == "PART":
                        pids.add(target[1])
                    if target not in seen:
                        seen.add(target)
                        queue.append(target)
            union.update(pids)
            entry[side] = dict(source=record[1], pids=sorted(pids), links=links,
                               elements=sum(sum(counts.get(p, {}).values()) for p in pids))
        details = []
        for pid in sorted(union):
            title, src = parts.get(pid, ("", None))
            details.append(dict(pid=pid, title=title, source=src, counts=dict(counts.get(pid, {})),
                                sample=samples.get(pid, [])))
        summary[side] = dict(parts=details, elements=sum(sum(p["counts"].values()) for p in details))
    return dict(roots=[entry for _, entry in roots], summary=summary,
                untraced=len(changes)-len(roots))
