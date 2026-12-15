"""Small Blender helpers; no project names, scene changes, or file writes on import."""

import hashlib
import json
import os
from pathlib import Path

import bpy
import numpy as np


def coordinates(points):
    values = np.empty(len(points) * 3, dtype=np.float32)
    points.foreach_get("co", values)
    return values.reshape(-1, 3)


def coordinate_hash(obj):
    """Hash the editable Basis (or mesh coordinates), including vertex order."""
    keys = obj.data.shape_keys
    points = keys.reference_key.data if keys else obj.data.vertices
    return hashlib.sha256(coordinates(points).astype("<f4").tobytes()).hexdigest()


def project_path(root, value, suffix=None, new=False):
    task = Path(os.environ.get('HS2MOD_TASK_ROOT', root)).resolve()
    work = Path(os.environ.get('HS2MOD_WORK_ROOT', root)).resolve()
    value = Path(value)
    # Explicit module paths use the original task root; plain names use this module.
    base = task if value.parts and value.parts[0] in ('_fitting', '_rigging', '_packaging') else work
    path = (base / value).resolve()
    if path == task or not path.is_relative_to(task):
        raise ValueError(f"File must remain in the original Blender project directory: {path}")
    if not root.resolve().is_relative_to(task):
        raise ValueError('The opened Blend is outside HS2MOD_TASK_ROOT')
    if suffix and path.suffix.lower() != suffix:
        raise ValueError(f"Expected {suffix}: {path}")
    if new and path.exists():
        raise FileExistsError(f"Choose a new output name: {path}")
    if new:
        if not path.is_relative_to(work):
            raise ValueError('New artifacts must remain in the module directory')
        path.parent.mkdir(parents=True, exist_ok=True)
    return path


def load_config(argument):
    if not bpy.data.filepath:
        raise ValueError("Open a saved input blend first")
    source = Path(bpy.data.filepath).resolve()
    path = project_path(source.parent, argument, ".json")
    return source, json.loads(path.read_text(encoding="utf-8-sig"))


def evaluated_surface(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        matrix = np.array(evaluated.matrix_world, dtype=np.float64)
        co = coordinates(mesh.vertices).astype(np.float64)
        co = co @ matrix[:3, :3].T + matrix[:3, 3]
        triangles = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=np.int32).reshape(-1, 3)
        # Include triangulation diagonals: an n-gon may intersect along one.
        edges = sorted({tuple(sorted((int(t[i]), int(t[(i + 1) % 3]))))
                        for t in triangles for i in range(3)})
        return co, triangles, np.array(edges, dtype=np.int32).reshape(-1, 2)
    finally:
        evaluated.to_mesh_clear()


def mesh_object(name):
    obj = bpy.context.view_layer.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise ValueError(f"Mesh absent from the current view layer: {name}")
    if obj.mode != "OBJECT":
        raise ValueError(f"Exit Edit/Sculpt Mode before running: {name}")
    return obj


def apply_displacement(obj, delta, space="LOCAL"):
    """Add a pre-modifier displacement to base vertices and every existing key.

    WORLD converts vectors through matrix_world, not through Armature/other
    modifiers. This preserves relative morph offsets, not collision clearance
    in all morphs/poses. Shared mesh data is rejected rather than detached.
    """
    if obj.type != "MESH" or obj.mode != "OBJECT" or obj.data.users != 1:
        raise ValueError("Requires an Object Mode mesh with single-user data")
    if obj.library or obj.data.library or obj.override_library:
        raise ValueError("Linked/overridden data requires a separate reviewed workflow")
    delta = np.asarray(delta, dtype=np.float64)
    if delta.shape != (len(obj.data.vertices), 3) or not np.isfinite(delta).all():
        raise ValueError("Displacement must contain one finite XYZ vector per vertex")
    if space == "WORLD":
        delta = delta @ np.linalg.inv(np.array(obj.matrix_world, dtype=np.float64)[:3, :3]).T
    elif space != "LOCAL":
        raise ValueError("space must be LOCAL or WORLD")
    keys = obj.data.shape_keys
    if keys and not keys.use_relative:
        raise ValueError("Absolute shape keys require a separate reviewed workflow")
    collections = [obj.data.vertices] + ([k.data for k in keys.key_blocks] if keys else [])
    # Validate and calculate every array before touching RNA data.
    results = [(coordinates(points).astype(np.float64) + delta).astype(np.float32)
               for points in collections]
    if not all(np.isfinite(result).all() for result in results):
        raise ValueError("Displacement overflows Blender's float coordinates")
    for points, result in zip(collections, results):
        points.foreach_set("co", result.ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    return {"changed_vertices": int(np.count_nonzero(np.any(delta != 0, axis=1))),
            "shape_keys": len(keys.key_blocks) if keys else 0,
            "max_local_displacement": float(np.linalg.norm(delta, axis=1).max(initial=0))}
