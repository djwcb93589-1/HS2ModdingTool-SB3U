r"""Export explicit mesh allowlists and their configured roots to separate FBX files.

Run with Blender, for example:

    blender.exe --background current.blend --python export_fbx_groups.py -- \
      --config export_groups.json --output-dir .\fbx

All model-specific names live in the JSON file, not in this reusable script.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import bpy


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="JSON export-group definition")
    parser.add_argument("--output-dir", required=True, help="Directory that receives FBX files")
    parser.add_argument("--input", help="Optional Blend to open before exporting")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing existing FBX files")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])


def load_groups(config_path: Path) -> list[dict]:
    with config_path.open("r", encoding="utf-8-sig") as stream:
        document = json.load(stream)
    groups = document.get("groups") if isinstance(document, dict) else None
    if not isinstance(groups, list) or not groups:
        raise ValueError("Config must contain a non-empty 'groups' array")

    seen_files: set[str] = set()
    for index, group in enumerate(groups):
        if not isinstance(group, dict):
            raise ValueError(f"groups[{index}] must be an object")
        filename = group.get("filename")
        if not isinstance(filename, str) or not filename.lower().endswith(".fbx"):
            raise ValueError(f"groups[{index}].filename must end in .fbx")
        if Path(filename).name != filename or ":" in filename:
            raise ValueError(f"groups[{index}].filename cannot contain a directory")
        if filename.casefold() in seen_files:
            raise ValueError(f"Duplicate output filename: {filename}")
        seen_files.add(filename.casefold())
        for field in ("roots", "meshes"):
            names = group.get(field)
            if not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() for n in names):
                raise ValueError(f"groups[{index}].{field} must list the object names to export")
    return groups


def require_objects(names: list[str], label: str) -> list[bpy.types.Object]:
    missing = [name for name in names if bpy.data.objects.get(name) is None]
    if missing:
        raise RuntimeError(f"Missing {label}: {', '.join(missing)}")
    return [bpy.data.objects[name] for name in names]


def choose_objects(group: dict) -> tuple[list[bpy.types.Object], bpy.types.Object]:
    roots = require_objects(group["roots"], "root objects")
    selected = set(require_objects(group["meshes"], "mesh objects"))
    wrong_type = sorted(obj.name for obj in selected if obj.type != "MESH")
    if wrong_type:
        raise RuntimeError(f"Configured mesh objects are not meshes: {', '.join(wrong_type)}")

    # A grouping Empty may also contain the reference body. Only meshes listed
    # explicitly belong in the FBX, independently of the grouping hierarchy.
    for root in roots:
        if root.type == "MESH" and root not in selected:
            raise ValueError(f"Mesh root must also be listed in meshes: {root.name}")
        if root.type not in {"ARMATURE", "EMPTY", "MESH"}:
            raise ValueError(f"Unsupported root object type: {root.name}")
        selected.add(root)
        types = {"EMPTY"} if root.type == "ARMATURE" else {"ARMATURE", "EMPTY"}
        selected.update(obj for obj in root.children_recursive if obj.type in types)

    exportable = sorted(selected, key=lambda obj: obj.name.casefold())
    active = next((obj for obj in roots if obj.type == "ARMATURE"), roots[0])
    return exportable, active


def export_group(group: dict, output_dir: Path, overwrite: bool) -> None:
    output_path = output_dir / group["filename"]
    if output_path.exists() and not overwrite:
        raise FileExistsError(f"Output exists; pass --overwrite to replace it: {output_path}")

    objects, active = choose_objects(group)
    if bpy.context.mode != "OBJECT":
        raise RuntimeError("Save the export copy in Object Mode before exporting")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = active
    unexpected = set(bpy.context.selected_objects).symmetric_difference(objects)
    if unexpected:
        raise RuntimeError("FBX selection differs from the export group: " +
                           ", ".join(sorted(obj.name for obj in unexpected)))
    result = bpy.ops.export_scene.fbx(
        filepath=os.fspath(output_path),
        use_selection=True,
        object_types={"MESH", "ARMATURE", "EMPTY"},
        apply_unit_scale=False,
        apply_scale_options="FBX_SCALE_ALL",
        global_scale=1.0,
        bake_space_transform=False,
        use_mesh_modifiers=True,
        mesh_smooth_type="FACE",
        use_custom_props=False,
        path_mode="STRIP",
        add_leaf_bones=False,
        primary_bone_axis="Y",
        secondary_bone_axis="X",
        armature_nodetype="NULL",
        bake_anim=False,
    )
    if "FINISHED" not in result:
        raise RuntimeError(f"FBX export failed for {group['filename']}: {sorted(result)}")
    print("EXPORTED", output_path, "objects=", [obj.name for obj in objects])


def main() -> None:
    args = arguments()
    if args.input:
        bpy.ops.wm.open_mainfile(filepath=os.fspath(Path(args.input).resolve()))
    config_path = Path(args.config).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    for group in load_groups(config_path):
        export_group(group, output_dir, args.overwrite)


if __name__ == "__main__":
    main()
