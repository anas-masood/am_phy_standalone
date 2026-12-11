"""The candidate of set 1 in view: a matplotlib panel for phy, and the candidate as one more trace in phy's
waveform view.

Everything here reads only what a Match already holds in memory (descriptors of Match.live and Match.ref): no
file is read on a selection. pair_data() is plain numpy and can be tested without phy's GUI.

Which candidate is drawn for a cluster of set 2 is decided in one place, matcher.shown(cluster id): the one
picked in the CandidateView, else the fixed candidate of the list, else the best candidate. In the code set 1 is
`ref` / R and set 2 is `live` / L (the older words).
"""
import logging
import time
import traceback

import numpy as np
from matplotlib.ticker import MaxNLocator

logger = logging.getLogger('phy')

# rows above and below the peak row shown in the panel (9 rows in all)
HALF_ROWS = 4
# trace width and column step on the panel's horizontal axis, in um of the probe drawing
TRACE_W = 26.0
COL_STEP = 32.0
R_COLOR = (0.85, 0.85, 0.85, 1.0)
FONT = 'Arial'
FONT_SIZE = 9


def _rows(pos):
    """Unique row depths, the row pitch and the column x positions of a probe."""
    ys = np.unique(pos[:, 1])
    pitch = float(np.median(np.diff(ys))) if len(ys) > 1 else 15.0
    xs = np.unique(pos[:, 0])
    return ys, pitch, xs


def _channel_at(pos, x, y):
    """The channel at (x, y), or -1."""
    hit = np.nonzero((pos[:, 0] == x) & (np.abs(pos[:, 1] - y) < 1e-6))[0]
    return int(hit[0]) if len(hit) else -1


def pair_data(match, lid, rid, lid2=None):
    """Everything the panel draws for live cluster lid (and lid2) against reference unit rid (None = no partner).
    Returns a dict of arrays; raises KeyError when lid is unknown to the match."""
    live = match.live.desc
    ref = match.ref.desc
    k = match._index[int(lid)]
    k2 = match._index.get(int(lid2)) if lid2 is not None else None
    i = None
    if rid is not None:
        hit = np.nonzero(ref['ids'] == int(rid))[0]
        i = int(hit[0]) if len(hit) else None
    lpos = match.live.pos
    rpos = match.ref.pos
    ys, pitch, xs = _rows(lpos)
    ysr = _rows(rpos)[0]
    peak = int(live['peak'][k])
    row0 = int(np.searchsorted(ys, lpos[peak, 1]))
    shift = float(match.local_shift(float(live['cy'][k])))
    srow = int(np.round(shift / pitch))
    traces = []
    # one entry per (row, column): live channel, reference channel at the shifted row
    for r in range(row0 - HALF_ROWS, row0 + HALF_ROWS + 1):
        if r < 0 or r >= len(ys):
            continue
        for xc, x in enumerate(xs):
            ch = _channel_at(lpos, x, ys[r])
            if ch < 0:
                continue
            # the reference unit sits `shift` um above the live cluster's depth in the reference coordinates
            yr = ys[r] - srow * pitch
            chr_ = _channel_at(rpos, x, yr) if (i is not None and ysr.min() <= yr <= ysr.max()) else -1
            traces.append((r, xc, ys[r], ch, chr_))
    wL = live['wave'][k]
    wL2 = live['wave'][k2] if k2 is not None else None
    wR = ref['wave'][i] if i is not None else None
    sess_r = np.argsort(np.array(match.ref.sess_names)) if match.ref.sess_names else np.arange(0)
    n_sess = live['s_amp'].shape[1]
    sess_l = np.argsort(np.array(match.live.sess_names)) if match.live.sess_names else np.arange(n_sess)
    d = dict(lid=int(lid), lid2=None if k2 is None else int(lid2), rid=None if i is None else int(rid),
             shift=shift, pitch=pitch, traces=traces, wL=wL, wL2=wL2, wR=wR, peak_row=row0,
             acgL=live['acg'][k], acgL2=live['acg'][k2] if k2 is not None else None,
             acgR=ref['acg'][i] if i is not None else None,
             ampL=live['s_amp'][k][sess_l], rateL=live['s_rate'][k][sess_l],
             ampL2=live['s_amp'][k2][sess_l] if k2 is not None else None,
             rateL2=live['s_rate'][k2][sess_l] if k2 is not None else None,
             ampR=ref['s_amp'][i][sess_r] if i is not None else None,
             rateR=ref['s_rate'][i][sess_r] if i is not None else None,
             n_ref_sess=len(sess_r),
             sess_labels=[str(match.ref.sess_names[j])[4:] for j in sess_r] +
                         [str(match.live.sess_names[j])[4:] for j in sess_l] if match.live.sess_names else [])
    return d


