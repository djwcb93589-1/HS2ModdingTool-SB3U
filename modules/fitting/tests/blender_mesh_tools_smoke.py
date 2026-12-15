"""Blender integration checks; all generated files go to the supplied project dir."""

import json
import os
from pathlib import Path
import runpy
import sys
import uuid

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import bpy
import numpy as np
from mathutils import Matrix
from analyze_mesh_contact import analyze_pair
from apply_mesh_displacement import main as apply_main
from mesh_fit_common import apply_displacement, coordinates, coordinate_hash, evaluated_surface, project_path


def must_raise(exception, function, *args):
    try:
        function(*args)
    except exception:
        return
    raise AssertionError(f"Expected {exception.__name__}")


def mesh(name, points, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def surface(obj):
    bpy.context.view_layer.update()
    return evaluated_surface(obj, bpy.context.evaluated_depsgraph_get())


root = Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True)
assert root.is_dir()
prefix = f"toolcheck_{bpy.app.version[0]}_{uuid.uuid4().hex[:8]}"
checks = []
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
body = bpy.context.object
crossing = mesh("Crossing", [(-3, 0, 0), (3, 0, 0), (0, 3, 0)], [(0, 1, 2)])
assert all(max(abs(c) for c in p) > 1 for p in surface(crossing)[0])
contact = analyze_pair(surface(crossing), surface(body))
assert contact["target_edges_through_reference"]["crossing_edge_count"] > 0
assert contact["reference_edges_through_target"]["crossing_edge_count"] > 0
inner = mesh("Inside", [(-.1, 0, 0), (.1, 0, 0), (0, .1, 0)], [(0, 1, 2)])
contact = analyze_pair(surface(inner), surface(body))
assert contact["samples"]["all"]["negative_samples"] == 28
far = mesh("Far", [(-.1, 0, 2), (.1, 0, 2), (0, .1, 2)], [(0, 1, 2)])
contact = analyze_pair(surface(far), surface(body))
assert contact["samples"]["all"]["negative_samples"] == 0
assert abs(contact["samples"]["all"]["nearest_distance"]["min"] - 1) < 1e-6
checks.append("dense samples and bidirectional crossings, including all-vertices-outside case")

target = mesh("Target", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)])
target.shape_key_add(name="Basis")
key = target.shape_key_add(name="Distinct")
key.data[1].co.z = .25
key.value = .4
target.matrix_world = Matrix.Translation((3, -2, 1)) @ Matrix.Rotation(.5, 4, "Z") @ Matrix.Diagonal((2, 3, 4, 1))
bpy.context.view_layer.update()
before = [coordinates(target.data.vertices)] + [coordinates(k.data) for k in target.data.shape_keys.key_blocks]
other = coordinates(body.data.vertices).copy()
world_delta = np.array([[0, 0, 0], [.2, -.3, .4], [0, 0, 0]])
expected = world_delta @ np.linalg.inv(np.array(target.matrix_world)[:3, :3]).T
apply_displacement(target, world_delta, "WORLD")
after = [coordinates(target.data.vertices)] + [coordinates(k.data) for k in target.data.shape_keys.key_blocks]
for old, new in zip(before, after):
    assert np.allclose(new - old, expected, atol=1e-7)
    assert np.array_equal(new[[0, 2]], old[[0, 2]])
assert np.allclose(after[2] - after[1], before[2] - before[1], atol=1e-7)
assert abs(key.value - .4) < 1e-6
assert np.array_equal(other, coordinates(body.data.vertices))
snapshot = coordinate_hash(target)
must_raise(ValueError, apply_displacement, target, np.zeros((2, 3)))
must_raise(ValueError, apply_displacement, target, np.full((3, 3), np.nan))
clone = bpy.data.objects.new("Shared", target.data)
bpy.context.collection.objects.link(clone)
must_raise(ValueError, apply_displacement, target, world_delta)
bpy.data.objects.remove(clone, do_unlink=True)
assert snapshot == coordinate_hash(target)
must_raise(ValueError, project_path, root, "../escape.json")
checks.append("world vector transform, distinct morphs, unchanged rows, rejection before mutation")

# Exercise the public writer, including hash mismatch, save, and reopen.
source = root / f"{prefix}_input.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(source))
archive = root / f"{prefix}_delta.npz"
np.savez_compressed(archive, delta=world_delta)
config = {"object": target.name, "displacement_npz": archive.name, "space": "LOCAL",
          "expected_basis_sha256": "invalid", "output_blend": f"{prefix}_patch.blend",
          "report": f"{prefix}_patch.json"}
