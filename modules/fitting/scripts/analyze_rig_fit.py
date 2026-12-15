"""Analyze mesh-to-rig fitting from inside Blender without changing the scene.

Usage:
  blender file.blend --background --python analyze_rig_fit.py -- config.json report.json

The JSON config names the reference/target armatures and meshes.  The report is
ASCII-safe JSON so unusual MMD bone names survive shell and locale boundaries.
"""

import bpy
import json
import math
import sys
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def rounded_vector(value, digits=9):
    return [round(float(component), digits) for component in value]


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return float(ordered[lower])
    weight = position - lower
    return float(ordered[lower] * (1.0 - weight) + ordered[upper] * weight)


def coordinate_stats(points):
    if not points:
        return None
    result = {"count": len(points)}
    for axis, label in enumerate("xyz"):
        values = [point[axis] for point in points]
        result[label] = {
            "min": round(min(values), 9),
            "p05": round(percentile(values, 0.05), 9),
            "p25": round(percentile(values, 0.25), 9),
            "median": round(percentile(values, 0.50), 9),
            "p75": round(percentile(values, 0.75), 9),
            "p95": round(percentile(values, 0.95), 9),
            "max": round(max(values), 9),
        }
    return result


def evaluated_world_geometry(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
        polygons = [tuple(vertex_index for vertex_index in polygon.vertices) for polygon in mesh.polygons]
        return points, polygons
    finally:
        evaluated.to_mesh_clear()


def bone_report(armature):
    result = []
    for bone in armature.data.bones:
        pose_bone = armature.pose.bones.get(bone.name)
        item = {
            "name": bone.name,
            "parent": bone.parent.name if bone.parent else None,
            "deform": bool(bone.use_deform),
            "connected": bool(bone.use_connect),
            "rest_head_world": rounded_vector(armature.matrix_world @ bone.head_local),
            "rest_tail_world": rounded_vector(armature.matrix_world @ bone.tail_local),
        }
        if pose_bone is not None:
            item["pose_head_world"] = rounded_vector(armature.matrix_world @ pose_bone.head)
            item["pose_tail_world"] = rounded_vector(armature.matrix_world @ pose_bone.tail)
            item["constraints"] = [
                {
                    "name": constraint.name,
                    "type": constraint.type,
                    "mute": bool(constraint.mute),
                    "influence": round(float(constraint.influence), 6),
                }
                for constraint in pose_bone.constraints
            ]
        result.append(item)
    return result


def weighted_group_report(obj, evaluated_points):
    accumulators = {}
    for vertex, point in zip(obj.data.vertices, evaluated_points):
        for membership in vertex.groups:
            if membership.weight <= 0.0:
                continue
            accumulator = accumulators.setdefault(
                membership.group,
                {
                    "count": 0,
                    "weight_sum": 0.0,
                    "weighted_sum": Vector((0.0, 0.0, 0.0)),
                    "minimum": Vector((float("inf"),) * 3),
                    "maximum": Vector((float("-inf"),) * 3),
                    "max_weight": 0.0,
                },
            )
            accumulator["count"] += 1
            accumulator["weight_sum"] += membership.weight
            accumulator["weighted_sum"] += point * membership.weight
            accumulator["max_weight"] = max(accumulator["max_weight"], membership.weight)
            for axis in range(3):
                accumulator["minimum"][axis] = min(accumulator["minimum"][axis], point[axis])
                accumulator["maximum"][axis] = max(accumulator["maximum"][axis], point[axis])

    result = []
    for group_index, accumulator in accumulators.items():
        group = obj.vertex_groups[group_index]
        centroid = accumulator["weighted_sum"] / accumulator["weight_sum"]
        result.append(
            {
                "name": group.name,
                "index": group_index,
                "vertex_count": accumulator["count"],
                "weight_sum": round(accumulator["weight_sum"], 6),
                "max_weight": round(accumulator["max_weight"], 6),
                "weighted_centroid_world": rounded_vector(centroid),
                "bounds_min_world": rounded_vector(accumulator["minimum"]),
                "bounds_max_world": rounded_vector(accumulator["maximum"]),
            }
        )
    result.sort(key=lambda item: (-item["weight_sum"], item["name"]))
    return result


def nearest_distance_report(points, bvh):
    distances = []
    for point in points:
        nearest = bvh.find_nearest(point)
        if nearest is not None:
            distances.append(float(nearest[3]))
    if not distances:
        return None
    return {
        "count": len(distances),
        "mean_mm": round(sum(distances) / len(distances) * 1000.0, 6),
        "median_mm": round(percentile(distances, 0.50) * 1000.0, 6),
        "p90_mm": round(percentile(distances, 0.90) * 1000.0, 6),
        "p95_mm": round(percentile(distances, 0.95) * 1000.0, 6),
        "max_mm": round(max(distances) * 1000.0, 6),
    }


def mirror_pair_report(left_points, right_points):
    tree = KDTree(len(right_points))
    for index, point in enumerate(right_points):
        tree.insert(point, index)
    tree.balance()
    distances = []
    for point in left_points:
        mirrored = Vector((-point.x, point.y, point.z))
        _coordinate, _index, distance = tree.find(mirrored)
        distances.append(float(distance))
    reverse_tree = KDTree(len(left_points))
    for index, point in enumerate(left_points):
        reverse_tree.insert(Vector((-point.x, point.y, point.z)), index)
    reverse_tree.balance()
    for point in right_points:
        _coordinate, _index, distance = reverse_tree.find(point)
        distances.append(float(distance))
    return {
        "sample_count": len(distances),
        "mean_mm": round(sum(distances) / len(distances) * 1000.0, 6),
        "p95_mm": round(percentile(distances, 0.95) * 1000.0, 6),
        "max_mm": round(max(distances) * 1000.0, 6),
    }


args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if len(args) != 2:
    raise RuntimeError("Expected config.json and report.json after --")
from mesh_fit_common import project_path
source_dir = Path(bpy.data.filepath).resolve().parent
config_path = project_path(source_dir, args[0], '.json')
report_path = project_path(source_dir, args[1], '.json', new=True)
config = json.loads(config_path.read_text(encoding="utf-8"))

reference_armature = bpy.data.objects.get(config["reference_armature"])
target_armature = bpy.data.objects.get(config["target_armature"])
reference_mesh = bpy.data.objects.get(config["reference_mesh"])
if reference_armature is None or reference_armature.type != "ARMATURE":
    raise RuntimeError("Reference armature is missing")
if target_armature is None or target_armature.type != "ARMATURE":
    raise RuntimeError("Target armature is missing")
if reference_mesh is None or reference_mesh.type != "MESH":
    raise RuntimeError("Reference mesh is missing")

depsgraph = bpy.context.evaluated_depsgraph_get()
bpy.context.view_layer.update()
geometry = {}
mesh_names = [config["reference_mesh"]] + config["target_meshes"]
for name in mesh_names:
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Configured mesh is missing: {name}")
    points, polygons = evaluated_world_geometry(obj, depsgraph)
    geometry[name] = {"points": points, "polygons": polygons}

reference_geometry = geometry[config["reference_mesh"]]
reference_bvh = BVHTree.FromPolygons(
    reference_geometry["points"], reference_geometry["polygons"], all_triangles=False
)

mesh_reports = {}
for name in mesh_names:
    obj = bpy.data.objects[name]
    points = geometry[name]["points"]
    mesh_reports[name] = {
        "vertex_count": len(points),
        "bounds": coordinate_stats(points),
        "active_vertex_groups": weighted_group_report(obj, points),
    }
    if name != config["reference_mesh"]:
        mesh_reports[name]["distance_to_reference_surface"] = nearest_distance_report(
            points, reference_bvh
        )

sections = {}
for section in config.get("sections", []):
    center = float(section["z"])
    half_width = float(section.get("half_width", 0.001))
    section_meshes = section.get("meshes", mesh_names)
    sections[section["name"]] = {
        "z": center,
        "half_width": half_width,
        "meshes": {
            name: coordinate_stats(
                [point for point in geometry[name]["points"] if abs(point.z - center) <= half_width]
            )
            for name in section_meshes
        },
    }

bone_pairs = []
for pair in config.get("bone_pairs", []):
    target_bone = target_armature.data.bones.get(pair["target"])
    reference_bone = reference_armature.data.bones.get(pair["reference"])
    item = dict(pair)
    if target_bone is None or reference_bone is None:
        item["missing"] = True
    else:
        target_point = target_armature.matrix_world @ target_bone.head_local
        reference_point = reference_armature.matrix_world @ reference_bone.head_local
        item["target_head_world"] = rounded_vector(target_point)
        item["reference_head_world"] = rounded_vector(reference_point)
        item["delta_world_mm"] = rounded_vector((target_point - reference_point) * 1000.0, 6)
        item["distance_mm"] = round((target_point - reference_point).length * 1000.0, 6)
    bone_pairs.append(item)

mirror_pairs = {}
for pair in config.get("mirror_mesh_pairs", []):
    mirror_pairs[pair["name"]] = mirror_pair_report(
        geometry[pair["left"]]["points"], geometry[pair["right"]]["points"]
    )

report = {
    "blend_file": bpy.data.filepath,
    "blender_version": bpy.app.version_string,
    "config_file": str(config_path),
    "armatures": {
        reference_armature.name: bone_report(reference_armature),
        target_armature.name: bone_report(target_armature),
    },
    "bone_pairs": bone_pairs,
    "meshes": mesh_reports,
    "sections": sections,
    "mirror_mesh_pairs": mirror_pairs,
}
report_path.write_text(
    json.dumps(report, ensure_ascii=True, indent=2), encoding="utf-8"
)
print(f"RIG_FIT_REPORT={report_path}")
