"""Bake a reviewed armature pose into Rest Pose while preserving Shape Keys.

Usage:
  blender -b pose_candidate.blend --python bake_pose_to_rest_with_shape_keys.py -- config.json

The config belongs in the current module's work directory. Example:
{
  "armature": "target_armature",
  "output_blend": "target_rest.blend",
  "report": "target_rest_bake_report.json",
  "require_constraints_muted": true,
  "allow_non_armature_modifiers": false
}

This script refuses to overwrite existing files. Use the runner/launcher to
keep outputs in the module directory beside the original project.
"""

import bpy
from array import array
import json
import os
import sys
from mathutils import Matrix, Vector
from pathlib import Path
from mesh_fit_common import project_path


def rounded(value, digits=9):
    return [round(float(component), digits) for component in value]


def matrix_is_identity(value, tolerance=1e-5):
    identity = Matrix.Identity(4)
    return max(
        abs(value[row][column] - identity[row][column])
        for row in range(4)
        for column in range(4)
    ) <= tolerance


def skinned_meshes(armature, requested_names=None):
    available = [
        obj
        for obj in bpy.context.scene.objects
        if obj.type == "MESH"
        and any(mod.type == "ARMATURE" and mod.object == armature for mod in obj.modifiers)
    ]
    if requested_names is None:
        return sorted(available, key=lambda obj: obj.name)
    by_name = {obj.name: obj for obj in available}
    missing = [name for name in requested_names if name not in by_name]
    if missing:
        raise RuntimeError(f"Requested meshes are not skinned by {armature.name}: {missing}")
    return [by_name[name] for name in requested_names]


