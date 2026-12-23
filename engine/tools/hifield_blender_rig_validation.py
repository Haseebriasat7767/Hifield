"""Validate skin binding and deformation response of a rigged Hifield GLB in Blender.

Usage:
  blender --background --python engine/tools/hifield_blender_rig_validation.py -- \
    character_rigged.glb [retarget.json] [report.json]

The diagnostic imports the GLB, checks armature/vertex-group binding and probes
small joint rotations on a temporary in-memory scene. It does not save or alter
the source GLB. Blender must be installed locally.
"""
import bpy
import json
import math
import os
import sys
from mathutils import Euler


def _args():
    values = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not values:
        raise SystemExit("Provide a rigged GLB after --.")
    return values[0], values[1] if len(values) > 1 else None, values[2] if len(values) > 2 else None


def _world_vertices(mesh_obj, depsgraph):
    evaluated = mesh_obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world
        return [matrix @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def main():
    glb_path, mapping_path, report_path = _args()
    mapping = {}
    if mapping_path:
        with open(mapping_path, encoding="utf-8") as handle:
            mapping_data = json.load(handle)
        mapping = mapping_data.get("bone_map") or {}
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(glb_path))
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not armatures:
        raise RuntimeError("Imported GLB has no armature.")
    armature = max(armatures, key=lambda item: len(item.data.bones))
    bone_names = set(armature.data.bones.keys())
    bound_meshes = []
    unbound_meshes = []
    total_vertices = 0
    unweighted_vertices = 0
    weighted_vertices = 0
    used_groups = set()
    for mesh_obj in meshes:
        modifiers = [modifier for modifier in mesh_obj.modifiers
                     if modifier.type == "ARMATURE" and modifier.object == armature]
        if not modifiers:
            unbound_meshes.append(mesh_obj.name)
            continue
        bound_meshes.append(mesh_obj.name)
        group_names = {group.index: group.name for group in mesh_obj.vertex_groups}
        used_groups.update(group_names.values())
        for vertex in mesh_obj.data.vertices:
            total_vertices += 1
            weights = [item.weight for item in vertex.groups if item.weight > 1e-6]
            if weights:
                weighted_vertices += 1
            else:
                unweighted_vertices += 1
    unused_deform_bones = sorted(
        bone.name for bone in armature.data.bones
        if bone.use_deform and bone.name not in used_groups
    )
    depsgraph = bpy.context.evaluated_depsgraph_get()
    baseline = {}
    for mesh_obj in meshes:
        if mesh_obj.name in bound_meshes:
            baseline[mesh_obj.name] = _world_vertices(mesh_obj, depsgraph)
    probes = []
    semantic_targets = ["upper_arm.L", "thigh.L", "head"]
    for semantic in semantic_targets:
        bone_name = mapping.get(semantic)
        if not bone_name:
            aliases = {
                "upper_arm.L": ("LeftArm", "left_arm", "upper_arm.L"),
                "thigh.L": ("LeftUpLeg", "LeftThigh", "thigh.L"),
                "head": ("Head", "head"),
            }
            bone_name = next((name for name in aliases[semantic] if name in bone_names), None)
        if not bone_name or bone_name not in armature.pose.bones:
            probes.append({"semantic_bone": semantic, "status": "missing"})
            continue
        pose_bone = armature.pose.bones[bone_name]
        previous = pose_bone.rotation_euler.copy()
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = previous.copy()
        pose_bone.rotation_euler.x += math.radians(12)
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        max_displacement = 0.0
        moved_vertices = 0
        for mesh_obj in meshes:
            if mesh_obj.name not in baseline:
                continue
            after = _world_vertices(mesh_obj, depsgraph)
            before = baseline[mesh_obj.name]
            for first, second in zip(before, after):
                distance = (second - first).length
                max_displacement = max(max_displacement, distance)
                if distance > 1e-5:
                    moved_vertices += 1
        pose_bone.rotation_euler = previous
        bpy.context.view_layer.update()
        probes.append({
            "semantic_bone": semantic, "provider_bone": bone_name,
            "status": "deforms_mesh" if moved_vertices else "no_observed_deformation",
            "moved_vertices": moved_vertices,
            "max_vertex_displacement_metres": round(max_displacement, 6),
        })
    probe_pass = any(item.get("status") == "deforms_mesh" for item in probes)
    report = {
        "format": "hifield_blender_rig_validation_v1",
        "source_glb": os.path.abspath(glb_path),
        "armature": armature.name,
        "bone_count": len(armature.data.bones),
        "deform_bone_count": sum(1 for bone in armature.data.bones if bone.use_deform),
        "mesh_count": len(meshes),
        "bound_meshes": bound_meshes,
        "unbound_meshes": unbound_meshes,
        "vertex_count": total_vertices,
        "weighted_vertices": weighted_vertices,
        "unweighted_vertices": unweighted_vertices,
        "unweighted_vertex_ratio": round(unweighted_vertices / total_vertices, 5) if total_vertices else 1.0,
        "deform_bones_without_vertex_groups": unused_deform_bones,
        "deformation_probes": probes,
        "deformation_probe_passed": probe_pass,
        "structural_binding_passed": bool(bound_meshes) and not unbound_meshes and total_vertices > 0,
        "limitations": [
            "Small single-axis probes are diagnostic only and do not validate full animation ranges or joint limits.",
            "A vertex moving does not prove the deformation is visually correct; inspect shoulders, elbows, hips, knees, hands and feet.",
            "No corrective shapes, IK, collision, foot locking, facial controls or motion quality scoring is generated.",
            "This script does not save changes to the input GLB.",
        ],
    }
    target = report_path or os.path.splitext(os.path.abspath(glb_path))[0] + "_rig_validation.json"
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print("Hifield rig validation:", "PASS" if report["structural_binding_passed"] and probe_pass else "REVIEW")
    print("Bound meshes:", len(bound_meshes), "| unweighted vertices:", unweighted_vertices, "/", total_vertices)
    print("Deformation probe passed:", probe_pass, "| report:", target)


if __name__ == "__main__":
    main()
