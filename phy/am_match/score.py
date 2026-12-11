"""Pair terms between the clusters of two sets, and their combination.

w: waveform shape. Each cluster's waveform is taken on a window of rows centred on its OWN peak row (all columns),
   so w does not depend on where the clusters sit; the best Pearson correlation over row offsets of B (+/-1 row)
   and time lags (+/-7 samples) is kept. Position is left to p.
p: Gaussian of dx and of dy - local shift, with sigmas estimated from the data (robust_sigmas).
a: Pearson correlation of the normalized ACGs, clipped at 0; neutral (left out of the score) when either ACG has
   too few pairs.
score: weighted geometric mean of the terms, each floored at FLOOR, so that no single term sets a pair to zero."""
import numpy as np

HALF = 4        # window = 2 * HALF + 1 rows around the peak row
MAXLAG = 7      # samples
ROW_OFFSETS = (-1, 0, 1)
SIGMA = 20.0    # um, default only; the run estimates sigma_x, sigma_y
FLOOR = 0.05
WEIGHTS = dict(w=0.5, p=0.25, a=0.25)
REACH = 100.0   # um, |dy - shift| and |dx| for a pair to be scored


def probe_grid(pos):
    """Rows (unique y), columns (unique x), and the row / column of each channel."""
    ys = np.unique(pos[:, 1])
    xs = np.unique(pos[:, 0])
    return ys, xs, np.searchsorted(ys, pos[:, 1]), np.searchsorted(xs, pos[:, 0])


def _zrows(x):
    x = x - x.mean(-1, keepdims=True)
    n = np.sqrt((x * x).sum(-1, keepdims=True))
    return x / np.maximum(n, 1e-12)


def windows(wave, peak, pos, offsets=(0,), half=HALF):
    """Waveform windows (ncl, n_offsets, rows, cols, ns) around each cluster's peak row (+ offsets)."""
    ys, xs, row, col = probe_grid(pos)
    ncl, ns, nch = wave.shape
    pad = half + max(abs(o) for o in offsets) + 1
    grid = np.zeros((ncl, len(ys) + 2 * pad, len(xs), ns), np.float32)
    grid[:, row + pad, col, :] = np.transpose(wave, (0, 2, 1))
    prow = row[peak] + pad
    out = np.zeros((ncl, len(offsets), 2 * half + 1, len(xs), ns), np.float32)
    for k, o in enumerate(offsets):
        for r in range(2 * half + 1):
            out[:, k, r] = grid[np.arange(ncl), prow + o - half + r]
    return out


def waveform_term(waveA, peakA, waveB, peakB, pos):
    """w for every (A, B) pair, as an (nA, nB) matrix, with the B row offset and lag that gave it.
    One matrix product: z-scored A windows against z-scored B windows at every offset and lag."""
    return waveform_term_z(ref_windows_z(waveA, peakA, pos), waveB, peakB, pos)


def ref_windows_z(waveA, peakA, pos):
    """Z-scored, lag-trimmed windows of the A (reference) side; cached by a plugin so updates skip them."""
    wa = windows(waveA, peakA, pos, (0,))[:, 0]
    L = wa.shape[-1] - 2 * MAXLAG
    return _zrows(wa[..., MAXLAG:MAXLAG + L].reshape(len(wa), -1))


