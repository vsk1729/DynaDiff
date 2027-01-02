"""Read selected LS-DYNA text diagnostics without running a solver."""
from collections import Counter
from heapq import nsmallest
from itertools import chain
from math import isfinite
from pathlib import Path
import re

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[ed][+-]?\d+)?"
HEADER = re.compile(r"^\s*(?:\*+\s*)?(fatal(?:\s+error)?|error|warning)\b\s*[:#-]?\s*(\d+)?\s*(?:\(([a-z]+\s*[+\-]?\s*\d+)\))?\s*(.*)$", re.I)
STEP = re.compile(rf"^\s*(\d+)\s+t\s*=?\s*({NUMBER})\s+dt\s*=?\s*({NUMBER})(?=\s|$)", re.I)
LIMITER = re.compile(rf"^\s*(?:\d+\s+)?(shell|solid|beam|tshell|discrete)\s+(\d+)\s+(\d+)\s+({NUMBER})\s*$", re.I)
MINIMUM = re.compile(rf"^\s*(?:minimum|smallest|initial|critical)\s+time\s*step(?:\s+size)?[ .:=]+({NUMBER})(?=\s|$)", re.I)
PEN = re.compile(r"\binitial\s+penetrations?\b|\bpenetrating\s+node\b|contact interface\s+\d+\s+moved\b", re.I)
DEPTH = re.compile(rf"\b(?:depth|penetration(?:\s+(?:distance|amount))?|moved)[ =:]+({NUMBER})\b", re.I)
LEADING_TOTAL = re.compile(r"^(\d+)\s+(?:number of )?initial penetrations\b", re.I)
TOTAL = re.compile(r"(?:number of |total )?initial penetrations(?: detected)?[ .:=]+(\d+)\b", re.I)
DT = re.compile(r"\b(?:time\s*step|dtmin|dt2ms|dt)\b",re.I)
RANK = re.compile(r"mes\d{4,}",re.I)
ORDER = ("new","increased","changed","unassessed","not seen","decreased","resolved","persistent")


def inputs(path):
    path = Path(path)
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if not p.is_symlink() and p.is_file() and
                       (p.name.lower() in ("d3hsp","messag") or RANK.fullmatch(p.name)))
        if not files:
            raise ValueError(f"{path}: expected d3hsp, messag or mesNNNN files")
        return files
    return [path]


def number(token):
    v = float(token.lower().replace("d","e"))
    if not isfinite(v):
        raise ValueError("nonfinite diagnostic value")
    return v


def termination(line):
    if len(line)>120:
        return None
    text = re.sub(r"[\s*\-]+","",line.lower())
    if text in ("normaltermination","errortermination","abnormaltermination"):
        return "normal" if text=="normaltermination" else "error"