config_path = root / f"{prefix}_config.json"
config_path.write_text(json.dumps(config), encoding="utf-8")
must_raise(ValueError, apply_main, str(config_path))
assert not (root / config["output_blend"]).exists()
config["expected_basis_sha256"] = coordinate_hash(target)
config_path.write_text(json.dumps(config), encoding="utf-8")
apply_main(str(config_path))
expected_hash = coordinate_hash(target)
bpy.ops.wm.open_mainfile(filepath=str(root / config["output_blend"]))
assert coordinate_hash(bpy.data.objects["Target"]) == expected_hash
must_raise(FileExistsError, apply_main, str(config_path))
checks.append("CLI writer hash guard, unique outputs, saved geometry reopen")

# A later stage may read a candidate from another module without moving the root.
saved_env = {key: os.environ.get(key) for key in ('HS2MOD_TASK_ROOT', 'HS2MOD_WORK_ROOT')}
try:
    work = root / '_fitting'
    os.environ['HS2MOD_TASK_ROOT'] = str(root)
    os.environ['HS2MOD_WORK_ROOT'] = str(work)
    resolved = project_path(root / '_rigging', prefix + '_module.json', '.json', new=True)
    assert resolved == work / (prefix + '_module.json')
    assert project_path(root / '_rigging', '_fitting/config.json') == work / 'config.json'
    must_raise(ValueError, project_path, root / '_rigging', '../../escape.json')
    must_raise(ValueError, project_path, root / '_rigging', str(root / 'overwrite.blend'), '.blend', True)
    checks.append('fixed original root, sibling-module input, module outputs and escape guards')
finally:
    for key, value in saved_env.items():
        if value is None: os.environ.pop(key, None)
        else: os.environ[key] = value

# A parent pose changes the child's final matrix even with zero child basis.
bpy.ops.wm.read_factory_settings(use_empty=True)
arm = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
parent = arm.data.edit_bones.new("Parent")
parent.head, parent.tail = (0, 0, 0), (0, 1, 0)
child = arm.data.edit_bones.new("Child")
child.head, child.tail, child.parent = (0, 1, 0), (0, 2, 0), parent
bpy.ops.object.mode_set(mode="OBJECT")
target = mesh("Skinned", [(0, 1.1, 0), (1, 1.1, 0), (0, 2, .2)], [(0, 1, 2)])
group = target.vertex_groups.new(name="Child")
group.add([0, 1, 2], 1, "REPLACE")
modifier = target.modifiers.new("Skin", "ARMATURE")
modifier.object = arm
target.shape_key_add(name="Basis")
key = target.shape_key_add(name="Distinct")
key.data[2].co.z += .4
target.shape_key_add(name="Duplicate")
arm.pose.bones["Parent"].rotation_mode = "XYZ"
arm.pose.bones["Parent"].rotation_euler.z = .4
bpy.context.view_layer.update()
captured = []
target.show_only_shape_key = True
for i in range(3):
    target.active_shape_key_index = i
    captured.append(surface(target)[0])
target.show_only_shape_key = False
target.active_shape_key_index = 0
pose_source = root / f"{prefix}_pose.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(pose_source))
bake_config = {"armature": "Rig", "output_blend": f"{prefix}_rest.blend", "report": f"{prefix}_bake.json"}
bake_path = root / f"{prefix}_bake_config.json"
bake_path.write_text(json.dumps(bake_config), encoding="utf-8")
sys.argv = ["blender", "--", str(bake_path)]
runpy.run_path(str(SCRIPTS / "bake_pose_to_rest_with_shape_keys.py"), run_name="__main__")
bpy.ops.wm.open_mainfile(filepath=str(root / bake_config["output_blend"]))
target = bpy.data.objects["Skinned"]
assert np.array_equal(coordinates(target.data.vertices), coordinates(target.data.shape_keys.reference_key.data))
target.show_only_shape_key = True
for i, expected in enumerate(captured):
    target.active_shape_key_index = i
    assert np.allclose(surface(target)[0], expected, atol=2e-6)
checks.append("parent/child full rest bake, all distinct/duplicate keys, raw Basis sync and reopen")
(root / f"{prefix}_results.json").write_text(json.dumps({"blender": bpy.app.version_string, "passed": checks}, indent=2), encoding="utf-8")
print("MESH_TOOLS_CHECKS_PASSED", bpy.app.version_string, len(checks))
