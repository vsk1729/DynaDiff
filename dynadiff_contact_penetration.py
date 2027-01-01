"""Compare geometric conflicts per supported automatic contact interface."""
from collections import Counter, defaultdict
from dataclasses import replace
from heapq import nsmallest
from itertools import chain
from math import dist, isfinite

from dynadiff_connectivity import tree
from dynadiff_contacts import resolver
from dynadiff_impact import SURFACES
from dynadiff_penetration import candidates, classify, eligible, inventory, measure

SINGLE = "CONTACT_AUTOMATIC_SINGLE_SURFACE"
DOUBLE = "CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"
EXCLUDE = "CONTACT_EXCLUDE_INTERACTION"
ORDER = ("new", "worsened", "entered scope", "added", "unassessed",
         "persistent", "improved", "resolved", "left scope", "removed")


def surface(resolve, sid, typ, *, single=False, exclusion=False):
    if single and (typ == 5 or (not sid and typ == 0)):
        return lambda f: True
    if typ not in ((0,1,2) if exclusion else (0,1,2,3)) and not (single and typ == 6):
        raise ValueError(f"unsupported surface type {typ}")
    group = SURFACES[2 if typ == 6 else typ]
    meta, members = resolve(group,sid)
    if meta["warning"] or meta["missing"]:
        reason = meta["warning"] or "undefined members"
        raise ValueError(f"{group} {sid} · {reason}")
    if typ == 6:
        return lambda f: f.pid not in members
    if typ in (2,3):
        return lambda f: f.pid in members
    if typ == 1:
        return lambda f: f.eid in members
    segments = {tuple(sorted(row)) for row in members}
    return lambda f: tuple(sorted(f.nodes)) in segments


def exclusions(contacts, resolve):
    rules = defaultdict(list)
    for (kind,_),(data,src) in contacts.items():
        if kind != EXCLUDE:
            continue
        cid = data.get("cid",0)
        fields = defaultdict(dict)
        for key,value in data.items():
            prefix,_,name = key.rpartition(".")
            if name in ("sida","sidb","typea","typeb"):
                fields[prefix.split(".")[0]][name] = value
        try:
            if not fields:
                raise ValueError("missing exclusion sets")
            for row in fields.values():
                sides = []
                for letter in "ab":
                    sid = row.get("sid"+letter)
                    sides.append(surface(resolve,sid,row.get("type"+letter,0),exclusion=True) if sid else None)
                if not any(sides):
                    raise ValueError("empty exclusion")
                rules[cid].append((data.get("ceid"),*sides))
        except ValueError as exc:
            rules[cid].append(f"{src} · {exc}")
    return rules


def effective(face, part, card, side, cap):
    """Use explicit part overrides before interface values. Zero means unspecified."""
    override = part.get("optt") or card.get("s"+side+"st")
    factor = part.get("sft") or card.get("sfs"+side+"t") or 1
    value = override or (face.t*factor if face.t is not None else None)
    if value is not None and cap and not override:
        pts = [face.triangles[0][0],face.triangles[0][1],*(t[2] for t in face.triangles)]
        value = min(value,.4*min(dist(p,pts[i-1]) for i,p in enumerate(pts)))
    if value is not None and not isfinite(value):
        raise ValueError("contact thickness overflow")
    return value


def validate(data, names):
    for name in names:
        v = data.get(name,0)
        if not isinstance(v,(int,float)) or not isfinite(v) or v < 0:
            raise ValueError(f"unsupported {name.upper()} value")


