"""Figures of a match run: units_to_find.pdf (one unit to find per row) and phase1_summary (panels a-d) with its
caption. Reads match_data.npz and the CSV tables of the run folder; writes into the same folder.

python units_to_find_report.py <out_dir>"""
import os
import sys
import csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

matplotlib.rcParams["font.family"] = "Arial"
matplotlib.rcParams["pdf.fonttype"] = 42
matplotlib.rcParams["ps.fonttype"] = 42
matplotlib.rcParams["font.size"] = 7
for k in ("text.color", "axes.labelcolor", "xtick.color", "ytick.color", "axes.edgecolor"):
    matplotlib.rcParams[k] = "black"
CA = "#1f4e9c"
CB = "#d1711f"


def read(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def fnum(x):
    try:
        return float(x)
    except ValueError:
        return np.nan


def waveform_panel(ax, D, i, j, shift):
    """A (blue) and B (orange) on the channels around A's peak, placed by channel position; B read at the shift."""
    pos = D["pos"]
    ys = np.unique(pos[:, 1])
    pitch = float(np.median(np.diff(ys)))
    xs = np.unique(pos[:, 0])
    pkA = int(D["peakA"][i])
    rowA = int(np.searchsorted(ys, pos[pkA, 1]))
    srow = int(np.round(shift / pitch))
    wA = D["waveA"][i]
    wB = D["waveB"][j] if j >= 0 else None
    scale = 1.6 * pitch / max(np.ptp(wA[:, pkA]), 1e-9)
    ns = wA.shape[0]
    t = np.arange(ns) / ns * 26.0
    for r in range(rowA - 4, rowA + 5):
        if r < 0 or r >= len(ys):
            continue
        for xc in range(len(xs)):
            chA = np.where((pos[:, 1] == ys[r]) & (pos[:, 0] == xs[xc]))[0]
            if len(chA) == 0:
                continue
            x0 = xc * 32.0
            y0 = ys[r]
            ax.plot(x0 + t, y0 + wA[:, chA[0]] * scale, color=CA, lw=0.8)
            rb = r + srow
            if wB is not None and 0 <= rb < len(ys):
                chB = np.where((pos[:, 1] == ys[rb]) & (pos[:, 0] == xs[xc]))[0]
                if len(chB):
                    ax.plot(x0 + t, y0 + wB[:, chB[0]] * scale, color=CB, lw=0.8)
    ax.set_xticks([])
    ax.set_ylabel("Depth in A (um)")
    ax.set_title("Waveforms (B read %+.0f um)" % shift, fontsize=7)
    ax.set_box_aspect(1)


def session_x(names_a, names_b):
    """Sessions in date order: A first, then B; returns the storage indices in date order for each set."""
    oa = np.argsort(np.array(names_a))
    ob = np.argsort(np.array(names_b))
    return oa, ob


def units_pdf(out, D, units):
    oa, ob = session_x(D["snamesA"], D["snamesB"])
    idsA = list(D["idsA"])
    idsB = list(D["idsB"])
    rows_per_page = 4
    pdf = PdfPages(os.path.join(out, "units_to_find.pdf"))
    for p0 in range(0, len(units), rows_per_page):
        fig = plt.figure(figsize=(8.27, 11.69))
        for r, u in enumerate(units[p0:p0 + rows_per_page]):
            i = idsA.index(int(u["A_id"]))
            j = idsB.index(int(u["best_B_id"])) if u["best_B_id"] != "" else -1
            shift = float(u["shift_um"])
            y = 0.97 - (r + 1) * 0.235
            ax1 = fig.add_axes([0.06, y + 0.03, 0.19, 0.18])
            waveform_panel(ax1, D, i, j, shift)
            ax2 = fig.add_axes([0.31, y + 0.03, 0.17, 0.17])
            lag = np.arange(100) + 0.5
            ax2.plot(lag, D["acgA"][i], color=CA, lw=0.9, label="A %s" % u["A_id"])
            if j >= 0:
                ax2.plot(lag, D["acgB"][j], color=CB, lw=0.9, label="B %s" % u["best_B_id"])
            ax2.set_xlabel("Lag (ms)")
            ax2.set_ylabel("ACG (count / mean)")
            ax2.set_xlim(0, 100)
            ax2.set_ylim(bottom=0)
            ax2.legend(frameon=False, fontsize=6)
            ax2.set_box_aspect(1)
            ax3 = fig.add_axes([0.55, y + 0.03, 0.17, 0.17])
            nA = len(oa)
            xa = np.arange(nA)
            xb = nA + np.arange(len(ob))
            ax3.plot(xa, D["s_ampA"][i][oa], "o-", color=CA, ms=2.5, lw=0.8)
            if j >= 0:
                ax3.plot(xb, D["s_ampB"][j][ob], "o-", color=CB, ms=2.5, lw=0.8)
            ax3.axvline(nA - 0.5, color="0.5", lw=0.6, ls=":")
            ax3.set_ylabel("Mean amplitude (a.u., solid)")
            ax3.set_xlabel("Session (date order; dotted = set border)")
            ax3.set_xticks(np.concatenate([xa, xb]))
            labs = [str(D["snamesA"][k])[4:] for k in oa] + [str(D["snamesB"][k])[4:] for k in ob]
            ax3.set_xticklabels(labs, rotation=90, fontsize=5)
            ax3b = ax3.twinx()
            ax3b.plot(xa, D["s_rateA"][i][oa], "s--", color=CA, ms=2, lw=0.6)
            if j >= 0:
                ax3b.plot(xb, D["s_rateB"][j][ob], "s--", color=CB, ms=2, lw=0.6)
            ax3b.set_ylabel("Rate (Hz, dashed)")
            ax3.set_box_aspect(1)
            ax3b.set_box_aspect(1)
            txt = ["A %s  (%s stars, depth %.0f um)" % (u["A_id"], u["A_stars"], fnum(u["A_depth_um"])),
                   "best B %s  label: %s %s" % (u["best_B_id"], u["best_B_group"] or "none", ("q" + u["best_B_quality"]) if u["best_B_quality"] else ""),
                   "status: %s   (B above cut: %s)" % (u["status"], u["n_B_above_cut"]),
                   "score %.3f   w %.3f  p %.3f  a %s" % (fnum(u["score"]), fnum(u["w"]), fnum(u["p"]),
                                                       "neutral" if np.isnan(fnum(u["a"])) else "%.3f" % fnum(u["a"])),
                   "runner-up B %s  %.3f  (margin %.3f)" % (u["runner_up_B_id"], fnum(u["runner_up_score"]), fnum(u["margin"])),
                   "mutual best: %s" % u["mutual_best"],
                   "refractory A %.3f   B %.3f" % (fnum(u["A_refractory"]), fnum(u["best_B_refractory"])),
                   "amp ratio B/A %.2f   rate ratio %.2f" % (fnum(u["amp_ratio_B_over_A"]), fnum(u["rate_ratio_B_over_A"])),
                   "dy - shift %.1f um" % fnum(u["dy_minus_shift_um"])]
            if u["shares_best_B_with_A"]:
                txt.append("SHARES best B with A " + u["shares_best_B_with_A"])
            fig.text(0.80, y + 0.20, "\n".join(txt), va="top", fontsize=6.5, linespacing=1.5)
        fig.text(0.06, 0.985, "Units to find (A good with stars), by depth. Blue = A, orange = best B candidate. Cut = %.3f." % float(D["cut"]),
                 fontsize=8)
        pdf.savefig(fig)
        plt.close(fig)
    pdf.close()


def summary(out, D, units, lab, shift_rows):
    fig, axs = plt.subplots(2, 2, figsize=(6.26, 6.26))
    ax = axs[0, 0]
    ax.scatter(D["cand_depth"], D["cand_disp"], s=1, color="0.75", lw=0, label="Candidate pairs")
    ax.scatter(D["mut_depth"], D["mut_disp"], s=3, color="black", lw=0, label="Mutual best")
    o = np.argsort(D["cyA"])
    ax.plot(D["cyA"][o], D["shiftA"][o], color="#c0392b", lw=1.2, label="Fitted shift")
    ax.set_ylim(-100, 100)
    ax.set_xlabel("Depth in A (um)")
    ax.set_ylabel("Displacement B - A (um)")
    ax.legend(frameon=False, fontsize=6, loc="lower right")
    ax = axs[0, 1]
    bins = np.linspace(0, 1, 51)
    real = D["realA"][np.isfinite(D["realA"])]
    null = np.concatenate([D["null_p"], D["null_m"]])
    ax.hist(null, bins, density=True, histtype="step", color="0.4", label="Null (+/-150 um)")
    ax.hist(real, bins, density=True, histtype="step", color="black", lw=1.2, label="Real")
    ax.axvline(float(D["cut"]), color="#c0392b", lw=1, label="Cut")
    ax.set_xlabel("Best score of an A cluster")
    ax.set_ylabel("Density")
    ax.legend(frameon=False, fontsize=6, loc="upper left")
    ax = axs[1, 0]
    mk = {"one": ("o", "black"), "several": ("^", "#7f7f7f"), "weak": ("s", "#2e86c1"), "none": ("x", "#c0392b")}
    for st, (m, c) in mk.items():
        sel = [u for u in units if u["status"] == st]
        ax.scatter([fnum(u["score"]) for u in sel], [fnum(u["runner_up_score"]) for u in sel], marker=m, color=c, s=14,
                   label="%s (%d)" % (st, len(sel)))
    ax.plot([0.5, 1], [0.5, 1], color="0.6", lw=0.6, ls=":")
    ax.axvline(float(D["cut"]), color="#c0392b", lw=0.8)
    ax.set_xlim(0.5, 1)
    ax.set_ylim(0.5, 1)
    ax.set_xlabel("Best score")
    ax.set_ylabel("Second-best score")
    ax.legend(frameon=False, fontsize=6, loc="upper left")
    ax = axs[1, 1]
    cats = []
    for direction, name in (("B_good_to_best_A", "B good: best A is"), ("A_find_to_best_B_labelled", "A find: best B is")):
        rr = [x for x in lab if x["direction"] == direction]
        for pl in sorted(set(x["partner_label"] for x in rr)):
            n = sum(x["partner_label"] == pl for x in rr)
            na = sum(x["partner_label"] == pl and x["above_cut"] == "True" for x in rr)
            cats.append(("%s %s" % (name, pl), n, na))
    yy = np.arange(len(cats))
    ax.barh(yy, [c[1] for c in cats], color="0.8", label="All")
    ax.barh(yy, [c[2] for c in cats], color="black", label="Above cut")
    ax.set_yticks(yy)
    ax.set_yticklabels([c[0] for c in cats])
    ax.invert_yaxis()
    ax.set_xlabel("Clusters")
    ax.legend(frameon=False, fontsize=6, loc="lower right")
    for a, l in zip(axs.ravel(), "abcd"):
        a.set_box_aspect(1)
        a.text(-0.28, 1.04, l, transform=a.transAxes, fontsize=10, fontweight="bold")
        a.spines["top"].set_visible(False)
        a.spines["right"].set_visible(False)
    fig.tight_layout()
    for ext in ("png", "pdf", "eps"):
        fig.savefig(os.path.join(out, "phase1_summary." + ext), dpi=300)
    plt.close(fig)
    return cats


def date_range(names):
    """'YYYY-MM-DD to YYYY-MM-DD' from session names that are dates (YYYYMMDD)."""
    d = sorted(str(x) for x in names)
    f = lambda s: "%s-%s-%s" % (s[:4], s[4:6], s[6:8])
    return "%s to %s, %d sessions" % (f(d[0]), f(d[-1]), len(d))


def caption(out, D, units, cats, shift_rows):
    used = [r for r in shift_rows if r["stage"] == "refined_mutual_best" and r["used"] == "True"]
    pk = [fnum(r["peak_um"]) for r in used]
    nst = {s: sum(u["status"] == s for u in units) for s in ("one", "several", "weak", "none")}
    real = D["realA"][np.isfinite(D["realA"])]
    null = np.concatenate([D["null_p"], D["null_m"]])
    cut = float(D["cut"])
    wt = D["weights"]
    sg = D["sigma"]
    txt = ("Figure | Matching the units of set B to the curated units of set A. "
           "a, Displacement along the shank (set B minus set A, um) of candidate pairs (gray; waveform term >= 0.9, "
           "auto-correlogram term >= 0.5, within 100 um) and of mutual-best pairs under the final score (black) against "
           "the depth of the A cluster; red, the shift fitted as the mode of a weighted kernel density in 600 um windows "
           "(300 um step), interpolated across depth. The refined window peaks range from %.1f to %.1f um (%d windows). "
           "b, Distribution of the best score of each A cluster against set B (black, n = %d) and against set B displaced "
           "by +150 and -150 um on top of the shift (gray, null, n = %d); red, the cut passed by 5 %% of the null best "
           "scores (%.3f). %d of %d A clusters (%.1f %%) have a best score above the cut. "
           "c, Second-best against best score for the units to find (A clusters labelled good with a star rating, n = %d), "
           "by status: one (best B is mutual best and the only B above the cut), several (two or more B above the cut), "
           "weak (best B is mutual best but below the cut), none (all others); red line, the cut. "
           "One: %d, several: %d, weak: %d, none: %d. "
           "d, Label consistency: for B clusters labelled good, the label of their best A partner; for units to find whose "
           "best B partner carries a label, that label (gray, all; black, best score above the cut). This checks labels, "
           "not pairs. Counts: %s. "
           "Abbreviations: A, set A (%s, curated reference); B, set B (%s); score, weighted geometric mean of the "
           "waveform term (Pearson correlation of unwhitened template waveforms around the peak channel, weight %.2f), "
           "the position term (Gaussian of the lateral distance, sigma %.1f um, and of the vertical distance after the "
           "shift, sigma %.1f um, sigmas = 1.4826 x median absolute deviation over %d pairs chosen without the position "
           "term, not below 10 um; weight %.2f) and the auto-correlogram term (correlation of auto-correlograms 0-100 ms, weight %.2f, "
           "left out when too few spikes), each floored at 0.05; weights chosen by the area under the receiver operating "
           "characteristic curve of real against null best scores." % (
               min(pk), max(pk), len(used), len(real), len(null), cut, int((real >= cut).sum()), len(real),
               100.0 * (real >= cut).mean(), len(units), nst["one"], nst["several"], nst["weak"], nst["none"],
               "; ".join("%s %d (%d above the cut)" % c for c in cats),
               date_range(D["snamesA"]), date_range(D["snamesB"]), wt[0], sg[0], sg[1], int(D["sigma_n"]), wt[1], wt[2]))
    with open(os.path.join(out, "phase1_caption.txt"), "w") as f:
        f.write(txt + "\n")


def main(out):
    D = np.load(os.path.join(out, "match_data.npz"))
    units = sorted(read(os.path.join(out, "units_to_find.csv")), key=lambda u: fnum(u["A_depth_um"]))
    lab = read(os.path.join(out, "label_consistency.csv"))
    shift_rows = read(os.path.join(out, "shift_by_depth.csv"))
    units_pdf(out, D, units)
    cats = summary(out, D, units, lab, shift_rows)
    caption(out, D, units, cats, shift_rows)


if __name__ == "__main__":
    main(sys.argv[1])
