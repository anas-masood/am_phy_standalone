"""Mean raw waveform of every cluster of a curated sort, read once from its raw binary.

Why this exists
---------------
phy's waveform view shows templates, raw spikes or the mean of raw spikes. To draw the reference unit over the
selected cluster in the two raw modes, the plugin needs the reference unit's mean raw waveform. Reading a second
raw binary while curating would cost time at every selection, so the means are built once and phy only looks them
up in <open sort folder>/concat_match/ref_cache/mean_waves.npz.

Who builds them: the ConcatenateDays plugin, at the start of phy, when the file is missing, belongs to another
reference, or lacks clusters of the reference that changed since (about 2 minutes for a set of 1,000 clusters the
first time, then only the changed clusters, a few seconds). The same can be done ahead of time, so that no start
waits:

    python -m phy.am_match waves <open sort folder>

How a snippet is cut
--------------------
Exactly as phylib cuts it for the open set (phylib.io.traces._extract_waveforms and TemplateModel.get_waveforms):
samples [t - n // 2, t + n - n // 2) around the spike sample t, with n = the number of samples of a template, then
the median of each channel over the snippet is removed. No filter is applied here. phy's raw data filter is
linear, so the mean of the filtered snippets equals the filtered mean: the plugin applies the filter chosen in phy
to the stored mean when it draws, and the trace follows that choice.

The binary is read through a plain read-only file handle: never np.memmap, never written.

Data structures
---------------
mean_waves.npz
    ids     (n,)                  cluster ids of the reference, ascending
    nsp     (n,)                  spike count of each cluster when its mean was built. A different count in the
                                  reference cache means the cluster changed since: its mean is not used
    n_used  (n,)                  spikes that went into the mean (0 = no mean)
    ch      (n, n_ch)             channel ids (rows of channel_positions.npy), the peak channel first, then by
                                  distance from it
    wave    (n, n_samples, n_ch)  float32, in the units of the binary
    meta    json text             binary path and size, spikes asked for per cluster, date
"""
import os
import json
import time
import numpy as np

# phy's own mean waveform is the mean of 100 spikes (WaveformMixin.n_spikes_waveforms)
N_SPIKES = 100
# nearest channels kept per cluster: 20 rows of a two-column shank, more than the waveform view shows
N_CHANNELS = 40
FILE_NAME = "mean_waves.npz"


class CannotBuild(Exception):
    """The means cannot be built, for a reason the user can read (no pointer, no raw binary, several raw files).
    The command line prints the message and stops; phy logs it and goes on without the raw trace."""


def read_params(folder):
    """params.py of a sort folder as a dict; dat_path as a list of absolute paths."""
    path = os.path.join(folder, "params.py")
    with open(path) as f:
        text = f.read()
    params = {}
    # params.py is plain Python written by the sorter; phylib executes it in the same way
    exec(compile(text, path, "exec"), {}, params)
    dat = params.get("dat_path") or []
    if isinstance(dat, str):
        dat = [dat]
    out = []
    for p in dat:
        p = str(p)
        # a relative path is relative to the sort folder, as in phylib
        if not os.path.isabs(p):
            p = os.path.join(folder, p)
        out.append(os.path.normpath(p))
    params["dat_path"] = out
    return params


def sample_spikes(spike_times, spike_clusters, ids, n_max=N_SPIKES):
    """Up to n_max spike samples per cluster, evenly spread over the cluster's spikes, so over every session of a
    concat set. Returns (n_ids, n_max) int64, -1 where a cluster has fewer spikes."""
    st = np.asarray(spike_times).ravel()
    sc = np.asarray(spike_clusters).ravel()
    ids = np.asarray(ids, dtype=np.int64)
    out = np.full((len(ids), n_max), -1, dtype=np.int64)
    if len(ids) == 0 or len(sc) == 0:
        return out
    # one stable sort of all labels: file order is kept inside a cluster. Labels below 65,536 are sorted as 16-bit
    # numbers, for which numpy has a radix sort: 3 s instead of 32 s on 58 million spikes, the same order
    key = sc.astype(np.uint16) if int(sc.min()) >= 0 and int(sc.max()) < 2 ** 16 else sc
    order = np.argsort(key, kind="stable")
    cnt = np.bincount(sc)
    start = np.concatenate([[0], np.cumsum(cnt)])
    for k, c in enumerate(ids):
        n = int(cnt[c]) if c < len(cnt) else 0
        if n == 0:
            continue
        pick = np.unique(np.round(np.linspace(0, n - 1, min(n_max, n))).astype(np.int64))
        idx = order[start[c] + pick]
        out[k, :len(idx)] = st[idx].astype(np.int64)
    return out


