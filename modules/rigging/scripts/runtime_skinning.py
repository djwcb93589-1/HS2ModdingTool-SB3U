"""Read-only affine hierarchy and linear-skinning diagnostics (NumPy only).

Matrices act on column vectors. All inputs must use the same coordinate system;
bone columns must already correspond by identity, not by a guessed name match.
No TRS decomposition, weight pruning, physics simulation or scene writes occur.
"""
import numpy as np


def _affine(value, label):
    a = np.asarray(value, dtype=np.float64)
    if a.ndim != 3 or a.shape[1:] != (4, 4) or not len(a):
        raise ValueError(f"{label} must contain at least one 4x4 matrix")
    if not np.isfinite(a).all() or not np.allclose(
            a[:, 3, :], [0, 0, 0, 1], atol=1e-9, rtol=0):
        raise ValueError(f"{label} must be finite affine matrices")
    return a


def local_from_world(world, parents):
    """Return full local affine matrices; roots (parent -1) retain world values.

    Every required ancestor must be supplied. Returned matrices can contain
    shear; do not silently decompose them into position/rotation/scale. No
    parent-before-child ordering is required. Cycles and singular parents fail.
    """
    w = _affine(world, "world")
    p = np.asarray(parents)
    if p.shape != (len(w),) or not np.issubdtype(p.dtype, np.integer):
        raise ValueError("One integer parent index is required per node")
    if np.any((p < -1) | (p >= len(w))):
        raise ValueError("Parent index outside hierarchy")
    finished = set()
    for start in range(len(w)):
        node, trail = start, set()
        while node != -1 and node not in finished:
            if node in trail:
                raise ValueError("Hierarchy contains a cycle")
            trail.add(node)
            node = int(p[node])
        finished.update(trail)
    local = w.copy()
    children = np.flatnonzero(p >= 0)
    try:
        local[children] = np.linalg.solve(w[p[children]], w[children])
    except np.linalg.LinAlgError as exc:
        raise ValueError("A parent world matrix is singular") from exc
    return local


def shear_measure(matrices):
    """Maximum absolute dot product between normalized basis columns per node.

    Zero indicates orthogonal columns, including reflected TRS. It does not
    prove a sensible scale, orientation, hierarchy or physics configuration.
    """
    basis = _affine(matrices, "matrices")[:, :3, :3]
    lengths = np.linalg.norm(basis, axis=1)
    if np.any(lengths <= 1e-15):
        raise ValueError("A basis column has zero length")
    unit = basis / lengths[:, None, :]
    gram = np.swapaxes(unit, 1, 2) @ unit
    gram[:, np.arange(3), np.arange(3)] = 0
    return np.max(np.abs(gram), axis=(1, 2))


def skin_positions(points, weights, skin_matrices, *, max_influences=None):
    """Apply normalized linear skinning; matrices include bind-space mapping.

    points: (V,3), weights: (V,K), skin_matrices: (K,4,4).
    An optional influence limit validates strictly positive entries, without
    pruning or renormalizing. Does not model blend shapes or dual quaternions.
    """
    p, w = (np.asarray(v, dtype=np.float64) for v in (points, weights))
    m = _affine(skin_matrices, "skin_matrices")
    if p.ndim != 2 or p.shape[1] != 3 or not len(p):
        raise ValueError("Expected at least one 3D point")
    if w.shape != (len(p), len(m)):
        raise ValueError("Weight rows/columns must match points/bones")
    if not np.isfinite(p).all() or not np.isfinite(w).all():
        raise ValueError("Points and weights must be finite")
    if (w < 0).any() or not np.allclose(w.sum(axis=1), 1, atol=1e-7, rtol=0):
        raise ValueError("Weights must be nonnegative and normalized")
    if max_influences is not None:
        if (isinstance(max_influences, (bool, np.bool_))
                or not isinstance(max_influences, (int, np.integer))
                or max_influences < 1):
            raise ValueError("Influence limit must be a positive integer")
        if np.any(np.count_nonzero(w > 0, axis=1) > max_influences):
            raise ValueError("Influence limit exceeded")
    blended = np.einsum("vk,kij->vij", w, m)
    return np.einsum("vij,vj->vi", blended[:, :3, :3], p) + blended[:, :3, 3]


def compare_bindposes(points, weights, bone_world, reference, candidate, *,
                      units_to_mm, max_influences=None):
    """Measure a bind-matrix change in the actual weighted posed surface.

    reference/candidate are (K,4,4) inverse-bind matrices mapping input points
    to bone local space. Bone order and weights must be identical. Output is
    in the world space used by bone_world. Explicit units_to_mm prevents a
    silent unit assumption. This is NOT a collision or appearance verdict.
    """
    world = _affine(bone_world, "bone_world")
    ref, test = _affine(reference, "reference"), _affine(candidate, "candidate")
    if ref.shape != world.shape or test.shape != world.shape:
        raise ValueError("Bone and bind-matrix counts must match")
    if not np.isfinite(units_to_mm) or units_to_mm <= 0:
        raise ValueError("units_to_mm must be finite and positive")
    a = skin_positions(points, weights, world @ ref, max_influences=max_influences)
    b = skin_positions(points, weights, world @ test, max_influences=max_influences)
    delta = (b - a) * units_to_mm
    distance = np.linalg.norm(delta, axis=1)
    return {
        "delta_mm": delta,
        "distance_mm": distance,
        "max_mm": float(distance.max()),
        "rms_mm": float(np.sqrt(np.mean(distance ** 2))),
        "worst_vertex": int(distance.argmax()),
        "max_matrix_element_delta": float(np.abs(test - ref).max()),
    }
