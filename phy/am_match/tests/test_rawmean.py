"""Mean raw waveforms of a reference (rawmean) and the partner trace made from them (view.partner_bunch_raw).
Small synthetic data; run as a plain script: python test_rawmean.py"""
import os
import json
import tempfile
import numpy as np
from scipy.signal import butter, lfilter

from phylib.io.traces import _extract_waveforms

from phy.am_match import rawmean
from phy.am_match import view as cmv

N_DAT = 14
NSW = 21


def _fake_binary(path, rng, n_samples=60000):
    """An int16 binary with N_DAT columns; returns the array as written."""
    x = rng.randint(-200, 200, (n_samples, N_DAT)).astype(np.int16)
    x.tofile(path)
    return x


def _phylib_mean(x, chmap, samples, chans):
    """What phy computes for these spikes: phylib's cut on the channel-mapped traces, median removed, mean."""
    traces = x[:, chmap]
    out = np.zeros((len(samples), NSW, chans.shape[1]))
    n_used = np.zeros(len(samples), int)
    for u in range(len(samples)):
        for t in samples[u]:
            # the same spikes rawmean keeps: those whose snippet lies inside the file
            if t < 0 or t - NSW // 2 < 0 or t - NSW // 2 + NSW > len(x):
                continue
            w = _extract_waveforms(traces, int(t), channel_ids=chans[u], n_samples_waveforms=NSW).astype(np.float64)
            w -= np.median(w, axis=0)
            out[u] += w
            n_used[u] += 1
    return out / np.maximum(n_used, 1)[:, None, None], n_used


def test_sample_spikes():
    """Evenly spread picks, all from the cluster, in time order, -1 where a cluster is small or absent."""
    rng = np.random.RandomState(0)
    st = np.sort(rng.randint(0, 10 ** 6, 5000)).astype(np.uint64)
    sc = rng.randint(0, 4, 5000).astype(np.int32)
    sc[:7] = 9
    s = rawmean.sample_spikes(st, sc, [0, 2, 9, 11], n_max=50)
    assert s.shape == (4, 50)
    for k, c in enumerate([0, 2]):
        mine = st[sc == c].astype(np.int64)
        assert np.all(s[k] >= 0)
        assert np.all(np.isin(s[k], mine))
        assert np.all(np.diff(s[k]) >= 0)
        # first and last spike of the cluster are picked: the picks span the whole recording
        assert s[k, 0] == mine[0] and s[k, -1] == mine[-1]
    assert (s[2] >= 0).sum() == 7 and np.array_equal(s[2, :7], st[sc == 9].astype(np.int64))
    assert np.all(s[3] == -1)


def test_mean_equals_phylib():
    """The mean read with a plain file handle equals phylib's cut of the same spikes, channel map included; a
    spike too close to an end of the file is left out."""
    rng = np.random.RandomState(1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "raw.bin")
        x = _fake_binary(path, rng)
        chmap = rng.permutation(N_DAT)[:12]
        pos = np.array([[c, 15.0 * r] for r in range(6) for c in (0.0, 32.0)])
        peak = np.array([0, 5, 11])
        chans = rawmean.nearest_channels(pos, peak, 8)
        assert np.array_equal(chans[:, 0], peak)
        samples = np.full((3, 30), -1, np.int64)
        samples[0] = np.sort(rng.randint(100, 59000, 30))
        samples[1, :12] = np.sort(rng.randint(100, 59000, 12))
        # one spike at each end of the file, one in the middle
        samples[2, :3] = [3, 30000, len(x) - 2]
        wave, n_used = rawmean.mean_waveforms(path, N_DAT, "int16", 0, chmap, samples, chans, NSW)
        want, n_want = _phylib_mean(x, chmap, samples, chans)
        assert np.array_equal(n_used, [30, 12, 1]), n_used
        assert np.array_equal(n_used, n_want)
        assert wave.dtype == np.float32 and wave.shape == (3, NSW, 8)
        assert np.allclose(wave, want, atol=1e-3)
        # a header before the samples is skipped
        with open(os.path.join(d, "raw_off.bin"), "wb") as f:
            f.write(b"\x00" * 10)
            f.write(x.tobytes())
        wave2, n2 = rawmean.mean_waveforms(os.path.join(d, "raw_off.bin"), N_DAT, "int16", 10, chmap, samples, chans, NSW)
        assert np.array_equal(wave, wave2) and np.array_equal(n_used, n2)


