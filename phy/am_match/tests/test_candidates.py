"""Candidates, fixed candidates and links: the engine (api) and the plugin's matcher, without phy's window.
Run as a plain script: python test_candidates.py"""
import os
import sys
import json
import time
import tempfile
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from phy.am_match import api                          # noqa: E402
from phy.am_match import view as cmv                  # noqa: E402
from phy.am_match import tables as cmt                # noqa: E402
from phy.am_plugins import ConcatenateDays as cd      # noqa: E402
from test_min_spikes import _pair                     # noqa: E402


def _sets():
    """40 units at the same place in set 1 and set 2 (and the 40-spike piece 1000 of unit 5 in set 1).
    In set 1: 5 good with one star, 6 good without stars and with a comment, 7 noise, 8 mua, 9 'unsorted' written
    by hand; the others carry no label."""
    live, ref = _pair()
    ref.labels["group"].update({5: "good", 6: "good", 7: "noise", 8: "mua", 9: "unsorted"})
    ref.labels["quality"] = {5: "1"}
    ref.labels["comment"] = {6: "nice"}
    return live, ref


class _Controller(object):
    """What the matcher reads of phy's controller. Without a supervisor the current ids are those of the match."""

    def __init__(self, folder):
        self.dir_path = folder


class _Clustering(object):
    def __init__(self, ids):
        self.cluster_ids = np.asarray(ids)


class _Supervisor(object):
    def __init__(self, ids):
        self.clustering = _Clustering(ids)


def _matcher(d):
    live, ref = _sets()
    cm = os.path.join(d, "concat_match")
    os.makedirs(cm, exist_ok=True)
    m = cd._Matcher(_Controller(d), cm, os.path.join(d, "setA", "sort"), "depth")
    m.match = api.Match(live, ref)
    m.ref_ids = np.asarray(ref.desc["ids"])
    return m


def test_kinds():
    """A good unit is a fixed candidate with or without stars; no label and 'unsorted' are the same thing."""
    _, ref = _sets()
    assert ref.label_class(5) == "good" and ref.label_class(6) == "good"
    assert ref.label_class(7) == "noise" and ref.label_class(8) == "mua"
    assert ref.label_class(9) == "none" and ref.label_class(10) == "none"
    assert [ref.kind(c) for c in (5, 6, 7, 8, 9, 10)] == ["good", "good", "noise", "mua", "unlabelled", "unlabelled"]


def test_fixed_candidates():
    """ref_rows() lists every good unit of set 1, the one without stars too, each with its matches."""
    live, ref = _sets()
    m = api.Match(live, ref)
    rows = m.ref_rows()
    assert [r["ref_id"] for r in rows] == [5, 6], rows
    for r in rows:
        assert set(r) == {"ref_id", "kind", "stars", "comment", "depth", "nsp", "status", "n_above", "candidates"}
        assert r["kind"] == "good"
        # the same units sit in both sets: each finds itself first
        assert r["candidates"][0][0] == r["ref_id"], r
        assert all(np.isfinite(s) for _, s in r["candidates"])
        assert r["n_above"] == int((m.S[list(ref.desc["ids"]).index(r["ref_id"])] >= m.cut).sum())
        assert r["depth"] == float(ref.desc["cy"][list(ref.desc["ids"]).index(r["ref_id"])])
    assert rows[0]["stars"] == "1" and rows[1]["stars"] is None
    assert rows[0]["comment"] == "" and rows[1]["comment"] == "nice"


def test_candidates_of_a_cluster():
    """candidates() = the five best clusters of set 1 in the order of top5, of any kind; the piece that is too
    small is never listed; `also` adds one more at the end."""
    live, ref = _sets()
    m = api.Match(live, ref)
    for cid in (5, 6, 7, 8, 20):
        row = m.live_row(cid)
        cands = m.candidates(cid)
        assert [c["ref_id"] for c in cands] == [c for c, _ in row["top5"]], (cid, cands, row["top5"])
        assert [c["score"] for c in cands] == [s for _, s in row["top5"]]
        assert 1000 not in [c["ref_id"] for c in cands]
        assert all(c["score"] is not None for c in cands)
        assert cands[0]["ref_id"] == cid
        # the mark "cycle through 5": good units of set 1 among the five best, at any score
        assert row["n_good5"] == sum(1 for c in cands if c["kind"] == "good")
        for c in cands:
            assert set(c) == {"ref_id", "score", "w", "p", "a", "kind", "stars", "comment", "depth", "nsp"}
            assert c["kind"] == ref.kind(c["ref_id"])
    assert m.live_row(5)["n_good5"] >= 1 and m.candidates(5)[0]["kind"] == "good"
    assert m.candidates(5)[0]["stars"] == "1" and m.candidates(6)[0]["comment"] == "nice"
    assert m.candidates(7)[0]["kind"] == "noise" and m.candidates(8)[0]["kind"] == "mua"
    # the class of the cluster view follows the best candidate when its score is above the cut
    for cid, word in ((5, "good"), (6, "good"), (7, "noise"), (8, "mua")):
        row = m.live_row(cid)
        assert row["score"] >= m.cut, (cid, row["score"], m.cut)
        assert row["cls"] == word, (cid, row["cls"])
    # also: one that is listed already is not listed twice
    assert [c["ref_id"] for c in m.candidates(5, also=5)] == [c["ref_id"] for c in m.candidates(5)]
    # also: a unit at the other end of the shank is beyond reach: listed last, without a score
    far = int(ref.desc["ids"][np.argmax(np.abs(ref.desc["cy"][:40] - ref.desc["cy"][5]))])
    more = m.candidates(5, also=far)
    assert len(more) == len(m.candidates(5)) + 1 and more[-1]["ref_id"] == far and more[-1]["score"] is None
    # also: an id that set 1 does not have is ignored; k is the number listed
    assert m.candidates(5, also=987654) == m.candidates(5)
    assert len(m.candidates(5, k=2)) == 2


