"""Compare LS-DYNA crash decks by entity, field and keyword occurrence."""
import argparse
from collections import Counter
import json
from itertools import chain
import math
from pathlib import Path
import sys
from struct import Struct

import dynadiff_cards as cards
from dynadiff_cards import real


def fields(line, widths):
    """Keep empty fields in comma and standard fixed-width records."""
    if "," in line:
        return [s.strip() for s in line.split(",")]
    fixed = []
    pos = 0
    for width in widths:
        fixed.append(line[pos:pos + width].strip())
        pos += width
    if len(line) >= widths[0] and all(
        len(s.split()) <= 1 for s in fixed
    ):
        if line[pos:].strip():
            raise ValueError("extra fixed-width data")
        return fixed
    return line.split()


MATERIALS = {"MAT_024", "MAT_24", "MAT_PIECEWISE_LINEAR_PLASTICITY"}
WELD_MATERIALS = {"MAT_100", "MAT_SPOTWELD"}
SECTIONS = {"SECTION_BEAM", "SECTION_SOLID"}
VOLUME_ELEMENTS = {"ELEMENT_BEAM", "ELEMENT_SOLID"}
BLOCKS = MATERIALS | WELD_MATERIALS | SECTIONS | {"DEFINE_CURVE", "SECTION_SHELL"}
BUFFERED = BLOCKS | {k + "_TITLE" for k in BLOCKS} | {"PART"}
WELDS = {"CONSTRAINED_SPOTWELD", "CONSTRAINED_SPOTWELD_ID"}
SUPPORTED = BUFFERED | WELDS | VOLUME_ELEMENTS | {
    "KEYWORD", "TITLE", "INCLUDE", "INCLUDE_PATH", "INCLUDE_PATH_RELATIVE", "NODE", "ELEMENT_SHELL", "ELEMENT_SHELL_THICKNESS"
}


def numeric(line, names, width=10, required=(), integers=()):
    names = names.split()
    values = fields(line, [width] * len(names))
    if len(values) > len(names) and any(values[len(names):]):
        raise ValueError(f"unexpected fields after {names[-1]}")
    data = {k: int(v) if k in integers else real(v)
            for k, v in zip(names, values) if v}
    for k in required:
        if k not in data:
            raise ValueError(f"missing {k}")
    return data


def material(rows):
    if not 1 <= len(rows) <= 4:
        raise ValueError("expected 1 to 4 MAT24 data lines")
    data = numeric(rows[0], "mid ro e pr sigy etan fail tdel",
                   required=("mid",), integers=("mid",))
    if len(rows) > 1:
        data.update(numeric(rows[1], "c p lcss lcsr vp reserved rfiltf", integers=("lcss", "lcsr")))
    for prefix, row in zip(("eps", "ess"), rows[2:]):
        data.update(numeric(row, " ".join(f"{prefix}{i}" for i in range(1, 9))))
    return data.pop("mid"), data


def curve(rows):
    if len(rows) < 2:
        raise ValueError("expected curve header and at least one point")
    data = numeric(rows[0], "lcid sidr sfa sfo offa offo dattyp lcint",
                   required=("lcid",), integers=("lcid",))
    for i, row in enumerate(rows[1:], 1):
        pair = numeric(row, "a o", 20, required=("a", "o"))
        data[f"point[{i}]"] = [pair["a"], pair["o"]]
    return data.pop("lcid"), data


MESH_COLUMNS = {"NODE": ("x", "y", "z", "tc", "rc"),
                "ELEMENT_SHELL": ("pid", "n1", "n2", "n3", "n4")}
PACKERS = {"NODE": Struct("<3d"), "ELEMENT_SHELL": Struct("<5q")}


def shell(line):
    values = fields(line, [8] * 10)
    if not 5 <= len(values) <= 10 or not all(values[:5]):
        raise ValueError("expected EID PID N1 N2 N3 [N4 ... N8]")
    names = MESH_COLUMNS["ELEMENT_SHELL"] + ("n5", "n6", "n7", "n8")
    return int(values[0]), {k: int(v) for k, v in zip(names, values[1:]) if v}


def compact(kind, data):
    """Store the two dominant mesh records without one dict per element."""
    if kind == "NODE" and len(data) == 3:
        return PACKERS[kind].pack(data["x"], data["y"], data["z"])
    if kind == "ELEMENT_SHELL" and len(data) == 5 and "n4" in data:
        if all(-2**63 <= n < 2**63 for n in data.values()):
            return PACKERS[kind].pack(*data.values())
    return data


def expand(kind, data):
    if isinstance(data, bytes):
        return dict(zip(MESH_COLUMNS[kind], PACKERS[kind].unpack(data)))
    return data


def spotweld(line):
    return numeric(line, "n1 n2 sn ss n m tf ep", required=("n1", "n2"),
                   integers=("n1", "n2"))


def property_cards(rows, section):
    """Keep optional property slots explicit without assuming solver defaults."""
    if not rows:
        raise ValueError("missing property card")
    data = {}
    for i, row in enumerate(rows, 1):
        slots = fields(row, [10] * 8)
        if len(slots) > 8:
            raise ValueError("expected up to eight fields on property card")
        if i == 1:
            key = int(slots[0])
        for j, value in enumerate(slots, 1):
            if not value or (i, j) == (1, 1):
                continue
            name = "elform" if section and (i, j) == (1, 2) else f"card{i}.{j}"
            data[name] = real(value)
    return key, data


