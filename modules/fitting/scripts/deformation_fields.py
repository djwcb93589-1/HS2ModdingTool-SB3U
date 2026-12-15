"""Compact local corrections and custom-normal transport; no scene edits on import."""

import numpy as np


def _points(value):
    value = np.asarray(value, dtype=np.float64)
    if value.ndim != 2 or value.shape[1] != 3 or not np.isfinite(value).all():
        raise ValueError("Expected finite N x 3 coordinates")
    return value


def compact_box_displacement(points, *, support_min, plateau_min, plateau_max,
                             support_max, displacement, mirror_axis=None,
                             mirror_origin=0.):
    """Smooth displacement with exact zero outside a box and a constant core.

    Mirroring folds queries into the positive half-space and reflects the
    displacement component along that axis. The supplied box must lie strictly
    in that half-space; the seam itself is protected. Units follow the queries.
    """
    points = _points(points)
    bounds = np.asarray([support_min, plateau_min, plateau_max, support_max], dtype=float)
    delta = np.asarray(displacement, dtype=float)
    if (bounds.shape != (4, 3) or delta.shape != (3,)
            or not np.isfinite(bounds).all() or not np.isfinite(delta).all()
            or np.any(bounds[0] >= bounds[1]) or np.any(bounds[1] > bounds[2])
            or np.any(bounds[2] >= bounds[3])):
        raise ValueError("Require support_min < plateau_min <= plateau_max < support_max")
    query = points.copy()
    sign = np.ones(len(points))
    if mirror_axis is not None:
        if (not isinstance(mirror_axis, int) or mirror_axis not in (0, 1, 2)
                or not np.isfinite(mirror_origin) or bounds[0, mirror_axis] <= mirror_origin):
            raise ValueError("Mirror axis must be 0/1/2; support must be above the mirror plane")
        sign = np.sign(points[:, mirror_axis] - mirror_origin)
        query[:, mirror_axis] = mirror_origin + np.abs(points[:, mirror_axis] - mirror_origin)
    rise = np.clip((query - bounds[0]) / (bounds[1] - bounds[0]), 0, 1)
    fall = np.clip((bounds[3] - query) / (bounds[3] - bounds[2]), 0, 1)
    weight = np.prod(rise * rise * (3 - 2 * rise) * fall * fall * (3 - 2 * fall), axis=1)
    result = weight[:, None] * delta
    if mirror_axis is not None:
        result[:, mirror_axis] *= sign
    return result


def field_jacobian(points, field, *, step):
    """Central finite differences of a position-to-position field, in its units."""
    points = _points(points)
    if not np.isfinite(step) or step <= 0:
        raise ValueError("Choose a positive finite step relative to the model scale")
    columns = []
    for axis in np.eye(3):
        plus, minus = _points(field(points + axis * step)), _points(field(points - axis * step))
        if plus.shape != points.shape or minus.shape != points.shape:
            raise ValueError("Field must preserve query count")
        columns.append((plus - minus) / (2 * step))
    return np.stack(columns, axis=2)


def transport_normals(normals, jacobians, *, min_determinant=1e-8):
    """Inverse-transpose normal transport; preserve zero normals, reject folds."""
    normals = _points(normals)
    jacobians = np.asarray(jacobians, dtype=float)
    if (jacobians.shape != (len(normals), 3, 3) or not np.isfinite(jacobians).all()
            or not np.isfinite(min_determinant) or min_determinant <= 0
            or np.any(np.linalg.det(jacobians) <= min_determinant)):
        raise ValueError("Nonfinite, folded, or near-singular deformation")
    result = np.linalg.solve(jacobians.transpose(0, 2, 1), normals[:, :, None])[:, :, 0]
    length = np.linalg.norm(result, axis=1)
    return result / np.maximum(length[:, None], 1e-30)


