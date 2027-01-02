"""Compare multiple ASCII runs over fixed baseline windows."""
import csv
from math import fsum, isfinite
from pathlib import Path

from dynadiff_histories import metrics, read_run
from dynadiff_pulse import ACCEL, SECONDS, prepare
from dynadiff_results import compare_channel
from dynadiff_similarity import options, score_channel


def source(key):
    family, ident, side = key
    return f"{family.upper()} {ident}" + (f" side {side}" if side else "")


def read_goals(specs, tolerance):
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError("goal tolerance must be a finite nonnegative percentage")
    if tolerance and not specs:
        raise ValueError("--goal-tolerance requires --goal")
    goals = {}
    for spec in specs:
        key, _, direction = spec.rpartition("=")
        if not key or direction not in ("lower", "higher") or key in goals:
            raise ValueError(f"expected unique SOURCE/AXIS/METRIC=lower or higher, got {spec}")
        goals[key] = direction
    return goals


def assess(old, new, direction, tolerance):
    delta = new-old
    pct = delta/abs(old)*100 if old else None
    if not isfinite(delta) or (pct is not None and not isfinite(pct)):
        raise ValueError("variant delta overflow")
    if not direction:
        status = "changed" if delta else "unchanged"
    elif abs(delta) <= abs(old)*(tolerance/100) or (tolerance and pct is not None and abs(abs(pct)-tolerance) <= tolerance*1e-12):
        status = "within tolerance"
    else:
        status = "improved" if (delta > 0) == (direction == "higher") else "regressed"
    return dict(value=new, delta=delta, percent=pct, status=status)


def load(path, cfc, unit, accel, *, baseline=False):
    run = read_run(path)
    if (baseline or "nodout" in run[1]) and (cfc is not None or accel is not None):
        prepare([run], cfc, unit, None, None, accel)
    return run


