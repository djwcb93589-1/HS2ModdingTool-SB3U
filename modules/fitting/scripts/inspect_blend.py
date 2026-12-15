"""Read-only Blender scene inspection; writes its report beside the input .blend."""

import bpy
import json
import os
import sys
from pathlib import Path
from mesh_fit_common import project_path


def vector(value):
    return [round(float(component), 7) for component in value]


def matrix(value):
    return [[round(float(component), 7) for component in row] for row in value]


def bone_bounds(armature, posed=False, deform_only=False):
    points = []
    bones = armature.pose.bones if posed else armature.data.bones
    for bone in bones:
        data_bone = bone.bone if posed else bone
        if deform_only and not data_bone.use_deform:
            continue
        if posed:
            points.extend((bone.head, bone.tail))
        else:
            points.extend((bone.head_local, bone.tail_local))
    if not points:
        return None
    minimum = [min(point[axis] for point in points) for axis in range(3)]
    maximum = [max(point[axis] for point in points) for axis in range(3)]
    return {
        "min": vector(minimum),
        "max": vector(maximum),
        "size": vector([maximum[axis] - minimum[axis] for axis in range(3)]),
    }


def pose_is_non_identity(pose_bone, tolerance=1e-5):
    location_error = pose_bone.location.length
    if pose_bone.rotation_mode == "QUATERNION":
        rotation_error = pose_bone.rotation_quaternion.angle
    elif pose_bone.rotation_mode == "AXIS_ANGLE":
        rotation_error = abs(pose_bone.rotation_axis_angle[0])
    else:
        rotation_error = max(abs(value) for value in pose_bone.rotation_euler)
    scale_error = max(abs(value - 1.0) for value in pose_bone.scale)
    return max(location_error, rotation_error, scale_error) > tolerance


if not bpy.data.filepath:
    raise RuntimeError("The current Blender file has not been saved")

objects = list(bpy.context.scene.objects)
report = {
    "blend_file": bpy.data.filepath,
    "blender_version": bpy.app.version_string,
    "object_counts": {},
    "armatures": [],
    "skinned_meshes": [],
}

for obj in objects:
    report["object_counts"][obj.type] = report["object_counts"].get(obj.type, 0) + 1
    if obj.type == "ARMATURE":
        report["armatures"].append(
            {
                "name": obj.name,
                "parent": obj.parent.name if obj.parent else None,
                "hidden": obj.hide_get(),
                "matrix_world": matrix(obj.matrix_world),
                "world_scale": vector(obj.matrix_world.to_scale()),
                "bone_count": len(obj.data.bones),
                "deform_bone_count": sum(bone.use_deform for bone in obj.data.bones),
                "rest_bounds_all": bone_bounds(obj),
                "rest_bounds_deform": bone_bounds(obj, deform_only=True),
                "pose_bounds_all": bone_bounds(obj, posed=True),
                "pose_bounds_deform": bone_bounds(obj, posed=True, deform_only=True),
                "non_identity_pose_bones": [
                    bone.name for bone in obj.pose.bones if pose_is_non_identity(bone)
                ],
                "bones": [
                    {
                        "name": bone.name,
                        "parent": bone.parent.name if bone.parent else None,
                        "deform": bone.use_deform,
                        "head_local": vector(bone.head_local),
                        "tail_local": vector(bone.tail_local),
                    }
                    for bone in obj.data.bones
                ],
            }
        )
    elif obj.type == "MESH":
        armature_modifiers = [
            modifier.object.name
            for modifier in obj.modifiers
            if modifier.type == "ARMATURE" and modifier.object
        ]
        if armature_modifiers:
            report["skinned_meshes"].append(
                {
                    "name": obj.name,
                    "armatures": armature_modifiers,
                    "vertex_count": len(obj.data.vertices),
                    "shape_key_count": (
                        len(obj.data.shape_keys.key_blocks) if obj.data.shape_keys else 0
                    ),
                    "modifiers": [modifier.type for modifier in obj.modifiers],
                }
            )

arguments = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
default_name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] + "_inspection.json"
output_path = project_path(Path(bpy.data.filepath).resolve().parent,
                           arguments[0] if arguments else default_name, '.json', new=True)

with open(output_path, "w", encoding="utf-8") as handle:
    json.dump(report, handle, ensure_ascii=False, indent=2)

print(f"WROTE_INSPECTION:{output_path}")
