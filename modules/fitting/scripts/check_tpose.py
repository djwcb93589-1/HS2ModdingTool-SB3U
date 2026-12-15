"""Check the common MMD arm chains and write a module-local JSON report."""

import bpy
import json
import os
import sys
from pathlib import Path
from mesh_fit_common import project_path


CHAINS = {
    "R": ("肩.R", "腕.R", "ひじ.R", "手首.R"),
    "L": ("肩.L", "腕.L", "ひじ.L", "手首.L"),
}


def vector(value):
    return [round(float(component), 8) for component in value]


arguments = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if not arguments:
    raise RuntimeError("Usage: check_tpose.py <armature-name> [output-json]")

armature = bpy.data.objects.get(arguments[0])
if armature is None or armature.type != "ARMATURE":
    raise RuntimeError(f"Armature not found: {arguments[0]}")

report = {
    "blend_file": bpy.data.filepath,
    "armature": armature.name,
    "world_scale": vector(armature.matrix_world.to_scale()),
    "chains": {},
    "missing_bones": [],
}

for side, names in CHAINS.items():
    rows = []
    for name in names:
        pose_bone = armature.pose.bones.get(name)
        if pose_bone is None:
            report["missing_bones"].append(name)
            continue
        head = armature.matrix_world @ pose_bone.head
        tail = armature.matrix_world @ pose_bone.tail
        delta = tail - head
        rows.append(
            {
                "name": name,
                "head_world": vector(head),
                "tail_world": vector(tail),
                "delta_world": vector(delta),
                "off_axis_error": round((delta.y * delta.y + delta.z * delta.z) ** 0.5, 9),
            }
        )
    report["chains"][side] = rows

default_name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] + "_tpose_check.json"
output_path = project_path(Path(bpy.data.filepath).resolve().parent,
                           arguments[1] if len(arguments) > 1 else default_name, '.json', new=True)

with open(output_path, "w", encoding="utf-8") as handle:
    json.dump(report, handle, ensure_ascii=False, indent=2)

print(f"WROTE_TPOSE_CHECK:{output_path}")
