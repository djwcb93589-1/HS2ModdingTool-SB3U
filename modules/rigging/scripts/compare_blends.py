"""Compare topology, weights, materials and bounds between two Blend files."""

import argparse
import hashlib
import struct
import sys
from pathlib import Path

import bpy

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import object_bounds, open_blend, require_object, script_arguments, write_json


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--object", action="append", dest="objects", required=True)
    parser.add_argument("--output-json")
    return parser.parse_args(script_arguments())


def geometry_hash(obj):
    digest = hashlib.sha256()
    for vertex in obj.data.vertices:
        digest.update(struct.pack("<3d", *map(float, vertex.co)))
    for polygon in obj.data.polygons:
        digest.update(struct.pack("<I", len(polygon.vertices)))
        for index in polygon.vertices:
            digest.update(struct.pack("<I", index))
    return digest.hexdigest()


def weights_hash(obj):
    digest = hashlib.sha256()
    for vertex in obj.data.vertices:
        digest.update(struct.pack("<I", vertex.index))
        for assignment in sorted(vertex.groups, key=lambda item: item.group):
            digest.update(struct.pack("<Id", assignment.group, float(assignment.weight)))
    return digest.hexdigest()


def snapshot(path, names):
    resolved = open_blend(path)
    result = {"path": str(resolved), "objects": {}}
    for name in names:
        obj = require_object(name, "MESH")
        result["objects"][name] = {
            "vertices": len(obj.data.vertices),
            "edges": len(obj.data.edges),
            "polygons": len(obj.data.polygons),
            "geometry_sha256": geometry_hash(obj),
            "weights_sha256": weights_hash(obj),
            "vertex_groups": [group.name for group in obj.vertex_groups],
            "materials": [slot.material.name if slot.material else None for slot in obj.material_slots],
            "armatures": [
                modifier.object.name if modifier.object else None
                for modifier in obj.modifiers
                if modifier.type == "ARMATURE"
            ],
            "bounds": object_bounds(obj),
        }
    return result


def compare_object(source, candidate):
    return {
        "topology_same": all(source[key] == candidate[key] for key in ("vertices", "edges", "polygons")),
        "geometry_same": source["geometry_sha256"] == candidate["geometry_sha256"],
        "weights_same": source["weights_sha256"] == candidate["weights_sha256"],
        "vertex_groups_same": source["vertex_groups"] == candidate["vertex_groups"],
        "materials_same": source["materials"] == candidate["materials"],
        "armatures_same": source["armatures"] == candidate["armatures"],
        "source_bounds": source["bounds"],
        "candidate_bounds": candidate["bounds"],
    }


def main():
    args = parse_args()
    source = snapshot(args.source, args.objects)
    candidate = snapshot(args.candidate, args.objects)
    comparisons = {
        name: compare_object(source["objects"][name], candidate["objects"][name])
        for name in args.objects
    }
    write_json(
        {"source": source["path"], "candidate": candidate["path"], "objects": comparisons},
        args.output_json,
    )


if __name__ == "__main__":
    main()
