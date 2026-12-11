"""The rounds between set 1 and set 2 (2026-12-11): the links and the comments follow set 1 through its merges and
splits; the confirmed pairs leave the pools and anchor the shift; the linked units are blue when phy opens set 1.
Run as a plain script: python test_rounds.py"""
import os
import sys
import json
import time
import tempfile
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from phy.am_match import api                          # noqa: E402
from phy.am_match import rekey as rk                  # noqa: E402
from phy.am_plugins import ConcatenateDays as cd      # noqa: E402
from phy.am_match import shift as sh                  # noqa: E402
from phy.am_match import loading as ld                # noqa: E402
from phy.am_match import tables as cmt                # noqa: E402
from test_candidates import _matcher, _Controller, _sets   # noqa: E402


def _rec(rid, lid, **more):
    """A record of links.json as the plugin writes it."""
    rec = dict(reference="x", ref_key="setA/sort", ref_id=rid, live_id=lid,
               decision="found" if lid is not None else "not_found", time="2026-12-11 10:00:00")
    rec.update(more)
    return rec


def test_id_map():
    """What each id that is gone became, from two copies of spike_clusters.npy; the largest part first."""
    #                 0  0  0  1  1  2  2  2  2  3  4  4  4
    old = np.array([0, 0, 0, 1, 1, 2, 2, 2, 2, 3, 4, 4, 4], dtype=np.uint32)
    new = old.copy()
    assert rk.id_map(old, new) == {}
    # 0 and 1 are merged into 10; 2 is split into 11 (3 spikes) and 12 (1 spike); 3 stays; 4 is given a new id
    new = np.array([10, 10, 10, 10, 10, 11, 12, 11, 11, 3, 13, 13, 13], dtype=np.uint32)
    got = rk.id_map(old, new)
    assert got == {0: [(10, 3)], 1: [(10, 2)], 2: [(11, 3), (12, 1)], 4: [(13, 3)]}, got
    assert all(isinstance(k, int) for k in got) and isinstance(got[2][0][1], int)
    # arrays of another length are not the same sort: no guess
    try:
        rk.id_map(old, new[:-1])
        raise AssertionError("no error for arrays of different length")
    except ValueError:
        pass


def test_follow_links():
    """The rules: a link is kept on the new id only when nothing is open; every other case is to confirm again;
    a "no match" that is no longer sure is dropped."""
    # 1. two units with the same match are merged into one: one link
    links = {5: _rec(5, 70), 6: _rec(6, 70), 9: _rec(9, 90)}
    out, lines = rk.follow_links(links, {5: [(100, 500)], 6: [(100, 300)]})
    assert sorted(out) == [9, 100] and out[9] is links[9]
    assert out[100]["live_id"] == 70 and out[100]["ref_id"] == 100 and out[100]["ref_was"] == [5, 6]
    assert not out[100].get("again") and "also_live" not in out[100] and len(lines) == 1
    # the record that moved is a copy: the old dict is as it was
    assert links[5]["ref_id"] == 5 and "ref_was" not in links[5]
    # the same map a second time changes nothing
    again, lines2 = rk.follow_links(out, {5: [(100, 500)], 6: [(100, 300)]})
    assert again == out and lines2 == []
    # 2. a linked unit is merged with a cluster that had no link: to confirm again
    out, _ = rk.follow_links({5: _rec(5, 70)}, {5: [(100, 500)], 6: [(100, 300)]})
    assert out[100]["again"] is True and out[100]["live_id"] == 70 and out[100]["ref_was"] == [5]
    # 3. a linked unit is cleaned (a small piece is cut off): to confirm again, on the large part
    out, _ = rk.follow_links({5: _rec(5, 70)}, {5: [(101, 4000), (102, 60)]})
    assert sorted(out) == [101] and out[101]["again"] is True and out[101]["live_id"] == 70
    # 4. two units with different matches are merged: to confirm again, and both matches show it. The record
    #    of the larger unit is the one that is kept.
    out, lines = rk.follow_links({5: _rec(5, 70), 6: _rec(6, 71)}, {5: [(100, 300)], 6: [(100, 500)]})
    assert out[100]["again"] is True and out[100]["live_id"] == 71 and out[100]["also_live"] == [70]
    assert "70" in lines[0] and "71" in lines[0]
    # 5. a unit given a new id with all its spikes (nothing else in it): the link is kept
    out, _ = rk.follow_links({5: _rec(5, 70)}, {5: [(100, 500)]})
    assert out[100]["live_id"] == 70 and not out[100].get("again")
    # 6. "no match": kept when every part said so, dropped when the unit was changed otherwise
    out, _ = rk.follow_links({5: _rec(5, None), 6: _rec(6, None)}, {5: [(100, 500)], 6: [(100, 300)]})
    assert out[100]["live_id"] is None and out[100]["decision"] == "not_found" and not out[100].get("again")
    out, lines = rk.follow_links({5: _rec(5, None)}, {5: [(100, 500)], 6: [(100, 300)]})
    assert out == {} and "dropped" in lines[0]
    # a "no match" merged with a linked unit: the link stays, to confirm again
    out, _ = rk.follow_links({5: _rec(5, None), 6: _rec(6, 71)}, {5: [(100, 500)], 6: [(100, 300)]})
    assert out[100]["again"] is True and out[100]["live_id"] == 71 and "also_live" not in out[100]
    # 7. a link that already waited to be confirmed again stays so through a later change
    out, _ = rk.follow_links({100: _rec(100, 70, again=True, ref_was=[5])}, {100: [(200, 800)]})
    assert out[200]["again"] is True and out[200]["ref_was"] == [5, 100]
    # 8. two changes of set 1 one after the other (5 + 6 -> 100, then 100 -> 200) give the same as at once
    step, _ = rk.follow_links({5: _rec(5, 70), 6: _rec(6, 70)}, {5: [(100, 500)], 6: [(100, 300)]})
    step, _ = rk.follow_links(step, {100: [(200, 800)]})
    assert sorted(step) == [200] and step[200]["live_id"] == 70 and not step[200].get("again")
    assert step[200]["ref_was"] == [5, 6, 100]


