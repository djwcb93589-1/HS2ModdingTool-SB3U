"""Local fitting primitives for Blender Python; all distances use caller units.

No scene edits or file writes. Select semantic regions before calling; these
functions are not an automatic clothing fitter. See docs/local_surface_fit.md.
"""

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_ray_tri
from mathutils.kdtree import KDTree


def _points(values):
    result = np.asarray(values, dtype=np.float64)
    if result.ndim != 2 or result.shape[1] != 3 or not np.isfinite(result).all():
        raise ValueError("Expected finite N x 3 coordinates")
    return result


def _triangles(values, count):
    result = np.asarray(values)
    if result.ndim != 2 or result.shape[1] != 3 or result.dtype.kind not in "iu":
        raise ValueError("Expected integer M x 3 triangle indices")
    if result.size and (result.min() < 0 or result.max() >= count):
        raise ValueError("Triangle index outside the coordinate array")
    return result.astype(np.int32)


def transfer_field(source, target, queries, *, radius, neighbors=32,
                   max_distance=None, regularization=.01, weights=None):
    """Interpolate a local affine displacement from paired source/target controls.

    Queries, controls, and radius must share one coordinate system. Return
    displacements at queries, not absolute positions. All input arrays remain
    unchanged. No extrapolation beyond max_distance (default: 3 * radius).
    weights is an optional per-query [0, 1] falloff/protection mask.
    """
    source, target, queries = map(_points, (source, target, queries))
    if source.shape != target.shape or len(source) < 3:
        raise ValueError("At least three paired control points are required")
    if not np.isfinite(radius) or radius <= 0 or not isinstance(neighbors, int) or neighbors < 3:
        raise ValueError("Positive radius and at least three neighbors required")
    if not np.isfinite(regularization) or regularization <= 0:
        raise ValueError("Positive regularization is required for planar controls")
    max_distance = 3 * radius if max_distance is None else max_distance
    if not np.isfinite(max_distance) or max_distance <= 0:
        raise ValueError("max_distance must be finite and positive")
    falloff = np.ones(len(queries)) if weights is None else np.asarray(weights, dtype=float)
    if (falloff.shape != (len(queries),) or not np.isfinite(falloff).all()
            or np.any((falloff < 0) | (falloff > 1))):
        raise ValueError("weights must contain one value in [0, 1] per query")
    tree = KDTree(len(source))
    for i, point in enumerate(source):
        tree.insert(Vector(point), i)
    tree.balance()
    changes = target - source
    output = np.zeros_like(queries)
    regularizer = np.diag([0., regularization, regularization, regularization])
    for i, point in enumerate(queries):
        if falloff[i] == 0:
            continue
        hits = tree.find_n(Vector(point), min(neighbors, len(source)))
        indices = np.array([hit[1] for hit in hits])
        distances = np.array([hit[2] for hit in hits])
        if distances.min() > max_distance:
            continue
        # Relative exponents avoid underflow. Regularize slopes, not translation.
        influence = np.exp(-(distances**2 - distances.min()**2) / (2 * radius**2))
        design = np.column_stack((np.ones(len(indices)), (source[indices] - point) / radius))
        lhs = design.T @ (influence[:, None] * design) + regularizer
        rhs = design.T @ (influence[:, None] * changes[indices])
        output[i] = np.linalg.solve(lhs, rhs)[0] * falloff[i]
    if not np.isfinite(output).all():
        raise ValueError("Field calculation produced nonfinite displacement")
    return output


def triangle_contact(a, b, epsilon):
    """Interior non-coplanar crossing segment midpoint, or None.

    Touching edges/vertices, coplanar overlap, and sub-epsilon contact are not
    classified. A shared vertex does NOT hide another interior crossing.
    """
    av, bv = [Vector(v) for v in a], [Vector(v) for v in b]
    na = (av[1] - av[0]).cross(av[2] - av[0])
    nb = (bv[1] - bv[0]).cross(bv[2] - bv[0])
    if na.length < epsilon**2 or nb.length < epsilon**2:
        return None
    if na.normalized().cross(nb.normalized()).length < 1e-8:
        return None
    hits, proper = [], False
    for vertices, fixed in [(av, bv), (bv, av)]:
        for j in range(3):
            start, end = vertices[j], vertices[(j + 1) % 3]
            direction = end - start
            length = direction.length
            if length <= epsilon:
                continue
            direction /= length
            hit = intersect_ray_tri(*fixed, direction, start, True)
            if hit is None:
                continue
            distance = (hit - start).dot(direction)
            if -epsilon <= distance <= length + epsilon:
                hits.append(hit)
                proper |= epsilon < distance < length - epsilon
    if not proper or len(hits) < 2:
        return None
    if max((x - y).length for x in hits for y in hits) <= 2 * epsilon:
        return None
    return np.mean(np.array(hits), axis=0)


