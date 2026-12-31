"""Initial geometric mass properties of supported input records, without solver defaults."""
from collections import Counter, defaultdict
from itertools import product
from math import hypot, isfinite, pi, sqrt

# Input mass to kg, input length to mm. Integrate geometry in deck coordinates.
UNITS = {"tonne-mm": (1000, 1), "kg-mm": (1, 1), "g-mm": (0.001, 1),
         "kg-m": (1, 1000), "g-cm": (0.001, 10), "kg-cm": (1, 10),
         "lbm-in": (0.45359237, 25.4)}
AXES = ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))
GAUSS = ((-sqrt(0.6), 5/9), (0., 8/9), (sqrt(0.6), 5/9))
CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
BRICK = tuple((x, y, z) for z in (-1, 1) for x, y in CORNERS)
KINDS = {"ELEMENT_SHELL": 4, "ELEMENT_BEAM": 2, "ELEMENT_SOLID": 8}


class Excluded(Exception):
    """Unsupported or unresolved contribution. Never silently supply a density."""


def number(x):
    if type(x) not in (int, float) or not isfinite(x):
        raise Excluded("unresolved numeric input")
    return x


def positive(x, label):
    if x is None or number(x) <= 0:
        raise Excluded("missing or nonpositive " + label)
    return x


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


class Moments:
    """Combine central second moments by the parallel-axis theorem."""
    def __init__(self):
        self.mass = 0.
        self.cg = [0.]*3
        self.second = [0.]*6

    def add(self, mass, point, second=None):
        if not mass:
            return
        total = self.mass + mass
        delta = sub(point, self.cg)
        shift = self.mass * (mass/total)
        for k, (i, j) in enumerate(AXES):
            self.second[k] += shift * delta[i] * delta[j] + (second[k] if second else 0.)
        for i in range(3):
            self.cg[i] += delta[i] * (mass/total)
        self.mass = total

    def merge(self, other):
        self.add(other.mass, other.cg, other.second)

    def values(self, units):
        m, length = UNITS[units]
        if not self.mass:
            return dict(mass_kg=None, cg_mm=None, inertia_kg_m2=None)
        xx, yy, zz, xy, xz, yz = self.second
        tensor = ((yy+zz, -xy, -xz), (-xy, xx+zz, -yz), (-xz, -yz, xx+yy))
        return dict(mass_kg=m*self.mass, cg_mm=[x*length for x in self.cg],
                    inertia_kg_m2=[[x*m*(length/1000)**2 for x in row] for row in tensor])


def simplex(acc, pts, mass):
    # Exact integral for a uniform segment, triangle or tetrahedron.
    n = len(pts)
    cg = [sum(col)/n for col in zip(*pts)]
    offsets = [sub(p, cg) for p in pts]
    acc.add(mass, cg, [mass*sum(d[i]*d[j] for d in offsets)/(n*(n+1)) for i, j in AXES])


def shape(corners):
    """Gauss weights, shape functions and derivatives for Q4 and HEX8."""
    dim = len(corners[0])
    for sample in product(GAUSS, repeat=dim):
        weight = 1.
        for _, w in sample:
            weight *= w
        rows = []
        for axis in range(-1, dim):
            row = []
            for corner in corners:
                coeff = 1.
                for k, sign in enumerate(corner):
                    coeff *= (sign if k == axis else 1 + sign*sample[k][0])/2
                row.append(coeff)
            rows.append(row)
        yield weight, *rows


QUAD = tuple(shape(CORNERS))
HEX = tuple(shape(BRICK))


def solid(pts, rho):
    acc = Moments()
    if len(pts) == 4:
        u, v, w = (sub(p, pts[0]) for p in pts[1:])
        volume = dot(cross(u, v), w)/6
        if volume <= 0:
            raise Excluded("inverted or degenerate tetrahedron")
        simplex(acc, pts, rho*volume)
    else:
        xyz = tuple(zip(*(sub(p, pts[0]) for p in pts)))
        for weight, values, *grad in HEX:
            a, b, c = ([dot(g, col) for col in xyz] for g in grad)
            det = dot(cross(a, b), c)
            if det <= 0:
                raise Excluded("nonpositive brick Jacobian")
            acc.add(weight*det*rho, [p+dot(values, col) for p, col in zip(pts[0], xyz)])
    return acc, 0.