def header_text(match, lid, rid, how, terms, runner_up):
    """The one line on top of the panel. how: 'best', 'picked' (in the CandidateView) or 'list' (the fixed
    candidate of the list), as given by matcher.shown()."""
    if rid is None:
        return '%d: no candidate within reach' % lid
    stars = match.ref.labels['quality'].get(int(rid), '')
    try:
        stars = '%d star%s' % (int(float(stars)), '' if int(float(stars)) == 1 else 's')
    except (TypeError, ValueError):
        stars = 'no stars'
    label = match.ref.labels['group'].get(int(rid), '') or 'no label'
    f = lambda x: '-' if x is None or not np.isfinite(x) else '%.2f' % x  # noqa: E731
    txt = '%d -> cand %d  %s %s  score %s (w %s p %s a %s)' % (
        lid, rid, stars, label, f(terms.get('score')), f(terms.get('w')), f(terms.get('p')), f(terms.get('a')))
    if runner_up is not None:
        txt += '  2nd cand %d %.2f' % runner_up
    txt += '  shift %+.0f um' % terms.get('shift', 0.0)
    if how and how != 'best':
        txt += '  ' + how
    return txt


def _style(ax, fs):
    ax.set_facecolor('black')
    for sp in ('top', 'right'):
        ax.spines[sp].set_visible(False)
    for sp in ('left', 'bottom'):
        ax.spines[sp].set_color('0.6')
    ax.tick_params(colors='0.8', labelsize=fs - 1)
    # few tick labels: text layout is most of the time of a redraw
    ax.yaxis.set_major_locator(MaxNLocator(4))


