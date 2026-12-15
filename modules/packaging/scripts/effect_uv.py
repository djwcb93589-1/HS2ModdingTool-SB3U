"""Pure numeric diagnostics and conformal coordinates for one explicit UV chart.

Callers provide chart topology, pose-space positions, pins and orientation.
This module never welds vertices, edits an existing UV layer, selects a mask,
or changes a mesh. Diagnostics require NumPy; solving additionally uses SciPy.
"""
import warnings

import numpy as np


def _inputs(positions, triangles):
    p = np.asarray(positions, dtype=float)
    raw = np.asarray(triangles)
    if p.ndim != 2 or p.shape[1] != 3 or not len(p) or not np.isfinite(p).all():
        raise ValueError('Expected finite N x 3 positions')
    if raw.ndim != 2 or raw.shape[1] != 3 or not len(raw) or raw.dtype.kind not in 'iu':
        raise ValueError('Expected nonempty integer F x 3 triangles')
    t = raw.astype(np.int64)
    if (t < 0).any() or (t >= len(p)).any():
        raise ValueError('Triangle index outside positions')
    return p, t


def _uv(value, count):
    uv = np.asarray(value, dtype=float)
    if uv.shape != (count, 2) or not np.isfinite(uv).all():
        raise ValueError('Expected finite N x 2 UV coordinates')
    return uv


def _det(a, b):
    # NumPy versions differ in whether cross() accepts two-component vectors.
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def measure_distortion(positions, triangles, uv, *, reference_uv=None):
    """Return per-face shape distortion and orientation, including invalid faces.

    stretch_ratio is the ratio of Jacobian singular values (1 is conformal).
    axis_angle_degrees is the physical angle between increasing U and V.
    Fold flags compare against an explicit reference chart; without it a
    positive UV triangle is the expected orientation. Degenerate faces have
    NaN metrics and are counted separately, never silently accepted as good.
    Supply only the explicitly selected active triangles to limit the audit.
    """
    p, t = _inputs(positions, triangles)
    u = _uv(uv, len(p))
    dp = p[t[:, 1:]] - p[t[:, :1]]
    du = u[t[:, 1:]] - u[t[:, :1]]
    area2 = np.linalg.norm(np.cross(dp[:, 0], dp[:, 1]), axis=1)
    det = _det(du[:, 0], du[:, 1])
    eps = np.finfo(float).tiny
    bad_p = area2 <= np.maximum(np.linalg.norm(dp[:, 0], axis=1)
                              * np.linalg.norm(dp[:, 1], axis=1) * 1e-12, eps)
    bad_u = np.abs(det) <= np.maximum(np.linalg.norm(du[:, 0], axis=1)
                                   * np.linalg.norm(du[:, 1], axis=1) * 1e-12, eps)
    if reference_uv is None:
        sign = np.ones(len(t))
    else:
        ref = _uv(reference_uv, len(p))
        dr = ref[t[:, 1:]] - ref[t[:, :1]]
        rd = _det(dr[:, 0], dr[:, 1])
        scale = np.linalg.norm(dr[:, 0], axis=1) * np.linalg.norm(dr[:, 1], axis=1)
        if (np.abs(rd) <= np.maximum(scale * 1e-12, eps)).any():
            raise ValueError('Reference UV has degenerate triangles')
        sign = np.sign(rd)
    valid = ~(bad_p | bad_u)
    ratio = np.full(len(t), np.nan)
    angle = np.full(len(t), np.nan)
    if valid.any():
        jac = np.swapaxes(dp[valid], 1, 2) @ np.linalg.inv(np.swapaxes(du[valid], 1, 2))
        sv = np.linalg.svd(jac, compute_uv=False)
        ratio[valid] = sv[:, 0] / sv[:, 1]
        a, b = jac[:, :, 0], jac[:, :, 1]
        cosine = np.einsum('ij,ij->i', a, b) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
        angle[valid] = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
    folded = (~bad_u) & (det * sign < 0)
    return {'stretch_ratio': ratio, 'axis_angle_degrees': angle,
            'folded': folded, 'uv_degenerate': bad_u, 'surface_degenerate': bad_p,
            'summary': {'faces': len(t), 'valid_faces': int(valid.sum()),
                        'folded_faces': int(folded.sum()),
                        'uv_degenerate_faces': int(bad_u.sum()),
                        'surface_degenerate_faces': int(bad_p.sum())}}


