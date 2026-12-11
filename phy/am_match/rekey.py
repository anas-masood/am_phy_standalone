"""Set 1 was curated again after links were made: what each of its cluster ids became, and what that means for
the links and for the notes that wait in set 2.

phy gives a new id to every cluster that a merge or a split makes, and never uses an id twice. So a cluster id
that set 1 still has holds the spikes it held before, and a link to it stands. An id that is gone has become one
or several new ids. Two copies of spike_clusters.npy tell which: the one kept with the cache of set 1 (as set 1
was when the cache was built) and the one set 1 has now.

    keep_changes   called right before the cache of set 1 is built again (that build replaces the kept copy):
                   writes the map into <set 2>/concat_match/set1_changes.json
    follow_links   the links under the ids set 1 has now
    follow_notes   the same for the notes that have not reached set 1 yet

Rules of follow_links (2026-12-11). A link is kept as it is on the new id only when nothing is open: every
cluster that went into the new id went into it whole, each of them carried a record, and all records say the same
(the same match of set 2, or "no match"). Every other case is not decided here. The link moves to the largest
part of its unit and is marked to confirm again (`again`); a "no match" that is no longer sure is dropped, so
that unit is undecided again.

numpy only. The arrays are loaded fully (never np.memmap / mmap_mode).
"""
import os
import json
import time
import logging
import traceback

import numpy as np

logger = logging.getLogger("phy")

# in <set 2>/concat_match/: one entry per curation of set 1 that changed its ids, oldest first. An entry is kept
# after it was applied (it is the record of what was done to the links); it is never applied twice.
CHANGES_FILE = "set1_changes.json"


