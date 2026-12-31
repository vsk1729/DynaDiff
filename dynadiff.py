"""Compare an explicit subset of LS-DYNA short-format cards by ID."""
import argparse
from collections import Counter
import json
from itertools import chain
import math
from pathlib import Path
import sys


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


def real(value):
    x = float(value.upper().replace("D", "E"))
    if not math.isfinite(x):
        raise ValueError("non-finite number")
    return x


MATERIALS = {"MAT_024", "MAT_24", "MAT_PIECEWISE_LINEAR_PLASTICITY"}
WELD_MATERIALS = {"MAT_100", "MAT_SPOTWELD"}
SECTIONS = {"SECTION_BEAM", "SECTION_SOLID"}
VOLUME_ELEMENTS = {"ELEMENT_BEAM", "ELEMENT_SOLID"}
BLOCKS = MATERIALS | WELD_MATERIALS | SECTIONS | {"DEFINE_CURVE", "SECTION_SHELL"}
BUFFERED = BLOCKS | {k + "_TITLE" for k in BLOCKS} | {"PART"}
WELDS = {"CONSTRAINED_SPOTWELD", "CONSTRAINED_SPOTWELD_ID"}
SUPPORTED = BUFFERED | WELDS | VOLUME_ELEMENTS | {
    "KEYWORD", "TITLE", "INCLUDE", "NODE", "ELEMENT_SHELL", "ELEMENT_SHELL_THICKNESS"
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
        data.update(numeric(rows[1], "c p lcss lcsr vp", integers=("lcss", "lcsr")))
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


def shell(line):
    names = "eid pid n1 n2 n3 n4".split()
    data = numeric(line, " ".join(names), 8, required=names, integers=names)
    return data.pop("eid"), data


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
    for (kind, _), (data, _) in entities.items():
        if kind not in VOLUME_ELEMENTS:
            continue
        part = entities.get(("PART", data["pid"]))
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


def read_deck(filename):
    root = Path(filename).resolve().parent
    entities, skipped = {}, Counter()

    def add(kind, key, data, source):
        index = kind, key if kind == "SPOTWELD_PAIR" else int(key)
        if index in entities:
            raise ValueError(f"duplicate {index}, first seen at {entities[index][1]}")
        entities[index] = data, source

    def visit(path, stack):
        if path in stack or len(stack) >= 64:
            raise ValueError(f"cyclic or too deep include: {path}")
        if not path.is_relative_to(root):
            raise ValueError(f"include outside deck directory: {path}")
        if not path.is_file():
            raise ValueError(f"missing file: {path}")
        card, rows, line_no = "", [], 0

        pending = None

        def finish():
            if pending is not None:
                raise ValueError(f"missing continuation for *{card} at {pending[-1]}")
            base = card.removesuffix("_TITLE")
            if base in WELD_MATERIALS or base in SECTIONS:
                titled = base != card
                key, data = property_cards(rows[int(titled):], base in SECTIONS)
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
                    # Preserve empty MAT24 card slots before inline EPS/ESS.
                    if not line and not raw.strip() and card.removesuffix("_TITLE") in MATERIALS:
                        if 1 <= len(rows) - int(card.endswith("_TITLE")) < 4:
                            rows.append("")
                    if not line:
                        continue
                    source = f"{path.relative_to(root)}:{line_no}"
                    if line.lstrip().startswith("*"):
                        finish()
                        card = line.strip()[1:].upper()
                        header, rows = source, []
                        if card == "END":
                            return
                        if card.startswith("KEYWORD") and card != "KEYWORD":
                            raise ValueError("unsupported *KEYWORD options")
                        if card not in SUPPORTED:
                            skipped["*" + card] += 1
                        continue
                    if card == "INCLUDE":
                        child = line.strip().replace("\\", "/")
                        visit((path.parent / child).resolve(), stack + (path,))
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
                            data.update(numeric(line, "t1 t2 t3 t4", 16, required=("t1",)))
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


def compare(baseline, candidate, tol=0.0):
    """Return JSON-ready differences. Coordinate tolerance is per axis."""
    if not math.isfinite(tol) or tol < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    left, old_skips = read_deck(baseline)
    right, new_skips = read_deck(candidate)
    changes = []
    # Only sort actual changes. Avoid constructing a union of millions of keys.
    for key in chain(left, (k for k in right if k not in left)):
        before, a = left.get(key, ({}, None))
        after, b = right.get(key, ({}, None))
        if a and b and before == after:
            continue
        delta = {}
        for name in sorted(before.keys() | after.keys()):
            x, y = before.get(name), after.get(name)
            if x == y or (name in ("x", "y", "z") and a and b and abs(x-y) <= tol):
                continue
            delta[name] = [x, y]
        if delta:
            status = "added" if not a else "removed" if not b else "modified"
            change = dict(kind=key[0], id=key[1], status=status,
                          baseline=a, candidate=b, fields=delta)
            if "weld_mid" in before or "weld_mid" in after:
                change["kind"] = key[0].replace("ELEMENT_", "SPOTWELD_")
                change["weld"] = [v.get("weld_basis") for v in (before, after)]
            changes.append(change)
    changes.sort(key=lambda c: (c["kind"], c["id"]))
    return dict(changes=changes, skipped=dict(baseline=old_skips, candidate=new_skips))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--tol", type=float, default=0, help="absolute coordinate tolerance per axis")
    parser.add_argument("--json", action="store_true", help="emit JSON to stdout")
    parser.add_argument("--html", type=Path, metavar="REPORT.html",
                        help="create a new offline interactive report")
    parser.add_argument("--strict", action="store_true", help="exit 2 for skipped keywords")
    args = parser.parse_args(argv)
    try:
        result = compare(args.baseline, args.candidate, args.tol)
        if args.html:
            from dynadiff_report import render
            html = render(result, args.baseline, args.candidate, args.tol)
            with args.html.open("x", encoding="utf-8") as output:
                output.write(html)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    changes = result["changes"]
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{len(changes)} changed entities in supported cards")
        for c in changes:
            detail = ", ".join(f"{k} {x} -> {y}" for k, (x, y) in c["fields"].items())
            if "weld" in c:
                detail += "  (" + " -> ".join(v or "—" for v in c["weld"]) + ")"
            print(f"{c['status']:8} {c['kind']} {c['id']}  {detail}  "
                  f"[{c['baseline'] or '-'} -> {c['candidate'] or '-'}]")
    if any(result["skipped"].values()):
        print("WARNING: partial comparison, skipped cards", result["skipped"], file=sys.stderr)
        if args.strict:
            return 2
    return int(bool(changes))


if __name__ == "__main__":
    sys.exit(main())
