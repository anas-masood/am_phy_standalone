"""Snapshot copies of the files phy rewrites, and loading a sort folder into arrays.

Never np.memmap / mmap_mode: phy may hold the files open and a mapped file blocks its save.
Never pc_features.npy, never the binary."""
import os
import csv
import time
import shutil
import numpy as np

# files phy may rewrite while the user curates
PHY_WRITABLE_PREFIX = "cluster_"
# The one file the plugin ConcatenateDays itself may add to the folder of set 1: the notes written from set 2 on
# units of set 1. It is no part of the curation of set 1, so it is neither copied into the snapshot nor watched:
# a note must not make the cache of set 1 look out of date (a rebuild reads every spike of set 1).
MATCH_COMMENT_FILE = "cluster_match_comment.tsv"


def copy_stable(src, dst_dir):
    """Copy one file; its modification time must be the same before and after (one retry)."""
    for attempt in range(2):
        m0 = os.path.getmtime(src)
        dst = os.path.join(dst_dir, os.path.basename(src))
        # copied next to its place, then moved: a second reader of the cache never meets half a copy
        tmp = dst + ".tmp"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        m1 = os.path.getmtime(src)
        if m0 == m1:
            return dst, m0, attempt
    raise RuntimeError("modification time changed twice during the copy: " + src)


def snapshot(folder, dst_dir):
    """Copy spike_clusters.npy and every cluster_*.tsv of a sort folder. Returns [(file, mtime, retries)]."""
    os.makedirs(dst_dir, exist_ok=True)
    names = ["spike_clusters.npy"]
    names += sorted(f for f in os.listdir(folder) if f.startswith(PHY_WRITABLE_PREFIX) and f.endswith(".tsv") and
                    f != MATCH_COMMENT_FILE)
    out = []
    for f in names:
        dst, mt, att = copy_stable(os.path.join(folder, f), dst_dir)
        out.append((f, mt, att))
    return out


def read_tsv(path):
    """A phy cluster_*.tsv as {cluster_id: value} (empty values dropped)."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, "r") as f:
        rd = csv.reader(f, delimiter="\t")
        next(rd)
        for row in rd:
            if len(row) < 2 or row[1].strip() == "":
                continue
            out[int(row[0])] = row[1].strip()
    return out


def read_labels(copy_dir, names=None):
    """Labels from the snapshot copies. 'unsorted' counts as no label.

    names: the files this snapshot copied. A label file of copy_dir that is not among them is a copy left by an
    earlier reference or an earlier state of this one, and is read as absent. None reads whatever is there."""
    def read(name):
        if names is not None and name not in names:
            return {}
        return read_tsv(os.path.join(copy_dir, name))

    group = read("cluster_group.tsv")
    group = {k: v for k, v in group.items() if v != "unsorted"}
    quality = read("cluster_quality.tsv")
    return dict(group=group,
                quality=quality,
                comment=read("cluster_comment.tsv"),
                KSLabel=read("cluster_KSLabel.tsv"))


def read_sessions(folder):
    """Session start samples (ascending) and their names. Sessions are stored newest first,
    so date order is the reverse of storage order; date_order gives the storage indices in date order."""
    with open(os.path.join(folder, "eventmarkers.txt")) as f:
        starts = np.array([int(float(x)) for x in f.read().split()], dtype=np.int64)
    with open(os.path.join(folder, "eventmarkernames.txt")) as f:
        names = [x.strip() for x in f.read().split()]
    date_order = np.argsort(np.array(names))
    return starts, names, date_order


def load_sort(folder, copy_dir):
    """Arrays of one sort. spike_clusters comes from the snapshot copy; the rest is read in full."""
    x = {}
    x["templates"] = np.load(os.path.join(folder, "templates.npy"))
    x["winv"] = np.load(os.path.join(folder, "whitening_mat_inv.npy"))
    x["chmap"] = np.load(os.path.join(folder, "channel_map.npy")).ravel()
    x["pos"] = np.load(os.path.join(folder, "channel_positions.npy")).astype(np.float64)
    x["shanks"] = np.load(os.path.join(folder, "channel_shanks.npy")).ravel()
    x["spike_times"] = np.load(os.path.join(folder, "spike_times.npy")).ravel()
    x["spike_templates"] = np.load(os.path.join(folder, "spike_templates.npy")).ravel()
    x["amplitudes"] = np.load(os.path.join(folder, "amplitudes.npy")).ravel()
    x["spike_clusters"] = np.load(os.path.join(copy_dir, "spike_clusters.npy")).ravel()
    starts, names, order = read_sessions(folder)
    x["sess_starts"] = starts
    x["sess_names"] = names
    x["sess_date_order"] = order
    return x


def fmt_time(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))
