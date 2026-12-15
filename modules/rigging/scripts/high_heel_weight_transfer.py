import argparse
import bpy
import json
import math
import os
import re
import sys


def parse_args():
    raw = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Transfer body weights to a high-heel mesh without overwriting the source Blend.")
    parser.add_argument("--input", required=True, help="Source Blend file")
    parser.add_argument("--output", help="Output Blend; defaults to <input>_heel_weighted.blend")
    parser.add_argument("--armature", default="Armature", help="Target armature object name")
    parser.add_argument("--body", default="o_body_cf_0", help="Body mesh used as the weight source")
    parser.add_argument("--shoe", default="shoe", help="High-heel mesh to process")
    parser.add_argument("--foot-bone", action="append", dest="foot_bones", help="Override one foot bone; repeat six times in Foot01 L, Foot02 L, Toes01 L, Foot01 R, Foot02 R, Toes01 R order")
    parser.add_argument("--report-json", help="Rotation report path; defaults beside the output Blend")
    parser.add_argument("--symmetry-tolerance-deg", type=float, default=0.1, help="Warning threshold for left/right X rotation differences")
    parser.add_argument("--matrix-tolerance", type=float, default=1e-5, help="Maximum allowed object matrix drift")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing the output Blend only. Use a fresh report path.")
    return parser.parse_args(raw)