class Interface:
    def __init__(self, key, data, deck, resolve, rules, ssthk):
        kind,cid = key
        self.single = kind == SINGLE
        self.card = data
        self.deck = deck
        if kind not in (SINGLE,DOUBLE):
            raise ValueError("unsupported contact family")
        if "surfa" not in data or any(data.get(k) for k in ("saboxid","sbboxid","region","bt","dt")):
            raise ValueError("unparsed, spatially restricted or timed contact")
        if data.get("soft",0) not in (0,1,2):
            raise ValueError("unsupported SOFT setting")
        if self.single and data.get("surfb"):
            raise ValueError("unexpected side B on single surface")
        validate(data,("sast","sbst","sfsat","sfsbt"))
        self.a = surface(resolve,data["surfa"],data.get("surfatyp",0),single=self.single)
        self.b = self.a if self.single else surface(resolve,data.get("surfb"),data.get("surfbtyp",0))
        self.rules = []
        if data.get("soft") == 2:
            for rule in rules.get(0,[]) + (rules.get(cid,[]) if cid else []):
                if isinstance(rule,str):
                    raise ValueError(rule)
                self.rules.append(rule)
        if self.single and ssthk not in (0,1):
            raise ValueError("unsupported SSTHK")
        self.cap = self.single and not ssthk

    def sides(self, face):
        return [k for k,test in (("a",self.a),("b",self.b)) if test(face) and (k=="a" or not self.single)]

    def thickness(self,face,side):
        part = self.deck.get(("PART_CONTACT",face.pid),({},))[0]
        validate(part,("optt","sft"))
        return effective(face,part,self.card,side,self.cap)

    def exclusion(self,a,b):
        for ceid,x,y in self.rules:
            if (not x or x(a)) and (not y or y(b)):
                return f"excluded by CEID {ceid}"
            if self.single and (not x or x(b)) and (not y or y(a)):
                return f"excluded by CEID {ceid}"
        return None

    def evaluate(self,a,b,clearance):
        reason = "outside membership"
        choices = []
        for x,y in ((a,b),(b,a)):
            if not (self.a(x) and self.b(y)):
                continue
            excluded = self.exclusion(x,y)
            if excluded:
                reason = excluded
                continue
            ta,tb = self.thickness(x,"a"),self.thickness(y,"a" if self.single else "b")
            choices.append((ta,tb,"AA" if self.single else "AB") if x is a else (tb,ta,"BA"))
            if self.single:
                break
        if not choices:
            return dict(kind=reason,pids=[a.pid,b.pid],out=True)
        ta,tb,order = max(choices,key=lambda c:(c[0] is not None and c[1] is not None,(c[0] or 0)+(c[1] or 0)))
        item = measure(replace(a,t=ta),replace(b,t=tb),clearance)
        item.update(order=order,physical=[a.t,b.t])
        return item

    def scan(self,faces,clearance,self_contact):
        boxes, unknown = [], 0
        for eid,f in faces.items():
            sides = self.sides(f)
            if not sides:
                continue
            # Grow the search boxes before pair discovery, including enlarged contact thickness.
            values = [self.thickness(f,s) for s in sides]
            unknown += int(None in values and clearance is None)
            width = max(t or 0 for t in values)
            extra = max(0.,width-(f.t or 0))/2 if clearance is None else 0.
            boxes.append((tuple((lo-extra,hi+extra) for lo,hi in f.bounds),eid))
        hits, tested, excluded = {},0,0
        if boxes:
            index = tree(boxes)
            for i,j in candidates(index,index):
                a,b = faces[i],faces[j]
                if not eligible(a,b,self_contact):
                    continue
                item = self.evaluate(a,b,clearance)
                if item.get("out"):
                    excluded += int(item["kind"].startswith("excluded"))
                    continue
                tested += 1
                if item["kind"] in ("penetration","intersection/touch"):
                    hits[i,j] = item
        return hits,dict(members=len(boxes),tested=tested,excluded=excluded,conflicts=len(hits),
                         unknown_thickness=unknown)


