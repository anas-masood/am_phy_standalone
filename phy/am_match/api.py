"""Interface for a phy plugin: a curated Reference, a LiveSet built from arrays, and a Match between them.

numpy and scipy only. Arrays are always loaded fully (never np.memmap / mmap_mode).

Usage
-----
    from phy.am_match import api

    # the curated reference: built once, cached in a folder chosen by the caller
    cache = r"<open sort folder>\\concat_match\\ref_cache"
    if api.Reference.cache_exists(cache):
        ref = api.Reference.load(cache)
        if ref.is_stale():                      # its spike_clusters.npy or cluster_*.tsv changed on disk
            ref = api.Reference.from_folder(ref.folder, cache)
            ref.save(cache)
    else:
        ref = api.Reference.from_folder(r"<curated sort folder>", cache)
        ref.save(cache)

    # the open set, from the arrays phy already holds (spike times in samples)
    live = api.LiveSet(spike_times, spike_clusters, spike_templates, amplitudes, channel_positions,
                       session_starts, fs=30000., templates=templates, winv=whitening_mat_inv)
    m = api.Match(live, ref)                    # estimates the shift and the cut once
    row = m.live_row(cluster_id)                # best_ref_id, score, score_100, w, p, a, ref_group, ref_stars,
                                                # ref_comment, cls ('good' / 'noise' / 'unlabelled' / 'new' / 'out'),
                                                # top5, n_share, n_good5
    m.candidates(cluster_id)                    # the five best clusters of set 1 for a cluster of set 2
    m.ref_rows()                                # per good unit of set 1: its five best matches and its status

Words (2026-12-08). The user's words are: set 1 = the curated set (here: reference, `ref`, rows); set 2 = the set
phy has open (here: live, columns); a candidate = a cluster of set 1 that could be the same unit as a cluster of
set 2; a fixed candidate = a good unit of set 1; a match = a cluster of set 2 offered for, or linked to, a
candidate. The names in the code (ref, live, ref_id, live_id) and in the files (reference.json, ref_cache,
links.json) are the older ones and stay, so that caches and links written before remain valid.

    # after a split or merge: pass the new AND the deleted ids, with the new spike_clusters array
    m.update(added_ids + deleted_ids, spike_clusters=new_spike_clusters)

Rows = reference clusters, columns = live clusters in every matrix.
"""
import os
import json
import time
import numpy as np

from . import FS
from . import loading as ld
from . import descriptors as de
from . import shift as sh
from . import score as sc
from . import match as mt

# the shift is refined with these weights whatever weighting is used afterwards, so the shift does not depend on it
REFINE_WEIGHTS = (0.5, 0.25, 0.25)
DEFAULT_WEIGHTS = (0.4, 0.4, 0.2)
# a live cluster this far beyond the curated depth range of the reference is classed "out"
OUT_MARGIN_UM = 30.0
# a reference cluster with fewer spikes than this is never a partner, unless it is labelled good. Such a cluster is
# almost always a few outlier spikes cut from a unit and marked noise: it keeps the template and the place of the
# unit, has too few spikes for an ACG term, and is then scored on waveform and position alone, level with the unit
# or above it (2026-12-08: an open cluster showed "junk" by a 62-spike piece of a one-star unit, 0.9735 against
# 0.9709 for the unit). 300: in the first reference 18 of 261 clusters fall below, none of them good, and the
# smallest good unit has 1,854 spikes.
REF_MIN_SPIKES = 300
# A pair confirmed by hand counts as this many ordinary pairs in the vote on the shift (2026-12-11). An ordinary
# pair weighs at most 1, and most ordinary pairs of a vote are not the same unit; a confirmed pair is.
ANCHOR_WEIGHT = 3.0


def _watched_mtimes(folder):
    """Modification times of the files phy rewrites: spike_clusters.npy and every cluster_*.tsv, except the
    notes file the plugin itself adds to set 1 (loading.MATCH_COMMENT_FILE; it is not in the snapshot either)."""
    out = {}
    for f in os.listdir(folder):
        if f == ld.MATCH_COMMENT_FILE:
            continue
        if f == "spike_clusters.npy" or (f.startswith("cluster_") and f.endswith(".tsv")):
            out[f] = os.path.getmtime(os.path.join(folder, f))
    return out


def _subset(desc, keep):
    return {k: v[keep] for k, v in desc.items()}