def nearest_channels(pos, peak, n_ch=N_CHANNELS):
    """For each peak channel, the n_ch nearest channels: the peak itself first, then by distance."""
    pos = np.asarray(pos, dtype=np.float64)
    peak = np.asarray(peak, dtype=np.int64)
    n_ch = min(int(n_ch), len(pos))
    d = np.sqrt(((pos[None, :, :] - pos[peak][:, None, :]) ** 2).sum(2))
    # the peak channel is first by construction, also if another channel were listed at the same place:
    # mark_current() reads the first stored channel as the peak the mean was built around
    d[np.arange(len(peak)), peak] = -1.0
    return np.argsort(d, axis=1, kind="stable")[:, :n_ch]


def mean_waveforms(dat_path, n_channels_dat, dtype, offset, chmap, samples, chans, n_samples, progress=None):
    """Mean raw snippet of each cluster on its own channels.

    samples (n, k): spike samples, -1 = none. chans (n, n_ch): channel ids. chmap: the column of each channel id
    in the binary (channel_map.npy). Returns wave (n, n_samples, n_ch) float32 and n_used (n,)."""
    dtype = np.dtype(dtype)
    row_bytes = int(n_channels_dat) * dtype.itemsize
    n_file = (os.path.getsize(dat_path) - int(offset)) // row_bytes
    cols = np.asarray(chmap).ravel()[np.asarray(chans)]
    n, k = samples.shape
    total = np.zeros((n, int(n_samples), chans.shape[1]), dtype=np.float64)
    n_used = np.zeros(n, dtype=np.int64)
    before = int(n_samples) // 2
    unit = np.repeat(np.arange(n), k)
    flat = samples.ravel()
    keep = flat >= 0
    unit = unit[keep]
    flat = flat[keep]
    # read in file order: fewer long seeks
    order = np.argsort(flat, kind="stable")
    n_bytes = int(n_samples) * row_bytes
    t_last = time.perf_counter()
    with open(dat_path, "rb") as f:
        for done, j in enumerate(order):
            t0 = int(flat[j]) - before
            # a snippet that would run over an end of the file is left out (phylib pads it with zeros)
            if t0 < 0 or t0 + int(n_samples) > n_file:
                continue
            f.seek(int(offset) + t0 * row_bytes)
            buf = f.read(n_bytes)
            if len(buf) != n_bytes:
                continue
            u = unit[j]
            snip = np.frombuffer(buf, dtype=dtype).reshape(int(n_samples), int(n_channels_dat))
            snip = snip[:, cols[u]].astype(np.float64)
            # phylib removes the median of each channel over the snippet (TemplateModel.get_waveforms)
            snip -= np.median(snip, axis=0)
            total[u] += snip
            n_used[u] += 1
            if progress is not None and time.perf_counter() - t_last > 5.0:
                t_last = time.perf_counter()
                progress(done + 1, len(order))
    wave = total / np.maximum(n_used, 1)[:, None, None]
    return wave.astype(np.float32), n_used


