"""Render configurable mesh-fit overlays without modifying the blend file.

The reference mesh is displayed as a cyan wire cage and selected target meshes
as solid objects. Usage:
  blender -b input.blend --python render_fit_overlay.py -- config.json
"""

import bpy
import json
import os
import sys
from mathutils import Vector
from pathlib import Path
from mesh_fit_common import project_path


def as_color(value, fallback):
    source = value if value is not None else fallback
    if len(source) == 3:
        return (*source, 1.0)
    return tuple(source)


def make_reference_wire(reference, depsgraph, color, thickness):
    evaluated = reference.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(
        evaluated, preserve_all_data_layers=False, depsgraph=depsgraph
    )
    wire = bpy.data.objects.new("FitOverlay_ReferenceWire", mesh)
    bpy.context.scene.collection.objects.link(wire)
    wire.matrix_world = evaluated.matrix_world.copy()
    wire.color = color
    modifier = wire.modifiers.new("FitOverlay_Wireframe", "WIREFRAME")
    modifier.thickness = thickness
    modifier.use_replace = True
    modifier.use_even_offset = True
    return wire


def add_camera(view):
    data = bpy.data.cameras.new(f"FitOverlay_{view['name']}_CameraData")
    camera = bpy.data.objects.new(f"FitOverlay_{view['name']}_Camera", data)
    bpy.context.scene.collection.objects.link(camera)
    camera.location = Vector(view["camera_location"])
    look_at = Vector(view["look_at"])
    camera.rotation_euler = (look_at - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.type = "ORTHO"
    data.ortho_scale = float(view["ortho_scale"])
    return camera


if "--" not in sys.argv:
    raise RuntimeError("Missing JSON config path after --")
args = sys.argv[sys.argv.index("--") + 1 :]
if not args:
    raise RuntimeError("Missing JSON config path")
source_dir = Path(bpy.data.filepath).resolve().parent
config_path = project_path(source_dir, args[0], '.json')
with open(config_path, "r", encoding="utf-8") as handle:
    config = json.load(handle)

reference = bpy.data.objects.get(config["reference_mesh"])
if reference is None or reference.type != "MESH":
    raise RuntimeError(f"Missing reference mesh: {config['reference_mesh']}")

target_armature_name = config.get("target_armature")
if target_armature_name:
    target_armature = bpy.data.objects.get(target_armature_name)
    if target_armature is None or target_armature.type != "ARMATURE":
        raise RuntimeError(f"Missing target armature: {target_armature_name}")
    default_targets = sorted(
        obj.name
        for obj in bpy.data.objects
        if obj.type == "MESH"
        and any(
            modifier.type == "ARMATURE" and modifier.object == target_armature
            for modifier in obj.modifiers
        )
    )
else:
    default_targets = []

output_dir = project_path(source_dir, Path(config.get('output_dir') or 'previews') / '.layout-check', new=True).parent
prefix = config.get("output_prefix", os.path.splitext(os.path.basename(bpy.data.filepath))[0])
default_color = as_color(config.get("target_color"), (0.55, 0.55, 0.58, 1.0))
reference_color = as_color(config.get("reference_color"), (0.0, 0.85, 1.0, 1.0))

depsgraph = bpy.context.evaluated_depsgraph_get()
wire = make_reference_wire(
    reference,
    depsgraph,
    reference_color,
    float(config.get("reference_wire_thickness", 0.00012)),
)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.studio_light = config.get("studio_light", "paint.sl")
scene.display.shading.color_type = "OBJECT"
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "WORLD"
scene.display.shading.background_type = "VIEWPORT"
scene.display.shading.background_color = tuple(config.get("background_color", (0.025, 0.025, 0.025)))
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"

all_objects = list(bpy.context.scene.objects)
outputs = []
for view in config["views"]:
    requested = view.get("target_meshes", default_targets)
    hidden = set(view.get("hide_meshes", []))
    visible_names = [name for name in requested if name not in hidden]
    missing = [name for name in visible_names if bpy.data.objects.get(name) is None]
    if missing:
        raise RuntimeError(f"Missing target meshes for {view['name']}: {missing}")

    for obj in all_objects:
        obj.hide_render = True
    wire.hide_render = False
    reference.hide_render = True

    for name in visible_names:
        obj = bpy.data.objects[name]
        obj.hide_render = False
        obj.hide_set(False)
        obj.color = default_color
    for name, color in view.get("highlight", {}).items():
        obj = bpy.data.objects.get(name)
        if obj is None:
            raise RuntimeError(f"Missing highlighted mesh: {name}")
        if name not in hidden:
            obj.hide_render = False
            obj.hide_set(False)
            obj.color = as_color(color, default_color)

    camera = add_camera(view)
    camera.hide_render = False
    scene.camera = camera
    resolution = view.get("resolution", [900, 900])
    scene.render.resolution_x = int(resolution[0])
    scene.render.resolution_y = int(resolution[1])
    output_path = str(project_path(source_dir, output_dir / f"{prefix}_{view['name']}.png", '.png', new=True))
    scene.render.filepath = output_path
    bpy.ops.render.render(write_still=True)
    outputs.append(output_path)
    bpy.data.objects.remove(camera, do_unlink=True)

report_path = project_path(source_dir, output_dir / f"{prefix}_overlay_report.json", '.json', new=True)
with open(report_path, "w", encoding="utf-8") as handle:
    json.dump(
        {
            "blend_file": bpy.data.filepath,
            "config": str(config_path),
            "reference_mesh": reference.name,
            "default_target_meshes": default_targets,
            "outputs": outputs,
        },
        handle,
        ensure_ascii=False,
        indent=2,
    )
print(f"WROTE_FIT_OVERLAYS:{len(outputs)}")
print(f"WROTE_FIT_OVERLAY_REPORT:{report_path}")
