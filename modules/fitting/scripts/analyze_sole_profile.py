"""Analyze the evaluated lower profile of shoe meshes without changing the scene.

Usage:
  blender -b input.blend --python analyze_sole_profile.py -- config.json report.json

The config is task data and belongs in the module directory. Example:
{
  "length_axis": "Y",
  "vertical_axis": "Z",
  "bin_count": 16,
  "lower_percentile": 0.0,
  "meshes": [
    {"name": "left_shoe", "fit_vertex_indices": [10, 20, 30]},
    {"name": "right_shoe", "fit_vertex_indices": [11, 21, 31]}
  ]
}
"""

import bpy
import json
import math
import os
from pathlib import Path
from mesh_fit_common import project_path
import sys


AXES = {"X": 0, "Y": 1, "Z": 2}


def percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * fraction
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return float(ordered[lower])
    weight = position - lower
    return float(ordered[lower] * (1.0 - weight) + ordered[upper] * weight)


def evaluated_points(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def regression_slope(samples):
    if len(samples) < 2:
        return None
    mean_x = sum(item[0] for item in samples) / len(samples)
    mean_y = sum(item[1] for item in samples) / len(samples)
    denominator = sum((item[0] - mean_x) ** 2 for item in samples)
    if denominator == 0.0:
        return None
    return sum(
        (item[0] - mean_x) * (item[1] - mean_y) for item in samples
    ) / denominator


def checked_axis(config, key, default):
    name = str(config.get(key, default)).upper()
    if name not in AXES:
        raise RuntimeError(f"{key} must be X, Y, or Z; got {name}")
    return name, AXES[name]


args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if not args:
    raise RuntimeError("Missing config path after --")
input_dir = Path(bpy.data.filepath).resolve().parent
config_path = project_path(input_dir, args[0], '.json')
with open(config_path, "r", encoding="utf-8") as handle:
    config = json.load(handle)

output_path = project_path(input_dir, args[1] if len(args) > 1 else
                           Path(bpy.data.filepath).stem + '_sole_profile.json', '.json', new=True)

length_name, length_axis = checked_axis(config, "length_axis", "Y")
vertical_name, vertical_axis = checked_axis(config, "vertical_axis", "Z")
if length_axis == vertical_axis:
    raise RuntimeError("length_axis and vertical_axis must be different")
bin_count = int(config.get("bin_count", 16))
if bin_count < 2:
    raise RuntimeError("bin_count must be at least 2")
lower_fraction = float(config.get("lower_percentile", 0.0))
if not 0.0 <= lower_fraction <= 0.5:
    raise RuntimeError("lower_percentile must be between 0 and 0.5")

mesh_entries = config.get("meshes")
if not isinstance(mesh_entries, list) or not mesh_entries:
    raise RuntimeError("config.meshes must be a non-empty list")

depsgraph = bpy.context.evaluated_depsgraph_get()
reports = {}
for entry in mesh_entries:
    name = entry["name"] if isinstance(entry, dict) else str(entry)
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Missing mesh object: {name}")
    points = evaluated_points(obj, depsgraph)
    if not points:
        raise RuntimeError(f"Mesh has no evaluated vertices: {name}")

    length_min = min(point[length_axis] for point in points)
    length_max = max(point[length_axis] for point in points)
    width = length_max - length_min
    if width <= 0.0:
        raise RuntimeError(f"Mesh has no extent along {length_name}: {name}")

    bins = []
    for index in range(bin_count):
        low = length_min + width * index / bin_count
        high = length_min + width * (index + 1) / bin_count
        indices = [
            vertex_index
            for vertex_index, point in enumerate(points)
            if low <= point[length_axis] <= high
        ]
        if not indices:
            continue
        vertical_values = [points[vertex_index][vertical_axis] for vertex_index in indices]
        minimum_index = min(indices, key=lambda vertex_index: points[vertex_index][vertical_axis])
        bins.append(
            {
                "index": index,
                "length_low": round(low, 9),
                "length_high": round(high, 9),
                "length_center": round((low + high) * 0.5, 9),
                "vertex_count": len(indices),
                "minimum_vertex_index": minimum_index,
                "minimum_point_world": [round(float(value), 9) for value in points[minimum_index]],
                "lower_value": round(percentile(vertical_values, lower_fraction), 9),
            }
        )

    fit_range = entry.get("fit_length_range") if isinstance(entry, dict) else None
    fit_vertex_indices = entry.get("fit_vertex_indices") if isinstance(entry, dict) else None
    if fit_vertex_indices is not None:
        if fit_range is not None:
            raise RuntimeError(
                f"Use either fit_vertex_indices or fit_length_range for {name}, not both"
            )
        if len(fit_vertex_indices) < 2:
            raise RuntimeError(f"fit_vertex_indices needs at least two vertices for {name}")
        invalid = [
            index for index in fit_vertex_indices
            if not isinstance(index, int) or index < 0 or index >= len(points)
        ]
        if invalid:
            raise RuntimeError(f"Invalid fit_vertex_indices for {name}: {invalid}")
        samples = [
            (points[index][length_axis], points[index][vertical_axis])
            for index in fit_vertex_indices
        ]
        fit_source = "vertex_indices"
        selected_count = len(samples)
    else:
        if fit_range is None:
            selected = bins
        else:
            if len(fit_range) != 2 or float(fit_range[0]) >= float(fit_range[1]):
                raise RuntimeError(f"Invalid fit_length_range for {name}")
            selected = [
                row
                for row in bins
                if float(fit_range[0]) <= row["length_center"] <= float(fit_range[1])
            ]
        samples = [(row["length_center"], row["lower_value"]) for row in selected]
        fit_source = "bin_lower_profile"
        selected_count = len(selected)
    slope = regression_slope(samples)
    reports[name] = {
        "evaluated_vertex_count": len(points),
        "length_range": [round(length_min, 9), round(length_max, 9)],
        "vertical_range": [
            round(min(point[vertical_axis] for point in points), 9),
            round(max(point[vertical_axis] for point in points), 9),
        ],
        "fit_length_range": fit_range,
        "fit_vertex_indices": fit_vertex_indices,
        "fit_source": fit_source,
        "fit_sample_count": selected_count,
        "fit_samples": [
            [round(float(length), 9), round(float(vertical), 9)]
            for length, vertical in samples
        ],
        "slope_vertical_per_length": round(slope, 9) if slope is not None else None,
        "slope_angle_degrees": round(math.degrees(math.atan(slope)), 6) if slope is not None else None,
        "bins": bins,
    }

with open(output_path, "w", encoding="utf-8") as handle:
    json.dump(
        {
            "blend_file": os.path.abspath(bpy.data.filepath),
            "config_file": str(config_path),
            "blender_version": bpy.app.version_string,
            "length_axis": length_name,
            "vertical_axis": vertical_name,
            "bin_count": bin_count,
            "lower_percentile": lower_fraction,
            "meshes": reports,
        },
        handle,
        ensure_ascii=True,
        indent=2,
    )
print(f"WROTE_SOLE_PROFILE:{output_path}")
