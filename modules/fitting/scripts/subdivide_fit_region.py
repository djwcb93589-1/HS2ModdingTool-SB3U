"""Local Simple subdivision for meshes whose existing relative keys are identical.

Distinct morphs are rejected before mutation; they need a different interpolation
workflow. Copies mesh data for rollback and does not save from the helper.
"""

import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mesh_fit_common import coordinates, coordinate_hash, load_config, mesh_object, project_path


def subdivide_region(obj, vertex_indices, cuts=1):
    if (bpy.context.mode != "OBJECT" or obj.mode != "OBJECT" or obj.type != "MESH"
            or obj.data.users != 1 or obj.library or obj.data.library or obj.override_library):
        raise ValueError("Requires an editable single-user Object Mode mesh")
    indices = np.asarray(vertex_indices)
    if (indices.ndim != 1 or not len(indices) or indices.dtype.kind not in "iu"
            or indices.min() < 0 or indices.max() >= len(obj.data.vertices)
            or not isinstance(cuts, int) or cuts < 1):
        raise ValueError("Supply valid selected vertex indices and positive integer cuts")
    old_mesh = obj.data
    before = coordinates(old_mesh.vertices)
    keys = old_mesh.shape_keys
    if keys:
        if not keys.use_relative or keys.animation_data:
            raise ValueError("Absolute/animated keys require a separate interpolation workflow")
        if not all(np.array_equal(before, coordinates(k.data)) for k in keys.key_blocks):
            raise ValueError("Only identical keys with synchronized raw Basis are supported")
    values = [k.value for k in keys.key_blocks] if keys else []
    context = (bpy.context.view_layer.objects.active, list(bpy.context.selected_objects),
               obj.hide_get(), obj.hide_viewport, obj.active_shape_key_index,
               obj.show_only_shape_key, tuple(bpy.context.scene.tool_settings.mesh_select_mode))
    working = old_mesh.copy()
    obj.data = working
    try:
        if working.shape_keys:
            for key in working.shape_keys.key_blocks:
                key.value = 0
        obj.active_shape_key_index = 0
        obj.show_only_shape_key = False
        bpy.ops.object.select_all(action="DESELECT")
        obj.hide_viewport = False
        obj.hide_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.context.scene.tool_settings.mesh_select_mode = (True, False, False)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.object.mode_set(mode="OBJECT")
        for i in np.unique(indices):
            working.vertices[int(i)].select = True
        bpy.ops.object.mode_set(mode="EDIT")
        result = bpy.ops.mesh.subdivide(number_cuts=cuts, smoothness=0)
        bpy.ops.object.mode_set(mode="OBJECT")
        if result != {"FINISHED"} or len(working.vertices) == len(before):
            raise ValueError("Selection did not subdivide any edges; select a connected region")
        basis = coordinates(working.shape_keys.reference_key.data if working.shape_keys else working.vertices)
        if not np.allclose(basis[:len(before)], before, rtol=0, atol=1e-6):
            raise ValueError("Simple subdivision unexpectedly moved original vertices")
        if working.shape_keys:
            for key, value in zip(working.shape_keys.key_blocks, values):
                key.data.foreach_set("co", basis.ravel())
                key.value = value
        working.vertices.foreach_set("co", basis.ravel())
        working.update()
    except BaseException:
        if obj.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        obj.data = old_mesh
        bpy.data.meshes.remove(working)
        raise
    finally:
        active, selected, hidden, hidden_viewport, key_index, only_key, select_mode = context
        obj.active_shape_key_index, obj.show_only_shape_key = key_index, only_key
        bpy.ops.object.select_all(action="DESELECT")
        for item in selected:
            item.select_set(True)
        obj.hide_set(hidden)
        obj.hide_viewport = hidden_viewport
        bpy.context.view_layer.objects.active = active
        bpy.context.scene.tool_settings.mesh_select_mode = select_mode
    original_name = old_mesh.name
    bpy.data.meshes.remove(old_mesh)
    working.name = original_name
    return {"vertices_before": len(before), "vertices_after": len(working.vertices),
            "shape_keys": len(values), "selected_original_vertices": len(np.unique(indices)),
            "cuts": cuts, "interpolation": "Simple; identical keys explicitly synchronized"}


def main(argument):
    source, config = load_config(argument)
    output = project_path(source.parent, config["output_blend"], ".blend", new=True)
    report_path = project_path(source.parent, config["report"], ".json", new=True)
    obj = mesh_object(config["object"])
    if coordinate_hash(obj) != config["expected_basis_sha256"].lower():
        raise ValueError("Basis hash differs from the reviewed selection")
    report = subdivide_region(obj, config["vertex_indices"], config.get("cuts", 1))
    if bpy.ops.wm.save_as_mainfile(filepath=str(output)) != {"FINISHED"}:
        raise RuntimeError("Blender did not save the candidate")
    report_path.write_text(json.dumps({"input": str(source), "output": str(output), **report}, indent=2), encoding="utf-8")
    print(f"WROTE_SUBDIVIDED_CANDIDATE:{output}")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
