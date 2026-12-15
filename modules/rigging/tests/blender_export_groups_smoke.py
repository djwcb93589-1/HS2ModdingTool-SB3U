"""Check actual FBX content when display references share an export hierarchy."""
import json
from pathlib import Path
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import bpy
from export_fbx_groups import export_group, load_groups


def fixture(name):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    return obj


directory = Path(sys.argv[sys.argv.index("--") + 1]).resolve(strict=True) / ("fbx-" + uuid.uuid4().hex[:8])
directory.mkdir()
config = directory / "groups.json"
bpy.ops.wm.read_factory_settings(use_empty=True)
parent = bpy.data.objects.new("Assembly", None)
bpy.context.collection.objects.link(parent)
cloth = fixture("Garment")
reference = fixture("BodyReference")
bpy.context.view_layer.update()

group = {"filename": "outfit.fbx", "roots": [parent.name]}
for invalid in [group, dict(group, meshes=[])]:
    config.write_text(json.dumps({"groups": [invalid]}), encoding="utf-8")
    try:
        load_groups(config)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing or empty mesh allowlist accepted")

group["meshes"] = [cloth.name]
config.write_text(json.dumps({"groups": [group]}), encoding="utf-8")
export_group(load_groups(config)[0], directory, overwrite=False)
try:
    export_group(group, directory, overwrite=False)
except FileExistsError:
    pass
else:
    raise AssertionError("Existing FBX overwritten")

bpy.ops.wm.read_factory_settings(use_empty=True)
result = bpy.ops.import_scene.fbx(filepath=str(directory / group["filename"]), use_anim=False)
assert "FINISHED" in result, result
meshes = sorted(o.name for o in bpy.data.objects if o.type == "MESH")
assert meshes == ["Garment"], meshes
print("EXPORT_GROUPS_SMOKE_PASS", flush=True)
