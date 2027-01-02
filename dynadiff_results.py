"""Compare labeled GLSTAT and MATSUM ASCII histories in common deck units."""
from collections import defaultdict
from math import isfinite
from pathlib import Path
import re

from dynadiff_materials import ordinate, overlay

LABELS = {
    "time": "time", "time step": "time step",
    "kinetic energy": "kinetic energy", "internal energy": "internal energy",
    "hourglass energy": "hourglass energy", "total energy": "total energy",
    "external work": "external work", "sliding interface energy": "sliding interface energy",
    "sliding energy": "sliding interface energy", "system damping energy": "system damping energy",
    "spring and damper energy": "spring and damper energy", "added mass": "added mass",
    "percentage increase": "added mass %", "percentage mass increase": "added mass %",
    "energy ratio": "energy ratio", "total energy / initial energy": "energy ratio",
    "energy ratio w/o eroded energy": "energy ratio without eroded energy",
    "energy ratio without eroded energy": "energy ratio without eroded energy",
    "eroded kinetic energy": "eroded kinetic energy", "eroded internal energy": "eroded internal energy",
}
MAT = {"inten":"internal energy","kinen":"kinetic energy","hgeng":"hourglass energy",
       "+mass":"added mass","added_mass":"added mass","internal_energy":"internal energy",
       "kinetic_energy":"kinetic energy","hourglass_energy":"hourglass energy"}
FIELD = re.compile(r"(?<![\w+])(?P<label>time|mat\.?\s*#?|part|pid|inten|kinen|hgeng|\+mass|added_mass|"
                   r"internal_energy|kinetic_energy|hourglass_energy)\s*=\s*(?P<num>[^,\s]+)",re.I)
GLOBAL = re.compile(r"^\s*([a-z][a-z /_%-]*?)\s*(?:\.+|[:=])\s*(\S+)",re.I)
RESIDUAL = "energy balance residual"


def value(token):
    token = re.sub(r"(?<=\d)([+-]\d{2,3})$",r"e\1",token.lower().replace("d","e"))
    x = float(token)
    if not isfinite(x):
        raise ValueError("nonfinite value")
    return x


def read_history(path, matsum):
    channels = defaultdict(lambda: defaultdict(list))
    times, names = [], {}
    pid, legend = None, False
    with path.open(encoding="utf-8-sig",errors="replace") as stream:
        for line_no,line in enumerate(stream,1):
            try:
                if "\0" in line:
                    raise ValueError("binary input requires an ASCII export")
                if "{BEGIN LEGEND}" in line.upper():
                    legend = True
                    continue
                if "{END LEGEND}" in line.upper():
                    legend = False
                    continue
                if legend:
                    parts = line.strip().split(None,1)
                    if len(parts)==2 and parts[0].isdigit():
                        names[int(parts[0])] = parts[1][:150]
                    continue
                if matsum:
                    fields = (m.groups() for m in FIELD.finditer(line))
                else:
                    match = GLOBAL.match(line)
                    if not match:
                        continue
                    field = " ".join(match[1].lower().replace("_"," ").split())
                    field = re.sub(r"\s*/\s*"," / ",field) if "total energy" in field else field
                    if field not in LABELS:
                        continue
                    fields = [(field,match[2])]
                for key,token in fields:
                    key = key.lower()
                    if key=="time":
                        t = value(token)
                        if times and t<=times[-1]:
                            raise ValueError("duplicate or decreasing time, split restart histories first")
                        times.append(t)
                        pid = None
                    elif not times:
                        continue
                    elif matsum and key not in MAT:
                        pid = int(token)
                        if pid<=0:
                            raise ValueError("expected positive MATSUM ID")
                    else:
                        if matsum and pid is None:
                            raise ValueError("missing MATSUM ID")
                        name = MAT[key] if matsum else LABELS[key]
                        points = channels[pid][name]
                        if points and points[-1][0]==times[-1]:
                            raise ValueError(f"duplicate {name} at time {times[-1]}")
                        points.append([times[-1],value(token)])
            except ValueError as exc:
                raise ValueError(f"{path.name}:{line_no} · {exc}") from exc
    if not channels:
        raise ValueError(f"{path.name}: no supported ASCII histories")
    return channels,times,names


def histories(folder):
    folder = Path(folder)
    if folder.is_dir():
        files = [p for p in folder.iterdir() if p.is_file() and not p.is_symlink()
                 and p.name.lower() in ("glstat","matsum")]
    else:
        files = [folder]
    if not files:
        raise ValueError(f"{folder}: expected glstat or matsum")
    data, names, times, warnings = {}, {}, {}, []
    for path in sorted(files):
        family = path.name.lower().split(".")[0]
        if family not in ("glstat","matsum") or family in times:
            raise ValueError(f"{path.name}: expected a unique glstat or matsum file")
        channels,grid,legend = read_history(path,family=="matsum")
        data.update(channels)
        times[family] = grid
        if family=="matsum":
            names = legend
    for pid,channels in data.items():
        family = "glstat" if pid is None else "matsum"
        for key,points in channels.items():
            if len(points)!=len(times[family]):
                warnings.append(f"{family} {pid or ''} · incomplete {key}, comparison disabled")
    g = data.get(None,{})
    total,work = g.get("total energy",[]),g.get("external work",[])
    if total and len(total)==len(work)==len(times["glstat"]):
        g[RESIDUAL] = [[t,(e-total[0][1])-(w-work[0][1])] for (t,e),(_,w) in zip(total,work)]
        if not all(isfinite(y) for _,y in g[RESIDUAL]):
            raise ValueError("energy balance overflow")
    if g and "energy ratio" not in g and RESIDUAL not in g:
        warnings.append("No reported energy ratio or complete total energy and work pair")
    audit = dict(name=folder.name,files={k:dict(samples=len(v),start=v[0],end=v[-1]) for k,v in times.items()},
                 parts=len(data)-int(None in data),warnings=warnings)
    return data,names,times,audit


