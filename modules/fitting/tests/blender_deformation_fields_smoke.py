"""Synthetic field/normal/island fixtures; all outputs stay in the supplied project."""

import sys
import uuid
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bpy
import numpy as np
from mathutils import Matrix
from deformation_fields import (compact_box_displacement, field_jacobian,
                                transport_normals, apply_mesh_field)
from mesh_islands import describe_islands
from mesh_fit_common import coordinates


def raises(error, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except error:
        return
    raise AssertionError(f"Expected {error.__name__}")


def local_field(p):
    return p + compact_box_displacement(
        p, support_min=[1., -1, -1], plateau_min=[1.25, -.5, -.5],
        plateau_max=[1.75, .5, .5], support_max=[2., 1, 1],
        displacement=[.08, .04, 0], mirror_axis=0)


p = np.array([[1.5, 0, 0], [-1.5, 0, 0], [0, 0, 0], [3, 0, 0], [1.5, 2, 0]])
delta = local_field(p) - p
assert np.allclose(delta[:2], [[.08, .04, 0], [-.08, .04, 0]])
assert np.array_equal(delta[2:], np.zeros((3, 3)))
a = np.array([[1.2, .3, .1], [0, .8, -.2], [.1, 0, 1.4]])
j = field_jacobian(p, lambda q: q @ a.T + [.1, -.2, .3], step=1e-5)
assert np.allclose(j, a, atol=1e-9)
n = np.array([[0., 0, 1], [1., 1, 0], [0., 0, 0]])
transported = transport_normals(n, j[:3])
assert abs(transported[0] @ (a @ [1., 0, 0])) < 1e-9
assert abs(transported[0] @ (a @ [0., 1, 0])) < 1e-9
assert abs(transported[1] @ (a @ [1., -1, 0])) < 1e-9
assert np.array_equal(transported[2], [0, 0, 0])
raises(ValueError, transport_normals, n, np.repeat(np.diag([-1., 1, 1])[None], 3, axis=0))
raises(ValueError, field_jacobian, p, local_field, step=0)

island_points = np.array([[0., 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                          [0, 0, 1], [.1, 0, 1], [0, .1, 1], [9, 9, 9]])
tri = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6]])
edges = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
labels, islands = describe_islands(island_points, edges, tri)
assert [r["vertices"] for r in islands] == [4, 3, 1]
assert [r["triangles"] for r in islands] == [2, 1, 0]
assert labels[4] != labels[0] and labels[7] != labels[4]
raises(ValueError, describe_islands, island_points, np.empty((0, 2), dtype=int), tri)

bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("FixtureMesh")
mesh.from_pydata([(1.1, -.6, 0), (1.8, -.6, 0), (1.8, .6, 0), (1.1, .6, 0),
                  (3, -.6, 0), (4, -.6, 0), (4, .6, 0), (3, .6, 0)], [],
                 [(0, 1, 2, 3), (4, 5, 6, 7)])
obj = bpy.data.objects.new("LocalFixture", mesh)
bpy.context.collection.objects.link(obj)
for poly in mesh.polygons:
    poly.use_smooth = True
uv = mesh.uv_layers.new(name="UVMap")
for loop in mesh.loops:
    uv.data[loop.index].uv = mesh.vertices[loop.vertex_index].co[:2]
group = obj.vertex_groups.new(name="FixtureBone")
group.add([0, 1, 2, 3], .7, "REPLACE")
obj.shape_key_add(name="Basis")
morph = obj.shape_key_add(name="DistinctMorph")
morph.data[0].co.z = .125
morph.value = 0
mesh.normals_split_custom_set([(0.2, 0, 0.979795897)] * len(mesh.loops))
world_obj = obj.copy()
world_obj.data = obj.data.copy()
world_obj.name = "WorldFixture"
bpy.context.collection.objects.link(world_obj)
world_obj.matrix_world = Matrix(((2., 0, 0, 3), (0, 3, 0, -2), (0, 0, 1.5, .5), (0, 0, 0, 1)))
bpy.context.view_layer.update()
original = coordinates(mesh.vertices).copy()
morph_difference = coordinates(morph.data) - original
old_uv = [tuple(v.uv) for v in mesh.uv_layers[0].data]
old_weights = [[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]

raises(ValueError, apply_mesh_field, obj, local_field, step=1e-5, max_displacement=1e-9)
raises(ValueError, apply_mesh_field, obj, lambda p: p * [-1, 1, 1], step=1e-5, max_displacement=20)
assert np.array_equal(coordinates(mesh.vertices), original)
morph.value = 1
bpy.context.view_layer.update()
raises(ValueError, apply_mesh_field, obj, local_field, step=1e-5, max_displacement=1)
morph.value = 0
bpy.context.view_layer.update()

result = apply_mesh_field(obj, local_field, step=1e-5, max_displacement=.2)
assert result["custom_normals_transported"]
assert np.allclose(coordinates(mesh.vertices), local_field(original), atol=1e-7)
assert np.array_equal(coordinates(mesh.vertices)[4:], original[4:])
assert np.allclose(coordinates(morph.data) - coordinates(mesh.vertices), morph_difference, atol=1e-7)
assert old_uv == [tuple(v.uv) for v in mesh.uv_layers[0].data]
assert old_weights == [[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]
m = np.array(world_obj.matrix_world)


def world_field(p):
    raw = (p - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T
    return local_field(raw) @ m[:3, :3].T + m[:3, 3]


apply_mesh_field(world_obj, world_field, space="WORLD", step=1e-5, max_displacement=.5)
assert np.allclose(coordinates(world_obj.data.vertices), coordinates(mesh.vertices), atol=1e-6)
for left, right in zip(mesh.corner_normals, world_obj.data.corner_normals):
    assert np.allclose(left.vector, right.vector, atol=2e-4)
root = Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True)
output = root / ("toolcheck_fields_" + uuid.uuid4().hex[:8] + ".blend")
bpy.ops.wm.save_as_mainfile(filepath=str(output))
bpy.ops.wm.open_mainfile(filepath=str(output))
for name in ("LocalFixture", "WorldFixture"):
    fixture = bpy.data.objects[name]
    assert np.allclose(coordinates(fixture.data.vertices), local_field(original), atol=1e-6)
    assert fixture.data.has_custom_normals
    assert np.allclose(coordinates(fixture.data.shape_keys.key_blocks[1].data)
                       - coordinates(fixture.data.vertices), morph_difference, atol=1e-6)
print("DEFORMATION_FIELD_CHECKS_PASSED: mirror/support, normal covectors, small islands, protection, morph offsets, UV/weights, rejection, WORLD/LOCAL, saved reopen")
