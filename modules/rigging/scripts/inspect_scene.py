"""Inspect selected Blender objects without modifying or saving the Blend file."""

import argparse
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import object_summary, open_blend, require_object, script_arguments, write_json


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Blend file to inspect")
    parser.add_argument(
        "--object",
        action="append",
        dest="objects",
        help="Object name to inspect; repeat for multiple objects. Defaults to all meshes and armatures.",
    )
    parser.add_argument("--output-json", help="Optional UTF-8 JSON report path")
    parser.add_argument(
        "--evaluated",
        action="store_true",
        help="Evaluate modifiers for Bounds. Slower; raw mesh Bounds are used by default.",
    )
    return parser.parse_args(script_arguments())


def main():
    args = parse_args()
    input_path = open_blend(args.input)
    if args.objects:
        objects = [require_object(name) for name in args.objects]
    else:
        objects = sorted(
            (obj for obj in bpy.data.objects if obj.type in {"MESH", "ARMATURE"}),
            key=lambda obj: obj.name.lower(),
        )
    write_json(
        {
            "input": str(input_path),
            "scene": bpy.context.scene.name,
            "objects": [object_summary(obj, evaluated_bounds=args.evaluated) for obj in objects],
        },
        args.output_json,
    )


if __name__ == "__main__":
    main()
