# Matching units between two concat sets

Plugin `ConcatenateDays`, with `HideColumns`.

You curated one concat set (several recording days sorted together). Now you curate a second set of the same
shank and want to know: which cluster here is which unit there? The plugin shows the best candidates for every
cluster and lets you link them with one key.

It only informs. It never changes your clusters or labels.

## Words

| Word | Meaning |
|---|---|
| set 1 | the set you curated before |
| set 2 | the set you are curating now (open in phy) |
| fixed candidate | a unit of set 1 labelled good. Each one is looked for in set 2 |
| candidate | a cluster of set 1 that could be the selected cluster of set 2 |
| match | a cluster of set 2 offered for, or linked to, a candidate |
| link | "this cluster of set 2 is that unit of set 1", confirmed by you |

## Setup (once per pair of sets)

1. In `~/.phy/phy_config.py`, add the two plugins to the list:

   ```python
   c.TemplateGUI.plugins = [..., 'HideColumns', 'ConcatenateDays']
   ```

2. Tell set 2 where set 1 is:

   ```bash
   python -m phy.am_match reference <folder of set 2> <folder of set 1>
   ```

3. Start phy on set 2 as usual:

   ```bash
   phy template-gui params.py
   ```

The first start reads set 1 once and takes a few minutes. Later starts are fast.

## What you see

| Where | What |
|---|---|
| CandidateListView (under the cluster view) | the fixed candidates, one per row, and how many are left. A click selects the match |
| CandidateView (under the similarity view) | the 5 best candidates of the selected cluster, best first. Green = good in set 1, grey = noise |
| Waveform view | the candidate as a white trace over the selected cluster |
| Blue row | this cluster has a confirmed link |
| Pale blue row, `43?` | a link to confirm again: one of its two sides was merged or split since |

## Workflow

One start of phy on set 2 is one round.

1. **Open set 2.** Go through the list with `ctrl+alt+shift+f`. For each fixed candidate, look at the white trace.
2. **Decide.**
   - Same unit: `b` (confirm link).
   - Not in this set: `ctrl+alt+shift+x` (no match).
   - The unit of set 1 needs work first (merge, clean): `ctrl+alt+shift+w` and write a match comment, for
     example `merge with 45`.
3. **Save (`ctrl+s`) and close.**
4. **Open set 1.** Blue units are matched: leave them. Read the column `match_comment` and fix those units.
   Save and close.
5. **Open set 2 again.**
   - Confirmed pairs are settled: they are no longer offered to other clusters.
   - A link whose unit you changed in set 1 is pale blue with a `?`. Check it: `b` confirms it again,
     `shift+b` removes it.
6. **Repeat** until the list says `0 left`.

## Shortcuts

All actions are in the menu `Concat`.

| Key | Snippet | Action |
|---|---|---|
| `b` | `:cdf` | Confirm link: the selected cluster is the candidate shown in white |
| `shift+b` | `:cdr` | Remove the link of the selected cluster |
| `ctrl+shift+down` | `:cdj` | Next candidate of the selected cluster |
| `ctrl+shift+up` | `:cdk` | Previous candidate |
| `ctrl+alt+shift+f` | `:cdn` | Next fixed candidate of the list (selects its match) |
| `ctrl+alt+shift+d` | `:cdp` | Previous fixed candidate |
| `ctrl+alt+shift+c` | `:cdc` | Next of the 5 best matches of that fixed candidate |
| `ctrl+alt+shift+x` | `:cdx` | That fixed candidate has no match in this set |
| `ctrl+alt+shift+w` | `:cdm` | Write a match comment on the candidate shown in white |
| `ctrl+alt+shift+i` | `:cdi` | Match info line on every selection, on / off |
| menu only | `:cdw` | White trace in the waveform view, on / off |
| menu only | `:cda` | Link any candidate: also link a unit that is not good in set 1 |
| menu only | `:cfg` | Filter: the best candidate is a good unit |
| menu only | `:cf5` | Filter: a good unit among the 5 candidates |
| menu only | `:cfn` | Filter: the best candidate is noise |

`Esc` clears a filter.

## Match comments

A note on a unit of set 1, written while you curate set 2.

- `ctrl+alt+shift+w`, type, Enter. Words are joined with `_`.
- `~word` removes a word. `!` alone clears the note.
- The note is saved into set 1 at `ctrl+s`. In set 1 it is the column `match_comment`.
- You can change it in set 1. Set 2 shows the new text at its next start.

## Columns

The plugin adds columns to the cluster view. They are hidden at the first start; the CandidateView shows the same.

| Column | Meaning |
|---|---|
| `m_id` | best candidate (id in set 1), or the linked unit |
| `m_sc` | its score, 0 to 100 |
| `m_q` | its stars in set 1 |
| `m_cls` | `good`, `noise`, `unlabelled`, `new` (no candidate), `out` (outside the depth curated in set 1) |
| `m_g5` | how many good units are among the 5 candidates |
| `m_n` | how many clusters of set 2 share that best candidate |
| `m_lnk` | the unit linked by hand (`43?` = confirm again) |
| `m_comment` | the comment of that unit in set 1 |

Show or hide any column with `HideColumns`:

- menu button of the cluster view > `Columns`, tick or untick;
- or the snippets `:col m_lnk m_sc` (hide or show the named columns) and `:colall` (show all).

## Switch it off

- For one set: rename `concat_match/reference.json` in the folder of set 2. phy then starts as if the plugin
  was not there. Rename it back to switch it on again; your links are kept.
- For good: remove `'ConcatenateDays'` from the plugin list.

## Files

| File | Where | What |
|---|---|---|
| `concat_match/` | folder of set 2 | everything the plugin keeps: your links (`links.json`), caches, settings |
| `cluster_match_comment.tsv` | folder of set 1 | your match comments |
| `match_links.json` | folder of set 1 | which units have a confirmed link (the blue rows of set 1) |

Nothing else is written. `spike_clusters.npy` and the label files of both sets are only changed by phy itself.

## Good to know

- Always save with `ctrl+s` before you close phy.
- Do not keep phy open on set 1 and on set 2 at the same time.
- A cluster of set 1 with fewer than 300 spikes that is not good is never a candidate.
- A link you confirm leaves the candidates at the next start. A link you remove is back at once.
- The first start after you changed set 1 takes longer: set 1 is read again.
