"""Optional crash pulse processing. Time coordinates stay in the input units."""
from math import ceil, hypot, isfinite, pi, sqrt, tan

SECONDS = {"s": 1., "ms": .001, "us": .000001}
ACCEL = {"g": 9.80665, "m/s2": 1., "mm/ms2": 1000., "mm/s2": .001}
CLASSES = (60, 180, 600, 1000)


def filtered(values, rate, cfc):
    """Two passes of a bilinear Butterworth section with odd endpoint extension."""
    if cfc not in CLASSES or not isfinite(rate) or rate < 10*cfc:
        raise ValueError("use a supported CFC and a sampling rate of at least 10 times CFC")
    pad = ceil(rate * .010 - 1e-10)
    if len(values) <= pad:
        raise ValueError("CFC filtering needs at least 10 ms of data")
    k = tan(pi * 2.0775 * cfc / rate)
    denom = 1 + sqrt(2)*k + k*k
    gain = k*k / denom
    a = 2*(1-k*k) / denom
    b = -(1-sqrt(2)*k+k*k) / denom

    def sweep(xs):
        x1 = x2 = y1 = y2 = xs[0]
        output = []
        for x in xs:
            y = gain*(x+2*x1+x2) + a*y1 + b*y2
            if not isfinite(y):
                raise ValueError("filter overflow")
            output.append(y)
            x2, x1, y2, y1 = x1, x, y1, y
        return output

    left = [2*values[0]-v for v in values[1:pad+1][::-1]]
    right = [2*values[-1]-v for v in values[-pad-1:-1][::-1]]
    return sweep(sweep(left+values+right)[::-1])[::-1][pad:-pad]


def filter_node(points, unit, cfc):
    if len(points) < 2:
        raise ValueError("CFC filtering needs a sampled history")
    dt = (points[-1][0]-points[0][0])/(len(points)-1)
    if dt <= 0 or not isfinite(dt) or any(
            abs(q[0]-p[0]-dt) > .001*dt for p, q in zip(points, points[1:])):
        raise ValueError("CFC filtering requires uniform NODOUT sampling within 0.1%")
    rate = 1 / dt / SECONDS[unit]
    axes = [filtered([p[i] for p in points], rate, cfc) for i in (1, 2, 3)]
    return [(p[0], *xyz, hypot(*xyz)) for p, xyz in zip(points, zip(*axes))]


def bounds(points, threshold):
    """First rising and last falling crossings of sampled resultant magnitude."""
    start = end = None
    for p, q in zip(points, points[1:]):
        if (p[4] >= threshold) == (q[4] >= threshold):
            continue
        t = p[0] + (q[0]-p[0])*((threshold-p[4])/(q[4]-p[4]))
        if p[4] < threshold and start is None:
            start = t
        elif q[4] < threshold:
            end = t
    if points[0][4] >= threshold:
        start = None
    if points[-1][4] >= threshold or start is None:
        end = None
    return start, end


def prepare(runs, cfc, unit, threshold, node, accel_unit):
    if accel_unit is not None and (accel_unit not in ACCEL or not unit):
        raise ValueError("--accel-unit requires a supported unit and --time-unit")
    if unit is not None and unit not in SECONDS:
        raise ValueError("invalid time unit")
    if cfc is not None and (cfc not in CLASSES or not unit):
        raise ValueError("CFC filtering requires a supported class and --time-unit")
    if threshold is not None and (not isfinite(threshold) or threshold <= 0):
        raise ValueError("--pulse-threshold must be positive and finite")
    if node is not None and threshold is None:
        raise ValueError("--align-node requires --pulse-threshold")
    offsets, originals = [], []
    for data, grids in runs:
        if "nodout" not in grids:
            raise ValueError("pulse processing requires NODOUT in both runs")
        originals.append({})
        if cfc:
            for key, points in data.items():
                if key[0] == "nodout" and len(points) == len(grids["nodout"]):
                    originals[-1][key] = points
                    data[key] = filter_node(points, unit, cfc)
        offset = 0.
        if node is not None:
            ref = data.get(("nodout", node, ""), [])
            if len(ref) != len(grids["nodout"]):
                raise ValueError("alignment node missing or incomplete")
            offset, _ = bounds(ref, threshold)
            if offset is None:
                raise ValueError("reference needs a below-threshold start and a rising crossing")
        offsets.append(offset)
    settings = dict(cfc=cfc, time_unit=unit or "run time", threshold=threshold,
                    align_node=node, origins=offsets, accel_unit=accel_unit,
                    velocity_unit="m/s" if accel_unit else "acceleration x "+(unit or "run time"))
    return settings, originals