def scan(path):
    groups, coverage = {}, []
    for file in inputs(path):
        name = file.name.lower()
        family = "d3hsp" if name.startswith("d3hsp") else "messag" if name.startswith("messag") else "MPP" if RANK.fullmatch(name) else "log"
        audit = dict(file=file.name,family=family,lines=0,termination="unknown",replacements=0,
                     cycles=0,last_time=None,observations=0)
        coverage.append(audit)
        pending, table = None, 0

        def record(line,category,severity,code,message,key=None,value=None,mode=None):
            audit["observations"] += 1
            text = " ".join(message.split())
            identity = (family,category,severity,code,key or text.lower())
            entry = groups.get(identity)
            if entry is None:
                entry = groups[identity] = dict(family=family,category=category,severity=severity,
                                              code=code,count=0,value=value,mode=mode,
                                              example=text[:500],source=f"{file.name}:{line}")
            entry["count"] += 1
            if value is not None and ((mode=="minimum" and value<entry["value"]) or
                                      (mode=="maximum" and value>entry["value"])):
                entry.update(value=value,example=text[:500],source=f"{file.name}:{line}")

        def flush():
            nonlocal pending
            if not pending:
                return
            line,severity,code,body = pending
            pending = None
            message = " ".join(body).strip()
            category = "initial penetration" if PEN.search(message) else "timestep" if DT.search(message) else "solver"
            match = (TOTAL.search(message) or LEADING_TOTAL.search(message) or DEPTH.search(message)) if category=="initial penetration" else None
            if match:
                key = (message[:match.start(1)]+"#"+message[match.end(1):]).lower()
                record(line,category,severity,code,message,key,abs(number(match[1])),"maximum")
            else:
                record(line,category,severity,code,message or code or severity)

        with file.open(encoding="utf-8-sig",errors="replace") as stream:
            for i,raw in enumerate(stream,1):
                if "\0" in raw:
                    raise ValueError(f"{file.name}: expected text, found binary data")
                audit["lines"] = i
                audit["replacements"] += raw.count("\ufffd")
                text = raw.strip()
                if not text:
                    flush()
                    continue
                stop = termination(text)
                if stop:
                    flush()
                    if stop == "error":
                        audit.setdefault("error_stop", i)
                    audit["termination"] = stop
                    audit["termination_line"] = i
                    table = 0
                    continue
                cycle = STEP.match(text)
                if cycle:
                    flush()
                    audit["cycles"] += 1
                    audit["last_time"] = number(cycle[2])
                    record(i,"timestep","metric","cycle DT",text,"cycle",number(cycle[3]),"minimum")
                    table = 0
                    continue
                if re.search(r"\bsmallest\s+time\s*steps\b",text,re.I) and not HEADER.match(text):
                    flush()
                    table = 210
                    continue
                if table:
                    table -= 1
                    row = LIMITER.match(text)
                    if row:
                        key = f"{row[1].lower()} {row[2]} · PID {row[3]}"
                        record(i,"timestep","metric",key,text,key,number(row[4]),"minimum")
                        continue
                    if not re.search(r"element|number|part|time\s*step|^[-= ]+$",text,re.I):
                        table = 0
                dt = MINIMUM.match(text)
                if dt:
                    flush()
                    label = " ".join(text[:dt.start(1)].strip(" .=:").lower().split())
                    record(i,"timestep","metric",label,text,label,number(dt[1]),"minimum")
                    continue
                header = HEADER.match(text)
                if header:
                    flush()
                    severity = header[1].lower().split()[0]
                    code = " ".join(x for x in (header[2],header[3]) if x)
                    body = header[4]
                    if header[2] and not header[3] and re.match(r"number of initial penetrations\b",body,re.I):
                        body,code = header[2]+" "+body,""
                    pending = (i,severity,code,[body] if body else [])
                    table = 0
                    continue
                if not pending and LEADING_TOTAL.match(text):
                    pending = (i,"notice","",[text])
                    continue
                if pending and ((not pending[3] and not text.startswith("*")) or (raw[:1].isspace() and len(pending[3])<3 and
                                                   not PEN.search(text) and not text.startswith("*"))):
                    pending[3].append(" ".join(text.split())[:500])
                    continue
                flush()
                if re.search(r"\bnegative\s+volume\b",text,re.I):
                    record(i,"solver","notice","",text)
                elif PEN.search(text):
                    pending = (i,"notice","",[text])
                elif DT.search(text) and re.search(r"too small|below|collapse|negative|controlled by",text,re.I):
                    record(i,"timestep","notice","",text)
            flush()
        if not audit["lines"]:
            raise ValueError(f"{file.name}: empty solver log")
    states = {f["termination"] for f in coverage}
    status = "error" if "error" in states else "normal" if "normal" in states else "unknown"
    return groups,dict(name=Path(path).name,files=coverage,termination=status,
                       observations=sum(f["observations"] for f in coverage))


