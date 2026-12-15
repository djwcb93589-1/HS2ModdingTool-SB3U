"""Synthetic Blender adapter checks; no private model or pose animation."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bpy
import numpy as np
from mathutils import Matrix
from chain_geometry import audit_armature_chains


def fixture(name, middle_x):
    data = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    heads = [(0, 0, 0), (middle_x, 0, 1), (0, 0, 2)]
    previous = None
    for i, head in enumerate(heads):
        bone = data.edit_bones.new(f'Joint{i}')
        bone.head = head
        bone.tail = heads[i + 1] if i < 2 else (1, 0, 2)
        if previous:
            bone.parent = previous
            bone.use_connect = True
        previous = bone
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.select_set(False)
    rig.matrix_world = Matrix(((1.5, 0, 0, 3), (0, 2, 0, -4), (0, 0, 1.5, 5), (0, 0, 0, 1)))
    bpy.context.view_layer.update()
    return rig


def snapshot(rig):
    return (np.array(rig.matrix_world).tobytes(),
            [(b.name, b.parent.name if b.parent else None, b.use_connect,
              np.array(b.matrix_local).tobytes(), tuple(b.head_local), tuple(b.tail_local),
              np.array(rig.pose.bones[b.name].matrix_basis).tobytes()) for b in rig.data.bones])


source = fixture('SourceFixture', 0)
target = fixture('FittedFixture', .2)
before = (snapshot(source), snapshot(target))
chains = {'panel': ['Joint0', 'Joint1', 'Joint2']}
world = audit_armature_chains(source, target, chains, absolute_tolerance=1e-6)
row = world['chains'][0]
assert row['newly_bent_straight_chain'] and row['hierarchy_and_connections_equal']
assert abs(row['source']['chord_length'] - 3) < 1e-6
assert row['source_structure']['joint_gaps'] == [0, 0]
local = audit_armature_chains(source, target, chains, absolute_tolerance=1e-6, space='LOCAL')
assert abs(local['chains'][0]['source']['chord_length'] - 2) < 1e-6
with_tail = audit_armature_chains(source, target, chains, absolute_tolerance=1e-6, include_terminal_tail=True)
assert not with_tail['chains'][0]['source']['straight']
try:
    audit_armature_chains(source, target, {'skipped': ['Joint0', 'Joint2']}, absolute_tolerance=1e-6)
except ValueError:
    pass
else:
    raise AssertionError('Nonconsecutive hierarchy accepted')
assert before == (snapshot(source), snapshot(target)), 'Read-only audit changed scene data'
directory = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
directory.mkdir(parents=True, exist_ok=True)
with (directory / 'chain_geometry_smoke.json').open('x', encoding='utf-8') as stream:
    json.dump({'passed': True, 'world': world, 'local': local, 'terminal_tail': with_tail}, stream, indent=2)
print('CHAIN_GEOMETRY_SMOKE_PASS', flush=True)