def test_shown_candidate():
    """Which candidate is drawn for a cluster: the picked one, else the list's, else the best; a pick and the hold
    of the list end with the cluster they were made for."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        assert m.shown(5) == (5, "best") and m.shown(7) == (7, "best")
        # a pick holds for its cluster only
        m.pick = (5, 6)
        assert m.shown(5) == (6, "picked") and m.shown(7) == (7, "best")
        # the list's fixed candidate holds for the cluster the list selected
        m.walk = 6
        m.walk_sel = 7
        assert m.shown(7) == (6, "list") and m.shown(8) == (8, "best")
        # the pick comes first
        m.pick = (7, 5)
        assert m.shown(7) == (5, "picked")
        # another cluster is selected: both end
        m.selection_changed([8])
        assert m.pick is None and m.walk_sel is None and m.walk == 6
        assert m.shown(7) == (7, "best")
        # the list asked for cluster 7 and phy has not shown it yet: the event of the old selection ends nothing
        m.walk_sel = 7
        m.pending = (7, time.time())
        m.selection_changed([8])
        assert m.walk_sel == 7
        # phy shows it (the plugin clears pending on that event)
        m.pending = None
        m.selection_changed([7])
        assert m.walk_sel == 7 and m.shown(7) == (6, "list")
        # no selection at all
        m.pick = (7, 5)
        m.selection_changed([])
        assert m.pick is None and m.walk_sel is None
        # the panel and the white trace read the same place
        m.pick = (5, 6)
        lid, lid2, rid, how, terms, runner = cmv.resolve(m, [5, 7])
        assert (lid, lid2, rid, how) == (5, 7, 6, "picked")
        assert runner is not None and runner[0] != 6
        head = cmv.header_text(m.match, lid, rid, how, terms, runner)
        assert head.startswith("5 -> cand 6 ") and head.endswith("  picked") and "  2nd cand " in head, head
        m.pick = None
        lid, lid2, rid, how, terms, runner = cmv.resolve(m, [5])
        head = cmv.header_text(m.match, lid, rid, how, terms, runner)
        assert (rid, how) == (5, "best") and "1 star good" in head and not head.endswith("best"), head
        assert cmv.header_text(m.match, 5, None, "best", {}, None) == "5: no candidate within reach"


def test_links_and_tables():
    """Confirmed links, links to confirm again and "no match": the columns, the two tables and the file."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ids = list(m.match.live.desc["ids"])
        # nothing linked
        assert m.link_marks(5) == ("", "") and m.column("m_lnk", 5) == "" and m.column(cd.LINK_STATE, 5) == ""
        assert m.column("m_g5", 5) == m.match.live_row(5)["n_good5"] and m.column("m_cls", 7) == "noise"
        assert m.column("m_cls", 5) == "good" and m.column("m_id", 5) == 5 and m.column("m_q", 5) == 1
        assert m.column("m_comment", 6) == "nice"
        text, rows, states, cur = m.fixed_table()
        assert text == "2 fixed candidates: 0 confirmed, 2 left", text
        assert [r[0] for r in rows] == [5, 6] and states == ["good", "good"] and cur is None
        assert len(rows[0]) == len(cmt.LIST_COLUMNS) and cmt.make_table_classes()[1].columns == cmt.LIST_COLUMNS
        L = {name: k for k, name in enumerate(cmt.LIST_COLUMNS)}
        C = {name: k for k, name in enumerate(cmt.CANDIDATE_COLUMNS)}
        assert rows[0][L["best"]] == 5 and rows[1][L["comment"]] == "nice" and rows[0][L["link"]] == ""
        # the rows are computed once per state of the scores
        assert m.fixed_rows() is m.fixed_rows()
        before = m.fixed_rows()
        m.version += 1
        assert m.fixed_rows() is not before
        # the CandidateView of cluster 5
        text, rows, states, cur = m.candidate_table([5, 7])
        cands = m.match.candidates(5)
        assert [r[0] for r in rows] == [c["ref_id"] for c in cands] and cur == 5
        assert len(rows[0]) == len(cmt.CANDIDATE_COLUMNS)
        assert cmt.make_table_classes()[0].columns == cmt.CANDIDATE_COLUMNS
        n_good = sum(1 for c in cands if c["kind"] == "good")
        want = "match 5: %d good among %d candidates: cycle through %d" % (n_good, len(cands), len(cands))
        assert text == want, text
        assert states[0] == "good" and all(s in cmt.COLORS for s in states)
        assert rows[0][C["kind"]] == "good" and rows[0][C["q"]] == 1 and rows[0][C["link"]] == ""
        # a cluster whose candidates hold no good unit
        lone = [c for c in ids if m.match.live_row(c)["n_good5"] == 0][0]
        text, rows, states, cur = m.candidate_table([lone])
        assert text.startswith("match %d: " % lone) and text.endswith("none good in set 1"), text
        assert m.candidate_table([]) == ("no cluster selected", [], [], None)
        # the list's fixed candidate is listed and marked even when it is not among the five best
        far = int(ids[np.argmax(np.abs(m.match.live.desc["cy"] - m.match.live.desc["cy"][5]))])
        m.walk = 5
        m.walk_sel = far
        text, rows, states, cur = m.candidate_table([far])
        assert cur == 5 and rows[-1][0] == 5 and rows[-1][1] == "-" and text.endswith("| shown: cand 5 (list)"), text
        assert len(rows) == len(m.match.candidates(far)) + 1
        m.walk = None
        m.walk_sel = None
        # confirm link: cand 5 = cluster 5
        m.record(5, 5, "found")
        assert m.link_marks(5) == ("5", "confirmed") and m.link_marks(6) == ("", "")
        assert m.column("m_lnk", 5) == "5" and m.column(cd.LINK_STATE, 5) == "confirmed"
        assert m.link_of(5) == ("5", "linked") and m.link_of(6) == ("", "") and m.linked_to(5) == [(5, True)]
        text, rows, states, cur = m.fixed_table()
        assert text == "2 fixed candidates: 1 confirmed, 1 left" and states == ["linked", "good"], (text, states)
        assert rows[0][L["link"]] == "5"
        text, rows, states, cur = m.candidate_table([5])
        assert states[0] == "linked" and rows[0][C["link"]] == "5"
        # a second fixed candidate on the same cluster shows next to the first
        m.record(6, 5, "found")
        assert m.link_marks(5) == ("5 6", "confirmed") and m.linked_to(5) == [(5, True), (6, True)]
        # "no match in this set" replaces the link of cand 6
        m.record(6, None, "not_found")
        assert m.link_marks(5) == ("5", "confirmed") and m.link_of(6) == ("no match", "none")
        text, rows, states, cur = m.fixed_table()
        assert text == "2 fixed candidates: 1 confirmed, 0 left, 1 no match" and states == ["linked", "noise"], text
        # the file: read again by a new matcher of the same set 1, and kept apart for another set 1
        with open(m.links_path()) as f:
            saved = json.load(f)
        assert [(r["ref_id"], r["live_id"], r["decision"]) for r in saved["links"]] == [
            (5, 5, "found"), (6, None, "not_found")]
        assert saved["links"][0]["status_when_saved"] == "found" and saved["links"][0]["score"] is not None
        m2 = cd._Matcher(_Controller(d), m.cm_dir, m.ref_folder, "depth")
        m2.load_links()
        assert sorted(m2.links) == [5, 6]
        m3 = cd._Matcher(_Controller(d), m.cm_dir, os.path.join(d, "setC", "sort"), "depth")
        m3.load_links()
        assert m3.links == {} and len(m3.other_links) == 2
        # the linked cluster 5 is merged with 12 into 100: the link is to confirm again, shown on 100
        m.controller.supervisor = _Supervisor([c for c in ids if c not in (5, 12)] + [100])
        m.descendants = {5: {100}, 12: {100}}
        assert m.link_marks(100) == ("5?", "again") and m.linked_to(100) == [(5, False)]
        assert m.link_of(5) == ("5?", "stale") and m.link_marks(7) == ("", "")
        text, rows, states, cur = m.fixed_table()
        assert text == "2 fixed candidates: 0 confirmed, 0 left, 1 to confirm again, 1 no match", text
        assert states == ["stale", "noise"] and rows[0][L["link"]] == "5?"
        # a confirmed link on the new cluster wins over the one to confirm again
        m.record(6, 100, "found")
        assert m.link_marks(100) == ("5? 6", "confirmed")
        # the set of current ids follows phy's array: an undo gives the old ids back, and the link with them
        m.controller.supervisor.clustering.cluster_ids = np.asarray(ids)
        assert m.link_marks(5) == ("5", "confirmed") and m.link_of(5) == ("5", "linked")
        assert m.link_of(6) == ("100?", "stale")
        # remove
        m.forget(5)
        assert m.link_marks(5) == ("", "") and 5 not in m.links
        with open(m.links_path()) as f:
            assert [r["ref_id"] for r in json.load(f)["links"]] == [6]


def test_list_steps():
    """Next / previous fixed candidate: from nowhere to the first one without a decision, then one by one."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        m.record(5, 5, "found")
        r, msg = m.step(+1)
        assert (r["ref_id"], msg, m.walk) == (6, None, 6)
        r, msg = m.step(+1)
        assert r["ref_id"] == 6 and msg == "end of the list of fixed candidates" and m.walk == 6
        r, msg = m.step(-1)
        assert (r["ref_id"], msg, m.walk) == (5, None, 5)
        assert m.current_row()["ref_id"] == 5 and m.fixed_row(6)["ref_id"] == 6 and m.fixed_row(7) is None
        line = m.status_line(r)
        assert line.startswith("cand 5 (1 star, ") and line.endswith("| link: 5"), line
        assert m.status_line(m.fixed_row(6)).startswith("cand 6 (no stars, ")
        assert m.status_line(m.fixed_row(6)).endswith("| link: none")
        info = m.info_line(5)
        assert info.startswith("5 -> cand 5  score ") and "cycle through" in info, info


def test_row_style():
    """The rule that colours a linked row outranks phy's rule for a good cluster."""
    css = cmt.row_style(cd.LINK_STATE)
    assert cmt.ROW_STYLE_MARK in css
    assert "#table tr[data-m_lst='confirmed'] { color: %s; }" % cmt.LINKED_HEX in css
    assert "#table tr[data-m_lst='again'] { color: %s; font-style: italic; }" % cmt.STALE_HEX in css
    assert cmt.COLORS["linked"] == tuple(int(cmt.LINKED_HEX[i:i + 2], 16) for i in (1, 3, 5))
    assert cmt.COLORS["stale"] == tuple(int(cmt.STALE_HEX[i:i + 2], 16) for i in (1, 3, 5))
    # the state is computed with the columns and is not one of them; every action has its key and its alias
    assert cd.LINK_STATE not in cd.COLUMNS and "m_g5" in cd.COLUMNS and "m_lnk" in cd.COLUMNS
    assert set(cd.SHORTCUTS) == set(cd.ALIASES) and len(set(cd.ALIASES.values())) == len(cd.ALIASES)
    keys = [k for k in cd.SHORTCUTS.values() if k]
    assert len(set(keys)) == len(keys)
    assert cd.SHORTCUTS["confirm_link"] == "b" and cd.SHORTCUTS["remove_link"] == "shift+b"
    assert cd.SHORTCUTS["next_candidate"] == "ctrl+shift+down"
    assert cd.SHORTCUTS["previous_candidate"] == "ctrl+shift+up"


class _Up(object):
    """What the matcher reads of phy's update object after a merge, a split, an undo or a redo."""

    def __init__(self, pairs):
        self.descendants = pairs


