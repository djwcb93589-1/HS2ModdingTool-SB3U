"""Read-only dependency audit, run in a separately reopened Blender process.

Pass --report after Blender's -- separator, or use HS2MOD_RUN_ROOT.
The JSON is private task evidence; this script never packs or saves the Blend.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

import bpy


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audit():
    images, issues, dependencies = [], [], {}
    sounds = [{"name": s.name, "filepath": s.filepath, "users": s.users,
               "packed_bytes": s.packed_file.size if s.packed_file else 0}
              for s in bpy.data.sounds]
    particle_caches = [
        {"object": obj.name, "system": ps.name,
         "disk": ps.point_cache.use_disk_cache,
         "external": ps.point_cache.use_external,
         "baked": ps.point_cache.is_baked, "filepath": ps.point_cache.filepath}
        for obj in bpy.data.objects for ps in obj.particle_systems]
    weak_references = []
    for item in bpy.data.user_map():
        weak = getattr(item, "library_weak_reference", None)
        if weak:
            weak_references.append({"datablock": item.name, "path": bpy.path.abspath(weak.filepath)})
    weak_paths = {os.path.normcase(os.path.abspath(x["path"])) for x in weak_references}
    live_libraries = {os.path.normcase(bpy.path.abspath(x.filepath)) for x in bpy.data.libraries}
    for item in bpy.data.images:
        packed = list(item.packed_files)
        row = {
            "name": item.name, "source": item.source,
            "size": list(item.size), "filepath": item.filepath,
            "packed_bytes": sum(p.packed_file.size for p in packed),
            "users": item.users,
        }
        images.append(row)
        if item.source in {"VIEWER", "GENERATED"}:
            if item.source == "GENERATED" and item.users and not item.has_data:
                issues.append("Generated image has no data: " + item.name)
            continue
        if packed:
            if row["packed_bytes"] == 0:
                issues.append("Empty packed image: " + item.name)
            continue
        if item.source in {"SEQUENCE", "TILED", "MOVIE"}:
            issues.append("Review all frames/tiles before cleanup: " + item.name)
        elif item.users and (not item.filepath or min(item.size) == 0):
            issues.append("Image could not be loaded: " + item.name)

    # Enumeration may include legacy sequencer paths and default simulation
    # directories even when sound is packed or disk caching is disabled. Expose
    # owner state for review; do not silently discard unresolved paths, since
    # a different live consumer may still require the same file.
    seen_paths = set()
    for raw in bpy.utils.blend_paths(absolute=True, packed=False, local=False):
        if not raw:
            continue
        path = Path(raw)
        row = {"path": str(path), "exists": path.exists()}
        # Appended/local datablocks retain a weak origin for future reuse. It is
        # not a linked library and is not read to reopen the current datablock.
        key = os.path.normcase(os.path.abspath(path))
        if key in seen_paths:
            continue
        seen_paths.add(key)
        if key in weak_paths and key not in live_libraries and path.suffix.lower() == ".blend":
            continue
        if path.is_file():
            row.update(bytes=path.stat().st_size, sha256=digest(path))
        elif path.is_dir():
            issues.append("Directory dependency needs explicit file inventory: " + str(path))
        else:
            issues.append("Unresolved enumerated path; review its consumers: " + str(path))
        dependencies[str(path)] = row

    libraries = [{"name": x.name, "filepath": x.filepath} for x in bpy.data.libraries]
    # Simulation frame ranges and linked projects require their own dependency
    # audit even if the top-level path exists.
    if libraries:
        issues.append("Audit linked Blend dependencies separately before cleanup")
    cache_modifiers = []
    for obj in bpy.data.objects:
        for mod in obj.modifiers:
            if mod.type in {"CLOTH", "SOFT_BODY", "FLUID", "MESH_CACHE", "MESH_SEQUENCE_CACHE"}:
                cache_modifiers.append({"object": obj.name, "modifier": mod.name, "type": mod.type})
    if cache_modifiers:
        issues.append("Review simulation/cache dependencies before cleanup")
    source = Path(bpy.data.filepath)
    return {
        "blend": str(source), "sha256": digest(source),
        "blender": bpy.app.version_string,
        "images": images, "sounds": sounds, "particle_caches": particle_caches,
        "libraries": libraries,
        "import_provenance": weak_references,
        "dependencies": sorted(dependencies.values(), key=lambda x: x["path"]),
        "cache_modifiers": cache_modifiers,
        "issues": issues, "dependency_check_passed": not issues,
        "scope": "Independent reopen and dependency availability; no visual or animation validation",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    output = args.report
    if output is None:
        output = Path(os.environ["HS2MOD_RUN_ROOT"]) / "blend_dependencies.json"
    report = audit()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("BLEND_DEPENDENCIES", "PASS" if report["dependency_check_passed"] else "REVIEW", str(output))
    if report["issues"]:
        raise RuntimeError("Dependency audit needs review; see JSON report")


if __name__ == "__main__":
    main()