class Waves(object):
    """The stored means, looked up by reference cluster id."""

    def __init__(self, ids, nsp, n_used, ch, wave, meta=None):
        self.ids = np.asarray(ids, dtype=np.int64)
        self.nsp = np.asarray(nsp, dtype=np.int64)
        self.n_used = np.asarray(n_used, dtype=np.int64)
        self.ch = np.asarray(ch, dtype=np.int64)
        self.wave = np.asarray(wave, dtype=np.float32)
        self.meta = meta or {}
        self._index = {int(c): k for k, c in enumerate(self.ids)}
        self.usable = self.n_used > 0
        # set by mark_current: clusters of the reference a new run of build() would read
        self.n_stale = 0

    def from_reference(self, key):
        """True when this file was built for the reference with this key (the last two parts of its path, see
        _ref_key). Inside one reference an equal id and spike count means the same spikes; between two references
        it can be chance, so a file of another reference is never used."""
        return _ref_key(self.meta.get("reference", "")) == key

    def mark_current(self, ref_ids, ref_nsp, ref_peak=None):
        """Use only the means of clusters whose spike count is still the one of the reference: phy never reuses an
        id, so an equal id and count means the same spikes. Returns (usable, clusters in the reference).

        ref_peak: the peak channel of each reference cluster. The first stored channel of a mean is the peak
        channel it was built around; a mean built around another channel belongs to another sort of that folder."""
        # counts are rounded as build() rounds them when it stores them: what it has just built is current here
        now = {int(c): int(round(float(n))) for c, n in zip(ref_ids, ref_nsp)}
        same = np.array([now.get(int(c), -1) == int(n) for c, n in zip(self.ids, self.nsp)], dtype=bool)
        if ref_peak is not None:
            peak = {int(c): int(p) for c, p in zip(ref_ids, ref_peak)}
            same &= np.array([peak.get(int(c), -1) == int(ch[0]) for c, ch in zip(self.ids, self.ch)], dtype=bool)
        self.usable = same & (self.n_used > 0)
        # reference clusters this file has no current entry for (new, or changed since the file was built): the
        # ones a new run of build() would read. A cluster whose spikes all lie at the ends of the binary has a
        # current entry without a mean, and is not counted: reading it again would change nothing.
        self.n_stale = sum(1 for c in now if not (c in self._index and same[self._index[c]]))
        return int(self.usable.sum()), len(now)

    def get(self, rid):
        """(wave (n_samples, n_ch), channel ids (n_ch,)) of a reference cluster, or None."""
        k = self._index.get(int(rid))
        if k is None or not self.usable[k]:
            return None
        return self.wave[k], self.ch[k]

    def save(self, cache_dir):
        os.makedirs(cache_dir, exist_ok=True)
        path = os.path.join(cache_dir, FILE_NAME)
        # written next to its place, then moved: a stop in the middle never leaves half a file
        tmp = path + ".tmp.npz"
        np.savez(tmp, ids=self.ids, nsp=self.nsp, n_used=self.n_used, ch=self.ch, wave=self.wave,
                 meta=np.array(json.dumps(self.meta)))
        os.replace(tmp, path)
        return path

    @classmethod
    def load(cls, cache_dir):
        """The stored means, or None when they were never built or the file cannot be read (cut short or filled
        with zeros by a stop of the PC). None means "build them": the build then writes a whole new file in place
        of the damaged one, as for the two other caches."""
        path = os.path.join(cache_dir, FILE_NAME)
        if not os.path.exists(path):
            return None
        try:
            with np.load(path) as z:
                meta = json.loads(str(z["meta"])) if "meta" in z.files else {}
                return cls(z["ids"], z["nsp"], z["n_used"], z["ch"], z["wave"], meta)
        except Exception:
            return None


def _ref_key(path):
    """The last two parts of a reference path: the same rule as ref_key of the ConcatenateDays plugin."""
    parts = os.path.normpath(str(path)).replace("\\", "/").rstrip("/").split("/")
    return "/".join(parts[-2:])


