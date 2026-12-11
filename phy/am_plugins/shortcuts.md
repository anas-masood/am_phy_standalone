|     Shortcut      |      Plugin      |   GUI View       |    Action
| ----------------- | ---------------- | ---------------- | ----------------------
| alt+1..4          | AssignQuality    | Cluster view     | Assign quality 1..4 (cluster view selection)
| alt+5             |                  |                  | Clear quality assignment (cluster view selection)
| ctrl+1..4         |                  | Similarity view  | Assign quality 1..4 (similarity view selection)
| ctrl+5            |                  |                  | Clear quality assignment (similarity view selection)
| ctrl+alt+1..4     |                  | Both views       | Assign quality 1..4 (all selected clusters)
| ctrl+alt+5        |                  |                  | Clear quality assignment (all selected clusters)
| alt+b             | EventMarker      | Amplitude view   | Toggle event markers
| shift+alt+e       |                  |                  | Go to event
| shift+alt+pgdown  | JumpInTrace      | Trace view       | Jump to next spike of any selected cluster
| shift+alt+pgup    |                  |                  | Jump to previous spike of any selected cluster
| alt+q             | Recluster        | Cluster view     | K-means clustering
| alt+a             |                  |                  | K-means clustering (amplitude)
| alt+x             |                  |                  | Split by Mahalanobis distance
| alt+y             | SelectionOptions | Cluster view     | Reverse selection
| shift+pgup        |                  |                  | Select next higher cluster (by ID)
| shift+pgdown      |                  |                  | Select next lower cluster (by ID)
| shift+end         |                  |                  | Select newest cluster
| ctrl+shift+a      |                  |                  | Select all clusters of current channel
| ctrl+shift+j      |                  |                  | Select similar clusters
| d                 | SplitDuplicates  | Correlogram view | Visualize duplicates
| alt+i             | SplitShortISI    |                  | Visualize short ISI
| alt+w             | WriteComments    | Cluster view     | Add comment (cluster view selection)
| ctrl+w            |                  | Similarity view  | Add comment (similarity view selection)
| ctrl+alt+w        |                  | Both views       | Add comment (all selected clusters)
| alt+o             | StickyOrder      | Cluster view     | Toggle sticky ordering (on: sort by order; off: reset to id)
| :col name ...     | HideColumns      | Both views       | Hide or show the named columns (snippet, no key)
| :colall           |                  |                  | Show all columns (snippet, no key)
| b                 | ConcatenateDays  | Concat menu      | Confirm link: the selected cluster is the candidate shown in white
| shift+b           |                  |                  | Remove the link of the selected cluster
| ctrl+shift+down   |                  |                  | Next candidate of the selected cluster
| ctrl+shift+up     |                  |                  | Previous candidate
| ctrl+alt+shift+f  |                  |                  | Next fixed candidate of the list (selects its match)
| ctrl+alt+shift+d  |                  |                  | Previous fixed candidate
| ctrl+alt+shift+c  |                  |                  | Next of the 5 best matches of that fixed candidate
| ctrl+alt+shift+x  |                  |                  | That fixed candidate has no match in this set
| ctrl+alt+shift+w  |                  |                  | Write a match comment on the candidate shown in white
| ctrl+alt+shift+i  |                  |                  | Match info line on every selection, on / off
| :cdw              |                  |                  | White trace in the waveform view, on / off (snippet, no key)
| :cda              |                  |                  | Link any candidate, also one that is not good in set 1 (snippet, no key)
| :cfg :cf5 :cfn    |                  |                  | Filter the clusters by their candidates (snippets, no key)

ConcatenateDays: setup, workflow and the snippet of every key are in `ConcatenateDays.md`.
