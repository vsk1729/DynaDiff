"""Compare an explicit subset of LS-DYNA short-format cards by ID."""
import argparse
from collections import Counter
import json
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
    if len(line) >= widths[0] and fixed[0] and all(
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


def read_deck(filename):
    root = Path(filename).resolve().parent
    entities, skipped = {}, Counter()

    def add(kind, key, data, source):
        index = kind, int(key)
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

        def finish():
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
                        if card not in {"KEYWORD", "TITLE", "INCLUDE", "PART", "NODE",
                                        "ELEMENT_SHELL", "SECTION_SHELL", "SECTION_SHELL_TITLE"}:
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
                    elif card == "ELEMENT_SHELL":
                        f = fields(line, [8] * 6)
                        if len(f) != 6:
                            raise ValueError("expected EID PID N1 N2 N3 N4")
                        add(card, f[0], dict(zip("pid n1 n2 n3 n4".split(),
                                                map(int, f[1:]))), source)
                    elif card in {"PART", "SECTION_SHELL", "SECTION_SHELL_TITLE"}:
                        rows.append(line)
                    elif card in ("", "KEYWORD"):
                        raise ValueError("unexpected data outside a card")
                finish()
            except ValueError as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc

    visit(Path(filename).resolve(), ())
    if not entities:
        raise ValueError(f"{filename}: no supported entities")
    return entities, dict(skipped)


def compare(baseline, candidate, tol=0.0):
    """Return JSON-ready differences. Coordinate tolerance is per axis."""
    if not math.isfinite(tol) or tol < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    left, old_skips = read_deck(baseline)
    right, new_skips = read_deck(candidate)
    changes = []
    for key in sorted(left.keys() | right.keys()):
        before, a = left.get(key, ({}, None))
        after, b = right.get(key, ({}, None))
        delta = {}
        for name in sorted(before.keys() | after.keys()):
            x, y = before.get(name), after.get(name)
            if x == y or (name in ("x", "y", "z") and a and b and abs(x-y) <= tol):
                continue
            delta[name] = [x, y]
        if delta:
            status = "added" if not a else "removed" if not b else "modified"
            changes.append(dict(kind=key[0], id=key[1], status=status,
                                baseline=a, candidate=b, fields=delta))
    return dict(changes=changes, skipped=dict(baseline=old_skips, candidate=new_skips))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--tol", type=float, default=0, help="absolute coordinate tolerance per axis")
    parser.add_argument("--json", action="store_true", help="emit JSON to stdout")
    parser.add_argument("--strict", action="store_true", help="exit 2 for skipped keywords")
    args = parser.parse_args(argv)
    try:
        result = compare(args.baseline, args.candidate, args.tol)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    changes = result["changes"]
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{len(changes)} changed entities in supported cards")
        for c in changes:
            detail = ", ".join(f"{k} {x} -> {y}" for k, (x, y) in c["fields"].items())
            print(f"{c['status']:8} {c['kind']} {c['id']}  {detail}  "
                  f"[{c['baseline'] or '-'} -> {c['candidate'] or '-'}]")
    if any(result["skipped"].values()):
        print("WARNING: partial comparison, skipped cards", result["skipped"], file=sys.stderr)
        if args.strict:
            return 2
    return int(bool(changes))


if __name__ == "__main__":
    sys.exit(main())
