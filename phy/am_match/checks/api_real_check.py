"""Check of the api on the real data, against a command-line run.

python api_real_check.py <setA_dir> <setB_dir> <cli_out_dir> <check_out_dir>

1. Reference A built from the folder (snapshot copies in check_out_dir), saved to and reloaded from a cache; stale?
2. LiveSet B from arrays (spike_clusters from a fresh snapshot copy); Match with the weighting chosen by the CLI run.
3. Best A partner and score of every B cluster equal to the CLI's b_classes.csv.
4. update() of 1, 3 and 20 ids with unchanged spikes: timed, and the scores must not change.
Writes api_check.csv into check_out_dir."""
import os
import sys
import csv
import time
import numpy as np

from phy.am_match import api
from phy.am_match import loading as ld


def main(dirA, dirB, cli_out, out):
    rows = []
    os.makedirs(out, exist_ok=True)
    t = time.perf_counter()
    ref = api.Reference.from_folder(dirA, os.path.join(out, "ref_build"))
    rows.append(("reference_from_folder_s", round(time.perf_counter() - t, 2)))
    cache = os.path.join(out, "ref_cache")
    t = time.perf_counter()
    ref.save(cache)
    ref2 = api.Reference.load(cache)
    rows.append(("reference_save_load_s", round(time.perf_counter() - t, 2)))
    same = all(np.array_equal(ref.desc[k], ref2.desc[k], equal_nan=True) if ref.desc[k].dtype.kind == "f"
               else np.array_equal(ref.desc[k], ref2.desc[k]) for k in ref.desc)
    rows.append(("cache_roundtrip_identical", same and ref.labels == ref2.labels))
    rows.append(("cache_is_stale", ref2.is_stale()))
    cdir = os.path.join(out, "B_snapshot")
    ld.snapshot(dirB, cdir)
    x = ld.load_sort(dirB, cdir)
    t = time.perf_counter()
    live = api.LiveSet(x["spike_times"], x["spike_clusters"], x["spike_templates"], x["amplitudes"], x["pos"],
                       x["sess_starts"], fs=30000.0, templates=x["templates"], winv=x["winv"])
    rows.append(("liveset_build_s", round(time.perf_counter() - t, 2)))
    with open(os.path.join(cli_out, "weightings.csv")) as f:
        chosen = [r for r in csv.DictReader(f) if r["chosen"] == "True"][0]
    wts = tuple(float(v) for v in chosen["weights_w_p_a"].split("/"))
    t = time.perf_counter()
    m = api.Match(live, ref, weights=api.REFINE_WEIGHTS)
    m.set_weights(wts)
    rows.append(("match_build_s", round(time.perf_counter() - t, 2)))
    with open(os.path.join(cli_out, "b_classes.csv")) as f:
        cli = {int(r["B_id"]): r for r in csv.DictReader(f)}
    n_id = 0
    max_d = 0.0
    n_cls = 0
    for c in live.desc["ids"]:
        r = m.live_row(c)
        cr = cli[int(c)]
        n_id += int(str(r["best_ref_id"]) == cr["best_A_id"])
        max_d = max(max_d, abs(r["score"] - float(cr["best_score"])))
        n_cls += int(r["cls"] == cr["class"])
    rows.append(("best_partner_equal_to_cli", "%d of %d" % (n_id, len(live.desc["ids"]))))
    rows.append(("class_equal_to_cli", "%d of %d" % (n_cls, len(live.desc["ids"]))))
    rows.append(("max_abs_score_difference_vs_cli_csv_rounded_4dp", round(max_d, 6)))
    S0 = m.S.copy()
    rng = np.random.RandomState(0)
    for k in (1, 3, 20):
        ids = rng.choice(live.desc["ids"], k, replace=False)
        t = time.perf_counter()
        m.update(ids)
        rows.append(("update_%d_ids_s" % k, round(time.perf_counter() - t, 3)))
        d = np.nanmax(np.abs(np.where(np.isfinite(S0), S0, 0) - np.where(np.isfinite(m.S), m.S, 0)))
        rows.append(("update_%d_ids_max_abs_score_change" % k, float(d)))
        rows.append(("update_%d_ids_same_reach_mask" % k, bool(np.array_equal(np.isfinite(S0), np.isfinite(m.S)))))
    with open(os.path.join(out, "api_check.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["check", "value"])
        for r in rows:
            wr.writerow(r)
            print(r, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