def test_waves_file():
    """Save and load; a cluster whose spike count changed in the reference, or without a mean, is not used."""
    rng = np.random.RandomState(2)
    w = rawmean.Waves([3, 7, 9], [100, 50, 20], [100, 50, 0], rng.randint(0, 12, (3, 8)),
                      rng.normal(0, 1, (3, NSW, 8)), dict(n_spikes=100))
    with tempfile.TemporaryDirectory() as d:
        assert rawmean.Waves.load(d) is None
        w.save(d)
        r = rawmean.Waves.load(d)
        assert r.meta == dict(n_spikes=100)
        assert np.array_equal(r.wave, w.wave) and np.array_equal(r.ch, w.ch)
        assert r.get(9) is None and r.get(5) is None
        assert np.array_equal(r.get(7)[0], w.wave[1])
        # cluster 7 was merged away and came back as 12; 3 is unchanged
        n_ok, n_ref = r.mark_current([3, 9, 12], [100, 20, 70])
        assert (n_ok, n_ref) == (1, 3)
        assert r.get(3) is not None and r.get(7) is None and r.get(9) is None


def _fake_sort(folder, rng, dat_path, n_spikes=6000):
    """The files Reference.from_folder reads, for 12 channels on two columns and 5 clusters."""
    os.makedirs(folder)
    pos = np.array([[c, 15.0 * r] for r in range(6) for c in (0.0, 32.0)])
    chmap = rng.permutation(N_DAT)[:12]
    st = np.sort(rng.choice(np.arange(50, 59900), n_spikes, replace=False)).astype(np.int64)
    sc = rng.randint(0, 5, n_spikes).astype(np.int32)
    templates = rng.normal(0, 1, (5, NSW, 12)).astype(np.float32)
    # a clear peak channel per template, so the kept channels are defined
    for k in range(5):
        templates[k, :, 2 * k] *= 10
    np.save(os.path.join(folder, "templates.npy"), templates)
    np.save(os.path.join(folder, "whitening_mat_inv.npy"), np.eye(12, dtype=np.float32))
    np.save(os.path.join(folder, "channel_map.npy"), chmap)
    np.save(os.path.join(folder, "channel_positions.npy"), pos)
    np.save(os.path.join(folder, "channel_shanks.npy"), np.zeros(12, np.int32))
    np.save(os.path.join(folder, "spike_times.npy"), st)
    np.save(os.path.join(folder, "spike_templates.npy"), sc.copy())
    np.save(os.path.join(folder, "amplitudes.npy"), rng.uniform(5, 20, n_spikes))
    np.save(os.path.join(folder, "spike_clusters.npy"), sc)
    with open(os.path.join(folder, "eventmarkers.txt"), "w") as f:
        f.write("0\n30000\n")
    with open(os.path.join(folder, "eventmarkernames.txt"), "w") as f:
        f.write("day_20250102\nday_20250101\n")
    with open(os.path.join(folder, "cluster_group.tsv"), "w") as f:
        f.write("cluster_id\tgroup\n0\tgood\n1\tnoise\n")
    with open(os.path.join(folder, "cluster_comment.tsv"), "w") as f:
        f.write("cluster_id\tcomment\n0\tperfect\n")
    with open(os.path.join(folder, "params.py"), "w") as f:
        f.write("n_channels_dat = %d\noffset = 0\nsample_rate = 30000.0\ndtype = 'int16'\nhp_filtered = False\n"
                "dat_path = [%r]\n" % (N_DAT, dat_path.replace("\\", "/")))
    return pos, chmap, st, sc


def test_build_and_reuse():
    """build() from a reference folder: the means equal phylib's cut; a second run reads nothing; after one
    cluster of the reference changed, only the changed clusters are read again."""
    rng = np.random.RandomState(3)
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "raw.bin")
        x = _fake_binary(dat, rng)
        ref_folder = os.path.join(d, "setA", "sort")
        pos, chmap, st, sc = _fake_sort(ref_folder, rng, dat)
        open_folder = os.path.join(d, "setB")
        os.makedirs(os.path.join(open_folder, "concat_match"))
        with open(os.path.join(open_folder, "concat_match", "reference.json"), "w") as f:
            json.dump({"reference": ref_folder, "order": "depth"}, f)
        said = []
        r1 = rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)
        assert r1["n_clusters"] == 5 and r1["n_read"] == 5 and r1["n_without_mean"] == 0
        w = rawmean.Waves.load(os.path.join(open_folder, "concat_match", "ref_cache"))
        assert np.array_equal(w.ids, np.arange(5))
        assert np.array_equal(w.nsp, np.bincount(sc, minlength=5))
        # the peak channel of each template comes first
        assert np.array_equal(w.ch[:, 0], 2 * np.arange(5))
        samples = rawmean.sample_spikes(st, sc, w.ids, 40)
        want, n_want = _phylib_mean(x, chmap, samples, w.ch)
        assert np.array_equal(w.n_used, n_want)
        assert np.allclose(w.wave, want, atol=1e-3)
        # the reference folder is only read: no file was added to it
        assert "concat_match" not in os.listdir(ref_folder) and len(os.listdir(ref_folder)) == 14
        r2 = rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)
        assert r2["n_read"] == 0
        w2 = rawmean.Waves.load(os.path.join(open_folder, "concat_match", "ref_cache"))
        assert np.array_equal(w2.wave, w.wave)
        # the reference is curated further: cluster 4 loses half its spikes to a new cluster 5
        sc2 = sc.copy()
        idx = np.nonzero(sc == 4)[0]
        sc2[idx[::2]] = 5
        np.save(os.path.join(ref_folder, "spike_clusters.npy"), sc2)
        r3 = rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)
        assert r3["n_clusters"] == 6 and r3["n_read"] == 2, r3
        w3 = rawmean.Waves.load(os.path.join(open_folder, "concat_match", "ref_cache"))
        assert np.array_equal(w3.wave[:4], w.wave[:4])
        samples3 = rawmean.sample_spikes(st, sc2, w3.ids, 40)
        want3, _ = _phylib_mean(x, chmap, samples3, w3.ch)
        assert np.allclose(w3.wave, want3, atol=1e-3)


