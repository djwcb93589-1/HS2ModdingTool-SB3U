"""Explicit seam coupling and small boundary fits; NumPy only, no scene writes.

Groups must come from reviewed original topology, not proximity across layers.
All coordinates, tolerances and displacement limits use the caller's units.
"""

import numpy as np
from mesh_islands import connected_islands


def _inputs(points, seam_ids, movable):
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("Expected finite N x 3 points")
    ids = np.arange(len(points)) if seam_ids is None else np.asarray(seam_ids)
    if ids.shape != (len(points),) or ids.dtype.kind not in "iu" or np.any(ids < 0):
        raise ValueError("One nonnegative integer seam ID per vertex required")
    _, groups = np.unique(ids, return_inverse=True)
    count = np.bincount(groups)
    allowed = np.ones(len(points), bool) if movable is None else np.asarray(movable)
    if allowed.shape != (len(points),) or allowed.dtype.kind != "b":
        raise ValueError("movable must contain one boolean per vertex")
    free = np.bincount(groups, weights=~allowed, minlength=len(count)) == 0
    centers = np.zeros((len(count), 3))
    np.add.at(centers, groups, points)
    centers /= np.maximum(count[:, None], 1)
    lower = np.full_like(centers, np.inf)
    upper = np.full_like(centers, -np.inf)
    np.minimum.at(lower, groups, points)
    np.maximum.at(upper, groups, points)
    spans = np.linalg.norm(upper - lower, axis=1)
    return points, groups, centers, spans, free


def close_seam_gaps(points, seam_ids, *, movable, max_gap):
    """Return position corrections to explicitly approved seam-group centroids.

    A protected member freezes the whole group. max_gap bounds each movable
    group's bounding-box diagonal; excessive separation raises before mutation.
    This repairs Basis positions only: distinct morph offsets still need review.
    It does not weld topology, merge UVs, or infer whether layers belong together.
    """
    if not np.isfinite(max_gap) or max_gap <= 0:
        raise ValueError("Positive finite max_gap required")
    p, groups, centers, spans, free = _inputs(points, seam_ids, movable)
    if np.any(spans[free] > max_gap):
        raise ValueError("Seam separation exceeds the reviewed gap limit")
    delta = np.zeros_like(p)
    mask = free[groups]
    delta[mask] = centers[groups[mask]] - p[mask]
    return delta, {
        "closed_groups": int(np.count_nonzero(free & (spans > 0))),
        "frozen_groups_with_gap": int(np.count_nonzero(~free & (spans > 0))),
        "max_closed_gap_bound": float(spans[free].max(initial=0)),
        "max_displacement": float(np.linalg.norm(delta, axis=1).max(initial=0)),
    }


def harmonic_displacement(points, edges, control_indices, control_displacements, *,
                          movable, max_displacement, edge_floor, seam_ids=None,
                          seam_tolerance=1e-8, max_free_groups=2048):
    """Spread pinned displacements through a small, explicitly movable region.

    Inverse-length graph weights interpolate displacement, not mesh positions.
    Coincident seam vertices share one unknown; protected groups stay fixed.
    Unanchored islands receive zero displacement. Conflicting controls, broken
    seams, oversized dense solves and excessive results raise without mutation.
    No collision, symmetry, UV, morph or normal correction is performed here.
    """
    if (not all(np.isfinite(x) and x > 0 for x in (max_displacement, edge_floor))
            or not np.isfinite(seam_tolerance) or seam_tolerance < 0
            or not isinstance(max_free_groups, int) or max_free_groups < 1):
        raise ValueError("Invalid displacement/edge limits, tolerance or solve size")
    p, groups, centers, spans, free = _inputs(points, seam_ids, movable)
    if np.any(spans > seam_tolerance):
        raise ValueError("Broken seam: repair approved groups before sharing displacements")
    edges = np.asarray(edges)
    if (edges.ndim != 2 or edges.shape[1] != 2 or edges.dtype.kind not in "iu"
            or (edges.size and (edges.min() < 0 or edges.max() >= len(p)))):
        raise ValueError("Expected valid integer M x 2 edges")
    controls = np.asarray(control_indices)
    values = np.asarray(control_displacements, dtype=float)
    if (controls.ndim != 1 or controls.dtype.kind not in "iu"
            or (controls.size and (controls.min() < 0 or controls.max() >= len(p)))
            or values.shape != (len(controls), 3) or not np.isfinite(values).all()):
        raise ValueError("Expected valid control vertices and finite K x 3 displacements")
    n = len(centers)
    pinned = ~free.copy()
    prescribed = np.zeros((n, 3))
    seen = {}
    for vertex, value in zip(controls, values):
        group = int(groups[vertex])
        if not free[group] and np.any(value != 0):
            raise ValueError("Nonzero control on a protected seam group")
        if group in seen and not np.array_equal(seen[group], value):
            raise ValueError("Conflicting controls on the same seam group")
        if np.linalg.norm(value) > max_displacement:
            raise ValueError("Control exceeds the displacement limit")
        seen[group] = value.copy()
        prescribed[group] = value
        pinned[group] = True
    links = np.sort(groups[edges], axis=1)
    links = np.unique(links[links[:, 0] != links[:, 1]], axis=0)
    components = connected_islands(n, links)
    anchored = np.bincount(components, weights=pinned, minlength=n) > 0
    unknown = free & ~pinned & anchored[components]
    ids = np.flatnonzero(unknown)
    if len(ids) > max_free_groups:
        raise ValueError("Local solve too large: narrow the movable region")
    lookup = np.full(n, -1, dtype=int)
    lookup[ids] = np.arange(len(ids))
    matrix = np.zeros((len(ids), len(ids)))
    rhs = np.zeros((len(ids), 3))
    for a, b in links:
        weight = 1 / max(float(np.linalg.norm(centers[a] - centers[b])), edge_floor)
        for row_group, neighbor in ((a, b), (b, a)):
            row = lookup[row_group]
            if row < 0:
                continue
            matrix[row, row] += weight
            column = lookup[neighbor]
            if column >= 0:
                matrix[row, column] -= weight
            else:
                rhs[row] += weight * prescribed[neighbor]
    result = prescribed.copy()
    if len(ids):
        result[ids] = np.linalg.solve(matrix, rhs)
    delta = result[groups]
    maximum = float(np.linalg.norm(delta, axis=1).max(initial=0))
    if not np.isfinite(delta).all() or maximum > max_displacement * (1 + 1e-10):
        raise ValueError("Solve produced invalid or excessive displacement")
    assert not np.any(delta[~free[groups]])
    residual = (matrix @ result[ids] - rhs) / np.diag(matrix)[:, None] if len(ids) else np.zeros((0, 3))
    return delta, {
        "free_groups_solved": len(ids),
        "control_groups": len(seen),
        "unanchored_groups_unchanged": int(np.count_nonzero(free & ~anchored[components])),
        "max_displacement": maximum,
        "max_normalized_residual": float(np.linalg.norm(residual, axis=1).max(initial=0)),
    }
