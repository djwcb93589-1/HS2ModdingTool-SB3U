"""Shared helpers for the reusable Blender command-line tools."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def script_arguments():
    """Return arguments after Blender's conventional ``--`` separator."""
    if "--" not in sys.argv:
        return []
    return sys.argv[sys.argv.index("--") + 1 :]


def open_blend(path):
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Blend file not found: {resolved}")
    bpy.ops.wm.open_mainfile(filepath=str(resolved))
    return resolved


def require_object(name, object_type=None):
    obj = bpy.data.objects.get(name)
    if obj is None:
        available = ", ".join(sorted(item.name for item in bpy.data.objects)[:30])
        raise KeyError(f"Object not found: {name}. Available objects: {available}")
    if object_type and obj.type != object_type:
        raise TypeError(f"{name} is {obj.type}, expected {object_type}")
    return obj


def evaluated_world_vertices(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return [evaluated.matrix_world @ vertex.co.copy() for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def raw_world_vertices(obj):
    return [obj.matrix_world @ vertex.co.copy() for vertex in obj.data.vertices]


def vector_values(value, digits=6):
    return [round(float(component), digits) for component in value]


def bounds_from_points(points):
    if not points:
        return None
    low = Vector(tuple(min(point[index] for point in points) for index in range(3)))
    high = Vector(tuple(max(point[index] for point in points) for index in range(3)))
    return {
        "min": vector_values(low),
        "max": vector_values(high),
        "center": vector_values((low + high) * 0.5),
        "size": vector_values(high - low),
    }


def object_bounds(obj, evaluated=False):
    if obj.type != "MESH":
        return None
    points = evaluated_world_vertices(obj) if evaluated else raw_world_vertices(obj)
    return bounds_from_points(points)


def modifier_summary(obj):
    result = []
    fields = (
        "vertex_group",
        "wrap_method",
        "wrap_mode",
        "offset",
        "iterations",
        "use_only_smooth",
    )
    for modifier in obj.modifiers:
        item = {"name": modifier.name, "type": modifier.type}
        for field in fields:
            if not hasattr(modifier, field):
                continue
            value = getattr(modifier, field)
            item[field] = round(value, 6) if isinstance(value, float) else value
        for field in ("object", "target"):
            if hasattr(modifier, field):
                value = getattr(modifier, field)
                item[field] = value.name if value else None
        result.append(item)
    return result


def vertex_group_summary(obj):
    if obj.type != "MESH":
        return []
    weighted_counts = {group.index: 0 for group in obj.vertex_groups}
    for vertex in obj.data.vertices:
        for assignment in vertex.groups:
            if assignment.weight > 0:
                weighted_counts[assignment.group] = weighted_counts.get(assignment.group, 0) + 1
    return [
        {"name": group.name, "weighted_vertices": weighted_counts.get(group.index, 0)}
        for group in obj.vertex_groups
    ]


def object_summary(obj, evaluated_bounds=False):
    data = {
        "name": obj.name,
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "location": vector_values(obj.location),
        "rotation_euler": vector_values(obj.rotation_euler),
        "scale": vector_values(obj.scale),
        "modifiers": modifier_summary(obj),
    }
    if obj.type == "MESH":
        data.update(
            {
                "vertices": len(obj.data.vertices),
                "edges": len(obj.data.edges),
                "polygons": len(obj.data.polygons),
                "materials": [slot.material.name if slot.material else None for slot in obj.material_slots],
                "vertex_groups": vertex_group_summary(obj),
                "bounds": object_bounds(obj, evaluated=evaluated_bounds),
                "bounds_source": "evaluated" if evaluated_bounds else "raw",
            }
        )
    elif obj.type == "ARMATURE":
        data["bones"] = len(obj.data.bones)
    return data


def write_json(data, path=None):
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if path:
        destination = Path(path).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x", encoding="utf-8") as stream:
            stream.write(text + "\n")
        print(f"Wrote report: {destination}")
    else:
        print(text)