class Panel(object):
    """The panel's axes and lines, made once per layout and then only given new data: rebuilding the figure on
    every selection costs about half a second, updating the lines a fraction of that."""

    def __init__(self, fig):
        self.fig = fig
        self.layout = None
        self.size = (0.0, 0.0)
        self.sess_labels = None

    def _build(self, wide):
        fig = self.fig
        fig.clf()
        fig.patch.set_facecolor('black')
        fs = FONT_SIZE
        self.layout = wide
        self.sess_labels = None
        w, h = fig.get_size_inches() * fig.dpi
        self.size = (w, h)
        if wide:
            # bottom margin in pixels: the rotated session labels and the axis label below them
            bm = 75.0 / h
            rects = ([0.06, bm, 0.26, 0.86 - bm], [0.39, bm, 0.25, 0.86 - bm], [0.71, bm, 0.22, 0.86 - bm])
        else:
            # margins in pixels, so the tick labels fit in a narrow dock
            lm = 56.0 / w
            rm = 52.0 / w
            rects = ([lm, 0.64, 1 - lm - 12.0 / w, 0.27], [lm, 0.37, 1 - lm - 12.0 / w, 0.20],
                     [lm, 0.08, 1 - lm - rm, 0.20])
        self.header = fig.text(0.01, 0.995, '', color='w', fontsize=fs, va='top', ha='left', family=FONT)
        self.axw = fig.add_axes(rects[0])
        self.axa = fig.add_axes(rects[1])
        self.axs = fig.add_axes(rects[2])
        for ax in (self.axw, self.axa, self.axs):
            _style(ax, fs)
        self.axr = self.axs.twinx()
        self.axr.set_facecolor('none')
        self.axr.tick_params(colors='0.8', labelsize=fs - 1)
        self.axr.yaxis.set_major_locator(MaxNLocator(4))
        for sp in ('top', 'left'):
            self.axr.spines[sp].set_visible(False)
        self.axr.spines['right'].set_color('0.6')
        n = (2 * HALF_ROWS + 1) * 2
        # drawing order: reference under L2 under L
        self.wR = [self.axw.plot([], [], color=R_COLOR, lw=1.0)[0] for _ in range(n)]
        self.wL2 = [self.axw.plot([], [], lw=1.0)[0] for _ in range(n)]
        self.wL = [self.axw.plot([], [], lw=1.0)[0] for _ in range(n)]
        self.aR = self.axa.plot([], [], color=R_COLOR, lw=1.0)[0]
        self.aL2 = self.axa.plot([], [], lw=1.0)[0]
        self.aL = self.axa.plot([], [], lw=1.0)[0]
        self.sR = self.axs.plot([], [], '-o', color=R_COLOR, lw=1.0, ms=2.5)[0]
        self.sL2 = self.axs.plot([], [], '-o', lw=1.0, ms=2.5)[0]
        self.sL = self.axs.plot([], [], '-o', lw=1.0, ms=2.5)[0]
        self.rR = self.axr.plot([], [], '--', color=R_COLOR, lw=0.9)[0]
        self.rL2 = self.axr.plot([], [], '--', lw=0.9)[0]
        self.rL = self.axr.plot([], [], '--', lw=0.9)[0]
        self.border = self.axs.axvline(0, color='0.6', lw=0.8, ls=':')
        self.axw.set_xticks([])
        self.axw.set_ylabel('Depth (um)', color='0.8', fontsize=fs, family=FONT)
        self.tw = self.axw.set_title('', color='w', fontsize=fs, family=FONT)
        self.axa.set_xlim(0, 100)
        self.axa.set_xlabel('Lag (ms)', color='0.8', fontsize=fs, family=FONT)
        self.axa.set_title('Auto-correlogram (count / mean)', color='w', fontsize=fs, family=FONT)
        # the per-spike amplitude of Kilosort (amplitudes.npy: the scaling of the template), not a raw amplitude
        self.axs.set_ylabel('Template amplitude (solid)', color='0.8', fontsize=fs, family=FONT)
        self.axr.set_ylabel('Rate, Hz (dashed)', color='0.8', fontsize=fs, family=FONT)
        self.axs.set_xlabel('Session (set 1 | set 2)', color='0.8', fontsize=fs, family=FONT)

    def update(self, d, header, colors):
        """Put the data of pair_data() into the lines; the caller draws the canvas."""
        w, h = self.fig.get_size_inches() * self.fig.dpi
        wide = bool(w >= 1.8 * h)
        resized = self.layout is not None and abs(w - self.size[0]) > 0.15 * self.size[0]
        if self.layout is None or wide != self.layout or resized:
            self._build(wide)
        cL, cL2 = colors
        # a narrow dock gets the header on several lines
        if not wide:
            for key in ('  score ', '  2nd '):
                header = header.replace(key, '\n' + key.strip() + ' ', 1)
        self.header.set_text(header)
        for ln in self.wL + self.wL2:
            ln.set_color(cL if ln in self.wL else cL2)
        # waveforms: one scale for every trace so an amplitude difference between the sets stays visible
        peak_tr = [t for t in d['traces'] if t[0] == d['peak_row']]
        ptps = [np.ptp(d['wL'][:, t[3]]) for t in peak_tr]
        if d['wR'] is not None:
            ptps += [np.ptp(d['wR'][:, t[4]]) for t in peak_tr if t[4] >= 0]
        scale = 1.6 * d['pitch'] / max(max(ptps) if ptps else 1.0, 1e-9)
        ns = d['wL'].shape[0]
        tt = np.arange(ns) / float(ns) * TRACE_W
        empty = (np.zeros(0), np.zeros(0))
        ylo = np.inf
        yhi = -np.inf
        for j in range(len(self.wL)):
            if j < len(d['traces']):
                r, xc, y, ch, chr_ = d['traces'][j]
                x = xc * COL_STEP + tt
                yl = y + d['wL'][:, ch] * scale
                self.wL[j].set_data(x, yl)
                ylo = min(ylo, yl.min())
                yhi = max(yhi, yl.max())
                if d['wL2'] is not None:
                    self.wL2[j].set_data(x, y + d['wL2'][:, ch] * scale)
                else:
                    self.wL2[j].set_data(*empty)
                if d['wR'] is not None and chr_ >= 0:
                    self.wR[j].set_data(x, y + d['wR'][:, chr_] * scale)
                else:
                    self.wR[j].set_data(*empty)
            else:
                self.wL[j].set_data(*empty)
                self.wL2[j].set_data(*empty)
                self.wR[j].set_data(*empty)
        if np.isfinite(ylo):
            pad = d['pitch']
            self.axw.set_ylim(ylo - pad, yhi + pad)
        self.axw.set_xlim(-2, COL_STEP + TRACE_W + 2)
        self.tw.set_text('Waveforms (set 1 read %+.0f um)' % d['shift'])
        # auto-correlograms
        lag = np.arange(len(d['acgL'])) + 0.5
        self.aL.set_data(lag, d['acgL'])
        self.aL.set_color(cL)
        self.aL2.set_data(*((lag, d['acgL2']) if d['acgL2'] is not None else empty))
        self.aL2.set_color(cL2)
        self.aR.set_data(*((lag, d['acgR']) if d['acgR'] is not None else empty))
        top = max(np.nanmax(a) for a in (d['acgL'], d['acgL2'], d['acgR']) if a is not None)
        self.axa.set_ylim(0, 1.05 * top if np.isfinite(top) and top > 0 else 1)
        # per session: reference sessions, then the open set, in date order; the set border dotted
        nR = d['n_ref_sess']
        nL = len(d['ampL'])
        xr = np.arange(nR)
        xl = nR + np.arange(nL)
        has_r = d['ampR'] is not None and nR > 0
        self.sR.set_data(*((xr, d['ampR']) if has_r else empty))
        self.rR.set_data(*((xr, d['rateR']) if has_r else empty))
        self.sL2.set_data(*((xl, d['ampL2']) if d['ampL2'] is not None else empty))
        self.rL2.set_data(*((xl, d['rateL2']) if d['rateL2'] is not None else empty))
        self.sL.set_data(xl, d['ampL'])
        self.rL.set_data(xl, d['rateL'])
        for ln, c in ((self.sL, cL), (self.rL, cL), (self.sL2, cL2), (self.rL2, cL2)):
            ln.set_color(c)
        self.border.set_xdata([nR - 0.5, nR - 0.5])
        self.border.set_visible(nR > 0)
        amps = [a for a in (d['ampL'], d['ampL2'], d['ampR'] if has_r else None) if a is not None]
        rates = [a for a in (d['rateL'], d['rateL2'], d['rateR'] if has_r else None) if a is not None]
        amax = max(np.nanmax(a) for a in amps)
        rmax = max(np.nanmax(a) for a in rates)
        self.axs.set_xlim(-0.5, nR + nL - 0.5)
        self.axs.set_ylim(0, 1.1 * amax if np.isfinite(amax) and amax > 0 else 1)
        self.axr.set_ylim(0, 1.1 * rmax if np.isfinite(rmax) and rmax > 0 else 1)
        labs = d['sess_labels'] if len(d['sess_labels']) == nR + nL else [''] * (nR + nL)
        # tick labels are the slowest text to lay out: set them only when the sessions change
        if labs != self.sess_labels:
            self.axs.set_xticks(np.arange(nR + nL))
            self.axs.set_xticklabels(labs, rotation=90, fontsize=FONT_SIZE - 3)
            self.sess_labels = labs