def test_follow_notes():
    """A note that still waits in set 2 goes to the largest part of its unit; a clear that waited is dropped."""
    notes = {5: "merge_with_6", 7: "", 9: "stays", 12: "other"}
    out, lines = rk.follow_notes(notes, {5: [(100, 500)], 6: [(100, 300)], 7: [(101, 10)], 12: [(100, 5)]})
    assert out == {9: "stays", 100: "merge_with_6"}, out
    assert len(lines) == 3 and notes[5] == "merge_with_6"


def _write_sc(path, arr):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.save(path, np.asarray(arr, dtype=np.uint32))


def test_links_follow_set1_over_a_start():
    """Set 1 is curated between two starts of phy on set 2: the map is written before the cache is replaced, the
    links move with it, the files are written, and nothing is done twice."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ref_dir = m.ref_folder
        ref_cache = os.path.join(m.cm_dir, "ref_cache")
        # set 1 as it was when its cache was built: units 5, 6, 7, 8, 9 with 4, 3, 5, 2, 2 spikes
        old = [5] * 4 + [6] * 3 + [7] * 5 + [8] * 2 + [9] * 2
        _write_sc(os.path.join(ref_cache, "snapshot", "spike_clusters.npy"), old)
        _write_sc(os.path.join(ref_dir, "spike_clusters.npy"), old)
        mtime = os.path.getmtime(os.path.join(ref_dir, "spike_clusters.npy"))
        # the links of the first round
        m.record(5, 5, "found")
        m.record(6, 5, "found")
        m.record(7, 7, "found")
        m.record(8, 8, "found")
        m.record(9, None, "not_found")
        changes = os.path.join(m.cm_dir, rk.CHANGES_FILE)
        # only labels changed in set 1 (the file has the time the cache knows): nothing is read, no file
        assert rk.keep_changes(ref_dir, ref_cache, mtime) == 0 and not os.path.exists(changes)
        # set 1 is curated: 5 + 6 merged into 50; 7 cleaned into 51 (4 spikes) and 52 (1); 8 stays; 9 -> 53 + 54
        new = [50] * 7 + [51, 51, 52, 51, 51] + [8] * 2 + [53, 54]
        _write_sc(os.path.join(ref_dir, "spike_clusters.npy"), new)
        assert rk.keep_changes(ref_dir, ref_cache, mtime - 10) == 4
        with open(changes) as f:
            js = json.load(f)
        assert len(js["changes"]) == 1 and js["changes"][0]["applied"] is False
        assert js["changes"][0]["became"] == {"5": [[50, 4]], "6": [[50, 3]], "7": [[51, 4], [52, 1]],
                                              "9": [[53, 1], [54, 1]]}
        # a start that was stopped before the cache was built comes here again: the map is not written twice
        assert rk.keep_changes(ref_dir, ref_cache, mtime - 10) == 4
        assert len(rk.read_changes(changes)) == 1
        # the next start: the links are read, then they follow set 1
        m2 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m2.match = m.match
        m2.ref_ids = np.array([8, 50, 51, 52, 53, 54])
        m2.load_links()
        todo = m2.follow_set1()
        assert len(todo) == 1 and sorted(m2.links) == [8, 50, 51]
        assert m2.links[50]["live_id"] == 5 and not m2.links[50].get("again") and m2.links[50]["ref_was"] == [5, 6]
        assert m2.links[51]["again"] is True and m2.links[51]["live_id"] == 7
        # the columns: 50 is confirmed on cluster 5, 51 is to confirm again on cluster 7, 8 is as before
        assert m2.link_marks(5) == ("50", "confirmed") and m2.link_marks(7) == ("51?", "again")
        assert m2.link_marks(8) == ("8", "confirmed")
        assert m2.link_of(50) == ("5", "linked") and m2.link_of(51) == ("7?", "stale")
        assert m2.link_status(m2.links[51]) == "to re-confirm" and m2.link_status(m2.links[50]) == "found"
        # nothing is on disk yet; keep_followed writes the links, then marks the entry
        with open(m2.links_path()) as f:
            assert sorted(r["ref_id"] for r in json.load(f)["links"]) == [5, 6, 7, 8, 9]
        m2.keep_followed(todo)
        with open(m2.links_path()) as f:
            on_disk = {r["ref_id"]: r for r in json.load(f)["links"]}
        assert sorted(on_disk) == [8, 50, 51] and on_disk[51]["status_when_saved"] == "to re-confirm"
        assert on_disk[50]["status_when_saved"] == "found" and on_disk[51]["again"] is True
        assert rk.read_changes(changes)[0]["applied"]
        # confirm link on the unit that was cleaned: an ordinary record again
        m2.record(51, 7, "found")
        assert m2.link_marks(7) == ("51", "confirmed") and "again" not in m2.links[51]
        # a third start: nothing left to apply, the links are as they were written
        m3 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m3.match = m.match
        m3.ref_ids = m2.ref_ids
        m3.load_links()
        assert m3.follow_set1() == [] and sorted(m3.links) == [8, 50, 51]
        m3.keep_followed([])
        assert m3.link_marks(7) == ("51", "confirmed")
        # a links.json that cannot be written: the entry is not marked, and the next start applies it again
        _write_sc(os.path.join(ref_cache, "snapshot", "spike_clusters.npy"), new)
        newer = [60] * 7 + new[7:]
        _write_sc(os.path.join(ref_dir, "spike_clusters.npy"), newer)
        assert rk.keep_changes(ref_dir, ref_cache) == 1
        m4 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m4.match = m.match
        m4.ref_ids = np.array([8, 51, 52, 53, 54, 60])
        m4.load_links()
        todo = m4.follow_set1()
        assert sorted(m4.links) == [8, 51, 60]
        real = cd._atomic_json

        def refused(path, obj):
            raise OSError(13, "held by another program")

        cd._atomic_json = refused
        try:
            m4.keep_followed(todo)
        finally:
            cd._atomic_json = real
        assert m4.links_unsaved and not rk.read_changes(changes)[1]["applied"]
        m5 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m5.match = m.match
        m5.ref_ids = m4.ref_ids
        m5.load_links()
        assert sorted(m5.links) == [8, 50, 51]
        m5.keep_followed(m5.follow_set1())
        assert sorted(m5.links) == [8, 51, 60] and m5.link_marks(5) == ("60", "confirmed")
        assert all(e["applied"] for e in rk.read_changes(changes))
        # a set1_changes.json that cannot be read is set aside, and a new list is started
        with open(changes, "w") as f:
            f.write("{ not json")
        _write_sc(os.path.join(ref_cache, "snapshot", "spike_clusters.npy"), newer)
        _write_sc(os.path.join(ref_dir, "spike_clusters.npy"), [61] * 7 + newer[7:])
        assert rk.keep_changes(ref_dir, ref_cache) == 1
        aside = [n for n in os.listdir(m.cm_dir) if n.startswith("set1_changes_unreadable_")]
        assert len(aside) == 1 and len(rk.read_changes(changes)) == 1
        # arrays that are not the same sort: no map, no error, the build goes on
        _write_sc(os.path.join(ref_dir, "spike_clusters.npy"), [1, 2, 3])
        assert rk.keep_changes(ref_dir, ref_cache) == 0 and len(rk.read_changes(changes)) == 1


def test_two_matches_on_one_merged_unit():
    """Two units of set 1 with different matches are merged in set 1: both matches show the link to confirm
    again; a confirm on one of them settles it; a remove takes the whole record."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        m.record(5, 5, "found")
        m.record(6, 6, "found")
        m.links, _ = rk.follow_links(m.links, {5: [(50, 300)], 6: [(50, 500)]})
        m._links_n += 1
        m.ref_ids = np.r_[np.asarray(m.ref_ids), 50]
        assert sorted(m.links) == [50] and m.links[50]["live_id"] == 6 and m.links[50]["also_live"] == [5]
        assert m.link_marks(6) == ("50?", "again") and m.link_marks(5) == ("50?", "again")
        assert m.linked_to(7) == []
        m.record(50, 5, "found")
        assert m.link_marks(5) == ("50", "confirmed") and m.link_marks(6) == ("", "")
        assert "also_live" not in m.links[50]