def conformal_chart(positions, triangles, pin_indices, pin_uv, *, orientation=1):
    """Return candidate LSCM UVs for one connected, consistently wound chart.

    Exactly two distinct pins set translation, scale and rotation. Orientation
    must be +1 or -1, chosen from the intended source chart. Input topology must
    already split real UV seams and exclude unrelated layers; no automatic
    welding by UV or spatial distance is safe. Rejects degenerate, disconnected,
    closed/nonmanifold charts and any folded result. Conformality does not
    guarantee globally constant texel density or absence of distant UV overlaps;
    inspect the complete effect mask, all columns and the animated result.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import MatrixRankWarning, spsolve

    p, t = _inputs(positions, triangles)
    pins = np.asarray(pin_indices)
    target = _uv(pin_uv, 2)
    if orientation not in (-1, 1):
        raise ValueError('Orientation must be +1 or -1')
    if pins.shape != (2,) or pins.dtype.kind not in 'iu' or len(np.unique(pins)) != 2:
        raise ValueError('Two distinct integer pins required')
    if (pins < 0).any() or (pins >= len(p)).any() or np.linalg.norm(target[1] - target[0]) == 0:
        raise ValueError('Pins out of range or coincident in UV')
    if len(np.unique(t)) != len(p):
        raise ValueError('Chart contains unused vertices')
    edges = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    canonical, inverse, count = np.unique(np.sort(edges, axis=1), axis=0,
                                          return_inverse=True, return_counts=True)
    signs = np.where(edges[:, 0] < edges[:, 1], 1, -1)
    directions = np.bincount(inverse, weights=signs)
    if (count > 2).any() or ((count == 2) & (directions != 0)).any() or not (count == 1).any():
        raise ValueError('Chart must have a boundary and consistent manifold winding')
    n = len(p)
    graph = coo_matrix((np.ones(len(canonical)), (canonical[:, 0], canonical[:, 1])), shape=(n, n))
    if connected_components(graph, directed=False, return_labels=False) != 1:
        raise ValueError('Solve disconnected charts independently')
    a = p[t[:, 1]] - p[t[:, 0]]
    b = p[t[:, 2]] - p[t[:, 0]]
    length = np.linalg.norm(a, axis=1)
    area2 = np.linalg.norm(np.cross(a, b), axis=1)
    if (area2 <= np.maximum(length * np.linalg.norm(b, axis=1) * 1e-12, np.finfo(float).tiny)).any():
        raise ValueError('Degenerate surface triangle')
    x = np.einsum('ij,ij->i', a, b) / length
    y = area2 / length * orientation
    den = length * y
    f = len(t)
    gx = np.stack([-y, y, np.zeros(f)], axis=1) / den[:, None]
    gy = np.stack([x - length, -x, length], axis=1) / den[:, None]
    factor = np.sqrt(np.abs(den) / 2)
    gx *= factor[:, None]
    gy *= factor[:, None]
    rows, cols, values = [], [], []
    for offset, block, value in [(0, 0, gx), (0, n, -gy), (f, 0, gy), (f, n, gx)]:
        rows.append(np.repeat(np.arange(f) + offset, 3))
        cols.append((t + block).ravel())
        values.append(value.ravel())
    matrix = coo_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))), shape=(2*f, 2*n)).tocsr()
    fixed = np.r_[pins, pins + n]
    free = np.setdiff1d(np.arange(2*n), fixed)
    flat = np.zeros(2*n)
    flat[fixed] = np.r_[target[:, 0], target[:, 1]]
    rhs = -matrix[:, fixed] @ flat[fixed]
    system = matrix[:, free]
    with warnings.catch_warnings():
        warnings.simplefilter('error', MatrixRankWarning)
        try:
            flat[free] = spsolve((system.T @ system).tocsc(), system.T @ rhs)
        except MatrixRankWarning as exc:
            raise ValueError('Singular chart; inspect topology and pin selection') from exc
    uv = np.column_stack([flat[:n], flat[n:]])
    if not np.isfinite(uv).all():
        raise ValueError('Nonfinite conformal result')
    oriented = uv.copy()
    oriented[:, 1] *= orientation
    report = measure_distortion(p, t, oriented)['summary']
    if report['folded_faces'] or report['uv_degenerate_faces']:
        raise ValueError('Conformal result folds or collapses; change chart or constraints')
    return uv