def waveform_term_z(za, waveB, peakB, pos):
    """w of the A windows za against the B clusters given (nA, nB)."""
    wb = windows(waveB, peakB, pos, ROW_OFFSETS)
    L = wb.shape[-1] - 2 * MAXLAG
    lags = np.arange(-MAXLAG, MAXLAG + 1)
    zb = np.stack([wb[..., MAXLAG + l:MAXLAG + l + L] for l in lags], 2)  # (nB, noff, nlag, rows, cols, L)
    nB = len(wb)
    zb = _zrows(zb.reshape(nB * len(ROW_OFFSETS) * len(lags), -1))
    c = (zb @ za.T).reshape(nB, len(ROW_OFFSETS) * len(lags), len(za))
    best = c.argmax(1)
    w = np.take_along_axis(c, best[:, None, :], 1)[:, 0].T
    off = np.array(ROW_OFFSETS)[best // len(lags)].T
    lag = lags[best % len(lags)].T
    return w.astype(np.float64), off, lag


def acg_term(acgA, okA, acgB, okB):
    """a for every pair, (nA, nB); NaN where either ACG is uninformative."""
    a = _zrows(acgA) @ _zrows(acgB).T
    a = np.clip(a, 0, 1)
    a[~okA, :] = np.nan
    a[:, ~okB] = np.nan
    return a


def position_term(cxA, cyA, cxB, cyB, shiftA, extra=0.0, sigma=(SIGMA, SIGMA)):
    """p for every pair, (nA, nB), and the residual displacement dy - shift(depth of A) - extra.
    sigma = (sigma_x, sigma_y) in um, or (sigma_x, sigma_y, dx_offset): the sets can also be displaced
    across the shank by a few um, and without removing that offset a tight sigma_x rejects true pairs."""
    dx_offset = sigma[2] if len(sigma) > 2 else 0.0
    dx = cxB[None, :] - cxA[:, None] - dx_offset
    res = cyB[None, :] - cyA[:, None] - shiftA[:, None] - extra
    p = np.exp(-0.5 * (dx / sigma[0]) ** 2 - 0.5 * (res / sigma[1]) ** 2)
    return p, dx, res


def combine(w, p, a, weights=None):
    """Weighted geometric mean with a floor on each term; a NaN ACG term is left out (weights renormalized).
    weights = dict(w=, p=, a=) or a tuple (w, p, a)."""
    wt = WEIGHTS if weights is None else weights
    if not isinstance(wt, dict):
        wt = dict(w=wt[0], p=wt[1], a=wt[2])
    lw = wt["w"] * np.log(np.maximum(np.clip(w, 0, 1), FLOOR))
    lp = wt["p"] * np.log(np.maximum(p, FLOOR))
    has_a = np.isfinite(a)
    la = np.where(has_a, wt["a"] * np.log(np.maximum(np.nan_to_num(a), FLOOR)), 0.0)
    wsum = wt["w"] + wt["p"] + np.where(has_a, wt["a"], 0.0)
    return np.exp((lw + lp + la) / wsum)


def score_matrix(w, a, dA, dB, shiftA, extra=0.0, reach=REACH, sigma=(SIGMA, SIGMA), weights=None):
    """Score of every pair within reach (others = -inf), plus the p term, the residual displacement and dx."""
    p, dx, res = position_term(dA["cx"], dA["cy"], dB["cx"], dB["cy"], shiftA, extra, sigma)
    s = combine(w, p, a, weights)
    inside = (np.abs(res) <= reach) & (np.abs(dx) <= reach)
    s = np.where(inside, s, -np.inf)
    return s, p, res, dx


def robust_sigmas(w, a, dA, dB, shiftA, reach=REACH, floor=10.0, w_min=0.9, a_min=0.5):
    # floor = 10 um: with 3 um, pairs labelled good in both sets by hand lost their partner (dx of 4-7 um
    # gave p of 0.14-0.34). The MAD comes from the most alike pairs and so understates the spread; the
    # template-based position is not that precise across two sorts (templates are zero outside their channels).
    """Spread of the residual (dy - shift) and of dx among confident pairs chosen WITHOUT the position term:
    mutual best under the waveform and ACG terms only, among pairs within reach of the shift, w >= w_min and
    a >= a_min. sigma = 1.4826 x MAD, floored. Returns (sigma_x, sigma_y, n_pairs, dx, res) of those pairs."""
    dx = dB["cx"][None, :] - dA["cx"][:, None]
    res = dB["cy"][None, :] - dA["cy"][:, None] - shiftA[:, None]
    ok = (np.abs(res) <= reach) & (np.abs(dx) <= reach) & (w >= w_min) & np.isfinite(a) & (a >= a_min)
    s = np.where(ok, np.sqrt(np.clip(w, 0, 1) * np.nan_to_num(a)), -np.inf)
    bA = s.argmax(1)
    bB = s.argmax(0)
    i = np.where(np.isfinite(s.max(1)) & (bB[bA] == np.arange(len(s))))[0]
    j = bA[i]
    ddx = dx[i, j]
    rr = res[i, j]

    def mad(x):
        return 1.4826 * np.median(np.abs(x - np.median(x)))

    return max(mad(ddx), floor), max(mad(rr), floor), len(i), ddx, rr


def auc(real, null):
    """Probability that a real best score exceeds a null best score (Mann-Whitney U / n1 n2, ties count 1/2)."""
    from scipy.stats import rankdata
    x = np.concatenate([real, null])
    r = rankdata(x)
    n1 = len(real)
    n2 = len(null)
    return (r[:n1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n2)


def ratios(dA, dB):
    """Amplitude (peak-to-peak) and rate ratios B / A for every pair."""
    amp = dB["ptp_max"][None, :] / np.maximum(dA["ptp_max"][:, None], 1e-12)
    rate = dB["rate"][None, :] / np.maximum(dA["rate"][:, None], 1e-12)
    return amp, rate