def test_notes_file_of_before():
    """The notes file of set 2 as it was written before 2026-12-11 held every note this set 2 had written. At
    the first start with the new rule: a note that is in set 1 leaves it; one that differs waits when the file
    of set 1 is the older one, and gives way when the file of set 1 was written later."""
    def old_file(m, notes):
        recs = [dict(reference=m.ref_folder, ref_key=m.ref_key, ref_id=rid, comment=text)
                for rid, text in sorted(notes.items())]
        with open(m.notes_path(), "w") as f:
            json.dump(dict(reference=m.ref_folder, comments=recs), f)

    def restart(m):
        m2 = cd._Matcher(_Controller(os.path.dirname(m.cm_dir)), m.cm_dir, m.ref_folder, "depth")
        m2.match = m.match
        m2.load_notes()
        return m2

    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        os.makedirs(m.ref_folder)
        # 1. as on the real set on 2026-12-11: every note is in set 1 already
        cd.write_ref_notes(m.ref_notes_path(), {161: "findmorespikes", 170: "good_unit", 1275: "merge"})
        old_file(m, {161: "findmorespikes", 170: "good_unit", 1275: "merge"})
        stamp = os.stat(m.ref_notes_path()).st_mtime_ns
        m2 = restart(m)
        assert m2.notes == {} and m2.notes_pending() == [] and m2.note_of(1275) == "merge"
        with open(m.notes_path()) as f:
            js = json.load(f)
        assert js["format"] == 2 and js["comments"] == []
        assert js["in_set1"] == {m.ref_key: {"161": "findmorespikes", "170": "good_unit", "1275": "merge"}}
        assert m2.notes_to_ref() == "nothing" and os.stat(m.ref_notes_path()).st_mtime_ns == stamp
        # 2. the note of 170 was changed in phy on set 1 afterwards (its file is the later one): set 1 wins
        old_file(m, {161: "findmorespikes", 170: "good_unit", 1275: "merge"})
        time.sleep(0.05)
        cd.write_ref_notes(m.ref_notes_path(), {161: "findmorespikes", 170: "merged_with_1275"})
        os.utime(m.ref_notes_path(), (time.time() + 5, time.time() + 5))
        m3 = restart(m)
        assert m3.notes == {} and m3.note_of(170) == "merged_with_1275" and m3.note_of(1275) == ""
        assert m3.notes_to_ref() == "nothing"
        assert cd.read_ref_notes(m.ref_notes_path()) == {161: "findmorespikes", 170: "merged_with_1275"}
        # 3. a note written here that never reached set 1 (the file of set 1 is the older one): it waits
        cd.write_ref_notes(m.ref_notes_path(), {161: "findmorespikes"})
        os.utime(m.ref_notes_path(), (time.time() - 50, time.time() - 50))
        old_file(m, {161: "findmorespikes", 216: "savethis"})
        m4 = restart(m)
        assert m4.notes == {216: "savethis"} and m4.notes_pending() == [216]
        assert m4.notes_to_ref() == "written" and m4.notes == {}
        assert cd.read_ref_notes(m.ref_notes_path()) == {161: "findmorespikes", 216: "savethis"}
        # 4. a file of set 2 in the new layout: a record in it waits, whatever the times of the two files say
        m4.set_note(216, "savethis_too")
        os.utime(m.ref_notes_path(), (time.time() + 50, time.time() + 50))
        m5 = restart(m)
        assert m5.notes == {216: "savethis_too"} and m5.notes_pending() == [216]


