"""Build the read-only field index from an offline MIT PyDyna source checkout.

Pass the codegen folder from the revision listed in THIRD_PARTY.md.
Never load user models, execute generated code, or access the network.
"""
import json
from pathlib import Path
import sys


def extract(folder):
    data = json.loads((folder / "kwd.json").read_text(encoding="utf8"))
    extras = json.loads((folder / "additional-cards.json").read_text(encoding="utf8"))
    data.update({"_" + k: [v] for k, v in extras.items() if k.startswith("CONTACT_")})
    return {k: [[[f.get(p) for p in ("name", "position", "width", "type")]
                for f in row["fields"]] for row in cards] for k, cards in data.items()}


def generate(raw):
    rows, index = {}, {}
    types = {"real": "r", "integer": "i", "string": "s", "real-integer": "n"}
    for key, block in sorted(raw.items()):
        ids = []
        for record in block:
            row = []
            end = 0
            for label, pos, width, dtype in record:
                if not width or pos is None or pos < end or width <= 0:
                    row = []
                    break
                label = "_".join(str(label or "-").strip().lower().split())
                row.append((label, pos, width, types[dtype]))
                end = pos + width
            ids.append(rows.setdefault(tuple(row), len(rows)))
        index[key] = tuple(ids)
    with Path("dynadiff_layouts.py").open("w", encoding="utf8", newline="\n") as f:
        f.write('"""Generated layout hints from MIT-licensed PyDyna. See LICENSE-PYDYNA and THIRD_PARTY.md.\n')
        f.write('Each slot is (field, offset, width, type). Empty rows require raw comparison.\n"""\n')
        f.write("ROWS = (\n")
        for row in rows:
            f.write(f"    {row!r},\n")
        f.write(")\n\nINDEX = {\n")
        for key, ids in index.items():
            f.write(f"    {key!r}: {ids!r},\n")
        f.write("}\n")


if __name__ == "__main__":
    generate(extract(Path(sys.argv[1])))
