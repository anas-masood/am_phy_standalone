"""A reference cluster that is too small is never a partner (api.REF_MIN_SPIKES).
Run as a plain script: python test_min_spikes.py"""
import numpy as np

from phy.am_match import api
from phy.am_match import descriptors as de
from phy.am_match import match as mt
from phy.am_match import score as sc


class _Live(object):
    """The open set as Match needs it: its descriptors, and an update that adds the asked ids as new clusters with
    the descriptors of unit 5. This is what a merge or a split gives the engine: a new id whose column is scored."""

    def __init__(self, desc):
        self.desc = desc

    def update(self, cluster_ids, spike_clusters=None, spike_ids=None):
        new_ids = np.asarray(list(cluster_ids), int)
        if len(new_ids) == 0:
            return np.zeros(0, int), np.zeros(0, int)
        src = int(np.where(self.desc["ids"] == 5)[0][0])
        grown = {}
        for key, val in self.desc.items():
            # a new dict of new arrays: Match keeps the old ids to carry the unchanged columns over
            grown[key] = np.concatenate([val, np.repeat(val[src:src + 1], len(new_ids), axis=0)])
        grown["ids"] = np.r_[self.desc["ids"], new_ids]
        self.desc = grown
        return new_ids, np.zeros(0, int)


def _fake_set(pos, cy, cx, shapes, rng):
    """Waveforms from a spatial Gaussian of the given shapes at (cx, cy)."""
    d = np.sqrt((pos[None, :, 0] - cx[:, None]) ** 2 + (pos[None, :, 1] - cy[:, None]) ** 2)
    amp = np.exp(-d ** 2 / (2 * 25.0 ** 2))
    wave = shapes[:, :, None] * amp[:, None, :]
    return wave + rng.normal(0, 0.01, wave.shape)


def _pair(piece_group="noise"):
    """A reference and an open set of the same 40 units at the same place. The reference also holds a 40-spike
    piece of unit 5 (id 1000): the waveform and the place of unit 5, and no usable ACG. This is what a few
    outlier spikes cut from a unit look like to the engine."""
    rng = np.random.RandomState(3)
    ys = np.arange(0, 1500, 15.0)
    pos = np.array([[x, y] for y in ys for x in (777.0, 809.0)])
    n = 40
    cy = np.sort(rng.uniform(100, 1400, n))
    cx = rng.choice([777.0, 809.0], n)
    t = np.arange(73)
    shapes = np.array([-np.exp(-(t - 30) ** 2 / (2 * rng.uniform(1, 4) ** 2))
                       + rng.uniform(0.1, 0.6) * np.exp(-(t - 30 - rng.uniform(5, 20)) ** 2 / 40.0) for _ in range(n)])
    wave_ref = _fake_set(pos, cy, cx, shapes, rng)
    wave_live = _fake_set(pos, cy, cx, shapes, rng)
    acg = np.abs(rng.normal(1, 0.3, (n, 100)))
    # the ACGs of the open set differ from the reference's, as between two recordings: the ACG term of a true pair
    # is below 1, and a partner without an ACG term is scored higher than the unit itself
    acg_live = np.abs(acg + rng.normal(0, 0.15, acg.shape))
    wave_ref = np.concatenate([wave_ref, wave_ref[5:6]]).astype(np.float32)
    ref_desc = dict(ids=np.r_[np.arange(n), 1000], wave=wave_ref, nsp=np.r_[np.full(n, 5000.0), 40.0],
                    acg=np.concatenate([acg, np.zeros((1, 100))]), acg_ok=np.r_[np.ones(n, bool), False])
    ref_desc.update(de.position(wave_ref, pos))
    live_desc = dict(ids=np.arange(n), wave=wave_live.astype(np.float32), nsp=np.full(n, 5000.0), acg=acg_live,
                     acg_ok=np.ones(n, bool))
    live_desc.update(de.position(live_desc["wave"], pos))
    labels = dict(group={5: "good", 1000: piece_group}, quality={5: "1"}, comment={})
    return _Live(live_desc), api.Reference(ref_desc, labels, pos, ["day1"])