def resolve(matcher, cluster_ids):
    """(L, L2, R, how, terms, runner-up) for a selection; R = the candidate shown for L and how it was chosen
    (matcher.shown)."""
    m = matcher.match
    lid = int(cluster_ids[0])
    lid2 = int(cluster_ids[1]) if len(cluster_ids) > 1 else None
    row = matcher.row(lid)
    if row is None:
        raise KeyError(lid)
    rid, how = matcher.shown(lid)
    terms = matcher.pair_terms(rid, lid) if rid is not None else {}
    terms['shift'] = row['shift_um']
    runner = None
    for c, s in row['top5']:
        if c != rid:
            runner = (c, s)
            break
    if lid2 is not None and lid2 not in m._index:
        lid2 = None
    return lid, lid2, rid, how, terms, runner


def make_view_class():
    """Build the view class on demand: phy's view modules are imported only when the plugin is active."""
    from phy.cluster.views import ManualClusteringView
    from phy.plot.plot import PlotCanvasMpl
    from phy.utils.color import selected_cluster_color

    class ConcatMatchView(ManualClusteringView):
        """The selected cluster against the shown candidate of set 1: waveforms, auto-correlograms, amplitude and
        rate."""
        plot_canvas_class = PlotCanvasMpl
        _default_position = 'right'

        def __init__(self, matcher=None, **kwargs):
            super(ConcatMatchView, self).__init__(**kwargs)
            self.matcher = matcher
            self.times = []
            self.last_header = ''
            # (data, line update) seconds per redraw; times holds the whole redraw including the canvas draw
            self.phase_times = []
            self.panel = Panel(self.canvas.figure)
            self._warned = False
            self._resize_cid = self.canvas.canvas.mpl_connect('resize_event', self._on_resize)

        def _colors(self):
            c1 = selected_cluster_color(0, 1.)
            c2 = selected_cluster_color(1, 1.)
            return tuple(c1[:3]), tuple(c2[:3])

        def redraw(self):
            """Draw the current selection; on any error a blank panel and one log line."""
            t = time.perf_counter()
            fig = self.canvas.figure
            try:
                ids = list(self.cluster_ids or [])
                m = self.matcher
                # A redraw can come without a selection of phy (the dock is resized, a link changed) while the
                # cluster drawn last no longer exists: merged, split or undone since. That is no failure: a blank
                # panel until phy's next selection, and no warning (the one warning is kept for a real failure).
                if not ids or m is None or m.match is None or m.row(ids[0]) is None:
                    fig.clf()
                    self.panel.layout = None
                    self.last_header = ''
                else:
                    lid, lid2, rid, how, terms, runner = resolve(m, ids)
                    d = pair_data(m.match, lid, rid, lid2)
                    self.last_header = header_text(m.match, lid, rid, how, terms, runner)
                    t1 = time.perf_counter()
                    self.panel.update(d, self.last_header, self._colors())
                    self.phase_times.append((t1 - t, time.perf_counter() - t1))
            except Exception:
                fig.clf()
                self.panel.layout = None
                if not self._warned:
                    self._warned = True
                    logger.warning('ConcatMatchView: drawing failed (shown once):\n%s', traceback.format_exc())
            try:
                self.canvas.canvas.draw()
            except Exception:
                if not self._warned:
                    self._warned = True
                    logger.warning('ConcatMatchView: canvas draw failed (shown once):\n%s', traceback.format_exc())
            self.times.append(time.perf_counter() - t)

        def on_select(self, cluster_ids=None, **kwargs):
            self.cluster_ids = cluster_ids or ()
            self.redraw()

        def on_select_threaded(self, sender, cluster_ids, gui=None, **kwargs):
            # matplotlib draws on the GUI thread; the panel is cheap enough not to need phy's thread pool
            if not self.auto_update or self._closed:
                return
            if sender.__class__.__name__ in ('ClusterView', 'SimilarityView'):
                return
            if not cluster_ids:
                return
            self.on_select(cluster_ids=list(cluster_ids))

        def _on_resize(self, event):
            # the layout (one row or one column) follows the shape of the dock
            if self.cluster_ids:
                self.redraw()

    return ConcatMatchView


