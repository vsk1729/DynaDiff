"""Layout-driven comparison for short-format keyword blocks.

Explicit rules handle ID cards and repeated records for crash keywords. For the
rest, preserve block order per keyword and label each row using the field index.
No expressions, defaults, or commands from model files are executed.
"""
from functools import lru_cache
import math
import re

from dynadiff_layouts import INDEX, ROWS

ALIASES = {
    "MAT_ELASTIC": "MAT_001", "MAT_PLASTIC_KINEMATIC": "MAT_003",
    "MAT_ELASTIC_PLASTIC_HYDRO": "MAT_010", "MAT_JOHNSON_COOK": "MAT_015",
    "MAT_RIGID": "MAT_020", "MAT_FABRIC": "MAT_034",
    "MAT_LOW_DENSITY_FOAM": "MAT_057", "MAT_CRUSHABLE_FOAM": "MAT_063",
    "MAT_FU_CHANG_FOAM": "MAT_083", "MAT_009": "MAT_NULL",
    "MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY": "MAT_123",
    "CONSTRAINED_NODAL_RIGIDBODY": "CONSTRAINED_NODAL_RIGID_BODY",
}
INDEX = {k.upper(): v for k, v in INDEX.items() if " " not in k}
FLAGS = {k for k, ids in INDEX.items() if k.startswith("CONTROL_")
         and len(ids) == 1 and not ROWS[ids[0]]}
for short in ("HOURGLASS", "PARAMETER"):
    INDEX[short] = INDEX.pop(f"{short}_{short}")

# The identity of an individual record within a repeatable keyword.
RECORDS = {
    "BOUNDARY_SPC": ("nid",), "BOUNDARY_SPC_NODE": ("nid",),
    "BOUNDARY_SPC_SET": ("nsid",), "INITIAL_VELOCITY_NODE": ("nid",),
    "INITIAL_VELOCITY_RIGID_BODY": ("pid",),
    "CONSTRAINED_RIGID_BODIES": ("pidl", "pidc"),
    "CONSTRAINED_RIGID_BODIES_SET": ("pidl", "pidc"),
    "CONSTRAINED_EXTRA_NODES_NODE": ("pid", "nid"),
    "CONSTRAINED_EXTRA_NODES_SET": ("pid", "nsid"),
    "CONSTRAINED_NODAL_RIGID_BODY": ("pid",),
    "LOAD_NODE_POINT": ("nid", "dof"), "LOAD_NODE_SET": ("nsid", "dof"),
    "LOAD_RIGID_BODY": ("pid", "dof"), "DAMPING_PART_STIFFNESS": ("pid",),
    "HOURGLASS": ("hgid",), "DEFINE_BOX": ("boxid",), "DEFINE_VECTOR": ("vid",),
    "DEFINE_COORDINATE_NODES": ("cid",), "ELEMENT_MASS_PART": ("pid",),
    "ELEMENT_SEATBELT_ACCELEROMETER": ("sbacid",),
}
for _key, _ids in INDEX.items():
    if (_key.startswith("ELEMENT_") and len(_ids) == 1 and ROWS[_ids[0]]
            and ROWS[_ids[0]][0][0] == "eid"):
        RECORDS[_key] = ("eid",)

SETS = {"SET_NODE_LIST", "SET_PART_LIST", "SET_SHELL_LIST", "SET_SOLID",
        "SET_BEAM", "SET_DISCRETE"}
NUMBER = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))([+-]\d+)$")
INTEGER = re.compile(r"[+-]?\d+$")
IDENTIFIERS = {
    "mid", "tmid", "secid", "eosid", "pid", "sid", "nsid", "boxid", "cid",
    "did", "vid", "hgid", "eid", "tbid", "tranid", "id", "sbrid", "sbsrid",
    "sbsid", "sbpid", "sbprid", "sbadid", "sensid", "jsid", "fid", "lcid", "psid",
    "desid", "rbid", "setid", "nid", "csid", "bid", "ssid", "sid1",
}
TITLE_FAMILIES = ("MAT_", "SECTION_", "DEFINE_", "SET_", "EOS_", "SENSOR_", "HOURGLASS")
ID_FAMILIES = ("CONTACT_", "RIGIDWALL_", "AIRBAG_", "DATABASE_CROSS_SECTION_",
               "LOAD_", "CONSTRAINED_JOINT_", "BOUNDARY_PRESCRIBED_MOTION")


