"""Per-cluster descriptors from arrays: waveform, position, spread, counts, rates, per-session numbers, ACG.

All functions take arrays and an optional subset of cluster ids, so a plugin can recompute a few clusters
after a split or merge."""
import numpy as np

from . import FS

ACG_BINS = 100       # 1 ms bins, 0-100 ms
ACG_MAX_SPIKES = 50000  # per cluster; a random subset keeps the ACG shape (phy subsamples too)
ACG_MIN_PAIRS = 300  # below this many spike pairs in 0-100 ms the ACG is treated as uninformative


def unwhiten(templates, winv):
    """Kilosort templates are whitened; multiply each by the inverse whitening matrix."""
    nt, ns, nch = templates.shape
    out = templates.astype(np.float32).reshape(-1, nch) @ winv.astype(np.float32)
    return out.reshape(nt, ns, nch)


def _select(spike_clusters, cluster_ids):
    """Spike mask and the sorted ids to describe."""
    if cluster_ids is None:
        return None, np.unique(spike_clusters)
    ids = np.unique(np.asarray(cluster_ids))
    mask = np.isin(spike_clusters, ids)
    # ids without spikes (deleted by a merge or split) are not described
    return mask, np.unique(spike_clusters[mask])


def waveforms(spike_clusters, spike_templates, amplitudes, templates_unw, cluster_ids=None):
    """Spike-count-weighted mean of a cluster's unwhitened templates, times its mean amplitude.
    Returns ids, waveforms (ncl, ns, nch), n_spikes, mean amplitude, n_templates, main template."""
    mask, ids = _select(spike_clusters, cluster_ids)
    cl = spike_clusters if mask is None else spike_clusters[mask]
    tp = spike_templates if mask is None else spike_templates[mask]
    am = amplitudes if mask is None else amplitudes[mask]
    nt, ns, nch = templates_unw.shape
    cidx = np.searchsorted(ids, cl)
    ncl = len(ids)
    # one bincount over (cluster, template) keys instead of a loop over clusters
    cnt = np.bincount(cidx.astype(np.int64) * nt + tp, minlength=ncl * nt).reshape(ncl, nt).astype(np.float64)
    nsp = cnt.sum(1)
    amp_mean = np.bincount(cidx, weights=am.astype(np.float64), minlength=ncl) / np.maximum(nsp, 1)
    wts = cnt / np.maximum(nsp, 1)[:, None]
    wave = (wts @ templates_unw.reshape(nt, -1)).reshape(ncl, ns, nch) * amp_mean[:, None, None]
    return dict(ids=ids, wave=wave.astype(np.float32), nsp=nsp, amp_mean=amp_mean,
                ntempl=(cnt > 0).sum(1), main_t=cnt.argmax(1))


def position(wave, pos, radius=50.0):
    """Centre of mass of the peak-to-peak amplitude within `radius` of the peak channel; spread over channels
    above 20 % of the peak."""
    ptp = wave.max(1) - wave.min(1)
    peak = ptp.argmax(1)
    dist = np.sqrt(((pos[None, :, :] - pos[peak][:, None, :]) ** 2).sum(2))
    wts = ptp * (dist <= radius)
    wsum = np.maximum(wts.sum(1), 1e-12)
    cx = (wts * pos[None, :, 0]).sum(1) / wsum
    cy = (wts * pos[None, :, 1]).sum(1) / wsum
    dcom2 = (pos[None, :, 0] - cx[:, None]) ** 2 + (pos[None, :, 1] - cy[:, None]) ** 2
    big = ptp >= 0.2 * ptp.max(1, keepdims=True)
    spread = np.sqrt((ptp * big * dcom2).sum(1) / np.maximum((ptp * big).sum(1), 1e-12))
    return dict(ptp=ptp, peak=peak, cx=cx, cy=cy, spread=spread, ptp_max=ptp.max(1))


def per_session(spike_times, spike_clusters, amplitudes, sess_starts, t_end, cluster_ids=None, fs=FS):
    """Counts, rates and mean amplitudes per session (storage order). t_end = end of the recording (samples)."""
    mask, ids = _select(spike_clusters, cluster_ids)
    st = spike_times if mask is None else spike_times[mask]
    cl = spike_clusters if mask is None else spike_clusters[mask]
    am = amplitudes if mask is None else amplitudes[mask]
    ncl = len(ids)
    nses = len(sess_starts)
    cidx = np.searchsorted(ids, cl).astype(np.int64)
    sidx = np.searchsorted(sess_starts, st, side="right") - 1
    key = cidx * nses + sidx
    cnt = np.bincount(key, minlength=ncl * nses).reshape(ncl, nses)
    amp = np.bincount(key, weights=am.astype(np.float64), minlength=ncl * nses).reshape(ncl, nses)
    dur = np.diff(np.concatenate([sess_starts, [t_end]])) / fs
    with np.errstate(invalid="ignore", divide="ignore"):
        ampm = amp / cnt
    rate = cnt.sum(1) / (t_end / fs)
    return dict(ids=ids, s_cnt=cnt, s_rate=cnt / dur[None, :], s_amp=ampm, rate=rate)