def evaluated_world_coordinates(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def coordinate_metrics(coordinates):
    coordinate_sum = Vector((0.0, 0.0, 0.0))
    square_sum = 0.0
    minimum = Vector((float("inf"),) * 3)
    maximum = Vector((float("-inf"),) * 3)
    for coordinate in coordinates:
        coordinate_sum += coordinate
        square_sum += coordinate.length_squared
        for axis in range(3):
            minimum[axis] = min(minimum[axis], coordinate[axis])
            maximum[axis] = max(maximum[axis], coordinate[axis])
    return {
        "vertex_count": len(coordinates),
        "coordinate_sum": rounded(coordinate_sum),
        "square_sum": round(float(square_sum), 9),
        "bounds_min": rounded(minimum),
        "bounds_max": rounded(maximum),
    }


def bake_deformation_into_shape_keys(obj, depsgraph, restore_pose):
    keys = obj.data.shape_keys
    if keys is None:
        restore_pose()
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            if len(mesh.vertices) != len(obj.data.vertices):
                raise RuntimeError(f"Evaluated vertex count changed for {obj.name}")
            for target_vertex, source_vertex in zip(obj.data.vertices, mesh.vertices):
                target_vertex.co = source_vertex.co
        finally:
            evaluated.to_mesh_clear()
        return 0

    original_active = obj.active_shape_key_index
    original_pin = obj.show_only_shape_key
    original_values = [block.value for block in keys.key_blocks]
    captured = []
    # Exact byte keys avoid repeated evaluation of identical imported morphs.
    # Only enable this optimization in the conservative modifier workflow.
    cache = {}
    cache_identical = all(mod.type == "ARMATURE" for mod in obj.modifiers) and not (
        keys.animation_data or obj.animation_data
    )
    try:
        for block in keys.key_blocks:
            block.value = 0.0
        obj.show_only_shape_key = True
        for index, block in enumerate(keys.key_blocks):
            raw = array("f", [0.0]) * (len(block.data) * 3)
            block.data.foreach_get("co", raw)
            signature = raw.tobytes()
            if cache_identical and signature in cache:
                captured.append(cache[signature])
                continue
            obj.active_shape_key_index = index
            restore_pose()
            bpy.context.view_layer.update()
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                if len(mesh.vertices) != len(block.data):
                    raise RuntimeError(f"Evaluated vertex count changed for {obj.name}:{block.name}")
                captured.append([vertex.co.copy() for vertex in mesh.vertices])
                if cache_identical:
                    cache[signature] = captured[-1]
            finally:
                evaluated.to_mesh_clear()
        for block, coordinates in zip(keys.key_blocks, captured):
            for point, coordinate in zip(block.data, coordinates):
                point.co = coordinate
        # Keep raw Edit Mode geometry consistent with the baked reference key.
        for vertex, point in zip(obj.data.vertices, keys.reference_key.data):
            vertex.co = point.co
        obj.data.update()
    finally:
        obj.active_shape_key_index = original_active
        obj.show_only_shape_key = original_pin
        for block, value in zip(keys.key_blocks, original_values):
            block.value = value
        bpy.context.view_layer.update()
    return len(keys.key_blocks)


args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if not args:
    raise RuntimeError("Missing config path after --")
source_path = bpy.data.filepath
source_dir = Path(source_path).resolve().parent
config_path = str(project_path(source_dir, args[0], '.json'))
with open(config_path, "r", encoding="utf-8") as handle:
    config = json.load(handle)

source_path = os.path.abspath(bpy.data.filepath)
if not bpy.data.filepath:
    raise RuntimeError("Open a saved pose candidate first")
output_path = str(project_path(source_dir, config['output_blend'], '.blend', new=True))
report_path = str(project_path(source_dir, config.get('report', Path(output_path).stem + '_bake_report.json'), '.json', new=True))

armature = bpy.data.objects.get(config["armature"])
if armature is None or armature.type != "ARMATURE":
    raise RuntimeError(f"Missing armature: {config['armature']}")

active_constraints = []
for pose_bone in armature.pose.bones:
    for constraint in pose_bone.constraints:
        if not constraint.mute:
            active_constraints.append(f"{pose_bone.name}:{constraint.name}")
if config.get("require_constraints_muted", True) and active_constraints:
    raise RuntimeError(
        "Active constraints found. Review/mute them in the pose candidate first: "
        + ", ".join(active_constraints[:20])
    )

meshes = skinned_meshes(armature, config.get("meshes"))
if not meshes:
    raise RuntimeError(f"No meshes are skinned by {armature.name}")
if {obj.name for obj in meshes} != {obj.name for obj in skinned_meshes(armature)}:
    raise RuntimeError("Rest Pose changes affect every skinned mesh; partial mesh lists are unsupported")
for obj in meshes:
    keys = obj.data.shape_keys
    if obj.data.users != 1 or not obj.data.vertices:
        raise RuntimeError(f"Requires a nonempty single-user mesh: {obj.name}")
    if keys and (not keys.use_relative or (keys.animation_data and keys.animation_data.drivers)):
        raise RuntimeError(f"Absolute/driven shape keys need a separate reviewed bake: {obj.name}")
    skin_modifiers = [mod for mod in obj.modifiers if mod.type == "ARMATURE" and mod.show_viewport]
    if len(skin_modifiers) != 1 or skin_modifiers[0].object != armature:
        raise RuntimeError(f"Requires exactly one enabled target Armature modifier: {obj.name}")
if not config.get("allow_non_armature_modifiers", False):
    unsupported = {
        obj.name: [modifier.name for modifier in obj.modifiers if modifier.type != "ARMATURE" and modifier.show_viewport]
        for obj in meshes
    }
    unsupported = {name: values for name, values in unsupported.items() if values}
    if unsupported:
        raise RuntimeError(
            "Active non-armature modifiers require explicit review; set "
            f"allow_non_armature_modifiers only after checking topology: {unsupported}"
        )

pose_basis = {
    bone.name: bone.matrix_basis.copy()
    for bone in armature.pose.bones
    if not matrix_is_identity(bone.matrix_basis)
}
if not pose_basis:
    raise RuntimeError("The armature has no non-identity Pose Basis to bake")


def restore_pose():
    for pose_bone in armature.pose.bones:
        pose_bone.matrix_basis = pose_basis.get(pose_bone.name, Matrix.Identity(4))
    bpy.context.view_layer.update()


restore_pose()
rest_heads_before = {
    bone.name: armature.matrix_world @ armature.pose.bones[bone.name].head
    for bone in armature.data.bones
}
depsgraph = bpy.context.evaluated_depsgraph_get()
geometry_before = {
    obj.name: evaluated_world_coordinates(obj, depsgraph) for obj in meshes
}
metrics_before = {
    name: coordinate_metrics(coordinates) for name, coordinates in geometry_before.items()
}

baked_shape_keys = {}
for mesh_obj in meshes:
    baked_shape_keys[mesh_obj.name] = bake_deformation_into_shape_keys(
        mesh_obj, depsgraph, restore_pose
    )

restore_pose()
if bpy.context.object and bpy.context.object.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.object.select_all(action="DESELECT")
armature.hide_set(False)
armature.hide_viewport = False
armature.select_set(True)
bpy.context.view_layer.objects.active = armature
# selected=False applies every bone. Bone.select is absent in Blender 5.2.
bpy.ops.object.mode_set(mode="POSE")
bpy.ops.pose.armature_apply(selected=False)
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.update()

remaining_basis = [
    bone.name for bone in armature.pose.bones if not matrix_is_identity(bone.matrix_basis)
]
if remaining_basis:
    raise RuntimeError("Pose Basis remained after Rest application: " + ", ".join(remaining_basis))

rest_head_errors = {}
for name, expected in rest_heads_before.items():
    actual = armature.matrix_world @ armature.data.bones[name].head_local
    rest_head_errors[name] = round((actual - expected).length * 1000.0, 7)

geometry_after = {
    obj.name: evaluated_world_coordinates(obj, depsgraph) for obj in meshes
}
metrics_after = {
    name: coordinate_metrics(coordinates) for name, coordinates in geometry_after.items()
}
geometry_errors = {}
for name, before_coordinates in geometry_before.items():
    after_coordinates = geometry_after[name]
    if len(before_coordinates) != len(after_coordinates):
        raise RuntimeError(f"Final vertex count changed for {name}")
    distances = [
        (before - after).length for before, after in zip(before_coordinates, after_coordinates)
    ]
    geometry_errors[name] = {
        "mean_mm": round(sum(distances) / len(distances) * 1000.0, 9),
        "max_mm": round(max(distances) * 1000.0, 9),
    }

armature["pose_baked_to_rest"] = True
report = {
    "input": source_path,
    "output": output_path,
    "config": config_path,
    "blender_version": bpy.app.version_string,
    "armature": armature.name,
    "control_pose_bone_count": len(pose_basis),
    "active_constraints": active_constraints,
    "mesh_count": len(meshes),
    "baked_shape_keys": baked_shape_keys,
    "remaining_non_identity_pose_basis": remaining_basis,
    "maximum_rest_head_error_mm": max(rest_head_errors.values(), default=0.0),
    "rest_head_error_mm": rest_head_errors,
    "geometry_preservation_error": geometry_errors,
    "metrics_before": metrics_before,
    "metrics_after": metrics_after,
}
with open(report_path, "w", encoding="utf-8") as handle:
    json.dump(report, handle, ensure_ascii=True, indent=2)
bpy.ops.wm.save_as_mainfile(filepath=output_path, check_existing=False)
print(f"WROTE_REST_POSE_BLEND:{output_path}")
print(f"WROTE_REST_POSE_REPORT:{report_path}")