# ---------------------------------------------------------------------------------------------------------------
# the partner as one more trace in phy's own waveform view
# ---------------------------------------------------------------------------------------------------------------

def partner_bunch(matcher, bunch, lid):
    """A Bunch for the reference unit of the first selected cluster (lid), in the waveform view's channels,
    samples and units, for the view's template waveforms; None when there is nothing to add."""
    from phylib.utils import Bunch
    m = matcher.match
    lid = int(lid)
    if lid not in m._index:
        return None
    row = matcher.row(lid)
    rid = matcher.shown(lid)[0]
    if rid is None:
        return None
    hit = np.nonzero(m.ref.desc['ids'] == int(rid))[0]
    if not len(hit):
        return None
    i = int(hit[0])
    k = m._index[lid]
    wR = m.ref.desc['wave'][i]
    wL = m.live.desc['wave'][k]
    data = np.asarray(bunch.data)
    if data.ndim != 3 or data.shape[0] == 0:
        return None
    # the view's own waveform of L: template rows weighted like phy's masks (spike counts per template)
    wts = np.asarray(bunch.get('masks', np.ones(data.shape[::2])))[:, 0]
    wts = wts / max(wts.sum(), 1e-12)
    view_L = np.tensordot(wts, data, axes=(0, 0))
    ch_ids = np.asarray(bunch.channel_ids)
    lpos = m.live.pos
    rpos = m.ref.pos
    pitch = _rows(lpos)[1]
    shift = float(row['shift_um'])
    srow = int(np.round(shift / pitch))
    peak = int(m.live.desc['peak'][k])
    j_peak = np.nonzero(ch_ids == peak)[0]
    j_peak = int(j_peak[0]) if len(j_peak) else int(np.argmax(np.ptp(view_L, axis=0)))
    ch_peak = int(ch_ids[j_peak])
    factor = np.ptp(view_L[:, j_peak]) / max(np.ptp(wL[:, ch_peak]), 1e-12)
    ns_v = data.shape[1]
    rch = [_channel_at(rpos, lpos[c, 0], lpos[c, 1] - srow * pitch) for c in ch_ids]
    rpk = rch[j_peak]
    if rpk < 0:
        return None
    # troughs aligned on the peak channel; samples beyond either end are left at zero
    lag = int(np.argmin(view_L[:, j_peak])) - int(np.argmin(wR[:, rpk]))
    ns_r = wR.shape[0]
    src = np.arange(ns_v) - lag
    ok = (src >= 0) & (src < ns_r)
    # a view channel that, moved by the shift, falls off the reference probe has no data: it is left out, because
    # a flat line there would read as "the reference unit is silent on this channel" (as in partner_bunch_raw)
    keep = [j for j, c in enumerate(rch) if c >= 0]
    out = np.zeros((ns_v, len(keep)), np.float64)
    for jj, j in enumerate(keep):
        out[ok, jj] = wR[src[ok], rch[j]] * factor
    rb = Bunch(data=out[np.newaxis], channel_ids=ch_ids[keep],
               channel_positions=np.asarray(bunch.channel_positions)[keep],
               masks=np.ones((1, len(keep))), alpha=1., ref_id=int(rid), factor=float(factor), lag=lag)
    # phy pairs the labels with the channel ids by their place in the list; without labels it writes its own
    labels = bunch.get('channel_labels')
    if labels is not None:
        rb.channel_labels = [labels[j] for j in keep]
    return rb