class _FakeMatcher(object):
    """The few things partner_bunch_raw reads of the plugin's matcher."""

    def __init__(self, pos, waves, shift_um, best):
        class _Set(object):
            pass
        self.match = _Set()
        self.match._index = {37: 0}
        self.match.live = _Set()
        self.match.ref = _Set()
        self.match.live.pos = pos
        self.match.ref.pos = pos
        self.waves = waves
        # another candidate shown for the cluster (picked, or the list's fixed candidate); None: the best one
        self.shown_id = None
        self._row = dict(shift_um=shift_um, best_ref_id=best)

    def row(self, cid):
        return self._row

    def shown(self, lid):
        """As the plugin's matcher: (the candidate drawn for the cluster, how it was chosen)."""
        if self.shown_id is not None:
            return self.shown_id, 'picked'
        return self._row['best_ref_id'], 'best'


def _high_pass(arr):
    """phy's default raw data filter (phy.apps.base.RawDataFilter.add_default_filter), along the samples."""
    b, a = butter(3, 150.0 / 30000.0 * 2.0, "high")
    arr = lfilter(b, a, arr, axis=1)
    arr = np.flip(arr, axis=1)
    arr = lfilter(b, a, arr, axis=1)
    return np.flip(arr, axis=1)


def test_partner_bunch_raw():
    """The reference mean lands on the view's channels moved by the shift, unscaled; channels that were not kept
    are left out; the filter of phy applied to the mean equals the mean of the filtered spikes."""
    from phylib.utils import Bunch
    rng = np.random.RandomState(4)
    pos = np.array([[c, 15.0 * r] for r in range(10) for c in (0.0, 32.0)])
    # reference unit 43 kept on channels 4..11 (rows 2 to 5)
    ch = np.arange(4, 12)
    wR = rng.normal(0, 30, (NSW, 8)).astype(np.float32)
    waves = rawmean.Waves([43], [500], [100], ch[None], wR[None])
    # the open set sits 30 um (2 rows) above the reference: view channel c shows reference channel c - 4
    mt = _FakeMatcher(pos, waves, shift_um=30.0, best=43)
    view_ch = np.array([8, 9, 10, 11, 14, 15, 16, 17])
    bunch = Bunch(data=rng.normal(0, 1, (5, NSW, 8)), channel_ids=view_ch, channel_positions=pos[view_ch])
    bunch.channel_labels = ['L%d' % c for c in view_ch]
    rb = cmv.partner_bunch_raw(mt, bunch, 37)
    # view channels 16 and 17 show reference channels 12 and 13, which were not kept: they are left out of the
    # trace (no flat line), and ids, positions, masks and labels follow
    kept = [c for c in view_ch if c - 4 in ch]
    assert kept == [8, 9, 10, 11, 14, 15]
    assert rb.data.shape == (1, NSW, 6) and rb.ref_id == 43 and rb.factor == 1.0 and rb.lag == 0
    assert list(rb.channel_ids) == kept and rb.n_channels_found == 6
    assert np.array_equal(rb.channel_positions, pos[kept]) and rb.masks.shape == (1, 6)
    assert rb.channel_labels == ['L%d' % c for c in kept]
    for j, c in enumerate(kept):
        assert np.allclose(rb.data[0, :, j], wR[:, c - 4 - 4])
    # phy's own Bunch is not changed
    assert list(bunch.channel_ids) == list(view_ch) and bunch.data.shape == (5, NSW, 8)
    # a longer snippet in the view: the reference is centred on the spike sample, zero beyond its ends
    b2 = Bunch(data=np.zeros((1, NSW + 4, 8)), channel_ids=view_ch, channel_positions=pos[view_ch])
    rb2 = cmv.partner_bunch_raw(mt, b2, 37)
    assert np.allclose(rb2.data[0, 2:2 + NSW, 0], wR[:, 0]) and np.all(rb2.data[0, :2] == 0)
    # another shown candidate replaces the best one; a unit without a mean gives nothing
    mt.shown_id = 99
    assert cmv.partner_bunch_raw(mt, bunch, 37) is None
    mt.shown_id = None
    # a view far from the kept channels gives nothing, and so does a matcher without means
    far = Bunch(data=np.zeros((1, NSW, 2)), channel_ids=np.array([0, 1]), channel_positions=pos[:2])
    assert cmv.partner_bunch_raw(mt, far, 37) is None
    mt.waves = None
    assert cmv.partner_bunch_raw(mt, bunch, 37) is None
    mt.waves = waves
    # linear filter: filter(mean of spikes) == mean(filtered spikes)
    spikes = rng.normal(0, 30, (40, NSW, 8))
    assert np.allclose(_high_pass(spikes.mean(0)[None])[0], _high_pass(spikes).mean(0))
    rbf = cmv.partner_bunch_raw(mt, bunch, 37, raw_filter=_high_pass)
    assert np.allclose(rbf.data, _high_pass(rb.data))


