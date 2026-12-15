"""Read-only comparison of subdivision before and after linear blend skinning."""
import numpy as np


def subdivision_surface_error(triangle, weights, transforms, barycentrics):
    """Compare an original posed triangle with interpolated, newly skinned points.

    triangle: (3, 3) positions in a common bind space.
    weights: (3, K) normalized bone weights, after the intended influence limit.
    transforms: (K, 4, 4) affine skin matrices from that bind space to pose space.
    barycentrics: (N, 3) samples inside the original triangle.

    Positions and distances use the caller's units. This isolates the effect of
    interpolating both weights and coordinates; it is not a collision test and
    does not model dual quaternion skinning or corrective shapes. Inputs remain
    unchanged. Joint names, game coordinates and asset paths are not required.
    """
    p, w, m, b = (np.asarray(x, dtype=np.float64)
                  for x in (triangle, weights, transforms, barycentrics))
    if p.shape != (3, 3) or w.ndim != 2 or w.shape[0] != 3:
        raise ValueError("Expected three positions and three rows of weights")
    if not w.shape[1] or m.shape != (w.shape[1], 4, 4):
        raise ValueError("One 4x4 skin matrix is required per weight column")
    if b.ndim != 2 or b.shape[1] != 3 or len(b) == 0:
        raise ValueError("Expected at least one barycentric sample")
    if any(not np.isfinite(x).all() for x in (p, w, m, b)):
        raise ValueError("Inputs must be finite")
    for x in (w, b):
        if (x < 0).any() or not np.allclose(x.sum(axis=1), 1, atol=1e-7, rtol=0):
            raise ValueError("Weights and barycentrics must be nonnegative and normalized")
    if not np.allclose(m[:, 3, :], [0, 0, 0, 1], atol=1e-9, rtol=0):
        raise ValueError("Skin matrices must be affine")

    def skin(points, influence):
        blended = np.einsum("vk,kij->vij", influence, m)
        return np.einsum("vij,vj->vi", blended[:, :3, :3], points) + blended[:, :3, 3]

    original_surface = b @ skin(p, w)
    subdivided_surface = skin(b @ p, b @ w)
    delta = subdivided_surface - original_surface
    return {
        "original_surface": original_surface,
        "subdivided_surface": subdivided_surface,
        "delta": delta,
        "distance": np.linalg.norm(delta, axis=1),
    }
