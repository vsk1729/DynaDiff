"""Generate two original rectangular grids locally, then check the exact diff."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dynadiff import compare


def grid(path, side, changed):
    with path.open("w", encoding="ascii") as deck:
        deck.write("*KEYWORD\n*NODE\n")
        for i in range(side * side):
            z = 1 if changed and i == 0 else 0
            deck.write(f"{i+1},{i%side},{i//side},{z}\n")
        deck.write("*ELEMENT_SHELL\n")
        for y in range(side-1):
            for x in range(side-1):
                n = y * side + x + 1
                pid = 2 if changed and n == 1 else 1
                deck.write(f"{n},{pid},{n},{n+1},{n+side+1},{n+side}\n")
        deck.write("*END\n")


def run(side):
    if side < 2:
        raise ValueError("grid side must be at least 2")
    with tempfile.TemporaryDirectory() as tmp:
        a, b = (Path(tmp) / name for name in ("a.k", "b.k"))
        grid(a, side, False)
        grid(b, side, True)
        start = perf_counter()
        result = compare(a, b)
        elapsed = perf_counter() - start
        actual = [(c["kind"], c["id"], c["fields"]) for c in result["changes"]]
        expected = [("ELEMENT_SHELL", 1, {"pid": [1, 2]}), ("NODE", 1, {"z": [0, 1]})]
        if actual != expected or any(result["skipped"].values()):
            raise AssertionError(actual[:10])
        stats = dict(nodes=side**2, shells=(side-1)**2, changes=len(actual),
                     seconds=round(elapsed, 3), input_bytes=a.stat().st_size+b.stat().st_size)
        if sys.platform.startswith("linux"):
            import resource
            stats["peak_rss_MiB"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1)
        return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", type=int, default=100)
    print(json.dumps(run(parser.parse_args().side), indent=2))
