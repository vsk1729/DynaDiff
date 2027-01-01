"""Initial membrane-wave screening of linear shells in consistent deck units."""
from collections import Counter, defaultdict
from heapq import heappush, heapreplace
from itertools import chain
from math import dist, hypot, isclose, isfinite, sqrt

from dynadiff_impact import family
from dynadiff_mass import cross, sub
from dynadiff_quality import geometry, metrics

MATERIALS = {"MAT_001", "MAT_003", "MAT_024", "MAT_123"}
ADVANCED = ("dt2msf", "dt2mslc", "imscl", "rmscl", "emscl", "tslimt")


def number(x):
    return type(x) in (int, float) and isfinite(x)


def controls(deck):
    cards = [(d, src) for (kind, _), (d, src) in deck.items() if kind == "CONTROL_TIMESTEP"]
    warnings = []
    result = dict(cards=[dict(fields=d, source=src) for d, src in cards], warnings=warnings,
                  factor=None, isdo=None, dt2ms=None, mode="unresolved", target=None)
    if len(cards) > 1 or (cards and any(k.startswith("line[") or k == "present" for k in cards[0][0])):
        warnings.append("Repeated or unparsed CONTROL_TIMESTEP")
        return result
    data = cards[0][0] if cards else {}
    f, method, dt = data.get("tssfac", .9), data.get("isdo", 0), data.get("dt2ms", 0)
    if "tssfac" not in data:
        warnings.append("Assuming TSSFAC 0.9 for structural screening")
    if not number(f) or f <= 0:
        warnings.append("Unresolved or nonpositive TSSFAC")
    else:
        result["factor"] = f
    if method not in (0, 1):
        warnings.append("Only ISDO 0 and 1 are supported")
    else:
        result["isdo"] = method
    if data.get("lctm") or data.get("dtinit"):
        warnings.append("DTINIT and maximum timestep curves are outside the estimate")
    result["dt2ms"] = dt
    special = [k.upper() for k in ADVANCED if data.get(k)]
    if special or not number(dt) or data.get("ms1st", 0) not in (0, 1):
        warnings.append("No scaling comparison for advanced or symbolic controls " + ", ".join(special))
    elif dt > 0:
        result["mode"] = "positive DT2MS"
        warnings.append("Positive DT2MS is outside the minimum-step screen")
    elif dt == 0:
        result["mode"] = "off"
    elif result["factor"] and isfinite(abs(dt)*f) and abs(dt)*f > 0:
        result["mode"] = "initial only" if data.get("ms1st") else "throughout"
        result["target"] = abs(dt)*f
    return result


def catalog(deck):
    cards = defaultdict(list)
    for (kind, mid), (data, _) in deck.items():
        if kind.startswith("MAT_") and not kind.startswith("MAT_ADD_") and family(kind) == "MID":
            if isinstance(mid, str) and " (repeat " in mid:
                mid = int(mid.split()[0])
            cards[mid].append((kind, data))
    return cards


def material(deck, cards, pid):
    part = deck.get(("PART", pid))
    if not part:
        return "missing or unsupported part"
    mid, secid = part[0].get("mid"), part[0].get("secid")
    section = deck.get(("SECTION_SHELL", secid))
    if not section or section[0].get("icomp") or section[0].get("elform") not in (2, 16):
        return "missing or unsupported shell section"
    if len(cards[mid]) != 1 or cards[mid][0][0] not in MATERIALS:
        return "missing, ambiguous or unsupported material"
    kind, data = cards[mid][0]
    rho, e, nu = (data.get(k) for k in ("ro", "e", "pr"))
    if not all(map(number, (rho, e, nu))) or rho <= 0 or e <= 0 or not -1 < nu < .5 or data.get("efunc"):
        return "invalid or unresolved elastic constants"
    speed = sqrt((e/rho)/(1-nu*nu))
    if not isfinite(speed) or speed <= 0:
        return "wave speed out of range"
    return mid, kind, speed


def dimension(points, method):
    """Use vector area for quads and shortest altitude for triangles."""
    if len(points) == 3:
        a, b, c = points
        return hypot(*cross(sub(b, a), sub(c, a)))/max(dist(a,b), dist(b,c), dist(c,a))
    a, b, c, d = points
    area = hypot(*cross(sub(c,a), sub(d,b)))/2
    divisor = max(dist(a,c), dist(b,d))
    if method == 0:
        divisor = min(divisor, max(dist(points[i-1], p) for i,p in enumerate(points)))
    return area/divisor


