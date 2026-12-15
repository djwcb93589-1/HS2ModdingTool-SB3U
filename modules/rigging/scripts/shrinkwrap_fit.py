"""Create an output-only, configurable Shrinkwrap/Corrective Smooth fitting trial."""

import argparse
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import object_bounds, open_blend, require_object, script_arguments, write_json


MODIFIER_PREFIX = "Codex Fit"


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True, help="Must differ from input")
    parser.add_argument("--body", required=True, help="Shrinkwrap target mesh")
    parser.add_argument("--garment", required=True, help="Mesh to fit")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--vertex-group", help="Only fit vertices in this existing group")
    target.add_argument("--whole-mesh", action="store_true", help="Explicitly fit every garment vertex")
    parser.add_argument("--offset", type=float, default=0.005)
    parser.add_argument(
        "--wrap-mode",
        choices=("ON_SURFACE", "OUTSIDE", "ABOVE_SURFACE", "INSIDE"),
        default="OUTSIDE",
    )
    parser.add_argument("--corrective-iterations", type=int, default=10)
    parser.add_argument("--only-smooth", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Apply both modifiers before saving")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--report-json")
    return parser.parse_args(script_arguments())


def apply_modifier(obj, modifier):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def main():
    args = parse_args()
    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    if output_path.exists() and input_path.samefile(output_path):
        raise ValueError("Output must differ from input; this tool never overwrites the source Blend")
    if output_path.exists() and not args.overwrite:
        raise FileExistsError(f"Output exists; pass --overwrite to replace it: {output_path}")

    if args.report_json:
        report_path = Path(args.report_json).expanduser().resolve()
        if report_path == output_path or report_path.exists():
            raise ValueError("Choose a new --report-json path separate from the output Blend")
    open_blend(input_path)
    body = require_object(args.body, "MESH")
    garment = require_object(args.garment, "MESH")
    before = object_bounds(garment, evaluated=True)

    if args.whole_mesh:
        group_name = "CodexFitTarget"
        group = garment.vertex_groups.get(group_name) or garment.vertex_groups.new(name=group_name)
        group.add(range(len(garment.data.vertices)), 1.0, "REPLACE")
    else:
        group = garment.vertex_groups.get(args.vertex_group)
        if group is None:
            raise KeyError(f"Vertex group not found on {garment.name}: {args.vertex_group}")
        group_name = group.name

    shrinkwrap = garment.modifiers.new(f"{MODIFIER_PREFIX} Shrinkwrap", "SHRINKWRAP")
    shrinkwrap.target = body
    shrinkwrap.wrap_method = "NEAREST_SURFACEPOINT"
    shrinkwrap.wrap_mode = args.wrap_mode
    shrinkwrap.offset = args.offset
    shrinkwrap.vertex_group = group_name

    corrective = garment.modifiers.new(f"{MODIFIER_PREFIX} Corrective Smooth", "CORRECTIVE_SMOOTH")
    corrective.iterations = max(0, args.corrective_iterations)
    corrective.use_only_smooth = args.only_smooth
    corrective.smooth_type = "SIMPLE"
    corrective.vertex_group = group_name

    if args.apply:
        apply_modifier(garment, shrinkwrap)
        apply_modifier(garment, corrective)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    report = {
        "input": str(input_path),
        "output": str(output_path),
        "body": body.name,
        "garment": garment.name,
        "vertex_group": group_name,
        "whole_mesh": args.whole_mesh,
        "offset": args.offset,
        "wrap_mode": args.wrap_mode,
        "corrective_iterations": args.corrective_iterations,
        "applied": args.apply,
        "bounds_before": before,
        "bounds_after": object_bounds(garment, evaluated=True),
    }
    write_json(report, args.report_json)


if __name__ == "__main__":
    main()
