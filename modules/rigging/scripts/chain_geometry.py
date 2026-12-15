"""Read-only rest-chain geometry comparisons; no automatic straightening.

The caller chooses actual ordered chains and tolerances in the selected space.
Mesh coverage, pose deformation, roll and dynamics need separate checks.
"""

import numpy as np


def polyline_metrics(points, *, absolute_tolerance, relative_tolerance=0.0):
    """Measure deviation from the endpoint chord, turns and node spacing.

    Tolerance = absolute_tolerance + relative_tolerance * chord length.
    A collinear but backtracking polyline is not classified as straight.
    A closed chain or a repeated adjacent node is rejected, not reported as zero.
    Units follow input coordinates; normalized deviation is dimensionless.
    """
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1:] != (3,) or len(p) < 2 or not np.isfinite(p).all():
        raise ValueError("Need at least two finite 3D nodes")
    tolerances = np.asarray([absolute_tolerance, relative_tolerance], dtype=float)
    if not np.isfinite(tolerances).all() or (tolerances < 0).any():
        raise ValueError("Tolerances must be finite and nonnegative")
    segments = np.diff(p, axis=0)
    lengths = np.linalg.norm(segments, axis=1)
    chord = p[-1] - p[0]
    span = float(np.linalg.norm(chord))
    if span <= 0 or (lengths <= 0).any():
        raise ValueError("Repeated adjacent nodes or a collapsed endpoint chord")
    axis = chord / span
    relative = p - p[0]
    along = relative @ axis
    deviation = np.linalg.norm(relative - along[:, None] * axis, axis=1)
    directions = segments / lengths[:, None]
    turns = np.degrees(np.arccos(np.clip(np.sum(directions[:-1] * directions[1:], axis=1), -1, 1)))
    tolerance = float(absolute_tolerance + relative_tolerance * span)
    backtracking = bool(np.any(np.diff(along) < 0))
    return {"nodes": len(p), "chord_length": span, "arc_length": float(lengths.sum()),
            "segment_lengths": lengths.tolist(), "turn_degrees": turns.tolist(),
            "max_turn_degrees": float(turns.max(initial=0)),
            "max_chord_deviation": float(deviation.max()),
            "relative_chord_deviation": float(deviation.max() / span),
            "straight_tolerance": tolerance, "backtracking": backtracking,
            "straight": bool(deviation.max() <= tolerance and not backtracking)}


def compare_polylines(source, target, *, absolute_tolerance, relative_tolerance=0.0):
    """Compare matching node orders without aligning, editing or setting a pose.

    Existing source curvature is reported, never labelled a newly bent straight
    chain. Different nonuniform scales can change curvature and turn angles;
    those changes alone do not establish a defect.
    """
    if np.shape(source) != np.shape(target):
        raise ValueError("Source and target must have matching node counts")
    a = polyline_metrics(source, absolute_tolerance=absolute_tolerance,
                         relative_tolerance=relative_tolerance)
    b = polyline_metrics(target, absolute_tolerance=absolute_tolerance,
                         relative_tolerance=relative_tolerance)
    return {"source": a, "target": b,
            "newly_bent_straight_chain": bool(a["straight"] and not b["straight"]),
            "source_has_curvature_or_backtracking": not a["straight"],
            "segment_scale_ratios": (np.asarray(b["segment_lengths"]) / a["segment_lengths"]).tolist()}


def audit_armature_chains(source, target, chains, *, absolute_tolerance,
                          relative_tolerance=0.0, space="WORLD", include_terminal_tail=False):
    """Audit explicitly named, consecutive chains from two Blender Armatures.

    ``chains`` maps report labels to ordered bone names, common to both rigs.
    Only Rest heads are used by default: an imported end bone may have a display
    tail pointing upward. Parent attachment offsets are not silently included.
    Caller must use updated world matrices, not unresolved library objects.
    Reports contain no automatic pass for mesh fit, roll, weights or animation.
    """
    if source.type != "ARMATURE" or target.type != "ARMATURE":
        raise ValueError("Source and target must be Armatures")
    if source.mode == "EDIT" or target.mode == "EDIT":
        raise ValueError("Exit Edit Mode before reading Rest bone data")
    if space not in ("LOCAL", "WORLD") or not chains:
        raise ValueError("Supply explicit chains and LOCAL or WORLD space")

    def snapshot(rig, names):
        if isinstance(names, str) or len(names) < 2 or len(set(names)) != len(names):
            raise ValueError("A chain needs at least two distinct ordered bone names")
        bones = [rig.data.bones[name] for name in names]
        for previous, bone in zip(bones, bones[1:]):
            if bone.parent != previous:
                raise ValueError("Chain entries must follow actual consecutive parents")
        matrix = np.asarray(rig.matrix_world, dtype=float) if space == "WORLD" else np.eye(4)
        local = np.asarray([b.head_local for b in bones] + ([bones[-1].tail_local] if include_terminal_tail else []))
        points = local @ matrix[:3, :3].T + matrix[:3, 3]
        gaps = [float(np.linalg.norm(matrix[:3, :3] @ (np.asarray(b.head_local) - a.tail_local)))
                for a, b in zip(bones, bones[1:])]
        return points, {"parents": [b.parent.name if b.parent else None for b in bones],
                        "connected": [bool(b.use_connect) for b in bones], "joint_gaps": gaps}

    rows = []
    for label, names in chains.items():
        a, sa = snapshot(source, names)
        b, sb = snapshot(target, names)
        rows.append({"label": label, "bones": list(names), "source_structure": sa,
                     "target_structure": sb,
                     "hierarchy_and_connections_equal": sa["parents"] == sb["parents"] and sa["connected"] == sb["connected"],
                     **compare_polylines(a, b, absolute_tolerance=absolute_tolerance,
                                         relative_tolerance=relative_tolerance)})
    return {"space": space, "pose": "REST_ONLY", "include_terminal_tail": include_terminal_tail,
            "chains": rows, "limitations": ["No mesh coverage, roll, weight or dynamics validation.",
                                               "Existing source curvature is not an instruction to straighten."]}
