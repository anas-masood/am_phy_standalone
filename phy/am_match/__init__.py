"""am_match: match the units of two spike sorts of the same shank (concat sets recorded days apart).

The engine modules (loading, descriptors, shift, score, match) import only numpy and scipy and take
arrays, so a phy plugin can call them with live arrays and recompute only the clusters that changed.

Command line:
    python -m phy.am_match match <setA_dir> <setB_dir> --out <out_dir>
"""

FS = 30000.0
