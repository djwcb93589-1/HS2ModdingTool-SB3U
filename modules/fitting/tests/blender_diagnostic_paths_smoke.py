"""Run diagnostic entry points with their reports beside the original project by module."""
import json
import os
from pathlib import Path
import runpy
import sys
import uuid

import bpy

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
base = Path(sys.argv[sys.argv.index('--') + 1]).resolve(strict=True)
root = base / ('diagnostics-' + uuid.uuid4().hex[:8])
work = root / '_fitting'
work.mkdir(parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
body = bpy.context.object
body.name = 'Reference'
arm = bpy.data.objects.new('Rig', bpy.data.armatures.new('Rig'))
bpy.context.collection.objects.link(arm)
source = root / 'model.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(source))
os.environ['HS2MOD_TASK_ROOT'] = str(root)
os.environ['HS2MOD_WORK_ROOT'] = str(work)

def run(name, args):
    sys.argv = ['blender', '--', *args]
    runpy.run_path(str(SCRIPTS / name), run_name='__main__')

run('inspect_blend.py', ['inspection.json'])
run('analyze_fit_scene.py', ['scene.json'])
run('check_tpose.py', ['Rig', 'tpose.json'])
(work / 'sole-config.json').write_text(json.dumps({'meshes': [{'name': 'Reference'}]}))
run('analyze_sole_profile.py', ['sole-config.json', 'sole.json'])
(work / 'rig-config.json').write_text(json.dumps({'reference_armature': 'Rig', 'target_armature': 'Rig',
    'reference_mesh': 'Reference', 'target_meshes': ['Reference']}))
run('analyze_rig_fit.py', ['rig-config.json', 'rig.json'])
(work / 'overlay-config.json').write_text(json.dumps({'reference_mesh': 'Reference', 'output_dir': 'previews',
    'views': [{'name': 'front', 'camera_location': [0,-5,0], 'look_at': [0,0,0], 'ortho_scale': 4,
               'target_meshes': ['Reference'], 'resolution': [32,32]}]}))
run('render_fit_overlay.py', ['overlay-config.json'])
for name in ('inspection', 'scene', 'tpose', 'sole', 'rig'):
    assert json.loads((work / (name + '.json')).read_text(encoding='utf-8'))
assert (work / 'previews/model_front.png').stat().st_size > 0
assert (work / 'previews/model_overlay_report.json').is_file()
assert not list(root.glob('*.json'))
print('DIAGNOSTIC_MODULE_PATHS_PASS')