def identify_welds(entities):
    """Resolve links after includes so declaration order is immaterial."""
    variant_parts = {pid: entry for (kind, pid), entry in entities.items()
                     if kind.startswith("PART_") and "mid" in entry[0] and "secid" in entry[0]}
    for (kind, _), (data, _) in entities.items():
        if kind not in VOLUME_ELEMENTS:
            continue
        part = entities.get(("PART", data["pid"])) or variant_parts.get(data["pid"])
        if not part or ("MAT_100", part[0].get("mid")) not in entities:
            continue
        beam = kind == "ELEMENT_BEAM"
        skey = ("SECTION_BEAM" if beam else "SECTION_SOLID", part[0].get("secid"))
        section = entities.get(skey)
        form = section[0].get("elform") if section else None
        data["weld_mid"] = part[0]["mid"]
        data["weld_secid"] = part[0].get("secid")
        data["weld_elform"] = form
        data["weld_basis"] = ("MAT100 + ELFORM" if form == (9 if beam else 1)
                              else "MAT100 only - review section")


def catalog():
    """Indexed names, excluding optional suffixes synthesized at runtime."""
    for key in sorted(SUPPORTED | cards.INDEX.keys() | cards.ALIASES.keys()):
        if key.startswith("_"):
            continue
        if key in SUPPORTED:
            yield key, "core"
        elif key in cards.FLAGS:
            yield key, "flag"
        else:
            try:
                _, layout, *_ = cards.resolve(key)
            except cards.RawCard:
                continue
            if layout and layout[0]:
                yield key, "indexed"