def id_map(old_sc, new_sc):
    """What each cluster id that lost spikes became: {old id: [(new id, spikes), ...]}, the largest part first.
    Only the spikes whose id changed are looked at, so the cost follows the size of the curation."""
    old_sc = np.asarray(old_sc).ravel()
    new_sc = np.asarray(new_sc).ravel()
    if old_sc.shape != new_sc.shape:
        raise ValueError("the two spike_clusters arrays do not hold the same spikes (%d and %d)" %
                         (len(old_sc), len(new_sc)))
    changed = np.nonzero(old_sc != new_sc)[0]
    if len(changed) == 0:
        return {}
    old = old_sc[changed].astype(np.int64)
    new = new_sc[changed].astype(np.int64)
    # one number per (old, new) pair, so that one np.unique counts the spikes of every pair
    base = int(new.max()) + 1
    key, count = np.unique(old * base + new, return_counts=True)
    out = {}
    for k, c in zip(key.tolist(), count.tolist()):
        out.setdefault(k // base, []).append((k % base, c))
    for parts in out.values():
        parts.sort(key=lambda p: (-p[1], p[0]))
    return out


def _write(path, obj):
    """Next to its place, forced to the disk, then moved: a stop of the PC never leaves half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_changes(path):
    """The entries of set1_changes.json, oldest first; [] when there is no file."""
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return list(json.load(f).get("changes", []))


def write_changes(path, entries):
    _write(path, dict(changes=entries))


def entry_map(entry):
    """The map of one entry as id_map() gives it (JSON keeps the ids as text)."""
    return {int(old): [(int(new), int(n)) for new, n in parts] for old, parts in entry.get("became", {}).items()}


def keep_changes(ref_folder, ref_cache, old_mtime=None):
    """Set 1 changed since its cache was built, and the cache is about to be built again. Write down what its
    cluster ids became, while the copy of its old spike_clusters.npy still exists. Returns the number of ids
    that changed; 0 when only labels changed. Never raises: without the map, a link to an id that set 1 no
    longer has is shown to confirm again, and the build goes on.

    old_mtime: the modification time of spike_clusters.npy the cache was built from. When the file of set 1
    still has it, only labels changed and nothing is read."""
    try:
        old = os.path.join(ref_cache, "snapshot", "spike_clusters.npy")
        new = os.path.join(ref_folder, "spike_clusters.npy")
        if not os.path.exists(old) or not os.path.exists(new):
            return 0
        if old_mtime is not None and abs(os.path.getmtime(new) - float(old_mtime)) <= 1e-3:
            return 0
        became = id_map(np.load(old), np.load(new))
        if not became:
            return 0
        path = os.path.join(os.path.dirname(os.path.abspath(ref_cache)), CHANGES_FILE)
        try:
            entries = read_changes(path)
        except Exception:
            # never written over: set aside under a dated name, and a new list is started
            aside = "%s_unreadable_%s.json" % (path[:-len(".json")], time.strftime("%Y%m%d_%H%M%S"))
            os.replace(path, aside)
            logger.warning("ConcatenateDays: %s could not be read and was set aside as %s.", CHANGES_FILE,
                           os.path.basename(aside))
            entries = []
        text = {str(o): [[n, c] for n, c in parts] for o, parts in sorted(became.items())}
        if entries and entries[-1].get("became") == text:
            # a start that was stopped before the cache was built wrote this map already
            return len(became)
        entries.append(dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), reference=os.path.abspath(ref_folder),
                            became=text, applied=False))
        write_changes(path, entries)
        logger.info("ConcatenateDays: set 1 was curated since its cache was built: %d of its cluster ids changed "
                    "(kept in %s).", len(became), CHANGES_FILE)
        return len(became)
    except Exception:
        logger.warning("ConcatenateDays: what the cluster ids of set 1 became could not be worked out; a link to "
                       "an id that set 1 no longer has is shown to confirm again:\n%s", traceback.format_exc())
        return 0


def follow_links(links, became):
    """The links under the ids set 1 has now. links: {id in set 1: record of links.json}; became: id_map().
    Returns (the new dict, one line of text per record that moved or was dropped). The records that stay are the
    same objects; a record that moves is a copy. Applying the same map twice changes nothing the second time."""
    # new id -> {old id: spikes it brought}
    sources = {}
    for old, parts in became.items():
        for new, n in parts:
            sources.setdefault(new, {})[old] = n
    out = dict((rid, rec) for rid, rec in links.items() if rid not in became)
    # a record goes to the largest part of its unit
    arriving = {}
    for old in sorted(links):
        if old in became:
            arriving.setdefault(became[old][0][0], []).append(old)
    lines = []
    for new in sorted(arriving):
        brought = sources[new]
        olds = sorted(arriving[new], key=lambda o: (-brought.get(o, 0), o))
        recs = [links[o] for o in olds]
        names = ", ".join("%d" % o for o in olds)
        if new in out:
            # cannot happen with the ids of phy; a record that is there is never written over
            lines.append("cand %s became %d, which has a record already: not moved" % (names, new))
            continue
        # nothing is open: every cluster that went into the new id went in whole, each carried a record, no
        # record waited to be confirmed again, and all records say the same
        whole = all(len(became[o]) == 1 for o in brought)
        everyone = set(brought) == set(olds)
        settled = all(not r.get("again") for r in recs)
        same = len(set(r.get("live_id") for r in recs)) == 1
        was = sorted(set(olds) | set(int(w) for r in recs for w in (r.get("ref_was") or [])))
        found = [r for r in recs if r.get("live_id") is not None]
        if whole and everyone and settled and same:
            rec = dict(recs[0])
            rec.update(ref_id=new, ref_was=was)
            lines.append("cand %s is now cand %d: its %s is kept" % (
                names, new, "link to match %d" % rec["live_id"] if found else '"no match"'))
        elif found:
            rec = dict(found[0])
            rec.update(ref_id=new, ref_was=was, again=True)
            # a second cluster of set 2 whose unit went into the same new unit: shown on both, decided by hand
            also = set()
            for r in found:
                also.add(int(r["live_id"]))
                also.update(int(c) for c in (r.get("also_live") or []))
            also.discard(int(rec["live_id"]))
            rec.pop("also_live", None)
            if also:
                rec["also_live"] = sorted(also)
            lines.append("cand %s was changed in set 1 and is now cand %d: its link to match %s is to confirm "
                         "again" % (names, new, ", ".join("%d" % c for c in [rec["live_id"]] + sorted(also))))
        else:
            lines.append('cand %s was changed in set 1 and is now cand %d: its "no match" is dropped, the unit '
                         "is undecided again" % (names, new))
            continue
        out[new] = rec
    return out, lines


def follow_notes(notes, became):
    """The notes that wait in set 2 under the ids set 1 has now ({id in set 1: text}). A note that reached set 1
    needs nothing: there it is a label of phy, and phy itself carries it over a merge or a split. A note that
    still waits goes to the largest part of its unit. Returns (the new dict, lines of text)."""
    out = dict((rid, text) for rid, text in notes.items() if rid not in became)
    lines = []
    for old in sorted(notes):
        if old not in became:
            continue
        new = became[old][0][0]
        if not notes[old]:
            # a clear that waited: the note it was meant for may have gone elsewhere with the merge
            lines.append("the clear of the note of cand %d is dropped: the unit is now cand %d" % (old, new))
        elif new in out:
            lines.append("the note that waited for cand %d is dropped: cand %d, which it became, has a note that "
                         'waits ("%s" is not written)' % (old, new, notes[old]))
        else:
            out[new] = notes[old]
            lines.append("the note that waited for cand %d goes to cand %d, which it became" % (old, new))
    return out, lines