def test_without_the_rule_the_piece_wins():
    """What the rule is for: with the minimum at 0, the piece is the best partner of the cluster of unit 5."""
    live, ref = _pair()
    old = api.REF_MIN_SPIKES
    api.REF_MIN_SPIKES = 0
    try:
        m = api.Match(live, ref)
    finally:
        api.REF_MIN_SPIKES = old
    assert not m.too_small.any()
    assert m.live_row(5)["best_ref_id"] == 1000, m.live_row(5)
    # and of a new cluster that looks like unit 5 (a column scored in an update)
    m.update([40])
    assert m.live_row(40)["best_ref_id"] == 1000, m.live_row(40)


def test_small_reference_cluster_is_no_partner():
    live, ref = _pair()
    m = api.Match(live, ref)
    piece = len(ref.desc["ids"]) - 1
    assert m.too_small.sum() == 1 and m.too_small[piece]
    assert np.all(np.isneginf(m.S[piece]))
    row = m.live_row(5)
    assert row["best_ref_id"] == 5, row
    assert 1000 not in [c for c, _ in row["top5"]]
    assert all(m.live_row(c)["best_ref_id"] != 1000 for c in live.desc["ids"])
    # the fixed candidate keeps its match
    found = [r for r in m.ref_rows() if r["ref_id"] == 5][0]
    assert found["candidates"][0][0] == 5, found
    # the piece is not in the null that sets the cut. The null is computed here from the score matrix itself (not
    # with the engine's own call): per offset, the best displaced score of every reference cluster but the piece.
    # The piece has such a score of its own, so leaving it out is a real change of the null.
    assert len(m.nulls) == len(mt.NULL_OFFSETS)
    piece_has_a_null_score = []
    for off, got in zip(mt.NULL_OFFSETS, m.nulls):
        b = sc.score_matrix(m.W, m.A, ref.desc, live.desc, m.shiftR, extra=off, sigma=m.sigma, weights=m.weights)[0].max(1)
        kept = b[~m.too_small]
        assert np.array_equal(got, kept[np.isfinite(kept)])
        piece_has_a_null_score.append(bool(np.isfinite(b[piece])))
    assert any(piece_has_a_null_score), piece_has_a_null_score
    # an update that changes nothing keeps it out
    m.update([])
    assert np.all(np.isneginf(m.S[piece]))
    assert m.live_row(5)["best_ref_id"] == 5
    # an update that scores a new column (a merge or a split in the open set) keeps it out too: the new cluster
    # looks like unit 5 and gets unit 5, not the piece; the cut is not touched by an update
    cut = m.cut
    m.update([40])
    assert m.S.shape[1] == 41
    assert np.all(np.isneginf(m.S[piece]))
    new_row = m.live_row(40)
    assert new_row["best_ref_id"] == 5, new_row
    assert 1000 not in [c for c, _ in new_row["top5"]]
    assert m.cut == cut


def test_a_small_good_cluster_stays_a_partner():
    """A cluster he labelled good is never left out, whatever its number of spikes."""
    live, ref = _pair(piece_group="good")
    m = api.Match(live, ref)
    assert not m.too_small.any()
    assert np.isfinite(m.S[-1]).any()


def test_null_rows():
    """mt.null_best with rows: the null of the kept rows, each offset on its own."""
    live, ref = _pair()
    m = api.Match(live, ref)
    keep = np.ones(len(ref.desc["ids"]), bool)
    keep[[3, 7]] = False
    got = mt.null_best(m.W, m.A, ref.desc, live.desc, m.shiftR, rows=keep, sigma=m.sigma, weights=m.weights)
    for off, g in zip(mt.NULL_OFFSETS, got):
        b = sc.score_matrix(m.W, m.A, ref.desc, live.desc, m.shiftR, extra=off, sigma=m.sigma, weights=m.weights)[0].max(1)[keep]
        assert np.array_equal(g, b[np.isfinite(b)])
    # without rows: every row, as before
    every = mt.null_best(m.W, m.A, ref.desc, live.desc, m.shiftR, sigma=m.sigma, weights=m.weights)
    for off, e in zip(mt.NULL_OFFSETS, every):
        b = sc.score_matrix(m.W, m.A, ref.desc, live.desc, m.shiftR, extra=off, sigma=m.sigma, weights=m.weights)[0].max(1)
        assert np.array_equal(e, b[np.isfinite(b)])


if __name__ == "__main__":
    for f in (test_without_the_rule_the_piece_wins, test_small_reference_cluster_is_no_partner,
              test_a_small_good_cluster_stays_a_partner, test_null_rows):
        f()
        print("PASS", f.__name__)