def read_deck(filename, *, audit=None, _compact=False, _trace=False, _params=None):
    root = Path(filename).resolve().parent
    entities, skipped = {}, Counter()
    stats = {k: Counter() for k in ("core", "keyed", "layout", "text")}
    includes, paths, occurrences, reasons = [], [], Counter(), Counter()
    if audit is not None:
        audit.update(coverage=stats, includes=includes, reasons=reasons)

    def extra(keyword, records, header):
        try:
            mode, decoded = cards.parse(keyword, records, header)
            if not decoded:
                raise cards.RawCard("empty block")
        except cards.RawCard as exc:
            # Unsupported syntax must still reveal edits. Preserve column spacing.
            skipped["*" + keyword] += 1
            reasons[f"*{keyword} ({exc})"] += 1
            mode = "text"
            data = {f"line[{i}]": line for i, (line, _) in enumerate(records, 1)}
            decoded = [(keyword, None, data or {"present": True}, header)]
        stats[mode][keyword] += 1
        for kind, ident, data, source in decoded:
            base_key = kind, ident
            occurrences[base_key] += 1
            n = occurrences[base_key]
            if ident is None:
                ident = f"block {n}"
            elif n > 1:
                ident = f"{ident} (repeat {n})"
            index = kind, ident
            if index in entities:
                raise ValueError(f"ambiguous key {kind} {ident}")
            entities[index] = data, source

    def add(kind, key, data, source):
        index = kind, key if kind == "SPOTWELD_PAIR" else int(key)
        if index in entities:
            raise ValueError(f"duplicate {index}, first seen at {entities[index][1]}")
        entities[index] = (compact(kind, data) if _compact else data), source

    def visit(path, stack, origin=None):
        if _params is None:
            return parse_file(path, stack, origin)
        _params.scopes.append({})
        try:
            parse_file(path, stack, origin)
        finally:
            _params.scopes.pop()

    def parse_file(path, stack, origin):
        if path in stack or len(stack) >= 64:
            raise ValueError(f"cyclic or too deep include: {path}")
        if not path.is_relative_to(root):
            raise ValueError(f"include outside deck directory: {path}")
        if not path.is_file():
            raise ValueError(f"missing file: {path}")
        card, rows, line_no, header = "", [], 0, ""
        relpath = path.relative_to(root).as_posix()
        entry = {"path": relpath, "depth": len(stack)}
        includes.append(entry)
        if _trace:
            entry.update(line=origin, search=[])

        pending = None

        def finish():
            if pending is not None:
                raise ValueError(f"missing continuation for *{card} at {pending[-1]}")
            if card and card not in SUPPORTED:
                while rows and not rows[-1][0]:
                    rows.pop()
                if _params is not None and card.startswith("PARAMETER"):
                    if not rows:
                        raise ValueError(f"empty *{card}")
                    stats["keyed"][card] += 1
                    for line, src in rows:
                        if line:
                            try:
                                for key, data in _params.define(card, line, src, relpath if stack else "."):
                                    entities[card, key] = data, src
                            except ValueError as exc:
                                raise ValueError(f"{src} · {exc}") from exc
                    return
                extra(card, rows, header)
                return
            base = card.removesuffix("_TITLE")
            # Retain symbolic properties and curve data without evaluating an expression.
            first_data = int(card.endswith("_TITLE") or card == "PART")
            if card in BUFFERED and any("&" in row for row in rows[first_data:]):
                stats["core"][card] -= 1
                extra(card, [(row, header) for row in rows], header)
                return
            if base in WELD_MATERIALS or base in SECTIONS:
                titled = base != card
                key, data = property_cards(rows[int(titled):], base in SECTIONS)
                if base in WELD_MATERIALS:
                    for i, field in enumerate(("ro", "e", "pr", "sigy", "eh", "dt", "tfail"), 2):
                        if f"card1.{i}" in data:
                            data[field] = data.pop(f"card1.{i}")
                if titled:
                    data["title"] = rows[0].strip()
                add("MAT_100" if base in WELD_MATERIALS else base, key, data, header)
                return
            if base in MATERIALS or base == "DEFINE_CURVE":
                titled = base != card
                if titled and not rows:
                    raise ValueError("missing title")
                parse = material if base in MATERIALS else curve
                key, data = parse(rows[int(titled):])
                if titled:
                    data["title"] = rows[0].strip()
                add("MAT_024" if base in MATERIALS else base, key, data, header)
                return
            if card in ("PART", "SECTION_SHELL", "SECTION_SHELL_TITLE"):
                titled = card != "SECTION_SHELL"
                # PART has a title and one data card. Shells have two data cards.
                count = 2 + int(card.endswith("_TITLE"))
                if base == "SECTION_SHELL" and len(rows) > count:
                    stats["core"][card] -= 1
                    extra(card, [(row, header) for row in rows], header)
                    return
                if len(rows) != count:
                    raise ValueError(f"expected {count} lines for *{card}")
                data = {"title": rows[0].strip()} if titled else {}
                values = fields(rows[int(titled)], [10] * 8)
                names = ("secid mid eosid hgid grav adpopt tmid" if card == "PART"
                         else "elform shrf nip propt qr_irid icomp setyp")
                if len(values) < (3 if card == "PART" else 1) or len(values) > 8:
                    raise ValueError("invalid card length")
                for name, value in zip(names.split(), values[1:]):
                    if value:
                        data[name] = int(value) if card == "PART" else real(value)
                if card != "PART":
                    t = fields(rows[-1], [10] * 8)
                    if not t or not t[0] or len(t) > 8:
                        raise ValueError("invalid thickness card")
                    for name, value in zip("t1 t2 t3 t4 nloc marea idof edgset".split(), t):
                        if value:
                            data[name] = real(value)
                add(card.removesuffix("_TITLE"), values[0], data, header)
            elif card == "INCLUDE" and not rows:
                raise ValueError("empty include")

        with path.open(encoding="utf-8-sig") as stream:
            try:
                for line_no, raw in enumerate(stream, 1):
                    line = raw.partition("$")[0].rstrip()
                    if (not raw.strip() and not rows and card in BUFFERED and
                            (card == "PART" or card.endswith("_TITLE"))):
                        rows.append("")
                        continue
                    if not line and not raw.strip() and card and card not in SUPPORTED:
                        rows.append(("", f"{relpath}:{line_no}"))
                    # Preserve empty MAT24 card slots before inline EPS/ESS.
                    if not line and not raw.strip() and card.removesuffix("_TITLE") in MATERIALS:
                        if 1 <= len(rows) - int(card.endswith("_TITLE")) < 4:
                            rows.append("")
                    if not line:
                        continue
                    source = f"{relpath}:{line_no}"
                    if line.lstrip().startswith("*"):
                        finish()
                        card = line.strip()[1:].upper()
                        header, rows = source, []
                        if card == "END":
                            return
                        if card.startswith("KEYWORD") and card != "KEYWORD":
                            raise ValueError("unsupported *KEYWORD options")
                        if card in SUPPORTED and card not in {"KEYWORD", "TITLE"}:
                            stats["core"][card] += 1
                        continue
                    if (_params is not None and ("&" in line or "<" in line)
                            and not card.startswith("PARAMETER")):
                        line = _params.substitute(card, line, source, len(rows), pending is not None)
                    if card in {"INCLUDE", "INCLUDE_PATH", "INCLUDE_PATH_RELATIVE"}:
                        child = line.strip().replace("\\", "/")
                        if card == "INCLUDE":
                            candidates = [(base / child).resolve() for base in (path.parent, root, *paths)]
                            target = next((f for f in candidates if f.is_relative_to(root) and f.is_file()),
                                          candidates[0])
                            visit(target, stack + (path,), line_no)
                        else:
                            base = path.parent if card.endswith("_RELATIVE") else root
                            directory = (base / child).resolve()
                            if not directory.is_relative_to(root):
                                raise ValueError("include directory outside deck root")
                            paths.append(directory)
                            if _trace:
                                entry["search"].append([card, directory.relative_to(root).as_posix()])
                        rows.append(child)
                    elif card == "NODE":
                        f = fields(line, [8, 16, 16, 16, 8, 8])
                        if not 4 <= len(f) <= 6:
                            raise ValueError("expected NID X Y Z [TC RC]")
                        data = dict(zip("xyz", map(real, f[1:4])))
                        for name, value in zip(("tc", "rc"), f[4:]):
                            if value:
                                data[name] = int(value)
                        add(card, f[0], data, source)
                    elif card == "ELEMENT_BEAM":
                        names = "eid pid n1 n2 n3 rt1 rr1 rt2 rr2 local"
                        data = numeric(line, names, 8, required=names.split()[:4],
                                       integers=names.split())
                        add(card, data.pop("eid"), data, source)
                    elif card == "ELEMENT_SOLID":
                        nodes = "n1 n2 n3 n4 n5 n6 n7 n8"
                        if pending is None:
                            names = "eid pid " + nodes
                            data = numeric(line, names, 8, required=("eid", "pid"),
                                           integers=names.split())
                            eid = data.pop("eid")
                            if len(data) == 1:
                                pending = (eid, data, source)
                            elif len(data) == 9:
                                add(card, eid, data, source)
                            else:
                                raise ValueError("expected eight solid nodes")
                        else:
                            eid, data, start = pending
                            data.update(numeric(line, nodes, 8, required=nodes.split(),
                                                integers=nodes.split()))
                            add(card, eid, data, start)
                            pending = None
                    elif card == "ELEMENT_SHELL":
                        eid, data = shell(line)
                        add(card, eid, data, source)
                    elif card == "ELEMENT_SHELL_THICKNESS":
                        if pending is None:
                            pending = (*shell(line), source)
                        else:
                            eid, data, start = pending
                            if any(data.get(n) for n in ("n5", "n6", "n7", "n8")):
                                raise ValueError("higher-order shell thickness is unsupported")
                            data.update(numeric(line, "t1 t2 t3 t4 beta", 16, required=("t1",)))
                            add("ELEMENT_SHELL", eid, data, start)
                            pending = None
                    elif card == "CONSTRAINED_SPOTWELD_ID":
                        if pending is None:
                            pending = (int(line.strip().rstrip(",")), source)
                        else:
                            wid, start = pending
                            add("SPOTWELD", wid, spotweld(line), start)
                            pending = None
                    elif card == "CONSTRAINED_SPOTWELD":
                        data = spotweld(line)
                        pair = sorted((data["n1"], data["n2"]))
                        add("SPOTWELD_PAIR", f"{pair[0]}-{pair[1]}", data, source)
                    elif card in BUFFERED:
                        rows.append(line)
                    elif card and card not in SUPPORTED:
                        rows.append((line, source))
                    elif card in ("", "KEYWORD"):
                        raise ValueError("unexpected data outside a card")
                finish()
            except ValueError as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc

    visit(Path(filename).resolve(), ())
    if not entities:
        raise ValueError(f"{filename}: no supported entities")
    identify_welds(entities)
    return entities, dict(skipped)