def test_notes_wait_and_follow_set1():
    """A note that waits in set 2 (set 1 was away) moves with its unit when set 1 is curated meanwhile."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        # set 1 is away: the note waits
        m.set_note(5, "merge_with_6")
        m.set_note(9, "stays")
        ref_cache = os.path.join(m.cm_dir, "ref_cache")
        old = [5] * 4 + [6] * 3 + [9] * 2
        _write_sc(os.path.join(ref_cache, "snapshot", "spike_clusters.npy"), old)
        _write_sc(os.path.join(m.ref_folder, "spike_clusters.npy"), [50] * 7 + [9] * 2)
        assert rk.keep_changes(m.ref_folder, ref_cache) == 2
        m2 = cd._Matcher(_Controller(d), m.cm_dir, m.ref_folder, "depth")
        m2.match = m.match
        m2.ref_ids = np.array([9, 50])
        m2.load_links()
        m2.load_notes()
        assert m2.notes == {5: "merge_with_6", 9: "stays"}
        m2.keep_followed(m2.follow_set1())
        assert m2.notes == {9: "stays", 50: "merge_with_6"} and m2.note_of(50) == "merge_with_6"
        with open(m2.notes_path()) as f:
            assert sorted(r["ref_id"] for r in json.load(f)["comments"]) == [9, 50]
        assert m2.notes_to_ref() == "written"
        assert cd.read_ref_notes(m2.ref_notes_path()) == {9: "stays", 50: "merge_with_6"}


def _cells(m, rid, lid):
    """(row of a cluster of set 1, column of a cluster of set 2)."""
    return list(m.ref.desc["ids"]).index(rid), list(m.live.desc["ids"]).index(lid)


def test_confirmed_pairs_leave_the_pools():
    """A confirmed pair keeps its own score and has none elsewhere: its unit of set 1 is no candidate for
    another cluster, its cluster of set 2 no match for another unit. A "no match" unit is no candidate at all.
    Everything else, the cut included, is as without the pairs."""
    live, ref = _sets()
    plain = api.Match(live, ref)
    same = api.Match(_sets()[0], ref, pairs=[], absent=[])
    assert np.array_equal(same.S, plain.S) and same.cut == plain.cut and np.array_equal(same.shiftR, plain.shiftR)
    live, ref = _sets()
    m = api.Match(live, ref, pairs=[(5, 5), (6, 6), (987654, 9)], absent=[7, 987655])
    # an id set 1 does not have is ignored
    assert m.pairs == [(5, 5), (6, 6)] and m.absent == {7}
    i5, k5 = _cells(m, 5, 5)
    i6, k6 = _cells(m, 6, 6)
    i7 = _cells(m, 7, 7)[0]
    assert m.S[i5, k5] == plain.S[i5, k5] and m.S[i6, k6] == plain.S[i6, k6]
    for i, k in ((i5, k5), (i6, k6)):
        row = np.delete(m.S[i], k)
        col = np.delete(m.S[:, k], i)
        assert np.isinf(row).all() and np.isinf(col).all()
    assert np.isinf(m.S[i7]).all() and np.isfinite(plain.S[i7]).any()
    rows = np.setdiff1d(np.arange(m.S.shape[0]), [i5, i6, i7])
    cols = np.setdiff1d(np.arange(m.S.shape[1]), [k5, k6])
    assert np.array_equal(m.S[np.ix_(rows, cols)], plain.S[np.ix_(rows, cols)])
    assert m.cut == plain.cut and np.array_equal(m.shiftR, plain.shiftR)
    # what he sees: the confirmed cluster lists its unit only; a neighbour no longer lists the confirmed units
    assert [c["ref_id"] for c in m.candidates(5)] == [5] and m.live_row(5)["best_ref_id"] == 5
    near = [int(c) for c in live.desc["ids"] if c not in (5, 6) and
            5 in [x["ref_id"] for x in plain.candidates(c)]]
    assert near, "the test needs a cluster of set 2 that has unit 5 among its candidates"
    for c in near:
        listed = [x["ref_id"] for x in m.candidates(c)]
        assert not set(listed) & {5, 6, 7}, (c, listed)
    fixed = {r["ref_id"]: r for r in m.ref_rows()}
    assert [c for c, _ in fixed[5]["candidates"]] == [5] and fixed[5]["status"] == "one"
    # a cluster that a merge or a split makes during the session is no match for a confirmed unit either
    m.update([100])
    assert np.isinf(m.S[i5, list(m.live.desc["ids"]).index(100)])
    assert m.S[i5, k5] == plain.S[i5, k5]
    # the link is removed: the pair is back at once; the other pair and the "no match" unit stay out
    back = m.pool_back(5)
    assert 5 in back and set(near) <= set(back)
    k6 = list(m.live.desc["ids"]).index(6)
    keep = np.setdiff1d(np.arange(plain.S.shape[1]), [list(plain.live.desc["ids"]).index(6)])
    assert np.array_equal(m.S[i5, keep], plain.S[i5, keep]) and np.isinf(m.S[i5, k6])
    assert np.isinf(np.delete(m.S[i6], k6)).all() and np.isinf(m.S[i7]).all()
    assert m.pool_back(5) == [] and m.pool_back(987654) == []
    assert m.pool_back(7) and np.isfinite(m.S[i7]).any()
    # a confirmed unit whose cluster of set 2 is not there (merged or split away): it is a candidate again
    live, ref = _sets()
    m = api.Match(live, ref, pairs=[(5, 4321)])
    assert np.array_equal(m.S, plain.S)


def test_pools_in_the_plugin():
    """Which links count at the start, and what a removed or replaced link does during the session."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        live_ids = m.match.live.desc["ids"]
        m.record(5, 5, "found")
        m.record(6, None, "not_found")
        m.record(8, 8, "found")
        m.record(9, 4321, "found")
        m.record(10, 10, "found")
        m.links[8]["again"] = True
        assert m.pairs_at_start(live_ids) == ([(5, 5), (10, 10)], [6])
        # an id set 1 no longer has is no pair
        m.ref_ids = np.asarray([c for c in m.ref_ids if c != 10])
        assert m.pairs_at_start(live_ids) == ([(5, 5)], [6])
        # the next start: the match is built with them
        live, ref = _sets()
        plain = api.Match(_sets()[0], ref)
        m.ref_ids = np.asarray(ref.desc["ids"])
        m.match = api.Match(live, ref, pairs=[(5, 5), (10, 10)], absent=[6])
        m.version += 1
        near = [int(c) for c in live_ids if c != 5 and 5 in [x["ref_id"] for x in plain.candidates(c)]]
        assert near and all(5 not in [x["ref_id"] for x in m.candidate_rows(c)] for c in near)
        assert m.column("m_id", 5) == 5 and m.column(cd.LINK_STATE, 5) == "confirmed"
        # confirming the same pair again changes nothing
        version = m.version
        assert m.record(5, 5, "found") == [] and m.version == version
        # shift+b: the pair is back, the rows that may change are named, and the rows are computed again
        back = m.forget(5)
        assert 5 in back and set(near) <= set(back) and m.version == version + 1
        assert all(5 in [x["ref_id"] for x in m.candidate_rows(c)] for c in near)
        assert m.forget(8) == []
        # a "no match" that is removed, and a link that is replaced by another cluster
        assert m.forget(6) and m.version == version + 2
        assert m.record(10, 11, "found") and m.version == version + 3
        assert m.record(10, 11, "found") == []


