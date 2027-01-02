"""Compare translational acceleration and force histories in consistent run units."""
from collections import defaultdict
from math import fsum, hypot, isfinite
from pathlib import Path
import re

from dynadiff_materials import ordinate
from dynadiff_similarity import options, score_channel
from dynadiff_pulse import ACCEL, SECONDS, bounds, prepare
from dynadiff_results import compare_channel, value

FAMILIES = ("nodout", "rcforc", "secforc")
SIDE = {"slave": "A", "surfa": "A", "master": "B", "surfb": "B"}
CONTACT = re.compile(r"^(slave|master|surfa|surfb)\s+(\d+)\s+(.*)")
FIELD = re.compile(r"\b(time|x|y|z)\s*=?\s*([+\-.\d][^\s,]*)")
STATE = re.compile(r"\bat\s+time\s*=?\s*([^\s)]+)")
ROW = re.compile(r"^(\d+)(?:\s+|(?=[+-]))(.+)")
# Separate adjacent signed fields after a Fortran scientific exponent.
PACKED = re.compile(r"([ed][+-]?\d{2,3})(?=[+-])")


def read_vectors(path, family):
    records = defaultdict(list)
    grid = set()
    time = columns = None
    section_header = False
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for number, raw in enumerate(stream, 1):
            line = raw.strip().lower()
            if not line or line.startswith(("$", "#")):
                continue
            try:
                side = ""
                if family == "rcforc":
                    match = CONTACT.match(line)
                    if not match:
                        continue
                    side, ident, fields = match.groups()
                    side = SIDE[side]
                    data = dict(FIELD.findall(fields))
                    time, *xyz = [value(data[k]) for k in ("time", "x", "y", "z")]
                elif family == "nodout":
                    state = STATE.search(line)
                    if state:
                        time, columns = value(state[1]), None
                        continue
                    if "nodal point" in line:
                        labels = line.split("nodal point", 1)[1].split()
                        columns = None
                        if "x-accl" in labels:
                            columns = [labels.index(axis+"-accl") for axis in "xyz"]
                            if time is None:
                                raise ValueError("missing nodal time")
                            grid.add(time)
                        continue
                    match = ROW.match(line)
                    if columns is None or not match:
                        continue
                    ident, fields = match.groups()
                    tokens = PACKED.sub(r"\1 ", fields).split()
                    xyz = [value(tokens[i]) for i in columns]
                else:
                    if "section#" in line or ("section" in line and "time" in line):
                        section_header = True
                        continue
                    match = ROW.match(line)
                    if not match or not section_header:
                        continue
                    ident, fields = match.groups()
                    tokens = PACKED.sub(r"\1 ", fields).split()
                    if len(tokens) == 3 and records:  # integer first field of a continuation
                        continue
                    if len(tokens) != 5:
                        raise ValueError("expected time, three forces and total")
                    time, *xyz = map(value, tokens[:4])
                key = family, int(ident), side
                points = records[key]
                if points and time <= points[-1][0]:
                    raise ValueError("duplicate or decreasing time")
                magnitude = hypot(*xyz)
                if not isfinite(magnitude):
                    raise ValueError("magnitude overflow")
                grid.add(time)
                points.append((time, *xyz, magnitude))
            except (ValueError, KeyError, IndexError) as exc:
                raise ValueError(f"{path}:{number} invalid {family} record ({exc})") from exc
    if not records:
        raise ValueError(f"{path} has no supported {family} records")
    return records, grid


def read_run(source):
    path = Path(source)
    records, grids = {}, {}
    for file in sorted(path.iterdir()) if path.is_dir() else [path]:
        family = (file.name if path.is_dir() else file.stem).lower()
        if family in FAMILIES and file.is_file():
            if family in grids:
                raise ValueError(f"ambiguous {family} files in {path}")
            data, grids[family] = read_vectors(file, family)
            records.update(data)
    if not records:
        raise ValueError(f"expected nodout, rcforc or secforc in {path}")
    return records, grids


def metrics(points, start, end, integrate):
    clipped = [(start, ordinate(points, start))]
    clipped.extend(p for p in points if start < p[0] < end)
    if end > start:
        clipped.append((end, ordinate(points, end)))
    time, peak = max(clipped, key=lambda p: abs(p[1]))
    impulse = None
    if integrate and end > start:
        try:
            impulse = fsum((b[0]-a[0])*(a[1]/2+b[1]/2) for a, b in zip(clipped, clipped[1:]))
        except OverflowError as exc:
            raise ValueError("integral overflow") from exc
    return peak, time, impulse