def test_waves_belong_to_reference():
    """R1 of the review of 2026-12-08: a mean file of another reference is recognised by the reference it names,
    and a mean built around another peak channel is not used even when id and spike count agree."""
    rng = np.random.RandomState(5)
    ch = np.array([[4, 5, 6], [10, 11, 12]])
    w = rawmean.Waves([3, 7], [100, 50], [100, 50], ch, rng.normal(0, 1, (2, NSW, 3)),
                      dict(reference=os.path.join("D:", os.sep, "sorts", "set1", "kilosort_1")))
    # the drive letter may change, the last two parts of the path may not
    assert w.from_reference("set1/kilosort_1")
    assert w.from_reference(rawmean._ref_key(os.path.join("M:", os.sep, "other", "set1", "kilosort_1")))
    assert not w.from_reference("set3/kilosort_1")
    # a file without the entry (never written by build) belongs to no reference
    assert not rawmean.Waves([3], [100], [100], ch[:1], rng.normal(0, 1, (1, NSW, 3))).from_reference("set1/kilosort_1")
    # same ids and counts, but cluster 7 now peaks on channel 30: a re-sort in the same folder
    n_ok, n_ref = w.mark_current([3, 7], [100, 50], [4, 30])
    assert (n_ok, n_ref) == (1, 2) and w.get(3) is not None and w.get(7) is None
    n_ok, _ = w.mark_current([3, 7], [100, 50], [4, 10])
    assert n_ok == 2
    # without the peaks the older rule stays: id and count
    n_ok, _ = w.mark_current([3, 7], [100, 50])
    assert n_ok == 2


def test_stale_label_copies():
    """R2: a label file that an earlier reference left in the snapshot folder is not read as the new one's."""
    from phy.am_match import api
    from phy.am_match import loading as ld
    rng = np.random.RandomState(6)
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "raw.bin")
        ref_a = os.path.join(d, "setA", "sort")
        ref_c = os.path.join(d, "setC", "sort")
        _fake_sort(ref_a, rng, dat)
        _fake_sort(ref_c, rng, dat)
        # the second reference was never saved with a comment
        os.remove(os.path.join(ref_c, "cluster_comment.tsv"))
        cache = os.path.join(d, "open", "concat_match", "ref_cache")
        a = api.Reference.from_folder(ref_a, cache)
        assert a.labels["comment"] == {0: "perfect"} and a.labels["group"] == {0: "good", 1: "noise"}
        c = api.Reference.from_folder(ref_c, cache)
        # the copy of the first reference is still on disk, and is not read
        assert os.path.exists(os.path.join(cache, "snapshot", "cluster_comment.tsv"))
        assert c.labels["comment"] == {} and c.labels["group"] == {0: "good", 1: "noise"}
        # read without the list of copied files, the old copy would come back: the list is what protects
        assert ld.read_labels(os.path.join(cache, "snapshot"))["comment"] == {0: "perfect"}
        # the copies are moved into place: no temporary file stays
        assert not [f for f in os.listdir(os.path.join(cache, "snapshot")) if f.endswith(".tmp")]