def _concat(d1, d2):
    """Join two descriptor dicts and sort by id."""
    if len(d2["ids"]) == 0:
        return d1
    d = {k: np.concatenate([d1[k], d2[k]]) for k in d1}
    o = np.argsort(d["ids"], kind="stable")
    return _subset(d, o)


class Reference(object):
    """A curated sort: descriptors of every cluster, labels and stars, session names."""

    def __init__(self, desc, labels, pos, sess_names, folder=None, mtimes=None):
        self.desc = desc
        self.labels = labels
        self.pos = pos
        self.sess_names = list(sess_names)
        self.folder = folder
        self.mtimes = mtimes or {}

    @classmethod
    def from_folder(cls, folder, snapshot_dir):
        """Copy the phy-writable files into snapshot_dir (mtime checked), then read everything fully."""
        snap = ld.snapshot(folder, os.path.join(snapshot_dir, "snapshot"))
        x = ld.load_sort(folder, os.path.join(snapshot_dir, "snapshot"))
        # only the label files copied just now: a copy left in the snapshot by another reference is not this one's
        labels = ld.read_labels(os.path.join(snapshot_dir, "snapshot"), names=[f for f, _, _ in snap])
        unw = de.unwhiten(x["templates"], x["winv"])
        t_end = int(x["spike_times"].max()) + 1
        desc = de.describe(x["spike_times"], x["spike_clusters"], x["spike_templates"], x["amplitudes"], unw, x["pos"],
                           x["sess_starts"], t_end)
        ref = cls(desc, labels, x["pos"], x["sess_names"], folder, {f: m for f, m, _ in snap})
        ref.arrays = x
        return ref

    @staticmethod
    def cache_exists(cache_dir):
        files = [os.path.join(cache_dir, name) for name in ("reference.npz", "reference.json")]
        return all(os.path.exists(f) for f in files)

    def save(self, cache_dir):
        os.makedirs(cache_dir, exist_ok=True)
        # both files are written next to their place, then moved: phy at its start and the `waves` command both
        # write this cache, and a stop in the middle must never leave half a file
        npz = os.path.join(cache_dir, "reference.npz")
        tmp = npz + ".tmp.npz"
        np.savez(tmp, pos=self.pos, **{"d_" + k: v for k, v in self.desc.items()})
        os.replace(tmp, npz)
        meta = dict(folder=self.folder, mtimes=self.mtimes, sess_names=self.sess_names,
                    labels={k: {str(c): v for c, v in d.items()} for k, d in self.labels.items()})
        js = os.path.join(cache_dir, "reference.json")
        with open(js + ".tmp", "w") as f:
            json.dump(meta, f, indent=1)
        os.replace(js + ".tmp", js)

    @classmethod
    def load(cls, cache_dir):
        z = np.load(os.path.join(cache_dir, "reference.npz"))
        desc = {k[2:]: z[k] for k in z.files if k.startswith("d_")}
        with open(os.path.join(cache_dir, "reference.json")) as f:
            meta = json.load(f)
        labels = {k: {int(c): v for c, v in d.items()} for k, d in meta["labels"].items()}
        return cls(desc, labels, z["pos"], meta["sess_names"], meta["folder"], meta["mtimes"])

    def is_stale(self, folder=None):
        """True when the folder's spike_clusters.npy or cluster_*.tsv changed (or appeared / vanished)."""
        now = _watched_mtimes(folder or self.folder)
        if set(now) != set(self.mtimes):
            return True
        return any(abs(now[f] - self.mtimes[f]) > 1e-3 for f in now)

    def label_class(self, cid):
        """'good', 'noise', 'none' (no label) or the label itself. A good unit is a fixed candidate with or
        without stars: the stars are shown next to it, they do not decide (until 2026-12-08 a good unit
        without stars was left out)."""
        g = self.labels["group"].get(int(cid))
        # phy does not write "unsorted" into cluster_group.tsv, but a file edited by hand may carry it
        return g if g and g != "unsorted" else "none"

    def kind(self, cid):
        """The kind of a cluster of set 1 as shown to the user: 'good', 'noise', 'unlabelled', or its label."""
        lab = self.label_class(cid)
        return "unlabelled" if lab == "none" else lab