def build(open_folder, n_spikes=N_SPIKES, n_channels=N_CHANNELS, log=print):
    """Build or complete <open_folder>/concat_match/ref_cache/mean_waves.npz from the reference's raw binary.
    Means of clusters that did not change since the last run are kept. Returns a dict of what was done."""
    from . import api
    t_start = time.perf_counter()
    cm_dir = os.path.join(open_folder, "concat_match")
    ref_json = os.path.join(cm_dir, "reference.json")
    if not os.path.exists(ref_json):
        raise CannotBuild("no reference set for this folder (python -m phy.am_match reference first): " + ref_json)
    with open(ref_json) as f:
        ref_folder = os.path.abspath(json.load(f)["reference"])
    if not os.path.exists(os.path.join(ref_folder, "params.py")):
        raise CannotBuild("reference folder not reachable: " + ref_folder)
    params = read_params(ref_folder)
    dat = params["dat_path"]
    if len(dat) != 1:
        raise CannotBuild("the reference names %d raw files in params.py; one file is handled" % len(dat))
    dat_path = dat[0]
    if not os.path.exists(dat_path):
        raise CannotBuild("raw binary of the reference not found: " + dat_path)
    ref_cache = os.path.join(cm_dir, "ref_cache")

    # the reference cache, as the plugin builds it at its first start; built here, that start no longer waits
    ref = None
    if api.Reference.cache_exists(ref_cache):
        try:
            ref = api.Reference.load(ref_cache)
        except Exception:
            # a cache file cut short by a stopped run: built again below
            ref = None
        if ref is not None and _ref_key(ref.folder or "") != _ref_key(ref_folder):
            ref = None
        if ref is not None and ref.is_stale(ref_folder):
            # as the plugin does at the start of phy: what the cluster ids of set 1 became is written down before
            # the build below replaces the copy of its old spike_clusters.npy (the links follow that map)
            from . import rekey
            rekey.keep_changes(ref_folder, ref_cache, (ref.mtimes or {}).get("spike_clusters.npy"))
            ref = None
    if ref is None:
        log("reading the reference (labels changed or first time) ...")
        ref = api.Reference.from_folder(ref_folder, ref_cache)
        ref.save(ref_cache)
        st = ref.arrays["spike_times"]
        sc = ref.arrays["spike_clusters"]
        chmap = ref.arrays["chmap"]
    else:
        st = np.load(os.path.join(ref_folder, "spike_times.npy")).ravel()
        # the copy the cached labels and counts were made from, not the file phy may have rewritten since
        sc = np.load(os.path.join(ref_cache, "snapshot", "spike_clusters.npy")).ravel()
        chmap = np.load(os.path.join(ref_folder, "channel_map.npy")).ravel()
    ids = np.asarray(ref.desc["ids"], dtype=np.int64)
    nsp = np.round(np.asarray(ref.desc["nsp"])).astype(np.int64)
    n_samples = int(ref.desc["wave"].shape[1])
    chans = nearest_channels(ref.pos, ref.desc["peak"], n_channels)
    wave = np.zeros((len(ids), n_samples, chans.shape[1]), dtype=np.float32)
    n_used = np.zeros(len(ids), dtype=np.int64)
    todo = np.ones(len(ids), dtype=bool)

    # what a kept mean must share with this run. The full path is left out: the drive letter of the disk may
    # change. The reference is named by its key, so the means of another reference are never kept. The binary is
    # named by its size and its write time, so a binary that was made again is read again. A file written before
    # these two entries existed has neither, and is read again once.
    settings = dict(dat_bytes=int(os.path.getsize(dat_path)), dat_mtime_ns=int(os.stat(dat_path).st_mtime_ns),
                    ref_key=_ref_key(ref_folder), n_spikes=int(n_spikes),
                    n_channels=int(chans.shape[1]), n_samples=n_samples)
    old = Waves.load(ref_cache)
    if old is not None and all(old.meta.get(k) == v for k, v in settings.items()):
        for k, c in enumerate(ids):
            j = old._index.get(int(c))
            # same id and same spike count = same spikes: the mean is still right
            if j is not None and old.nsp[j] == nsp[k] and old.n_used[j] > 0 and np.array_equal(old.ch[j], chans[k]):
                wave[k] = old.wave[j]
                n_used[k] = old.n_used[j]
                todo[k] = False
    n_todo = int(todo.sum())
    log("%d clusters in the reference, %d kept from the last run, %d to read from %s" % (
        len(ids), len(ids) - n_todo, n_todo, dat_path))
    t_pick = time.perf_counter()
    # the reading time and its "time left" count the reading only, not the picking of the spikes before it
    t_read = t_pick
    if n_todo:
        samples = sample_spikes(st, sc, ids[todo], n_spikes)
        t_read = time.perf_counter()
        log("  spikes picked in %.1f s" % (t_read - t_pick))

        def progress(done, total):
            dt = time.perf_counter() - t_read
            log("  %d of %d spikes read, %.0f s, about %.0f s left" % (done, total, dt, dt * (total - done) / done))

        w, nu = mean_waveforms(dat_path, params["n_channels_dat"], params["dtype"], params.get("offset", 0), chmap,
                               samples, chans[todo], n_samples, progress=progress)
        wave[todo] = w
        n_used[todo] = nu
    read_s = time.perf_counter() - t_read
    meta = dict(settings)
    meta["dat_path"] = dat_path
    meta["reference"] = ref_folder
    meta["built"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path = Waves(ids, nsp, n_used, chans, wave, meta).save(ref_cache)
    out = dict(path=path, n_clusters=len(ids), n_read=n_todo, n_without_mean=int((n_used == 0).sum()),
               read_s=read_s, total_s=time.perf_counter() - t_start, file_bytes=int(os.path.getsize(path)))
    log("wrote %s (%.1f MB): %d clusters, %d without a mean, reading %.0f s, in all %.0f s" % (
        path, out["file_bytes"] / 2.0 ** 20, out["n_clusters"], out["n_without_mean"], read_s, out["total_s"]))
    return out
