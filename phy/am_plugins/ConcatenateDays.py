"""
Match the clusters of the set open in phy (set 2) to the units of a set curated before (set 1)

Words
-----
    set 1            the set curated before. phy does not open it here; it
                     is only read.
    set 2            the set phy has open: the one being curated.
    candidate        a cluster of set 1 that could be the same unit as a
                     cluster of set 2.
    fixed candidate  a unit of set 1 labelled good; each one is looked
                     for among the clusters of set 2.
    match            a cluster of set 2 offered for, or linked to, a
                     candidate.
    link             "this cluster of set 2 is that fixed candidate",
                     confirmed by hand with a key.

What it does
------------
A "concat set" is several recording days sorted together. Every cluster of
set 2 is scored against the clusters of set 1 with `phy.am_match` (waveform,
position, auto-correlogram). The cluster view holds the result in the columns
below. They are hidden at the first start (see "Hidden columns"): the
CandidateView shows the same and more.

A cluster with a link shows the unit it is linked to in m_id, m_sc, m_q,
m_cls and m_comment, in place of its best candidate: with a confirmed link
the confirmed unit, with a link to confirm again (after a merge or a split)
the unit that was linked last. Without a link, or once the link is removed,
they show the best candidate again. m_g5 and m_n always count around the
best candidate.

    m_id   the best candidate of this cluster (its id in set 1)
    m_sc   its score, 0-100
    m_q    the stars of that candidate in set 1 (empty if none)
    m_cls  good (the best candidate is a good unit of set 1), noise (it is
           noise in set 1), unlabelled, new (no candidate above the cut),
           out (new or unlabelled, but outside the depth range curated in
           set 1). Any other label of set 1 is shown as it is (mua)
    m_g5   how many good units of set 1 are among the five best candidates,
           at any score. 1 or more: cycle through the 5 candidates
    m_n    how many clusters of set 2 share that best candidate
    m_lnk  the fixed candidate linked by hand to this cluster;
           "43?" = to confirm again: the linked cluster was merged or split
           away (kept over a restart once phy saved the merge or split),
           or the unit of set 1 was changed since (see "Rounds")
    m_comment  the comment written on the best candidate in set 1

A cluster with a confirmed link is drawn in blue in the cluster view and in
the similarity view (blue wins over the green of a good cluster). A cluster
that carries a link to confirm again is pale blue and italic.

A cluster of set 1 with fewer than 300 spikes that is not labelled good is
never a candidate: a few outlier spikes cut from a unit and marked noise
would otherwise compete with the unit itself.

It only informs. Nothing is linked without the key. It never changes the
curation of set 2 (spike_clusters.npy, cluster_*.tsv) and never changes a
file of set 1. The two files it may add to the folder of set 1 are
cluster_match_comment.tsv (see "Match comments") and match_links.json (see
"Rounds"). phy's own export
cluster_info.tsv carries the m_ columns like every column of the table,
hidden or not, and m_lst (the state of the link: confirmed / again), which
is not shown as a column.

Rounds (2026-12-11)
-------------------
The work goes back and forth: confirm the sure matches in set 2 and write a
match comment on a unit of set 1 that must be merged or cleaned first; save
and close; fix those units in phy on set 1; open set 2 again and confirm
them. One start of phy on set 2 is one round. At the start:

- The links follow set 1. A unit of set 1 that was merged or split since has
  a new id (phy never uses an id twice). What each id became is read from
  the copy of spike_clusters.npy kept with the cache of set 1 and the file
  set 1 has now, and kept in concat_match/set1_changes.json. A link moves to
  the new id as it is only when nothing is open: every cluster that went
  into the new unit went in whole, each had a record, and all records say
  the same (two units linked to one match and merged in set 1 become one
  link). In every other case (merged with a cluster that had no link, split,
  units with different matches merged) the link goes to the largest part and
  is to confirm again: pale blue, "43?", b confirms it, shift+b removes it.
  A "no match" on a unit that was changed is dropped. Nothing is decided for
  the user.
- The confirmed pairs leave the pools. A unit of set 1 with a confirmed link
  is no candidate for another cluster, and its cluster of set 2 is no match
  for another unit; the pair keeps its own score and its columns. A unit
  recorded as "no match" is no candidate either. A link to confirm again
  does not count: both its sides are in the pools. During the session a
  link that is removed (or replaced) puts its pair back at once; a link that
  is confirmed leaves the pools at the next start.
- The confirmed pairs anchor the depth shift: each votes with the weight of
  3 ordinary pairs, in the same vote as before (the most frequent
  displacement per depth window). Without confirmed links the estimate is
  the one of before. It is computed at the start only.

At phy's save and at the close the plugin writes match_links.json into the
folder of set 1: which of its units have a confirmed link here. When phy
opens set 1 (a folder with that file and without concat_match/
reference.json), the plugin draws those units in blue in the cluster view
and the similarity view, and does nothing else: no engine, no cache, no
view, no key. A unit that is merged or split there gets a new id and is no
longer blue. (m_lst, the state of the row, is then also a column of the
cluster_info.tsv that phy exports for set 1.)

Hidden columns
--------------
At the first start with a set 1 the m_ columns are hidden through the plugin
HideColumns (menu button of the cluster view > Columns: tick a column to
show it; the choice is kept). They are still computed: the filters of the
menu Concat, the blue rows and cluster_info.tsv do not change. This is done
once (kept in plugin_concatenatedays.json, next to the files of phy's other
plugins); without HideColumns the columns stay shown.

Match comments
--------------
A note on a unit of set 1, written while curating set 2 (ctrl+alt+shift+w,
on the candidate shown in white): for instance on a unit without label that
has a match here. It works like a comment of WriteComments on one cluster:
the prompt holds the note that is there, what is typed replaces it, the
words are joined by the delimiter of WriteComments ('_'), '!' alone or an
empty line clears it, '~word' removes a word. No short hand letters.
The note is shown in the column match_comment of the two tables. It is kept
in concat_match/match_comments.json of set 2 at once, and at phy's save, and
when phy closes, it is written into the folder of set 1 as
cluster_match_comment.tsv, where phy shows it as its own column
match_comment. cluster_comment.tsv of set 1 and every other file of set 1
stay as they are. When the folder of set 1 is not reachable the notes wait
in set 2 until a save that reaches it. A note is not undone with phy's undo:
write it again, or clear it.
The file of set 1 is the one place of a note (2026-12-11). There it is a
label of phy: phy on set 1 shows it, carries it over a merge or a split,
and it can be changed there; the next start of set 2 shows what set 1 holds.
match_comments.json of set 2 holds only the notes that have not reached set
1 yet, and a copy of what the file of set 1 held when it was last seen
("in_set1": shown while set 1 is away, and written back if that file comes
back missing or holding only zeros after a stop of the PC).
Limits. Do not keep phy open on set 1 while notes
are written from a set 2: at its save, phy on set 1 writes back the notes it
read at its start. A note takes only the characters that the files of phy
take on this PC (its code page). phy reads a label made only of digits as a
number: on set 1 it shows the note 12_13 as 1213 (here the text is kept). A
file of set 1 that cannot be read is left
as it is, and the notes wait. After a stop of phy in the middle of a write,
a file cluster_match_comment.tsv.tmp can stay in the folder of set 1; the
next write replaces it.

Switch on
---------
    python -m phy.am_match reference <folder of set 2> <folder of set 1>

writes <folder of set 2>/concat_match/reference.json. Without that file the
plugin does nothing at all. What it writes goes into
<folder of set 2>/concat_match/ (ref_cache/, live_cache.npz, links.json,
match_comments.json, set1_changes.json, reference.json). Four things are
kept elsewhere: the match comments and the confirmed links in the folder of
set 1 (cluster_match_comment.tsv and match_links.json, see above); which of
its three views were open, in phy's own GUI state file
(key ConcatenateDays); and that the m_ columns were hidden once, in
plugin_concatenatedays.json in phy's configuration folder.

The white trace over raw and mean waveforms needs the mean raw waveform of
every cluster of set 1 (concat_match/ref_cache/mean_waves.npz). The plugin
builds that file at the start of phy when it is missing, belongs to another
set 1, or lacks clusters of set 1 that changed since: it reads 100 spikes
per cluster from the raw binary of set 1 (read-only, a plain file handle),
about 2 minutes for 1,000 clusters the first time, before phy's window
opens. While curating, the binary of set 1 is never read.

    python -m phy.am_match waves <folder of set 2>

does the same ahead of time, so that no start waits. `"auto_waves": false`
in reference.json switches the build at the start off.

Actions (menu "Concat")
-----------------------
    b                  confirm link: the one selected cluster is the
                       candidate shown in white (a good unit of set 1; any
                       candidate while "Link any candidate" is ticked)
    shift+b            remove the link of the selected cluster. When the
                       candidate shown in white is the list's and is
                       recorded as "no match", that record is removed
    ctrl+shift+down    next candidate of the selected cluster: the white
                       trace and the CandidateView move to it
    ctrl+shift+up      previous candidate
    ctrl+alt+shift+f   next fixed candidate of the list (selects its
                       confirmed match, else its best match)
    ctrl+alt+shift+d   previous fixed candidate
    ctrl+alt+shift+c   next of the 5 best matches of that fixed candidate
    ctrl+alt+shift+x   that fixed candidate has no match in this set
    ctrl+alt+shift+i   match info line on every selection, on / off
    ctrl+alt+shift+w   write a match comment on the candidate shown in
                       white (see "Match comments")
    (menu only)        the candidate as a white trace in the waveform
                       view, on / off (over templates, raw spikes and mean
                       waveforms)
    (menu only)        Link any candidate, a tick: confirm link also takes
                       a candidate that is not good in set 1 (no label,
                       mua, noise). Off by default; kept for the set as
                       "link_any" in reference.json. Such a unit is listed
                       in the CandidateListView while it is linked. With
                       the tick off, the links made before stay.
    (menu only)        three filters of the cluster view, with phy's own
                       filter: m_cls is good (the linked unit, else the best
                       candidate), a good unit among the 5 candidates, m_cls
                       is noise. Esc (phy's own key) clears the filter.

Which candidate is "shown" for the selected cluster: the one picked in the
CandidateView (a click or ctrl+shift+down / up), until another cluster is
selected; else the fixed candidate of the list, when the list selected this
cluster; else the best candidate.

Views (menu View > "Add <name of the view>")
-----------------------------------------
    CandidateView      the candidates of the selected cluster, best first:
                       the clusters of set 1 it could be. Green = good in
                       set 1, grey = noise, blue = linked already. The
                       marked row is the white trace. Below the five best:
                       the list's fixed candidate while the list holds this
                       cluster, and the fixed candidates linked to it.
    CandidateListView  the fixed candidates, one per row, and how many are
                       left. Blue = a match is confirmed. A click selects
                       its match in phy.
    ConcatMatchView    the selected cluster (blue; a second one red)
                       against the shown candidate (light gray): waveforms
                       on 9 rows, auto-correlograms, amplitude and rate per
                       session.

The two tables are opened at the first start (the CandidateListView under
the cluster view, the CandidateView under the similarity view); a table that
was closed stays closed at the next start. The ConcatMatchView is opened
from the menu View > "Add ConcatMatchView"; its lower panel shows the
template amplitude (amplitudes.npy) and the rate per session.
The three views are remembered: what was open at the last start with a set 1
is open again, also after phy was opened on a folder without a set 1.

links.json may hold the records of several sets 1; a set 1 is known by the
last two parts of its path (the drive letter may change). It is forced to
the disk at every link action, so a stop of the PC does not empty it. A
links.json that cannot be read is set aside as links_unreadable_<date>.json
(never deleted) and the session starts without links; the CandidateListView
says so. The caches (ref_cache/, live_cache.npz) are built again when they
cannot be read. In the code and in
the files, set 1 is `ref` / `reference` and set 2 is `live`: the older words.
"""

import os
import csv
import json
import time
import locale
import logging
import traceback

import numpy as np

from phy import IPlugin, connect

logger = logging.getLogger('phy')

COLUMNS = ('m_id', 'm_sc', 'm_q', 'm_cls', 'm_g5', 'm_n', 'm_lnk', 'm_comment')

# Not a column: the state of the link of a cluster ('confirmed', 'again' or ''). It is computed with the columns,
# and when a table page is built it becomes an attribute of each row (data-m_lst) in place of a column, so that
# one style rule colours the row and nothing runs on a selection.
LINK_STATE = 'm_lst'

# how many candidates the CandidateView lists and the keys cycle through
N_CANDIDATES = 5

# The views of the plugin that are remembered between starts, each with whether it is open at the very first
# start. phy's own record of open views is not enough: a start on a folder without a set 1 cannot make these views
# and forgets them.
REMEMBERED = (('CandidateView', True), ('CandidateListView', True), ('ConcatMatchView', False))

SHORTCUTS = {
    'confirm_link': 'b',
    'remove_link': 'shift+b',
    'next_candidate': 'ctrl+shift+down',
    'previous_candidate': 'ctrl+shift+up',
    'next_fixed_candidate': 'ctrl+alt+shift+f',
    'previous_fixed_candidate': 'ctrl+alt+shift+d',
    'next_match': 'ctrl+alt+shift+c',
    'no_match_in_this_set': 'ctrl+alt+shift+x',
    'toggle_match_info': 'ctrl+alt+shift+i',
    'write_match_comment': 'ctrl+alt+shift+w',
    # menu only since 2026-12-09: its key went to the match comment (he rarely switches the white trace off)
    'toggle_candidate_in_waveform_view': None,
    'link_any_candidate': None,
    'filter_best_candidate_good': None,
    'filter_good_among_5_candidates': None,
    'filter_best_candidate_noise': None,
}

ALIASES = {
    'confirm_link': 'cdf',
    'remove_link': 'cdr',
    'next_candidate': 'cdj',
    'previous_candidate': 'cdk',
    'next_fixed_candidate': 'cdn',
    'previous_fixed_candidate': 'cdp',
    'next_match': 'cdc',
    'no_match_in_this_set': 'cdx',
    'toggle_match_info': 'cdi',
    'write_match_comment': 'cdm',
    'toggle_candidate_in_waveform_view': 'cdw',
    'link_any_candidate': 'cda',
    'filter_best_candidate_good': 'cfg',
    'filter_good_among_5_candidates': 'cf5',
    'filter_best_candidate_noise': 'cfn',
}

# a selection made by the plugin that phy has not confirmed after this long no longer blocks Confirm link
PENDING_TIMEOUT_S = 5.0

# the two tables are filled again this long after the last clustering change or link change
TABLE_DELAY_MS = 150