def partner_bunch_raw(matcher, bunch, lid, raw_filter=None):
    """A Bunch for the reference unit of the first selected cluster (lid) when the waveform view shows raw spikes
    or their mean: the reference unit's mean raw waveform (matcher.waves, built by `python -m phy.am_match
    waves`), in the view's channels and samples. None when there is nothing to add.

    Nothing is rescaled and nothing is shifted in time: the raw data of both sets are in the same units, and a
    spike of either set is cut in the same way around its spike sample (index n // 2 of the snippet). An amplitude
    or timing difference between the sets therefore stays visible.

    raw_filter: phy's current raw data filter for an array (n, n_samples, n_channels). The stored mean is not
    filtered; the filter is linear, so filtering the mean equals the mean of the filtered spikes."""
    from phylib.utils import Bunch
    m = matcher.match
    waves = getattr(matcher, 'waves', None)
    lid = int(lid)
    if waves is None or lid not in m._index:
        return None
    row = matcher.row(lid)
    rid = matcher.shown(lid)[0]
    if rid is None:
        return None
    hit = waves.get(rid)
    if hit is None:
        return None
    wR, chR = hit
    data = np.asarray(bunch.data)
    if data.ndim != 3 or data.shape[0] == 0:
        return None
    ch_ids = np.asarray(bunch.channel_ids)
    lpos = m.live.pos
    rpos = m.ref.pos
    pitch = _rows(lpos)[1]
    srow = int(np.round(float(row['shift_um']) / pitch))
    ns_v = data.shape[1]
    ns_r = wR.shape[0]
    # both snippets hold the spike sample at index n // 2: aligned on it when the two sets differ in length
    src = np.arange(ns_v) - ns_v // 2 + ns_r // 2
    ok = (src >= 0) & (src < ns_r)
    col = {int(c): j for j, c in enumerate(chR)}
    # found: places in the view's channel list; cols: the columns of the stored mean that belong there
    found = []
    cols = []
    for j, c in enumerate(ch_ids):
        # the reference channel at the same place of the tissue: the view's channel moved by the local shift
        rc = _channel_at(rpos, lpos[c, 0], lpos[c, 1] - srow * pitch)
        k = col.get(rc)
        if rc < 0 or k is None:
            continue
        found.append(j)
        cols.append(k)
    # none of the view's channels is among the channels kept for this reference unit: nothing to draw
    if not found:
        return None
    # the trace is drawn only on the channels the mean file holds: a channel without data is left out, because a
    # flat line there would read as "the reference unit is silent on this channel"
    out = np.zeros((ns_v, len(found)), np.float64)
    out[ok] = np.asarray(wR, dtype=np.float64)[src[ok]][:, cols]
    out = out[np.newaxis]
    if raw_filter is not None:
        out = np.asarray(raw_filter(out))
    rb = Bunch(data=out, channel_ids=ch_ids[found], channel_positions=np.asarray(bunch.channel_positions)[found],
               masks=np.ones((1, len(found))), alpha=1., ref_id=int(rid), factor=1., lag=0,
               n_channels_found=len(found))
    # phy pairs the labels with the channel ids by their place in the list
    labels = bunch.get('channel_labels')
    if labels is not None:
        rb.channel_labels = [labels[j] for j in found]
    return rb


