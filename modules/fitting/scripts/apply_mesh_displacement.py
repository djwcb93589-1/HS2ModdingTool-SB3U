"""Apply an explicitly supplied, order-checked per-vertex delta to all relative keys.

No fitting heuristics or modifier application. See docs/mesh_fitting_tools.md.
"""

import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mesh_fit_common import apply_displacement, coordinate_hash, load_config, mesh_object, project_path


def main(argument):
    source, config = load_config(argument)
    output = project_path(source.parent, config["output_blend"], ".blend", new=True)
    report = project_path(source.parent, config["report"], ".json", new=True)
    delta_path = project_path(source.parent, config["displacement_npz"], ".npz")
    obj = mesh_object(config["object"])
    before = coordinate_hash(obj)
    if before != config["expected_basis_sha256"].lower():
        raise ValueError("Basis hash differs: remeasure displacement on this exact vertex order")
    with np.load(delta_path, allow_pickle=False) as archive:
        delta = archive["delta"]
    metrics = apply_displacement(obj, delta, config.get("space", "LOCAL"))
    if bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=True) != {"FINISHED"}:
        raise RuntimeError("Blender did not save the output")
    report.write_text(json.dumps({"input": str(source), "output": str(output), "object": obj.name,
                                 "space": config.get("space", "LOCAL"), "basis_before": before,
                                 "basis_after": coordinate_hash(obj), **metrics}, indent=2), encoding="utf-8")
    print(f"WROTE_DISPLACED_BLEND:{output}")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