class RawCard(ValueError):
    """Use conservative line comparison if field mapping would lose information."""


def real(value):
    text = value.upper().replace("D", "E")
    try:
        number = float(text)
    except ValueError:
        # LS-DYNA short notation, for example 7.85-9.
        number = float(NUMBER.sub(r"\1E\2", text))
    if not math.isfinite(number):
        raise ValueError("non-finite number")
    return number


def scalar(value, dtype):
    if dtype == "s":
        return value
    if INTEGER.fullmatch(value):
        return int(value)
    try:
        return real(value)
    except ValueError:
        # Preserve symbolic references and textual options exactly.
        return value


def unpack(line, slots):
    """Decode a short-format row. Never discard data beyond a layout."""
    if not slots:
        raise RawCard("no layout for row")
    if len(slots) == 1 and slots[0][3] == "s":
        return [line.strip()]
    if "," in line:
        values = [v.strip() for v in line.split(",")]
    else:
        values, end = [], 0
        for _, start, width, dtype in slots:
            if line[end:start].strip():
                raise RawCard("data in reserved columns")
            end = start + width
            values.append(line[start:end].strip())
        if any(len(v.split()) > 1 and name[3] != "s" for v, name in zip(values, slots)):
            values = line.split()
        elif line[end:].strip():
            raise RawCard("data beyond fixed-width row")
    if any(values[len(slots):]):
        raise RawCard("additional fields")
    return [scalar(v, slot[3]) if v else None for v, slot in zip(values, slots)]


def named(rows, layout):
    if len(rows) > len(layout):
        raise RawCard("extra rows")
    data, used = {}, set()
    for i, (line, slots) in enumerate(zip(rows, layout), 1):
        for j, (v, slot) in enumerate(zip(unpack(line, slots), slots), 1):
            name = slot[0]
            if not name or name in used or name == "-":
                name = f"card{i}.{j}.{name}"
            used.add(name)
            if v is not None:
                data[name] = v
    return data


def _layout(key):
    return tuple(ROWS[i] for i in INDEX[key])


@lru_cache(maxsize=4096)
def resolve(keyword):
    """Return base, layout, title flag, ID flag and MPP flag."""
    key = keyword
    title = key.startswith(TITLE_FAMILIES) and key.endswith("_TITLE")
    if title:
        key = key[:-6]
    with_id = False
    mpp = False
    if key.startswith(ID_FAMILIES):
        for _ in range(2):
            if key.endswith(("_ID", "_TITLE")):
                with_id = True
                key = key.rsplit("_", 1)[0]
            elif key.startswith("CONTACT_") and key.endswith("_MPP"):
                key, mpp = key[:-4], True
    key = ALIASES.get(key, key)
    m = re.fullmatch(r"MAT_(\d{1,2})", key)
    if m:
        key = ALIASES.get(f"MAT_{int(m[1]):03d}", f"MAT_{int(m[1]):03d}")
    if key not in INDEX or key.startswith(("_", "INCLUDE", "KEYWORD")):
        raise RawCard("unknown or unsupported directive")
    layout = list(_layout(key))
    if not layout:
        raise RawCard("no row definitions")
    # In upstream metadata some optional ID lines are present even when
    # the bare keyword omits them. An MPP airbag has a partition row first.
    if key.startswith(ID_FAMILIES):
        offset = int(key.startswith("AIRBAG_PARTICLE_MPP"))
        if len(layout) > offset:
            hdr = layout[offset]
            if (len(hdr) == 2 and hdr[0][0] in {"id", "cid", "csid"}
                    and hdr[1][0] in {"heading", "title"}):
                layout.pop(offset)
    if key.startswith("CONTACT_") and len(layout) == 3 and layout[0] and layout[0][0][0] == "surfa":
        if "MORTAR" not in key:
            for suffix in "ABCDEFG":
                layout.extend(_layout("_CONTACT_CARD_" + suffix))
    return key, tuple(layout), title, with_id, mpp