def shell(pts, data, section, rho):
    if section.get("icomp") or section.get("elform") in (12, 13, 14, 15):
        raise Excluded("composite or 2D shell")
    if any(data.get(f"n{i}") for i in range(5, 9)):
        raise Excluded("higher-order shell")
    ts = []
    for i in range(1, len(pts)+1):
        name = f"t{i}"
        t = data.get(name, section.get(name, section.get("t1")))
        ts.append(positive(t, "thickness"))
    offset = -0.5*number(section.get("nloc", 0))*sum(ts)/len(ts)
    marea = number(section.get("marea", 0))
    if marea < 0:
        raise Excluded("negative MAREA")
    # Closed form for the common uniform parallelogram. A uniformly
    # distributed coordinate on a unit interval has variance 1/12.
    if len(pts) == 4 and len(set(ts)) == 1:
        u, v = sub(pts[1], pts[0]), sub(pts[3], pts[0])
        if sub(pts[2], pts[3]) == u:
            n = cross(u, v)
            area = positive(hypot(*n), "shell area")
            normal = [x/area for x in n]
            cg = [pts[0][i]+(u[i]+v[i])/2+offset*normal[i] for i in range(3)]
            mass, extra = area*ts[0]*rho, area*marea
            acc = Moments()
            acc.add(mass+extra, cg, [
                ((mass+extra)*(u[i]*u[j]+v[i]*v[j])+mass*ts[0]**2*normal[i]*normal[j])/12
                for i, j in AXES])
            return acc, extra
    # A triangular shell is a collapsed quadrilateral with the last corner repeated.
    if len(pts) == 3:
        pts = pts + [pts[-1]]
        ts.append(ts[-1])
    xyz = tuple(zip(*(sub(p, pts[0]) for p in pts)))
    acc, added, normal = Moments(), 0., None
    for weight, values, du, dv in QUAD:
        n = cross([dot(du, col) for col in xyz], [dot(dv, col) for col in xyz])
        jac = hypot(*n)
        if jac <= 0 or (normal is not None and dot(normal, n) <= 0):
            raise Excluded("folded or degenerate shell")
        if normal is None:
            normal = n
        t = dot(ts, values)
        area = weight*jac
        mass = area*t*rho
        extra = area*marea
        added += extra
        center = [p+dot(values, col)+offset*v/jac for p, col, v in zip(pts[0], xyz, n)]
        # MAREA is a sheet at the midsurface. Structural mass spans the thickness.
        factor = mass*t*t/(12*jac*jac)
        acc.add(mass+extra, center, [factor*n[i]*n[j] for i, j in AXES])
    return acc, added


def beam(pts, section, rho):
    """Line-mass approximation. Cross-section rotary inertia is not included."""
    form = section.get("elform")
    if form not in (1, 2, 3, 9) or section.get("card1.4", 0) < 0:
        raise Excluded("unsupported beam formulation or integration rule")
    dims = [section.get(f"card2.{j}") for j in range(1, 5)]
    if form in (1, 9):
        if form == 1 and (section.get("card2.5") or section.get("card2.6")):
            raise Excluded("offset beam")
        outer, end, inner, last = dims
        if outer != end or inner != last:
            raise Excluded("tapered or incomplete beam")
        positive(outer, "beam size")
        cst = section.get("card1.5", 0)
        if cst == 0:
            area = outer*positive(inner, "beam width")
        elif cst == 1 and inner is not None and 0 <= inner < outer:
            area = pi*(outer**2-inner**2)/4
        else:
            raise Excluded("unsupported beam section")
    else:
        area = positive(dims[0], "beam area")
    nsm = section.get("card1.7", 0)
    if nsm < 0 or (form == 9 and nsm):
        raise Excluded("unsupported beam NSM")
    length = positive(hypot(*sub(*pts)), "beam length")
    acc = Moments()
    simplex(acc, pts, (area*rho+nsm)*length)
    return acc, nsm*length