def compare_diagnostics(baseline,candidate,limit=1000):
    if type(limit) is not int or limit<0:
        raise ValueError("diagnostic limit must be a nonnegative integer")
    before,old = scan(baseline)
    after,new = scan(candidate)
    warnings, counts = [],Counter()
    incomplete = set()
    for label,run in (("Baseline",old),("Candidate",new)):
        if run["termination"]=="unknown":
            warnings.append(f"{label} · No recognized termination marker")
        for f in run["files"]:
            if not f["observations"] and f["termination"]=="unknown":
                warnings.append(f"{label} · No recognized diagnostics in {f['file']}")
                incomplete.add(f["family"])
            if f["replacements"]:
                incomplete.add(f["family"])
                warnings.append(f"{label} · Decoding replacements in {f['file']}")
    def families(r):
        return Counter(f["family"] for f in r["files"])
    x,y = families(old),families(new)
    for family in sorted(x.keys() | y.keys()):
        if x[family]!=y[family]:
            incomplete.add(family)
            warnings.append(f"{family} · file count changed from {x[family]} to {y[family]}")
    def ranks(run):
        return {f["file"].lower() for f in run["files"] if f["family"]=="MPP"}
    if ranks(old)!=ranks(new) and x["MPP"]==y["MPP"] and x["MPP"]>1:
        incomplete.add("MPP")
        warnings.append("MPP · rank file names differ")
    def last_time(run):
        return max((f["last_time"] for f in run["files"] if f["last_time"] is not None),default=None)
    short = last_time(old) is not None and last_time(new) is not None and last_time(new)<last_time(old)
    if short:
        warnings.append("Candidate · Last reported cycle time is earlier. Check that the runs cover the same interval")
    def rows():
        for key in chain(before,(k for k in after if k not in before)):
            a,b = before.get(key),after.get(key)
            item = a or b
            delta = None
            if item["family"] in incomplete:
                status = "unassessed"
            elif not a:
                status = "new"
            elif not b:
                status = "resolved" if new["termination"]=="normal" and not short else "not seen"
            elif item["mode"]:
                delta = b["value"]-a["value"]
                if not isfinite(delta):
                    raise ValueError("diagnostic delta exceeds numeric range")
                status = "increased" if delta>0 else "decreased" if delta<0 else "persistent"
                if delta==0 and a["count"]!=b["count"] and item["severity"]!="metric":
                    status = "changed"
            elif a["count"]!=b["count"]:
                status = "increased" if b["count"]>a["count"] else "decreased"
            else:
                status = "persistent"
            counts[status] += 1
            yield dict(status=status,category=item["category"],severity=item["severity"],code=item["code"],
                       family=item["family"],baseline=a,candidate=b,delta=delta)
    def rank(row):
        return (ORDER.index(row["status"]),("fatal","error","warning","notice","metric").index(row["severity"]),
                row["family"],row["code"],(row["candidate"] or row["baseline"])["source"])
    records = nsmallest(limit,rows(),key=rank) if limit else sorted(rows(),key=rank)
    changed = (old["termination"]!=new["termination"] or short or x!=y or
               any(k not in ("persistent","unassessed") for k in counts) or ranks(old)!=ranks(new))
    return dict(baseline=old,candidate=new,counts=dict(counts),warnings=warnings,records=records,
                changed=changed,omitted=sum(counts.values())-len(records))


def print_diagnostics(report):
    print("Solver diagnostics",report["counts"])
    for name in ("baseline","candidate"):
        run = report[name]
        print(f"  {name} {run['name']} · {run['termination']} termination · {run['observations']} observations")
    for warning in report["warnings"]:
        print("  Coverage:",warning)
    for row in report["records"][:30]:
        def label(s):
            if not s:
                return "—"
            return f"{s['value'] if s['mode'] else s['count']} [{s['source']}]"
        print(f"  {row['status']} {row['category']} {row['severity']} {row['code']} "
              f"{label(row['baseline'])} -> {label(row['candidate'])}  "
              f"{(row['candidate'] or row['baseline'])['example']}")
