"""Evaluate explicit project limits against ASCII solver evidence."""
import json
from decimal import Decimal
from math import isfinite
from pathlib import Path
from sys import float_info

from dynadiff_diagnostics import scan
from dynadiff_results import histories, RESIDUAL

LEVELS = ("PASS", "WARN", "FAIL")
NAMES = {
    "energy_ratio_error_pct": "Energy ratio deviation (%)",
    "energy_residual_pct": "Energy balance residual (%)",
    "hourglass_pct": "Hourglass / peak internal (%)",
    "added_mass_pct": "Reported mass increase (%)",
    "added_mass": "Added mass (run units)",
    "warnings": "Solver warning occurrences",
}
CHANNELS = {
    "energy_ratio_error_pct": ("energy ratio",),
    "energy_residual_pct": (RESIDUAL, "total energy"),
    "hourglass_pct": ("hourglass energy", "internal energy"),
    "added_mass_pct": ("added mass %",),
    "added_mass": ("added mass",),
}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate gate key {key}")
        result[key] = value
    return result


def validate(config):
    def number(v):
        return type(v) in (int,float) and 0 <= v <= float_info.max

    if not isinstance(config,dict) or not config:
        raise ValueError("provide a nonempty object of gate limits")
    for key, limits in config.items():
        if key == "minimum_end_time":
            if not number(limits):
                raise ValueError("minimum_end_time must be finite and nonnegative")
        elif key not in NAMES:
            raise ValueError(f"unknown gate {key}")
        elif (not isinstance(limits,dict) or set(limits) != {"warn","fail"}
              or not all(number(v) for v in limits.values()) or limits["warn"] > limits["fail"]):
            raise ValueError(f"{key} needs finite limits with 0 <= warn <= fail")
    return config


def load_config(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8-sig"),object_pairs_hook=unique_keys))


def check(key, label, status, note, value=None, time=None, limits=None):
    return dict(key=key, label=label, status=status, note=note, value=value, time=time, limits=limits)


def numeric(key, value, time, limits, note):
    if not isfinite(value):
        return check(key,NAMES[key],"FAIL","Nonfinite result",limits=limits)
    status = "FAIL" if value > limits["fail"] else "WARN" if value > limits["warn"] else "PASS"
    return check(key,NAMES[key],status,note,value,time,limits)


def global_check(key, limits, channels, times):
    if key == "minimum_end_time":
        end = times[-1]
        return check(key,"End time","PASS" if end >= limits else "FAIL",
                     f"Last GLSTAT sample must reach {limits:g}",end,end,{"minimum":limits})
    required = CHANNELS[key]
    for name in required:
        points = channels.get(name,[])
        if len(points) != len(times):
            reason = f"{name} has {len(points)} of {len(times)} samples"
            if name == RESIDUAL:
                reason = "Need complete total energy and external work"
            return check(key,NAMES[key],"FAIL",reason,limits=limits)
    points = channels[required[0]]
    if key == "energy_ratio_error_pct":
        # Preserve decimal percent boundaries when a sample equals a project limit.
        t, v = max(points,key=lambda p:abs(p[1]-1))
        return numeric(key,float(abs(Decimal(str(v))-1)*100),t,limits,f"Reported ratio {v:.9g}")
    t, v = max(points,key=lambda p:abs(p[1]))
    note = f"Peak absolute {required[0]}"
    if key in ("energy_residual_pct","hourglass_pct"):
        denominator = channels[required[1]]
        if key == "energy_residual_pct":
            scale = abs(denominator[0][1])
            note = "Peak |change in total energy − change in work| / |first total energy|"
        else:
            scale = max(abs(y) for _,y in denominator)
            note = "Peak |hourglass| / peak |internal| over the full history"
        if not scale:
            return check(key,NAMES[key],"FAIL",note+" · zero denominator",limits=limits)
        v = float(Decimal(str(v))*100/Decimal(str(scale)))
    return numeric(key,abs(v),t,limits,note)


def evaluate(path, config):
    checks, files = [], []
    try:
        groups, audit = scan(path)
        files = audit["files"]
        errors = [g for g in groups.values() if g["severity"] in ("error","fatal")]
        stops = [f"{f['file']}:{f['error_stop']}" for f in files if "error_stop" in f]
        normal = [f"{f['file']}:{f['termination_line']}" for f in files if f["termination"]=="normal"]
        if stops:
            message = "Abnormal termination at "+", ".join(stops)
        elif errors:
            message = "Solver error at "+errors[0]["source"]+" "+errors[0]["example"]
        elif not normal:
            message = "No recognized normal termination marker"
        else:
            message = "Normal termination at "+", ".join(normal)
        checks.append(check("termination","Termination","PASS" if normal and not stops and not errors else "FAIL",message))
        if "warnings" in config:
            count = sum(g["count"] for g in groups.values() if g["severity"]=="warning")
            checks.append(numeric("warnings",count,None,config["warnings"],"Across all recognized logs"))
    except (OSError,ValueError) as exc:
        checks.append(check("termination","Termination","FAIL",str(exc)))
        if "warnings" in config:
            checks.append(check("warnings",NAMES["warnings"],"FAIL","Logs unavailable",limits=config["warnings"]))
    samples = 0
    if config.keys()-{"warnings"}:
        try:
            glstat = [p for p in path.iterdir() if p.name.lower()=="glstat" and p.is_file() and not p.is_symlink()]
            if len(glstat)!=1:
                raise ValueError("Expected exactly one GLSTAT file")
            data, _, grids, _ = histories(glstat[0])
            times = grids["glstat"]
            samples = len(times)
            if samples < 2:
                raise ValueError("Need at least two GLSTAT samples")
            failure = None
        except (ValueError,OSError) as exc:
            failure = str(exc)
        for key, limits in config.items():
            if key == "warnings":
                continue
            if failure:
                checks.append(check(key,NAMES.get(key,"End time"),"FAIL",failure,
                                    limits={"minimum":limits} if key=="minimum_end_time" else limits))
            else:
                checks.append(global_check(key,limits,data[None],times))
    status = max((c["status"] for c in checks),key=LEVELS.index)
    return dict(name=path.name or str(path),status=status,checks=checks,files=files,samples=samples)


def evaluate_runs(paths, config, fail_on_warn=False):
    validate(config)
    paths = list(map(Path,paths))
    if not paths or any(not p.is_dir() for p in paths):
        raise ValueError("--gates requires existing run directories")
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("duplicate gate run")
    runs = [evaluate(p,config) for p in paths]
    status = max((r["status"] for r in runs),key=LEVELS.index)
    blocked = status=="FAIL" or (fail_on_warn and status=="WARN")
    return dict(status=status,blocked=blocked,fail_on_warn=fail_on_warn,config=config,runs=runs)


def print_gates(report):
    print("Acceptance",report["status"],"· CI", "blocked" if report["blocked"] else "accepted")
    for i, run in enumerate(report["runs"],1):
        print(i,run["name"],run["status"])
        for c in run["checks"]:
            value = "" if c["value"] is None else f" {c['value']:.9g}"
            time = "" if c["time"] is None else f" at {c['time']:.9g}"
            print(f"  {c['status']} {c['key']}{value}{time} · {c['note']}")