class Screen:
    def __init__(self, deck, expand):
        self.deck, self.expand = deck, expand
        self.options = controls(deck)
        self.cards, self.cache = catalog(deck), {}
        self.issues, self.examples = Counter(), {}
        self.parts = {}
        self.minimum = None
        self.total = self.evaluated = self.below = 0

    def skip(self, reason, eid):
        self.issues[reason] += 1
        self.examples.setdefault(reason, eid)

    def evaluate(self, key):
        if key not in self.deck:
            return None
        self.total += 1
        eid, cfg = key[1], self.options
        if cfg["factor"] is None or cfg["isdo"] is None:
            return self.skip("unresolved timestep controls", eid)
        info, pts = geometry(self.deck, key, self.expand)
        pid = info["pid"]
        if not pts:
            return self.skip("missing node" if info["error"].startswith("missing") else info["error"], eid)
        if pid not in self.cache:
            self.cache[pid] = material(self.deck, self.cards, pid)
        props = self.cache[pid]
        if isinstance(props, str):
            return self.skip(props, eid)
        mid, kind, speed = props
        _, error = metrics(pts)
        if error:
            return self.skip(error, eid)
        length = dimension(pts, cfg["isdo"])
        raw = length/speed
        step = raw*cfg["factor"]
        if not all(isfinite(x) and x > 0 for x in (length, raw, step)):
            return self.skip("timestep out of range", eid)
        target = cfg["target"]
        below = False if cfg["mode"] == "off" else None
        ratio = None
        if target is not None:
            below = step < target and not isclose(step, target, rel_tol=1e-12)
            if below:
                r = target/step
                ratio = r*r if isfinite(r*r) else None
        self.evaluated += 1
        self.below += int(bool(below))
        row = dict(eid=eid, pid=pid, mid=mid, material=kind, source=info["source"],
                   length=length, speed=speed, raw=raw, step=step, below=below, density_ratio=ratio)
        if not self.minimum or (step,eid) < (self.minimum["step"],self.minimum["eid"]):
            self.minimum = row
        part = self.parts.setdefault(str(pid), dict(evaluated=0, below=0, minimum=step, eid=eid))
        part["evaluated"] += 1
        part["below"] += int(bool(below))
        if (step,eid) < (part["minimum"],part["eid"]):
            part.update(minimum=step, eid=eid)
        return row

    def summary(self):
        known = self.options["target"] is not None or self.options["mode"] == "off"
        if not known:
            for part in self.parts.values():
                part["below"] = None
        return dict(controls=self.options, total=self.total, evaluated=self.evaluated,
                    below=self.below if known and self.evaluated else None, minimum=self.minimum,
                    issues=dict(self.issues), issue_examples=self.examples, parts=self.parts)


def percent(a, b):
    if a and b:
        change = 100*(b["step"]/a["step"]-1)
        return change if isfinite(change) else None


def compare_timestep(left, right, expand, limit):
    if type(limit) is not int or limit < 0:
        raise ValueError("timestep limit must be a nonnegative integer")
    old, new = Screen(left, expand), Screen(right, expand)
    groups = {k: [] for k in ("candidate", "baseline", "reductions", "newly_below")}
    counts = dict.fromkeys(groups, 0)

    def keep(name, score, row):
        counts[name] += 1
        heap = groups[name]
        item = (-score, -row["eid"], row)
        if not limit or len(heap) < limit:
            heappush(heap, item)
        elif item[:2] > heap[0][:2]:
            heapreplace(heap, item)

    for key in chain(left, (k for k in right if k[0] == "ELEMENT_SHELL" and k not in left)):
        if key[0] != "ELEMENT_SHELL":
            continue
        a, b = old.evaluate(key), new.evaluate(key)
        delta = percent(a, b)
        status = ("added" if key not in left else "removed" if key not in right else
                  "unassessed" if not a or not b else "matched")
        row = dict(eid=key[1], baseline=a, candidate=b, change_pct=delta, status=status)
        if a:
            keep("baseline", a["step"], row)
        if b:
            keep("candidate", b["step"], row)
        if delta is not None and delta < -1e-10:
            keep("reductions", delta, row)
        if a and b and a["below"] is False and b["below"]:
            keep("newly_below", b["step"], row)
    baseline, candidate = old.summary(), new.summary()
    if baseline["below"] is None or candidate["below"] is None:
        counts["newly_below"] = None
    return dict(baseline=baseline, candidate=candidate, limit=limit, counts=counts,
                minimum_change_pct=percent(old.minimum, new.minimum),
                rankings={k: [r for _,_,r in sorted(v, reverse=True)] for k,v in groups.items()})


def print_timestep(report):
    print("Initial shell timestep estimates in deck units before mass scaling")
    for name in ("baseline", "candidate"):
        side = report[name]
        cfg, row = side["controls"], side["minimum"]
        note = f"EID {row['eid']} PID {row['pid']} step {row['step']:.7g}" if row else "no estimate"
        print(f"  {name} {side['evaluated']}/{side['total']} shells, {note}")
        print(f"    DT2MS {cfg['dt2ms']} TSSFAC {cfg['factor']} target {cfg['target']} "
              f"mode {cfg['mode']} below {side['below']}")
        for reason, count in side["issues"].items():
            print(f"    Excluded {count} · {reason}")
        for warning in cfg["warnings"]:
            print("   ", warning)
    delta = report["minimum_change_pct"]
    if delta is not None:
        print(f"  Minimum change {delta:+.4g}%")
    count = report["counts"]["newly_below"]
    print("  Newly below target on matched shells", count if count is not None else "unavailable")