def measure(deck, units, expand, skipped):
    factor = UNITS[units][0]
    densities = {}
    ambiguous = set()
    for (kind, mid), (data, _) in deck.items():
        if kind.startswith("MAT_") and not kind.startswith("MAT_ADD_") and "ro" in data:
            if isinstance(mid, str) and " (repeat " in mid:
                base = mid.split(" (repeat ")[0]
                if base.isdigit():
                    ambiguous.add(int(base))
                continue
            if mid in densities:
                ambiguous.add(mid)
            densities[mid] = data["ro"]

    def point(nid):
        if type(nid) is not int or ("NODE", nid) not in deck:
            raise Excluded("missing or unresolved node")
        node = expand("NODE", deck["NODE", nid][0])
        return tuple(number(node[k]) for k in "xyz")

    def contribution(kind, data, pid):
        if kind == "ELEMENT_MASS":
            acc = Moments()
            mass = positive(data.get("mass"), "point mass")
            acc.add(mass, point(data.get("nid")))
            return acc, None, mass
        part = deck.get(("PART", pid))
        if not part:
            raise Excluded("missing or unsupported part")
        sec = deck.get((kind.replace("ELEMENT_", "SECTION_"), part[0].get("secid")))
        if not sec:
            raise Excluded("missing or unsupported section")
        mid = part[0].get("mid")
        if mid in ambiguous:
            raise Excluded("ambiguous material ID")
        rho = positive(densities.get(mid), "density")
        ids = [data.get(f"n{i+1}") for i in range(KINDS[kind])]
        if kind == "ELEMENT_SHELL" and ids[3] in (None, 0, ids[2]):
            ids.pop()
        if kind == "ELEMENT_SOLID" and len(set(ids[3:])) == 1:
            ids = ids[:4]
        if len(set(ids)) != len(ids):
            raise Excluded("unsupported repeated-node topology")
        pts = [point(nid) for nid in ids]
        if kind == "ELEMENT_SHELL":
            acc, extra = shell(pts, data, sec[0], rho)
        elif kind == "ELEMENT_SOLID":
            acc, extra = solid(pts, rho)
        else:
            acc, extra = beam(pts, sec[0], rho)
        return acc, mid, extra

    by_part, by_mid = defaultdict(Moments), Counter()
    extras, included, omitted = Counter(), Counter(), Counter()
    issues = {}
    for (kind, eid), (raw, src) in deck.items():
        if not kind.startswith("ELEMENT_") and kind not in ("PART_INERTIA", "PART_INERTIA_TITLE"):
            continue
        data = expand(kind, raw)
        pid = data.get("pid") or (eid if kind in ("PART_INERTIA", "ELEMENT_MASS_PART") else None)
        try:
            if kind not in KINDS and kind != "ELEMENT_MASS":
                raise Excluded("unsupported record")
            if not isinstance(eid, int):
                raise Excluded("unresolved or repeated element ID")
            if pid is not None and type(pid) is not int:
                raise Excluded("unresolved part ID")
            acc, mid, extra = contribution(kind, data, pid)
            if not all(isfinite(x) for x in (acc.mass, *acc.cg, *acc.second)):
                raise Excluded("nonfinite moments")
        except (Excluded, OverflowError) as exc:
            reason = f"{kind} / {exc}"
            issue = issues.setdefault(reason, {"count": 0, "first_id": eid, "source": src})
            issue["count"] += 1
            omitted[pid] += 1
            continue
        by_part[pid].merge(acc)
        if mid is not None:
            by_mid[mid] += (acc.mass-extra)*factor
        extras[pid] += extra*factor
        included[kind] += 1

    total = Moments()
    parts = {}
    for pid in sorted(by_part.keys() | omitted.keys(), key=str):
        part = deck.get(("PART", pid), ({},))[0]
        acc = by_part[pid]
        total.merge(acc)
        parts[str(pid) if pid is not None else "unassigned"] = dict(
            title=part.get("title", ""), mid=part.get("mid"), added_kg=extras[pid],
            excluded=omitted[pid], **acc.values(units))
    return dict(**total.values(units), added_kg=sum(extras.values()), parts=parts,
                materials_kg={str(k): v for k, v in by_mid.items()}, included=dict(included),
                issues=issues, fallback_blocks=sum(skipped.values()),
                partial=bool(issues or skipped or not included))


def difference(a, b):
    if a is None or b is None:
        return None
    if isinstance(a, list):
        return [difference(x, y) for x, y in zip(a, b)]
    return b-a


def compare_mass(left, right, units, expand, skipped):
    """Report signed candidate-minus-baseline differences of covered contributions."""
    if not isinstance(units, str) or units not in UNITS:
        raise ValueError("unknown mass and length units")
    a = measure(left, units, expand, skipped["baseline"])
    b = measure(right, units, expand, skipped["candidate"])

    def delta(x, y):
        result = {k: difference(x[k], y[k]) for k in ("mass_kg", "cg_mm", "inertia_kg_m2", "added_kg")}
        result["mass_percent"] = (100*result["mass_kg"]/x["mass_kg"]
                                  if x["mass_kg"] and result["mass_kg"] is not None else None)
        return result

    change = delta(a, b)
    change["parts"] = {}
    absent = dict(mass_kg=0., cg_mm=None, inertia_kg_m2=None, added_kg=0.)
    for pid in sorted(a["parts"].keys() | b["parts"].keys()):
        change["parts"][pid] = delta(a["parts"].get(pid, absent), b["parts"].get(pid, absent))
    change["materials_kg"] = {k: b["materials_kg"].get(k, 0)-a["materials_kg"].get(k, 0)
                              for k in sorted(a["materials_kg"].keys() | b["materials_kg"].keys())}
    return dict(input_units=units, baseline=a, candidate=b, delta=change, partial=a["partial"] or b["partial"])


def print_mass(report):
    def fmt(x):
        return "N/A" if x is None else f"{x:.8g}"

    print("Mass properties - initial geometry estimate, input " + report["input_units"])
    if report["partial"]:
        print("PARTIAL - covered records only. Review exclusions before comparing.")
    for side in ("baseline", "candidate", "delta"):
        row = report[side]
        print(f"  {side}: {fmt(row['mass_kg'])} kg, added {fmt(row['added_kg'])} kg")
        if row["cg_mm"] is not None:
            print("    CG [mm] " + " ".join(map(fmt, row["cg_mm"])))
            print("    Inertia at CG [kg m^2], global axes")
            for line in row["inertia_kg_m2"]:
                print("    " + " ".join(map(fmt, line)))
        for reason, item in row.get("issues", {}).items():
            print(f"    {item['count']} x {reason} (first at {item['source']})")
    if report["delta"]["mass_percent"] is not None:
        print(f"  Mass change: {fmt(report['delta']['mass_percent'])}%")
    for mid, dm in report["delta"]["materials_kg"].items():
        if dm:
            print(f"  MID {mid}: {fmt(dm)} kg structural change")
    for pid, row in report["delta"]["parts"].items():
        if row["mass_kg"] != 0:
            print(f"  PID {pid}: {fmt(row['mass_kg'])} kg change")