def test_build_guards():
    """R1, R3, R8 in build(): the means are read again when the binary was written again (same size), and when
    the pointer names another reference; a reference cache cut short is built again instead of stopping."""
    import shutil
    rng = np.random.RandomState(7)
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "raw.bin")
        _fake_binary(dat, rng)
        ref_folder = os.path.join(d, "setA", "sort")
        _fake_sort(ref_folder, rng, dat)
        open_folder = os.path.join(d, "setB")
        cm = os.path.join(open_folder, "concat_match")
        cache = os.path.join(cm, "ref_cache")
        os.makedirs(cm)
        with open(os.path.join(cm, "reference.json"), "w") as f:
            json.dump({"reference": ref_folder, "order": "depth"}, f)
        said = []
        r1 = rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)
        assert r1["n_read"] == 5
        w1 = rawmean.Waves.load(cache)
        assert w1.from_reference("setA/sort") and w1.meta["ref_key"] == "setA/sort"
        assert rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)["n_read"] == 0
        # no temporary file of the cache stays behind
        assert not [f for f in os.listdir(cache) if "tmp" in f]
        # R3: the same bytes written again later: same size, another write time
        t = os.stat(dat).st_mtime_ns
        os.utime(dat, ns=(t, t + 5 * 10 ** 9))
        assert rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)["n_read"] == 5
        assert rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)["n_read"] == 0
        # R8: reference.npz cut short by a stopped run
        npz = os.path.join(cache, "reference.npz")
        size = os.path.getsize(npz)
        with open(npz, "r+b") as f:
            f.truncate(size // 2)
        n_said = len(said)
        r = rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)
        assert any("reading the reference" in s for s in said[n_said:])
        # the rebuilt reference is the same one: every mean is kept
        assert r["n_read"] == 0 and os.path.getsize(npz) == size
        # R1: the pointer now names another reference with the same ids and spike counts
        ref_c = os.path.join(d, "setC", "sort")
        shutil.copytree(ref_folder, ref_c)
        with open(os.path.join(cm, "reference.json"), "w") as f:
            json.dump({"reference": ref_c, "order": "depth"}, f)
        # before `waves` is run again, the file on disk is the old reference's
        assert not rawmean.Waves.load(cache).from_reference(rawmean._ref_key(ref_c))
        assert rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)["n_read"] == 5
        assert rawmean.Waves.load(cache).from_reference(rawmean._ref_key(ref_c))


def test_bounds_without_trace():
    """R4: the amplitude scale phy fixes at the first plot of a waveform view does not count the white trace."""
    from phylib.utils import Bunch
    rng = np.random.RandomState(8)
    pos = np.array([[c, 15.0 * r] for r in range(10) for c in (0.0, 32.0)])
    ch = np.arange(4, 12)
    # the reference unit is ten times larger than the unit of the open set
    wR = (rng.normal(0, 1, (NSW, 8)) * 1000).astype(np.float32)
    mt = _FakeMatcher(pos, rawmean.Waves([43], [500], [100], ch[None], wR[None]), shift_um=0.0, best=43)
    own = Bunch(data=rng.normal(0, 1, (5, NSW, 8)) * 100, channel_ids=ch, channel_positions=pos[ch], offset=0,
                n_clu=1)

    class _View(object):
        waveforms_type = 'mean_waveforms'
        cluster_ids = [37]

        def get_clusters_data(self):
            return [own]

        def _get_data_bounds(self, bunchs):
            # as phy.cluster.views.waveform.WaveformView._get_data_bounds
            big = max(float(np.abs(b.data).max()) for b in bunchs)
            return [-1, -big, +1, big]

    view = _View()
    alone = view._get_data_bounds([own])
    state = dict(on=True)
    cmv.wrap_waveform_view(view, mt, state)
    bunchs = view.get_clusters_data()
    assert len(bunchs) == 2 and bunchs[1].get('cd_partner') and not own.get('cd_partner')
    assert float(np.abs(bunchs[1].data).max()) > 2 * alone[3]
    # with the trace drawn, the scale is the one of phy alone
    assert view._get_data_bounds(bunchs) == alone
    # trace off: phy's list as it is
    state['on'] = False
    assert view.get_clusters_data() == [own] and view._get_data_bounds([own]) == alone


def test_labels_sorted_as_16_bit():
    """Labels below 65,536 are sorted as 16-bit numbers (ten times faster on a full set); the picks are those of
    the plain sort, which larger labels still take, and they are the evenly spread spikes of each cluster."""
    rng = np.random.RandomState(9)
    st = np.sort(rng.randint(0, 10 ** 7, 40000)).astype(np.uint64)
    sc = rng.randint(0, 30, 40000).astype(np.int32)
    sc[:5] = 44
    ids = np.array([0, 7, 29, 44, 51])
    small = rawmean.sample_spikes(st, sc, ids, n_max=60)
    # the same spikes under labels that do not fit 16 bits
    large = rawmean.sample_spikes(st, sc + 70000, ids + 70000, n_max=60)
    assert np.array_equal(small, large)
    assert (small[3] >= 0).sum() == 5 and np.all(small[4] == -1) and np.all(small[:3] >= 0)
    for k, c in enumerate(ids[:3]):
        mine = st[sc == c].astype(np.int64)
        want = mine[np.unique(np.round(np.linspace(0, len(mine) - 1, 60)).astype(np.int64))]
        assert np.array_equal(small[k, :len(want)], want)