def compare_histories(baseline, candidate, limit=50, *, cfc=None, time_unit=None,
                      pulse_threshold=None, align_node=None, accel_unit=None,
                      similarity=False, corridor=None, max_lag=None):
    config = options(similarity, corridor, max_lag)
    if type(limit) is not int or limit < 0:
        raise ValueError("history limit must be a nonnegative integer")
    runs = [read_run(path) for path in (baseline, candidate)]
    labels = [Path(p).name for p in (baseline, candidate)]
    keys = sorted(runs[0][0].keys() | runs[1][0].keys())
    if not runs[0][1].keys() & runs[1][1].keys():
        raise ValueError("no common history file type")
    processing = any(x is not None for x in (cfc, time_unit, pulse_threshold, align_node, accel_unit))
    settings, originals = prepare(runs, cfc, time_unit, pulse_threshold, align_node, accel_unit) if processing else ({}, [])
    offsets = settings.get("origins", [0., 0.])
    rows = []
    for key in keys:
        family, ident, side = key
        samples = [data.get(key, []) for data, _ in runs]
        grids = [g.get(family, ()) for _, g in runs]
        a, b = samples
        status = "unchanged" if a == b else "added" if not a else "removed" if not b else "modified"
        if align_node is not None:
            samples = [[(p[0]-origin, *p[1:]) for p in points]
                       for points, origin in zip(samples, offsets)]
            a, b = samples
        name = f"{family.upper()} {ident}" + (f" side {side}" if side else "")
        row = dict(name=name, status=status, metrics={}, curves={}, note="")
        if config:
            row["similarity"] = {}
        if any(p and len(p) != len(g) for p, g in zip(samples, grids)):
            row["note"] = "Incomplete history"
        elif a and b and (a[0][0], a[-1][0]) != (b[0][0], b[-1][0]):
            row["note"] = "Different time ranges"
        pulse = processing and family == "nodout"
        retain = not limit or len(rows) < limit
        if pulse and pulse_threshold and a and b and row["note"] != "Incomplete history":
            spans = [bounds(points, pulse_threshold) for points in samples]
            if all(start is not None and end is not None for start, end in spans):
                x, y = [end-start for start, end in spans]
                row["duration"] = [x, y, y-x]
            else:
                row["note"] = (row["note"]+" · " if row["note"] else "")+"Pulse duration unavailable"
        if retain and pulse and cfc:
            row["overlays"] = {}
        for index, axis in enumerate(("X", "Y", "Z", "Resultant"), 1):
            series = [[(p[0], p[index]) for p in points] for points in samples]
            pair = compare_channel(*series, grids, labels)
            row["curves"][axis] = pair
            if "overlays" in row:
                for j, side in enumerate(("baseline", "candidate")):
                    if key in originals[j]:
                        raw = [(p[0]-offsets[j], p[index]) for p in originals[j][key]]
                        row["overlays"].setdefault(side, {})[axis] = compare_channel(
                            raw, series[j], [grids[j]]*2, ["Raw", f"CFC {cfc}"])
            if not pair["overlap"]:
                if a and b and not row["note"].startswith("Incomplete"):
                    row["note"] = "No shared time"
                continue
            start, end = pair["overlap"]
            row["window"] = [start, end]
            integrate = (family != "nodout" or pulse) and index < 4
            values = [metrics(p, start, end, integrate) for p in series]
            result = {}
            for field, (old, new) in zip(("peak", "time", "delta_v" if pulse else "impulse"), zip(*values)):
                if old is not None:
                    if field == "delta_v" and accel_unit:
                        scale = ACCEL[accel_unit]*SECONDS[time_unit]
                        old, new = old*scale, new*scale
                    if not all(map(isfinite, (old, new, new-old))):
                        raise ValueError("history metric overflow")
                    result[field] = [old, new, new-old]
            row["metrics"][axis] = result
            if config:
                score = score_channel(series, pair, result, config)
                if score:
                    row["similarity"][axis] = score
        if limit and len(rows) >= limit:
            row.pop("curves")
        rows.append(row)
    return dict(similarity=config, processing=settings, baseline=labels[0], candidate=labels[1], rows=rows,
                changed=any(r["status"] != "unchanged" for r in rows),
                omitted=max(0, len(rows)-limit) if limit else 0)


def print_histories(report):
    print("Crash pulses and forces (baseline -> candidate, signed delta)")
    if report["processing"]:
        print("Pulse settings", report["processing"])
    if report.get("similarity"):
        print("Similarity settings", report["similarity"])
    for row in report["rows"]:
        print(row["name"], row["status"], row["note"], row.get("window", ""))
        if "duration" in row:
            print("  duration", *row["duration"])
        for axis, fields in row["metrics"].items():
            print(" ", axis, *[f"{k} {a:g} -> {b:g} ({delta:+g})"
                               for k, (a, b, delta) in fields.items()])
            if "similarity" in row:
                score = row["similarity"].get(axis)
                if score:
                    print("    " + "  ".join(f"{k} {v:g}" if v is not None else f"{k} n/a"
                                              for k, v in score.items()))
                else:
                    print("    similarity unavailable")