def apply_mesh_field(obj, field, *, step, max_displacement, space="LOCAL",
                     evaluation_tolerance=1e-6):
    """Apply a reviewed local field, preserving morph offsets and custom normals.

    The Basis must equal raw mesh coordinates. Enabled modifiers must be neutral
    Armatures; evaluated coordinates must match the raw mesh in world space.
    Displacements are added equally to every relative key, preserving distinct
    morph offsets rather than flattening them. No rig, UV, weights or topology
    are edited. This does not guarantee clearance in other morphs or poses.
    """
    import bpy
    from mesh_fit_common import coordinates, evaluated_surface, apply_displacement

    if (obj.type != "MESH" or obj.mode != "OBJECT" or obj.data.users != 1
            or obj.library or obj.data.library or obj.override_library):
        raise ValueError("Requires an editable, single-user Object Mode mesh")
    if space not in ("LOCAL", "WORLD"):
        raise ValueError("space must be LOCAL or WORLD")
    if (not np.isfinite(max_displacement) or max_displacement <= 0
            or not np.isfinite(evaluation_tolerance) or evaluation_tolerance <= 0):
        raise ValueError("Positive finite displacement limit and tolerance required")
    if any(m.show_viewport and m.type != "ARMATURE" for m in obj.modifiers):
        raise ValueError("Enabled non-Armature modifiers require a separate reviewed workflow")
    keys = obj.data.shape_keys
    raw = coordinates(obj.data.vertices)
    if keys and (not keys.use_relative or not np.array_equal(raw, coordinates(keys.reference_key.data))):
        raise ValueError("Requires relative keys with raw Mesh synchronized to Basis")
    matrix = np.array(obj.matrix_world, dtype=float)
    world = raw.astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
    evaluated = evaluated_surface(obj, bpy.context.evaluated_depsgraph_get())[0]
    if evaluated.shape != world.shape or not np.allclose(evaluated, world, atol=evaluation_tolerance, rtol=0):
        raise ValueError("Active morph/pose deformation: do not use raw coordinates as evaluated geometry")
    source = world if space == "WORLD" else raw.astype(float)
    target = _points(field(source))
    if source.shape != target.shape:
        raise ValueError("Field must preserve vertex count")
    delta = target - source
    if np.linalg.norm(delta, axis=1).max(initial=0) > max_displacement:
        raise ValueError("Field exceeds the reviewed displacement budget")
    jac = field_jacobian(source, field, step=step)
    if np.any(np.linalg.det(jac) <= 1e-8):
        raise ValueError("Field folds or collapses geometry")
    old_normals = new_normals = None
    if obj.data.has_custom_normals:
        values = np.empty(len(obj.data.corner_normals) * 3, dtype=np.float32)
        obj.data.corner_normals.foreach_get("vector", values)
        old_normals = values.reshape(-1, 3)
        normals = old_normals.astype(float)
        if space == "WORLD":
            normals = normals @ np.linalg.inv(matrix[:3, :3])
        ids = np.array([loop.vertex_index for loop in obj.data.loops], dtype=int)
        new_normals = transport_normals(normals, jac[ids])
        if space == "WORLD":
            new_normals = new_normals @ matrix[:3, :3]
            new_normals /= np.maximum(np.linalg.norm(new_normals, axis=1)[:, None], 1e-30)
    blocks = [obj.data.vertices] + ([k.data for k in keys.key_blocks] if keys else [])
    originals = [coordinates(block) for block in blocks]
    try:
        report = apply_displacement(obj, delta, space)
        if new_normals is not None:
            obj.data.normals_split_custom_set(new_normals.tolist())
            obj.data.update()
    except BaseException:
        for block, original in zip(blocks, originals):
            block.foreach_set("co", original.ravel())
        obj.data.update()
        if old_normals is not None:
            obj.data.normals_split_custom_set(old_normals.tolist())
        bpy.context.view_layer.update()
        raise
    return {**report, "space": space, "custom_normals_transported": old_normals is not None,
            "min_jacobian_determinant": float(np.linalg.det(jac).min()) if len(jac) else 1.}
