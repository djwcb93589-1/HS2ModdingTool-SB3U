"""Apply an original-to-fitted control field to a reviewed mesh region."""

import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from local_surface_fit import transfer_field
from mesh_fit_common import (apply_displacement, coordinates, coordinate_hash,
                             load_config, mesh_object, project_path)


def main(argument):
    source, config = load_config(argument)
    output = project_path(source.parent, config["output_blend"], ".blend", new=True)
    report_path = project_path(source.parent, config["report"], ".json", new=True)
    archive_path = project_path(source.parent, config["controls_npz"], ".npz")
    obj = mesh_object(config["object"])
    expected = coordinate_hash(obj)
    if expected != config["expected_basis_sha256"].lower():
        raise ValueError("Basis hash differs from the reviewed input")
    space = config.get("space", "LOCAL")
    if space not in ("LOCAL", "WORLD"):
        raise ValueError("space must be LOCAL or WORLD (before modifiers)")
    keys = obj.data.shape_keys
    current = coordinates(keys.reference_key.data if keys else obj.data.vertices).astype(float)
    if space == "WORLD":
        matrix = np.array(obj.matrix_world)
        current = current @ matrix[:3, :3].T + matrix[:3, 3]
    with np.load(archive_path, allow_pickle=False) as data:
        original = data["source_points"]
        weights = data["weights"]
        if original.shape != current.shape:
            raise ValueError("source_points must match the current mesh vertex order")
        field = transfer_field(data["source_controls"], data["target_controls"], original,
                               radius=config["radius"], neighbors=config.get("neighbors", 32),
                               max_distance=config.get("max_distance"),
                               regularization=config.get("regularization", .01))
    # Validate weights separately: the blend is between current and mapped source.
    if (weights.shape != (len(current),) or not np.isfinite(weights).all()
            or np.any((weights < 0) | (weights > 1))):
        raise ValueError("NPZ weights must be one [0, 1] influence per vertex")
    limit = float(config["max_displacement"])
    if not np.isfinite(limit) or limit <= 0:
        raise ValueError("A positive reviewed max_displacement is required")
    # Outside control coverage retain the current mesh, not an unmatched source.
    from mathutils.kdtree import KDTree
    from mathutils import Vector
    with np.load(archive_path, allow_pickle=False) as data:
        controls = data["source_controls"]
    tree = KDTree(len(controls))
    for i, point in enumerate(controls):
        tree.insert(Vector(point), i)
    tree.balance()
    distance_limit = config.get("max_distance", 3 * config["radius"])
    if distance_limit is None:
        distance_limit = 3 * config["radius"]
    covered = np.array([tree.find(Vector(point))[2] <= distance_limit for point in original])
    delta = (original + field - current) * (weights * covered)[:, None]
    if np.linalg.norm(delta, axis=1).max(initial=0) > limit:
        raise ValueError("Proposed displacement exceeds the reviewed limit; inspect controls and scale")
    metrics = apply_displacement(obj, delta, space)
    if bpy.ops.wm.save_as_mainfile(filepath=str(output)) != {"FINISHED"}:
        raise RuntimeError("Blender did not save the candidate")
    report_path.write_text(json.dumps({"input": str(source), "output": str(output),
                                      "basis_before": expected, "space": space,
                                      "covered_vertices": int(covered.sum()), **metrics}, indent=2), encoding="utf-8")
    print(f"WROTE_FIELD_CANDIDATE:{output}")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
