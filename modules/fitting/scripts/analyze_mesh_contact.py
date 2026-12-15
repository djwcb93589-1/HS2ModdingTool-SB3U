"""Read-only evaluated surface diagnostics. See docs/mesh_fitting_tools.md.

Run with Blender --python-exit-code 1 --python this_script.py -- config.json.
Reports dense nearest-surface samples and edge/triangle crossings in BOTH
directions. No finite sampling scheme proves absence of every intersection.
"""

import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mesh_fit_common import coordinate_hash, evaluated_surface, load_config, mesh_object, project_path


def edge_crossings(co, edges, tree, epsilon):
    hits = []
    for a, b in edges:
        origin = Vector(co[a])
        vector = Vector(co[b]) - origin
        length = vector.length
        if length <= 2 * epsilon:
            continue
        direction = vector / length
        hit, normal, triangle, distance = tree.ray_cast(
            origin + direction * epsilon, direction, length - 2 * epsilon)
        if hit is not None:
            hits.append({"edge": [int(a), int(b)], "triangle": int(triangle), "point": list(hit)})
    return {"edge_count": len(edges), "crossing_edge_count": len(hits), "hits": hits}


def summary(values):
    if not len(values):
        return {"count": 0}
    return {"count": len(values), "min": float(np.min(values)),
            "median": float(np.median(values)), "p95": float(np.quantile(values, .95)),
            "max": float(np.max(values))}


def analyze_pair(target_surface, reference_surface, subdivisions=6, epsilon=1e-7, regions=None):
    if isinstance(subdivisions, bool) or not isinstance(subdivisions, int) or not 1 <= subdivisions <= 64:
        raise ValueError("subdivisions must be an integer from 1 to 64")
    if not np.isfinite(epsilon) or epsilon <= 0:
        raise ValueError("epsilon must be a finite positive world-space distance")
    tc, tt, te = target_surface
    rc, rt, re = reference_surface
    if not len(tt) or not len(rt):
        raise ValueError("Both meshes need evaluated faces")
    target_tree = BVHTree.FromPolygons(tc, tt, all_triangles=True)
    reference_tree = BVHTree.FromPolygons(rc, rt, all_triangles=True)
    # Generate sample positions one triangle at a time; retain scalar statistics.
    barycentric = [(i / subdivisions, j / subdivisions, 1 - (i + j) / subdivisions)
                   for i in range(subdivisions + 1) for j in range(subdivisions + 1 - i)]
    masks = {}
    for name, box in (regions or {}).items():
        lo, hi = np.array(box["min"], dtype=float), np.array(box["max"], dtype=float)
        if lo.shape != (3,) or hi.shape != (3,) or not np.isfinite([lo, hi]).all() or np.any(lo > hi):
            raise ValueError(f"Invalid world-space region bounds: {name}")
        masks[name] = (lo, hi)
    stats = {name: {"distance": [], "signed": []} for name in ["all", *masks]}
    if "all" in masks:
        raise ValueError("Region name 'all' is reserved")
    for triangle in tt:
        for weights in barycentric:
            point = np.array(weights) @ tc[triangle]
            near, normal, index, distance = reference_tree.find_nearest(Vector(point))
            signed = float((Vector(point) - near).dot(normal))
            names = ["all", *[n for n, (lo, hi) in masks.items() if np.all(point >= lo) and np.all(point <= hi)]]
            for name in names:
                stats[name]["distance"].append(float(distance))
                stats[name]["signed"].append(signed)
    output = {}
    for name, data in stats.items():
        signed = np.array(data["signed"])
        output[name] = {"nearest_distance": summary(data["distance"]),
                        "normal_signed_distance": summary(signed),
                        "negative_samples": int(np.count_nonzero(signed < -epsilon)),
                        "near_surface_samples": int(np.count_nonzero(np.abs(signed) <= epsilon))}
    return {"samples": output,
            "target_edges_through_reference": edge_crossings(tc, te, reference_tree, epsilon),
            "reference_edges_through_target": edge_crossings(rc, re, target_tree, epsilon)}


def main(argument):
    source, config = load_config(argument)
    report_path = project_path(source.parent, config["report"], ".json", new=True)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    cache, objects, pairs = {}, {}, []
    if not config.get("pairs"):
        raise ValueError("Supply at least one target/reference pair")
    for pair in config["pairs"]:
        for name in (pair["target"], pair["reference"]):
            if name not in cache:
                obj = mesh_object(name)
                cache[name] = evaluated_surface(obj, depsgraph)
                keys = obj.data.shape_keys
                objects[name] = {"visible": obj.visible_get(), "basis_sha256": coordinate_hash(obj),
                                 "vertices": len(cache[name][0]), "triangles": len(cache[name][1]),
                                 "active_shape_key": obj.active_shape_key_index, "pin_shape_key": obj.show_only_shape_key,
                                 "shape_keys": len(keys.key_blocks) if keys else 0,
                                 "nonzero_keys": {k.name: k.value for k in keys.key_blocks if k.value} if keys else {},
                                 "modifiers": [{"name": m.name, "type": m.type, "viewport": m.show_viewport,
                                                "render": m.show_render, "edit": m.show_in_editmode} for m in obj.modifiers]}
        if pair["target"] == pair["reference"]:
            raise ValueError("Target and reference must be different objects")
        pairs.append({"target": pair["target"], "reference": pair["reference"],
                      **analyze_pair(cache[pair["target"]], cache[pair["reference"]],
                                     config.get("subdivisions", 6), config.get("epsilon", 1e-7), pair.get("regions"))})
    report = {"input": str(source), "blender_version": bpy.app.version_string,
              "view_layer": bpy.context.view_layer.name, "frame": bpy.context.scene.frame_current,
              "units": "world-space Blender units", "subdivisions": config.get("subdivisions", 6),
              "epsilon": config.get("epsilon", 1e-7), "objects": objects, "pairs": pairs,
              "limitations": ["Normal-signed distance is not a general inside/outside test; check reference winding and open edges.",
                              "Samples repeat at triangle boundaries and are not area-weighted.",
                              "Crossings count edges with at least one hit, not all intersection points.",
                              "Coplanar overlap and contacts within epsilon are not reliably classified.",
                              "Results describe the current evaluated viewport pose, not all animation or render modifiers."]}
    report_path.write_text(json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False), encoding="utf-8")
    print(f"WROTE_CONTACT_REPORT:{report_path}")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
