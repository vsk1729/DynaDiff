"""Rank solver evidence and trace explicit candidate references to deck edits."""
from collections import defaultdict
from math import isfinite
from pathlib import Path
import re

from dynadiff_diagnostics import LIMITER, RANK, scan
from dynadiff_impact import family
from dynadiff_materials import ordinate
from dynadiff_results import read_history
from dynadiff_solid_beam import assess, DEFAULTS

NEGATIVE = re.compile(r"\bnegative\s+volume\b", re.I)
ENTITY = re.compile(r"\b(solid|shell|beam|element|part|node|pid|mid|material|section|secid)"
                    r"(?:\s+element)?(?:\s+(?:id|number|no\.?))?\s*[:=#]?\s*(\d+)\b",re.I)
MESH = ("ELEMENT_SOLID","ELEMENT_SHELL","ELEMENT_BEAM")


def evidence(path):
    path = Path(path)
    files = [p for p in path.iterdir() if p.is_file() and not p.is_symlink()]
    logs = any(p.name.lower() in ("messag","d3hsp") or RANK.fullmatch(p.name) for p in files)
    groups, audit = scan(path) if logs else ({},None)
    mats = [p for p in files if p.name.lower()=="matsum"]
    if len(mats)>1:
        raise ValueError("ambiguous MATSUM files")
    data, times, _ = read_history(mats[0],True) if mats else ({},[],{})
    return groups,audit,data,times


def index_cards(deck):
    index = defaultdict(list)
    for kind, ident in deck:
        if not isinstance(ident,int) or not kind.startswith(("MAT_","SECTION_","PART")):
            continue
        if kind.startswith("MAT_ADD_"):
            continue
        group = family(kind)
        if kind.startswith("PART_") and "mid" in deck[kind,ident][0]:
            group = "PART"
        if group in ("PART","MID","SECID"):
            index[group,ident].append((kind,ident))
    return index


def trace(item, kind, ident, pid, decks, index, edits, expand):
    left, right = decks
    links, notes = item["links"], item["notes"]

    def link(key):
        card, number = key
        data, src = right[key]
        edit = edits.get(key)
        links.append(dict(kind=card,id=number,source=src,change=edit))
        return expand(card,data)

    def resolve(group, number):
        keys = index.get((group,number),[])
        if len(keys)!=1:
            notes.append(f"{group} {number} " + ("ambiguous" if keys else "not resolved"))
            return None
        return link(keys[0])

    if kind in ("MID","SECID"):
        resolve(kind,ident)
        return
    if kind=="NODE":
        if (kind,ident) in right:
            link((kind,ident))
        else:
            notes.append(f"NODE {ident} not resolved")
        return
    if kind!="PART":
        keys = [(k,ident) for k in MESH if kind in (k,"ELEMENT") and (k,ident) in right]
        if len(keys)!=1:
            notes.append(f"{kind} {ident} " + ("ambiguous" if keys else "not resolved"))
            return
        key = keys[0]
        element = expand(key[0],right[key][0])
        if pid is not None and pid != element["pid"]:
            notes.append(f"PID conflict: log {pid}, deck {element['pid']}. Verify run identity")
            return
        pid = element["pid"]
        link(key)
        for node in sorted({v for k,v in element.items() if re.fullmatch(r"n\d+",k) and v}):
            if ("NODE",node) in edits and ("NODE",node) in right:
                link(("NODE",node))
        if key[0]=="ELEMENT_SOLID":
            def initial(deck):
                check = assess(deck,key,expand,DEFAULTS)
                if not check:
                    return None
                if check["error"]:
                    notes.append(check["error"])
                    return None
                return check["values"]["min_jacobian"]
            old, new = initial(left), initial(right)
            item["initial_jacobian"] = [old,new]
            if new is not None and new<=0:
                notes.append("Nonpositive initial scaled Jacobian. Inspect node positions and ordering first")
    else:
        pid = ident
    item["pid"] = pid
    part = resolve("PART",pid)
    if part:
        item["title"] = part.get("title","")
        resolve("SECID",part.get("secid"))
        resolve("MID",part.get("mid"))


def reference(text,negative):
    refs = [(k.lower(),int(i)) for k,i in ENTITY.findall(text)]
    pids = {i for k,i in refs if k in ("part","pid")}
    elements = {(k,i) for k,i in refs if k in ("solid","shell","beam","element")}
    if len(pids)>1 or len(elements)>1:
        return None
    if elements:
        k,i = elements.pop()
        if negative and k not in ("solid","element"):
            return None
        if negative:
            k = "solid"
        kind = "ELEMENT" if k=="element" else "ELEMENT_"+k.upper()
        return kind,i,next(iter(pids),None)
    if negative:
        return None
    if pids:
        return "PART",pids.pop(),None
    if len(refs)==1:
        k,i = refs[0]
        return {"material":"MID","section":"SECID"}.get(k,k.upper()),i,None


