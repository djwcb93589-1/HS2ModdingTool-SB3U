"""Read-only topology islands. Numeric island labels are not semantic anatomy."""

import numpy as np


def connected_islands(vertex_count, edges):
    edges = np.asarray(edges)
    if (not isinstance(vertex_count, int) or vertex_count < 0 or edges.ndim != 2
            or edges.shape[1] != 2 or edges.dtype.kind not in "iu"
            or (edges.size and (edges.min() < 0 or edges.max() >= vertex_count))):
        raise ValueError("Valid vertex count and integer N x 2 edges required")
    parent = np.arange(vertex_count)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in edges:
        parent[root(a)] = root(b)
    groups = {}
    for i in range(vertex_count):
        groups.setdefault(root(i), []).append(i)
    groups = sorted(groups.values(), key=lambda ids: (-len(ids), ids[0]))
    labels = np.empty(vertex_count, dtype=np.int32)
    for label, ids in enumerate(groups):
        labels[ids] = label
    return labels


def describe_islands(points, edges, triangles):
    """Report every island, including isolated vertices, without dropping small parts."""
    points = np.asarray(points, dtype=float)
    triangles = np.asarray(triangles)
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or triangles.ndim != 2 or triangles.shape[1] != 3 or triangles.dtype.kind not in "iu"
            or (triangles.size and (triangles.min() < 0 or triangles.max() >= len(points)))):
        raise ValueError("Expected finite points and valid integer triangles")
    labels = connected_islands(len(points), edges)
    if len(triangles) and np.any(labels[triangles] != labels[triangles[:, 0]][:, None]):
        raise ValueError("Edges omit connections present in triangle topology")
    reports = []
    for label in range(int(labels.max(initial=-1)) + 1):
        ids = np.flatnonzero(labels == label)
        reports.append({"id": label, "vertices": len(ids),
                        "triangles": int(np.count_nonzero(labels[triangles[:, 0]] == label)),
                        "minimum": points[ids].min(0).tolist(), "maximum": points[ids].max(0).tolist()})
    return labels, reports
