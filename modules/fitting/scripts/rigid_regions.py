"""Rigid/similarity alignment of explicitly corresponding points (no scene edits).

Use a real source mesh and a reviewed vertex correspondence. A connected island
is not automatically a rigid part: a cloth panel and its trim may share edges.
"""

import numpy as np


def _correspondence(source, target, weights):
    source = np.asarray(source, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    if source.ndim != 2 or source.shape[1:] != (3,) or target.shape != source.shape:
        raise ValueError("Expected matching N x 3 point arrays")
    if len(source) < 3 or not np.isfinite(source).all() or not np.isfinite(target).all():
        raise ValueError("Need at least three finite corresponding points")
    w = np.ones(len(source)) if weights is None else np.asarray(weights, dtype=float)
    if w.shape != (len(source),) or not np.isfinite(w).all() or (w < 0).any() or w.sum() <= 0:
        raise ValueError("Weights must be finite, nonnegative, and have a positive sum")
    return source, target, w / w.sum()


def _rotation_scale(x, y, w, allow_uniform_scale):
    if min(np.linalg.matrix_rank(x * np.sqrt(w[:, None])),
           np.linalg.matrix_rank(y * np.sqrt(w[:, None]))) < 2:
        raise ValueError("Landmarks do not determine a rigid orientation")
    u, singular, vt = np.linalg.svd((x * w[:, None]).T @ y)
    handedness = np.ones(3)
    handedness[-1] = 1 if np.linalg.det(vt.T @ u.T) > 0 else -1
    rotation = (vt.T * handedness) @ u.T
    scale = float((singular * handedness).sum() / np.sum(w[:, None] * x * x)) if allow_uniform_scale else 1.0
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Degenerate similarity scale")
    return rotation, scale


def _aligned_report(source, target, w, rotation, scale, translation):
    aligned = scale * source @ rotation.T + translation
    errors = np.linalg.norm(aligned - target, axis=1)
    return aligned, {"rotation": rotation, "translation": translation,
                     "scale": scale, "rms": float(np.sqrt(np.sum(w * errors**2))),
                     "max_error": float(errors.max())}


def align_region(source, target, weights=None, allow_uniform_scale=False):
    """Return aligned points and a proper similarity transform, never a reflection.

    Both arrays must use the same coordinate space and point order. The result
    minimizes weighted squared distances; it does not guarantee clearance.
    Collinear or collapsed landmarks are rejected because their roll is unknown.
    """
    source, target, w = _correspondence(source, target, weights)
    a = np.sum(source * w[:, None], axis=0)
    b = np.sum(target * w[:, None], axis=0)
    rotation, scale = _rotation_scale(source - a, target - b, w, allow_uniform_scale)
    translation = b - scale * (rotation @ a)
    return _aligned_report(source, target, w, rotation, scale, translation)


def align_region_at_anchor(source, target, *, source_anchor, target_anchor,
                           weights=None, allow_uniform_scale=False):
    """Fit a complete rigid part while fixing its reviewed attachment point.

    Anchors are coordinates in the same space as the point arrays. They may be
    outside the fitted sample. Rotation and optional uniform scale minimize the
    residual around this fixed anchor, not around the sample centroid. This
    keeps one attachment exact; it cannot keep several inconsistent attachments
    or repair cloth, intersections, normals, weights, or a wrong correspondence.
    """
    source, target, w = _correspondence(source, target, weights)
    anchors = np.asarray([source_anchor, target_anchor], dtype=float)
    if anchors.shape != (2, 3) or not np.isfinite(anchors).all():
        raise ValueError("Anchors must be two finite 3D coordinates")
    a, b = anchors
    rotation, scale = _rotation_scale(source - a, target - b, w, allow_uniform_scale)
    translation = b - scale * (rotation @ a)
    aligned, report = _aligned_report(source, target, w, rotation, scale, translation)
    report["anchor_error"] = float(np.linalg.norm(scale * (rotation @ a) + translation - b))
    return aligned, report


def replace_region(current, indices, aligned):
    """Copy a reviewed rigid result into a copy, retaining outside bytes exactly."""
    current = np.asarray(current)
    indices = np.asarray(indices)
    aligned = np.asarray(aligned)
    if current.ndim != 2 or current.shape[1:] != (3,) or not np.issubdtype(current.dtype, np.floating):
        raise ValueError("Current coordinates must be a floating N x 3 array")
    if indices.ndim != 1 or not np.issubdtype(indices.dtype, np.integer):
        raise ValueError("Indices must be a one-dimensional integer array")
    if len(np.unique(indices)) != len(indices) or (indices < 0).any() or (indices >= len(current)).any():
        raise ValueError("Indices must be distinct and within the mesh")
    if aligned.shape != (len(indices), 3) or not np.isfinite(aligned).all():
        raise ValueError("Aligned coordinates must match the selected region")
    result = current.copy()
    result[indices] = aligned
    return result