def snapshot(deck,expand,clearance,self_contact):
    faces,invalid = inventory(deck,expand,clearance)
    contacts,resolve = resolver(deck)
    rules = exclusions(contacts,resolve)
    control = [d for (kind,_),(d,_) in deck.items() if kind == "CONTROL_CONTACT"]
    ssthk = control[0].get("ssthk",0) if control else 0
    if len(control)>1:
        ssthk = None
    interfaces, hits, audit, warnings = {},{},[],[]
    ids = Counter(cid for kind,cid in contacts if kind != EXCLUDE and isinstance(cid,int))
    for kind,cid in contacts:
        if kind != EXCLUDE and isinstance(cid,str) and " (repeat " in cid and cid.split()[0].isdigit():
            ids[int(cid.split()[0])] += 1
    for key,(data,src) in contacts.items():
        kind,cid = key
        if kind == EXCLUDE:
            continue
        row = dict(kind=kind,cid=cid,source=src,settings={k:data[k] for k in
                   ("surfa","surfb","surfatyp","surfbtyp","soft","sast","sbst","sfsat","sfsbt") if k in data})
        audit.append(row)
        try:
            if ids[cid] > 1 or " (repeat " in str(cid):
                raise ValueError("duplicate contact ID")
            interface = Interface(key,data,deck,resolve,rules,ssthk)
            pairs,stats = interface.scan(faces,clearance,self_contact)
        except ValueError as exc:
            row["warning"] = str(exc)
            interfaces[key] = None
            continue
        interfaces[key] = interface
        row.update(stats)
        hits.update({(key,ids):item for ids,item in pairs.items()})
    if any(k=="DEFINE_CONTACT_EXCLUSION" for k,_ in deck):
        warnings.append("DEFINE_CONTACT_EXCLUSION is not evaluated")
    if any(c.get("th") or c.get("th_sf") for c in control):
        warnings.append("Global TH and TH_SF are not evaluated")
    for cid in rules:
        if cid and cid not in ids:
            warnings.append(f"Exclusion references unmatched CID {cid}")
    if any(kind==EXCLUDE for kind,_ in contacts):
        warnings.append("Interaction exclusions are applied only to SOFT=2 interfaces")
    if any(not isinstance(row["cid"],int) for row in audit):
        warnings.append("Unnumbered or repeated contacts match by occurrence. Review reordered cards")
    if not audit:
        warnings.append("No contact interfaces found")
    summary = dict(interfaces=audit,invalid=len(invalid),conflicts=len(hits),warnings=warnings,ssthk=ssthk)

    def counterpart(key,ids):
        if key not in interfaces:
            return dict(kind="interface absent",out=True)
        if interfaces[key] is None:
            return dict(kind="unresolved interface")
        if any(i in invalid for i in ids):
            return dict(kind="invalid shell")
        if any(i not in faces for i in ids):
            return dict(kind="absent")
        a,b = (faces[i] for i in ids)
        if not eligible(a,b,self_contact):
            return dict(kind="excluded pair")
        return interfaces[key].evaluate(a,b,clearance)
    return hits,summary,counterpart


def compare_contact_penetration(left,right,expand,clearance,self_contact,limit):
    if clearance is not None and (type(clearance) not in (int,float) or clearance<0 or not isfinite(clearance)):
        raise ValueError("clearance must be finite and nonnegative")
    if type(limit) is not int or limit<0:
        raise ValueError("penetration limit must be a nonnegative integer")
    before,old,get_old = snapshot(left,expand,clearance,self_contact)
    after,new,get_new = snapshot(right,expand,clearance,self_contact)
    counts = Counter()

    def rows():
        for key,ids in chain(before,(k for k in after if k not in before)):
            a = before.get((key,ids)) or get_old(key,ids)
            b = after.get((key,ids)) or get_new(key,ids)
            if "unresolved interface" in (a["kind"],b["kind"]):
                status = "unassessed"
            else:
                status = "entered scope" if a.get("out") else "left scope" if b.get("out") else classify(a,b)
            counts[status] += 1
            yield dict(kind=key[0],cid=key[1],eids=ids,status=status,baseline=a,candidate=b)

    def rank(r):
        return ORDER.index(r["status"]),-(r["candidate"].get("deficit") or 0),r["kind"],str(r["cid"]),r["eids"]

    records = nsmallest(limit,rows(),key=rank) if limit else sorted(rows(),key=rank)
    return dict(baseline=old,candidate=new,counts=dict(counts),records=records,clearance=clearance,
                self_contact=self_contact,omitted=sum(counts.values())-len(records))


def print_contact_penetration(report):
    print("Contact-aware shell conflicts",report["counts"])
    for side in ("baseline","candidate"):
        s = report[side]
        print(f"  {side}: {s['conflicts']} conflicts, {s['invalid']} invalid shells",*s["warnings"])
        for c in s["interfaces"]:
            print(f"    {c['kind']} {c['cid']}",c.get("warning") or
                  f"{c['tested']} tested, {c['excluded']} excluded, {c['conflicts']} conflicts, {c['unknown_thickness']} shells with unknown thickness")
    for r in report["records"][:20]:
        print(f"  CID {r['cid']} {r['status']} EIDs {r['eids']}",
              *(f"{s['kind']} gap={s.get('gap')} min={s.get('required')}" for s in (r["baseline"],r["candidate"])))