def acg(spike_times, spike_clusters, cluster_ids=None, max_spikes=ACG_MAX_SPIKES, seed=0, fs=FS):
    """Auto-correlograms 0-100 ms in 1 ms bins, for all clusters at once.
    Spikes are sorted by (cluster, time); the k-th following spike is compared for every spike still active,
    and a spike drops out as soon as its k-th follower is beyond 100 ms or in another cluster.
    Returns ids, raw counts (ncl, 100), normalized shape (counts / mean count), number of pairs, and
    the refractory measure (mean of the first 2 bins / mean of bins 50-99)."""
    mask, ids = _select(spike_clusters, cluster_ids)
    st = spike_times if mask is None else spike_times[mask]
    cl = spike_clusters if mask is None else spike_clusters[mask]
    ncl = len(ids)
    cidx = np.searchsorted(ids, cl).astype(np.int64)
    # subset per cluster above max_spikes: keep a spike with probability max_spikes / n. The draw is a hash of the
    # spike time, not a random stream, so a cluster gets the same ACG whether computed alone or with all the others
    n = np.bincount(cidx, minlength=ncl)
    keep_p = np.minimum(1.0, max_spikes / np.maximum(n, 1).astype(np.float64))
    h = ((st.astype(np.int64) + seed) * 2654435761) & 0xFFFFFFFF
    keep = (h / 4294967296.0) < keep_p[cidx]
    st = st[keep].astype(np.int64)
    cidx = cidx[keep]
    order = np.lexsort((st, cidx))
    st = st[order]
    cidx = cidx[order]
    win = int(round(0.1 * fs))
    binw = win // ACG_BINS
    counts = np.zeros(ncl * ACG_BINS, np.int64)
    active = np.arange(len(st) - 1)
    k = 1
    while len(active):
        j = active + k
        ok = j < len(st)
        active = active[ok]
        j = j[ok]
        df = st[j] - st[active]
        m = (cidx[j] == cidx[active]) & (df < win)
        active = active[m]
        if not len(active):
            break
        counts += np.bincount(cidx[active] * ACG_BINS + df[m] // binw, minlength=ncl * ACG_BINS)
        k += 1
    counts = counts.reshape(ncl, ACG_BINS).astype(np.float64)
    npairs = counts.sum(1)
    norm = counts / np.maximum(counts.mean(1, keepdims=True), 1e-12)
    base = counts[:, 50:].mean(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        refr = np.where(base > 0, counts[:, :2].mean(1) / base, np.nan)
    return dict(ids=ids, acg_raw=counts, acg=norm, acg_pairs=npairs, acg_ok=npairs >= ACG_MIN_PAIRS, refractory=refr)


def describe(spike_times, spike_clusters, spike_templates, amplitudes, templates_unw, pos, sess_starts, t_end,
             cluster_ids=None, timing=None, fs=FS, spike_ids=None):
    """All descriptors for all clusters (or a subset), merged into one dict of per-cluster arrays.
    spike_ids: the indices of the subset's spikes when the caller already knows them (phy's spikes_per_cluster);
    they replace the scan of every spike."""
    import time
    t = time.perf_counter()
    if spike_ids is not None:
        # sorted so the slices keep time order, as the full scan would
        sid = np.sort(np.asarray(spike_ids, dtype=np.int64))
        spike_times = spike_times[sid]
        spike_clusters = spike_clusters[sid]
        spike_templates = spike_templates[sid]
        amplitudes = amplitudes[sid]
    elif cluster_ids is not None:
        # slice the spikes of the subset once; every step below then works on the small arrays
        mask = np.isin(spike_clusters, np.unique(np.asarray(cluster_ids)))
        spike_times = spike_times[mask]
        spike_clusters = spike_clusters[mask]
        spike_templates = spike_templates[mask]
        amplitudes = amplitudes[mask]
    if timing is not None:
        timing.append(("select", time.perf_counter() - t))
    t = time.perf_counter()
    d = waveforms(spike_clusters, spike_templates, amplitudes, templates_unw)
    if timing is not None:
        timing.append(("waveforms", time.perf_counter() - t))
    d.update(position(d["wave"], pos))
    t = time.perf_counter()
    d.update(per_session(spike_times, spike_clusters, amplitudes, sess_starts, t_end, None, fs))
    if timing is not None:
        timing.append(("per_session", time.perf_counter() - t))
    t = time.perf_counter()
    d.update(acg(spike_times, spike_clusters, None, fs=fs))
    if timing is not None:
        timing.append(("acg", time.perf_counter() - t))
    return d