def test_what_a_new_build_would_read():
    """n_stale: the reference clusters without a current entry in the file. It is what makes the plugin build at
    the start of phy, so a file that build() has just written must give 0."""
    rng = np.random.RandomState(10)
    ch = np.array([[4, 5, 6], [10, 11, 12], [20, 21, 22]])
    w = rawmean.Waves([3, 7, 9], [100, 50, 20], [100, 50, 0], ch, rng.normal(0, 1, (3, NSW, 3)))
    # nothing changed. Cluster 9 has an entry without a mean (its spikes lie at the ends of the binary): reading
    # it again would change nothing, so it does not count. Counts may come as floats from the reference cache.
    assert w.mark_current([3, 7, 9], [100.0, 50.0, 20.0], [4, 10, 20]) == (2, 3) and w.n_stale == 0
    # 7 was merged away and came back as 12
    assert w.mark_current([3, 9, 12], [100, 20, 70], [4, 20, 10]) == (1, 3) and w.n_stale == 1
    # same id and count for 7, but another peak channel: a re-sort in the same folder
    assert w.mark_current([3, 7, 9], [100, 50, 20], [4, 30, 20]) == (1, 3) and w.n_stale == 1
    # the peak channel comes first even if another channel were listed at the same place
    pos = np.array([[c, 15.0 * r] for r in range(6) for c in (0.0, 32.0)])
    pos[3] = pos[5]
    assert rawmean.nearest_channels(pos, [5, 3], 4)[:, 0].tolist() == [5, 3]


def test_cannot_build():
    """A reason the user can act on is one exception type: the command prints it, phy logs it and goes on."""
    rng = np.random.RandomState(11)
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "raw.bin")
        ref_folder = os.path.join(d, "setA", "sort")
        _fake_sort(ref_folder, rng, dat)
        open_folder = os.path.join(d, "setB")
        cm = os.path.join(open_folder, "concat_match")
        os.makedirs(cm)

        def reason():
            try:
                rawmean.build(open_folder, log=lambda s: None)
            except rawmean.CannotBuild as e:
                return str(e)
            return ""

        assert "no reference set" in reason()
        with open(os.path.join(cm, "reference.json"), "w") as f:
            json.dump({"reference": os.path.join(d, "unplugged", "sort")}, f)
        assert "not reachable" in reason()
        with open(os.path.join(cm, "reference.json"), "w") as f:
            json.dump({"reference": ref_folder}, f)
        # the binary named in the reference's params.py is not there
        assert "raw binary of the reference not found" in reason()
        # nothing was written before the stop
        assert os.listdir(cm) == ["reference.json"]
        # the command line gives the same reason, without a traceback
        from phy.am_match import __main__ as cli
        try:
            cli.main(["waves", open_folder])
            raise AssertionError("the command went on without a binary")
        except SystemExit as e:
            assert "raw binary of the reference not found" in str(e)


