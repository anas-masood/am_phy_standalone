"""LiveSet: an update given the spike indices equals one that scans every spike, and a start from the cache equals
a full build. Run as a plain script: python test_live_update.py"""
import os
import tempfile
import numpy as np

from phy.am_match import api


def _fake(rng, n_spikes=40000, n_cl=12, nt=6, ns=20, nch=8):
    st = np.sort(rng.randint(0, 30000 * 200, n_spikes)).astype(np.int64)
    sc = rng.randint(0, n_cl, n_spikes).astype(np.int64)
    tp = (sc % nt).astype(np.int64)
    amp = rng.uniform(5, 20, n_spikes)
    pos = np.array([[0.0, 15.0 * k] for k in range(nch)])
    templates = rng.normal(0, 1, (nt, ns, nch)).astype(np.float32)
    winv = np.eye(nch, dtype=np.float32)
    starts = np.array([0, 30000 * 100], dtype=np.int64)
    return st, sc, tp, amp, pos, starts, templates, winv


def _same(d1, d2):
    assert np.array_equal(d1["ids"], d2["ids"])
    for k in d1:
        a = np.asarray(d1[k])
        b = np.asarray(d2[k])
        assert a.shape == b.shape, k
        if a.dtype.kind == "f":
            assert np.allclose(a, b, equal_nan=True), k
        else:
            assert np.array_equal(a, b), k


def test_update_with_spike_ids():
    rng = np.random.RandomState(0)
    st, sc, tp, amp, pos, starts, templates, winv = _fake(rng)
    a = api.LiveSet(st, sc.copy(), tp, amp, pos, starts, templates=templates, winv=winv)
    b = api.LiveSet(st, sc.copy(), tp, amp, pos, starts, templates=templates, winv=winv)
    # merge 3 and 5 into 100
    new = sc.copy()
    new[(sc == 3) | (sc == 5)] = 100
    a.update([3, 5, 100], spike_clusters=new)
    b.update([3, 5, 100], spike_clusters=new, spike_ids=np.where(new == 100)[0])
    _same(a.desc, b.desc)
    full = api.LiveSet(st, new, tp, amp, pos, starts, templates=templates, winv=winv)
    _same(a.desc, full.desc)


def test_from_cache():
    rng = np.random.RandomState(1)
    st, sc, tp, amp, pos, starts, templates, winv = _fake(rng)
    a = api.LiveSet(st, sc, tp, amp, pos, starts, templates=templates, winv=winv)
    path = os.path.join(tempfile.mkdtemp(), "live_cache.npz")
    a.save_cache(path)
    new = sc.copy()
    new[sc == 2] = 50
    b = api.LiveSet.from_cache(path, st, new, tp, amp, pos, starts, templates=templates, winv=winv)
    assert b.n_reused == len(np.unique(sc)) - 1
    full = api.LiveSet(st, new, tp, amp, pos, starts, templates=templates, winv=winv)
    _same(b.desc, full.desc)
    c = api.LiveSet.from_cache(os.path.join(os.path.dirname(path), "missing.npz"), st, new, tp, amp, pos, starts,
                               templates=templates, winv=winv)
    assert c.n_reused == 0
    _same(c.desc, full.desc)


def test_cache_current():
    """cache_current says that the file holds exactly the clusters of the set, each as it is now: only then the
    caller has nothing to write."""
    rng = np.random.RandomState(1)
    st, sc, tp, amp, pos, starts, templates, winv = _fake(rng)
    a = api.LiveSet(st, sc, tp, amp, pos, starts, templates=templates, winv=winv)
    # a set described from its arrays has no file behind it
    assert not a.cache_current
    path = os.path.join(tempfile.mkdtemp(), "live_cache.npz")
    a.save_cache(path)
    same = api.LiveSet.from_cache(path, st, sc, tp, amp, pos, starts, templates=templates, winv=winv)
    assert same.n_reused == len(np.unique(sc)) and same.cache_current
    _same(same.desc, a.desc)
    # one cluster changed: it is computed, so the file is behind
    new = sc.copy()
    new[sc == 2] = 50
    b = api.LiveSet.from_cache(path, st, new, tp, amp, pos, starts, templates=templates, winv=winv)
    assert not b.cache_current
    # every cluster of the set comes from the file, but the file also holds one that no longer exists
    keep = sc != 2
    fewer = api.LiveSet.from_cache(path, st[keep], sc[keep], tp[keep], amp[keep], pos, starts, templates=templates,
                                   winv=winv)
    assert fewer.n_reused == len(np.unique(sc)) - 1 and not fewer.cache_current
    # no file, and a file that cannot be read
    missing = api.LiveSet.from_cache(os.path.join(os.path.dirname(path), "missing.npz"), st, sc, tp, amp, pos,
                                     starts, templates=templates, winv=winv)
    assert not missing.cache_current
    with open(path, "wb") as f:
        f.write(b"\x00" * 1000)
    zeros = api.LiveSet.from_cache(path, st, sc, tp, amp, pos, starts, templates=templates, winv=winv)
    assert zeros.n_reused == 0 and not zeros.cache_current
    _same(zeros.desc, a.desc)


if __name__ == "__main__":
    for f in (test_update_with_spike_ids, test_from_cache, test_cache_current):
        f()
        print("PASS", f.__name__)