# A waveform view that phy's worker thread is drawing is drawn again by the plugin this long later, and at most this
# many times (2 s): the plugin never draws a view while phy's own thread fills it.
REDRAW_RETRY_MS = 50
REDRAW_TRIES = 40

# the actions that carry a tick in the menu: the name of the action -> the attribute of the matcher it shows
CHECKABLE = {'link_any_candidate': 'link_any'}

# the notes written from set 2 on units of set 1, kept in concat_match/ of set 2 (the copy this set owns)
NOTES_FILE = 'match_comments.json'
# 2 (2026-12-11): the file holds only the notes that have not reached the file of set 1 yet. Before, it held every
# note this set 2 had written, and such a note won over a later change in set 1.
NOTES_FORMAT = 2
# The second and last file the plugin may add to the folder of set 1 (2026-12-11): which units of set 1 have a
# confirmed link in a set 2; phy on set 1 draws them in blue. Not a cluster_*.tsv on purpose: phy does not read it
# as a label (it would carry it over merges and write it back), and it is neither in the copy kept with the cache
# of set 1 nor among the files watched for a change of set 1.
MATCH_LINK_FILE = 'match_links.json'

# The plugin's own file in phy's configuration folder, next to those of the other plugins: it keeps that the m_
# columns were hidden once. phy writes its GUI state only at a clean close, and one state for all its windows.
MARKER_FILE = 'plugin_concatenatedays.json'

# why the match comments were not written into set 1, for the log (the words of _Matcher.notes_to_ref)
NOTES_WAIT = {'unreachable': 'the folder of set 1 is not reachable',
              'unreadable': 'the file of set 1 cannot be read and is left as it is',
              'failed': 'the file of set 1 could not be written (see the log)',
              'held': 'a character that the files of phy cannot take on this PC (see the log)'}

# heights (relative) of phy's table and of the plugin's table placed under it at the first start
PLACE_HEIGHTS = {'CandidateListView': (2, 1), 'CandidateView': (3, 2)}


def ref_key(path):
    """A set 1 is known by the last two parts of its path: the drive letter of the SSD may change."""
    parts = os.path.normpath(str(path)).replace('\\', '/').rstrip('/').split('/')
    return '/'.join(parts[-2:])


def _atomic_json(path, obj):
    """Write to a temporary file, force it to the disk, then replace: neither a crash of phy nor a stop of the PC
    leaves half a file. Without the flush to disk, a PC that loses power seconds after the replace can come back
    with a file of the right size that holds only zeros (seen on the lab PC, 2026-12-08). The links are made by
    hand and cannot be computed again, so the few milliseconds are spent; this runs on a hand action only (a
    link, a note, a setting).

    A flush that fails stops the write, on purpose: the file that was there stays, the caller keeps the links in
    memory, says NOT SAVED in the status line and writes again at phy's next save and at the close. The flush is
    the first call that tells whether the disk took the bytes, and Windows gives the same error for a disk fault
    as for a drive that has no flush; replacing a good file by one the disk may not hold would be the worse
    mistake. On a drive without a flush no link reaches the file, and every status line says so."""
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _set_aside(path, stem):
    """Rename a file that cannot be read to <stem>_<date>.json next to it, never over a file set aside before.
    Returns the new name. The file is never deleted and never written over."""
    folder = os.path.dirname(path)
    stamp = time.strftime('%Y%m%d_%H%M%S')
    aside = os.path.join(folder, '%s_%s.json' % (stem, stamp))
    k = 1
    while os.path.exists(aside):
        k += 1
        aside = os.path.join(folder, '%s_%s_%d.json' % (stem, stamp, k))
    os.replace(path, aside)
    return os.path.basename(aside)


def comment_delimiter():
    """The delimiter of the plugin WriteComments ('_' unless its configuration file says otherwise): a match
    comment joins its words the same way as a comment of phy."""
    try:
        from phy.utils import phy_config_dir
        with open(os.path.join(str(phy_config_dir()), 'plugin_writecomments.json')) as f:
            d = json.load(f).get('delimiter', '_')
        return d if isinstance(d, str) and d else '_'
    except Exception:
        return '_'


def note_text(typed, old, delimiter='_'):
    """The note that results from what was typed in the prompt, for one unit, with the marks of WriteComments:
    the words are joined by the delimiter and replace the old note; '!' in front means the same (replace), '!'
    alone or nothing clears the note; '~' in front removes the words that follow from the old note. No short
    hand letters: a note is free text. Tabs and line ends become one space first: the note is one cell of a
    tab-separated file."""
    typed = ' '.join(str(typed).split())
    typed = typed.lstrip('!').strip()
    remove = typed.startswith('~')
    typed = typed.lstrip('~').strip()
    new = delimiter.join(w for w in typed.split(' ') if w)
    if not remove:
        return new
    gone = set(p for p in new.split(delimiter) if p)
    return delimiter.join(p for p in str(old or '').split(delimiter) if p and p not in gone)


def _fits_file(text):
    """Whether a note can be written in the encoding phy reads and writes its cluster_*.tsv with (the code page
    of the PC). One note that cannot must not hold the others back."""
    try:
        str(text).encode(locale.getpreferredencoding(False))
        return True
    except Exception:
        return False


def read_ref_notes(path):
    """cluster_match_comment.tsv of set 1 as {id: note}. {} when there is no file, or a file that holds nothing
    (empty, or only zeros after a stop of the PC: nothing in it can be lost, so it may be written again). Any
    other file must read as a header and rows of (id, note), the layout phy writes. If one row does not, the
    error goes up and the caller leaves the file as it is: a row this code cannot read would be lost at the next
    write."""
    if not os.path.exists(path):
        return {}
    with open(path, 'rb') as f:
        raw = f.read()
    if not raw.strip(b'\x00 \t\r\n'):
        return {}
    if b'\x00' in raw:
        # part of the file is zeros: what is left of it must not be written over
        raise ValueError('zeros inside the file')
    with open(path, 'r', newline='') as f:
        rows = list(csv.reader(f, delimiter='\t'))
    if not rows or len(rows[0]) != 2 or rows[0][1].strip() != 'match_comment':
        raise ValueError('not the header of a match comment file: %r' % (rows[:1],))
    out = {}
    for row in rows[1:]:
        if not row:
            # an empty line
            continue
        if len(row) != 2:
            raise ValueError('a row that is not (id, note): %r' % (row,))
        rid = int(row[0])
        if '\n' in row[1] or '\r' in row[1]:
            # an open quote has taken the lines that follow into this note: they must not be lost at a write
            raise ValueError('a line end inside the note of %d' % rid)
        text = row[1].strip()
        if text:
            out[rid] = text
    return out


def _holds_nothing(path):
    """True when cluster_match_comment.tsv of set 1 is missing, empty or only zeros (what a stop of the PC leaves
    of a file that was being saved). A file with its header and no row is not that: its notes were cleared."""
    if not os.path.exists(path):
        return True
    with open(path, 'rb') as f:
        return not f.read().strip(b'\x00 \t\r\n')


def write_ref_notes(path, notes):
    """Write cluster_match_comment.tsv with the writer phy uses for its own cluster_*.tsv, so that a note reads
    back as it was written, also one that starts with a quote: a header, then one line per cluster. Written next
    to its place, forced to the disk, then moved (see _atomic_json for why)."""
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', newline='') as f:
            w = csv.writer(f, delimiter='\t')
            w.writerow(['cluster_id', 'match_comment'])
            for rid in sorted(notes):
                w.writerow([rid, notes[rid]])
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            # the half-written copy this call made, never a file of set 1
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        raise


def _state_as_row_attribute(view, cmt):
    """A page of phy's cluster view or similarity view is about to be built. The state of the link (m_lst) leaves
    the columns and becomes an attribute of each row, with the two rules that colour a linked row. Used when phy
    has set 2 open (the full plugin) and when it has a set 1 open (the blue rows only)."""
    if view.__class__.__name__ not in ('ClusterView', 'SimilarityView'):
        return
    names = list(view.value_names)
    # phy lists the row attributes in one entry {'data': [...]}; without it this is not phy's layout
    if not any(isinstance(v, dict) and 'data' in v for v in names):
        return
    out = []
    for v in names:
        if v == LINK_STATE:
            continue
        if isinstance(v, dict) and 'data' in v and LINK_STATE not in v['data']:
            v = dict(v, data=list(v['data']) + [LINK_STATE])
        out.append(v)
    columns = [c for c in view.columns if c != LINK_STATE]
    view.value_names = out
    view.columns = columns
    # a page that is built again keeps its headers: the rules are added once
    if not any(cmt.ROW_STYLE_MARK in h for h in view.builder.headers):
        view.builder.add_style(cmt.row_style(LINK_STATE))


def read_linked_units(path):
    """match_links.json of a set 1 as the set of its cluster ids that have a confirmed link in some set 2."""
    with open(path) as f:
        sets = json.load(f).get('sets') or {}
    linked = set()
    for entry in sets.values():
        linked.update(int(c) for c in (entry.get('links') or {}))
    return linked


def _plain_stars(v):
    """Stars as a plain int when they are a number (the table is JSON), else the text, else ''."""
    if v is None or v == '':
        return ''
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return str(v)


def _stars_words(v):
    """'2 stars', '1 star' or 'no stars'."""
    stars = _plain_stars(v)
    if stars == '':
        return 'no stars'
    return '%s star%s' % (stars, '' if stars == 1 else 's')


def _f2(x):
    """A term of the score with two decimals; '-' when it does not exist."""
    return '-' if x is None or not np.isfinite(x) else '%.2f' % x


def _sc100(x):
    """A score as 0-100, like the column m_sc; '-' when the pair has no score."""
    return '-' if x is None or not np.isfinite(x) else int(round(100 * x))


