"""Independent fixtures for local fitting primitives, subdivision, and field CLI."""

import json
from pathlib import Path
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bpy
import numpy as np
from local_surface_fit import transfer_field, triangle_contact, relax_contacts
from mesh_fit_common import coordinates, coordinate_hash
from subdivide_fit_region import subdivide_region
from fit_mesh_field import main as field_main


def raises(error, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except error:
        return
    raise AssertionError(f"Expected {error.__name__}")


root = Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True)
prefix = "toolcheck_local_" + uuid.uuid4().hex[:8]
controls = np.array([[0., 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
offset = np.array([.1, -.2, .3])
query = np.array([[.1, .1, .1], [.2, .1, .1], [100, 100, 100.]])
delta = transfer_field(controls, controls + offset, query, radius=1, weights=[1, 0, 1])
assert np.allclose(delta[0], offset, atol=1e-8)
assert np.array_equal(delta[1:], np.zeros((2, 3)))
raises(ValueError, transfer_field, controls, controls[:-1], query, radius=1)
raises(ValueError, transfer_field, controls, controls, query, radius=-1)

fixed = np.array([[-2., -2, 0], [2, -2, 0], [0, 2, 0]])
moving = np.array([[-.2, 0, -.05], [.2, 0, .4], [0, .5, .4]])
tri = np.array([[0, 1, 2]])
before = moving.copy()
delta, report = relax_contacts(moving, tri, fixed, tri, step=.01, max_displacement=.3,
                               epsilon=1e-7, iterations=80)
assert report["initial_contacts"] == 1 and report["converged"], report
assert np.array_equal(moving, before)
assert delta[0, 2] > .05 and delta[2, 2] < delta[0, 2]
assert np.linalg.norm(delta, axis=1).max() <= .3
locked, report = relax_contacts(moving, tri, fixed, tri, step=.01, max_displacement=.3,
                                epsilon=1e-7, movable=[False]*3, iterations=2)
assert not report["converged"] and not np.any(locked)
limited, report = relax_contacts(moving, tri, fixed, tri, step=.01, max_displacement=.001,
                                 epsilon=1e-7, iterations=3)
assert not report["converged"] and np.linalg.norm(limited, axis=1).max() <= .001000001
split = np.vstack([moving, moving[0]])
delta, report = relax_contacts(split, tri, fixed, tri, step=.01, max_displacement=.3,
                               epsilon=1e-7, seam_ids=[0, 1, 2, 0], iterations=100)
assert report["converged"] and np.allclose(delta[0], delta[3])
shared = np.array([[0., 0, 0], [.5, .5, 1], [.5, .5, -1]])
base = np.array([[0., 0, 0], [2, 0, 0], [0, 2, 0]])
assert triangle_contact(shared, base, 1e-7) is not None
assert triangle_contact(np.array([[0., 0, 0], [2, 0, 0], [0, 0, 1]]), base, 1e-7) is None
assert triangle_contact(base, base, 1e-7) is None

bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("TestMesh")
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                  (3, 0, 0), (4, 0, 0), (4, 1, 0), (3, 1, 0)], [],
                 [(0, 1, 2, 3), (4, 5, 6, 7)])
obj = bpy.data.objects.new("Clothing", mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
uv = mesh.uv_layers.new(name="UVMap")
for poly in mesh.polygons:
    for loop in poly.loop_indices:
        uv.data[loop].uv = mesh.vertices[mesh.loops[loop].vertex_index].co[:2]
group = obj.vertex_groups.new(name="Weight")
group.add([1, 2], 1, "REPLACE")
obj.shape_key_add(name="Basis").value = 1
obj.shape_key_add(name="Duplicate").value = .25
original = coordinates(mesh.vertices).copy()
report = subdivide_region(obj, [0, 1, 2, 3])
assert report["vertices_after"] == 13, report
assert np.array_equal(coordinates(obj.data.vertices)[:8], original)
assert len(obj.data.polygons) == 5
assert abs(obj.data.shape_keys.key_blocks[1].value - .25) < 1e-7
assert obj.data.shape_keys.reference_key.value == 1
for key in obj.data.shape_keys.key_blocks:
    assert np.array_equal(coordinates(key.data), coordinates(obj.data.vertices))
for vertex in obj.data.vertices:
    if vertex.co.x <= 1:
        assert abs(dict((g.group, g.weight) for g in vertex.groups).get(0, 0) - vertex.co.x) < 1e-6
for loop in obj.data.loops:
    assert np.allclose(obj.data.uv_layers[0].data[loop.index].uv,
                       obj.data.vertices[loop.vertex_index].co[:2], atol=1e-7)
data_id = obj.data
raises(ValueError, subdivide_region, obj, [0])
assert obj.data == data_id and coordinate_hash(obj) == coordinate_hash(bpy.data.objects["Clothing"])
obj.data.shape_keys.key_blocks[1].data[0].co.z += .1
raises(ValueError, subdivide_region, obj, [0, 1, 2, 3])
obj.data.shape_keys.key_blocks[1].data[0].co.z -= .1

source = root / f"{prefix}_input.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(source))
points = coordinates(obj.data.vertices).copy()
archive = root / f"{prefix}_controls.npz"
weights = np.ones(len(points)); weights[4:8] = 0
np.savez_compressed(archive, source_controls=controls, target_controls=controls+[0, 0, .1],
                    source_points=points, weights=weights)
config = {"object": obj.name, "expected_basis_sha256": coordinate_hash(obj),
          "controls_npz": archive.name, "radius": 10, "max_displacement": .001,
          "output_blend": f"{prefix}_output.blend", "report": f"{prefix}_report.json"}
config_path = root / f"{prefix}_config.json"
config_path.write_text(json.dumps(config), encoding="utf-8")
raises(ValueError, field_main, str(config_path))
assert not (root / config["output_blend"]).exists()
config["max_displacement"] = .2
config["max_distance"] = None  # Same default coverage as transfer_field.
config_path.write_text(json.dumps(config), encoding="utf-8")
field_main(str(config_path))
bpy.ops.wm.open_mainfile(filepath=str(root / config["output_blend"]))
assert np.allclose(coordinates(bpy.data.objects["Clothing"].data.vertices),
                   points + weights[:, None]*[0, 0, .1], atol=1e-6)

print("LOCAL_FIT_CHECKS_PASSED: fields, contact limits/seams, shared-vertex crossing, local UV/weights/keys, rollback, saved CLI")