def test_build_at_start():
    """The plugin builds the mean file at the start of phy when it is missing, lacks changed clusters or belongs
    to another reference; a start with a complete file builds nothing; a build that cannot run is one log line."""
    import shutil
    import logging
    from phy.am_match import api
    from phy.am_plugins import ConcatenateDays as cd
    rng = np.random.RandomState(12)
    said = []

    class _Keep(logging.Handler):
        def emit(self, record):
            said.append(record.getMessage())

    class _Controller(object):
        def __init__(self, folder):
            self.dir_path = folder

    log = logging.getLogger('phy')
    keep = _Keep()
    level = log.level
    log.addHandler(keep)
    log.setLevel(logging.INFO)
    try:
        with tempfile.TemporaryDirectory() as d:
            dat = os.path.join(d, "raw.bin")
            x = _fake_binary(dat, rng)
            ref_folder = os.path.join(d, "setA", "sort")
            pos, chmap, st, sc = _fake_sort(ref_folder, rng, dat)
            open_folder = os.path.join(d, "setB")
            cm = os.path.join(open_folder, "concat_match")
            cache = os.path.join(cm, "ref_cache")
            path = os.path.join(cache, rawmean.FILE_NAME)
            os.makedirs(cm)

            def start(folder, auto=True):
                """One start of phy as far as the means go: the reference as _Matcher.build() gets it (from the
                cache when it is current), then load_waves(). Returns the matcher and the lines it logged."""
                with open(os.path.join(cm, "reference.json"), "w") as f:
                    json.dump({"reference": folder, "order": "depth"}, f)
                m = cd._Matcher(_Controller(open_folder), cm, folder, "depth", auto)
                ref = api.Reference.load(cache) if api.Reference.cache_exists(cache) else None
                if ref is None or cd.ref_key(ref.folder or "") != m.ref_key or ref.is_stale(folder):
                    ref = api.Reference.from_folder(folder, cache)
                    ref.save(cache)
                n = len(said)
                m.load_waves(cache, ref)
                assert not m._warned, said[n:]
                return m, said[n:]

            # switched off in reference.json: nothing is built, the command is named
            m, lines = start(ref_folder, auto=False)
            assert m.waves is None and not os.path.exists(path)
            assert any("phy.am_match waves" in s for s in lines)
            # first start: every cluster is read, and the file equals what phy would compute
            m, lines = start(ref_folder)
            assert m.waves is not None and m.waves_count == (5, 5) and m.waves.n_stale == 0
            assert any("5 to read" in s for s in lines) and "waves_build" in m.timing
            first = rawmean.Waves.load(cache)
            samples = rawmean.sample_spikes(st, sc, first.ids, rawmean.N_SPIKES)
            want, n_want = _phylib_mean(x, chmap, samples, first.ch)
            assert np.array_equal(first.n_used, n_want) and np.allclose(first.wave, want, atol=1e-3)
            # second start: the file is complete, so it is neither built nor written again
            written = os.stat(path).st_mtime_ns
            m, lines = start(ref_folder)
            assert m.waves_count == (5, 5) and "waves_build" not in m.timing
            assert not any("to read" in s for s in lines) and os.stat(path).st_mtime_ns == written
            # the reference is curated further: cluster 4 loses half its spikes to a new cluster 5
            sc2 = sc.copy()
            sc2[np.nonzero(sc == 4)[0][::2]] = 5
            np.save(os.path.join(ref_folder, "spike_clusters.npy"), sc2)
            m, lines = start(ref_folder)
            assert m.waves_count == (6, 6) and m.waves.n_stale == 0
            assert any("2 of the 6 clusters of set 1 changed" in s for s in lines)
            assert any("4 kept from the last run, 2 to read" in s for s in lines)
            assert np.array_equal(rawmean.Waves.load(cache).wave[:4], first.wave[:4])
            # curated further again, and the raw binary is not there (its disk is unplugged): one line, no error,
            # and the means of the unchanged clusters stay in use
            sc3 = sc2.copy()
            sc3[np.nonzero(sc2 == 3)[0][::2]] = 6
            np.save(os.path.join(ref_folder, "spike_clusters.npy"), sc3)
            os.rename(dat, dat + ".away")
            m, lines = start(ref_folder)
            assert any("not built" in s and "raw binary of the reference not found" in s for s in lines)
            assert m.waves_count == (5, 7) and m.waves.get(0) is not None and m.waves.get(3) is None
            os.rename(dat + ".away", dat)
            # the reference folder itself is not reachable: phy matches from the cache and builds nothing
            m = cd._Matcher(_Controller(open_folder), cm, ref_folder, "depth")
            m.ref_from_cache_only = True
            n = len(said)
            m.load_waves(cache, api.Reference.load(cache))
            assert any("not reachable" in s for s in said[n:]) and m.waves_count == (5, 7) and not m._warned
            # the pointer names another reference: the file of the first one is not used, a new one is built
            ref_c = os.path.join(d, "setC", "sort")
            shutil.copytree(ref_folder, ref_c)
            m, lines = start(ref_c)
            assert any("built for another set 1" in s for s in lines)
            assert any("7 to read" in s for s in lines)
            assert m.waves.from_reference(m.ref_key) and m.waves_count == (7, 7)
            # the reference folder was only read
            assert "concat_match" not in os.listdir(ref_folder) and len(os.listdir(ref_folder)) == 14
    finally:
        log.removeHandler(keep)
        log.setLevel(level)


def test_cache_writes_are_moved_into_place():
    """R8, the writing side: a write of the reference cache that stops before its end leaves the file that was
    there as it was. With a write in place, the old file would be half overwritten."""
    from phy.am_match import api
    rng = np.random.RandomState(13)
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "raw.bin")
        ref_folder = os.path.join(d, "setA", "sort")
        _fake_sort(ref_folder, rng, dat)
        cache = os.path.join(d, "open", "concat_match", "ref_cache")
        ref = api.Reference.from_folder(ref_folder, cache)
        ref.save(cache)
        watched = [os.path.join(cache, "reference.npz"), os.path.join(cache, "reference.json"),
                   os.path.join(cache, "snapshot", "spike_clusters.npy")]

        def content():
            out = []
            for p in watched:
                with open(p, "rb") as f:
                    out.append(f.read())
            return out

        before = content()
        # the reference changes, then each of the two writers is stopped at its last step
        sc = np.load(os.path.join(ref_folder, "spike_clusters.npy"))
        sc[:10] = 7
        np.save(os.path.join(ref_folder, "spike_clusters.npy"), sc)
        real = os.replace

        def stopped(src, dst):
            raise OSError("stopped before the move")

        os.replace = stopped
        try:
            for write in (lambda: api.Reference.from_folder(ref_folder, cache), lambda: ref.save(cache)):
                try:
                    write()
                    raise AssertionError("this write does not go through os.replace")
                except OSError:
                    pass
        finally:
            os.replace = real
        assert content() == before
        assert api.Reference.load(cache) is not None