class _Matcher(object):
    """The match of set 2 (open in phy) against set 1, kept in step with phy's clustering."""

    def __init__(self, controller, cm_dir, ref_folder, order, auto_waves=True, link_any=False):
        self.controller = controller
        self.cm_dir = cm_dir
        self.ref_folder = os.path.abspath(ref_folder)
        self.ref_key = ref_key(self.ref_folder)
        self.order = order
        # build the mean raw waveforms of set 1 at the start when they are missing (see load_waves)
        self.auto_waves = bool(auto_waves)
        # False (the default): Confirm link takes only a good unit of set 1. True: any candidate, also one
        # without label or labelled mua or noise ("link_any" in reference.json, the tick in the menu Concat)
        self.link_any = bool(link_any)
        self.ref_from_cache_only = False
        # (means that can be used, clusters of set 1), set when the mean file is read
        self.waves_count = (0, 0)
        self.match = None
        self.links = {}
        # records of other sets 1 in links.json: written back untouched
        self.other_links = []
        # raised by every change of the links: what is computed from them is kept until then
        self._links_n = 0
        # id in set 1 -> the value of _links_n when its link was made in this session: the time of a record
        # counts whole seconds, and two links can be made within one
        self._link_seq = {}
        # ((version, _links_n), {cluster of set 2: the candidate its link points to, or None}), see
        # linked_candidate
        self._link_rows = None
        # The notes written from set 2 on units of set 1 (match comments). notes: id in set 1 -> text, as written
        # in this set 2 ('' = cleared here and not yet taken out of the file of set 1). notes_ref: what the file
        # of set 1 (cluster_match_comment.tsv) held when it was last read or written. other_notes: records of
        # other sets 1 in the file of this set 2, written back untouched.
        self.notes = {}
        self.notes_ref = {}
        self.other_notes = []
        # What the file of set 1 held when this set 2 last read or wrote it (kept in the notes file of set 2 as
        # "in_set1"): shown while set 1 is away, and written back when that file comes back missing or holding
        # only zeros. other_seen: the same of other sets 1, written back untouched.
        self.notes_seen = {}
        self.other_seen = {}
        # True while the last write of the notes file of set 2 failed: the notes are then in memory only
        self.notes_unsaved = False
        # False while the file of set 1 cannot be read: it is then left as it is (tried again at every save)
        self.notes_ref_ok = True
        # True once the file of set 1 was read in this session. Until then (the drive of set 1 is unplugged, or
        # the file cannot be read) a note cleared here is kept as a record: the file may still hold the old note.
        self.notes_ref_known = False
        # True when the notes file of set 2 could neither be read nor set aside at the start: it is then not
        # written in this session, so that it is surely left as it is
        self.notes_blocked = False
        self._delimiter = None
        # (cluster id, time) of a selection the plugin asked for and phy has not confirmed yet
        self.pending = None
        self.descendants = {}
        # the fixed candidate the list is on (next / previous fixed candidate, a click in the CandidateListView)
        self.walk = None
        # (id, row) of the unit the list was on when it left the list (a unit that is not good, listed only while
        # it is linked): the next step of the list goes on from that row and not from the top
        self._walk_gap = None
        # the cluster of set 2 the list selected for it: while that cluster is the selected one, the candidate
        # shown for it is the list's fixed candidate
        self.walk_sel = None
        # (cluster of set 2, candidate of set 1) picked in the CandidateView; it ends when another cluster is
        # selected
        self.pick = None
        self.cand_k = 0
        self.show_info = False
        # mean raw waveforms of set 1 (phy.am_match.rawmean.Waves), None when there is no mean file
        self.waves = None
        # raised when the scores change (clusters added or dropped): what is computed from them is kept until then
        self.version = 0
        # (version, order) and the rows of the fixed candidates computed for it
        self._fixed = None
        # (version, {cluster id: its row of live_row()}): the eight columns of a cluster share one computation,
        # kept until the scores change
        self._rows = (0, {})
        # cluster ids whose entry in descendants was read from links.json and not seen by this session
        self._seeded = set()
        # True while the last write of links.json failed: the links are then in memory only
        self.links_unsaved = False
        # the name a links.json that could not be read was set aside under at this start, else None
        self.links_set_aside = None
        # the value of self.version when live_cache.npz last held set 2 as it is in memory; None = not on disk yet
        self._live_saved = None
        # (phy's array of cluster ids, the same ids as a set): made once per clustering change
        self._cur = None
        # the cluster ids of set 1 (sorted), and (that array, the same ids as a set): see ref_known
        self.ref_ids = None
        self._refset = None
        self._warned = set()
        self.timing = {}

    # -- safety ---------------------------------------------------------------

    def warn_once(self, where):
        """One warning per place: an engine failure must never flood the log or stop curation."""
        if where in self._warned:
            return
        self._warned.add(where)
        logger.warning('ConcatenateDays: %s failed (shown once):\n%s', where, traceback.format_exc())

    # -- build ----------------------------------------------------------------

    def build(self):
        """Set 1 (cached), set 2 (cached per cluster), then the match."""
        from phy.am_match import api
        from phy.am_match import loading as ld
        from phy.am_match import rekey as rk
        t0 = time.perf_counter()
        ref_cache = os.path.join(self.cm_dir, 'ref_cache')
        ref = None
        self.ref_from_cache_only = False
        if api.Reference.cache_exists(ref_cache):
            try:
                ref = api.Reference.load(ref_cache)
            except Exception:
                # a cache file cut short by a stopped run: built again below
                logger.debug('ConcatenateDays: the cache of set 1 could not be read; it is built again.')
                ref = None
        if ref is not None:
            # the same set 1 even when the drive letter changed
            same_ref = ref_key(ref.folder or '') == self.ref_key
            if not os.path.isdir(self.ref_folder):
                # the SSD is unplugged: the cache is all there is, and it is enough to match
                if same_ref:
                    self.ref_from_cache_only = True
                    logger.info('ConcatenateDays: folder of set 1 %s not reachable; using its cache.',
                                self.ref_folder)
                else:
                    ref = None
            elif not same_ref or ref.is_stale(self.ref_folder):
                # a cache of another set 1, or of an older curation of it, is rebuilt
                if same_ref:
                    # Set 1 was curated since. What its cluster ids became is written down now: the build below
                    # replaces the copy of its old spike_clusters.npy, and the links follow that map (follow_set1).
                    rk.keep_changes(self.ref_folder, ref_cache, (ref.mtimes or {}).get('spike_clusters.npy'))
                ref = None
        if ref is None:
            ref = api.Reference.from_folder(self.ref_folder, ref_cache)
            try:
                ref.save(ref_cache)
            except Exception:
                # set 1 is complete in memory, so the match goes on; the cache is written at a later start
                # (Windows refuses the move while another program, such as the waves command, has the file open)
                self.warn_once('saving the cache of set 1')
            # the arrays are only needed to build; dropping them frees about a GB
            ref.arrays = None
        self.ref_ids = np.asarray(ref.desc['ids'])
        # The links and the notes are read before the match is built: the confirmed pairs anchor the shift and
        # leave the pools (see pairs_at_start). First they follow set 1 to the ids it has now.
        self.load_links()
        try:
            self.load_notes()
        except Exception:
            self.warn_once('reading the match comments')
        followed = []
        try:
            followed = self.follow_set1()
        except Exception:
            self.warn_once('following the new ids of set 1 (a link to an id that set 1 no longer has is shown to '
                           'confirm again)')
        t1 = time.perf_counter()
        model = self.controller.model
        folder = str(self.controller.dir_path)
        # spike_samples are the integer sample indices of spike_times.npy; spike_times are in seconds
        st = model.spike_samples
        sc = model.spike_clusters
        templates = np.load(os.path.join(folder, 'templates.npy'))
        winv = np.load(os.path.join(folder, 'whitening_mat_inv.npy'))
        starts, names, _ = ld.read_sessions(folder)
        live_cache = os.path.join(self.cm_dir, 'live_cache.npz')
        live = api.LiveSet.from_cache(live_cache, st, sc, model.spike_templates, model.amplitudes,
                                      model.channel_positions, starts, fs=float(model.sample_rate),
                                      templates=templates, winv=winv, sess_names=names)
        live_on_disk = self.live_cache_at_start(live, live_cache)
        t2 = time.perf_counter()
        pairs, absent = self.pairs_at_start(live.desc['ids'])
        self.match = api.Match(live, ref, pairs=pairs, absent=absent)
        t3 = time.perf_counter()
        if pairs or absent:
            logger.info('ConcatenateDays: %d confirmed pair(s) anchor the shift and are out of the pools; %d unit(s) '
                        'of set 1 recorded as "no match" are out of the pool.', len(pairs), len(absent))
        self.version += 1
        self._live_saved = self.version if live_on_disk else None
        self.timing = dict(reference=t1 - t0, live=t2 - t1, match=t3 - t2, total=t3 - t0,
                           live_reused=live.n_reused, live_total=len(live.desc['ids']))
        logger.info('ConcatenateDays: match against %s built in %.1f s (set 1 %.1f s, set 2 %.1f s with %d of '
                    '%d clusters from the cache, match %.1f s).', self.ref_folder, t3 - t0, t1 - t0, t2 - t1,
                    live.n_reused, len(live.desc['ids']), t3 - t2)
        n_small = int(self.match.too_small.sum())
        if n_small:
            logger.info('ConcatenateDays: %d of the %d clusters of set 1 have fewer than %d spikes and are not good: '
                        'they are never a candidate.', n_small, len(self.ref_ids), api.REF_MIN_SPIKES)
        try:
            # the files are written now that the match exists (a record says whether its cluster of set 2 is there)
            self.keep_followed(followed)
        except Exception:
            self.warn_once('writing the links under the new ids of set 1 (done again at the next start)')
        self.load_waves(ref_cache, ref)

    def pairs_at_start(self, live_ids):
        """What the links say when phy starts on set 2: (the confirmed pairs as (id in set 1, id in set 2), the
        units of set 1 recorded as having no match here). One start is one round: these pairs anchor the shift
        and leave both pools before the best candidates are computed (api.Match). A link to confirm again is not
        among them, so both its sides are in the pools. A link confirmed during the session changes nothing
        until the next start; a link removed during the session puts its pair back at once (forget)."""
        have = set(int(c) for c in live_ids)
        pairs = []
        absent = []
        for rid, rec in sorted(self.links.items()):
            if self.changed_in_set1(rec):
                continue
            if rec.get('live_id') is None:
                absent.append(int(rid))
            elif int(rec['live_id']) in have:
                pairs.append((int(rid), int(rec['live_id'])))
        return pairs, absent

    def follow_set1(self):
        """Set 1 was curated again since the links were made (see phy.am_match.rekey): bring the links, and the
        notes that still wait here, to the cluster ids set 1 has now. In memory only; returns the entries of
        set1_changes.json that were applied, for keep_followed(). Each entry is applied once."""
        from phy.am_match import rekey as rk
        path = os.path.join(self.cm_dir, rk.CHANGES_FILE)
        todo = [e for e in rk.read_changes(path) if not e.get('applied')]
        for entry in todo:
            became = rk.entry_map(entry)
            self.links, lines = rk.follow_links(self.links, became)
            self.notes, more = rk.follow_notes(self.notes, became)
            for line in lines + more:
                logger.info('ConcatenateDays: set 1 was curated again: %s.', line)
        if todo:
            self._links_n += 1
        return todo

    def keep_followed(self, todo):
        """Write the links and the notes that follow_set1() moved, then mark its entries as applied. When a write
        fails the entries stay as they are and the next start applies them again, which changes nothing twice."""
        from phy.am_match import rekey as rk
        if not todo:
            return
        self.write_links()
        self.write_notes()
        if self.links_unsaved or (self.notes_unsaved and not self.notes_blocked):
            # said in the log by the write that failed
            return
        path = os.path.join(self.cm_dir, rk.CHANGES_FILE)
        entries = rk.read_changes(path)
        stamp = time.strftime('%Y-%m-%d %H:%M:%S')
        for entry in entries:
            if not entry.get('applied'):
                entry['applied'] = stamp
        rk.write_changes(path, entries)

    def read_waves(self, rawmean, ref_cache, ref):
        """The mean file as it is on disk: (the means that can be used or None, why a build is needed or '')."""
        waves = rawmean.Waves.load(ref_cache)
        if waves is None:
            # no file, or a file that cannot be read (zeros after a stop of the PC): both are built
            if os.path.exists(os.path.join(ref_cache, rawmean.FILE_NAME)):
                return None, 'the mean raw waveforms of set 1 on disk could not be read'
            return None, 'no mean raw waveforms of set 1 yet'
        # a file built for another set 1 is never used: between two sorts an equal id and spike count can be
        # chance, and the white trace would then be a unit of the other set
        if not waves.from_reference(self.ref_key):
            return None, 'the mean raw waveforms on disk were built for another set 1 (%s)' % (
                waves.meta.get('reference', '?'))
        self.waves_count = waves.mark_current(ref.desc['ids'], ref.desc['nsp'], ref.desc['peak'])
        if waves.n_stale:
            return waves, '%d of the %d clusters of set 1 changed since their mean raw waveforms were built' % (
                waves.n_stale, self.waves_count[1])
        return waves, ''

    def load_waves(self, ref_cache, ref):
        """The mean raw waveforms of set 1: one small file read at the start, so no raw data of set 1 is read
        while curating.

        When the file is missing, belongs to another set 1, or lacks clusters of set 1 that changed since, it is
        built here, before phy's window opens: the same work as `python -m phy.am_match waves` (about 2 minutes
        for 1,000 clusters the first time, then only the changed clusters). `"auto_waves": false` in
        concat_match/reference.json switches this off; the command then builds them."""
        self.waves = None
        try:
            from phy.am_match import rawmean
            t = time.perf_counter()
            folder = str(self.controller.dir_path)
            waves, why = self.read_waves(rawmean, ref_cache, ref)
            # what can be used now stays in use if the build below cannot run
            self.waves = waves
            if why and not self.auto_waves:
                logger.info('ConcatenateDays: %s (python -m phy.am_match waves "%s" builds them).', why, folder)
            elif why and self.ref_from_cache_only:
                logger.info('ConcatenateDays: %s; the folder of set 1 is not reachable, so they are not built '
                            'now.', why)
            elif why:
                how_long = 'only the changed clusters' if waves is not None else 'about 2 minutes for 1,000 clusters'
                logger.info('ConcatenateDays: %s. They are read from the raw binary of set 1 now (%s); '
                            'phy opens when this is done.', why, how_long)
                try:
                    out = rawmean.build(folder, log=lambda s: logger.info('ConcatenateDays: %s', s.strip()))
                    self.timing['waves_build'] = out['total_s']
                    waves, why = self.read_waves(rawmean, ref_cache, ref)
                    self.waves = waves
                except rawmean.CannotBuild as e:
                    logger.info('ConcatenateDays: the mean raw waveforms were not built: %s', e)
            self.timing['waves'] = time.perf_counter() - t
            if self.waves is None:
                logger.info('ConcatenateDays: the white trace is drawn over templates only.')
            else:
                logger.info('ConcatenateDays: mean raw waveforms of %d of %d clusters of set 1 ready (%.2f s).',
                            self.waves_count[0], self.waves_count[1], self.timing['waves'])
        except Exception:
            self.warn_once('reading the mean raw waveforms of set 1')

    def live_cache_at_start(self, live, path):
        """True when the file holds set 2 as it is in memory once this returns. The cache holds the waveform of
        every cluster on every channel (115 MB for 1,000 clusters on 384 channels), so it is written only when it
        differs from what is in memory: not at a start where every cluster came from it, and (save_live_cache) not
        at a save of phy where no cluster changed."""
        if live.cache_current:
            return True
        try:
            live.save_cache(path)
            return True
        except Exception:
            # set 2 is complete in memory, so the match goes on; the cache is written at phy's next save
            self.warn_once('saving the cache of set 2 at the start')
            return False

    def save_live_cache(self):
        """Write the cache of set 2, at phy's save, when a cluster changed since it was last written. The version
        is raised by every change of the clusters (build, sync), so an equal version means the file is current.
        phy's save, and an autosave, run on the GUI thread: a save that changed nothing writes nothing here."""
        if self.match is None:
            return
        if self._live_saved == self.version:
            return
        try:
            # the version is read before the write: it cannot change during it (one thread), but the order says
            # which state the file holds
            version = self.version
            self.match.live.save_cache(os.path.join(self.cm_dir, 'live_cache.npz'))
            self._live_saved = version
        except Exception:
            self.warn_once('saving the cache of set 2')

    # -- keeping in step with phy ----------------------------------------------

    def clustering(self):
        sup = getattr(self.controller, 'supervisor', None)
        return getattr(sup, 'clustering', None)

    def sync(self):
        """Add the cluster ids phy has and the match lacks; drop the ids phy no longer has."""
        cl = self.clustering()
        if cl is None or self.match is None:
            return 0.0
        t = time.perf_counter()
        cur = set(int(c) for c in cl.cluster_ids)
        known = set(int(c) for c in self.match.live.desc['ids'])
        added = sorted(cur - known)
        gone = sorted(known - cur)
        if not added and not gone:
            return 0.0
        spc = cl.spikes_per_cluster
        # phy already knows the spikes of each cluster: no scan of every spike
        if added:
            spike_ids = np.concatenate([np.asarray(spc[c], dtype=np.int64) for c in added])
        else:
            spike_ids = np.zeros(0, dtype=np.int64)
        self.match.update(added + gone, spike_clusters=cl.spike_clusters, spike_ids=spike_ids)
        # the scores of the new clusters are in: the rows of the fixed candidates are computed again when asked
        self.version += 1
        dt = time.perf_counter() - t
        self.timing.setdefault('sync', []).append((len(added), len(gone), dt))
        logger.debug('ConcatenateDays: %d clusters added, %d dropped in %.2f s.', len(added), len(gone), dt)
        return dt

    def row(self, cid):
        """Everything the columns show for one cluster of set 2 (Match.live_row), or None for an unknown id.
        Read it, never change it: the row is computed once and shared until the scores change."""
        cid = int(cid)
        if cid not in self.match._index:
            self.sync()
        if cid not in self.match._index:
            return None
        # only build() and sync() change the scores, and both raise version: a kept row is never out of date
        version, rows = self._rows
        if version != self.version:
            rows = {}
            self._rows = (self.version, rows)
        r = rows.get(cid)
        if r is None:
            r = self.match.live_row(cid)
            rows[cid] = r
        return r

    def on_descendants(self, up):
        """Remember old -> new ids so a link to a merged-away cluster can be shown on what it became."""
        pairs = [(int(old), int(new)) for old, new in (getattr(up, 'descendants', None) or [])]
        if pairs:
            # the clusters changed: which link shows on which cluster is computed again. A change of a label, of
            # the stars or of a comment comes through here too and changes none of it.
            self._link_rows = None
        # An id that exists again (an undo or a redo brought it back) has no descendants. Without this the edges
        # of an undone merge stay, and a later merge of the same cluster would lead to a cluster that never held
        # its spikes.
        for _, new in pairs:
            self.descendants.pop(new, None)
        for old, new in pairs:
            if old in self._seeded:
                # links.json said what this id had become at an earlier save, but this session saw the id itself
                # change: the id existed, so that record does not describe it
                self._seeded.discard(old)
                self.descendants.pop(old, None)
            self.descendants.setdefault(old, set()).add(new)

    # -- the candidate shown for a cluster ---------------------------------------

    def shown(self, lid):
        """The candidate of set 1 shown for a cluster of set 2: the white trace, the ConcatMatchView, the marked
        row of the CandidateView, and what Confirm link links. (its id or None, how it was chosen: 'picked' in
        the CandidateView, 'list' = the fixed candidate of the list, or 'best')."""
        lid = int(lid)
        if self.pick is not None and self.pick[0] == lid:
            return self.pick[1], 'picked'
        if self.walk is not None and self.walk_sel == lid:
            return self.walk, 'list'
        r = self.row(lid)
        return (None if r is None else r['best_ref_id']), 'best'

    def selection_changed(self, cluster_ids):
        """Another cluster became the first selected one: a pick and the hold of the list end with the cluster
        they were made for. They are keyed by that cluster, so a late event can never show them elsewhere."""
        first = int(cluster_ids[0]) if cluster_ids else None
        if self.pick is not None and self.pick[0] != first:
            self.pick = None
        # a selection the list asked for and phy has not shown yet is not ended by the event of the old one
        waiting = self.pending is not None and self.pending[0] == self.walk_sel
        if self.walk_sel is not None and self.walk_sel != first and not waiting:
            self.walk_sel = None

    def candidate_rows(self, lid):
        """The candidates listed for a cluster of set 2: its N_CANDIDATES best, then those that must stay in
        sight when they are not among them: the list's fixed candidate while the list holds this cluster, the
        fixed candidates linked to it, and the shown one. [] when the cluster is unknown."""
        lid = int(lid)
        if self.row(lid) is None:
            return []
        rows = self.match.candidates(lid, N_CANDIDATES)
        extra = []
        if self.walk is not None and self.walk_sel == lid:
            # it stays listed while another candidate is picked: he can cycle away from it and back before he
            # confirms
            extra.append(self.walk)
        extra.extend(rid for rid, _ in self.linked_to(lid))
        extra.append(self.shown(lid)[0])
        for rid in extra:
            if rid is not None and all(c['ref_id'] != int(rid) for c in rows):
                # with k = 0 candidates() gives this one row only (its score is None beyond reach)
                rows = rows + self.match.candidates(lid, 0, also=rid)
        return rows

    def link_of(self, rid):
        """(text, state) of the link of a cluster of set 1: ('431', 'linked'), ('431?', 'stale') when the linked
        cluster was merged or split away, ('no match', 'none') when recorded as absent from this set, else
        ('', '')."""
        rec = self.links.get(int(rid))
        if rec is None:
            return '', ''
        if rec['live_id'] is None:
            return 'no match', 'none'
        if self.link_status(rec) == 'found':
            return '%d' % rec['live_id'], 'linked'
        return '%d?' % rec['live_id'], 'stale'

    def candidate_table(self, cluster_ids):
        """What the CandidateView shows for a selection: (the line on top, rows of cell values, one state per row,
        the id of the marked row)."""
        if not cluster_ids:
            return 'no cluster selected', [], [], None
        lid = int(cluster_ids[0])
        if self.row(lid) is None:
            # an id phy no longer has (merged or split away, and nothing selected since)
            return 'no cluster selected', [], [], None
        cands = self.candidate_rows(lid)
        if not cands:
            return '%d: no candidate within reach' % lid, [], [], None
        rid, how = self.shown(lid)
        best = cands[:N_CANDIDATES]
        n_good = sum(1 for c in best if c['kind'] == 'good' and c['score'] is not None)
        text = 'match %d: ' % lid
        if n_good:
            text += '%d good among %d candidates: cycle through %d' % (n_good, len(best), len(best))
        else:
            text += '%d candidate%s, none good in set 1' % (len(best), '' if len(best) == 1 else 's')
        if how != 'best':
            text += ' | shown: cand %d (%s)' % (rid, how)
        rows = []
        states = []
        for c in cands:
            link, state = self.link_of(c['ref_id'])
            # one value per column of tables.CANDIDATE_COLUMNS
            rows.append([c['ref_id'], _sc100(c['score']), c['kind'], _plain_stars(c['stars']), link, c['nsp'],
                         '%.0f' % c['depth'], _f2(c['w']), _f2(c['p']), _f2(c['a']), c['comment'] or '',
                         self.note_of(c['ref_id'])])
            if state in ('linked', 'stale'):
                states.append(state)
            elif c['kind'] in ('good', 'noise'):
                states.append(c['kind'])
            else:
                states.append('plain')
        return text, rows, states, rid

    # -- columns ----------------------------------------------------------------

    def linked_candidate(self, cid):
        """The unit of set 1 that the columns of a cluster of set 2 describe in place of its best candidate: the
        unit linked to it (a confirmed link), else the unit linked last to the cluster it was cut or merged from
        (a link to confirm again). None when the cluster carries no link, or a link to an id set 1 no longer
        has: the columns then describe the best candidate. With several links on one cluster: a confirmed one
        before one to confirm again, then the link made last, and a link to an id set 1 no longer has is passed
        over. One dict of Match.candidates(), computed once per state of the scores, of the links and of the
        clusters."""
        cid = int(cid)
        key = (self.version, self._links_n)
        if self._link_rows is None or self._link_rows[0] != key:
            self._link_rows = (key, {})
        kept = self._link_rows[1]
        if cid in kept:
            return kept[cid]
        out = None
        on = self.linked_to(cid)
        if on and self.row(cid) is not None:
            # "Made last": a link made in this session is later than every record read at the start, whatever the
            # clock says; the records read at the start are ordered by their time (whole seconds), then their id.
            latest_first = sorted(on, reverse=True, key=lambda p: (
                p[1], self._link_seq.get(p[0], 0), str(self.links[p[0]].get('time', '')), p[0]))
            for rid, _ in latest_first:
                # with k = 0 candidates() gives this one row only (its score is None beyond reach), and no row
                # for an id set 1 no longer has
                cands = self.match.candidates(cid, 0, also=rid)
                if cands and cands[-1]['ref_id'] == int(rid):
                    out = cands[-1]
                    break
        kept[cid] = out
        return out

    def column(self, key, cid):
        if self.match is None:
            return ''
        try:
            if key == 'm_lnk':
                return self.link_marks(cid)[0]
            if key == LINK_STATE:
                return self.link_marks(cid)[1]
            r = self.row(cid)
            if r is None:
                return ''
            if key in ('m_id', 'm_sc', 'm_q', 'm_cls', 'm_comment'):
                # a linked cluster shows the unit it is linked to, not its best-scoring candidate (2026-12-09)
                c = self.linked_candidate(cid)
                if c is not None:
                    if key == 'm_id':
                        return int(c['ref_id'])
                    if key == 'm_sc':
                        return 0 if c['score'] is None else int(round(100 * c['score']))
                    if key == 'm_q':
                        return _plain_stars(c['stars'])
                    if key == 'm_cls':
                        return str(c['kind'])
                    return str(c['comment'] or '')
            if key == 'm_id':
                return '' if r['best_ref_id'] is None else int(r['best_ref_id'])
            if key == 'm_sc':
                return int(r['score_100'])
            if key == 'm_q':
                return _plain_stars(r['ref_stars'])
            if key == 'm_cls':
                return str(r['cls'])
            if key == 'm_g5':
                return int(r['n_good5'])
            if key == 'm_n':
                return int(r['n_share'])
            if key == 'm_comment':
                return str(r.get('ref_comment', '') or '')
        except Exception:
            self.warn_once('column ' + key)
        return ''

    def current_ids(self):
        """The cluster ids phy has now, as a set. Read it, never change it: it is shared between calls."""
        cl = self.clustering()
        if cl is None:
            return set(int(c) for c in self.match.live.desc['ids'])
        arr = cl.cluster_ids
        # phy makes a new array of ids at every clustering change, so the set is made once per change and not
        # once per row of the table
        if self._cur is None or self._cur[0] is not arr:
            self._cur = (arr, set(int(c) for c in arr))
        return self._cur[1]

    def reachable(self, cid, cur):
        """Current clusters that descend from a cluster id that no longer exists."""
        out = set()
        todo = [int(cid)]
        seen = set()
        while todo:
            c = todo.pop()
            if c in seen:
                continue
            seen.add(c)
            if c in cur:
                out.add(c)
                continue
            todo.extend(self.descendants.get(c, ()))
        return out

    def ref_known(self, rid):
        """Whether set 1 has this cluster id now."""
        arr = self.ref_ids
        if arr is None:
            return True
        if self._refset is None or self._refset[0] is not arr:
            self._refset = (arr, set(int(c) for c in arr))
        return int(rid) in self._refset[1]

    def changed_in_set1(self, rec):
        """True for a link whose unit of set 1 was changed after the link was made: merged with something else
        or split (the mark `again`, set by phy.am_match.rekey), or gone without a trace of what it became. Such a
        link is to confirm again, like a link whose cluster of set 2 was merged or split away."""
        return bool(rec.get('again')) or not self.ref_known(rec.get('ref_id', -1))

    def link_status(self, rec, cur=None):
        """'found', 'not found' or 'to re-confirm', computed from the current ids so an undo restores it."""
        if rec['live_id'] is None:
            return 'not found'
        if self.changed_in_set1(rec):
            return 'to re-confirm'
        cur = self.current_ids() if cur is None else cur
        return 'found' if int(rec['live_id']) in cur else 'to re-confirm'

    def linked_to(self, cid):
        """The fixed candidates whose link shows on this cluster of set 2, as (id in set 1, confirmed): confirmed
        is True for a link to this very cluster, False for a link to confirm again: to a cluster that was merged
        or split into this one, or to a unit of set 1 that was changed since (changed_in_set1)."""
        cid = int(cid)
        cur = self.current_ids()
        out = []
        for rid, rec in sorted(self.links.items()):
            if rec['live_id'] is None:
                continue
            lid = int(rec['live_id'])
            if lid == cid:
                out.append((rid, not self.changed_in_set1(rec)))
            elif lid not in cur and cid in self.reachable(lid, cur):
                out.append((rid, False))
            elif cid in (rec.get('also_live') or ()):
                # two units of set 1 with different matches were merged in set 1: both matches show the link
                out.append((rid, False))
        return out

    def link_marks(self, cid):
        """(the text of m_lnk, the state of the row) for a cluster of set 2: 'confirmed' when a fixed candidate is
        linked to it, 'again' when it only carries links to confirm again, else ''."""
        on = self.linked_to(cid)
        text = ' '.join(('%d' % rid) if ok else ('%d?' % rid) for rid, ok in on)
        if any(ok for _, ok in on):
            return text, 'confirmed'
        return text, ('again' if on else '')

    def link_text(self, cid):
        return self.link_marks(cid)[0]

    # -- links file --------------------------------------------------------------

    def links_path(self):
        return os.path.join(self.cm_dir, 'links.json')

    def load_links(self):
        """Records of the current set 1 into self.links; those of other sets 1 are kept aside."""
        self.links = {}
        self.other_links = []
        self.links_set_aside = None
        self._links_n += 1
        p = self.links_path()
        if not os.path.exists(p):
            return
        try:
            with open(p) as f:
                d = json.load(f)
            recs = list(d.get('links', []))
        except Exception:
            # A links.json that cannot be read (zeros after a stop of the PC, a file cut short, an edit by hand).
            # It is set aside under another name, never deleted and never written over, and this session starts
            # without links: the columns, the tables and the white trace do not depend on it. When it cannot even
            # be renamed, the error goes up and the plugin stays off, so that the file is surely left as it is.
            self.links_set_aside = _set_aside(p, 'links_unreadable')
            logger.warning('ConcatenateDays: links.json could not be read and was set aside as %s; this session '
                           'starts without links:\n%s', self.links_set_aside, traceback.format_exc())
            return
        for rec in recs:
            try:
                # older files carry only the full path; the key is derived from it
                key = rec.get('ref_key') or ref_key(rec.get('reference') or d.get('reference') or '')
                rid = int(rec['ref_id'])
            except Exception:
                # a record this code cannot read (an edit by hand): not used, and written back as it is
                self.other_links.append(rec)
                continue
            if key == self.ref_key:
                self.links[rid] = rec
            else:
                self.other_links.append(rec)
        # What a linked cluster had become when phy last saved its clustering (see note_saved): the map of this
        # session starts from it, so a link to confirm again still shows on these clusters after a restart.
        for rec in self.links.values():
            became = rec.get('became')
            if rec.get('live_id') is None or not became:
                continue
            old = int(rec['live_id'])
            if old not in self.descendants:
                self.descendants[old] = set(int(c) for c in became)
                self._seeded.add(old)

    def save_links(self):
        cur = self.current_ids()
        recs = []
        for rid in sorted(self.links):
            rec = dict(self.links[rid])
            rec['ref_key'] = self.ref_key
            # written for whoever reads the file; recomputed from the ids, never trusted on reload
            rec['status_when_saved'] = self.link_status(rec, cur)
            recs.append(rec)
        _atomic_json(self.links_path(), dict(reference=self.ref_folder, links=recs + list(self.other_links)))

    def write_links(self):
        """save_links() that never stops an action. A link that could not be written (Windows refuses the
        replace while another program has links.json open; a full disk) stays in memory and is drawn; every
        status line says so until a later write succeeds, and that write holds all links of memory."""
        try:
            self.save_links()
            self.links_unsaved = False
        except Exception:
            self.links_unsaved = True
            # once per failed key press, not once per session: he must see that it keeps failing
            logger.warning('ConcatenateDays: links.json could not be written; the links are in memory only:\n%s',
                           traceback.format_exc())

    def unsaved_note(self):
        """The end of a status line while the links are in memory only."""
        return ' | NOT SAVED: links.json could not be written (see the log)' if self.links_unsaved else ''

    def note_saved(self):
        """phy saved its clustering. For each link to a cluster that no longer exists, write what that cluster
        became: the ids on disk are now the current ones, and phy forgets merges and splits at a restart. The
        file is written only when one of these records changed."""
        cur = self.current_ids()
        changed = False
        for rec in self.links.values():
            lid = rec.get('live_id')
            became = []
            if lid is not None and int(lid) not in cur:
                became = sorted(self.reachable(lid, cur))
            if became != list(rec.get('became') or []):
                changed = True
                if became:
                    rec['became'] = became
                else:
                    rec.pop('became', None)
        if changed or self.links_unsaved:
            self.write_links()

    def pair_terms(self, rid, lid):
        m = self.match
        i = int(np.searchsorted(self.ref_ids, rid))
        k = m._index.get(int(lid))
        if k is None or i >= len(self.ref_ids) or self.ref_ids[i] != rid:
            return dict(score=None, w=None, p=None, a=None)
        f = lambda x: float(x) if np.isfinite(x) else None  # noqa: E731 (JSON has no inf / nan)
        return dict(score=f(m.S[i, k]), w=f(m.W[i, k]), p=f(m.P[i, k]), a=f(m.A[i, k]))

    def record(self, rid, lid, decision):
        """Write the decision on a fixed candidate: 'found' with its match, or 'not_found' (lid None). The words
        of the file are the older ones, so that links written before stay readable. Returns the clusters of set 2
        whose columns may show something else now: [] unless this decision replaces the one that had taken the
        unit out of the pools at the start (its old pair is then back in them, like after a removed link)."""
        rec = dict(reference=self.ref_folder, ref_key=self.ref_key, ref_id=int(rid),
                   live_id=None if lid is None else int(lid), decision=decision,
                   time=time.strftime('%Y-%m-%d %H:%M:%S'))
        if lid is not None:
            rec.update(self.pair_terms(int(rid), int(lid)))
        else:
            rec.update(score=None, w=None, p=None, a=None)
        self.links[int(rid)] = rec
        self._links_n += 1
        self._link_seq[int(rid)] = self._links_n
        self.write_links()
        back = []
        if self.match is not None:
            same = (int(rid), int(lid)) in self.match.pairs if lid is not None else int(rid) in self.match.absent
            if not same:
                back = self.match.pool_back(rid)
                if back:
                    self.version += 1
        return back

    def forget(self, rid):
        """Delete the record of a fixed candidate. Returns the clusters of set 2 whose columns may show
        something else now: [] unless the pair had left the pools at the start (see pairs_at_start)."""
        rid = int(rid)
        if rid == self.walk and self.match is not None and self.match.ref.kind(rid) != 'good':
            ids = [r['ref_id'] for r in self.fixed_rows()]
            if rid in ids:
                # A unit that is not good is listed only while it is linked: its row leaves now. Its place is
                # kept as the unit that follows it (a row number alone goes wrong when another such row joins
                # or leaves before the next step), and as its row number for when that unit has left too.
                i = ids.index(rid)
                self._walk_gap = (rid, i, ids[i + 1] if i + 1 < len(ids) else None)
        del self.links[rid]
        self._links_n += 1
        self.write_links()
        back = []
        if self.match is not None:
            # a pair that was out of the pools since the start is in them again at once
            back = self.match.pool_back(rid)
            if back:
                # the scores changed: the rows kept for the columns and for the list are computed again
                self.version += 1
        return back

    # -- match comments: notes written from set 2 on units of set 1 -------------------------------------------

    def notes_path(self):
        return os.path.join(self.cm_dir, NOTES_FILE)

    def ref_notes_path(self):
        """The one file the plugin adds to the folder of set 1. phy shows it there as the column
        match_comment; no file that set 1 already has is changed."""
        from phy.am_match import loading as ld
        return os.path.join(self.ref_folder, ld.MATCH_COMMENT_FILE)

    def delimiter(self):
        if self._delimiter is None:
            self._delimiter = comment_delimiter()
        return self._delimiter

    def load_notes(self):
        """The notes of this set 2 for the current set 1 (the file in concat_match/), and what the file of set 1
        holds (notes written from another set, or in phy on set 1 itself)."""
        from phy.am_match import loading as ld
        self.notes = {}
        self.notes_ref = {}
        self.other_notes = []
        self.notes_ref_ok = True
        self.notes_ref_known = False
        self.notes_blocked = False
        p = self.notes_path()
        self.notes_seen = {}
        self.other_seen = {}
        seen_changed = False
        # False for a file written before 2026-12-11, when this set 2 kept every note it had written (see below)
        only_waiting = True
        if os.path.exists(p):
            try:
                with open(p) as f:
                    d = json.load(f)
                recs = list(d.get('comments', []))
                only_waiting = int(d.get('format', 1)) >= NOTES_FORMAT
                try:
                    seen = dict(d.get('in_set1') or {})
                    self.other_seen = dict((k, v) for k, v in seen.items() if k != self.ref_key)
                    self.notes_seen = dict((int(r), str(t)) for r, t in dict(seen.get(self.ref_key) or {}).items()
                                           if str(t))
                except Exception:
                    # only a copy of what the file of set 1 held: without it the notes that wait are still read
                    self.notes_seen = {}
            except Exception:
                recs = []
                why = traceback.format_exc()
                try:
                    # as for links.json: set aside, never deleted, and this session starts without these notes
                    aside = _set_aside(p, 'match_comments_unreadable')
                    logger.warning('ConcatenateDays: %s could not be read and was set aside as %s:\n%s',
                                   NOTES_FILE, aside, why)
                except Exception:
                    # It cannot even be renamed (another program holds it). It is then not written in this
                    # session, so that it is surely left as it is: the notes stay in memory and go into the file
                    # of set 1 at phy's save.
                    self.notes_blocked = True
                    logger.warning('ConcatenateDays: %s could not be read and could not be set aside: it is left '
                                   'as it is and is not written in this session:\n%s', NOTES_FILE, why)
            for rec in recs:
                try:
                    key = rec['ref_key']
                    rid = int(rec['ref_id'])
                    text = str(rec.get('comment') or '').strip()
                except Exception:
                    # a record this code cannot read (an edit by hand): not used, and written back as it is
                    self.other_notes.append(rec)
                    continue
                if key == self.ref_key:
                    self.notes[rid] = text
                else:
                    self.other_notes.append(rec)
        if not os.path.isdir(self.ref_folder):
            # set 1 is away (the drive is unplugged): its notes are shown as they were last seen
            self.notes_ref = dict(self.notes_seen)
        else:
            try:
                self.notes_ref = read_ref_notes(self.ref_notes_path())
                self.notes_ref_known = True
            except Exception:
                # a file this code cannot read is never written over: the notes then stay in set 2, and the notes
                # of set 1 are shown as they were last seen
                self.notes_ref_ok = False
                self.notes_ref = dict(self.notes_seen)
                self.warn_once('reading %s of set 1 (it is left as it is; the notes stay in set 2)' %
                               ld.MATCH_COMMENT_FILE)
            if self.notes_ref_known:
                # The file of set 1 is the one place of a note: there it follows set 1 through its merges and
                # splits (it is a label of phy), and it can be changed in phy on set 1. This set 2 keeps only what
                # has not reached that file yet. A record that says what the file says has arrived (a note
                # cleared here that the file no longer holds too) and is dropped.
                lost = _holds_nothing(self.ref_notes_path())
                if lost and self.notes_seen:
                    # The file is gone or holds only zeros (a stop of the PC while phy on set 1 was saving): the
                    # notes last seen in it wait again, and are written back at the next save or close.
                    for rid, text in self.notes_seen.items():
                        self.notes.setdefault(rid, text)
                    logger.warning('ConcatenateDays: %s of set 1 is missing or empty; the %d note(s) last seen in '
                                   'it are written back at the next save or close.', ld.MATCH_COMMENT_FILE,
                                   len(self.notes_seen))
                elif self.notes_seen != self.notes_ref:
                    self.notes_seen = dict(self.notes_ref)
                    seen_changed = True
                arrived = [r for r, text in self.notes.items() if text == str(self.notes_ref.get(r, '') or '')]
                if not only_waiting and not lost:
                    # Once, for a file of before 2026-12-11: its records are all the notes this set 2 ever wrote.
                    # One that differs from the file of set 1 still waits when that file is the older one; when
                    # the file of set 1 was written later, the note was changed there since, and set 1 wins.
                    try:
                        ref_later = os.path.getmtime(self.ref_notes_path()) > os.path.getmtime(p)
                    except OSError:
                        ref_later = False
                    if ref_later:
                        # a note the file cannot take (its characters) never arrived: it goes on waiting
                        replaced = [r for r in self.notes if r not in arrived and _fits_file(self.notes[r])]
                        for rid in replaced:
                            logger.info('ConcatenateDays: the match comment of cand %d was changed in set 1 since '
                                        '("%s" here, "%s" there): the one of set 1 is kept.', rid, self.notes[rid],
                                        self.notes_ref.get(rid, ''))
                        arrived = arrived + replaced
                for rid in arrived:
                    del self.notes[rid]
                if (arrived or seen_changed or (not only_waiting and os.path.exists(p))) and not self.notes_blocked:
                    self.write_notes()

    def note_of(self, rid):
        """The note shown for a unit of set 1: the one written in this set 2, else what the file of set 1 holds."""
        rid = int(rid)
        if rid in self.notes:
            return self.notes[rid]
        return str(self.notes_ref.get(rid, '') or '')

    def write_notes(self):
        """Write the notes file of set 2, forced to the disk like links.json: a note is made by hand. A write
        that fails keeps the notes in memory; it is tried again at the next note and at phy's save."""
        if self.notes_blocked:
            # the file of this start could neither be read nor set aside: it is left as it is (see load_notes)
            self.notes_unsaved = True
            return
        recs = [dict(reference=self.ref_folder, ref_key=self.ref_key, ref_id=rid, comment=self.notes[rid])
                for rid in sorted(self.notes)]
        seen = dict(self.other_seen)
        if self.notes_seen:
            seen[self.ref_key] = dict((str(rid), self.notes_seen[rid]) for rid in sorted(self.notes_seen))
        try:
            _atomic_json(self.notes_path(), dict(reference=self.ref_folder, format=NOTES_FORMAT,
                                                 comments=recs + list(self.other_notes), in_set1=seen))
            self.notes_unsaved = False
        except Exception:
            self.notes_unsaved = True
            logger.warning('ConcatenateDays: %s could not be written; the match comments are in memory only:\n%s',
                           NOTES_FILE, traceback.format_exc())

    def set_note(self, rid, text):
        """Keep the note of a unit of set 1 ('' clears it) and write the file of set 2. The file of set 1 is
        written at phy's save (notes_to_ref), like a comment of phy."""
        rid = int(rid)
        text = str(text or '')
        if text or self.notes_ref.get(rid) or not self.notes_ref_known:
            # An empty text stays as a record while the file of set 1 still holds the old note, and while what
            # that file holds is not known (the drive of set 1 is unplugged, or the file cannot be read): the
            # clear must still reach it.
            self.notes[rid] = text
        else:
            self.notes.pop(rid, None)
        self.write_notes()

    def notes_pending(self):
        """Ids of set 1 whose note in this set 2 is not known to be in the file of set 1: it differs from what
        that file held when it was last read, or it was cleared here while what the file holds is not known."""
        return sorted(rid for rid, text in self.notes.items()
                      if text != str(self.notes_ref.get(rid, '') or '') or (not text and not self.notes_ref_known))

    def note_wait_text(self):
        """The end of a status line for a note that is not in the file of set 1 yet."""
        if not os.path.isdir(self.ref_folder):
            return ' | waits in set 2: the folder of set 1 is not reachable'
        if not self.notes_ref_ok:
            return ' | waits in set 2: the file of set 1 cannot be read (see the log)'
        return ' | goes into set 1 at the next save'

    def notes_to_ref(self):
        """At phy's save and when phy closes: bring the file of set 1 (cluster_match_comment.tsv) in line with
        the notes of this set 2. Returns a word for the log: 'nothing' (no note waits), 'written', 'same' (the
        file already held them), 'unreachable', 'unreadable', 'failed' (the write), or 'held' (nothing to write
        but a note that the file cannot take).

        The file is read again first, so that a note written there since the start (from another set, or in phy
        on set 1) is kept: only the units noted in this set 2 are changed. It is written next to its place, then
        moved, and only when its content changes. No other file of set 1 is touched."""
        from phy.am_match import loading as ld
        if self.notes_unsaved:
            self.write_notes()
        if not self.notes_pending():
            return 'nothing'
        if not os.path.isdir(self.ref_folder):
            return 'unreachable'
        path = self.ref_notes_path()
        try:
            on_disk = read_ref_notes(path)
        except Exception:
            # tried again at the next save: the file may be whole again by then
            self.notes_ref_ok = False
            self.warn_once('reading %s of set 1 again (it is left as it is)' % ld.MATCH_COMMENT_FILE)
            return 'unreadable'
        self.notes_ref_ok = True
        self.notes_ref_known = True
        # "known" means that notes_ref is what the file held at this read, also when the write below fails
        self.notes_ref = dict(on_disk)
        merged = dict(on_disk)
        held_back = []
        for rid, text in self.notes.items():
            if text and not _fits_file(text):
                # it stays in set 2 and does not hold the other notes back
                held_back.append(rid)
            elif text:
                merged[rid] = text
            else:
                merged.pop(rid, None)
        if held_back and 'match comment characters' not in self._warned:
            self._warned.add('match comment characters')
            logger.warning('ConcatenateDays: the match comment of cand %s holds a character that the files of phy '
                           'cannot take on this PC; it stays in set 2 (%s). Write it again without that '
                           'character.', ', '.join('%d' % r for r in sorted(held_back)), NOTES_FILE)
        wrote = merged != on_disk
        if wrote:
            try:
                write_ref_notes(path, merged)
            except Exception:
                self.warn_once('writing %s into set 1 (the notes stay in set 2)' % ld.MATCH_COMMENT_FILE)
                return 'failed'
        self.notes_ref = merged
        # What the file of set 1 now holds has arrived (a cleared note has left it): its record here is no longer
        # needed, and from now on the note is the one of set 1, where it can be changed and follows merges and
        # splits. Only a note the file cannot take stays.
        done = [rid for rid in self.notes if rid not in held_back]
        for rid in done:
            del self.notes[rid]
        seen_changed = self.notes_seen != merged
        self.notes_seen = dict(merged)
        if done or seen_changed:
            self.write_notes()
        if wrote:
            return 'written'
        return 'held' if held_back else 'same'

    def links_to_ref(self):
        """At phy's save and when phy closes: write into the folder of set 1 which of its units have a confirmed
        link in this set 2 (match_links.json; phy on set 1 then draws them in blue, see _blue_rows_only).
        Returns 'written', 'same', 'unreachable', 'unreadable' or 'failed'. The file holds one entry per set 2:
        only the entry of this set 2 changes, and the file is written only when that entry changed. It is not a
        cluster_*.tsv, so phy does not read it as a label and the cache of set 1 does not go out of date by it."""
        if not os.path.isdir(self.ref_folder):
            return 'unreachable'
        path = os.path.join(self.ref_folder, MATCH_LINK_FILE)
        mine = {}
        for rid, rec in sorted(self.links.items()):
            if self.link_status(rec) == 'found':
                mine[str(rid)] = int(rec['live_id'])
        key = ref_key(str(self.controller.dir_path))
        sets = {}
        if os.path.exists(path):
            with open(path, 'rb') as f:
                blank = not f.read().strip(b'\x00 \t\r\n')
            if not blank:
                try:
                    with open(path) as f:
                        sets = dict(json.load(f).get('sets') or {})
                except Exception:
                    # as for the notes: a file this code cannot read is never written over
                    self.warn_once('reading %s of set 1 (it is left as it is)' % MATCH_LINK_FILE)
                    return 'unreadable'
        old = sets.get(key)
        if (old is None and not mine) or (old is not None and old.get('links') == mine):
            return 'same'
        sets[key] = dict(folder=str(self.controller.dir_path), time=time.strftime('%Y-%m-%d %H:%M:%S'), links=mine)
        try:
            _atomic_json(path, dict(sets=sets))
        except Exception:
            try:
                # the half-written copy this call made, never a file of set 1
                if os.path.exists(path + '.tmp'):
                    os.remove(path + '.tmp')
            except Exception:
                pass
            self.warn_once('writing %s into set 1' % MATCH_LINK_FILE)
            return 'failed'
        return 'written'

    def set_option(self, key, value):
        """Keep one setting in concat_match/reference.json; the other keys of the file stay. True when written."""
        path = os.path.join(self.cm_dir, 'reference.json')
        try:
            with open(path) as f:
                cfg = json.load(f)
            cfg[key] = value
            # forced to the disk like links.json: without this file the plugin is off at the next start
            _atomic_json(path, cfg)
            return True
        except Exception:
            logger.warning('ConcatenateDays: reference.json could not be written:\n%s', traceback.format_exc())
            return False

    # -- the list of fixed candidates ------------------------------------------------

    def fixed_rows(self):
        """The fixed candidates (the good units of set 1) in the configured order, each with its five best matches
        in set 2, and with them the units of set 1 that are not good and were linked by hand (link_any).
        Computed again only when the scores changed, or when such a unit was linked or unlinked."""
        extra = tuple(sorted(rid for rid, rec in self.links.items()
                             if rec.get('live_id') is not None and self.match.ref.kind(rid) != 'good'))
        key = (self.version, self.order, extra)
        if self._fixed is not None and self._fixed[0] == key:
            return self._fixed[1]
        rows = self.match.ref_rows(also=extra)
        if self.order == 'stars':
            rows.sort(key=lambda r: (-(_plain_stars(r['stars']) or 0) if isinstance(_plain_stars(r['stars']), int)
                                     else 0, r['depth']))
        else:
            rows.sort(key=lambda r: r['depth'])
        self._fixed = (key, rows)
        return rows

    def fixed_table(self):
        """What the CandidateListView shows: (the line on top, rows of cell values, one state per row, the id of
        the fixed candidate the list is on)."""
        rows = []
        states = []
        n = dict(linked=0, stale=0, none=0)
        n_fixed = 0
        n_other = 0
        n_other_stale = 0
        for r in self.fixed_rows():
            link, state = self.link_of(r['ref_id'])
            fixed = r['kind'] == 'good'
            if fixed:
                n_fixed += 1
                if state:
                    n[state] += 1
            else:
                # a unit of set 1 that is not good and was linked by hand: listed, not counted as fixed
                n_other += 1
                if state == 'stale':
                    n_other_stale += 1
            best = r['candidates'][0] if r['candidates'] else None
            # one value per column of tables.LIST_COLUMNS: id, kind, q, link, best, sc, n, depth, n_spikes,
            # comment, match_comment. kind is empty for a good unit: only the others need the word.
            rows.append([r['ref_id'], '' if fixed else r['kind'], _plain_stars(r['stars']), link,
                         '' if best is None else best[0], '' if best is None else _sc100(best[1]),
                         r['n_above'], '%.0f' % r['depth'], r['nsp'], r['comment'] or '',
                         self.note_of(r['ref_id'])])
            # a fixed candidate recorded as absent from this set is done too: grey
            states.append({'linked': 'linked', 'stale': 'stale', 'none': 'noise'}.get(
                state, 'good' if fixed else 'plain'))
        left = n_fixed - n['linked'] - n['stale'] - n['none']
        text = '%d fixed candidates: %d confirmed, %d left' % (n_fixed, n['linked'], left)
        if n['stale']:
            text += ', %d to confirm again' % n['stale']
        if n['none']:
            text += ', %d no match' % n['none']
        if n_other:
            text += ' | %d linked that %s not good in set 1' % (n_other, 'is' if n_other == 1 else 'are')
            if n_other_stale:
                text += ' (%d to confirm again)' % n_other_stale
        if self.links_set_aside:
            # said on the list for the whole session: zero confirmed links must not look like a fresh start
            text += ' | links.json was unreadable: set aside as %s' % self.links_set_aside
        return text, rows, states, self.walk

    def status_line(self, r):
        cands = ', '.join('%d %.2f' % (c, s) for c, s in r['candidates'][:2])
        link = self.link_of(r['ref_id'])[0]
        if link.endswith('?'):
            link = link[:-1] + ' (to confirm again)'
        return 'cand %d (%s, %.0f um): matches %s | link: %s' % (
            r['ref_id'], _stars_words(r['stars']), r['depth'], cands or 'none', link or 'none')

    def step(self, direction):
        rows = self.fixed_rows()
        if not rows:
            return None, 'no fixed candidates: no unit of set 1 is labelled good'
        ids = [r['ref_id'] for r in rows]
        gap = self._walk_gap
        self._walk_gap = None
        if self.walk is not None and self.walk not in ids and gap is not None and gap[0] == self.walk:
            # the unit the list was on has left it (not good, and its link was removed): go on from its place
            if len(gap) > 2 and gap[2] in ids:
                k = ids.index(gap[2])
            elif len(gap) > 2 and gap[2] is None:
                # it was the last row
                k = len(ids)
            else:
                k = gap[1]
            if direction < 0:
                k -= 1
            k = min(max(k, 0), len(ids) - 1)
        elif self.walk is None or self.walk not in ids:
            # start at the first fixed candidate without a decision
            undecided = [k for k, rid in enumerate(ids) if rid not in self.links]
            k = undecided[0] if undecided else 0
        else:
            k = ids.index(self.walk) + direction
            if k < 0 or k >= len(ids):
                return rows[ids.index(self.walk)], 'end of the list of fixed candidates'
        self.walk = ids[k]
        self.cand_k = 0
        return rows[k], None

    def fixed_row(self, rid):
        """The row of one fixed candidate, or None."""
        if rid is None:
            return None
        for r in self.fixed_rows():
            if r['ref_id'] == rid:
                return r
        return None

    def current_row(self):
        return self.fixed_row(self.walk)

    def info_line(self, cid):
        r = self.row(cid)
        if r is None:
            return ''
        if r['best_ref_id'] is None:
            return '%d: no candidate within reach (%s)' % (r['id'], r['cls'])
        second = r['top5'][1] if len(r['top5']) > 1 else None
        stars = _plain_stars(r['ref_stars'])
        txt = '%d -> cand %d  score %.2f (w %.2f, p %.2f, a %.2f)  %s  stars %s' % (
            r['id'], r['best_ref_id'], r['score'], r['w'], r['p'], r['a'], r['cls'], stars if stars != '' else '-')
        if second is not None:
            txt += '  | 2nd cand %d %.2f' % second
        if r['n_good5']:
            txt += '  | %d good among the %d candidates: cycle through %d' % (
                r['n_good5'], len(r['top5']), len(r['top5']))
        return txt