def compare_variants(baseline, variants, *, goals=(), tolerance=0., cfc=None,
                     time_unit=None, accel_unit=None, corridor=None, max_lag=None):
    paths = [Path(baseline), *map(Path, variants)]
    if len(paths) < 3:
        raise ValueError("--variants needs a baseline and at least two candidates")
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("use distinct run paths")
    config = options(True, corridor, max_lag)
    targets = read_goals(goals, tolerance)
    base, grids = load(paths[0], cfc, time_unit, accel_unit, baseline=True)
    if time_unit is not None and time_unit not in SECONDS:
        raise ValueError("unsupported time unit")
    factor = ACCEL[accel_unit]*SECONDS[time_unit] if accel_unit else 1.
    definitions, channels = {}, []
    for key, samples in sorted(base.items()):
        label = source(key)
        if len(samples) < 2 or len(samples) != len(grids[key[0]]):
            raise ValueError(f"{label} needs a complete baseline with at least two samples")
        start, end = samples[0][0], samples[-1][0]
        for i, axis in enumerate(("X", "Y", "Z", "Resultant"), 1):
            channel = f"{label}/{axis}"
            old = [(p[0], p[i]) for p in samples]
            integral = "delta_v" if key[0] == "nodout" else "impulse"
            peak, time, area = metrics(old, start, end, i < 4)
            values = {"peak": abs(peak), "time": time}
            if area is not None:
                values[integral] = area*factor if integral == "delta_v" else area
            for metric, value in values.items():
                name = f"{channel}/{metric}"
                if not isfinite(value):
                    raise ValueError(f"invalid baseline value for {name}")
                if metric == "time" and not peak and name in targets:
                    raise ValueError(f"zero baseline peak has no meaningful peak time for {name}")
                definitions[name] = dict(baseline=None if metric == "time" and not peak else value,
                                         goal=targets.get(name), window=[start, end])
            channels.append((key, i, channel, old, values))
    unknown = targets.keys()-definitions.keys()
    if unknown:
        raise ValueError("unknown goal " + ", ".join(sorted(unknown)))
    results = []
    for number, path in enumerate(paths[1:], 1):
        data, times = load(path, cfc, time_unit, accel_unit)
        notes, cells, scores, errors = {}, {}, {}, []
        for key, i, channel, old, values in channels:
            points = data.get(key)
            start, end = old[0][0], old[-1][0]
            if not points:
                notes[source(key)] = "missing"
                continue
            if len(points) != len(times[key[0]]):
                notes[source(key)] = "incomplete"
                continue
            if points[0][0] > start or points[-1][0] < end:
                notes[source(key)] = "short coverage"
                continue
            new = [(p[0], p[i]) for p in points]
            peak, time, area = metrics(new, start, end, i < 4)
            candidate = dict(peak=abs(peak), time=time)
            if area is not None:
                candidate["delta_v" if key[0]=="nodout" else "impulse"] = (
                    area*factor if key[0]=="nodout" else area)
            for metric, value in values.items():
                name = f"{channel}/{metric}"
                if metric == "time" and (not peak or not values["peak"]):
                    if name in targets:
                        notes[name] = "undefined peak time"
                    continue
                cells[name] = assess(value, candidate[metric], targets.get(name), tolerance)
            pair = compare_channel(old, new, (old, new), ("base", "variant"))
            summary = {"peak": [values["peak"], peak, 0], "time": [values["time"],time,time-values["time"]]}
            score = score_channel((old, new), pair, summary, config)
            if not score:
                raise ValueError(f"cannot score {channel}")
            scores[channel] = score
            if i < 4 and score["nrmse"] is not None:
                errors.append(score["nrmse"])
            elif i < 4 and peak and not targets:
                notes[channel] = "new signal on zero baseline"
        counts = [sum(c["status"] == status for c in cells.values())
                  for status in ("improved", "regressed", "within tolerance")]
        mean = fsum(errors)/len(errors) if errors and not notes else None
        if mean is None and not targets and not notes:
            notes["ranking"] = "no nonzero baseline components"
        results.append(dict(id=number, name=path.name, changed=data!=base, notes=notes,
                            added=sorted(source(k) for k in data.keys()-base.keys()),
                            improved=counts[0], regressed=counts[1], neutral=counts[2],
                            mean_nrmse=mean, cells=cells, scores=scores, rank=None))

    def order(run):
        if run["notes"]:
            return (1,)
        return (0, run["regressed"], -run["improved"], run["mean_nrmse"] or 0.)

    results.sort(key=order)
    for i, run in enumerate(results):
        if not run["notes"]:
            run["rank"] = results[i-1]["rank"] if i and order(results[i-1]) == order(run) else i+1
    return dict(baseline=paths[0].name, definitions=definitions, runs=results,
                changed=any(r["changed"] for r in results), goals=targets, tolerance=tolerance,
                time_unit=time_unit or "run time", accel_unit=accel_unit, cfc=cfc, similarity=config)


def safe(text):
    return "'"+text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def export_csv(report, stream):
    writer = csv.writer(stream)
    fields = ("nrmse","correlation","best_correlation","lag","inside_percent")
    writer.writerow(["baseline_run","variant_id","variant","rank","mean_nrmse","improved","regressed","within_tolerance","kpi","start","end","goal",
                     "tolerance_pct","baseline","value","delta","delta_pct","status",*fields,
                     "time_unit","accel_unit","cfc","corridor_pct","coverage_notes","added_sources"])
    for run in report["runs"]:
        notes = " | ".join(f"{k} {v}" for k,v in run["notes"].items())
        for name, spec in report["definitions"].items():
            cell = run["cells"].get(name,{})
            scores = run["scores"].get(name.rsplit("/",1)[0],{})
            writer.writerow([safe(report["baseline"]), run["id"], safe(run["name"]), run["rank"],
                             run["mean_nrmse"],run["improved"],run["regressed"],run["neutral"],
                             name, *spec["window"], spec["goal"], report["tolerance"], spec["baseline"],
                             cell.get("value"),cell.get("delta"),cell.get("percent"),
                             cell.get("status","unavailable"),*[scores.get(k) for k in fields],
                             report["time_unit"],report["accel_unit"],report["cfc"],
                             report["similarity"]["corridor_percent"],notes,
                             " | ".join(run["added"])])


def print_variants(report):
    print("Baseline",report["baseline"]," | Goals",len(report["goals"]))
    for run in report["runs"]:
        print(run["rank"] or "-",run["name"],"improved",run["improved"],"regressed",run["regressed"],
              "mean NRMSE",run["mean_nrmse"],run["notes"] or "")
        for goal in report["goals"]:
            print(" ", goal, run["cells"].get(goal,"unavailable"))