def card_id(line):
    if "," in line and INTEGER.fullmatch(line.split(",", 1)[0].strip()):
        left, _, heading = line.partition(",")
    elif INTEGER.fullmatch(line[:10].strip()):
        left, heading = line[:10], line[10:]
    else:
        values = line.strip().split(maxsplit=1)
        left, heading = values[0], " ".join(values[1:])
    if not INTEGER.fullmatch(left.strip()):
        raise RawCard("unresolved identifier")
    return int(left), heading.strip()


def set_fields(key, rows, layout):
    """Explicit lists are compared as multisets. Keep ranges unexpanded."""
    data = named(rows[:1], layout[:1])
    sid = data.pop("sid", None)
    if not isinstance(sid, int):
        raise RawCard("unresolved set ID")
    if key in SETS or key.endswith(("_GENERATE", "_GENERATE_INCREMENT")):
        size = 1 if key in SETS else (3 if key.endswith("_INCREMENT") else 2)
        members = []
        for row in rows[1:]:
            vals = unpack(row, layout[1])
            for pos in range(0, len(vals), size):
                group = vals[pos:pos+size]
                if all(x is None or x == 0 for x in group):
                    continue
                if len(group) != size or any(not isinstance(x, int) for x in group):
                    raise RawCard("unsupported set range or member")
                members.append(group[0] if size == 1 else tuple(group))
        data["members" if size == 1 else "ranges"] = sorted(members)
    else:
        segments = []
        for row in rows[1:]:
            vals = unpack(row, layout[1])
            segments.append(tuple(vals + [None] * (len(layout[1]) - len(vals))))
        data["segments"] = sorted(segments, key=str)
    return sid, data


def identity(data, names):
    if not all(isinstance(data.get(k), int) for k in names):
        raise RawCard("unresolved key fields")
    if len(names) == 1:
        return data.pop(names[0])
    return "/".join(str(data.pop(k)) for k in names)


def initial_state(key, records, layout):
    """Read ordinary short-format integration rows, grouped by EID."""
    result = []
    pos = 0
    while pos < len(records):
        line, source = records[pos]
        pos += 1
        data = named([line], layout)
        eid = identity(data, ("eid",))
        if any(data.get(k) for k in ("nhisv", "ntensr", "large", "nthint",
                                     "nthhsv", "iveflg", "ialegp")):
            raise RawCard("extended state format")
        if key == "INITIAL_STRAIN_SOLID":
            count = 1
        elif key == "INITIAL_STRESS_SOLID":
            count = data.get("nint", 1)
        else:
            a, b = data.get("nplane"), data.get("nthick")
            if not isinstance(a, int) or not isinstance(b, int) or min(a, b) < 1:
                raise RawCard("implicit integration count")
            count = a * b
        if not isinstance(count, int) or count < 1 or count > len(records) - pos:
            raise RawCard("integration count mismatch")
        for i in range(count):
            values = named([records[pos][0]], layout[1:2])
            if not values:
                raise RawCard("missing integration data")
            data.update({f"ip[{i+1}].{k}": v for k, v in values.items()})
            pos += 1
        result.append((key, eid, data, source))
    return "keyed", result