def investigate(left,right,changes,expand,paths,*,hg_limit=None,limit=100):
    if type(limit) is not int or limit<0 or (hg_limit is not None and (not isfinite(hg_limit) or hg_limit<0)):
        raise ValueError("investigation limits must be finite and nonnegative")
    if len(paths)!=2:
        raise ValueError("supply two run directories")
    before,old,a,ta = evidence(paths[0])
    after,new,b,tb = evidence(paths[1])
    if not new and not tb:
        raise ValueError("candidate needs solver logs or MATSUM")
    warnings = []
    for label,audit,times in (("Baseline",old,ta),("Candidate",new,tb)):
        if not audit or audit["termination"]!="normal" or any("error_stop" in f for f in audit["files"]):
            warnings.append(label+" · Normal completion unconfirmed")
        if not times:
            warnings.append(label+" · No MATSUM")
    if not new:
        warnings.append("Candidate · No solver logs")
    if ta and tb and (ta[0],ta[-1])!=(tb[0],tb[-1]):
        warnings.append("MATSUM time ranges differ. Baseline values use candidate peak times only where covered")
    findings = []

    def add(category,priority,order,ref,source,observed,action,**extra):
        findings.append(dict(category=category,priority=priority,order=order,ref=ref,source=source,
                             observed=observed,action=action,links=[],notes=[],**extra))

    for key, event in after.items():
        text = event["example"]
        prior = before.get(key)
        status = ("also observed" if prior else "candidate only") if old else "no baseline log"
        row = LIMITER.fullmatch(text) if event["severity"]=="metric" else None
        if row:
            kind,eid,pid = row[1].upper(),int(row[2]),int(row[3])
            dt = event["value"]
            previous = prior["value"] if prior else None
            add("Timestep",2,dt,("ELEMENT_"+kind,eid,pid),event["source"],
                f"{kind} {eid} · PID {pid} · timestep {dt:.7g}"+
                (f" (baseline {previous:.7g})" if previous is not None else ""),
                "Review element dimensions, density, stiffness and mass scaling. Table entries are reported limiters, not proof of control throughout the run.",
                value=dt,baseline=previous,status=status)
            continue
        if event["category"]=="timestep" and event["severity"]=="notice" and "controlled by" in text.lower():
            add("Timestep",2,float("inf"),reference(text,False),event["source"],text,
                "Confirm the controlling element and cycle in the full log.",status=status)
            continue
        negative = bool(NEGATIVE.search(text))
        error = event["severity"] in ("fatal","error")
        if not (negative or error or event["severity"]=="warning"):
            continue
        category = "Negative volume" if negative else "Solver error" if error else "Warning"
        action = ("Review initial geometry and the last available states for distortion, contact loading and material response."
                  if negative else "Check the complete message and verify the referenced input definitions and IDs.")
        add(category,0 if negative or error else 4,0 if not prior else 1,
            reference(text,negative),event["source"],(event["code"]+" "+text).strip(),action,
            status=status,count=event["count"])
    if new:
        for file in new["files"]:
            if "error_stop" in file:
                add("Termination",0,2,None,f"{file['file']}:{file['error_stop']}","Error termination",
                    "Check preceding errors and confirm the last completed cycle.",status="observed")
    for pid, data in b.items():
        hg = data.get("hourglass energy",[])
        internal = data.get("internal energy",[])
        if len(hg)!=len(tb) or len(tb)<2:
            warnings.append(f"PID {pid} · Missing or incomplete candidate hourglass history")
            continue
        t,y = max(hg,key=lambda p:abs(p[1]))
        if not y:
            continue
        denominator = max(abs(v) for _,v in internal) if len(internal)==len(tb) else None
        ratio = abs(y)/denominator*100 if denominator else None
        if ratio is not None and not isfinite(ratio):
            raise ValueError("hourglass ratio overflow")
        prior = a.get(pid,{}).get("hourglass energy",[])
        previous = ordinate(prior,t) if prior and len(prior)==len(ta) and ta[0]<=t<=ta[-1] else None
        if previous is not None and not isfinite(previous):
            raise ValueError("baseline hourglass energy overflow")
        high = hg_limit is not None and ratio is not None and ratio>hg_limit
        add("Hourglass",1 if high else 3,-abs(y),("PART",pid,None),f"matsum · PID {pid}",
            f"PID {pid} · hourglass {y:.7g} at time {t:.7g}"+
            (f" · baseline {previous:.7g}" if previous is not None else " · baseline unavailable")+
            (f" · peak ratio {ratio:.5g}%" if ratio is not None else " · ratio unavailable"),
            "Inspect deformation modes, integration and hourglass settings. Verify the MATSUM identifier maps to a part.",
            status="above limit" if high else "contributor",value=y,time=t,ratio=ratio,baseline=previous)
    if not old and not ta:
        warnings.append("Baseline · No comparable run data")
    findings.sort(key=lambda f:(f["priority"],f["order"],f["source"],f["observed"]))
    selected = findings[:limit] if limit else findings
    edits = {(c["kind"].replace("SPOTWELD_","ELEMENT_"),c["id"]):c for c in changes}
    index = index_cards(right)
    for number,item in enumerate(selected,1):
        item["rank"] = number
        ref = item.pop("ref")
        item.pop("order")
        if ref:
            trace(item,*ref,(left,right),index,edits,expand)
        elif item["category"]!="Termination":
            item["notes"].append("No unambiguous supported ID in message")
    return dict(findings=selected,total=len(findings),omitted=len(findings)-len(selected),
                warnings=warnings,hg_limit=hg_limit,baseline=Path(paths[0]).name,candidate=Path(paths[1]).name,
                changed=before!=after or a!=b or ta!=tb or
                (old or {}).get("termination")!=(new or {}).get("termination"))


def print_investigation(report):
    print("Investigation leads",report["total"],"omitted",report["omitted"])
    for note in report["warnings"]:
        print(" ",note)
    for item in report["findings"]:
        print(item["rank"],item["category"],item["observed"],item["source"],item["status"])
        for link in item["links"]:
            print(" ",link["kind"],link["id"],link["source"],(link["change"] or {}).get("fields",""))
        for note in item["notes"]:
            print(" ",note)
        if "initial_jacobian" in item:
            print("  Initial minimum scaled Jacobian",item["initial_jacobian"])
        print(" ",item["action"])