class ConcatenateDays(IPlugin):
    def _blue_rows_only(self, controller, folder):
        """phy has a set 1 open: a folder without concat_match/reference.json that holds match_links.json, the
        file the plugin writes from a set 2 at its save (links_to_ref). The units with a confirmed link are
        drawn in blue in the cluster view and the similarity view: they are matched, there is nothing to change
        on them. Colour only: the file is read once, no engine, no cache, no view, no action, no key. A unit
        that is merged or split here gets a new id and is no longer blue. In any other folder nothing is done."""
        path = os.path.join(folder, MATCH_LINK_FILE)
        # one look at the folder: without the file nothing is imported and nothing is connected (off means off)
        if not os.path.exists(path):
            return
        try:
            linked = read_linked_units(path)
            if not linked:
                return
            from phy.am_match import tables as cmt
        except Exception:
            logger.warning('ConcatenateDays: the confirmed links of this set could not be read; no row is drawn in '
                           'blue:\n%s', traceback.format_exc())
            return
        logger.info('ConcatenateDays: %d unit(s) of this set have a confirmed link in another set: drawn in blue.',
                    len(linked))
        controller.cluster_metrics[LINK_STATE] = lambda cid: 'confirmed' if int(cid) in linked else ''

        @connect
        def on_pre_build(view):
            try:
                _state_as_row_attribute(view, cmt)
            except Exception:
                logger.debug('ConcatenateDays: the colour of linked rows could not be prepared.')

        @connect
        def on_controller_ready(sender):
            if sender is not controller:
                return
            try:
                # a value of each row, never a column (as with a set 2 open)
                if LINK_STATE in controller.supervisor.columns:
                    controller.supervisor.columns.remove(LINK_STATE)
            except Exception:
                logger.debug('ConcatenateDays: the link state could not be taken out of the columns.')

    def attach_to_controller(self, controller):
        try:
            folder = str(controller.dir_path)
            cm_dir = os.path.join(folder, 'concat_match')
            ref_json = os.path.join(cm_dir, 'reference.json')
            # without the switch file the plugin must leave no trace at all ...
            if not os.path.exists(ref_json):
                # ... except in a set 1 that a set 2 has confirmed links to: its linked units are drawn in blue
                self._blue_rows_only(controller, folder)
                return
            with open(ref_json) as f:
                cfg = json.load(f)
            m = _Matcher(controller, cm_dir, cfg['reference'], cfg.get('order', 'depth'),
                         cfg.get('auto_waves', True), cfg.get('link_any', False))
        except Exception:
            logger.warning('ConcatenateDays: could not read concat_match/reference.json:\n%s', traceback.format_exc())
            return
        self.matcher = m
        controller.concatenate_days = m
        try:
            m.build()
        except Exception:
            m.match = None
            m.warn_once('building the match (the columns stay empty)')
        try:
            waiting = m.notes_pending() if m.match is not None else []
            if waiting and m.notes_ref_known:
                logger.info('ConcatenateDays: the match comments of %d unit(s) of set 1 are not in the file of set '
                            '1 yet: they are written there at phy\'s next save, or when phy closes.', len(waiting))
            elif waiting:
                logger.info('ConcatenateDays: the match comments of %d unit(s) of set 1 could not be compared '
                            'with the file of set 1 (its folder is not reachable, or the file cannot be read): '
                            'they are sent at a save or a close that reaches it.', len(waiting))
        except Exception:
            m.warn_once('counting the match comments that wait')

        # metrics are read when the supervisor is built, which comes after the plugins are attached
        for key in COLUMNS + (LINK_STATE,):
            controller.cluster_metrics[key] = (lambda cid, key=key: m.column(key, cid))

        state = {'gui': None, 'timer': None}
        # the candidate trace in the waveform view: on by default, switched by an action
        partner = {'on': True, 'views': []}
        # the views of this plugin that are open: the two tables and the ConcatMatchView
        tabs = {'CandidateView': [], 'CandidateListView': [], 'ConcatMatchView': []}

        def raw_filter(arr):
            """phy's current raw data filter along the samples of (n, n_samples, n_channels): the stored mean of
            set 1 gets the filter phy applies to the raw spikes of set 2."""
            return controller.raw_data_filter.apply(arr, axis=1)

        partner['filter'] = raw_filter

        def status(text):
            gui = state['gui']
            logger.info('ConcatenateDays: %s', text)
            if gui is not None:
                gui.status_message = text

        # -- the tables and the panel ----------------------------------------------------------------------

        def open_views(key):
            return [v for v in tabs[key] if not getattr(v, '_closed', False)]

        def fill_candidates(cluster_ids=None):
            """The CandidateView for the selection (None: what phy has selected now)."""
            views = open_views('CandidateView')
            if not views or m.match is None:
                return
            try:
                if cluster_ids is None:
                    cluster_ids = list(controller.supervisor.selected or [])
                data = m.candidate_table(cluster_ids)
                for v in views:
                    v.fill(*data)
            except Exception:
                m.warn_once('filling the CandidateView')

        def fill_fixed():
            """The CandidateListView: the fixed candidates and how many are left."""
            views = open_views('CandidateListView')
            if not views or m.match is None:
                return
            try:
                data = m.fixed_table()
                for v in views:
                    v.fill(*data)
            except Exception:
                m.warn_once('filling the CandidateListView')

        def fill_tables():
            fill_fixed()
            fill_candidates()

        def fill_tables_soon():
            """Fill the two tables once phy is done with the change: several changes in a row cost one fill."""
            timer = state['timer']
            if timer is None:
                fill_tables()
            else:
                timer.start(TABLE_DELAY_MS)

        def plot_waveform_views(views=None, tries=0):
            """Draw the white trace again in the waveform views, on the GUI thread. A view that phy's worker thread
            is drawing right now (its lock is set) is left alone and drawn a moment later: two threads never fill
            the same view."""
            busy = []
            for v in list(partner['views'] if views is None else views):
                try:
                    if not v.cluster_ids or getattr(v, '_closed', False):
                        continue
                    if getattr(v, '_lock', None):
                        busy.append(v)
                        continue
                    v.plot()
                except Exception:
                    m.warn_once('redrawing the waveform view')
            if busy and tries < REDRAW_TRIES:
                try:
                    from PyQt5.QtCore import QTimer
                    # only the views that were busy are tried again; they draw the candidate shown by then
                    QTimer.singleShot(REDRAW_RETRY_MS, lambda: plot_waveform_views(busy, tries + 1))
                except Exception:
                    m.warn_once('redrawing the waveform view later')

        def redraw_shown():
            """The shown candidate changed and the selection did not: draw the white trace, the panel and the
            CandidateView again. A new selection draws them by itself."""
            plot_waveform_views()
            for v in open_views('ConcatMatchView'):
                try:
                    if v.cluster_ids:
                        v.redraw()
                except Exception:
                    m.warn_once('redrawing the ConcatMatchView')
            fill_candidates()

        def select(cid):
            # supervisor.select is asynchronous: until phy confirms it, the selected cluster is the old one
            m.pending = (int(cid), time.time())
            controller.supervisor.select([int(cid)])

        def selection_pending():
            if m.pending is None:
                return False
            if time.time() - m.pending[1] > PENDING_TIMEOUT_S:
                # phy never confirmed (for instance the cluster was filtered out of the table): do not block
                m.pending = None
                return False
            return True

        def selected():
            return [int(c) for c in (controller.supervisor.selected or [])]

        def go_to(cid):
            """Show a cluster of set 2 for the fixed candidate of the list: select it, or only draw again when it
            is the selected cluster already (phy sends no new selection then)."""
            changed = m.pick is not None or m.walk_sel is not None
            m.pick = None
            m.walk_sel = None if cid is None else int(cid)
            if cid is None:
                # a fixed candidate without any match within reach: the selected cluster stays, with its own
                # best candidate
                if changed:
                    redraw_shown()
                return
            if selected() == [int(cid)] and not selection_pending():
                redraw_shown()
            else:
                select(cid)

        def show_walk(r, msg):
            """Go to a fixed candidate: its confirmed match when it has one, else what its linked cluster became
            (a link to confirm again), else its best match."""
            if r is None:
                status(msg or '')
                return
            rec = m.links.get(r['ref_id'])
            ids = [c for c, _ in r['candidates']]
            target = ids[0] if ids else None
            if rec is not None and rec['live_id'] is not None:
                if m.link_status(rec) == 'found':
                    target = int(rec['live_id'])
                else:
                    # the linked cluster was merged or split away: go to the best match among what it became
                    became = m.reachable(rec['live_id'], m.current_ids())
                    if became:
                        among = [c for c in ids if c in became]
                        target = among[0] if among else min(became)
            # Next match goes on from the match that is shown
            m.cand_k = ids.index(target) if target in ids else -1
            go_to(target)
            for v in open_views('CandidateListView'):
                v.set_current(m.walk)
            line = m.status_line(r)
            status(line if msg is None else line + '  [' + msg + ']')

        def refresh(ids):
            """Write the link, its state and the columns that follow the link (m_id, m_sc, m_q, m_cls,
            m_comment) again into the rows of these clusters, in both tables: a row only redraws by itself after
            a clustering change."""
            try:
                sup = controller.supervisor
                cur = m.current_ids()
                rows = []
                for c in sorted(set(int(c) for c in ids if c is not None)):
                    if c in cur:
                        text, link_state = m.link_marks(c)
                        row = {'id': c, 'm_lnk': text, LINK_STATE: link_state}
                        for key in ('m_id', 'm_sc', 'm_q', 'm_cls', 'm_comment', 'm_g5', 'm_n'):
                            row[key] = m.column(key, c)
                        rows.append(row)
                if rows:
                    # phy changes single values of a row the same way after a label change
                    sup.cluster_view.change(rows)
                    sup.similarity_view.change(rows)
            except Exception:
                m.warn_once('redrawing rows')

        def link_ids(rid):
            """The rows that show a link of this fixed candidate: its cluster and what that cluster became."""
            rec = m.links.get(rid)
            if rec is None or rec['live_id'] is None:
                return []
            lid = int(rec['live_id'])
            return [lid] + sorted(m.reachable(lid, m.current_ids())) + [int(c) for c in rec.get('also_live') or ()]

        def links_changed(ids):
            """After a link was written or removed: the rows of phy's tables, then the two tables."""
            refresh(ids)
            fill_tables()

        def set_pick(lid, rid):
            """Show another candidate for the selected cluster."""
            m.pick = (int(lid), int(rid))
            redraw_shown()
            cands = m.candidate_rows(lid)
            ids = [c['ref_id'] for c in cands]
            c = cands[ids.index(rid)] if rid in ids else None
            if c is None:
                status('match %d: cand %d shown' % (lid, rid))
                return
            link = m.link_of(rid)[0]
            status('match %d: cand %d shown (%d of %d)  %s, %s, score %s | link: %s' % (
                lid, rid, ids.index(rid) + 1, len(ids), c['kind'], _stars_words(c['stars']), _f2(c['score']),
                link or 'none'))

        def pick_from_view(rid):
            """A click on a row of the CandidateView."""
            if m.match is None:
                return
            sel = selected()
            if not sel or selection_pending():
                return
            set_pick(sel[0], rid)

        def walk_from_view(rid):
            """A click on a row of the CandidateListView."""
            if m.match is None:
                return
            r = m.fixed_row(rid)
            if r is None:
                return
            m.walk = int(rid)
            show_walk(r, None)

        # the views: listed in the menu View ("Add <name>"), restored at the next start if they were open (GUI
        # state view_count)
        cmv = None
        try:
            from phy.am_match import view as cmv
            view_cls = cmv.make_view_class()
            self.view_class = view_cls

            def create_concat_match_view():
                """The selected cluster against the shown candidate of set 1."""
                v = view_cls(matcher=m)
                tabs['ConcatMatchView'].append(v)
                return v

            controller.view_creator['ConcatMatchView'] = create_concat_match_view
        except Exception:
            cmv = None
            m.warn_once('registering the ConcatMatchView')

        cmt = None
        try:
            from phy.am_match import tables as cmt
            cand_cls, list_cls = cmt.make_table_classes()
            self.table_classes = (cand_cls, list_cls)

            def create_candidate_view():
                """The candidates of the selected cluster: the clusters of set 1 it could be."""
                v = cand_cls(matcher=m, on_pick=pick_from_view)
                tabs['CandidateView'].append(v)
                fill_candidates()
                return v

            def create_candidate_list_view():
                """The fixed candidates (the good units of set 1) and how many are left."""
                v = list_cls(matcher=m, on_pick=walk_from_view)
                tabs['CandidateListView'].append(v)
                fill_fixed()
                return v

            controller.view_creator['CandidateView'] = create_candidate_view
            controller.view_creator['CandidateListView'] = create_candidate_list_view
        except Exception:
            cmt = None
            m.warn_once('registering the CandidateView and the CandidateListView')

        @connect
        def on_pre_build(view):
            # A page of phy's cluster view or similarity view is about to be built. The state of the link leaves
            # the columns and becomes an attribute of each row, with the two rules that colour a linked row.
            # On any error phy's own lists stay as they are.
            try:
                if cmt is not None:
                    _state_as_row_attribute(view, cmt)
            except Exception:
                m.warn_once('preparing the colour of linked rows')

        @connect
        def on_close_view(view, gui):
            # a closed waveform view must not be kept: the list would hold it and its data for the whole session
            if view in partner['views']:
                partner['views'].remove(view)
            for key in tabs:
                if view in tabs[key]:
                    tabs[key].remove(view)
                    view._closed = True
                    if key in ('CandidateView', 'CandidateListView'):
                        # phy deletes the dock of its own views when they are closed. The two tables are plain
                        # widgets: without this their closed dock stays in the window, hidden, under the same
                        # name as the dock of the table that is opened next.
                        try:
                            dock = getattr(view, 'dock', None)
                            if dock is not None:
                                dock.view = None
                                dock.deleteLater()
                        except Exception:
                            m.warn_once('closing a table')

        @connect
        def on_controller_ready(sender):
            if sender is not controller:
                return
            sup = controller.supervisor
            try:
                # The state of the link is a value of each row and never a column: taken out of phy's list of
                # columns before phy builds its tables and its menu, it gets no entry in Select > Sort by and
                # cannot take the snippet :sml from m_lnk. (MEAColumns removes columns the same way.)
                if LINK_STATE in sup.columns:
                    sup.columns.remove(LINK_STATE)
            except Exception:
                m.warn_once('taking the link state out of the columns')

            @connect(sender=sup)
            def on_cluster(sender, up):
                try:
                    m.on_descendants(up)
                    m.sync()
                except Exception:
                    m.warn_once('update after a clustering change')
                # the best matches of the fixed candidates and the links to confirm again may have changed
                fill_tables_soon()

            @connect(sender=sup)
            def on_select(sender, cluster_ids, **kwargs):
                # phy confirmed the selection the plugin asked for: Confirm link may act on it now
                if m.pending is not None and cluster_ids and int(cluster_ids[0]) == m.pending[0]:
                    m.pending = None
                elif m.pending is not None and not cluster_ids:
                    # phy answered the request with an empty selection: the cluster has no row in the cluster
                    # view, which is what a filter does. Say so, and do not hold the keys back for it.
                    hidden = m.pending[0]
                    m.pending = None
                    if m.walk_sel == hidden:
                        m.walk_sel = None
                    status('match %d is not in the cluster view (hidden by a filter?): esc clears the filter, then '
                           'ask again' % hidden)
                if m.match is None:
                    return
                try:
                    m.selection_changed(cluster_ids)
                    fill_candidates(list(cluster_ids or []))
                    if m.show_info and cluster_ids:
                        status(m.info_line(cluster_ids[0]))
                except Exception:
                    m.warn_once('update after a selection')

            @connect(sender=sup)
            def on_save_clustering(sender, *args):
                m.save_live_cache()
                try:
                    # what the linked clusters became is written with phy's save: see note_saved
                    m.note_saved()
                except Exception:
                    m.warn_once('writing what the linked clusters became')
                # like a comment of phy, a match comment reaches its file (in set 1) at the save
                push_notes(True)
                push_links()

        def push_notes(refill):
            """Bring the file of set 1 in line with the match comments: at phy's save, and at the close (phy asks
            to save only for its own changes, so a note written after the last save would otherwise wait for a
            later session)."""
            try:
                pending = m.notes_pending()
                how = m.notes_to_ref()
                left = m.notes_pending()
                if how == 'written':
                    logger.info('ConcatenateDays: match comments of %d unit(s) of set 1 written to %s.',
                                len(pending) - len(left), m.ref_notes_path())
                elif how in NOTES_WAIT:
                    logger.info('ConcatenateDays: the match comments of %d unit(s) stay in set 2 (%s): %s.',
                                len(left), NOTES_FILE, NOTES_WAIT[how])
                if refill and how in ('written', 'same'):
                    # 'same': the file of set 1 was read for the first time in this session; the notes it holds
                    # from elsewhere are shown from now on
                    fill_tables_soon()
            except Exception:
                m.warn_once('writing the match comments into set 1')

        def push_links():
            """Tell set 1 which of its units have a confirmed link here: at phy's save and at the close, like
            the match comments. phy on set 1 draws them in blue."""
            try:
                if m.links_to_ref() == 'written':
                    logger.info('ConcatenateDays: the confirmed links are written into the folder of set 1 (%s).',
                                m.ref_folder)
            except Exception:
                m.warn_once('writing the confirmed links into set 1')

        def set_tick(name):
            """The tick of an action shows the setting, whatever was clicked or typed."""
            try:
                qaction = self.actions.get(name.replace('_', ' ').capitalize())
                want = bool(getattr(m, CHECKABLE[name]))
                if qaction is not None and qaction.isChecked() != want:
                    qaction.setChecked(want)
            except Exception:
                m.warn_once('setting the tick of ' + name)

        def guarded(name, fn):
            if name in CHECKABLE:
                # phy calls an action with a tick with the new state; a snippet gives nothing (which switches)
                # or a word (on / off)
                def wrapped(checked=None):
                    if m.match is None:
                        status('match not available (see the log)')
                        # Qt has moved the tick already: it goes back to what the setting is
                        set_tick(name)
                        return
                    try:
                        fn(checked)
                    except Exception:
                        m.warn_once(name)
            else:
                def wrapped():
                    if m.match is None:
                        status('match not available (see the log)')
                        return
                    try:
                        fn()
                    except Exception:
                        m.warn_once(name)
            wrapped.__name__ = name
            wrapped.__doc__ = fn.__doc__
            return wrapped

        def confirm_link():
            """Confirm link: the one selected cluster is the candidate shown in white (a good unit of set 1; any
            candidate while Link any candidate is ticked)."""
            if selection_pending():
                status('selection of %d not shown yet: nothing linked, press b again' % m.pending[0])
                return
            sel = selected()
            if len(sel) != 1:
                status('confirm link needs exactly one selected cluster (%d selected)' % len(sel))
                return
            lid = sel[0]
            rid = m.shown(lid)[0]
            if rid is None:
                status('%d: no candidate to link' % lid)
                return
            kind = m.match.ref.kind(rid)
            if kind != 'good' and not m.link_any:
                # only the good units of set 1 are fixed candidates, unless he allowed the others
                status('cand %d is %s in set 1, not a good unit: nothing linked (ctrl+shift+down shows the next '
                       'candidate; Concat > Link any candidate allows this link)' % (rid, kind))
                return
            was = m.links.get(rid)
            old = link_ids(rid)
            others = [r for r, ok in m.linked_to(lid) if ok and r != rid]
            back = m.record(rid, lid, 'found')
            links_changed(old + [lid] + back)
            txt = 'link confirmed: cand %d (set 1) = match %d (set 2)' % (rid, lid)
            if kind != 'good':
                txt += ' | cand %d is %s in set 1' % (rid, kind)
            if was is not None and was['live_id'] is None:
                txt += ' | before: no match in this set'
            elif was is not None and int(was['live_id']) != lid:
                txt += ' | before: match %d' % was['live_id']
            if others:
                txt += ' | match %d is also linked to cand %s' % (lid, ', '.join('%d' % r for r in others))
            status(txt + m.unsaved_note())

        def remove_link():
            """Remove the link of the selected cluster (or a record of the list's fixed candidate that has no
            cluster to select: "no match", or a link to a cluster that no longer exists)."""
            sel = selected()
            target = None
            walk_rec = m.links.get(m.walk) if m.walk is not None else None
            if len(sel) == 1 and not selection_pending():
                lid = sel[0]
                on = [r for r, _ in m.linked_to(lid)]
                rid, how = m.shown(lid)
                if rid in on:
                    target = rid
                elif how == 'list' and walk_rec is not None and walk_rec['live_id'] is None:
                    # The candidate shown in white is the list's and is recorded as "no match": that record goes,
                    # not the link this cluster carries to another fixed candidate.
                    target = m.walk
                elif len(on) == 1:
                    target = on[0]
                elif len(on) > 1:
                    status('match %d carries the links of cand %s: show one of them (ctrl+shift+down), then '
                           'shift+b' % (lid, ', '.join('%d' % r for r in on)))
                    return
            if target is None and walk_rec is not None:
                # A record without a cluster to select is removed from the list: "no match in this set", or a
                # link to a cluster that no longer exists and of which nothing is known to descend.
                lost = (walk_rec['live_id'] is not None and m.link_status(walk_rec) != 'found' and
                        not m.reachable(walk_rec['live_id'], m.current_ids()))
                if walk_rec['live_id'] is None or lost:
                    target = m.walk
            if target is None:
                status('no link to remove' + (' on %d' % sel[0] if len(sel) == 1 else ''))
                return
            rec = m.links[target]
            old = link_ids(target)
            back = m.forget(target)
            links_changed(old + back)
            if rec['live_id'] is None:
                status('removed: cand %d "no match in this set"' % target + m.unsaved_note())
            else:
                status('link removed: cand %d (set 1) - match %d (set 2)' % (target, rec['live_id']) +
                       m.unsaved_note())

        def step_candidate(direction):
            if selection_pending():
                status('selection of %d not shown yet: press again' % m.pending[0])
                return
            sel = selected()
            if not sel:
                status('no cluster selected')
                return
            lid = sel[0]
            ids = [c['ref_id'] for c in m.candidate_rows(lid)]
            if not ids:
                status('%d: no candidate within reach' % lid)
                return
            cur = m.shown(lid)[0]
            k = (ids.index(cur) + direction) % len(ids) if cur in ids else 0
            set_pick(lid, ids[k])

        def next_candidate():
            """Show the next candidate of the selected cluster: the white trace and the CandidateView move to it."""
            step_candidate(+1)

        def previous_candidate():
            """Show the previous candidate of the selected cluster."""
            step_candidate(-1)

        def next_fixed_candidate():
            """Go to the next fixed candidate and select its confirmed match, else its best match."""
            r, msg = m.step(+1)
            show_walk(r, msg)

        def previous_fixed_candidate():
            """Go to the previous fixed candidate and select its confirmed match, else its best match."""
            r, msg = m.step(-1)
            show_walk(r, msg)

        def next_match():
            """Select the next of the five best matches of the list's fixed candidate."""
            r = m.current_row()
            if r is None:
                status('no fixed candidate is active (next fixed candidate first, or click one in the '
                       'CandidateListView)')
                return
            if not r['candidates']:
                status('cand %d: no match within reach in this set' % r['ref_id'])
                return
            m.cand_k = (m.cand_k + 1) % len(r['candidates'])
            c, s = r['candidates'][m.cand_k]
            go_to(c)
            status(m.status_line(r) + '  [match %d of %d: %d %.2f]' % (
                m.cand_k + 1, len(r['candidates']), c, s))

        def no_match_in_this_set():
            """Record that the list's fixed candidate has no match in this set."""
            if m.walk is None:
                status('no fixed candidate is active (next fixed candidate first, or click one in the '
                       'CandidateListView)')
                return
            kind = m.match.ref.kind(m.walk)
            if kind != 'good':
                # a unit that is not good is in the list only because it is linked: "no match" is said of a
                # fixed candidate
                if m.walk in m.links:
                    status('cand %d is %s in set 1, not a fixed candidate: shift+b removes its link' % (
                        m.walk, kind))
                else:
                    status('cand %d is %s in set 1, not a fixed candidate: there is nothing to record' % (
                        m.walk, kind))
                return
            was = m.links.get(m.walk)
            old = link_ids(m.walk)
            back = m.record(m.walk, None, 'not_found')
            links_changed(old + back)
            txt = 'cand %d: no match in this set (recorded)' % m.walk
            if was is not None and was['live_id'] is not None:
                txt += ' | before: match %d' % was['live_id']
            status(txt + m.unsaved_note())

        def toggle_match_info():
            """Show the best candidate of the selected cluster in the status bar on every selection, on / off."""
            m.show_info = not m.show_info
            status('match info ' + ('on' if m.show_info else 'off'))

        def toggle_candidate_in_waveform_view():
            """Show the candidate of set 1 as a white trace in the waveform view, on / off."""
            partner['on'] = not partner['on']
            plot_waveform_views()
            status('candidate in waveform view ' + ('on' if partner['on'] else 'off'))

        def ask_note(rid, old):
            """The prompt of a match comment, the same box as phy's own prompts. None when it was cancelled."""
            from phy.gui.qt import input_dialog
            text, ok = input_dialog('Match comment',
                                    "Note on cand %d of set 1. '!' alone or an empty line clears it, '~word' "
                                    "removes a word." % rid, old)
            return text if ok else None

        # tests put their own answer here
        m.ask_note = ask_note

        def write_match_comment():
            """Write a note on the candidate shown in white, a unit of set 1 (it goes into set 1 as
            cluster_match_comment.tsv at phy's save; '!' alone or an empty line clears it)."""
            if selection_pending():
                status('selection of %d not shown yet: press again' % m.pending[0])
                return
            sel = selected()
            if not sel:
                status('no cluster selected: a match comment goes on the candidate shown for the selected cluster')
                return
            lid = sel[0]
            rid = m.shown(lid)[0]
            if rid is None:
                status('%d: no candidate to write a match comment on' % lid)
                return
            old = m.note_of(rid)
            typed = m.ask_note(rid, old)
            if typed is None:
                return
            new = note_text(typed, old, m.delimiter())
            if new == old:
                status('cand %d: match comment unchanged' % rid)
                return
            if new and not _fits_file(new):
                # refused here, so that a note that is taken can always be written into set 1
                status('cand %d: match comment not taken: it holds a character that the files of phy cannot take '
                       'on this PC' % rid)
                return
            m.set_note(rid, new)
            fill_tables()
            txt = ('cand %d: match comment "%s"' % (rid, new)) if new else ('cand %d: match comment cleared' % rid)
            if m.notes_unsaved:
                txt += ' | NOT SAVED: %s could not be written (see the log)' % NOTES_FILE
            elif rid in m.notes_pending():
                # said of this note only: another one may still wait
                txt += m.note_wait_text()
            status(txt)

        def link_any_candidate(checked=None):
            """Allow Confirm link on a candidate that is not a good unit of set 1 (no label, mua, noise), on / off
            (the snippet :cda switches it; :cda on and :cda off set it)."""
            # Qt gives the new state of the tick, a bool. A snippet gives nothing (it switches) or what was typed
            # after it: on / off (1 / 0). Any other word switches: a word is never read as "on" by itself.
            if isinstance(checked, bool):
                m.link_any = checked
            elif checked in (1, 'on'):
                m.link_any = True
            elif checked in (0, 'off'):
                m.link_any = False
            else:
                m.link_any = not m.link_any
            kept = m.set_option('link_any', m.link_any)
            # the tick follows also when the action came from a snippet
            set_tick('link_any_candidate')
            status('confirm link takes %s' % ('any candidate of set 1' if m.link_any else
                                               'only the good units of set 1 (links made before stay)') +
                   ('' if kept else ' | NOT KEPT: reference.json could not be written (see the log)'))

        def filter_best_candidate_good():
            """Show only the clusters whose m_cls is good: the linked unit of set 1, else the best candidate, is a
            good unit (esc clears the filter)."""
            controller.supervisor.filter("m_cls=='good'")

        def filter_good_among_5_candidates():
            """Show only the clusters with a good unit of set 1 among their five best candidates (esc clears)."""
            controller.supervisor.filter('m_g5>0')

        def filter_best_candidate_noise():
            """Show only the clusters whose m_cls is noise: the linked unit of set 1, else the best candidate, is
            noise in set 1 (esc clears the filter)."""
            controller.supervisor.filter("m_cls=='noise'")

        funcs = (confirm_link, remove_link, next_candidate, previous_candidate, next_fixed_candidate,
                 previous_fixed_candidate, next_match, no_match_in_this_set, toggle_match_info,
                 write_match_comment, toggle_candidate_in_waveform_view, link_any_candidate,
                 filter_best_candidate_good, filter_good_among_5_candidates, filter_best_candidate_noise)
        self.actions_funcs = {f.__name__: guarded(f.__name__, f) for f in funcs}
        # reachable from the IPython view and from tests as controller.concatenate_days.actions_funcs
        m.actions_funcs = self.actions_funcs
        # for tests: the open views of the plugin and the two click handlers
        m.views = tabs
        m.clicks = dict(CandidateView=pick_from_view, CandidateListView=walk_from_view)

        @connect
        def on_view_attached(view, gui):
            # only phy's own WaveformView of this GUI; the wrap returns phy's list unchanged on any error
            try:
                from phy.cluster.views import WaveformView
                if cmv is None or not isinstance(view, WaveformView) or view in partner['views']:
                    return
                cmv.wrap_waveform_view(view, m, partner)
                partner['views'].append(view)
            except Exception:
                m.warn_once('wrapping the waveform view')

        @connect
        def on_gui_ready(sender, gui):
            if sender is not controller:
                return
            state['gui'] = gui
            try:
                from phy.gui import Actions
                actions = Actions(gui, name='ConcatenateDays', menu='Concat')
                for name, f in self.actions_funcs.items():
                    more = {}
                    if name in CHECKABLE:
                        more = dict(checkable=True, checked=bool(getattr(m, CHECKABLE[name])))
                    actions.add(f, name=name.replace('_', ' ').capitalize(), shortcut=SHORTCUTS[name],
                                alias=ALIASES[name], **more)
                self.actions = actions
            except Exception:
                m.warn_once('adding the actions')
            try:
                from PyQt5.QtCore import QTimer

                def hide_later():
                    try:
                        hide_columns_once(gui)
                    except Exception:
                        m.warn_once('hiding the m_ columns at the first start')

                # once every plugin has made its actions, whatever their order in the configuration
                QTimer.singleShot(0, hide_later)
            except Exception:
                m.warn_once('planning to hide the m_ columns at the first start')
            if cmt is not None:
                try:
                    from PyQt5.QtCore import QTimer
                    timer = QTimer(gui)
                    timer.setSingleShot(True)
                    timer.timeout.connect(fill_tables)
                    state['timer'] = timer
                except Exception:
                    m.warn_once('making the timer of the tables')
            try:
                # A view is open when it was open at the last start with a set 1 (the two tables also at the
                # very first start). phy restores a view it knows by itself; then nothing is added here.
                wanted = gui.state.get('ConcatenateDays', None) or {}
                made = []
                for name, at_first_start in REMEMBERED:
                    if wanted.get(name, at_first_start) and not gui.list_views(name):
                        # a view that could not be registered has no creator: phy skips it without an error
                        v = gui.create_and_add_view(name)
                        if v is not None:
                            made.append((name, v))

                @connect(sender=gui)
                def on_show(sender):
                    # phy has just put its docks where they were at the last close (its own handler of this event
                    # was connected first). A table made above is not in that layout: it gets its place now.
                    place_tables(gui, made)
                    # placed once; the list must not keep a table that is closed later
                    del made[:]

                @connect(sender=gui)
                def on_close(sender):
                    try:
                        # the other keys (columns_hidden) stay
                        mine = dict(gui.state.get('ConcatenateDays', None) or {})
                        mine.update({name: bool(gui.list_views(name)) for name, _ in REMEMBERED})
                        gui.state['ConcatenateDays'] = mine
                    except Exception:
                        m.warn_once('remembering the open views')
                    if m.notes_unsaved:
                        m.write_notes()
                    if m.links_unsaved:
                        # one more try before the links of memory are lost
                        m.write_links()
                    if m.match is not None:
                        # a match comment written after the last save still reaches set 1 (nothing is written
                        # when none waits); the tables are not filled again at the close
                        push_notes(False)
                        push_links()
            except Exception:
                m.warn_once('opening the views')

        def hide_columns_once(gui):
            """Hide the m_ columns at the first start with a set 1, through the plugin HideColumns (its own
            action, as if he had unticked them in the Columns menu). From then on the choice is his: a column he
            shows again stays shown. Without HideColumns nothing is hidden, and it is tried again at a later
            start. The columns are computed as before: hiding is one style rule per table."""
            mine = dict(gui.state.get('ConcatenateDays', None) or {})
            done = bool(mine.get('columns_hidden'))
            marker = None
            try:
                from phy.utils import phy_config_dir
                marker = os.path.join(str(phy_config_dir()), MARKER_FILE)
                if not done and os.path.exists(marker):
                    with open(marker) as f:
                        done = bool(json.load(f).get('columns_hidden'))
            except Exception:
                # no file, or one that cannot be read: phy's GUI state alone decides
                pass
            if done:
                try:
                    # phy's GUI state says so and the plugin's own file is missing: kept there too, so that a
                    # GUI state that is lost later does not hide the columns a second time
                    if marker is not None and not os.path.exists(marker):
                        _atomic_json(marker, {'columns_hidden': True})
                except Exception:
                    pass
                return
            hide = [a for a in getattr(gui, 'actions', []) if getattr(a, 'name', None) == 'HideColumns']
            if not hide:
                return
            hidden = set()
            try:
                from phy.utils import phy_config_dir
                with open(os.path.join(str(phy_config_dir()), 'plugin_hidecolumns.json'), encoding='utf-8') as f:
                    hidden = set(str(c) for c in json.load(f).get('hidden', []))
            except Exception:
                # no file yet: nothing is hidden
                hidden = set()
            # its action switches a column: only the columns that are shown now are passed
            todo = [c for c in COLUMNS if c not in hidden]
            if todo:
                hide[0].run('_toggle_columns', *todo)
                logger.info('ConcatenateDays: the columns %s are hidden from now on (menu of the cluster view > '
                            'Columns shows them again). They are still computed.', ', '.join(todo))
            mine['columns_hidden'] = True
            gui.state['ConcatenateDays'] = mine
            try:
                # Kept at once, in a file of the plugin's own: phy writes its GUI state only at a clean close, and
                # one state for all its windows. Without this, a column he showed again was hidden again at the
                # next start after phy was stopped, or after another phy window closed later.
                if marker is not None:
                    _atomic_json(marker, {'columns_hidden': True})
            except Exception:
                m.warn_once('keeping that the m_ columns were hidden once')

        def place_tables(gui, made):
            """Put a table that phy's saved layout does not know under the table of phy it goes with: the
            CandidateListView (the units of set 1) under the cluster view (the clusters of set 2), the
            CandidateView under the similarity view. From then on phy remembers the place like that of any view,
            also when he moves it."""
            try:
                from PyQt5.QtCore import Qt, QTimer
                sup = controller.supervisor
                anchors = dict(CandidateListView=sup.cluster_view, CandidateView=sup.similarity_view)
                placed = []
                for name, v in made:
                    anchor = anchors.get(name)
                    below = getattr(v, 'dock', None)
                    above = getattr(anchor, 'dock', None)
                    if below is None or above is None or above.isFloating() or below.isFloating():
                        continue
                    gui.splitDockWidget(above, below, Qt.Vertical)
                    placed.append((above, below, PLACE_HEIGHTS[name]))

                def share_heights():
                    # phy's table keeps the larger share of the height the two now have together
                    try:
                        for above, below, weights in placed:
                            total = above.height() + below.height()
                            sizes = [int(total * w / float(sum(weights))) for w in weights]
                            gui.resizeDocks([above, below], sizes, Qt.Vertical)
                    except Exception:
                        m.warn_once('sizing the tables')

                if placed:
                    # the window has its size only once it is shown: this runs right after
                    QTimer.singleShot(0, share_heights)
            except Exception:
                m.warn_once('placing the tables')