def relax_contacts(points, triangles, fixed_points, fixed_triangles, *, step,
                   max_displacement, epsilon, iterations=40, side=1,
                   direction=None, movable=None, seam_ids=None):
    """Barycentric contact corrections against a FIXED triangle surface.

    Returns (delta, report); does not mutate inputs or a Blender object. side=1
    pushes along reference normals; -1 pushes against them. Optional direction
    flips reference normals to its hemisphere. It does not identify 'outside'.
    movable protects vertices; a protected member freezes its entire seam group.
    Iteration/displacement exhaustion is reported, never treated as success.
    """
    start, fixed = map(_points, (points, fixed_points))
    triangles = _triangles(triangles, len(start))
    fixed_triangles = _triangles(fixed_triangles, len(fixed))
    if (not all(np.isfinite(v) and v > 0 for v in (step, max_displacement, epsilon))
            or not isinstance(iterations, int) or iterations < 1 or side not in (-1, 1)):
        raise ValueError("Invalid step, budget, tolerance, iterations, or side")
    allowed = np.ones(len(start), bool) if movable is None else np.asarray(movable, dtype=bool)
    if allowed.shape != (len(start),):
        raise ValueError("movable must have one entry per vertex")
    allowed = allowed.copy()
    groups = np.arange(len(start)) if seam_ids is None else np.asarray(seam_ids)
    if groups.shape != (len(start),) or groups.dtype.kind not in "iu":
        raise ValueError("seam_ids must contain an integer group per vertex")
    _, groups = np.unique(groups, return_inverse=True)
    counts = np.bincount(groups)
    allowed &= (np.bincount(groups, weights=~allowed) == 0)[groups]
    if np.shares_memory(start, fixed) and np.any(allowed[np.unique(fixed_triangles)]):
        raise ValueError("The fixed surface must not also contain movable vertices")
    orient = None if direction is None else np.asarray(direction, dtype=float)
    if orient is not None:
        if orient.shape != (3,) or not np.isfinite(orient).all() or np.linalg.norm(orient) == 0:
            raise ValueError("direction must be a finite nonzero XYZ vector")
        orient = orient / np.linalg.norm(orient)
    fixed = fixed.copy()
    result = start.copy()
    tree = BVHTree.FromPolygons(fixed, fixed_triangles, all_triangles=True) if len(fixed_triangles) else None

    def contacts():
        if tree is None or not len(triangles):
            return []
        moving_tree = BVHTree.FromPolygons(result, triangles, all_triangles=True)
        found = []
        for i, j in moving_tree.overlap(tree):
            hit = triangle_contact(result[triangles[i]], fixed[fixed_triangles[j]], epsilon)
            if hit is not None:
                found.append((i, j, hit))
        return found

    history = []
    for _ in range(iterations):
        hits = contacts()
        history.append(len(hits))
        if not hits:
            break
        push, votes = np.zeros_like(result), np.zeros(len(result))
        for i, j, hit in hits:
            ids = triangles[i]
            target = fixed[fixed_triangles[j]]
            normal = np.cross(target[1] - target[0], target[2] - target[0])
            normal /= np.linalg.norm(normal)
            if orient is not None and normal @ orient < 0:
                normal *= -1
            xyz = result[ids]
            uv = np.linalg.lstsq(np.column_stack((xyz[1] - xyz[0], xyz[2] - xyz[0])),
                                 hit - xyz[0], rcond=None)[0]
            weights = np.clip([1 - uv.sum(), uv[0], uv[1]], 0, 1) * allowed[ids]
            denominator = weights @ weights
            if denominator <= 1e-20:
                continue
            push[ids] += (weights / denominator)[:, None] * normal * side * step
            votes[ids] += weights > 0
        push /= np.maximum(votes[:, None], 1)
        push = np.column_stack([np.bincount(groups, push[:, axis]) / counts
                                for axis in range(3)])[groups]
        push[~allowed] = 0
        delta = result + push - start
        norms = np.linalg.norm(delta, axis=1)
        delta *= np.minimum(1, max_displacement / np.maximum(norms, 1e-30))[:, None]
        result = start + delta
    remaining = len(contacts())
    delta = result - start
    return delta, {"initial_contacts": history[0], "remaining_contacts": remaining,
                   "iterations": len(history), "converged": remaining == 0,
                   "max_displacement": float(np.linalg.norm(delta, axis=1).max(initial=0)),
                   "history": history, "limits": "non-coplanar crossings only; inspect materials and layer clearance"}