def test_confirmed_pairs_anchor_the_shift():
    """A confirmed pair votes on the shift with weight 3, counts as 3 pairs, and its two clusters leave the
    ordinary pairs of the vote."""
    assert api.ANCHOR_WEIGHT == 3.0
    # a window is used from 10 pairs on; 4 confirmed pairs count as 12
    depth = np.full(4, 100.0)
    disp = np.full(4, 20.0)
    w = np.full(4, 3.0)
    assert not sh.by_depth(depth, disp, w, 0.0, 600.0)[0]["used"]
    rows = sh.by_depth(depth, disp, w, 0.0, 600.0, count=w)
    assert rows[0]["used"] and rows[0]["n_pairs"] == 12 and abs(rows[0]["peak_um"] - 20.0) <= 0.5
    # the vote of a match: 3 confirmed pairs (displacement 0 in the test sets) against 12 ordinary pairs that
    # say -40 um with weight 0.5 each (6 in all): the confirmed pairs win with 9
    live, ref = _sets()
    m = api.Match(live, ref, pairs=[(5, 5), (6, 6), (8, 8)])
    rows_r = np.array([_cells(m, c, c)[0] for c in range(20, 32)])
    cols_l = np.array([_cells(m, c, c)[1] for c in range(20, 32)])
    depth, disp, wt, count = m._anchored(rows_r, cols_l, np.full(12, -40.0), np.full(12, 0.5))
    assert len(depth) == 15 and list(wt[-3:]) == [3.0, 3.0, 3.0] and list(count[-3:]) == [3.0, 3.0, 3.0]
    # (the two test sets hold the same units at the same place, up to the noise of their waveforms)
    assert np.abs(disp[-3:]).max() < 1.0 and count.sum() == 21
    dens, peak, h1, h2 = sh.kde_peaks(disp, wt)
    assert abs(peak) <= 0.5, peak
    # with the weight of an ordinary pair they would lose
    dens, peak, h1, h2 = sh.kde_peaks(disp, np.r_[wt[:12], np.ones(3)])
    assert abs(peak + 40.0) <= 0.5, peak
    # an ordinary pair of a confirmed cluster is taken out: unit 5 with cluster 21, and unit 22 with cluster 6
    i5 = _cells(m, 5, 5)[0]
    k6 = _cells(m, 6, 6)[1]
    rows_r2 = np.r_[rows_r, i5, _cells(m, 22, 22)[0]]
    cols_l2 = np.r_[cols_l, _cells(m, 21, 21)[1], k6]
    depth2, disp2, wt2, count2 = m._anchored(rows_r2, cols_l2, np.full(14, -40.0), np.full(14, 0.5))
    assert len(depth2) == 15 and np.array_equal(disp2, disp)
    # the votes of the match itself hold the confirmed pairs once, and no ordinary pair of their clusters
    plain = api.Match(_sets()[0], ref)
    cand_depth, cand_disp, cand_wt = m.cand
    assert (cand_wt == 3.0).sum() == 3 and (plain.cand[2] == 3.0).sum() == 0
    for c in (5, 6, 8):
        cy = float(ref.desc["cy"][_cells(m, c, c)[0]])
        assert ((cand_depth == cy) & (cand_wt == 3.0)).sum() == 1
        assert ((cand_depth == cy) & (cand_wt != 3.0)).sum() == 0
    # without confirmed pairs the vote is passed on as it is
    d0, s0, w0, c0 = plain._anchored(rows_r, cols_l, np.full(12, -40.0), np.full(12, 0.5))
    assert c0 is None and len(d0) == 12
    # a pair whose cluster of set 2 does not exist is no anchor
    m = api.Match(_sets()[0], ref, pairs=[(5, 4321)])
    assert (m.cand[2] == 3.0).sum() == 0 and np.array_equal(m.shiftR, plain.shiftR)