def normalized_name(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def rounded_degrees(value):
    rounded = round(float(value), 2)
    return 0.0 if abs(rounded) < 0.005 else rounded


def json_with_fixed_rotation_precision(data):
    text = json.dumps(data, ensure_ascii=False, indent=2)
    for field in ("left_x_degrees", "right_x_degrees", "reported_x_degrees"):
        pattern = rf'(\"{field}\": )(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)'
        text = re.sub(
            pattern,
            lambda match: f"{match.group(1)}{float(match.group(2)):.2f}",
            text,
        )
    return text + "\n"


def resolve_object(requested, expected_type):
    exact = bpy.data.objects.get(requested)
    if exact is not None and exact.type == expected_type:
        return exact
    wanted = normalized_name(requested)
    candidates = [obj for obj in bpy.data.objects if obj.type == expected_type and normalized_name(obj.name) == wanted]
    if len(candidates) == 1:
        print("RESOLVED_OBJECT", requested, "->", candidates[0].name)
        return candidates[0]
    available = [obj.name for obj in bpy.data.objects if obj.type == expected_type]
    raise RuntimeError(f"cannot resolve {expected_type} object {requested!r}; candidates={candidates}; available={available}")


def resolve_bone_name(armature, requested):
    if requested in armature.data.bones:
        return requested
    wanted = normalized_name(requested)
    candidates = [bone.name for bone in armature.data.bones if normalized_name(bone.name) == wanted]
    if len(candidates) == 1:
        print("RESOLVED_BONE", requested, "->", candidates[0])
        return candidates[0]
    raise RuntimeError(f"cannot resolve bone {requested!r}; pass six explicit --foot-bone values if naming differs")


args = parse_args()
SRC = os.path.abspath(args.input)
if not os.path.isfile(SRC):
    raise FileNotFoundError(SRC)
if args.output:
    DST = os.path.abspath(args.output)
else:
    stem, _ = os.path.splitext(SRC)
    DST = stem + "_heel_weighted.blend"
if os.path.exists(DST) and os.path.samefile(SRC, DST):
    raise RuntimeError("output must differ from input; the source Blend is never overwritten")
if os.path.exists(DST) and not args.overwrite:
    raise FileExistsError(f"output exists; pass --overwrite to replace it: {DST}")
REPORT_JSON = os.path.abspath(args.report_json) if args.report_json else os.path.splitext(DST)[0] + "_heel_rotations.json"
if os.path.normcase(os.path.realpath(REPORT_JSON)) == os.path.normcase(os.path.realpath(DST)):
    raise ValueError("The rotation report and output Blend must have separate paths")
if os.path.lexists(REPORT_JSON):
    raise FileExistsError(f"Choose a new --report-json path: {REPORT_JSON}")
os.makedirs(os.path.dirname(DST), exist_ok=True)

print("SRC", SRC)
print("DST", DST)
bpy.ops.wm.open_mainfile(filepath=SRC)

scene = bpy.context.scene
view_layer = bpy.context.view_layer

arm_orig = resolve_object(args.armature, "ARMATURE")
body_orig = resolve_object(args.body, "MESH")
shoe_orig = resolve_object(args.shoe, "MESH")
if body_orig == shoe_orig:
    raise RuntimeError("body and shoe must be different mesh objects")

DEFAULT_FOOT_BONES = [
    "cf_J_Foot01_L",
    "cf_J_Foot02_L",
    "cf_J_Toes01_L",
    "cf_J_Foot01_R",
    "cf_J_Foot02_R",
    "cf_J_Toes01_R",
]
requested_foot_bones = args.foot_bones or DEFAULT_FOOT_BONES
if len(requested_foot_bones) != 6:
    raise RuntimeError("--foot-bone must be omitted or repeated exactly six times")
FOOT_BONES = [resolve_bone_name(arm_orig, name) for name in requested_foot_bones]
source_shoe_world = shoe_orig.matrix_world.copy()

def select_one(obj):
    for other in view_layer.objects:
        other.select_set(False)
    obj.select_set(True)
    view_layer.objects.active = obj

def dup_obj(obj, new_name):
    new = obj.copy()
    new.data = obj.data.copy()
    scene.collection.objects.link(new)
    new.name = new_name
    new.matrix_world = obj.matrix_world.copy()
    return new

def copy_pose(src_arm, dst_arm):
    for src_pb, dst_pb in zip(src_arm.pose.bones, dst_arm.pose.bones):
        dst_pb.rotation_mode = src_pb.rotation_mode
        dst_pb.rotation_euler = src_pb.rotation_euler.copy()
        dst_pb.rotation_quaternion = src_pb.rotation_quaternion.copy()
        dst_pb.rotation_axis_angle = tuple(src_pb.rotation_axis_angle)
        dst_pb.location = src_pb.location.copy()
        dst_pb.scale = src_pb.scale.copy()

def local_x_rotation(pb):
    mode = pb.rotation_mode
    if mode == "QUATERNION":
        return pb.rotation_quaternion.to_euler("XYZ").x
    if mode in {"XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"}:
        return pb.rotation_euler.x
    if mode == "AXIS_ANGLE":
        angle, x, y, z = pb.rotation_axis_angle
        if abs(x) > 0.999:
            return angle if x > 0 else -angle
        return 0.0
    return 0.0

def set_local_x_rotation(pb, value):
    mode = pb.rotation_mode
    if mode == "QUATERNION":
        half = value / 2.0
        pb.rotation_quaternion = (math.cos(half), math.sin(half), 0.0, 0.0)
    elif mode in {"XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"}:
        pb.rotation_euler.x = value
    elif mode == "AXIS_ANGLE":
        pb.rotation_axis_angle = (abs(value), 1.0 if value >= 0 else -1.0, 0.0, 0.0)

def matrix_max_delta(left, right):
    return max(abs(left[row][column] - right[row][column]) for row in range(4) for column in range(4))


def unparent_keep_transform(obj):
    if obj.parent:
        select_one(obj)
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")

def parent_with_empty_groups(obj, arm):
    select_one(arm)
    obj.select_set(True)
    bpy.ops.object.parent_set(type="OBJECT", keep_transform=True)
    mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm
    for bone in arm.data.bones:
        if bone.name not in obj.vertex_groups:
            obj.vertex_groups.new(name=bone.name)

# 1. Duplicate armature, body, and shoe with independent data.
arm_copy = dup_obj(arm_orig, "Armature_copy")
body_copy = dup_obj(body_orig, "o_body_cf_0_copy")
shoe_copy = dup_obj(shoe_orig, "shoe_copy")
copy_pose(arm_orig, arm_copy)

# 2. Unparent the duplicated meshes, keep world transforms.
unparent_keep_transform(body_copy)
unparent_keep_transform(shoe_copy)

# 3. Bake the body's armature modifier into the mesh.
select_one(body_copy)
for mod in list(body_copy.modifiers):
    if mod.type == "ARMATURE":
        bpy.ops.object.modifier_apply(modifier=mod.name)

# Shoe's copied armature modifier is replaced later; drop it now.
for mod in list(shoe_copy.modifiers):
    if mod.type == "ARMATURE":
        shoe_copy.modifiers.remove(mod)

# 4. Record X rotation of the six foot bones, then copy pose to the duplicate.
recorded = {}
for name in FOOT_BONES:
    value = local_x_rotation(arm_orig.pose.bones[name])
    recorded[name] = value
    print("RECORD", name, round(value, 6), "rad", round(math.degrees(value), 3), "deg")

rotation_report = []
for label, left_index, right_index in (("foot01", 0, 3), ("foot02", 1, 4), ("toes01", 2, 5)):
    left_name = FOOT_BONES[left_index]
    right_name = FOOT_BONES[right_index]
    left_deg = math.degrees(recorded[left_name])
    right_deg = math.degrees(recorded[right_name])
    mean_deg = (left_deg + right_deg) / 2.0
    symmetric = abs(left_deg - right_deg) <= args.symmetry_tolerance_deg
    if not symmetric:
        print("WARN_ASYMMETRIC_X", label, rounded_degrees(left_deg), rounded_degrees(right_deg))
    print("HEEL_X", label, rounded_degrees(mean_deg), "deg")
    rotation_report.append({
        "label": label,
        "left_bone": left_name,
        "right_bone": right_name,
        "left_x_degrees": rounded_degrees(left_deg),
        "right_x_degrees": rounded_degrees(right_deg),
        "reported_x_degrees": rounded_degrees(mean_deg),
        "symmetric_within_tolerance": symmetric,
    })

# 5. Apply the duplicate armature's pose as rest pose.
select_one(arm_copy)
bpy.ops.object.mode_set(mode="POSE")
bpy.ops.pose.armature_apply(selected=False)
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.update()

# 6. Re-parent both duplicated meshes to the duplicated armature with empty groups.
parent_with_empty_groups(body_copy, arm_copy)
parent_with_empty_groups(shoe_copy, arm_copy)
bpy.context.view_layer.update()

# 7. Transfer vertex-group weights from body copy to shoe copy.
select_one(shoe_copy)
dt = shoe_copy.modifiers.new(name="WeightTransfer", type="DATA_TRANSFER")
dt.object = body_copy
dt.use_vert_data = True
dt.data_types_verts = {"VGROUP_WEIGHTS"}
dt.vert_mapping = "POLYINTERP_NEAREST"
dt.mix_mode = "REPLACE"
dt.mix_factor = 1.0
shoe_copy.modifiers.move(len(shoe_copy.modifiers) - 1, 0)
bpy.context.view_layer.update()
bpy.ops.object.modifier_apply(modifier=dt.name)
print("SHOE VERTEX GROUPS", len(shoe_copy.vertex_groups))

# 8. Reverse the recorded X rotations on the duplicate armature.
select_one(arm_copy)
bpy.ops.object.mode_set(mode="POSE")
for name, value in recorded.items():
    pb = arm_copy.pose.bones[name]
    set_local_x_rotation(pb, -value)
    print("REVERSE", name, round(-value, 6), "rad", round(math.degrees(-value), 3), "deg")
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.update()

# 9. Bake the shoe's armature modifier, then unparent from the duplicate armature.
select_one(shoe_copy)
for mod in list(shoe_copy.modifiers):
    if mod.type == "ARMATURE":
        bpy.ops.object.modifier_apply(modifier=mod.name)
unparent_keep_transform(shoe_copy)

# 10. Clear all pose transforms on the original armature, then re-parent the
# processed shoe to it with empty vertex groups.
select_one(arm_orig)
for pb in arm_orig.pose.bones:
    pb.location = (0.0, 0.0, 0.0)
    if pb.rotation_mode == "QUATERNION":
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    elif pb.rotation_mode == "AXIS_ANGLE":
        pb.rotation_axis_angle = (0.0, 1.0, 0.0, 0.0)
    else:
        pb.rotation_euler = (0.0, 0.0, 0.0)
    pb.scale = (1.0, 1.0, 1.0)
bpy.context.view_layer.update()

parent_with_empty_groups(shoe_copy, arm_orig)
bpy.context.view_layer.update()

# 11. Replace the original shoe, then remove duplicate armature and body.
shoe_name = shoe_orig.name
arm_name = arm_orig.name
bpy.data.objects.remove(shoe_orig, do_unlink=True)
shoe_copy.name = shoe_name
bpy.data.objects.remove(arm_copy, do_unlink=True)
bpy.data.objects.remove(body_copy, do_unlink=True)

# Final sanity checks.
final_shoe = bpy.data.objects.get(shoe_name)
final_arm = bpy.data.objects.get(arm_name)
assert final_shoe and final_arm
arm_mods = [m.type for m in final_shoe.modifiers]
assert "ARMATURE" in arm_mods, f"missing armature modifier on final shoe: {arm_mods}"
for mod in final_shoe.modifiers:
    if mod.type == "ARMATURE":
        assert mod.object == final_arm
assert len(final_shoe.vertex_groups) > 0
matrix_delta = matrix_max_delta(source_shoe_world, final_shoe.matrix_world)
if matrix_delta > args.matrix_tolerance:
    raise RuntimeError(f"shoe object matrix drifted by {matrix_delta}; refusing to save")

report = {
    "input": SRC,
    "output": DST,
    "armature": arm_name,
    "body": body_orig.name if body_orig.name in bpy.data.objects else args.body,
    "shoe": shoe_name,
    "matrix_max_delta": matrix_delta,
    "rotations": rotation_report,
}
os.makedirs(os.path.dirname(REPORT_JSON), exist_ok=True)
with open(REPORT_JSON, "x", encoding="utf-8") as handle:
    handle.write(json_with_fixed_rotation_precision(report))

print("FINAL OBJECTS", [o.name for o in bpy.data.objects if o.type in {"ARMATURE", "MESH"}])
print("REPORT", REPORT_JSON)
print("DONE")
bpy.ops.wm.save_mainfile(filepath=DST)
print("SAVED", DST)
