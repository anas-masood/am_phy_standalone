"""python -m phy.am_match match <setA_dir> <setB_dir> --out <out_dir>

Reads both sort folders (read-only; phy-writable files are copied first), matches set B against set A and writes
the tables into out_dir. Set A is the curated reference.

For the ConcatenateDays plugin:
    python -m phy.am_match reference <open sort folder> <curated sort folder>   the pointer to the reference
    python -m phy.am_match waves <open sort folder>                             mean raw waveforms of the reference
                                                                                (reads its raw binary, read-only).
                                                                                Optional: the plugin builds them at
                                                                                the start of phy when they are missing"""
import os
import sys
import csv
import time
import argparse
import numpy as np

from . import loading as ld
from . import descriptors as de
from . import shift as sh
from . import score as sc
from . import match as mt
from . import api

# weightings of (w, p, a) compared; the one with the highest AUC of real against null best scores is used
WEIGHTINGS = ((0.5, 0.25, 0.25), (0.4, 0.4, 0.2), (0.34, 0.33, 0.33), (0.3, 0.5, 0.2))


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(header)
        for r in rows:
            wr.writerow([round(x, 4) if isinstance(x, (float, np.floating)) else x for x in r])


def run(dirA, dirB, out):
    T0 = time.perf_counter()
    timing = []

    def tick(name, t):
        timing.append((name, time.perf_counter() - t))
        print("%-28s %7.2f s" % (name, timing[-1][1]), flush=True)

    os.makedirs(out, exist_ok=True)
    checks = []

    # ---- 0 and 1: reference A (snapshot, load, descriptors) and live set B from arrays
    t = time.perf_counter()
    ref = api.Reference.from_folder(dirA, os.path.join(out, "copied_files", "A"))
    for f, mtime in sorted(ref.mtimes.items()):
        checks.append(("A", "mtime_used " + f, ld.fmt_time(mtime)))
    tick("1_reference_A_load_and_descriptors", t)
    t = time.perf_counter()
    cdirB = os.path.join(out, "copied_files", "B", "snapshot")
    for f, mtime, att in ld.snapshot(dirB, cdirB):
        checks.append(("B", "mtime_used " + f, ld.fmt_time(mtime) + " retries=" + str(att)))
    xB = ld.load_sort(dirB, cdirB)
    tick("0_load_B", t)
    t = time.perf_counter()
    live = api.LiveSet(xB["spike_times"], xB["spike_clusters"], xB["spike_templates"], xB["amplitudes"], xB["pos"],
                       xB["sess_starts"], templates=xB["templates"], winv=xB["winv"], sess_names=xB["sess_names"])
    tick("1_live_B_descriptors", t)
    data = {"A": ref.arrays, "B": xB}
    labels = {"A": ref.labels, "B": ld.read_labels(cdirB)}
    for s, d in (("A", dirA), ("B", dirB)):
        x = data[s]
        checks.append((s, "folder", d))
        for k in ("templates", "winv", "pos", "spike_times", "spike_templates", "amplitudes", "spike_clusters"):
            checks.append((s, "shape/dtype " + k, str(x[k].shape) + " " + str(x[k].dtype)))
        checks.append((s, "sessions (storage order)", " ".join("%s@%d" % (n, a) for n, a in zip(x["sess_names"], x["sess_starts"]))))
        g = labels[s]["group"]
        checks.append((s, "labels", "good=%d noise=%d mua=%d quality_values=%d" % (
            sum(v == "good" for v in g.values()), sum(v == "noise" for v in g.values()),
            sum(v == "mua" for v in g.values()), len(labels[s]["quality"]))))
    A = data["A"]
    B = data["B"]
    for k in ("chmap", "pos", "shanks"):
        same = np.array_equal(A[k], B[k])
        checks.append(("AB", k + " identical", str(same)))
        if not same:
            raise RuntimeError(k + " differs between the sets; matching assumes one probe layout")
    pos = A["pos"]
    dA = ref.desc
    dB = live.desc
    for s, d in (("A", dA), ("B", dB)):
        checks.append((s, "n clusters", str(len(d["ids"]))))
        checks.append((s, "clusters with an uninformative ACG (< %d pairs)" % de.ACG_MIN_PAIRS, str(int((~d["acg_ok"]).sum()))))
    nA = len(dA["ids"])
    nB = len(dB["ids"])

    # ---- 2-3: terms, first shift, sigmas, refined shift (inside Match)
    t = time.perf_counter()
    sub = []
    m = api.Match(live, ref, weights=api.REFINE_WEIGHTS, timing=sub)
    for k, v in sub:
        timing.append(("2_" + k, v))
    tick("2_match_build", t)
    W, OFF, LAG, Aterm = m.W, m.OFF, m.LAG, m.A
    rows1, rows2, lo, hi = m.rows1, m.rows2, m.lo, m.hi
    cand_depth, disp, wt = m.cand
    g1 = sh.kde_peaks(disp, wt)
    shiftA = m.shiftR
    checks.append(("AB", "sigma_x_um (1.4826 MAD of dx, mutual best on w and a only)", "%.2f" % m.sigma[0]))
    checks.append(("AB", "sigma_y_um (1.4826 MAD of dy - first shift, same pairs)", "%.2f" % m.sigma[1]))
    checks.append(("AB", "n pairs for the sigmas", str(m.sigma_n)))

    # ---- 4: weightings, chosen by the AUC of real against null best scores (decided before looking at labels)
    t = time.perf_counter()
    wrows = []
    best_w = None
    best_auc = -1.0
    for wts in WEIGHTINGS:
        m.set_weights(wts)
        real = m.bestR[np.isfinite(m.bestR)]
        null = np.concatenate(m.nulls)
        auc = sc.auc(real, null)
        mi_, mj_ = mt.mutual_best(m.S)
        wrows.append(["%.2f/%.2f/%.2f" % wts, m.cut, int((real >= m.cut).sum()), len(real), len(mi_),
                      int((m.S[mi_, mj_] >= m.cut).sum()), auc])
        if auc > best_auc:
            best_auc = auc
            best_w = wts
    m.set_weights(best_w)
    for r in wrows:
        r.append(r[0] == "%.2f/%.2f/%.2f" % best_w)
    write_csv(os.path.join(out, "weightings.csv"),
              ["weights_w_p_a", "cut", "n_A_above_cut", "n_A", "n_mutual_best", "n_mutual_best_above_cut",
               "auc_real_vs_null", "chosen"], wrows)
    S, P, RES, DX, cut, nulls = m.S, m.P, m.RES, m.DX, m.cut, m.nulls
    AMPR, RATR = sc.ratios(dA, dB)
    bestA, secA, jA = mt.best_second(S)
    bestB, secB, iB = mt.best_second(S.T)
    mi0, mj0 = mt.mutual_best(S)
    disp2 = dB["cy"][mj0] - dA["cy"][mi0]
    g2 = sh.kde_peaks(disp2, S[mi0, mj0])
    tick("4_weightings_scores_null_cut", t)

    # ---- 5: tables
    t = time.perf_counter()
    gA = labels["A"]["group"]
    qA = labels["A"]["quality"]
    gB = labels["B"]["group"]
    qB = labels["B"]["quality"]
    idA = dA["ids"]
    idB = dB["ids"]
    findA = np.array([gA.get(int(c)) == "good" and int(c) in qA for c in idA])

    def labA(i):
        c = int(idA[i])
        if findA[i]:
            return "find"
        return gA.get(c, "none")

    # shift tables
    srows = []
    for stage, rr in (("first_candidates", rows1), ("refined_mutual_best", rows2)):
        for r in rr:
            srows.append([stage, r["depth_from_um"], r["depth_to_um"], r["center_um"], r["n_pairs"], r["weight_sum"],
                          r["peak_um"], r["peak_height"], r["next_peak_height"], r["peak_over_next"], r["used"]])
    for stage, g, n in (("first_candidates_all_depths", g1, len(disp)), ("final_mutual_best_all_depths", g2, len(disp2))):
        srows.append([stage, lo, hi, (lo + hi) / 2, n, "", g[1], g[2], g[3], g[2] / g[3] if g[3] > 0 else np.inf, ""])
    write_csv(os.path.join(out, "shift_by_depth.csv"),
              ["stage", "depth_from_um", "depth_to_um", "center_um", "n_pairs", "weight_sum", "peak_um", "peak_height",
               "next_peak_height", "peak_over_next", "used"], srows)

    # candidates, both directions
    def cand_rows(src):
        M = S if src == "A" else S.T
        ids_s, ids_d = (idA, idB) if src == "A" else (idB, idA)
        g_s, q_s, g_d, q_d = (gA, qA, gB, qB) if src == "A" else (gB, qB, gA, qA)
        d_s, d_d = (dA, dB) if src == "A" else (dB, dA)
        rows = []
        for i, top in enumerate(mt.topk(M, 5)):
            for r, j in enumerate(top):
                a_, b_ = (i, j) if src == "A" else (j, i)
                rows.append([int(ids_s[i]), g_s.get(int(ids_s[i]), ""), q_s.get(int(ids_s[i]), ""), round(float(d_s["cy"][i]), 1),
                             r + 1, int(ids_d[j]), g_d.get(int(ids_d[j]), ""), q_d.get(int(ids_d[j]), ""),
                             M[i, j], W[a_, b_], P[a_, b_], Aterm[a_, b_], M[i, j] >= cut,
                             DX[a_, b_], RES[a_, b_], shiftA[a_], int(OFF[a_, b_]), int(LAG[a_, b_]),
                             AMPR[a_, b_], RATR[a_, b_], d_s["refractory"][i], d_d["refractory"][j]])
        return rows

    chead = ["src_id", "src_group", "src_quality", "src_depth_um", "rank", "cand_id", "cand_group", "cand_quality",
             "score", "w", "p", "a", "above_cut", "dx_um", "dy_minus_shift_um", "shift_um", "row_offset", "lag_samples",
             "amp_ratio_B_over_A", "rate_ratio_B_over_A", "src_refractory", "cand_refractory"]
    write_csv(os.path.join(out, "candidates_A_to_B.csv"), chead, cand_rows("A"))
    write_csv(os.path.join(out, "candidates_B_to_A.csv"), chead, cand_rows("B"))

    mi, mj = mt.mutual_best(S)
    write_csv(os.path.join(out, "mutual_best.csv"),
              ["A_id", "A_group", "A_quality", "B_id", "B_group", "B_quality", "score", "w", "p", "a", "above_cut",
               "A_depth_um", "dy_minus_shift_um", "amp_ratio_B_over_A", "rate_ratio_B_over_A"],
              [[int(idA[i]), gA.get(int(idA[i]), ""), qA.get(int(idA[i]), ""), int(idB[j]), gB.get(int(idB[j]), ""),
                qB.get(int(idB[j]), ""), S[i, j], W[i, j], P[i, j], Aterm[i, j], S[i, j] >= cut, dA["cy"][i], RES[i, j],
                AMPR[i, j], RATR[i, j]] for i, j in zip(mi, mj)])

    # null and cut
    nrows = [["cut", "", cut, "", ""]]
    names = ["null_plus150", "null_minus150"]
    real = bestA[np.isfinite(bestA)]
    for nm, v in list(zip(names, nulls)) + [("null_pooled", np.concatenate(nulls)), ("real_best_A", real)]:
        nrows.append([nm, len(v), np.median(v), float(np.mean(v >= cut)), int((v >= cut).sum())])
        for q in (5, 25, 50, 75, 95):
            nrows.append([nm + "_pct%d" % q, len(v), float(np.percentile(v, q)), "", ""])
    write_csv(os.path.join(out, "null_and_cut.csv"), ["what", "n", "value_or_median", "fraction_above_cut", "n_above_cut"], nrows)

    # units to find
    rows_find = np.where(findA)[0]
    stat = mt.status(S, cut, rows_find)
    best_of = {i: jA[i] for i in rows_find}
    urows = []
    for i, st in zip(rows_find[np.argsort(dA["cy"][rows_find])], [stat[k] for k in np.argsort(dA["cy"][rows_find])]):
        j = jA[i]
        top = mt.topk(S[i:i + 1], 2)[0]
        j2 = top[1] if len(top) > 1 else -1
        # flagged whatever the scores: two units to find pointing to one B cluster is the merge signal
        shared = [int(idA[k]) for k in rows_find if k != i and best_of[k] == j and j >= 0]
        cB = int(idB[j]) if j >= 0 else ""
        urows.append([int(idA[i]), qA.get(int(idA[i])), dA["cy"][i], int(dA["nsp"][i]), dA["rate"][i], dA["refractory"][i],
                      st, int((S[i] >= cut).sum()), cB, gB.get(cB, "") if cB != "" else "", qB.get(cB, "") if cB != "" else "",
                      bestA[i], W[i, j] if j >= 0 else np.nan, P[i, j] if j >= 0 else np.nan, Aterm[i, j] if j >= 0 else np.nan,
                      int(idB[j2]) if j2 >= 0 else "", secA[i], bestA[i] - secA[i],
                      bool(j >= 0 and iB[j] == i), " ".join(str(x) for x in shared),
                      dB["refractory"][j] if j >= 0 else np.nan, AMPR[i, j] if j >= 0 else np.nan, RATR[i, j] if j >= 0 else np.nan,
                      RES[i, j] if j >= 0 else np.nan, shiftA[i]])
    uhead = ["A_id", "A_stars", "A_depth_um", "A_n_spikes", "A_rate_hz", "A_refractory", "status", "n_B_above_cut",
             "best_B_id", "best_B_group", "best_B_quality", "score", "w", "p", "a", "runner_up_B_id", "runner_up_score",
             "margin", "mutual_best", "shares_best_B_with_A", "best_B_refractory", "amp_ratio_B_over_A",
             "rate_ratio_B_over_A", "dy_minus_shift_um", "shift_um"]
    write_csv(os.path.join(out, "units_to_find.csv"), uhead, urows)

    # B classes
    cls, iBest, bB = mt.b_class(S, cut, labA)
    labelled_depth = np.array([dA["cy"][k] for k in range(nA) if int(idA[k]) in gA])
    d_lo, d_hi = float(labelled_depth.min()), float(labelled_depth.max())
    sB = sh.interpolate(rows2, dB["cy"])
    sB = sh.interpolate(rows2, dB["cy"] - sB)
    depthB_corr = dB["cy"] - sB
    inside = (depthB_corr >= d_lo) & (depthB_corr <= d_hi)
    brows = []
    for k in range(nB):
        i = iBest[k]
        brows.append([int(idB[k]), gB.get(int(idB[k]), ""), qB.get(int(idB[k]), ""), dB["cy"][k], depthB_corr[k], bool(inside[k]),
                      cls[k], int(idA[i]) if i >= 0 else "", gA.get(int(idA[i]), "") if i >= 0 else "",
                      qA.get(int(idA[i]), "") if i >= 0 else "", bB[k], bB[k] >= cut if np.isfinite(bB[k]) else False,
                      secB[k], dB["refractory"][k]])
    write_csv(os.path.join(out, "b_classes.csv"),
              ["B_id", "B_group", "B_quality", "B_depth_um", "B_depth_shift_corrected_um", "inside_A_labelled_range",
               "class", "best_A_id", "best_A_group", "best_A_quality", "best_score", "above_cut", "second_score",
               "B_refractory"], brows)

    # label consistency
    lrows = []
    for k in range(nB):
        if gB.get(int(idB[k])) != "good":
            continue
        i = iBest[k]
        la = "no_candidate" if i < 0 else gA.get(int(idA[i]), "unlabelled")
        lrows.append(["B_good_to_best_A", int(idB[k]), int(idA[i]) if i >= 0 else "", la, bB[k], bool(bB[k] >= cut)])
    for i in rows_find:
        j = jA[i]
        if j < 0 or int(idB[j]) not in gB:
            continue
        lrows.append(["A_find_to_best_B_labelled", int(idA[i]), int(idB[j]), gB[int(idB[j])], bestA[i], bool(bestA[i] >= cut)])
    write_csv(os.path.join(out, "label_consistency.csv"),
              ["direction", "src_id", "best_partner_id", "partner_label", "score", "above_cut"], lrows)

    # 43 / 37 and checks
    def rank_info(M, i, j):
        row = M[i]
        if not np.isfinite(row[j]):
            return ["out_of_reach", np.nan, np.nan, np.nan]
        other = np.delete(row, j)
        bo = other.max()
        return [int((row > row[j]).sum()) + 1, row[j], bo, row[j] - bo]

    if 43 in set(idA.tolist()) and 37 in set(idB.tolist()):
        i43 = int(np.searchsorted(idA, 43))
        j37 = int(np.searchsorted(idB, 37))
        for nm, M in (("score", S), ("w", np.where(np.isfinite(S), W, -np.inf))):
            checks.append(("AB", "A43->B37 under %s: rank, score, best other, margin" % nm, " ".join(str(round(x, 4)) if isinstance(x, float) else str(x) for x in rank_info(M, i43, j37))))
            checks.append(("AB", "B37->A43 under %s: rank, score, best other, margin" % nm, " ".join(str(round(x, 4)) if isinstance(x, float) else str(x) for x in rank_info(M.T, j37, i43))))
    checks.append(("AB", "cut (%.0f %% of null best scores pass)" % (100 * mt.NULL_PASS), "%.4f" % cut))
    checks.append(("A", "depth range of labelled clusters (um)", "%.1f %.1f" % (d_lo, d_hi)))
    checks.append(("AB", "params", "reach %g um; sigma_x %.2f um, sigma_y %.2f um; weights w %.2f, p %.2f, a %.2f; floor %g; window %d rows; "
                   "B row offsets %s; lags +/-%d samples; shift windows %g um wide, %g um step; kde bandwidth %g um; "
                   "ACG cap %d spikes; ACG neutral below %d pairs; null offsets %s um; null pass %.2f" % (
                       sc.REACH, m.sigma[0], m.sigma[1], m.weights[0], m.weights[1], m.weights[2], sc.FLOOR, 2 * sc.HALF + 1,
                       " ".join(str(o) for o in sc.ROW_OFFSETS), sc.MAXLAG, sh.WIN, sh.STEP, sh.BANDWIDTH, de.ACG_MAX_SPIKES,
                       de.ACG_MIN_PAIRS, " ".join("%g" % o for o in mt.NULL_OFFSETS), mt.NULL_PASS)))
    # the copies must still match the source mtimes after the run
    for s, d in (("A", dirA), ("B", dirB)):
        cdir = os.path.join(out, "copied_files", s, "snapshot")
        changed = [f for f in os.listdir(cdir) if abs(os.path.getmtime(os.path.join(d, f)) - os.path.getmtime(os.path.join(cdir, f))) > 1e-3]
        checks.append((s, "source files changed since the snapshot (end of run)", " ".join(changed) if changed else "none"))
    write_csv(os.path.join(out, "checks.csv"), ["set", "check", "value"], checks)
    tick("5_tables", t)

    # data for the report figures
    t = time.perf_counter()
    np.savez(os.path.join(out, "match_data.npz"),
             idsA=idA, idsB=idB, waveA=dA["wave"], waveB=dB["wave"], peakA=dA["peak"], peakB=dB["peak"],
             cyA=dA["cy"], cyB=dB["cy"], acgA=dA["acg"], acgB=dB["acg"], acg_okA=dA["acg_ok"], acg_okB=dB["acg_ok"],
             s_rateA=dA["s_rate"], s_rateB=dB["s_rate"], s_ampA=dA["s_amp"], s_ampB=dB["s_amp"],
             snamesA=np.array(A["sess_names"]), snamesB=np.array(B["sess_names"]), pos=pos, shiftA=shiftA,
             cand_depth=cand_depth, cand_disp=disp, cand_wt=wt, mut_depth=dA["cy"][mi], mut_disp=dB["cy"][mj] - dA["cy"][mi],
             mut_score=S[mi, mj], null_p=nulls[0], null_m=nulls[1], realA=bestA, secA=secA, cut=cut,
             S=S, W=W, P=P, Aterm=Aterm, OFF=OFF, sigma=np.array(m.sigma), weights=np.array(m.weights), sigma_n=m.sigma_n)
    tick("5_save_npz", t)
    timing.append(("total", time.perf_counter() - T0))
    write_csv(os.path.join(out, "timing.csv"), ["step", "seconds"], timing)
    print("total %.1f s" % timing[-1][1], flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m phy.am_match")
    sub = p.add_subparsers(dest="cmd")
    m = sub.add_parser("match")
    m.add_argument("setA")
    m.add_argument("setB")
    m.add_argument("--out", required=True)
    r = sub.add_parser("reference", help="write <open>/concat_match/reference.json for the ConcatenateDays plugin")
    r.add_argument("open_folder")
    r.add_argument("curated_folder")
    r.add_argument("--order", choices=("depth", "stars"), default="depth")
    w = sub.add_parser("waves", help="read the mean raw waveforms of the reference from its raw binary, so the "
                                     "plugin can draw the reference unit over raw and mean waveforms")
    w.add_argument("open_folder")
    w.add_argument("--spikes", type=int, default=None, help="spikes per cluster (default 100, as phy's mean)")
    a = p.parse_args(argv)
    if a.cmd == "reference":
        write_reference(a.open_folder, a.curated_folder, a.order)
        return 0
    if a.cmd == "waves":
        from . import rawmean
        try:
            rawmean.build(a.open_folder, n_spikes=a.spikes or rawmean.N_SPIKES,
                          log=lambda s: print(s, flush=True))
        except rawmean.CannotBuild as e:
            # a reason the user can act on: the message alone, no traceback
            raise SystemExit(str(e))
        return 0
    if a.cmd != "match":
        p.print_help()
        return 1
    run(a.setA, a.setB, a.out)
    return 0


def _same_folder(a, b):
    """True when the two paths are one folder by their text (Windows ignores case; a trailing slash and a relative
    path are resolved). The disk is not asked: a drive that gives no file numbers would make two folders look like
    one, and a wrong refusal is worse here than a match of a set against itself, which only reads."""
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _say(text):
    """print, for a line that holds a path: when the output goes to a file or a pipe, a letter of a folder name
    that its encoding lacks would stop the command at the print. The letter is then written as an escape."""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(text.encode(enc, errors="backslashreplace").decode(enc))


def write_reference(open_folder, curated_folder, order="depth"):
    """Write the one file the plugin reads to know its reference; the folders themselves are only checked.

    open_folder is set 2 (the set phy has open): the folder concat_match is made in it. curated_folder is set 1
    (curated before): it is only read."""
    import json
    for d in (open_folder, curated_folder):
        if not os.path.exists(os.path.join(d, "params.py")):
            raise SystemExit("not a sort folder (no params.py): " + d)
    # the same folder twice would match set 2 against itself: every cluster its own best candidate
    if _same_folder(open_folder, curated_folder):
        raise SystemExit("set 2 and set 1 are the same folder: " + os.path.abspath(open_folder))
    # Swapped folders cannot be told from the other direction of the match, which is a use of its own. So the
    # roles are said before anything is written: the first folder is the only one that is written into.
    _say("set 2, open in phy (concat_match is written into it): " + os.path.abspath(open_folder))
    _say("set 1, curated before (only read):                    " + os.path.abspath(curated_folder))
    out_dir = os.path.join(open_folder, "concat_match")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "reference.json")
    # a file that is already there may carry keys this command does not set ("auto_waves"): they are kept
    cfg = {}
    if os.path.exists(path):
        try:
            with open(path) as f:
                old = json.load(f)
            if isinstance(old, dict):
                cfg = old
        except Exception:
            # a file that cannot be read holds nothing to keep: it is written new
            cfg = {}
    cfg["reference"] = os.path.abspath(curated_folder)
    cfg["order"] = order
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=1)
    os.replace(tmp, path)
    _say("wrote " + path)
    kept = sorted(k for k in cfg if k not in ("reference", "order"))
    if kept:
        # a kept key changes what the plugin does, so it is named with its value
        _say("kept from the file that was there: " + ", ".join("%s = %s" % (k, json.dumps(cfg[k])) for k in kept))
    waves_cmd = 'python -m phy.am_match waves "%s"' % os.path.abspath(open_folder)
    if cfg.get("auto_waves", True):
        _say("the mean raw waveforms of the reference (for the white trace over raw and mean waveforms) are built "
             "at the next start of phy on this folder: about 2 minutes for 1,000 clusters, once.")
        _say("to build them now instead: " + waves_cmd)
    else:
        # the switch of the file that was there is still set: phy's start does not build them
        _say('"auto_waves" is false in this file: the mean raw waveforms of the reference are NOT built at the '
             "start of phy. To build them: " + waves_cmd)


if __name__ == "__main__":
    sys.exit(main())
