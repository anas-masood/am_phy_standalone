"""Candidates, mutual-best pairs, the cut for "no partner" from a displaced null, statuses and classes.
Score matrices are (n_reference, n_other): rows = the curated set, columns = the set being matched."""
import numpy as np

from . import score as sc

NULL_OFFSETS = (150.0, -150.0)  # um on top of the shift: clearly wrong
NULL_PASS = 0.05                # fraction of null best scores allowed above the cut


def topk(S, k=5):
    """Indices of the k best columns per row (finite only), as a list of arrays."""
    o = np.argsort(-S, 1)[:, :k]
    return [oi[np.isfinite(S[i, oi])] for i, oi in enumerate(o)]


def best_second(S):
    """Best and second-best score per row (NaN when absent) and the best column (-1 when none)."""
    if S.shape[1] == 0:
        n = S.shape[0]
        return np.full(n, np.nan), np.full(n, np.nan), np.full(n, -1)
    srt = -np.sort(-S, 1)
    b = np.where(np.isfinite(srt[:, 0]), srt[:, 0], np.nan)
    s2 = np.where(np.isfinite(srt[:, 1]), srt[:, 1], np.nan) if S.shape[1] > 1 else np.full(len(S), np.nan)
    j = np.where(np.isfinite(b), S.argmax(1), -1)
    return b, s2, j


def mutual_best(S):
    """Pairs (i, j) that are each other's best."""
    bA = S.argmax(1)
    bB = S.argmax(0)
    i = np.where(np.isfinite(S.max(1)) & (bB[bA] == np.arange(len(S))))[0]
    return i, bA[i]


def null_best(w, a, dA, dB, shiftA, offsets=NULL_OFFSETS, rows=None, **kw):
    """Best score of each row cluster against the columns displaced by each offset on top of the shift.
    rows (optional, bool per row cluster): only these row clusters take part."""
    out = []
    for off in offsets:
        Sn = sc.score_matrix(w, a, dA, dB, shiftA, extra=off, **kw)[0]
        b = Sn.max(1)
        if rows is not None:
            b = b[rows]
        out.append(b[np.isfinite(b)])
    return out


def cut_from_null(nulls, pass_frac=NULL_PASS):
    """The (1 - pass_frac) quantile of the pooled null best scores."""
    return float(np.quantile(np.concatenate(nulls), 1 - pass_frac))


def null_cut(w, a, dA, dB, shiftA, offsets=NULL_OFFSETS, pass_frac=NULL_PASS, **kw):
    nulls = null_best(w, a, dA, dB, shiftA, offsets, **kw)
    return cut_from_null(nulls, pass_frac), nulls


def status(S, cut, rows):
    """Status of reference rows:
    'one'     the best column is mutual best, above the cut, and no other column is above the cut;
    'several' two or more columns above the cut;
    'weak'    the best column is mutual best but below the cut;
    'none'    everything else."""
    b, _, j = best_second(S)
    colbest = S.argmax(0) if S.shape[1] else np.zeros(0, int)
    out = []
    for i in rows:
        n_above = int((S[i] >= cut).sum())
        mutual = j[i] >= 0 and colbest[j[i]] == i
        if n_above >= 2:
            out.append("several")
        elif mutual and b[i] >= cut and n_above == 1:
            out.append("one")
        elif mutual and b[i] < cut:
            out.append("weak")
        else:
            out.append("none")
    return out


def b_class(S, cut, labelA_of_row):
    """Class of each column from its best row partner above the cut. labelA_of_row(i) -> 'find', 'noise',
    'none' or another label."""
    b, _, i = best_second(S.T)
    cls = []
    for k in range(S.shape[1]):
        if not np.isfinite(b[k]) or b[k] < cut:
            cls.append("new")
            continue
        lab = labelA_of_row(i[k])
        if lab == "find":
            cls.append("find")
        elif lab == "noise":
            cls.append("junk")
        elif lab == "none":
            cls.append("unlabelled")
        else:
            cls.append("other_label")
    return cls, i, b