def test_row_is_computed_once():
    """The columns of a cluster share one row; the row is computed again only when the scores changed."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        calls = []
        live_row = m.match.live_row

        def counted(cid):
            calls.append(int(cid))
            return live_row(cid)

        m.match.live_row = counted
        values = [m.column(key, 5) for key in cd.COLUMNS]
        assert calls == [5], calls
        assert m.row(5) is m.row(5) and m.row(5) == live_row(5)
        assert values[cd.COLUMNS.index("m_id")] == 5 and values[cd.COLUMNS.index("m_cls")] == "good"
        m.column("m_sc", 7)
        assert calls == [5, 7]
        # the scores changed (a cluster was added or dropped): every row is computed again
        before = m.row(5)
        m.version += 1
        assert m.row(5) is not before and m.row(5) == before and calls == [5, 7, 5]
        # an id the match does not have gives no row and is not kept as one
        assert m.row(987654) is None and m.column("m_id", 987654) == ""


def test_candidates_that_stay_listed():
    """Below the five best: the list's fixed candidate while the list holds the cluster (also while another
    candidate is picked), and the fixed candidates linked to the cluster."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ids = list(m.match.live.desc["ids"])
        far = int(ids[np.argmax(np.abs(m.match.live.desc["cy"] - m.match.live.desc["cy"][5]))])
        best = [c["ref_id"] for c in m.match.candidates(far)]
        assert 5 not in best and 6 not in best
        m.walk = 5
        m.walk_sel = far
        assert [c["ref_id"] for c in m.candidate_rows(far)] == best + [5]
        # he cycles to another candidate: the list's one stays listed, the picked one is the shown one
        m.pick = (far, best[0])
        assert [c["ref_id"] for c in m.candidate_rows(far)] == best + [5] and m.shown(far) == (best[0], "picked")
        text, rows, states, cur = m.candidate_table([far])
        assert cur == best[0] and rows[-1][0] == 5 and len(rows) == len(best) + 1
        # ... and can be picked again
        m.pick = (far, 5)
        assert [c["ref_id"] for c in m.candidate_rows(far)] == best + [5] and m.shown(far) == (5, "picked")
        # the hold of the list ends: only the five best
        m.pick = None
        m.walk_sel = None
        assert [c["ref_id"] for c in m.candidate_rows(far)] == best
        # a fixed candidate linked to the cluster is listed although it is not among the five best
        m.record(6, far, "found")
        assert [c["ref_id"] for c in m.candidate_rows(far)] == best + [6]
        text, rows, states, cur = m.candidate_table([far])
        assert states[-1] == "linked" and cur == best[0]
        # all three at once, each listed once
        m.walk = 5
        m.walk_sel = far
        m.pick = (far, 6)
        assert [c["ref_id"] for c in m.candidate_rows(far)] == best + [5, 6]


def test_descendants_after_undo():
    """A merge that was undone leaves no edge: a later merge of the linked cluster marks only what it became."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ids = list(m.match.live.desc["ids"])
        m.controller.supervisor = _Supervisor(ids)
        m.record(5, 5, "found")
        # 5 + 12 -> 100 by mistake
        m.on_descendants(_Up([(5, 100), (12, 100)]))
        m.controller.supervisor.clustering.cluster_ids = np.asarray([c for c in ids if c not in (5, 12)] + [100])
        assert m.link_marks(100) == ("5?", "again")
        # undo: 5 and 12 are back
        m.on_descendants(_Up([(100, 5), (100, 12)]))
        m.controller.supervisor.clustering.cluster_ids = np.asarray(ids)
        assert m.link_marks(5) == ("5", "confirmed") and m.descendants == {100: {5, 12}}
        # 5 + 13 -> 101: only 101 carries the link to confirm again, never 12
        m.on_descendants(_Up([(5, 101), (13, 101)]))
        m.controller.supervisor.clustering.cluster_ids = np.asarray([c for c in ids if c not in (5, 13)] + [101])
        assert m.reachable(5, m.current_ids()) == {101}
        assert m.link_marks(101) == ("5?", "again") and m.link_marks(12) == ("", "")
        # redo after an undo gives the edges of the merge again
        m.on_descendants(_Up([(101, 5), (101, 13)]))
        m.on_descendants(_Up([(5, 101), (13, 101)]))
        assert m.descendants[5] == {101} and m.descendants[13] == {101} and 101 not in m.descendants


def test_link_to_confirm_again_over_a_restart():
    """phy's save writes what a linked cluster became; the next start reads it, so the link still shows."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ids = list(m.match.live.desc["ids"])
        merged = [c for c in ids if c not in (5, 12)] + [100]
        m.controller.supervisor = _Supervisor(ids)
        m.record(5, 5, "found")
        m.record(6, None, "not_found")
        writes = []
        save_links = m.save_links

        def counted():
            writes.append(1)
            save_links()

        m.save_links = counted
        # a save with nothing merged away writes nothing
        m.note_saved()
        assert writes == [] and "became" not in m.links[5]
        # 5 + 12 -> 100, then phy saves
        m.on_descendants(_Up([(5, 100), (12, 100)]))
        m.controller.supervisor.clustering.cluster_ids = np.asarray(merged)
        m.note_saved()
        assert writes == [1] and m.links[5]["became"] == [100] and "became" not in m.links[6]
        m.note_saved()
        assert writes == [1]
        with open(m.links_path()) as f:
            saved = {r["ref_id"]: r for r in json.load(f)["links"]}
        assert saved[5]["became"] == [100] and saved[5]["status_when_saved"] == "to re-confirm"
        # the next start: phy has 100 and no 5, and knows nothing of the merge
        ctrl = _Controller(d)
        ctrl.supervisor = _Supervisor(merged)
        m2 = cd._Matcher(ctrl, m.cm_dir, m.ref_folder, "depth")
        m2.match = m.match
        m2.ref_ids = m.ref_ids
        m2.load_links()
        assert m2.descendants == {5: {100}} and m2._seeded == {5}
        assert m2.link_marks(100) == ("5?", "again") and m2.link_of(5) == ("5?", "stale")
        # it goes on from there: 100 is split into 102 and 103
        m2.on_descendants(_Up([(100, 102), (100, 103)]))
        ctrl.supervisor.clustering.cluster_ids = np.asarray([c for c in merged if c != 100] + [102, 103])
        assert m2.link_marks(102) == ("5?", "again") and m2.link_marks(103) == ("5?", "again")
        m2.note_saved()
        assert m2.links[5]["became"] == [102, 103]
        # the merge is undone and phy saves: the cluster exists again, nothing is kept
        m.on_descendants(_Up([(100, 5), (100, 12)]))
        m.controller.supervisor.clustering.cluster_ids = np.asarray(ids)
        m.note_saved()
        assert "became" not in m.links[5] and m.link_marks(5) == ("5", "confirmed")
        # a file that says "5 became 100" although phy still has 5 (the merge was never saved): when this session
        # merges 5 itself, the old record is dropped and 100 is not marked
        m.links[5]["became"] = [100]
        m.save_links()
        ctrl3 = _Controller(d)
        ctrl3.supervisor = _Supervisor(ids + [100])
        m3 = cd._Matcher(ctrl3, m.cm_dir, m.ref_folder, "depth")
        m3.match = m.match
        m3.ref_ids = m.ref_ids
        m3.load_links()
        assert m3.link_marks(5) == ("5", "confirmed") and m3.link_marks(100) == ("", "")
        m3.on_descendants(_Up([(5, 101), (13, 101)]))
        ctrl3.supervisor.clustering.cluster_ids = np.asarray([c for c in ids if c not in (5, 13)] + [100, 101])
        assert m3.descendants[5] == {101} and m3._seeded == set()
        assert m3.link_marks(101) == ("5?", "again") and m3.link_marks(100) == ("", "")


