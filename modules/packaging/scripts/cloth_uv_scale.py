"""Estimate detail tiling from explicit world-space triangles and active UVs.

All spatial values must use the same unit. This does not classify cloth or
generate a mask; callers select the intended soft fabric triangles first.
"""
import numpy as np


def estimate_tiling(world_triangles, uv_triangles, cell_size, cells_per_tile=1):
    """Return area-weighted UV scales, tiling and stretch spread.

    cell_size is the desired physical width of one weave cell. cells_per_tile
    is a positive scalar or U/V pair describing the supplied detail texture.
    """
    xyz = np.asarray(world_triangles, dtype=float)
    uv = np.asarray(uv_triangles, dtype=float)
    cells = np.broadcast_to(np.asarray(cells_per_tile, dtype=float), (2,))
    if xyz.ndim != 3 or xyz.shape[1:] != (3, 3) or uv.shape != (len(xyz), 3, 2):
        raise ValueError('Expected matching N x 3 x 3 positions and N x 3 x 2 UVs')
    if not (np.isfinite(xyz).all() and np.isfinite(uv).all()):
        raise ValueError('Triangle data must be finite')
    if not np.isfinite(cell_size) or cell_size <= 0 or not np.isfinite(cells).all() or (cells <= 0).any():
        raise ValueError('Cell size and cells per tile must be finite and positive')
    du = uv[:, 1:] - uv[:, :1]
    dp = xyz[:, 1:] - xyz[:, :1]
    area = np.linalg.norm(np.cross(dp[:, 0], dp[:, 1]), axis=1) / 2
    det = np.abs(np.linalg.det(du))
    scale = np.linalg.norm(du[:, 0], axis=1) * np.linalg.norm(du[:, 1], axis=1)
    valid = (area > 0) & (det > np.maximum(scale * 1e-10, np.finfo(float).tiny))
    if not valid.any():
        raise ValueError('No nondegenerate surface and UV triangles')
    jac = np.linalg.solve(du[valid], dp[valid])
    per_uv = np.linalg.norm(jac, axis=2)
    weights = area[valid]

    def quantile(values, q):
        order = np.argsort(values)
        totals = np.cumsum(weights[order])
        index = min(np.searchsorted(totals, totals[-1] * q), len(order) - 1)
        return float(values[order[index]])

    median = np.array([quantile(per_uv[:, axis], .5) for axis in range(2)])
    return {
        'world_units_per_uv': median.tolist(),
        'tiling': (median / (cell_size * cells)).tolist(),
        'world_units_per_uv_p10_p90': [[quantile(per_uv[:, a], q) for q in (.1, .9)] for a in range(2)],
        'triangles_used': int(valid.sum()),
        'triangles_skipped': int((~valid).sum()),
    }
