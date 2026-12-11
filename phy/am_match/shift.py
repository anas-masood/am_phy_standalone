"""Shift between two sets along the shank, as a function of depth.

The mode of a weighted kernel density of the displacement (B minus A) of candidate pairs, in overlapping depth
windows; interpolated across depth. The mode, not the median: most candidate pairs within reach are not partners,
and they spread the distribution without moving its peak."""
import numpy as np

GRID = np.arange(-100.0, 100.0 + 0.25, 0.5)   # um, displacements searched
BANDWIDTH = 5.0                               # um, Gaussian kernel
WIN = 600.0                                   # um, window width
STEP = 300.0                                  # um, window step
MIN_PAIRS = 10                                # windows with fewer pairs are not used


def kde_peaks(disp, weight, grid=GRID, bw=BANDWIDTH):
    """Weighted Gaussian kernel density on grid. Returns density, peak location, peak height, and the height of
    the next local maximum (0 if none)."""
    z = (grid[None, :] - disp[:, None]) / bw
    dens = (weight[:, None] * np.exp(-0.5 * z * z)).sum(0)
    dens = dens / max(weight.sum() * bw * np.sqrt(2 * np.pi), 1e-12)
    loc = np.where((dens[1:-1] > dens[:-2]) & (dens[1:-1] >= dens[2:]))[0] + 1
    if len(loc) == 0:
        loc = np.array([int(dens.argmax())])
    h = dens[loc]
    o = np.argsort(-h)
    peak = float(grid[loc[o[0]]])
    second = float(h[o[1]]) if len(o) > 1 else 0.0
    return dens, peak, float(h[o[0]]), second


def by_depth(depth, disp, weight, lo, hi, win=WIN, step=STEP, count=None):
    """Per overlapping window of depth (A side): n pairs, sum of weights, the peak, its height, the next peak's
    height and their ratio. Returns a list of dicts.

    count (optional): how many pairs each pair counts for in n_pairs, which decides whether a window is used
    (MIN_PAIRS). A pair confirmed by hand counts for several: a window that holds a few of them and little else
    is still worth its vote."""
    rows = []
    starts = np.arange(lo, max(hi - win, lo) + step, step)
    for s0 in starts:
        m = (depth >= s0) & (depth < s0 + win)
        r = dict(depth_from_um=float(s0), depth_to_um=float(s0 + win), center_um=float(s0 + win / 2),
                 n_pairs=int(m.sum()) if count is None else int(round(float(count[m].sum()))),
                 weight_sum=float(weight[m].sum()))
        if m.sum() >= 2:
            dens, pk, h1, h2 = kde_peaks(disp[m], weight[m])
            r.update(peak_um=pk, peak_height=h1, next_peak_height=h2, peak_over_next=h1 / h2 if h2 > 0 else np.inf)
        else:
            r.update(peak_um=np.nan, peak_height=np.nan, next_peak_height=np.nan, peak_over_next=np.nan)
        r["used"] = bool(r["n_pairs"] >= MIN_PAIRS and np.isfinite(r["peak_um"]))
        rows.append(r)
    return rows


def interpolate(rows, depth):
    """Shift at each depth: linear between the centres of the used windows, constant beyond the ends."""
    c = np.array([r["center_um"] for r in rows if r["used"]])
    v = np.array([r["peak_um"] for r in rows if r["used"]])
    if len(c) == 0:
        return np.zeros_like(depth, dtype=np.float64)
    return np.interp(depth, c, v)


def candidate_evidence(w, a, cyA, cyB, cxA, cxB, w_min=0.9, a_min=0.5, reach=100.0, dx_max=40.0):
    """Candidate pairs for the first estimate: high w, decent a (ACG informative), within reach.
    Returns the A index, displacement dy and weight (w * a)."""
    dy = cyB[None, :] - cyA[:, None]
    dx = np.abs(cxB[None, :] - cxA[:, None])
    m = (w >= w_min) & np.isfinite(a) & (a >= a_min) & (np.abs(dy) <= reach) & (dx <= dx_max)
    ia, jb = np.where(m)
    return ia, jb, dy[ia, jb], (w * np.nan_to_num(a))[ia, jb]