def compare_channel(a,b,grids,labels):
    def series(points,grid,label):
        if not points:
            return None
        warning = None if len(points)==len(grid) else "Incomplete history"
        return dict(points=points if not warning else [],label=label,warning=warning,
                    maximum=max(points,key=lambda p:p[1]),minimum=min(points,key=lambda p:p[1]))
    left,right = (series(p,g,l) for p,g,l in zip((a,b),grids,labels))
    pair = overlay(left,right)
    pair["changed"] = a!=b
    pair["end"] = None
    if pair["overlap"]:
        t = pair["overlap"][1]
        pair["end"] = [ordinate(a,t),ordinate(b,t)]
    elif a and b and not left["warning"] and not right["warning"]:
        t = max(a[0][0],b[0][0])
        if t==min(a[-1][0],b[-1][0]):
            pair["end"] = [ordinate(a,t),ordinate(b,t)]
            pair["overlap"] = [t,t]
    if pair["end"]:
        delta = pair["end"][1]-pair["end"][0]
        if not isfinite(delta):
            raise ValueError("channel delta overflow")
        pair["delta"] = delta
    return pair


def compare_results(baseline,candidate,limit=50):
    if type(limit) is not int or limit<0:
        raise ValueError("result part limit must be a nonnegative integer")
    a,na,ta,old = histories(baseline)
    b,nb,tb,new = histories(candidate)
    labels = old["name"],new["name"]
    warnings = []
    for family in sorted(ta.keys() | tb.keys()):
        if family not in ta or family not in tb:
            warnings.append(f"{family} missing from one run")
        elif ta[family][0]!=tb[family][0] or ta[family][-1]!=tb[family][-1]:
            warnings.append(f"{family} time ranges differ. Deltas use shared times only")

    def curves(pid):
        x,y = a.get(pid,{}),b.get(pid,{})
        family = "glstat" if pid is None else "matsum"
        grids = ta.get(family,[]),tb.get(family,[])
        return {k:compare_channel(x.get(k),y.get(k),grids,labels)
                for k in sorted(x.keys() | y.keys(),key=lambda k:(k!="internal energy",k))}

    window = None
    if "matsum" in ta and "matsum" in tb:
        lo,hi = max(t["matsum"][0] for t in (ta,tb)),min(t["matsum"][-1] for t in (ta,tb))
        if lo<hi:
            window = [lo,hi]
        else:
            warnings.append("No shared MATSUM interval for internal energy change")

    def part_value(data,times,pid,key):
        pts = data.get(pid,{}).get(key)
        if window and pts and len(pts)==len(times["matsum"]):
            result = ordinate(pts,window[1])
            if key=="internal energy":
                result -= ordinate(pts,window[0])
            if not isfinite(result):
                raise ValueError("part energy overflow")
            return result

    parts = []
    for pid in (a.keys() | b.keys())-{None}:
        metrics = {}
        for key in ("internal energy","hourglass energy","added mass","kinetic energy"):
            x,y = part_value(a,ta,pid,key),part_value(b,tb,pid,key)
            delta = y-x if x is not None and y is not None else None
            if delta is not None and not isfinite(delta):
                raise ValueError("part delta overflow")
            metrics[key] = dict(baseline=x,candidate=y,delta=delta)
        status = ("candidate only" if pid not in a else "baseline only" if pid not in b else
                  "changed" if a[pid]!=b[pid] else "same")
        parts.append(dict(pid=pid,names=[na.get(pid),nb.get(pid)],status=status,
                          metrics=metrics,**metrics["internal energy"]))
    parts.sort(key=lambda p:(p["delta"] is None,-abs(p["delta"] or 0),p["pid"]))
    selected = parts[:limit] if limit else parts
    for p in selected:
        p["curves"] = curves(p["pid"])
    global_curves = curves(None)
    changed = ta!=tb or a!=b
    return dict(baseline=old,candidate=new,curves=global_curves,parts=parts,window=window,
                warnings=warnings,omitted=len(parts)-len(selected),changed=changed)


def print_results(report):
    print("GLSTAT / MATSUM · run units")
    for name in ("baseline","candidate"):
        run = report[name]
        print(f"  {name} {run['name']} · {run['parts']} part IDs",run["files"])
        for message in run["warnings"][:10]:
            print("  Coverage:",message)
    for message in report["warnings"]:
        print("  Coverage:",message)
    for key,pair in report["curves"].items():
        if pair["end"]:
            print(f"  {key} at {pair['overlap'][1]:.7g} · {pair['end'][0]:.7g} -> "
                  f"{pair['end'][1]:.7g} · delta {pair['delta']:+.7g}")
        else:
            print(f"  {key} · no shared value")
    if report["parts"]:
        print("  Part internal energy change over",report["window"])
        for p in report["parts"][:20]:
            print(f"    {p['pid']} {p['status']} · {p['baseline']} -> {p['candidate']} · delta {p['delta']}")