def test_confirmed_links_reach_set1():
    """At phy's save and at the close, set 2 writes into the folder of set 1 which units have a confirmed link:
    match_links.json, one entry per set 2, written only when the entry changed, and no part of the curation."""
    def raw(path):
        with open(path, "rb") as f:
            return f.read()

    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ref_dir = m.ref_folder
        path = os.path.join(ref_dir, cd.MATCH_LINK_FILE)
        key = cd.ref_key(d)
        # set 1 is away: nothing is written, and nothing fails
        m.record(5, 5, "found")
        assert m.links_to_ref() == "unreachable"
        os.makedirs(ref_dir)
        np.save(os.path.join(ref_dir, "spike_clusters.npy"), np.arange(3))
        with open(os.path.join(ref_dir, "cluster_group.tsv"), "w", newline="") as f:
            f.write("cluster_id\tgroup\r\n5\tgood\r\n")
        watched = api._watched_mtimes(ref_dir)
        # only a confirmed link counts: not a "no match", not a link to confirm again (on either side)
        m.record(6, None, "not_found")
        m.record(8, 8, "found")
        m.links[8]["again"] = True
        m.record(9, 4321, "found")
        assert m.links_to_ref() == "written"
        with open(path) as f:
            js = json.load(f)
        assert list(js) == ["sets"] and list(js["sets"]) == [key] and js["sets"][key]["links"] == {"5": 5}
        assert js["sets"][key]["folder"] == d and not os.path.exists(path + ".tmp")
        assert cd.read_linked_units(path) == {5}
        # the file is no part of the curation of set 1: not watched (the cache stays valid), not in the snapshot
        assert api._watched_mtimes(ref_dir) == watched
        snap = ld.snapshot(ref_dir, os.path.join(d, "snap"))
        assert [name for name, _, _ in snap] == ["spike_clusters.npy", "cluster_group.tsv"]
        assert sorted(os.listdir(ref_dir)) == ["cluster_group.tsv", "match_links.json", "spike_clusters.npy"]
        # a save with the same links does not write it again
        stamp = os.stat(path).st_mtime_ns
        assert m.links_to_ref() == "same" and os.stat(path).st_mtime_ns == stamp
        # another set 2 has its own entry: it is kept
        js["sets"]["other/sort"] = dict(folder="x", time="t", links={"7": 70})
        with open(path, "w") as f:
            json.dump(js, f)
        m.record(10, 10, "found")
        assert m.links_to_ref() == "written"
        with open(path) as f:
            js = json.load(f)
        assert js["sets"]["other/sort"]["links"] == {"7": 70} and js["sets"][key]["links"] == {"5": 5, "10": 10}
        assert cd.read_linked_units(path) == {5, 7, 10}
        # the links are removed: the entry says so (the units are no longer blue in set 1)
        m.forget(5)
        m.forget(10)
        assert m.links_to_ref() == "written" and cd.read_linked_units(path) == {7}
        # a file that cannot be read is left as it is
        with open(path, "w") as f:
            f.write("{ not json")
        m._warned.add("reading match_links.json of set 1 (it is left as it is)")
        m.record(5, 5, "found")
        assert m.links_to_ref() == "unreadable" and raw(path) == b"{ not json"
        # a file that holds nothing (zeros after a stop of the PC) is written again
        with open(path, "wb") as f:
            f.write(b"\x00" * 32)
        assert m.links_to_ref() == "written" and cd.read_linked_units(path) == {5}
        # a write that fails leaves the file as it was and no half-written copy
        good = raw(path)
        m.record(10, 10, "found")
        fsync = os.fsync

        def refused(fd):
            raise OSError(5, "Input/output error")

        m._warned.add("writing match_links.json into set 1")
        os.fsync = refused
        try:
            assert m.links_to_ref() == "failed"
        finally:
            os.fsync = fsync
        assert raw(path) == good and not os.path.exists(path + ".tmp")
        assert m.links_to_ref() == "written" and cd.read_linked_units(path) == {5, 10}
    # without a confirmed link no file is made in set 1
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        os.makedirs(m.ref_folder)
        m.record(6, None, "not_found")
        assert m.links_to_ref() == "same" and os.listdir(m.ref_folder) == []