def test_template_trace_off_the_probe():
    """Templates type: a channel of the view that, moved by the shift, falls off the reference probe is left out
    of the white trace (no flat line), as in the two raw types."""
    from phylib.utils import Bunch
    rng = np.random.RandomState(14)
    pos = np.array([[c, 15.0 * r] for r in range(10) for c in (0.0, 32.0)])
    wR = rng.normal(0, 1, (NSW, 20))
    wL = rng.normal(0, 1, (NSW, 20))
    # the open set sits 30 um (2 rows) above the reference: view channel c shows reference channel c - 4
    mt = _FakeMatcher(pos, None, shift_um=30.0, best=43)
    mt.match.ref.desc = dict(ids=np.array([43]), wave=wR[None])
    mt.match.live.desc = dict(wave=wL[None], peak=np.array([4]))
    view_ch = np.arange(8)
    # the view draws the same template three times larger than the match stores it
    bunch = Bunch(data=wL[None][:, :, view_ch] * 3.0, channel_ids=view_ch, channel_positions=pos[view_ch],
                  masks=np.ones((1, 8)))
    bunch.channel_labels = ['L%d' % c for c in view_ch]
    rb = cmv.partner_bunch(mt, bunch, 37)
    # view channels 0 to 3 would show rows -2 and -1 of the reference probe
    assert list(rb.channel_ids) == [4, 5, 6, 7] and rb.data.shape == (1, NSW, 4)
    assert np.array_equal(rb.channel_positions, pos[4:8]) and rb.masks.shape == (1, 4)
    assert rb.channel_labels == ['L4', 'L5', 'L6', 'L7'] and abs(rb.factor - 3.0) < 1e-9
    src = np.arange(NSW) - rb.lag
    ok = (src >= 0) & (src < NSW)
    for jj, c in enumerate([4, 5, 6, 7]):
        assert np.allclose(rb.data[0, ok, jj], wR[src[ok], c - 4] * rb.factor)
    # phy's own Bunch is not changed
    assert list(bunch.channel_ids) == list(view_ch) and len(bunch.channel_labels) == 8
    # with every channel on the reference probe, the trace has the view's channels as before
    mt._row['shift_um'] = 0.0
    rb0 = cmv.partner_bunch(mt, bunch, 37)
    assert list(rb0.channel_ids) == list(view_ch) and rb0.data.shape == (1, NSW, 8)


def test_mean_file_that_cannot_be_read():
    """A mean file filled with zeros or cut short (the PC stopped while it was written) counts as not built:
    load() gives None, and the next build writes a whole file again instead of stopping."""
    rng = np.random.RandomState(15)
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "raw.bin")
        _fake_binary(dat, rng)
        ref_folder = os.path.join(d, "setA", "sort")
        _fake_sort(ref_folder, rng, dat)
        open_folder = os.path.join(d, "setB")
        cm = os.path.join(open_folder, "concat_match")
        cache = os.path.join(cm, "ref_cache")
        os.makedirs(cm)
        with open(os.path.join(cm, "reference.json"), "w") as f:
            json.dump({"reference": ref_folder, "order": "depth"}, f)
        said = []
        assert rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)["n_read"] == 5
        path = os.path.join(cache, rawmean.FILE_NAME)
        with open(path, "rb") as f:
            whole = f.read()
        w1 = rawmean.Waves.load(cache)
        for bad in (b"\x00" * len(whole), whole[: len(whole) // 2], b""):
            with open(path, "wb") as f:
                f.write(bad)
            assert rawmean.Waves.load(cache) is None
            # the build reads every cluster again and leaves a file that can be read, with the same means
            assert rawmean.build(open_folder, n_spikes=40, n_channels=8, log=said.append)["n_read"] == 5
            w2 = rawmean.Waves.load(cache)
            assert w2 is not None and np.array_equal(w2.ids, w1.ids) and np.allclose(w2.wave, w1.wave)
            assert not [f for f in os.listdir(cache) if "tmp" in f]


if __name__ == "__main__":
    for f in (test_sample_spikes, test_mean_equals_phylib, test_waves_file, test_build_and_reuse,
              test_partner_bunch_raw, test_waves_belong_to_reference, test_stale_label_copies, test_build_guards,
              test_bounds_without_trace, test_labels_sorted_as_16_bit, test_what_a_new_build_would_read,
              test_cannot_build, test_build_at_start, test_cache_writes_are_moved_into_place,
              test_template_trace_off_the_probe, test_mean_file_that_cannot_be_read):
        f()
        print("PASS", f.__name__)
