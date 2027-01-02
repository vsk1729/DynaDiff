"""Signal comparisons on shared time intervals, without automatic lag correction."""
from math import fsum, isfinite, sqrt

from dynadiff_materials import ordinate


def options(enabled, corridor, max_lag):
    if not enabled:
        if corridor is not None or max_lag is not None:
            raise ValueError("--corridor and --max-lag require --similarity")
        return None
    if corridor is None:
        corridor = 10.
    if not isfinite(corridor) or corridor < 0 or corridor > 100:
        raise ValueError("--corridor must be a percentage from 0 to 100")
    if max_lag is not None and (not isfinite(max_lag) or max_lag < 0):
        raise ValueError("--max-lag must be finite and nonnegative")
    return dict(corridor_percent=corridor, max_lag=max_lag)


def pearson(a, b):
    """Mean-centered correlation for an individual overlap at a given lag."""
    if max(a) == min(a) or max(b) == min(b):
        return None
    ma, mb = fsum(a)/len(a), fsum(b)/len(b)
    x, y = [v-ma for v in a], [v-mb for v in b]
    norm = sqrt(fsum(v*v for v in x))*sqrt(fsum(v*v for v in y))
    if not norm:
        return None
    return max(-1., min(1., fsum(u*v for u, v in zip(x, y))/norm))


def correlation(series, start, end, max_lag):
    # Bound CPU per channel and avoid inflating resolution for sparse signals.
    count = min(1001, *(sum(start <= t <= end for t, _ in p) for p in series))
    result = dict(grid_points=count, step=None, lag_limit=None, correlation=None,
                  best_correlation=None, lag=None)
    if count < 3:
        return result
    step = (end-start)/(count-1)
    grid = [start+i*step for i in range(count-1)] + [end]
    a, b = [[ordinate(p, t) for t in grid] for p in series]
    a, b = [[v/(scale or 1.) for v in p] for p, scale in
            ((a, max(map(abs, a))), (b, max(map(abs, b))))]
    limit = (end-start)*.1 if max_lag is None else max_lag
    steps = min((count-1)//4, count-3)
    while steps and steps*step > limit*(1+1e-12):
        steps -= 1
    best = pearson(a, b)
    result.update(step=step, lag_limit=steps*step, correlation=best)
    if best is None:
        return result
    lag = 0
    for k in range(1, steps+1):
        if best >= 1-1e-12:
            break
        for shift, x, y in ((-k, a[k:], b[:-k]), (k, a[:-k], b[k:])):
            score = pearson(x, y)
            if score is not None and score > best+1e-12:
                best, lag = score, shift*step
    result.update(best_correlation=best, lag=lag)
    return result


def fraction_inside(x, y, width):
    """Fraction of a linear segment lying in the closed band [-width, width]."""
    lo, hi = sorted((x, y))
    if lo == hi:
        return float(abs(lo) <= width)
    return max(0., min(hi, width)-max(lo, -width))/(hi-lo)


def score_channel(series, pair, metrics, config):
    start, end = pair["overlap"]
    if start == end or not pair.get("difference"):
        return None
    delta = pair["difference"]
    base, candidate, _ = metrics["peak"]
    peak = abs(base)
    width = peak*(config["corridor_percent"]/100)
    duration = end-start
    if not isfinite(duration):
        raise ValueError("invalid similarity time span")
    # Integrate squared error exactly for linearly interpolated samples.
    scale = max(abs(v) for _, v in delta) or 1.
    squares, inside = [], []
    for (t, x), (u, y) in zip(delta, delta[1:]):
        weight = (u-t)/duration
        a, b = x/scale, y/scale
        squares.append(weight*(a*a+a*b+b*b)/3)
        inside.append(weight*fraction_inside(x, y, width))
    rmse = scale*sqrt(fsum(squares))
    result = correlation(series, start, end, config["max_lag"])
    result.update(rmse=rmse, nrmse=rmse/peak if peak else None,
                  peak_magnitude_error=abs(candidate)-peak,
                  peak_time_error=metrics["time"][2] if peak and candidate else None,
                  corridor_width=width, inside_percent=100*min(1., fsum(inside)))
    if not all(v is None or isfinite(v) for v in result.values()):
        raise ValueError("similarity metric overflow")
    return result