def compare(baseline, candidate, tol=0.0, *, geometry=False, preview_limit=12000, impact=False,
            mass_units=None, materials=False, welds=False, contacts=False,
            quality=False, quality_limits=None, quality_limit=5000, timestep=False, timestep_limit=100,
            integrity=False, integrity_limit=1000, match=False, match_tol=0.0, match_limit=1000, risk=False, loads=False,
            includes=False, parameters=False, restraints=False, dummy_sets=(),
            connectivity=False, tie_gap=None, connectivity_limit=1000, failure=False, align_parts=None,
            deviation=False, deviation_pairs=(), penetration=False, clearance=None,
            penetration_self=False, penetration_limit=1000, contact_penetration=False,
            investigate=None, investigation_limit=100, hg_limit=None):
    """Return differences plus coverage and includes. Node tolerance is per axis."""
    if type(preview_limit) is not int or preview_limit < 1:
        raise ValueError("preview limit must be a positive integer")
    if not math.isfinite(tol) or tol < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    old, new = {}, {}
    before_params = after_params = None
    if parameters:
        from dynadiff_parameters import Parameters, compare_parameters
        before_params, after_params = Parameters(), Parameters()
    left, old_skips = read_deck(baseline, audit=old, _compact=True, _trace=includes, _params=before_params)
    right, new_skips = read_deck(candidate, audit=new, _compact=True, _trace=includes, _params=after_params)
    changes = []
    # Only sort actual changes. Avoid constructing a union of millions of keys.
    for key in chain(left, (k for k in right if k not in left)):
        before, a = left.get(key, ({}, None))
        after, b = right.get(key, ({}, None))
        if a and b and before == after:
            continue
        before, after = expand(key[0], before), expand(key[0], after)
        delta = {}
        for name in sorted(before.keys() | after.keys()):
            x, y = before.get(name), after.get(name)
            if x == y or (key[0] == "NODE" and name in ("x", "y", "z") and a and b
                          and abs(x-y) <= tol):
                continue
            if name in ("members", "ranges", "segments") and isinstance(x, list) and isinstance(y, list):
                # Avoid repeating a complete node list for a one-node edit.
                old_items, new_items = Counter(x), Counter(y)
                delta[name] = [list((old_items-new_items).elements()),
                               list((new_items-old_items).elements())]
            else:
                delta[name] = [x, y]
        if not delta and (not a or not b):
            delta["present"] = [bool(a), bool(b)]
        if delta:
            status = "added" if not a else "removed" if not b else "modified"
            change = dict(kind=key[0], id=key[1], status=status,
                          baseline=a, candidate=b, fields=delta)
            if key[1] and str(key[1]).startswith("block "):
                raw = any(name.startswith("line[") or name == "present"
                          for name in chain(before, after))
                change["mode"] = "text only" if raw else "by occurrence"
            if "weld_mid" in before or "weld_mid" in after:
                change["kind"] = key[0].replace("ELEMENT_", "SPOTWELD_")
                change["weld"] = [v.get("weld_basis") for v in (before, after)]
            changes.append(change)
    changes.sort(key=lambda c: (c["kind"], isinstance(c["id"], str), c["id"]))
    report = dict(changes=changes, skipped=dict(baseline=old_skips, candidate=new_skips),
                  audit=dict(baseline=old, candidate=new))
    if investigate is not None:
        from dynadiff_investigation import investigate as review
        report["investigation"] = review(left, right, changes, expand, investigate,
                                         limit=investigation_limit, hg_limit=hg_limit)
    if failure:
        from dynadiff_failure import compare_failure
        report["failure"] = compare_failure(left, right)
    if restraints or dummy_sets:
        from dynadiff_restraints import compare_restraints
        report["restraints"] = compare_restraints(left, right, changes, expand, dummy_sets, tol)
    if parameters:
        report["parameters"] = compare_parameters(before_params, after_params)
    if align_parts is not None:
        from dynadiff_alignment import align_parts as register
        report["alignment"] = register(left, right, expand, align_parts)
    if contact_penetration:
        from dynadiff_contact_penetration import compare_contact_penetration
        report["contact_penetration"] = compare_contact_penetration(
            left, right, expand, clearance, penetration_self, penetration_limit)
    if penetration or (not contact_penetration and (clearance is not None or penetration_self or penetration_limit != 1000)):
        from dynadiff_penetration import compare_penetration
        report["penetration"] = compare_penetration(left, right, expand, clearance, penetration_self, penetration_limit)
    if deviation or deviation_pairs:
        from dynadiff_deviation import compare_deviation
        report["deviation"] = compare_deviation(left, right, expand, report.get("alignment"),
                                                deviation_pairs, geometry, preview_limit)
    if match or match_tol != 0 or match_limit != 1000:
        from dynadiff_match import match_decks
        report["match"] = match_decks(left, right, expand, match_tol, match_limit)
    if includes:
        from dynadiff_includes import compare_includes
        report["includes"] = compare_includes(left, right, report, expand)
    if loads:
        from dynadiff_loads import compare_loads
        report["loads"] = compare_loads(left, right)
    if risk or integrity or integrity_limit != 1000:
        from dynadiff_integrity import compare_integrity
        report["integrity"] = compare_integrity(left, right, expand, report["skipped"], integrity_limit)
    if risk or timestep or timestep_limit != 100:
        from dynadiff_timestep import compare_timestep
        report["timestep"] = compare_timestep(left, right, expand, timestep_limit)
    full_quality = quality or quality_limits is not None or quality_limit != 5000
    if risk or full_quality:
        from dynadiff_quality import compare_quality
        report["quality"] = compare_quality(left, right, expand, quality_limits or {}, quality_limit, full=full_quality)
    connectivity = connectivity or tie_gap is not None or connectivity_limit != 1000
    if risk or contacts or connectivity:
        from dynadiff_contacts import compare_contacts, inventory
        inventories = (inventory(left), inventory(right)) if connectivity else None
        report["contacts"] = compare_contacts(left, right, changes, inventories=inventories)
    if risk or welds or connectivity:
        from dynadiff_welds import compare_welds
        report["welds"] = compare_welds(left, right, expand, changes)
    if connectivity:
        from dynadiff_connectivity import compare_connectivity
        report["connectivity"] = compare_connectivity(left, right, expand, report["welds"]["records"],
                                                       tie_gap, connectivity_limit, inventories)
        del inventories
    if risk or materials:
        from dynadiff_materials import compare_materials
        report["materials"] = compare_materials(left, right)
    if mass_units is not None:
        from dynadiff_mass import compare_mass
        report["mass"] = compare_mass(left, right, mass_units, expand, report["skipped"])
    if risk:
        from dynadiff_risk import score_changes
        report["risk"] = score_changes(report)
    linked = None
    if impact:
        from dynadiff_impact import analyze
        report["impact"] = analyze(left, right, changes)
        linked = [{p["pid"] for p in revision["parts"]}
                  for revision in report["impact"]["summary"].values()]
    if geometry:
        from dynadiff_view import build_scene
        report["scene"] = build_scene(left, right, changes, expand, limit=preview_limit, linked=linked,
                                      investigation=report.get("investigation"))
    return report