class _Builder(object):
    def __init__(self):
        self.headers = []

    def add_style(self, text):
        self.headers.append("<style>" + text + "</style>")


class ClusterView(object):
    """What the hook reads of a table page of phy (the hook looks for this class name)."""

    def __init__(self):
        self.value_names = ["id", "n_spikes", cd.LINK_STATE, {"data": ["group"]}]
        self.columns = ["id", "n_spikes", cd.LINK_STATE]
        self.builder = _Builder()


class _Bare(object):
    """What the plugin reads of phy's controller when it is attached."""

    def __init__(self, folder):
        self.dir_path = folder
        self.cluster_metrics = {}


def test_blue_rows_when_set1_is_open():
    """phy opens a set 1: a folder with match_links.json and without concat_match/reference.json. Its linked
    units get the row state "confirmed" (blue); nothing else of the plugin is there. A folder without the file
    gets nothing at all."""
    from phy.utils import emit
    with tempfile.TemporaryDirectory() as d:
        # a folder that is no set 1 and no set 2: no trace
        plain = _Bare(d)
        cd.ConcatenateDays().attach_to_controller(plain)
        assert plain.cluster_metrics == {} and not hasattr(plain, "concatenate_days")
        view = ClusterView()
        emit("pre_build", view)
        assert view.columns == ["id", "n_spikes", cd.LINK_STATE] and view.builder.headers == []
        # a file that cannot be read: no blue rows, no error
        with open(os.path.join(d, cd.MATCH_LINK_FILE), "w") as f:
            f.write("{ not json")
        cd.ConcatenateDays().attach_to_controller(plain)
        assert plain.cluster_metrics == {}
        # a file without any link: nothing either
        with open(os.path.join(d, cd.MATCH_LINK_FILE), "w") as f:
            json.dump(dict(sets={"a/b": dict(links={})}), f)
        cd.ConcatenateDays().attach_to_controller(plain)
        assert plain.cluster_metrics == {}
        # two sets 2 have confirmed links to this set 1
        with open(os.path.join(d, cd.MATCH_LINK_FILE), "w") as f:
            json.dump(dict(sets={"a/b": dict(links={"5": 50, "6": 60}), "c/d": dict(links={"6": 61, "9": 90})}), f)
        ctrl = _Bare(d)
        cd.ConcatenateDays().attach_to_controller(ctrl)
        assert list(ctrl.cluster_metrics) == [cd.LINK_STATE] and not hasattr(ctrl, "concatenate_days")
        state = ctrl.cluster_metrics[cd.LINK_STATE]
        assert [state(c) for c in (5, 6, 9, 7, 1000)] == ["confirmed", "confirmed", "confirmed", "", ""]
        # the state leaves the columns and becomes an attribute of each row, with the colour rules, once
        view = ClusterView()
        emit("pre_build", view)
        assert view.columns == ["id", "n_spikes"]
        assert view.value_names == ["id", "n_spikes", {"data": ["group", cd.LINK_STATE]}]
        assert len(view.builder.headers) == 1 and cmt.ROW_STYLE_MARK in view.builder.headers[0]
        assert cmt.LINKED_HEX in view.builder.headers[0]
        emit("pre_build", view)
        assert len(view.builder.headers) == 1 and view.value_names[-1] == {"data": ["group", cd.LINK_STATE]}
        # a page that is not phy's cluster view or similarity view is left alone
        class Other(ClusterView):
            pass
        other = Other()
        emit("pre_build", other)
        assert other.columns == ["id", "n_spikes", cd.LINK_STATE] and other.builder.headers == []


TESTS = [test_id_map, test_follow_links, test_follow_notes, test_links_follow_set1_over_a_start,
         test_two_matches_on_one_merged_unit, test_notes_file_of_before, test_notes_wait_and_follow_set1,
         test_confirmed_pairs_leave_the_pools, test_pools_in_the_plugin, test_confirmed_pairs_anchor_the_shift,
         test_confirmed_links_reach_set1, test_blue_rows_when_set1_is_open]

if __name__ == "__main__":
    for f in TESTS:
        f()
        print("PASS", f.__name__)
