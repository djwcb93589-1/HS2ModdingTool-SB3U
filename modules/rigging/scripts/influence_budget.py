"""Conservative auxiliary-chain weight compression; no scene or file writes.

The caller identifies one coherent auxiliary family and its ordered rest-space
coordinates. All other positive influences are protected. This is a candidate
generator, not an automatic skinning repair or an animation-quality guarantee.
"""
import numpy as np


def compress_auxiliary_weights(weights, auxiliary_indices, coordinates, *,
                               max_influences=4):
    """Return normalized weights while preserving every primary contribution.

    weights is (vertices, bones). auxiliary_indices selects one same-side family;
    coordinates gives a distinct scalar rest coordinate for each selected bone.
    Rows already within budget are unchanged. With one remaining slot, merge
    auxiliary mass into its strongest influence. With two or more slots, use
    the active neighbors bracketing its weighted coordinate, preserving mass
    and first moment. This does NOT preserve arbitrary bone rotations/motion.

    Reject rows whose primary influences leave no room for auxiliary mass.
    There is deliberately no automatic epsilon pruning of primary weights.
    Compare the result to full weights in actual poses after float32 export.
    """
    w = np.asarray(weights, dtype=np.float64)
    ids = np.asarray(auxiliary_indices)
    coord = np.asarray(coordinates, dtype=np.float64)
    if (w.ndim != 2 or not all(w.shape) or not np.isfinite(w).all()
            or np.any(w < 0) or not np.allclose(w.sum(1), 1, atol=1e-7, rtol=0)):
        raise ValueError("Expected finite, nonnegative, normalized weight rows")
    if (isinstance(max_influences, (bool, np.bool_))
            or not isinstance(max_influences, (int, np.integer))
            or max_influences < 1):
        raise ValueError("Influence budget must be a positive integer")
    if (ids.ndim != 1 or not len(ids)
            or not np.issubdtype(ids.dtype, np.integer)
            or np.any(ids < 0) or np.any(ids >= w.shape[1])
            or len(np.unique(ids)) != len(ids)):
        raise ValueError("Auxiliary columns must be unique valid bone indices")
    if (coord.shape != ids.shape or not np.isfinite(coord).all()
            or len(np.unique(coord)) != len(coord)):
        raise ValueError("Each auxiliary bone needs a distinct finite coordinate")
    primary = np.ones(w.shape[1], dtype=bool)
    primary[ids] = False
    result = w.copy()
    for vertex, row in enumerate(w):
        if np.count_nonzero(row) <= max_influences:
            continue
        available = max_influences - np.count_nonzero(row[primary])
        active = np.flatnonzero(row[ids] > 0)
        if available < 1 or not len(active):
            raise ValueError(f"Primary influences exhaust budget at row {vertex}")
        mass = row[ids].sum()
        result[vertex, ids] = 0
        if available == 1:
            selected = active[np.argmax(row[ids[active]])]
            result[vertex, ids[selected]] = mass
            continue
        mean = np.dot(row[ids], coord) / mass
        ordered = active[np.argsort(coord[active])]
        lower = ordered[coord[ordered] <= mean]
        upper = ordered[coord[ordered] >= mean]
        lo = lower[-1] if len(lower) else ordered[0]
        hi = upper[0] if len(upper) else ordered[-1]
        if lo == hi:
            result[vertex, ids[lo]] = mass
        else:
            ratio = (mean - coord[lo]) / (coord[hi] - coord[lo])
            result[vertex, ids[lo]] = mass * (1 - ratio)
            result[vertex, ids[hi]] = mass * ratio
    return result
