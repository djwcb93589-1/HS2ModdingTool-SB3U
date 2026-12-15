"""Render reusable workbench views of selected Blender mesh objects."""

import argparse
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import bounds_from_points, evaluated_world_vertices, open_blend, require_object, script_arguments


COLORS = (
    (0.08, 0.38, 0.82, 1.0),
    (0.88, 0.12, 0.03, 1.0),
    (0.12, 0.72, 0.30, 1.0),
    (0.78, 0.30, 0.82, 1.0),
)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--object", action="append", dest="objects", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resolution", type=int, default=900)
    parser.add_argument("--margin", type=float, default=1.25)
    return parser.parse_args(script_arguments())


def look_at(camera, target):
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()


def main():
    args = parse_args()
    open_blend(args.input)
    selected = [require_object(name, "MESH") for name in args.objects]
    selected_names = {obj.name for obj in selected}
    points = []
    for obj in selected:
        points.extend(evaluated_world_vertices(obj))
    bounds = bounds_from_points(points)
    if not bounds:
        raise RuntimeError("Selected objects have no evaluated vertices")

    center = Vector(bounds["center"])
    size = Vector(bounds["size"])
    span = max(size.x, size.y, size.z, 0.1)
    distance = span * 3.0
    ortho_size = max(size.x, size.y, size.z, 0.1) * args.margin

    for obj in bpy.data.objects:
        if obj.type == "ARMATURE":
            obj.hide_render = True
        elif obj.type == "MESH":
            obj.hide_render = obj.name not in selected_names
    for index, obj in enumerate(selected):
        obj.color = COLORS[index % len(COLORS)]

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = args.resolution
    scene.render.resolution_y = args.resolution
    scene.render.resolution_percentage = 100
    scene.display.shading.light = "STUDIO"
    scene.display.shading.studio_light = "paint.sl"
    scene.display.shading.color_type = "OBJECT"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "BOTH"
    scene.display.shading.show_specular_highlight = False
    scene.render.image_settings.file_format = "PNG"

    camera_data = bpy.data.cameras.new("CodexDiagnosticCamera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = ortho_size
    camera = bpy.data.objects.new("CodexDiagnosticCamera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera

    views = {
        "front": center + Vector((0, -distance, 0)),
        "back": center + Vector((0, distance, 0)),
        "left": center + Vector((-distance, 0, 0)),
        "right": center + Vector((distance, 0, 0)),
        "top": center + Vector((0, 0, distance)),
    }
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in views:
        path = output_dir / f"{name}.png"
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Choose a new diagnostic output directory: {path} exists")
    for name, position in views.items():
        camera.location = position
        look_at(camera, center)
        scene.render.filepath = str(output_dir / f"{name}.png")
        bpy.ops.render.render(write_still=True)
    print(f"Rendered {len(views)} diagnostic views to {output_dir}")


if __name__ == "__main__":
    main()