def test_links_file_that_cannot_be_written():
    """A failed write never stops the action: the link stays in memory, the status line says so every time, and
    the next write that succeeds holds everything."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        save_links = m.save_links

        def refused():
            raise PermissionError("links.json is open in another program")

        m.save_links = refused
        m.record(5, 5, "found")
        assert m.links_unsaved and "NOT SAVED" in m.unsaved_note()
        assert m.link_marks(5) == ("5", "confirmed") and not os.path.exists(m.links_path())
        m.record(6, None, "not_found")
        assert m.links_unsaved and sorted(m.links) == [5, 6]
        # the file can be written again: one write holds both records
        m.save_links = save_links
        m.forget(6)
        assert not m.links_unsaved and m.unsaved_note() == ""
        with open(m.links_path()) as f:
            assert [r["ref_id"] for r in json.load(f)["links"]] == [5]
        # a failed removal: gone from memory, said in the status, written by phy's next save
        m.save_links = refused
        m.forget(5)
        assert m.links_unsaved and 5 not in m.links and m.link_marks(5) == ("", "")
        m.save_links = save_links
        m.note_saved()
        assert not m.links_unsaved
        with open(m.links_path()) as f:
            assert json.load(f)["links"] == []


def test_links_file_that_cannot_be_read():
    """A links.json filled with zeros (the PC stopped), cut short, empty or holding something else: the file is
    set aside with the bytes it had, never written over, and the session goes on without links. A record written
    by hand that this code cannot read is not used and stays in the file."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        m.record(5, 5, "found")
        m.record(6, None, "not_found")
        with open(m.links_path(), "rb") as f:
            good = f.read()
        # the write leaves no temporary file behind
        assert not os.path.exists(m.links_path() + ".tmp")
        aside_names = []
        for bad in (b"\x00" * len(good), good[: len(good) // 2], b"", b"[1, 2]"):
            with open(m.links_path(), "wb") as f:
                f.write(bad)
            m2 = cd._Matcher(_Controller(d), m.cm_dir, m.ref_folder, "depth")
            m2.match = m.match
            m2.ref_ids = m.ref_ids
            m2.load_links()
            assert m2.links == {} and m2.other_links == []
            assert m2.links_set_aside and not os.path.exists(m2.links_path())
            # every file set aside keeps its own name and its bytes, also within the same second
            assert m2.links_set_aside not in aside_names
            aside_names.append(m2.links_set_aside)
            with open(os.path.join(m.cm_dir, m2.links_set_aside), "rb") as f:
                assert f.read() == bad
            # the list says it, and the session works: a new link goes into a fresh links.json
            assert ("set aside as " + m2.links_set_aside) in m2.fixed_table()[0]
            m2.record(5, 7, "found")
            with open(m2.links_path()) as f:
                assert [(r["ref_id"], r["live_id"]) for r in json.load(f)["links"]] == [(5, 7)]
        assert len(aside_names) == 4 and all(os.path.exists(os.path.join(m.cm_dir, n)) for n in aside_names)
        # a good file with two entries written by hand that cannot be read as records
        with open(m.links_path(), "wb") as f:
            f.write(good)
        with open(m.links_path()) as f:
            whole = json.load(f)
        odd = [dict(ref_id="abc", note="mine"), "free text"]
        whole["links"] = odd + whole["links"]
        with open(m.links_path(), "w") as f:
            json.dump(whole, f)
        m3 = cd._Matcher(_Controller(d), m.cm_dir, m.ref_folder, "depth")
        m3.match = m.match
        m3.ref_ids = m.ref_ids
        m3.load_links()
        assert sorted(m3.links) == [5, 6] and m3.links_set_aside is None and m3.other_links == odd
        assert "set aside" not in m3.fixed_table()[0]
        m3.forget(6)
        with open(m3.links_path()) as f:
            saved = json.load(f)["links"]
        assert [r for r in saved if not isinstance(r, dict) or r.get("ref_id") == "abc"] == odd
        assert [r["ref_id"] for r in saved if isinstance(r, dict) and r.get("ref_id") != "abc"] == [5]


def test_flush_that_fails_keeps_the_old_file():
    """The flush to disk is the first call that tells whether the disk took the bytes. When it fails, the file that
    was there stays as it was, the link stays in memory, the status line says NOT SAVED, and the next write that
    succeeds holds everything. (A disk fault and a drive without a flush give the same error: the good file is
    never replaced on either.)"""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        m.record(5, 5, "found")
        with open(m.links_path(), "rb") as f:
            good = f.read()
        fsync = os.fsync

        def refused(fd):
            raise OSError(5, "Input/output error")

        # the plugin's os is this os: the flush fails for the one write below only
        os.fsync = refused
        try:
            m.record(6, None, "not_found")
        finally:
            os.fsync = fsync
        assert m.links_unsaved and "NOT SAVED" in m.unsaved_note()
        assert sorted(m.links) == [5, 6]
        with open(m.links_path(), "rb") as f:
            assert f.read() == good
        # the disk answers again: phy's save writes both records, and the temporary file is gone
        m.note_saved()
        assert not m.links_unsaved and m.unsaved_note() == ""
        assert not os.path.exists(m.links_path() + ".tmp")
        with open(m.links_path()) as f:
            assert sorted(r["ref_id"] for r in json.load(f)["links"]) == [5, 6]


def test_cache_of_set_2_written_only_when_it_changed():
    """phy's save writes live_cache.npz when a cluster changed since the last write and not otherwise; a write
    that failed is tried again at the next save."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        path = os.path.join(m.cm_dir, "live_cache.npz")
        live = m.match.live
        calls = []

        def counted(p):
            # the stand-in set of these tests has no writer of its own: this one writes its ids the way
            # LiveSet.save_cache writes every descriptor (a temporary file, then a replace)
            calls.append(p)
            np.savez(p + ".tmp.npz", d_ids=np.asarray(live.desc["ids"]))
            os.replace(p + ".tmp.npz", p)

        def refused(p):
            calls.append("refused")
            raise PermissionError("live_cache.npz is open in another program")

        live.save_cache = counted
        # nothing on disk yet: the first save writes
        m.save_live_cache()
        assert calls == [path] and os.path.exists(path)
        # nothing changed: no write, however often phy saves
        m.save_live_cache()
        m.save_live_cache()
        assert len(calls) == 1
        # the clusters changed (build and sync raise the version): one write, then none
        m.version += 1
        m.save_live_cache()
        m.save_live_cache()
        assert calls == [path, path]
        # a write that fails is tried again at the next save, and then no more
        m.version += 1
        live.save_cache = refused
        m.save_live_cache()
        assert calls[-1] == "refused"
        live.save_cache = counted
        m.save_live_cache()
        m.save_live_cache()
        assert calls == [path, path, "refused", path]


def test_cache_of_set_2_at_the_start():
    """At the start the cache is written only when it is behind the set in memory (the lines build() runs): a
    current file is left alone, a file that is behind is written once, and a write that fails leaves the next
    save of phy to do it."""
    class _Set(object):
        """What live_cache_at_start reads of a set: whether its file is current, and its writer."""

        def __init__(self, current, fails=False):
            self.cache_current = current
            self.fails = fails
            self.calls = []

        def save_cache(self, p):
            self.calls.append(p)
            if self.fails:
                raise PermissionError("live_cache.npz is open in another program")

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "concat_match", "live_cache.npz")
        # every cluster came from the file: nothing is written, and a save with no change writes nothing either
        m = _matcher(d)
        current = _Set(True)
        assert m.live_cache_at_start(current, path) is True and current.calls == []
        # the file is behind (or missing): one write
        behind = _Set(False)
        assert m.live_cache_at_start(behind, path) is True and behind.calls == [path]
        # the write fails: said once, and reported as not on disk
        refused = _Set(False, fails=True)
        assert m.live_cache_at_start(refused, path) is False and refused.calls == [path]
        assert "saving the cache of set 2 at the start" in m._warned
        # what build() does with the answer, in its order: the version is raised, then the mark is set
        for on_disk, writes_at_next_save in ((True, 0), (False, 1)):
            m2 = _matcher(d)
            live = m2.match.live
            live.calls = []
            live.save_cache = live.calls.append
            m2.version += 1
            m2._live_saved = m2.version if on_disk else None
            m2.save_live_cache()
            assert len(live.calls) == writes_at_next_save, (on_disk, live.calls)
            m2.save_live_cache()
            assert len(live.calls) == writes_at_next_save


def test_reference_command():
    """The command refuses the same folder twice, writes only into the first folder (set 2), and keeps the keys of
    a reference.json that is already there and that it does not set."""
    import io
    import contextlib
    from phy.am_match import __main__ as cli
    with tempfile.TemporaryDirectory() as d:
        set2 = os.path.join(d, "set2", "sort")
        set1 = os.path.join(d, "set1", "sort")
        for folder in (set1, set2):
            os.makedirs(folder)
            with open(os.path.join(folder, "params.py"), "w") as f:
                f.write("n_channels_dat = 384\n")
        # the same folder, also when it is written another way
        other_case = set2.upper() if os.name == "nt" else set2
        for same in (set2, set2 + os.sep, os.path.join(set2, "..", "sort"), other_case):
            try:
                cli.write_reference(set2, same)
            except SystemExit as e:
                assert "same folder" in str(e), e
            else:
                raise AssertionError("the same folder twice was accepted: " + same)
        assert os.listdir(set2) == ["params.py"]
        # the roles of the two folders are said before anything is made: what was printed is read at the moment
        # the command makes its folder
        said = io.StringIO()
        makedirs = os.makedirs
        said_before_the_write = []

        def watched(*args, **kwargs):
            said_before_the_write.append(said.getvalue())
            return makedirs(*args, **kwargs)

        os.makedirs = watched
        try:
            with contextlib.redirect_stdout(said):
                cli.write_reference(set2, set1)
        finally:
            os.makedirs = makedirs
        first = said_before_the_write[0].splitlines()
        assert len(first) == 2, first
        assert first[0].startswith("set 2") and first[0].endswith(os.path.abspath(set2)), first
        assert first[1].startswith("set 1") and first[1].endswith(os.path.abspath(set1)), first
        assert "are built at the next start of phy" in said.getvalue()
        path = os.path.join(set2, "concat_match", "reference.json")
        with open(path) as f:
            assert json.load(f) == {"reference": os.path.abspath(set1), "order": "depth"}
        # set 1 is only read: nothing was made in it
        assert os.listdir(set1) == ["params.py"]
        # a key written by hand is kept when the command is run again; the keys of the command are set again
        with open(path) as f:
            cfg = json.load(f)
        cfg["auto_waves"] = False
        with open(path, "w") as f:
            json.dump(cfg, f)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            cli.write_reference(set2, set1, "stars")
        with open(path) as f:
            assert json.load(f) == {"reference": os.path.abspath(set1), "order": "stars", "auto_waves": False}
        assert os.listdir(os.path.join(set2, "concat_match")) == ["reference.json"]
        # the kept key is named, and the last lines do not promise a build that this key switches off
        assert "kept from the file that was there: auto_waves = false" in said.getvalue(), said.getvalue()
        assert "NOT built at the start of phy" in said.getvalue()
        assert "are built at the next start of phy" not in said.getvalue()
        # a letter of a folder name that the output cannot encode is written as an escape, the command goes on
        raw = io.BytesIO()
        narrow = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
        with contextlib.redirect_stdout(narrow):
            cli._say("wrote D:\\\u00e9t\u00e9\\reference.json")
            narrow.flush()
        assert raw.getvalue().decode("ascii").strip() == "wrote D:\\\\xe9t\\xe9\\reference.json", raw.getvalue()
        # a file that cannot be read, or that holds something else, is written new
        for bad in (b"\x00" * 40, b"[1, 2]"):
            with open(path, "wb") as f:
                f.write(bad)
            cli.write_reference(set2, set1)
            with open(path) as f:
                assert json.load(f) == {"reference": os.path.abspath(set1), "order": "depth"}


def test_columns_follow_the_link():
    """G5 / G7 (2026-12-09): a linked cluster shows the unit it is linked to in m_id, m_sc, m_q, m_cls and
    m_comment; a cluster that carries a link to confirm again shows the unit linked last; without a link the
    best candidate. m_g5 and m_n never change with a link."""
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ids = list(m.match.live.desc["ids"])
        rids = list(m.match.ref.desc["ids"])
        followers = ("m_id", "m_sc", "m_q", "m_cls", "m_comment")
        best5 = {k: m.column(k, 5) for k in cd.COLUMNS}
        best7 = {k: m.column(k, 7) for k in cd.COLUMNS}
        assert best5["m_id"] == 5 and best5["m_cls"] == "good" and best5["m_q"] == 1 and best5["m_comment"] == ""
        assert m.linked_candidate(5) is None
        # a confirmed link to another unit than the best one: cluster 5 = cand 6
        m.record(6, 5, "found")
        c = m.linked_candidate(5)
        assert c["ref_id"] == 6 and c is m.linked_candidate(5)
        s = float(m.match.S[rids.index(6), ids.index(5)])
        want_sc = int(round(100 * s)) if np.isfinite(s) else 0
        assert m.column("m_id", 5) == 6 and m.column("m_sc", 5) == want_sc, (m.column("m_sc", 5), want_sc)
        assert m.column("m_q", 5) == "" and m.column("m_cls", 5) == "good" and m.column("m_comment", 5) == "nice"
        assert m.column("m_lnk", 5) == "6" and m.column(cd.LINK_STATE, 5) == "confirmed"
        assert m.column("m_g5", 5) == best5["m_g5"] and m.column("m_n", 5) == best5["m_n"]
        # the other clusters keep their best candidate
        assert {k: m.column(k, 7) for k in cd.COLUMNS} == best7
        # the link moves to the unit that is also the best one
        m.forget(6)
        assert {k: m.column(k, 5) for k in cd.COLUMNS} == best5
        m.record(5, 5, "found")
        assert m.column("m_id", 5) == 5 and m.column("m_lnk", 5) == "5"
        # two links on one cluster: the columns show the one made last
        m.record(6, 5, "found")
        assert m.column("m_id", 5) == 6 and m.column("m_lnk", 5) == "5 6"
        # made in this session: the order they were made in decides, also when the clock went back in between
        m.links[5]["time"] = "2026-01-01 12:00:00"
        m.links[6]["time"] = "2026-01-01 11:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 6
        # and when both were made within the same second
        m.links[5]["time"] = m.links[6]["time"] = "2026-01-01 12:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 6
        m.record(5, 5, "found")
        m.links[5]["time"] = m.links[6]["time"] = "2026-01-01 12:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 5
        # read at a start (no order of this session): the time of the records decides, then the id
        m._link_seq.clear()
        m.links[5]["time"] = "2026-01-01 10:00:00"
        m.links[6]["time"] = "2026-01-01 11:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 6
        m.links[5]["time"] = "2026-01-01 12:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 5
        m.links[5]["time"] = m.links[6]["time"] = "2026-01-01 12:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 6
        # a link made now is later than every record read at the start, whatever its time says
        m.record(5, 5, "found")
        m.links[5]["time"] = "2025-01-01 00:00:00"
        m._links_n += 1
        assert m.column("m_id", 5) == 5
        m.forget(5)
        assert m.column("m_id", 5) == 6
        # cluster 5 (linked to cand 6) is split into 7 and 8: both pieces keep the unit linked last (G7)
        m.controller.supervisor = _Supervisor([c for c in ids if c != 5])
        m.on_descendants(_Up([(5, 7), (5, 8)]))
        for piece in (7, 8):
            assert m.link_marks(piece) == ("6?", "again")
            assert m.column("m_id", piece) == 6 and m.column("m_cls", piece) == "good"
            assert m.column("m_comment", piece) == "nice"
            s = float(m.match.S[rids.index(6), ids.index(piece)])
            assert m.column("m_sc", piece) == (int(round(100 * s)) if np.isfinite(s) else 0)
            assert m.column("m_g5", piece) == m.match.live_row(piece)["n_good5"]
        # b on the piece 7: it is confirmed, and the piece 8 shows its best candidate again
        m.record(6, 7, "found")
        assert m.link_marks(7) == ("6", "confirmed") and m.column("m_id", 7) == 6
        assert m.link_marks(8) == ("", "") and m.column("m_id", 8) == 8 and m.column("m_cls", 8) == "mua"
        # the link is removed: the best candidate again
        m.forget(6)
        assert {k: m.column(k, 7) for k in followers} == {k: best7[k] for k in followers}
        # a link to an id set 1 no longer has, with no trace of what it became: the id stays in m_lnk, to confirm
        # again since 2026-12-11 (pale blue, not blue); the other columns show the best candidate
        m.record(6, 7, "found")
        rec = m.links.pop(6)
        rec["ref_id"] = 987654
        m.links[987654] = rec
        m._links_n += 1
        assert m.linked_candidate(7) is None and m.column("m_id", 7) == 7 and m.column("m_lnk", 7) == "987654?"
        assert m.column(cd.LINK_STATE, 7) == "again" and m.link_status(rec) == "to re-confirm"
        # a second link on that cluster, to a unit set 1 still has: that unit is shown, also when the link to the
        # id set 1 no longer has was made last (it is passed over)
        m.record(5, 7, "found")
        m.links[987654]["time"] = "2099-01-01 00:00:00"
        m._link_seq[987654] = m._links_n + 100
        m._links_n += 1
        assert m.linked_candidate(7)["ref_id"] == 5 and m.column("m_id", 7) == 5
        assert m.column("m_lnk", 7) == "5 987654?" and m.column(cd.LINK_STATE, 7) == "confirmed"
        # a change of a label, of the stars or of a comment (no clusters added or dropped) keeps what was computed
        kept = m.linked_candidate(7)
        m.on_descendants(_Up([]))
        assert m._link_rows is not None and m.linked_candidate(7) is kept


def test_match_comments():
    """G11 (2026-12-09): a note on a unit of set 1. Kept in set 2 at once, written into set 1 as its own file at
    phy's save; no other file of set 1 changes; the cache of set 1 does not go out of date by it."""
    from phy.am_match import loading as ld
    # what is typed -> the note, for one unit, with the marks of WriteComments
    assert cd.note_text("SAVE THIS  I FOUND A MATCH", "") == "SAVE_THIS_I_FOUND_A_MATCH"
    assert cd.note_text("  merge with 1269 ", "old") == "merge_with_1269"
    assert cd.note_text("!new note", "old") == "new_note" and cd.note_text("!", "old") == ""
    assert cd.note_text("", "old") == "" and cd.note_text("   ", "old") == ""
    assert cd.note_text("~b", "a_b_c") == "a_c" and cd.note_text("~b c", "a_b_c") == "a"
    assert cd.note_text("~zzz", "a_b") == "a_b" and cd.note_text("~a", "") == ""
    assert cd.note_text("one\ttwo\nthree", "") == "one_two_three"
    assert cd.note_text("a b", "", delimiter="-") == "a-b"
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ref_dir = m.ref_folder
        # the folder of set 1 is not there (the drive is unplugged): notes are kept in set 2 and wait
        assert m.note_of(10) == "" and m.notes_pending() == []
        m.set_note(10, "SAVE_THIS")
        assert m.note_of(10) == "SAVE_THIS" and m.notes_pending() == [10] and not m.notes_unsaved
        with open(m.notes_path()) as f:
            saved = json.load(f)
        assert [(r["ref_id"], r["comment"], r["ref_key"]) for r in saved["comments"]] == [(10, "SAVE_THIS", m.ref_key)]
        assert m.notes_to_ref() == "unreachable" and m.notes_pending() == [10]
        # the two tables show it in their last column
        assert cmt.CANDIDATE_COLUMNS[-1] == "match_comment" and cmt.LIST_COLUMNS[-1] == "match_comment"
        text, rows, states, cur = m.candidate_table([10])
        assert rows[0][0] == 10 and rows[0][-1] == "SAVE_THIS" and len(rows[0]) == len(cmt.CANDIDATE_COLUMNS)
        m.set_note(5, "check_again")
        text, rows, states, cur = m.fixed_table()
        assert rows[0][0] == 5 and rows[0][-1] == "check_again" and len(rows[0]) == len(cmt.LIST_COLUMNS)
        # set 1 is reachable; it holds its own files and a note written from another set
        os.makedirs(ref_dir)
        with open(os.path.join(ref_dir, "cluster_comment.tsv"), "w", newline="") as f:
            f.write("cluster_id\tcomment\r\n6\tnice\r\n")
        with open(os.path.join(ref_dir, "cluster_group.tsv"), "w", newline="") as f:
            f.write("cluster_id\tgroup\r\n5\tgood\r\n")
        np.save(os.path.join(ref_dir, "spike_clusters.npy"), np.arange(3))
        with open(m.ref_notes_path(), "w", newline="") as f:
            f.write("cluster_id\tmatch_comment\r\n20\tfrom_set_3\r\n10\told_note\r\n")
        before = {name: open(os.path.join(ref_dir, name), "rb").read()
                  for name in ("cluster_comment.tsv", "cluster_group.tsv", "spike_clusters.npy")}
        watched = api._watched_mtimes(ref_dir)
        assert sorted(watched) == ["cluster_comment.tsv", "cluster_group.tsv", "spike_clusters.npy"], watched
        assert m.notes_to_ref() == "written"
        assert ld.read_tsv(m.ref_notes_path()) == {5: "check_again", 10: "SAVE_THIS", 20: "from_set_3"}
        with open(m.ref_notes_path(), "rb") as f:
            raw = f.read()
        assert raw == b"cluster_id\tmatch_comment\r\n5\tcheck_again\r\n10\tSAVE_THIS\r\n20\tfrom_set_3\r\n", raw
        assert m.notes_pending() == [] and m.notes_to_ref() == "nothing"
        assert m.note_of(20) == "from_set_3"
        # no other file of set 1 changed, no file was added besides the notes, and the cache does not go stale
        for name, data in before.items():
            with open(os.path.join(ref_dir, name), "rb") as f:
                assert f.read() == data, name
        assert sorted(os.listdir(ref_dir)) == ["cluster_comment.tsv", "cluster_group.tsv",
                                               "cluster_match_comment.tsv", "spike_clusters.npy"]
        assert api._watched_mtimes(ref_dir) == watched
        snap = ld.snapshot(ref_dir, os.path.join(d, "snap"))
        assert [name for name, _, _ in snap] == ["spike_clusters.npy", "cluster_comment.tsv", "cluster_group.tsv"]
        # a save with nothing new does not write the file again
        stamp = os.stat(m.ref_notes_path()).st_mtime_ns
        assert m.notes_to_ref() == "nothing" and os.stat(m.ref_notes_path()).st_mtime_ns == stamp
        # a restart: the notes of this set and those of the file of set 1
        m2 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m2.match = m.match
        m2.load_notes()
        # since 2026-12-11 a note that reached set 1 leaves the file of set 2: it is read from set 1
        assert m2.notes == {} and m2.note_of(5) == "check_again" and m2.note_of(10) == "SAVE_THIS"
        assert m2.note_of(20) == "from_set_3" and m2.notes_pending() == []
        # another set 3 wrote a note meanwhile; this set clears one and changes one: only its own units change
        with open(m.ref_notes_path(), "a", newline="") as f:
            f.write("21\talso_from_set_3\r\n")
        m2.set_note(10, "")
        m2.set_note(5, "done")
        assert m2.notes == {5: "done", 10: ""} and m2.note_of(10) == "" and m2.notes_pending() == [5, 10]
        assert m2.notes_to_ref() == "written"
        assert ld.read_tsv(m2.ref_notes_path()) == {5: "done", 20: "from_set_3", 21: "also_from_set_3"}
        # both notes have reached set 1: nothing waits in the file of set 2, which keeps what it last saw there
        assert m2.notes == {}
        with open(m2.notes_path()) as f:
            js = json.load(f)
        assert js["comments"] == [] and js["format"] == 2
        assert js["in_set1"] == {m.ref_key: {"5": "done", "20": "from_set_3", "21": "also_from_set_3"}}
        # a note of a unit this set never wrote on can be cleared from here too
        m2.set_note(20, "")
        assert m2.note_of(20) == "" and m2.notes_to_ref() == "written"
        assert ld.read_tsv(m2.ref_notes_path()) == {5: "done", 21: "also_from_set_3"}
        # The note is changed in set 1 (in phy on set 1, after the unit was fixed there). At the next start of
        # set 2 the new note is shown, nothing waits, and the file of set 1 is left as it is (2026-12-11).
        with open(m.ref_notes_path(), "w", newline="") as f:
            f.write("cluster_id\tmatch_comment\r\n5\tmerged_now\r\n21\talso_from_set_3\r\n")
        stamp = os.stat(m.ref_notes_path()).st_mtime_ns
        m2b = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m2b.match = m.match
        m2b.load_notes()
        assert m2b.notes == {} and m2b.note_of(5) == "merged_now" and m2b.notes_pending() == []
        assert m2b.notes_to_ref() == "nothing" and os.stat(m.ref_notes_path()).st_mtime_ns == stamp
        # a note that still waits here (written, not saved yet)
        m2b.set_note(6, "waits")
        assert m2b.notes == {6: "waits"} and m2b.notes_pending() == [6]
        # the notes of another set 1 in the file of this set 2 are kept apart and written back
        m3 = cd._Matcher(_Controller(d), m.cm_dir, os.path.join(d, "setC", "sort"), "depth")
        m3.match = m.match
        m3.load_notes()
        assert m3.notes == {} and len(m3.other_notes) == 1
        m3.set_note(7, "other_set")
        with open(m3.notes_path()) as f:
            keys = sorted((r["ref_key"], r["ref_id"]) for r in json.load(f)["comments"])
        assert keys == [("setA/sort", 6), ("setC/sort", 7)], keys
        # a file of set 1 that cannot be read is never written over
        with open(m.ref_notes_path(), "w", newline="") as f:
            f.write("cluster_id\tmatch_comment\r\nnot_a_number\tx\r\n")
        with open(m.ref_notes_path(), "rb") as f:
            broken = f.read()
        m4 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m4.match = m.match
        m4._warned.add("reading cluster_match_comment.tsv of set 1 (it is left as it is; the notes stay in set 2)")
        m4.load_notes()
        # the note that waits stays; the notes of set 1 are shown as they were last seen
        assert not m4.notes_ref_ok and m4.notes == {6: "waits"} and m4.note_of(5) == "merged_now"
        m4.set_note(6, "x")
        assert m4.notes_to_ref() == "unreadable"
        with open(m.ref_notes_path(), "rb") as f:
            assert f.read() == broken
        # a notes file of set 2 that cannot be read is set aside, never deleted
        with open(m.notes_path(), "w") as f:
            f.write("{ not json")
        os.remove(m.ref_notes_path())
        m5 = cd._Matcher(_Controller(d), m.cm_dir, ref_dir, "depth")
        m5.match = m.match
        m5.load_notes()
        aside = [n for n in os.listdir(m.cm_dir) if n.startswith("match_comments_unreadable_")]
        assert m5.notes == {} and len(aside) == 1 and not os.path.exists(m.notes_path())
        # with nothing to write, no file is made in set 1
        assert m5.notes_to_ref() == "nothing" and not os.path.exists(m5.ref_notes_path())


def test_match_comments_that_must_not_be_lost():
    """Review of 2026-12-10: a note cleared while set 1 is away; a note that starts with a quote; a file of set 1
    that holds only zeros; a file of set 1 with a row this code cannot read; a save that finds the notes already
    there; a character the files of phy cannot take; a notes file of set 2 that can neither be read nor set
    aside; a flush to the disk that fails."""
    quiet = ("reading cluster_match_comment.tsv of set 1 (it is left as it is; the notes stay in set 2)",
             "reading cluster_match_comment.tsv of set 1 again (it is left as it is)",
             "writing cluster_match_comment.tsv into set 1 (the notes stay in set 2)",
             "match comment characters")

    def restart(m):
        m2 = cd._Matcher(_Controller(os.path.dirname(m.cm_dir)), m.cm_dir, m.ref_folder, "depth")
        m2.match = m.match
        m2._warned.update(quiet)
        m2.load_notes()
        return m2

    def file_of(rows):
        return ("cluster_id\tmatch_comment\r\n" + "".join("%d\t%s\r\n" % r for r in rows)).encode()

    def raw(path):
        with open(path, "rb") as f:
            return f.read()

    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        ref_dir = m.ref_folder
        away = ref_dir + "_away"
        os.makedirs(ref_dir)
        m.load_notes()
        assert m.notes_ref_known and m.notes_ref_ok and not m.notes_blocked
        # 1. A note is in set 1. Then set 1 is away (the drive is unplugged) and the note is cleared: the clear is
        #    kept as a record, and it takes the note out of set 1 once the folder is back, in the same session
        m.set_note(5, "check_again")
        assert m.note_wait_text() == " | goes into set 1 at the next save"
        assert m.notes_to_ref() == "written" and raw(m.ref_notes_path()) == file_of([(5, "check_again")])
        os.rename(ref_dir, away)
        m2 = restart(m)
        assert not m2.notes_ref_known and m2.note_of(5) == "check_again"
        m2.set_note(5, "")
        assert m2.notes == {5: ""} and m2.note_of(5) == "" and m2.notes_pending() == [5]
        assert "not reachable" in m2.note_wait_text() and m2.notes_to_ref() == "unreachable"
        with open(m2.notes_path()) as f:
            assert [(r["ref_id"], r["comment"]) for r in json.load(f)["comments"]] == [(5, "")]
        os.rename(away, ref_dir)
        assert m2.notes_to_ref() == "written" and m2.notes == {} and m2.notes_ref_known
        assert raw(m.ref_notes_path()) == file_of([])
        #    ... and over a restart: cleared while away, set 1 back at the next start
        m2.set_note(5, "again")
        assert m2.notes_to_ref() == "written"
        os.rename(ref_dir, away)
        m3 = restart(m)
        m3.set_note(5, "")
        os.rename(away, ref_dir)
        m4 = restart(m)
        assert m4.notes == {5: ""} and m4.notes_pending() == [5] and m4.note_of(5) == ""
        assert m4.notes_to_ref() == "written" and m4.notes == {} and raw(m.ref_notes_path()) == file_of([])
        #    a clear of a note that set 1 never held: the record goes once the file of set 1 was read, and the
        #    file is not written for it
        os.rename(ref_dir, away)
        m5 = restart(m)
        m5.set_note(6, "x")
        m5.set_note(6, "")
        assert m5.notes == {6: ""}
        os.rename(away, ref_dir)
        stamp = os.stat(m.ref_notes_path()).st_mtime_ns
        assert m5.notes_to_ref() == "same" and m5.notes == {}
        assert os.stat(m.ref_notes_path()).st_mtime_ns == stamp
        #    with the file of set 1 read, a cleared note that set 1 does not hold leaves no record at all
        m5.set_note(6, "x")
        m5.set_note(6, "")
        assert m5.notes == {} and m5.notes_pending() == []
        # 2. A note that starts with a quote reads back as it was written, here and in phy, and the rows of the
        #    other units stay
        with open(m.ref_notes_path(), "wb") as f:
            f.write(file_of([(20, "from_set_3")]))
        m6 = restart(m)
        m6.set_note(5, '"check')
        m6.set_note(6, '"SAVE_THIS"')
        assert m6.notes_to_ref() == "written"
        want = {5: '"check', 6: '"SAVE_THIS"', 20: "from_set_3"}
        assert cd.read_ref_notes(m.ref_notes_path()) == want
        from phylib.io.model import load_metadata
        from pathlib import Path
        assert load_metadata(Path(m.ref_notes_path())) == ("match_comment", want)
        m7 = restart(m)
        assert m7.notes_pending() == [] and m7.note_of(20) == "from_set_3" and m7.note_of(5) == '"check'
        stamp = os.stat(m.ref_notes_path()).st_mtime_ns
        assert m7.notes_to_ref() == "nothing" and os.stat(m.ref_notes_path()).st_mtime_ns == stamp
        # 3. A file of set 1 that holds nothing (empty, or only zeros after a stop of the PC) is written again at
        #    the next save
        for junk in (b"", b"\x00" * 64, b"\r\n"):
            with open(m.ref_notes_path(), "wb") as f:
                f.write(junk)
            m8 = restart(m)
            # what this set 2 last saw in the file is written back, the note of the other set too
            assert m8.notes_ref_ok and m8.notes_ref == {} and m8.notes_pending() == [5, 6, 20], junk
            assert m8.notes_to_ref() == "written" and m8.notes == {}
            assert cd.read_ref_notes(m.ref_notes_path()) == want
        # 4. A file of set 1 with a row this code cannot take (saved by hand with commas; a third cell; another
        #    header; zeros inside): left as it is and never written. Once it is whole again, the same session
        #    writes at its next save.
        for broken in (b"cluster_id,match_comment\r\n20,from_set_3\r\n",
                       b"cluster_id\tmatch_comment\r\n20\tfrom_set_3\textra\r\n",
                       b"cluster_id\tcomment\r\n20\tfrom_set_3\r\n",
                       b"cluster_id\tmatch_comment\r\n20\tfrom\x00set_3\r\n",
                       b"cluster_id\tmatch_comment\r\n20\r\n",
                       # an open quote that takes the next line into the note (a file written without quoting)
                       b"cluster_id\tmatch_comment\r\n5\t\"check\r\n20\tfrom_set_3\r\n"):
            with open(m.ref_notes_path(), "wb") as f:
                f.write(broken)
            m9 = restart(m)
            # nothing waits (the notes are in set 1); they are shown as last seen, and a new note waits
            assert not m9.notes_ref_ok and not m9.notes_ref_known and m9.note_of(5) == '"check', broken
            m9.set_note(7, "waits")
            assert m9.notes_pending() == [7], broken
            assert "cannot be read" in m9.note_wait_text() and m9.notes_to_ref() == "unreadable"
            assert raw(m.ref_notes_path()) == broken
            assert not os.path.exists(m.ref_notes_path() + ".tmp")
        with open(m.ref_notes_path(), "wb") as f:
            f.write(file_of([(20, "from_set_3")]))
        assert m9.notes_to_ref() == "written" and m9.notes_ref_ok and m9.notes_ref_known
        # a file that reads again and holds rows is the one of set 1 as it is: only the note that waited is added
        assert cd.read_ref_notes(m.ref_notes_path()) == {7: "waits", 20: "from_set_3"}
        # 5. A start that did not see set 1; the file there already holds the note that waits: nothing is written
        os.rename(ref_dir, away)
        m10 = restart(m)
        m10.set_note(8, "new_here")
        assert m10.notes_pending() == [8]
        os.rename(away, ref_dir)
        with open(m.ref_notes_path(), "wb") as f:
            f.write(file_of([(7, "waits"), (8, "new_here"), (20, "from_set_3")]))
        stamp = os.stat(m.ref_notes_path()).st_mtime_ns
        assert m10.notes_to_ref() == "same" and os.stat(m.ref_notes_path()).st_mtime_ns == stamp
        assert m10.notes_pending() == [] and m10.note_of(20) == "from_set_3" and m10.notes == {}
        # 6. A character the files of phy cannot take on this PC: that note waits, the others are written
        real = cd.locale.getpreferredencoding
        cd.locale.getpreferredencoding = lambda *a: "ascii"
        try:
            assert cd._fits_file("plain_note") and not cd._fits_file("café")
            # as from a notes file written on a PC with another code page
            m10.notes[7] = "café"
            m10.set_note(6, "new")
            assert m10.notes_to_ref() == "written" and m10.notes_pending() == [7]
            assert cd.read_ref_notes(m.ref_notes_path()) == {6: "new", 7: "waits", 8: "new_here",
                                                             20: "from_set_3"}
            # nothing is left to write: the word says that a note is held back, not that a write failed
            assert m10.notes_to_ref() == "held" and "held" in cd.NOTES_WAIT
        finally:
            cd.locale.getpreferredencoding = real
        del m10.notes[7]
        m10.write_notes()
        # 7. The file of set 1 is forced to the disk before it replaces the old one: when that fails the old file
        #    stays, no temporary file is left, and the note waits
        good = raw(m.ref_notes_path())
        m10.set_note(5, "flush")
        fsync = os.fsync

        def refused(fd):
            raise OSError(5, "Input/output error")

        os.fsync = refused
        try:
            assert m10.notes_to_ref() == "failed"
        finally:
            os.fsync = fsync
        assert raw(m.ref_notes_path()) == good and not os.path.exists(m.ref_notes_path() + ".tmp")
        assert m10.notes_pending() == [5]
        assert m10.notes_to_ref() == "written" and cd.read_ref_notes(m.ref_notes_path())[5] == "flush"
        # 8. A notes file of set 2 that can neither be read nor set aside is left as it is; the notes of the
        #    session stay in memory, the status line says so, and they still go into set 1
        with open(m.notes_path(), "w") as f:
            f.write("{ not json")
        set_aside = cd._set_aside

        def held(path, stem):
            raise PermissionError(13, "held by another program")

        cd._set_aside = held
        try:
            m11 = restart(m)
        finally:
            cd._set_aside = set_aside
        assert m11.notes_blocked and m11.notes == {} and m11.note_of(20) == "from_set_3"
        m11.set_note(8, "kept_in_memory")
        assert m11.notes_unsaved and m11.note_of(8) == "kept_in_memory"
        assert raw(m.notes_path()) == b"{ not json"
        assert m11.notes_to_ref() == "written" and cd.read_ref_notes(m.ref_notes_path())[8] == "kept_in_memory"
        assert raw(m.notes_path()) == b"{ not json" and m11.notes_unsaved
        assert not [n for n in os.listdir(m.cm_dir) if n.startswith("match_comments_unreadable_")]
        # at the next start it can be set aside, and the session writes its notes file again
        m12 = restart(m)
        assert not m12.notes_blocked and len([n for n in os.listdir(m.cm_dir)
                                              if n.startswith("match_comments_unreadable_")]) == 1
        assert m12.note_of(8) == "kept_in_memory" and m12.notes_pending() == []
        m12.set_note(5, "mine")
        with open(m.notes_path()) as f:
            assert [r["comment"] for r in json.load(f)["comments"] if r["ref_id"] == 5] == ["mine"]
        assert m12.notes_to_ref() == "written"
        # 9. Set 1 was away at the start and is back; the first write into it fails. What the file held at that
        #    read is known all the same: a note cleared afterwards keeps its record and still reaches set 1
        os.rename(ref_dir, away)
        m13 = restart(m)
        assert not m13.notes_ref_known and m13.notes_ref == m13.notes_seen and m13.note_of(5) == "mine"
        os.rename(away, ref_dir)
        m13.set_note(6, "second")
        os.fsync = refused
        try:
            assert m13.notes_to_ref() == "failed"
        finally:
            os.fsync = fsync
        assert m13.notes_ref_known and m13.notes_ref.get(5) == "mine"
        m13.set_note(5, "")
        assert m13.notes.get(5) == "" and m13.notes_pending() == [5, 6]
        assert m13.notes_to_ref() == "written"
        on_disk = cd.read_ref_notes(m.ref_notes_path())
        assert 5 not in on_disk and on_disk[6] == "second" and m13.notes == {}
        # 10. Outer white space in a record edited by hand is not a note that differs: nothing waits
        with open(m.notes_path()) as f:
            js = json.load(f)
        assert js["comments"] == []
        js["comments"] = [dict(reference=m.ref_folder, ref_key=m.ref_key, ref_id=6, comment=" second ")]
        with open(m.notes_path(), "w") as f:
            json.dump(js, f)
        m14 = restart(m)
        assert m14.notes == {} and m14.notes_pending() == [] and m14.note_of(6) == "second"


def test_link_any_candidate():
    """G14 / G15 (2026-12-09): a unit of set 1 that is not good and is linked is listed with the fixed
    candidates while it is linked; the setting is kept in reference.json."""
    live, ref = _sets()
    mm = api.Match(live, ref)
    assert [r["ref_id"] for r in mm.ref_rows()] == [5, 6]
    rows = mm.ref_rows(also=[10, 7, 987654])
    assert [(r["ref_id"], r["kind"]) for r in rows] == [(5, "good"), (6, "good"), (7, "noise"), (10, "unlabelled")]
    with tempfile.TemporaryDirectory() as d:
        m = _matcher(d)
        assert m.link_any is False
        assert cd._Matcher(_Controller(d), m.cm_dir, m.ref_folder, "depth", True, True).link_any is True
        L = {name: k for k, name in enumerate(cmt.LIST_COLUMNS)}
        before = m.fixed_rows()
        m.record(5, 5, "found")
        # a link to a good unit does not compute the list again
        assert m.fixed_rows() is before
        m.record(10, 10, "found")
        rows = m.fixed_rows()
        assert [r["ref_id"] for r in rows] == [5, 6, 10] and rows is m.fixed_rows()
        text, cells, states, cur = m.fixed_table()
        assert text == "2 fixed candidates: 1 confirmed, 1 left | 1 linked that is not good in set 1", text
        assert [c[L["kind"]] for c in cells] == ["", "", "unlabelled"] and states == ["linked", "good", "linked"]
        assert cells[2][L["link"]] == "10" and m.column("m_cls", 10) == "unlabelled"
        # the list steps over it like over the others
        m.walk = 6
        r, msg = m.step(+1)
        assert (r["ref_id"], msg) == (10, None)
        m.record(7, 7, "found")
        text, cells, states, cur = m.fixed_table()
        assert text.endswith("| 2 linked that are not good in set 1"), text
        # a link to confirm again on such a unit is said on top of the list too
        live_ids = [int(c) for c in m.match.live.desc["ids"]]
        m.controller.supervisor = _Supervisor([c for c in live_ids if c != 10])
        text, cells, states, cur = m.fixed_table()
        assert text.endswith("| 2 linked that are not good in set 1 (1 to confirm again)"), text
        m.controller.supervisor = _Supervisor(live_ids)
        assert m.fixed_table()[0].endswith("| 2 linked that are not good in set 1")
        # the list is on such a unit and its link is removed: its row leaves, and the next step of the list goes
        # on from its place, not from the top
        listed = [r["ref_id"] for r in m.fixed_rows()]
        k = listed.index(10)
        m.walk = 10
        m.forget(10)
        left = [r["ref_id"] for r in m.fixed_rows()]
        after = listed[k + 1] if k + 1 < len(listed) else None
        assert 10 not in left and m._walk_gap == (10, k, after), (left, m._walk_gap)
        r, msg = m.step(+1)
        assert (r["ref_id"], msg) == (left[min(k, len(left) - 1)], None) and m._walk_gap is None
        # the same backwards
        m.record(10, 10, "found")
        assert [r["ref_id"] for r in m.fixed_rows()] == listed
        m.walk = 10
        m.forget(10)
        r, msg = m.step(-1)
        assert (r["ref_id"], msg) == (left[max(k - 1, 0)], None)
        # a place kept for another unit is not used
        m.record(10, 10, "found")
        m.walk = 10
        m.forget(10)
        m.walk = left[0]
        r, msg = m.step(+1)
        assert (r["ref_id"], msg) == (left[1], None) and m._walk_gap is None
        # the place is the unit that followed, not the row number: a row that left above in between does not
        # shift it (here the row number kept is 0, and the unit that followed is now in row 1)
        m.walk = 987654
        m._walk_gap = (987654, 0, left[1])
        r, msg = m.step(+1)
        assert (r["ref_id"], msg) == (left[1], None)
        m.walk = 987654
        m._walk_gap = (987654, 0, left[1])
        r, msg = m.step(-1)
        assert (r["ref_id"], msg) == (left[0], None)
        # the unit that followed has left too: the row number is used
        m.walk = 987654
        m._walk_gap = (987654, 1, 424242)
        r, msg = m.step(+1)
        assert (r["ref_id"], msg) == (left[1], None)
        # a good unit never leaves the list: its place needs no record
        m.walk = 5
        m.forget(5)
        assert m._walk_gap is None
        m.record(5, 5, "found")
        # unlinked: it leaves the list
        m.forget(7)
        assert [r["ref_id"] for r in m.fixed_rows()] == [5, 6]
        assert m.fixed_table()[0] == "2 fixed candidates: 1 confirmed, 1 left"
        # the setting: one key of reference.json, the others stay
        with open(os.path.join(m.cm_dir, "reference.json"), "w") as f:
            json.dump({"reference": m.ref_folder, "order": "depth", "auto_waves": False}, f)
        assert m.set_option("link_any", True) is True
        with open(os.path.join(m.cm_dir, "reference.json")) as f:
            assert json.load(f) == {"reference": m.ref_folder, "order": "depth", "auto_waves": False,
                                    "link_any": True}
        # written through the temporary file, which is gone
        assert not os.path.exists(os.path.join(m.cm_dir, "reference.json.tmp"))
        os.remove(os.path.join(m.cm_dir, "reference.json"))
        m._warned.clear()
        assert m.set_option("link_any", False) is False
    # the keys: the match comment took the key of the white trace, which stays in the menu
    assert cd.SHORTCUTS["write_match_comment"] == "ctrl+alt+shift+w"
    assert cd.SHORTCUTS["toggle_candidate_in_waveform_view"] is None and cd.SHORTCUTS["link_any_candidate"] is None
    assert cd.CHECKABLE == {"link_any_candidate": "link_any"}


if __name__ == "__main__":
    for f in (test_kinds, test_fixed_candidates, test_candidates_of_a_cluster, test_shown_candidate,
              test_links_and_tables, test_list_steps, test_row_style, test_row_is_computed_once,
              test_candidates_that_stay_listed, test_descendants_after_undo,
              test_link_to_confirm_again_over_a_restart, test_links_file_that_cannot_be_written,
              test_links_file_that_cannot_be_read, test_flush_that_fails_keeps_the_old_file,
              test_cache_of_set_2_written_only_when_it_changed, test_cache_of_set_2_at_the_start,
              test_reference_command, test_columns_follow_the_link, test_match_comments,
              test_match_comments_that_must_not_be_lost, test_link_any_candidate):
        f()
        print("PASS", f.__name__)