def parse(keyword, records, header):
    """Return comparison mode and (entity, key or None, fields, source) records."""
    key, layout, title, with_id, mpp = resolve(keyword)
    if key in FLAGS and not records:
        return "layout", [(key, None, {"enabled": True}, header)]
    rows = [line for line, _ in records]
    meta = {}
    cid = None
    if title:
        if not rows:
            raise RawCard("missing title")
        meta["title"] = rows.pop(0).strip()
    if with_id:
        offset = int(key.startswith("AIRBAG_PARTICLE_MPP"))
        if len(rows) <= offset or not rows[offset].strip():
            raise RawCard("missing ID line")
        cid, heading = card_id(rows.pop(offset))
        if heading:
            meta["heading"] = heading
    if mpp:
        prepend = _layout("_CONTACT_MPP_1")
        if len(rows) > 1 and rows[1].strip().upper().startswith("MPP2"):
            prepend += _layout("_CONTACT_MPP_2")
        layout = prepend + layout
        key += "_MPP"
    if not rows or not layout or not layout[0]:
        raise RawCard("missing data or layout")
    if key in ("DEFINE_CURVE", "CONTACT_EXCLUDE_INTERACTION") and len(layout) == 2:
        layout = layout[:1] + layout[1:] * (len(rows)-1)
    if key in {"INITIAL_STRESS_SHELL", "INITIAL_STRAIN_SHELL",
               "INITIAL_STRESS_SOLID", "INITIAL_STRAIN_SOLID"}:
        return initial_state(key, records, layout)
    if key in SETS or key == "SET_SEGMENT" or any(
            key == base + suffix for base in SETS for suffix in ("_GENERATE", "_GENERATE_INCREMENT")):
        sid, data = set_fields(key, rows, layout)
        return "keyed", [(key, sid, {**meta, **data}, header)]
    # History requests use a sequence of IDs, often wrapped over several lines.
    if key.startswith("DATABASE_HISTORY_") and layout[0][0][0] == "id1" and len(layout[0]) == 8:
        members = [x for row in rows for x in unpack(row, layout[0]) if x not in (None, 0)]
        if not all(isinstance(x, int) for x in members):
            raise RawCard("unresolved history IDs")
        return "layout", [(key, None, {"members": sorted(members)}, header)]
    if key in {"PARAMETER", "PARAMETER_LOCAL", "PARAMETER_MUTABLE", "PARAMETER_NOECHO"}:
        params = []
        for row, source in records:
            vals = unpack(row, layout[0])
            for i in range(0, len(vals), 2):
                name, val = (vals[i:i+2] + [None])[:2]
                if name is None and val is None:
                    continue
                if not name or val is None:
                    raise RawCard("incomplete parameter")
                params.append((key, str(name), {"value": val}, source))
        return "keyed", params
    if key in RECORDS and cid is None and len(layout) == 1:
        result = []
        for line, source in records[int(title):]:
            data = named([line], layout)
            ident = identity(data, RECORDS[key])
            result.append((key, ident, {**meta, **data}, source))
        return "keyed", result
    if key.startswith("PART_") and layout[0][0][0] == "title":
        meta["title"] = rows.pop(0).strip()
        layout = layout[1:]
        if not rows or not layout or not layout[0]:
            raise RawCard("missing part data")
    if key.startswith("SET_") and key.endswith("_GENERAL") and len(layout) >= 2:
        # Preserve operation order for add/remove by using individual row labels.
        layout = layout[:1] + layout[1:2] * (len(rows)-1)
    if key in {"DEFINE_TABLE", "DEFINE_TABLE_2D", "DEFINE_TABLE_3D", "SET_POINT_LIST",
               "PART_COMPOSITE", "DEFINE_FUNCTION"} and len(layout) == 2:
        layout = layout[:1] + layout[1:] * (len(rows)-1)
    data = named(rows, layout)
    if cid is None and key in {"BOUNDARY_PRESCRIBED_MOTION_SET",
                               "BOUNDARY_PRESCRIBED_MOTION_NODE",
                               "BOUNDARY_PRESCRIBED_MOTION_RIGID"}:
        cid = identity(data, (layout[0][0][0], "dof"))
    if cid is None and key.startswith(("MAT_", "SECTION_", "PART_", "SET_", "ELEMENT_",
                                       "DEFINE_", "CONSTRAINED_NODAL_RIGID_BODY",
                                       "SENSOR_", "EOS_", "INITIAL_VELOCITY")):
        first = layout[0][0][0]
        if first in IDENTIFIERS and isinstance(data.get(first), int):
            cid = data.pop(first)
    if not data and not meta and cid is None:
        raise RawCard("no decoded values")
    mode = "keyed" if cid is not None else "layout"
    return mode, [(key, cid, {**meta, **data}, header)]
