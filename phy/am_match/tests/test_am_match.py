"""Small synthetic tests; run as a plain script: python test_am_match.py"""
import numpy as np

from phy.am_match import FS
from phy.am_match import descriptors as de
from phy.am_match import shift as sh
from phy.am_match import score as sc
from phy.am_match import match as mt


def test_acg_refractory():
    """A Poisson train with a 3 ms dead time: first 2 bins empty, flat baseline; counts match a brute force."""
    rng = np.random.RandomState(1)
    isi = rng.exponential(0.05, 20000) + 0.003
    st = np.round(np.cumsum(isi) * FS).astype(np.int64)
    cl = np.zeros(len(st), np.int64)
    r = de.acg(st, cl)
    assert r["acg_raw"][0, :3].sum() == 0
    assert r["refractory"][0] == 0
    s = st[:3000]
    d = (s[None, :] - s[:, None]).ravel()
    d = d[(d > 0) & (d < 3000)]
    brute = np.bincount(d // 30, minlength=100)
    r2 = de.acg(s, np.zeros(len(s), np.int64))
    assert np.array_equal(r2["acg_raw"][0].astype(int), brute)


def test_shift_mode():
    """Mode of displacements: true shift 20 um among a uniform background."""
    rng = np.random.RandomState(2)
    disp = np.concatenate([rng.normal(20, 3, 60), rng.uniform(-100, 100, 200)])
    depth = rng.uniform(0, 1200, len(disp))
    rows = sh.by_depth(depth, disp, np.ones(len(disp)), 0, 1200)
    est = sh.interpolate(rows, np.array([600.0]))[0]
    assert abs(est - 20) < 3, est


def _fake_set(pos, cy, cx, shapes, rng, shift=0.0):
    """Waveforms from a spatial Gaussian of the given shapes at (cx, cy + shift)."""
    d = np.sqrt((pos[None, :, 0] - cx[:, None]) ** 2 + (pos[None, :, 1] - cy[:, None] - shift) ** 2)
    amp = np.exp(-d ** 2 / (2 * 25.0 ** 2))
    wave = shapes[:, :, None] * amp[:, None, :]
    return wave + rng.normal(0, 0.01, wave.shape)


def test_pairs_recovered():
    """Two fake sets, B = A shifted by 30 um with noise: every A unit's best B is its partner, and the shift
    estimate finds 30 um."""
    rng = np.random.RandomState(3)
    ys = np.arange(0, 1500, 15.0)
    pos = np.array([[x, y] for y in ys for x in (777.0, 809.0)])
    n = 60
    cy = np.sort(rng.uniform(100, 1400, n))
    cx = rng.choice([777.0, 809.0], n)
    t = np.arange(73)
    shapes = np.array([-np.exp(-(t - 30) ** 2 / (2 * rng.uniform(1, 4) ** 2)) + rng.uniform(0.1, 0.6) * np.exp(-(t - 30 - rng.uniform(5, 20)) ** 2 / 40.0)
                       for _ in range(n)])
    wA = _fake_set(pos, cy, cx, shapes, rng)
    wB = _fake_set(pos, cy, cx, shapes, rng, shift=30.0)
    dA = de.position(wA.astype(np.float32), pos)
    dB = de.position(wB.astype(np.float32), pos)
    W, off, lag = sc.waveform_term(wA, dA["peak"], wB, dB["peak"], pos)
    acg = np.abs(rng.normal(1, 0.3, (n, 100)))
    a = sc.acg_term(acg, np.ones(n, bool), acg + rng.normal(0, 0.05, acg.shape), np.ones(n, bool))
    ia, jb, disp, wt = sh.candidate_evidence(W, a, dA["cy"], dB["cy"], dA["cx"], dB["cx"])
    rows = sh.by_depth(dA["cy"][ia], disp, wt, 0, 1500)
    shiftA = sh.interpolate(rows, dA["cy"])
    assert np.all(np.abs(shiftA - 30) < 5), shiftA
    S, _, _, _ = sc.score_matrix(W, a, dA, dB, shiftA)
    assert np.all(S.argmax(1) == np.arange(n))
    cut, nulls = mt.null_cut(W, a, dA, dB, shiftA)
    assert np.nanmin(S.max(1)) > cut
    assert sc.combine(np.array([0.0]), np.array([0.0]), np.array([np.nan]))[0] > 0


if __name__ == "__main__":
    for f in (test_acg_refractory, test_shift_mode, test_pairs_recovered):
        f()
        print("PASS", f.__name__)