class LiveSet(object):
    """The open set, from arrays handed in by the caller. Spike times in samples."""

    def __init__(self, spike_times, spike_clusters, spike_templates, amplitudes, pos, sess_starts, fs=FS,
                 templates_unw=None, templates=None, winv=None, sess_names=None, _defer=False):
        self.st = np.asarray(spike_times).ravel()
        self.sc = np.asarray(spike_clusters).ravel()
        self.tp = np.asarray(spike_templates).ravel()
        self.amp = np.asarray(amplitudes).ravel()
        self.pos = np.asarray(pos, dtype=np.float64)
        self.sess_starts = np.asarray(sess_starts, dtype=np.int64)
        self.sess_names = sess_names
        self.fs = float(fs)
        self.unw = templates_unw if templates_unw is not None else de.unwhiten(templates, winv)
        self.t_end = int(self.st.max()) + 1
        self.n_reused = 0
        # True when the cache file read by from_cache holds exactly the clusters of this set, each as it is now:
        # the caller then has nothing to write
        self.cache_current = False
        self.desc = self._describe(None) if not _defer else None

    def _describe(self, ids, spike_ids=None):
        return de.describe(self.st, self.sc, self.tp, self.amp, self.unw, self.pos, self.sess_starts, self.t_end,
                           cluster_ids=ids, fs=self.fs, spike_ids=spike_ids)

    def save_cache(self, path):
        """Write the descriptors to an npz; ids and spike counts are the key of each row at the next start."""
        tmp = path + ".tmp.npz"
        np.savez(tmp, **{"d_" + k: v for k, v in self.desc.items()})
        os.replace(tmp, path)

    @classmethod
    def from_cache(cls, path, spike_times, spike_clusters, spike_templates, amplitudes, pos, sess_starts, fs=FS,
                   templates=None, winv=None, sess_names=None):
        """Like the constructor, but reuse the cached descriptors of every cluster whose id and spike count are
        unchanged (phy never reuses an id, so an equal id and count means the same spikes); compute the others."""
        self = cls(spike_times, spike_clusters, spike_templates, amplitudes, pos, sess_starts, fs=fs,
                   templates=templates, winv=winv, sess_names=sess_names, _defer=True)
        # a bincount is several times faster than np.unique on ~100 M spikes; cluster ids are small non-negative ints
        full = np.bincount(self.sc)
        ids = np.nonzero(full)[0]
        cnt = full[ids]
        cached = None
        if path and os.path.exists(path):
            try:
                z = np.load(path)
                cached = {k[2:]: z[k] for k in z.files if k.startswith("d_")}
            except Exception:
                cached = None
        if cached is None or len(cached.get("ids", [])) == 0 or "nsp" not in cached:
            self.desc = self._describe(None)
            return self
        pos_c = np.searchsorted(cached["ids"], ids)
        pos_c = np.minimum(pos_c, max(len(cached["ids"]) - 1, 0))
        same = (len(cached["ids"]) > 0) & (cached["ids"][pos_c] == ids) & (cached["nsp"][pos_c] == cnt)
        old = _subset(cached, pos_c[same])
        todo = ids[~same]
        self.n_reused = int(same.sum())
        if len(todo):
            self.desc = _concat(old, self._describe(todo))
        else:
            self.desc = old
            # nothing was computed; the file is current unless it also holds clusters that no longer exist
            self.cache_current = len(cached["ids"]) == len(ids)
        return self

    def update(self, cluster_ids, spike_clusters=None, spike_ids=None):
        """Recompute the descriptors of the given ids only; ids that no longer have spikes are dropped.
        Pass the new spike_clusters array when the clustering changed. spike_ids (optional): the indices of the
        spikes of these ids, which spares a scan of every spike. Returns (recomputed ids, dropped ids)."""
        if spike_clusters is not None:
            self.sc = np.asarray(spike_clusters).ravel()
        ids = np.unique(np.asarray(cluster_ids))
        sub = self._describe(ids, spike_ids=spike_ids)
        keep = ~np.isin(self.desc["ids"], ids)
        dropped = np.setdiff1d(ids[np.isin(ids, self.desc["ids"])], sub["ids"])
        self.desc = _concat(_subset(self.desc, keep), sub)
        return sub["ids"], dropped