def main(argv=None):
    from dynadiff_mass import UNITS, print_mass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", nargs="?")
    parser.add_argument("candidate", nargs="?")
    parser.add_argument("--version", action="version", version="DynaDiff 0.37.0")
    parser.add_argument("--list-keywords", nargs="?", const="", metavar="PREFIX",
                        help="print indexed keyword names, optionally by prefix")
    parser.add_argument("--coverage", action="store_true", help="summarize keyword coverage on stderr")
    parser.add_argument("--tol", type=float, default=0, help="absolute coordinate tolerance per axis")
    parser.add_argument("--investigate", nargs=2, type=Path, metavar=("OLD_RUN","NEW_RUN"),
                        help="trace solver observations to changes in both supplied decks")
    parser.add_argument("--investigation-limit", type=int, default=100, help="ranked leads to retain (0 for all)")
    parser.add_argument("--hg-limit", type=float, help="flag part peak hourglass / peak internal energy above this percent")
    parser.add_argument("--gates", nargs="+", type=Path, metavar="RUN", help="check solver run directories against project limits")
    parser.add_argument("--gate-config", type=Path, help="JSON acceptance limits for --gates")
    parser.add_argument("--fail-on-warn", action="store_true", help="also block CI on WARN")
    parser.add_argument("--variants", nargs="+", type=Path, metavar="RUN", help="baseline followed by two or more history runs")
    parser.add_argument("--goal", action="append", help="repeat SOURCE/AXIS/METRIC=lower or higher for variant ranking")
    parser.add_argument("--goal-tolerance", type=float, default=0., help="neutral band as percent of baseline magnitude")
    parser.add_argument("--csv", type=Path, help="create consolidated variant CSV")
    parser.add_argument("--histories", nargs=2, type=Path, metavar=("OLD", "NEW"), help="compare ASCII NODOUT, RCFORC and SECFORC")
    parser.add_argument("--similarity", action="store_true", help="score shared history channels")
    parser.add_argument("--corridor", type=float, help="band half-width as percent of baseline absolute peak (default 10)")
    parser.add_argument("--max-lag", type=float, help="lag search in input time units (default 10%% of shared span, cap 25%%)")
    parser.add_argument("--cfc", type=int, choices=(60,180,600,1000), help="filter NODOUT acceleration")
    parser.add_argument("--time-unit", choices=("s","ms","us"), help="input time unit for pulse analysis")
    parser.add_argument("--accel-unit", choices=("m/s2","g","mm/ms2","mm/s2"), help="convert velocity change to m/s")
    parser.add_argument("--pulse-threshold", type=float, help="resultant acceleration threshold in input units")
    parser.add_argument("--align-node", type=int, help="align all histories at this node's first rising crossing")
    parser.add_argument("--history-limit", type=int, default=50, help="history IDs to plot (0 for all)")
    parser.add_argument("--results", nargs=2, type=Path, metavar=("OLD","NEW"),
                        help="compare GLSTAT and MATSUM run folders or ASCII files")
    parser.add_argument("--result-limit", type=int, default=50, help="part histories to retain (0 for all)")
    parser.add_argument("--diagnostics", nargs=2, type=Path, metavar=("OLD", "NEW"),
                        help="compare solver run folders or text logs, alone or alongside two decks")
    parser.add_argument("--diagnostic-limit", type=int, default=1000, help="diagnostic rows (0 for all)")
    parser.add_argument("--json", action="store_true", help="emit JSON to stdout")
    parser.add_argument("--mass-units", choices=UNITS,
                        help="compare mass, CG and inertia using these input mass-length units")
    parser.add_argument("--failure", action="store_true", help="compare damage, erosion and failure inputs and linked curves")
    parser.add_argument("--connectivity", action="store_true", help="trace weld nodes and nearest explicit tied surfaces")
    parser.add_argument("--tie-gap", type=float, help="flag geometric gaps above this distance in deck units")
    parser.add_argument("--connectivity-limit", type=int, help="tie review details (default 1000, 0 for all)")
    parser.add_argument("--restraints", action="store_true", help="review dummy joints, seatbelts and airbags")
    parser.add_argument("--dummy-set", type=int, action="append", default=[], metavar="NSID",
                        help="compare dummy node positions in this set, repeat for other sets")
    parser.add_argument("--parameters", action="store_true", help="resolve numeric parameters and expressions in input order")
    parser.add_argument("--includes", action="store_true", help="compare include trees, file ownership and dependencies")
    parser.add_argument("--loads", action="store_true", help="review constraints, velocities, walls, loads, sets and curves")
    parser.add_argument("--risk", action="store_true", help="rank engineering changes using review rules")
    parser.add_argument("--contact-penetration", action="store_true",
                        help="screen shell conflicts per supported automatic contact interface")
    parser.add_argument("--penetration", action="store_true", help="compare initial shell intersections and geometric overlaps")
    parser.add_argument("--clearance", type=float, help="replace shell thickness rule with minimum midsurface gap in deck units")
    parser.add_argument("--penetration-self", action="store_true", help="also check disjoint shells within a PID")
    parser.add_argument("--penetration-limit", type=int, help="conflict rows to retain (default 1000, 0 for all)")
    parser.add_argument("--deviation", action="store_true", help="map shell gaps for --align-parts fits")
    parser.add_argument("--deviation-pair", nargs=2, type=int, action="append", metavar=("OLD", "NEW"),
                        help="map explicit shell PIDs as supplied without alignment (repeatable)")
    parser.add_argument("--align-parts", type=float, metavar="TOL", help="review rigid part alignment and possible shell remeshing in deck units")
    parser.add_argument("--match", action="store_true", help="match renumbered nodes, elements and parts")
    parser.add_argument("--match-tol", type=float, help="Euclidean node matching radius in deck units (default 0)")
    parser.add_argument("--match-limit", type=int, help="mapping rows per entity kind (default 1000, 0 for all)")
    parser.add_argument("--integrity", action="store_true", help="compare missing references and mesh connectivity")
    parser.add_argument("--integrity-limit", type=int, help="rows per integrity list (default 1000, 0 for all)")
    parser.add_argument("--timestep", action="store_true", help="screen shell timestep and mass scaling inputs")
    parser.add_argument("--timestep-limit", type=int, help="rows per timestep ranking (default 100, 0 for all)")
    parser.add_argument("--quality", action="store_true", help="compare shell, solid and beam quality across both meshes")
    parser.add_argument("--max-aspect", type=float, help="maximum edge ratio (default 5)")
    parser.add_argument("--max-skew", type=float, help="maximum corner deviation in degrees (default 45)")
    parser.add_argument("--max-warpage", type=float, help="maximum diagonal warpage in degrees (default 15)")
    parser.add_argument("--min-edge", type=float, help="minimum edge in deck units (default off)")
    parser.add_argument("--max-solid-aspect", type=float, help="maximum solid edge ratio (default 5)")
    parser.add_argument("--min-solid-edge", type=float, help="minimum solid edge in deck units")
    parser.add_argument("--min-jacobian", type=float, help="minimum scaled solid Jacobian (0 to 1)")
    parser.add_argument("--min-volume", type=float, help="minimum signed solid volume in cubic deck units")
    parser.add_argument("--min-beam-length", type=float, help="minimum beam length in deck units")
    parser.add_argument("--min-orientation", type=float, help="minimum beam orientation angle in degrees (0 to 90)")
    parser.add_argument("--quality-limit", type=int, help="rows per quality family (default 5000, 0 for all)")
    parser.add_argument("--contacts", action="store_true", help="review contact membership, friction and penalty edits")
    parser.add_argument("--welds", action="store_true", help="review weld connectivity and shared host parts")
    parser.add_argument("--materials", action="store_true", help="compare material properties and curves")
    parser.add_argument("--impact", action="store_true",
                        help="trace changed definitions to referencing records, parts and mesh")
    parser.add_argument("--preview-limit", type=int, default=12000, metavar="N",
                        help="maximum preview elements and moved nodes each (default 12000)")
    parser.add_argument("--no-3d", action="store_true", help="omit mesh coordinates from the HTML viewer")
    parser.add_argument("--html", type=Path, metavar="REPORT.html",
                        help="create a new offline interactive report")
    parser.add_argument("--strict", action="store_true", help="exit 2 if any block requires text fallback")
    args = parser.parse_args(argv)
    if not args.investigate and (args.investigation_limit != 100 or args.hg_limit is not None):
        parser.error("--hg-limit and --investigation-limit require --investigate")
    if args.investigate and (args.baseline is None or args.candidate is None):
        parser.error("--investigate requires both baseline and candidate decks")
    if args.gates:
        if not args.gate_config:
            parser.error("--gates requires --gate-config")
        for name, value in vars(args).items():
            if name not in {"gates","gate_config","fail_on_warn","json","html"} and value != parser.get_default(name):
                parser.error(f"{name} is incompatible with --gates")
        from dynadiff_gates import evaluate_runs, load_config, print_gates
        try:
            gates = evaluate_runs(args.gates,load_config(args.gate_config),args.fail_on_warn)
            if args.html:
                from dynadiff_report import render_runs
                html = render_runs({"gates":gates})
                with args.html.open("x",encoding="utf-8") as output:
                    output.write(html)
            if args.json:
                print(json.dumps({"gates":gates},indent=2,allow_nan=False))
            else:
                print_gates(gates)
            return int(gates["blocked"])
        except (ValueError,OSError) as exc:
            parser.error(str(exc))
    if args.gate_config or args.fail_on_warn:
        parser.error("--gate-config and --fail-on-warn require --gates")
    if args.variants:
        allowed = {"variants","goal","goal_tolerance","csv","json","html","cfc","time_unit",
                   "accel_unit","corridor","max_lag","similarity"}
        for name, value in vars(args).items():
            if name not in allowed and value != parser.get_default(name):
                parser.error(f"{name} is incompatible with --variants")
        from dynadiff_variants import compare_variants, export_csv, print_variants
        try:
            outputs = [p.resolve() for p in (args.csv,args.html) if p]
            if len(set(outputs)) != len(outputs) or any(p.exists() for p in outputs):
                parser.error("choose distinct new CSV and HTML files")
            report = compare_variants(args.variants[0],args.variants[1:], goals=args.goal or (),
                                      tolerance=args.goal_tolerance, cfc=args.cfc, time_unit=args.time_unit,
                                      accel_unit=args.accel_unit, corridor=args.corridor, max_lag=args.max_lag)
            runs = {"variants":report}
            if args.html:
                from dynadiff_report import render_runs
                html = render_runs(runs)
                with args.html.open("x", encoding="utf-8") as output:
                    output.write(html)
            if args.csv:
                with args.csv.open("x",encoding="utf-8-sig",newline="") as output:
                    export_csv(report,output)
            if args.json:
                print(json.dumps(runs,indent=2,allow_nan=False))
            else:
                print_variants(report)
            return int(report["changed"])
        except (ValueError,OSError,OverflowError) as exc:
            parser.error(str(exc))
    if args.csv or args.goal or args.goal_tolerance:
        parser.error("--csv, --goal and --goal-tolerance require --variants")
    if args.list_keywords is not None:
        prefix = args.list_keywords.upper().lstrip("*")
        try:
            for name, mode in catalog():
                if name.startswith(prefix):
                    print(f"*{name}  {mode}")
            sys.stdout.flush()
        except BrokenPipeError:
            # A consumer such as head may stop after the first few names.
            sys.stdout = None
        return 0
    if args.diagnostic_limit != 1000 and not args.diagnostics:
        parser.error("--diagnostic-limit requires --diagnostics")
    if args.result_limit != 50 and not args.results:
        parser.error("--result-limit requires --results")
    pulse = {k: getattr(args,k) for k in ("cfc","time_unit","accel_unit","pulse_threshold","align_node")}
    if not args.histories and any(x is not None for x in pulse.values()):
        parser.error("pulse options require --histories")
    if not args.histories and (args.similarity or args.corridor is not None or args.max_lag is not None):
        parser.error("similarity options require --histories")
    if args.history_limit != 50 and not args.histories:
        parser.error("--history-limit requires --histories")
    runs = {}
    try:
        if args.results:
            from dynadiff_results import compare_results, print_results
            runs["results"] = compare_results(*args.results,limit=args.result_limit)
        if args.histories:
            from dynadiff_histories import compare_histories, print_histories
            runs["histories"] = compare_histories(*args.histories, limit=args.history_limit, **pulse,
                                                   similarity=args.similarity, corridor=args.corridor,
                                                   max_lag=args.max_lag)
        if args.diagnostics:
            from dynadiff_diagnostics import compare_diagnostics, print_diagnostics
            runs["diagnostics"] = compare_diagnostics(*args.diagnostics,limit=args.diagnostic_limit)
        run_changed = any(r["changed"] for r in runs.values())
        if runs and args.baseline is None and args.candidate is None:
            allowed = (*pulse,"similarity","corridor","max_lag","histories","history_limit","diagnostics","diagnostic_limit","results","result_limit","json","html")
            for name,value in vars(args).items():
                if name not in allowed and value != parser.get_default(name):
                    parser.error(f"--{name.replace('_','-')} requires deck inputs")
            if args.html:
                from dynadiff_report import render_runs
                html = render_runs(runs)
                with args.html.open("x",encoding="utf-8") as output:
                    output.write(html)
            if args.json:
                print(json.dumps(runs,indent=2,allow_nan=False))
            else:
                if args.results:
                    print_results(runs["results"])
                if args.histories:
                    print_histories(runs["histories"])
                if args.diagnostics:
                    print_diagnostics(runs["diagnostics"])
            return int(run_changed)
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
    if args.baseline is None or args.candidate is None:
        parser.error("provide baseline and candidate decks or --list-keywords")
    try:
        limits = {k: v for k, v in dict(aspect=args.max_aspect, skew=args.max_skew,
                                        warpage=args.max_warpage, min_edge=args.min_edge,
                                        solid_aspect=args.max_solid_aspect, solid_min_edge=args.min_solid_edge,
                                        min_jacobian=args.min_jacobian, min_volume=args.min_volume,
                                        min_beam_length=args.min_beam_length, min_orientation=args.min_orientation).items()
                  if v is not None}
        result = compare(args.baseline, args.candidate, args.tol,
                         investigate=args.investigate, investigation_limit=args.investigation_limit,
                         hg_limit=args.hg_limit, failure=args.failure,
                         connectivity=args.connectivity or args.connectivity_limit is not None, tie_gap=args.tie_gap,
                         connectivity_limit=1000 if args.connectivity_limit is None else args.connectivity_limit,
                         restraints=args.restraints, dummy_sets=args.dummy_set,
                         geometry=bool(args.html and not args.no_3d), preview_limit=args.preview_limit,
                         risk=args.risk, loads=args.loads, includes=args.includes, parameters=args.parameters,
                         align_parts=args.align_parts,
                         contact_penetration=args.contact_penetration, clearance=args.clearance,
                         penetration=args.penetration or (not args.contact_penetration and args.penetration_limit is not None),
                         penetration_self=args.penetration_self,
                         penetration_limit=1000 if args.penetration_limit is None else args.penetration_limit,
                         deviation=args.deviation, deviation_pairs=args.deviation_pair or (),
                         match=args.match or args.match_tol is not None or args.match_limit is not None,
                         match_tol=0 if args.match_tol is None else args.match_tol,
                         match_limit=1000 if args.match_limit is None else args.match_limit,
                         integrity=args.integrity or args.integrity_limit is not None,
                         integrity_limit=1000 if args.integrity_limit is None else args.integrity_limit,
                         timestep=args.timestep or args.timestep_limit is not None,
                         timestep_limit=100 if args.timestep_limit is None else args.timestep_limit,
                         quality=args.quality or args.quality_limit is not None, quality_limits=limits or None,
                         quality_limit=5000 if args.quality_limit is None else args.quality_limit,
                         contacts=args.contacts, welds=args.welds, materials=args.materials, impact=args.impact, mass_units=args.mass_units)
        result.update(runs)
        if args.investigate:
            run_changed = run_changed or result["investigation"]["changed"]
        if args.html:
            from dynadiff_report import render
            html = render(result, args.baseline, args.candidate, args.tol)
            result.pop("scene", None)
            with args.html.open("x", encoding="utf-8") as output:
                output.write(html)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    changes = result["changes"]
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{len(changes)} changed entities or blocks")
        for c in changes:
            detail = ", ".join(f"{k} {x} -> {y}" for k, (x, y) in c["fields"].items())
            if "weld" in c:
                detail += "  (" + " -> ".join(v or "—" for v in c["weld"]) + ")"
            print(f"{c['status']:8} {c['kind']} {c['id']}  {detail}  "
                  f"[{c['baseline'] or '-'} -> {c['candidate'] or '-'}]")
        if args.results:
            print_results(runs["results"])
        if args.histories:
            print_histories(runs["histories"])
        if args.diagnostics:
            print_diagnostics(runs["diagnostics"])
        if args.investigate:
            from dynadiff_investigation import print_investigation
            print_investigation(result["investigation"])
        if args.failure:
            from dynadiff_failure import print_failure
            print_failure(result["failure"])
        if "connectivity" in result:
            from dynadiff_connectivity import print_connectivity
            print_connectivity(result["connectivity"])
        if args.restraints or args.dummy_set:
            from dynadiff_restraints import print_restraints
            print_restraints(result["restraints"])
        if args.parameters:
            from dynadiff_parameters import print_parameters
            print_parameters(result["parameters"])
        if args.includes:
            from dynadiff_includes import print_includes
            print_includes(result["includes"])
        if args.loads:
            from dynadiff_loads import print_loads
            print_loads(result["loads"])
        if args.risk:
            from dynadiff_risk import print_risk
            print_risk(result["risk"])
        if "alignment" in result:
            from dynadiff_alignment import print_alignment
            print_alignment(result["alignment"])
        if "contact_penetration" in result:
            from dynadiff_contact_penetration import print_contact_penetration
            print_contact_penetration(result["contact_penetration"])
        if "penetration" in result:
            from dynadiff_penetration import print_penetration
            print_penetration(result["penetration"])
        if "deviation" in result:
            from dynadiff_deviation import print_deviation
            print_deviation(result["deviation"])
        if "match" in result:
            from dynadiff_match import print_matches
            print_matches(result["match"])
        if args.integrity or args.integrity_limit is not None:
            from dynadiff_integrity import print_integrity
            print_integrity(result["integrity"])
        if args.timestep or args.timestep_limit is not None:
            from dynadiff_timestep import print_timestep
            print_timestep(result["timestep"])
        if args.quality or limits or args.quality_limit is not None:
            from dynadiff_quality import print_quality
            print_quality(result["quality"])
        if args.contacts:
            from dynadiff_contacts import print_contacts
            print_contacts(result["contacts"])
        if args.welds:
            from dynadiff_welds import print_welds
            print_welds(result["welds"])
        if args.materials:
            from dynadiff_materials import print_materials
            print_materials(result["materials"])
        if args.mass_units:
            print_mass(result["mass"])
        if args.impact:
            trace = result["impact"]
            print(f"Impact review: {len(trace['roots'])} definitions, {trace['untraced']} other changes")
            for side, summary in trace["summary"].items():
                print(f"  {side}: {len(summary['parts'])} linked PIDs, {summary['elements']} elements")
            for root in trace["roots"]:
                print(f"  {root['kind']} {root['id']}")
                for side in trace["summary"]:
                    item = root[side]
                    if item:
                        refs = ", ".join(f"{x['kind']} {x['id']}.{x['field']}" for x in item["links"])
                        print(f"    {side}: PIDs {item['pids']}, {item['elements']} elements, "
                              f"references [{refs}]")
    if args.coverage:
        for side, audit in result["audit"].items():
            counts = ", ".join(f"{k}={sum(v.values())}" for k, v in audit["coverage"].items())
            print(f"{side}: {counts}", file=sys.stderr)
            for entry in audit["includes"]:
                print("  " * (entry["depth"] + 1) + entry["path"], file=sys.stderr)
    if any(result["skipped"].values()):
        for side, audit in result["audit"].items():
            if audit["reasons"]:
                print("WARNING: text-only blocks", side, dict(audit["reasons"]), file=sys.stderr)
        if args.strict:
            return 2
    return int(bool(changes) or (args.includes and result["includes"]["changed"]) or run_changed)


if __name__ == "__main__":
    sys.exit(main())
