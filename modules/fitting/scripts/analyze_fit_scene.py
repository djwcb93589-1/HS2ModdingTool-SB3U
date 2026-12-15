"""Inventory mesh objects and evaluated world bounds for rig-fitting work.

Usage:
  blender -b input.blend --python analyze_fit_scene.py -- output.json
"""

import bpy
import json
import os
import sys
from pathlib import Path
from mesh_fit_common import project_path
from mathutils import Vector


def rounded(values):
    return [round(float(value), 9) for value in values]


def evaluated_bounds(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    minimum = Vector((float("inf"),) * 3)
    maximum = Vector((float("-inf"),) * 3)
    coordinate_sum = Vector((0.0, 0.0, 0.0))
    try:
        for vertex in mesh.vertices:
            coordinate = evaluated.matrix_world @ vertex.co
            coordinate_sum += coordinate
            for axis in range(3):
                minimum[axis] = min(minimum[axis], coordinate[axis])
                maximum[axis] = max(maximum[axis], coordinate[axis])
        count = len(mesh.vertices)
        centroid = coordinate_sum / count if count else Vector((0.0, 0.0, 0.0))
        return {
            "evaluated_vertex_count": count,
            "minimum": rounded(minimum) if count else None,
            "maximum": rounded(maximum) if count else None,
            "size": rounded(maximum - minimum) if count else None,
            "centroid": rounded(centroid),
        }
    finally:
        evaluated.to_mesh_clear()


def custom_properties(block):
    result = {}
    for key in block.keys():
        if key == "_RNA_UI":
            continue
        value = block[key]
        if isinstance(value, (str, int, float, bool)) or value is None:
            result[key] = value
    return result


depsgraph = bpy.context.evaluated_depsgraph_get()
meshes = []
for obj in sorted((item for item in bpy.data.objects if item.type == "MESH"), key=lambda item: item.name):
    armatures = [
        modifier.object.name
        for modifier in obj.modifiers
        if modifier.type == "ARMATURE" and modifier.object is not None
    ]
    meshes.append(
        {
            "object": obj.name,
            "data": obj.data.name,
            "parent": obj.parent.name if obj.parent else None,
            "collections": sorted(collection.name for collection in obj.users_collection),
            "hidden_viewport": bool(obj.hide_viewport),
            "hidden_render": bool(obj.hide_render),
            "hidden_get": bool(obj.hide_get()),
            "base_vertex_count": len(obj.data.vertices),
            "shape_key_count": len(obj.data.shape_keys.key_blocks) if obj.data.shape_keys else 0,
            "armatures": armatures,
            "materials": [slot.material.name if slot.material else None for slot in obj.material_slots],
            "vertex_groups": [group.name for group in obj.vertex_groups],
            "bounds": evaluated_bounds(obj, depsgraph),
            "custom_properties": custom_properties(obj),
        }
    )

armatures = []
for obj in sorted((item for item in bpy.data.objects if item.type == "ARMATURE"), key=lambda item: item.name):
    armatures.append(
        {
            "object": obj.name,
            "data": obj.data.name,
            "parent": obj.parent.name if obj.parent else None,
            "bone_count": len(obj.data.bones),
            "matrix_world": [rounded(row) for row in obj.matrix_world],
            "custom_properties": custom_properties(obj),
        }
    )

args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
output = project_path(Path(bpy.data.filepath).resolve().parent,
                      args[0] if args else Path(bpy.data.filepath).stem + '_fit_scene.json', '.json', new=True)
with open(output, "w", encoding="utf-8") as handle:
    json.dump(
        {
            "blend_file": bpy.data.filepath,
            "blender_version": bpy.app.version_string,
            "mesh_count": len(meshes),
            "armature_count": len(armatures),
            "meshes": meshes,
            "armatures": armatures,
        },
        handle,
        ensure_ascii=False,
        indent=2,
    )
print(f"WROTE_FIT_SCENE:{output}")