def wrap_waveform_view(view, matcher, state):
    """Wrap this WaveformView's get_clusters_data so it appends the partner Bunch when state['on'] is True.
    phy's own Bunches are returned as they are: nothing is written into them."""
    original = view.get_clusters_data
    warned = []

    def get_clusters_data(*args, **kwargs):
        bunchs = original(*args, **kwargs)
        if not state.get('on') or not bunchs or matcher.match is None:
            return bunchs
        try:
            b0 = bunchs[0]
            kind = view.waveforms_type
            lid = int(view.cluster_ids[0])
            if kind == 'templates':
                rb = partner_bunch(matcher, b0, lid)
            elif kind in ('waveforms', 'mean_waveforms'):
                rb = partner_bunch_raw(matcher, b0, lid, state.get('filter'))
            else:
                return bunchs
            if rb is None:
                return bunchs
            rb.index = len(bunchs)
            # overlaid on L whatever the overlap setting: same horizontal slot as L
            rb.offset = b0.offset
            rb.n_clu = b0.n_clu
            rb.color = (1., 1., 1., 1.)
            # marks the trace for get_data_bounds below
            rb.cd_partner = True
            state['last'] = dict(ref_id=rb.ref_id, factor=rb.factor, lag=rb.lag, kind=kind)
            return list(bunchs) + [rb]
        except Exception:
            if not warned:
                warned.append(1)
                logger.warning('ConcatenateDays: candidate trace failed (shown once):\n%s', traceback.format_exc())
            return bunchs

    original_bounds = view._get_data_bounds

    def get_data_bounds(bunchs):
        # phy fixes the amplitude scale of this view once, at its first plot, from everything it draws. The white
        # trace is left out of that, so phy's own waveforms are drawn at the size phy alone gives them.
        own = [b for b in bunchs if not b.get('cd_partner')]
        return original_bounds(own or bunchs)

    view.get_clusters_data = get_clusters_data
    view._cd_original_get_clusters_data = original
    view._get_data_bounds = get_data_bounds
    return view