class Match(object):
    """Scores of every (reference, live) pair. The shift, the sigmas and the cut are estimated once at build time
    and kept fixed by update(). A reference cluster that is too small to be a partner (too_small, see
    REF_MIN_SPIKES) has no score: it is no best partner, no candidate, and it does not enter the null of the cut.

    pairs (optional): the pairs confirmed by hand before this start, as (reference id, live id). They do two
    things. They anchor the shift: each enters the two votes on the shift with ANCHOR_WEIGHT, and its two clusters
    leave the ordinary pairs of those votes. And they leave the pools: a confirmed reference cluster is no
    candidate for another live cluster, a confirmed live cluster is no match for another reference cluster; the
    pair keeps its own score. absent (optional): reference ids recorded as having no match in the live set; they
    leave the pool too. The sigmas, the null and the cut are estimated as without them. Without pairs and absent
    every number is as before."""

    def __init__(self, live, ref, weights=DEFAULT_WEIGHTS, sigma=None, shift_rows=None, timing=None, pairs=None,
                 absent=None):
        self.live = live
        self.ref = ref
        self.weights = weights
        dR = ref.desc
        # reference id -> its row: the rows never change after the build
        self._row = {int(c): i for i, c in enumerate(dR["ids"])}
        self.pairs = [(int(r), int(c)) for r, c in (pairs or []) if int(r) in self._row]
        self.absent = set(int(r) for r in (absent or []) if int(r) in self._row)
        t = time.perf_counter()
        self.zR = sc.ref_windows_z(dR["wave"], dR["peak"], ref.pos)
        self.W, self.OFF, self.LAG = sc.waveform_term_z(self.zR, live.desc["wave"], live.desc["peak"], ref.pos)
        self.A = sc.acg_term(dR["acg"], dR["acg_ok"], live.desc["acg"], live.desc["acg_ok"])
        if timing is not None:
            timing.append(("match_terms", time.perf_counter() - t))
        t = time.perf_counter()
        ys = np.unique(ref.pos[:, 1])
        self.lo = float(ys.min())
        self.hi = float(ys.max()) + float(np.median(np.diff(ys)))
        dL = live.desc
        if shift_rows is None:
            # 1. first shift: mode of candidate pairs (no position term)
            ia, jb, disp, wt = sh.candidate_evidence(self.W, self.A, dR["cy"], dL["cy"], dR["cx"], dL["cx"])
            depth, disp, wt, count = self._anchored(ia, jb, disp, wt)
            self.rows1 = sh.by_depth(depth, disp, wt, self.lo, self.hi, count=count)
            self.cand = (depth, disp, wt)
            shift1 = sh.interpolate(self.rows1, dR["cy"])
        else:
            self.rows1 = shift_rows
            self.cand = None
            shift1 = sh.interpolate(shift_rows, dR["cy"])
        # 2. sigmas from pairs chosen without the position term
        if sigma is None:
            sx, sy, n, self.sig_dx, self.sig_res = sc.robust_sigmas(self.W, self.A, dR, dL, shift1)
            # third value: the median displacement across the shank, removed from dx in the position term
            self.sigma = (sx, sy, float(np.median(self.sig_dx)) if n else 0.0)
            self.sigma_n = n
        else:
            self.sigma = sigma
            self.sigma_n = 0
        # 3. refine the shift once with the mutual-best pairs under the full score
        if shift_rows is None:
            S1 = sc.score_matrix(self.W, self.A, dR, dL, shift1, sigma=self.sigma, weights=REFINE_WEIGHTS)[0]
            mi, mj = mt.mutual_best(S1)
            depth, disp, wt, count = self._anchored(mi, mj, dL["cy"][mj] - dR["cy"][mi], S1[mi, mj])
            self.rows2 = sh.by_depth(depth, disp, wt, self.lo, self.hi, count=count)
        else:
            self.rows2 = shift_rows
        self.shiftR = sh.interpolate(self.rows2, dR["cy"])
        self.curated_range = self._curated_range()
        # set before the first scores(): the shift and the sigmas above are estimated with every cluster
        self.too_small = self._too_small()
        if timing is not None:
            timing.append(("match_shift_sigma", time.perf_counter() - t))
        t = time.perf_counter()
        self.set_weights(weights)
        if timing is not None:
            timing.append(("match_scores_null_cut", time.perf_counter() - t))

    def _curated_range(self):
        """Depth range (um) of the reference clusters that carry a group label: the part of the shank that was
        curated. None when no cluster is labelled."""
        grp = self.ref.labels.get("group", {})
        ids = self.ref.desc["ids"]
        lab = np.array([bool(grp.get(int(c))) and grp.get(int(c)) != "unsorted" for c in ids], bool)
        if not lab.any():
            return None
        cy = self.ref.desc["cy"][lab]
        return float(cy.min()), float(cy.max())

    def _too_small(self):
        """Reference clusters that cannot be a partner: fewer than REF_MIN_SPIKES spikes and not labelled good
        (bool, one per reference cluster)."""
        grp = self.ref.labels.get("group", {})
        good = np.array([grp.get(int(c)) == "good" for c in self.ref.desc["ids"]], bool)
        return (np.asarray(self.ref.desc["nsp"], dtype=np.float64) < REF_MIN_SPIKES) & ~good

    def _pair_cells(self):
        """(row, column) of every confirmed pair whose live cluster exists now, as two int arrays."""
        col = {int(c): k for k, c in enumerate(self.live.desc["ids"])}
        cells = [(self._row[r], col[c]) for r, c in self.pairs if c in col]
        rows = np.array([i for i, _ in cells], dtype=int)
        cols = np.array([k for _, k in cells], dtype=int)
        return rows, cols

    def _anchored(self, i, j, disp, wt):
        """The pairs of one vote on the shift with the confirmed pairs in it: (reference depth, displacement,
        weight, how many pairs each counts for). i, j: rows and columns of the ordinary pairs. A cluster of a
        confirmed pair votes with its confirmed partner only, so its ordinary pairs are taken out. Without
        confirmed pairs the vote is returned as it is (count None)."""
        dR = self.ref.desc
        dL = self.live.desc
        ai, aj = self._pair_cells()
        if len(ai) == 0:
            return dR["cy"][i], disp, wt, None
        keep = ~np.isin(i, ai) & ~np.isin(j, aj)
        depth = np.concatenate([dR["cy"][i[keep]], dR["cy"][ai]])
        disp = np.concatenate([disp[keep], dL["cy"][aj] - dR["cy"][ai]])
        wt = np.concatenate([wt[keep], np.full(len(ai), ANCHOR_WEIGHT)])
        count = np.concatenate([np.ones(int(keep.sum())), np.full(len(ai), ANCHOR_WEIGHT)])
        return depth, disp, wt, count

    def _score(self):
        """The scores with the current weights, then the pools."""
        self.S, self.P, self.RES, self.DX = self.scores(self.weights)
        self._pool(self.S)

    def _pool(self, S):
        """Take the confirmed pairs out of both pools, in place: no score in the row of a confirmed reference
        cluster and in the column of its live cluster, except their own cell. A confirmed reference cluster
        whose live cluster no longer exists (merged or split away in this session) keeps its row: it is to
        confirm again, so it is a candidate again; an undo brings the mask back. The reference clusters recorded
        as absent lose their row."""
        if not self.pairs and not self.absent:
            return
        ci, ck = self._pair_cells()
        own = S[ci, ck].copy()
        rows = np.array(sorted(set(ci.tolist()) | set(self._row[r] for r in self.absent)), dtype=int)
        S[rows, :] = -np.inf
        S[:, ck] = -np.inf
        S[ci, ck] = own

    def pool_back(self, ref_id):
        """A link, or a "no match", was removed by hand: its reference cluster is a candidate again at once, and
        its live cluster a match again unless another confirmed pair holds it. Returns the live ids whose row
        may show something else now ([] when this reference cluster was not out of the pool)."""
        ref_id = int(ref_id)
        gone = [c for r, c in self.pairs if r == ref_id]
        if not gone and ref_id not in self.absent:
            return []
        self.pairs = [(r, c) for r, c in self.pairs if r != ref_id]
        self.absent.discard(ref_id)
        self._score()
        self._derive()
        ids = self.live.desc["ids"]
        near = ids[np.isfinite(self.S[self._row[ref_id]])]
        return sorted(set(int(c) for c in near) | set(gone))

    def local_shift(self, depth):
        """Shift (open set minus reference, um) at a depth of the open set; the shift is estimated along the
        reference depth, so the open-set depth is corrected once before reading it."""
        d = np.asarray(depth, dtype=np.float64)
        s0 = sh.interpolate(self.rows2, d)
        return sh.interpolate(self.rows2, d - s0)

    def scores(self, weights, extra=0.0):
        out = sc.score_matrix(self.W, self.A, self.ref.desc, self.live.desc, self.shiftR, extra=extra,
                              sigma=self.sigma, weights=weights)
        # no score for the reference clusters that cannot be a partner (the first array is the score matrix)
        out[0][self.too_small, :] = -np.inf
        return out

    def set_weights(self, weights):
        """Score with these weights and set the cut from the displaced null."""
        self.weights = weights
        self._score()
        # the same clusters are left out of the null: a cluster that is never a partner must not set the cut
        self.nulls = mt.null_best(self.W, self.A, self.ref.desc, self.live.desc, self.shiftR,
                                  rows=~self.too_small, sigma=self.sigma, weights=weights)
        self.cut = mt.cut_from_null(self.nulls)
        self._derive()

    def _derive(self):
        """Per-live and per-reference summaries from the score matrix (cheap; run after every update)."""
        self.bestL, self.secL, self.iL = mt.best_second(self.S.T)
        self.bestR, self.secR, self.jR = mt.best_second(self.S)
        best_ids = np.where(self.iL >= 0, self.iL, -1)
        cnt = np.bincount(best_ids[best_ids >= 0], minlength=len(self.ref.desc["ids"]))
        self.n_share = np.where(best_ids >= 0, cnt[np.maximum(best_ids, 0)], 0)
        self._index = {int(c): k for k, c in enumerate(self.live.desc["ids"])}

    def update(self, cluster_ids, spike_clusters=None, spike_ids=None):
        """Recompute the live descriptors of the given ids and their columns; shift, sigmas and cut stay fixed.
        spike_ids (optional): indices of the spikes of these ids, to skip the scan of every spike."""
        old_ids = self.live.desc["ids"]
        done, dropped = self.live.update(cluster_ids, spike_clusters, spike_ids=spike_ids)
        new_ids = self.live.desc["ids"]
        fresh = np.isin(new_ids, done)
        # carry the unchanged columns over by id
        pos_old = np.searchsorted(old_ids, new_ids[~fresh])
        nR = len(self.ref.desc["ids"])
        W = np.zeros((nR, len(new_ids)))
        OFF = np.zeros((nR, len(new_ids)), int)
        LAG = np.zeros((nR, len(new_ids)), int)
        A = np.zeros((nR, len(new_ids)))
        W[:, ~fresh] = self.W[:, pos_old]
        OFF[:, ~fresh] = self.OFF[:, pos_old]
        LAG[:, ~fresh] = self.LAG[:, pos_old]
        A[:, ~fresh] = self.A[:, pos_old]
        if fresh.any():
            sub = _subset(self.live.desc, fresh)
            w, o, l = sc.waveform_term_z(self.zR, sub["wave"], sub["peak"], self.ref.pos)
            W[:, fresh] = w
            OFF[:, fresh] = o
            LAG[:, fresh] = l
            A[:, fresh] = sc.acg_term(self.ref.desc["acg"], self.ref.desc["acg_ok"], sub["acg"], sub["acg_ok"])
        self.W, self.OFF, self.LAG, self.A = W, OFF, LAG, A
        self._score()
        self._derive()
        return done, dropped

    def live_row(self, cid):
        """Everything the cluster table shows for one live cluster."""
        k = self._index[int(cid)]
        i = self.iL[k]
        rid = int(self.ref.desc["ids"][i]) if i >= 0 else None
        top = np.argsort(-self.S[:, k])[:5]
        top = [(int(self.ref.desc["ids"][t]), float(self.S[t, k])) for t in top if np.isfinite(self.S[t, k])]
        b = self.bestL[k]
        if rid is None or not np.isfinite(b) or b < self.cut:
            cls = "new"
        else:
            lab = self.ref.label_class(rid)
            # any other label of set 1 is shown as it is (mua), the same word as in the CandidateView
            cls = "unlabelled" if lab == "none" else lab
        # good units of set 1 among the five best candidates, at any score: the mark "cycle through 5"
        n_good5 = sum(1 for t, _ in top if self.ref.label_class(t) == "good")
        depth = float(self.live.desc["cy"][k])
        shift = float(self.local_shift(depth))
        # outside the curated part of the shank "new" and "unlabelled" only mean "not curated there yet"
        cr = getattr(self, "curated_range", None)
        if cls in ("new", "unlabelled") and cr is not None:
            d = depth - shift
            if d < cr[0] - OUT_MARGIN_UM or d > cr[1] + OUT_MARGIN_UM:
                cls = "out"
        return dict(id=int(cid), best_ref_id=rid, depth=depth, shift_um=shift,
                    score=float(b) if np.isfinite(b) else np.nan,
                    score_100=int(round(100 * b)) if np.isfinite(b) else 0,
                    w=float(self.W[i, k]) if i >= 0 else np.nan, p=float(self.P[i, k]) if i >= 0 else np.nan,
                    a=float(self.A[i, k]) if i >= 0 else np.nan,
                    ref_group=self.ref.labels["group"].get(rid, "") if rid is not None else "",
                    ref_stars=self.ref.labels["quality"].get(rid, "") if rid is not None else "",
                    # the comment written on the partner in the reference ("" when it has none)
                    ref_comment=self.ref.labels.get("comment", {}).get(rid, "") if rid is not None else "",
                    cls=cls, top5=top, n_share=int(self.n_share[k]), n_good5=int(n_good5))

    def _candidate(self, i, kk):
        """One cluster of set 1 (row i) as a candidate for one cluster of set 2 (column kk). A term that does
        not exist (no score beyond reach, no ACG term for too few spikes) is None."""
        f = lambda x: float(x) if np.isfinite(x) else None  # noqa: E731
        rid = int(self.ref.desc["ids"][i])
        return dict(ref_id=rid, score=f(self.S[i, kk]), w=f(self.W[i, kk]), p=f(self.P[i, kk]), a=f(self.A[i, kk]),
                    kind=self.ref.kind(rid), stars=self.ref.labels["quality"].get(rid, ""),
                    comment=self.ref.labels.get("comment", {}).get(rid, ""),
                    depth=float(self.ref.desc["cy"][i]), nsp=int(self.ref.desc["nsp"][i]))

    def candidates(self, cid, k=5, also=None):
        """The k best clusters of set 1 for one cluster of set 2, best first, of any kind (good, noise, without
        label): what the CandidateView lists. Only clusters with a score (within reach, not left out as too
        small), in the order of top5 of live_row(). One dict per candidate: ref_id, score, w, p, a, kind, stars,
        comment, depth, nsp.

        also (optional): the id of a cluster of set 1 that is listed last when it is not among the k best (the
        fixed candidate the list is on can be further down, or beyond reach: its score is then None)."""
        kk = self._index[int(cid)]
        col = self.S[:, kk]
        out = [self._candidate(int(i), kk) for i in np.argsort(-col)[:k] if np.isfinite(col[i])]
        if also is not None and all(c["ref_id"] != int(also) for c in out):
            hit = np.nonzero(self.ref.desc["ids"] == int(also))[0]
            if len(hit):
                out.append(self._candidate(int(hit[0]), kk))
        return out

    def ref_rows(self, also=()):
        """Per fixed candidate (a good unit of set 1): its five best matches in set 2 and its status.
        One dict per unit: ref_id, kind, stars, comment, depth, nsp, status, n_above (matches at or above the
        cut), candidates (the matches, best first: (cluster id of set 2, score)).

        also: ids of clusters of set 1 that are listed as well although they are not good (a unit without label
        that was linked by hand); an id set 1 does not have is ignored. The rows stay in the order of set 1."""
        also = set(int(c) for c in also)
        rows = np.array([i for i, c in enumerate(self.ref.desc["ids"])
                         if self.ref.label_class(c) == "good" or int(c) in also], int)
        stat = mt.status(self.S, self.cut, rows)
        out = []
        for i, s in zip(rows, stat):
            rid = int(self.ref.desc["ids"][i])
            top = [(int(self.live.desc["ids"][j]), float(self.S[i, j])) for j in mt.topk(self.S[i:i + 1], 5)[0]]
            out.append(dict(ref_id=rid, kind=self.ref.kind(rid), stars=self.ref.labels["quality"].get(rid),
                            comment=self.ref.labels.get("comment", {}).get(rid, ""),
                            depth=float(self.ref.desc["cy"][i]), nsp=int(self.ref.desc["nsp"][i]),
                            status=s, n_above=int((self.S[i] >= self.cut).sum()), candidates=top))
        return out
