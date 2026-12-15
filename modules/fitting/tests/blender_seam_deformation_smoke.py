"""Small independent seam fixtures; writes only to the explicitly supplied folder."""

from pathlib import Path
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bpy
import numpy as np
from seam_deformation import close_seam_gaps, harmonic_displacement
from mesh_fit_common import coordinates, apply_displacement


def rejects(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError("Expected a guard to reject this input")


root = Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True)
assert root.is_dir()

# Linear displacement on a nonuniform chain has a known analytic answer.
# Duplicate middle point is a UV seam; separate island has no anchors.
p = np.array([[0., 0, 0], [1, 0, 0], [1, 0, 0], [3, 0, 0], [4, 0, 0],
              [10, 0, 0], [11, 0, 0]])
edges = np.array([[0, 1], [2, 3], [3, 4], [5, 6]])
groups = np.array([0, 1, 1, 2, 3, 4, 5])
allowed = np.array([False, True, True, True, True, True, True])
limits = dict(movable=allowed, seam_ids=groups, max_displacement=1., edge_floor=1e-6)
before = p.copy()
d, report = harmonic_displacement(p, edges, [4], [[0, 0, 1]], **limits)
assert np.allclose(d[:, 2], [0, .25, .25, .75, 1, 0, 0], atol=1e-12)
assert not np.any(d[:, :2]) and np.array_equal(p, before)
assert report["unanchored_groups_unchanged"] == 2
assert report["max_normalized_residual"] < 1e-12
assert np.array_equal(d[1], d[2])
rejects(harmonic_displacement, p, edges, [4], [[0, 0, 2]], **limits)
rejects(harmonic_displacement, p, edges, [0], [[0, 0, .1]], **limits)
rejects(harmonic_displacement, p, edges, [1, 2], [[0, 0, .1], [0, 0, .2]], **limits)
rejects(harmonic_displacement, p, edges, [4], [[0, 0, 1]], max_free_groups=1, **limits)

broken = p.copy()
broken[2, 1] += .01
rejects(harmonic_displacement, broken, edges, [4], [[0, 0, 1]], **limits)
rejects(close_seam_gaps, broken, groups, movable=allowed, max_gap=.001)
repair, report = close_seam_gaps(broken, groups, movable=allowed, max_gap=.02)
assert report["closed_groups"] == 1
closed = broken + repair
assert np.array_equal(closed[1], closed[2])
assert np.array_equal(broken[2], [1, .01, 0])
locked = allowed.copy()
locked[1] = False
repair, report = close_seam_gaps(broken, groups, movable=locked, max_gap=.02)
assert not np.any(repair) and report["frozen_groups_with_gap"] == 1
d, _ = harmonic_displacement(p, edges, [4], [[0, 0, 1]],
                             **dict(limits, movable=locked))
assert not np.any(d[[0, 1, 2, 5, 6]])
assert np.allclose(d[3], [0, 0, 2 / 3])

# Two disconnected triangles have one explicit shared geometric seam.
# UVs differ at that seam and the non-Basis key has real deformation.
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("SplitMesh")
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0),
                  (1, .01, 0), (2, 0, 0), (2, 1, 0)], [], [(0, 1, 2), (3, 4, 5)])
obj = bpy.data.objects.new("SeamFixture", mesh)
bpy.context.collection.objects.link(obj)
uv = mesh.uv_layers.new(name="SplitUV")
for i, loop in enumerate(uv.data):
    loop.uv = (i / 8, (i % 2) / 2)
weight = obj.vertex_groups.new(name="BoneWeight")
weight.add([0, 1, 2], .25, "REPLACE")
weight.add([3, 4, 5], .75, "REPLACE")
material = bpy.data.materials.new("FixtureMaterial")
mesh.materials.append(material)
basis = obj.shape_key_add(name="Basis")
morph = obj.shape_key_add(name="RealMorph")
morph.data[1].co.z += .125
morph.data[3].co.z += .125
morph.data[5].co.x += .25
morph.value = .375
other = bpy.data.objects.new("ProtectedObject", mesh.copy())
bpy.context.collection.objects.link(other)

raw = coordinates(mesh.vertices).astype(float)
offset = coordinates(morph.data) - coordinates(basis.data)
uv_before = np.array([item.uv[:] for item in uv.data])
weights_before = [[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]
faces_before = [tuple(poly.vertices) for poly in mesh.polygons]
other_before = coordinates(other.data.vertices)
ids = np.array([0, 1, 2, 1, 3, 4])
movable = np.array([False, True, False, True, True, True])
repair, _ = close_seam_gaps(raw, ids, movable=movable, max_gap=.02)
closed = raw + repair
delta, _ = harmonic_displacement(
    closed, np.array([e.vertices[:] for e in mesh.edges]), [4, 5], [[0, 0, .1]] * 2,
    movable=movable, seam_ids=ids, max_displacement=.15, edge_floor=1e-6)
expected = raw + repair + delta
apply_displacement(obj, repair + delta)

path = root / ("toolcheck_seam_" + uuid.uuid4().hex + ".blend")
assert not path.exists()
bpy.ops.wm.save_as_mainfile(filepath=str(path))
bpy.ops.wm.open_mainfile(filepath=str(path))
obj = bpy.data.objects["SeamFixture"]
mesh = obj.data
keys = mesh.shape_keys.key_blocks
actual = coordinates(mesh.vertices)
assert np.allclose(actual, expected, atol=1e-7)
assert np.array_equal(actual[[0, 2]], raw[[0, 2]])
assert np.array_equal(actual[1], actual[3])
assert np.array_equal(actual, coordinates(keys["Basis"].data))
assert np.allclose(coordinates(keys["RealMorph"].data) - actual, offset, atol=1e-7)
assert keys["RealMorph"].value == .375 and len(keys) == 2
assert np.array_equal(np.array([item.uv[:] for item in mesh.uv_layers[0].data]), uv_before)
assert weights_before == [[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]
assert faces_before == [tuple(poly.vertices) for poly in mesh.polygons]
assert mesh.materials[0].name == "FixtureMaterial"
assert np.array_equal(coordinates(bpy.data.objects["ProtectedObject"].data.vertices), other_before)
print("SEAM_CHECKS_PASSED: analytic interpolation, closure, guards, protected regions, islands, saved UV/weights/real morphs")
