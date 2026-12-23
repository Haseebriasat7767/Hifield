"""Hifield procedural character reconstruction for Blender.

Builds a unified voxel-remeshed body from a Hifield humanoid rig + mesh manifest,
adds starter facial geometry and shape keys, and uses Blender automatic weights.

Run:
  blender --background --python hifield_blender_character_reconstruct.py -- mesh_manifest.json output_character.blend

Requires Blender 3.6+ with the built-in Remesh and Armature operators.
This is a stylized production blockout, not photorealistic neural reconstruction.
"""
import bpy, json, sys
from pathlib import Path
from mathutils import Vector

def to_blender(point):
    x, y, z = (float(v) for v in point)
    return Vector((x, -z, y))

def material(name, color, roughness=0.78, metallic=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.roughness = roughness
    mat.metallic = metallic
    return mat

def add_ellipsoid(name, location, scale, mat, segments=24, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if mat: obj.data.materials.append(mat)
    for poly in obj.data.polygons: poly.use_smooth = True
    return obj

def join_objects(objects, name):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects: obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    objects[0].name = name
    return objects[0]

def bone_map(rig):
    return {item["name"]: item for item in rig.get("bones", [])}

def bind_rigid(obj, arm, bone_name):
    group = obj.vertex_groups.new(name=bone_name)
    group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    mod = obj.modifiers.new("Hifield Armature", "ARMATURE")
    mod.object = arm
    obj.parent = arm

def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not args: raise SystemExit("Pass a Hifield character mesh manifest JSON after --")
    manifest_path = Path(args[0]).expanduser().resolve()
    output_path = Path(args[1]).expanduser().resolve() if len(args) > 1 else manifest_path.with_name("hifield_character.blend")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if data.get("format") != "hifield_character_mesh_v1":
        raise SystemExit("Unsupported Hifield mesh manifest.")
    rig = data.get("rig") or {}
    bones = bone_map(rig)
    if not bones: raise SystemExit("Mesh manifest does not contain the embedded rig bones.")

    # Armature construction.
    arm_data = bpy.data.armatures.new("Hifield_Character_Armature")
    arm = bpy.data.objects.new(data.get("character_name", "Hifield Character")+"_Rig", arm_data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit = {}
    for spec in rig.get("bones", []):
        bone = arm_data.edit_bones.new(spec["name"])
        bone.head = to_blender(spec["head"]); bone.tail = to_blender(spec["tail"])
        if (bone.tail-bone.head).length < 0.015: bone.tail = bone.head + Vector((0,0,0.03))
        edit[bone.name] = bone
    for spec in rig.get("bones", []):
        if spec.get("parent") in edit: edit[spec["name"]].parent = edit[spec["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.show_in_front = True

    skin = material("Hifield_Skin", (0.55,0.34,0.25))
    hair = material("Hifield_Hair", (0.075,0.045,0.035), 0.55)
    eye = material("Hifield_Eye", (0.92,0.88,0.78), 0.28)
    iris = material("Hifield_Iris", (0.16,0.28,0.34), 0.3)
    cloth = material("Hifield_Costume", (0.12,0.16,0.22), 0.82)

    # Generate ellipsoid segments, then voxel-remesh into one connected body surface.
    body_parts = []
    for part in data.get("parts", []):
        a, b = to_blender(part["head"]), to_blender(part["tail"])
        axis = b-a
        if axis.length < 0.025: continue
        obj = add_ellipsoid(part["name"], (a+b)*0.5,
                            (float(part["radius"]), float(part["radius"]), axis.length*0.62), skin)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = Vector((0,0,1)).rotation_difference(axis.normalized())
        body_parts.append(obj)
    if not body_parts: raise SystemExit("No deformable body segments found.")
    body = join_objects(body_parts, "Hifield_Unified_Body")
    remesh = body.modifiers.new("Unified Anatomy Voxel Remesh", "REMESH")
    remesh.mode = "VOXEL"; remesh.voxel_size = 0.035
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=remesh.name)
    smooth = body.modifiers.new("Anatomy Smooth", "SMOOTH")
    smooth.factor = 1.15; smooth.iterations = 4
    bpy.ops.object.modifier_apply(modifier=smooth.name)
    for poly in body.data.polygons: poly.use_smooth = True
    # Automatic weights create blended deformation across the fused body.
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True); arm.select_set(True); bpy.context.view_layer.objects.active = arm
    try:
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    except Exception as exc:
        raise RuntimeError("Automatic skin weighting failed; inspect rig bone placement: "+str(exc))
    body.parent = arm
    for mod in body.modifiers:
        if mod.type == "ARMATURE": mod.object = arm

    # Facial blockout from head-bone position. Face looks toward Blender -Y.
    head_spec = bones.get("head")
    if head_spec:
        head_center = (to_blender(head_spec["head"])+to_blender(head_spec["tail"]))*0.5
        head_length = (to_blender(head_spec["tail"])-to_blender(head_spec["head"])).length
        radius = max(0.105, head_length*0.52)
        head_obj = next((o for o in bpy.context.scene.objects if o.name == "Hifield_Unified_Body"), None)
        # Starter jaw shape key on unified body: subtly lower the lower head-region vertices.
        if body.data.shape_keys is None: body.shape_key_add(name="Basis")
        jaw = body.shape_key_add(name="Jaw_Open")
        for i, vertex in enumerate(body.data.vertices):
            world = body.matrix_world @ vertex.co
            if world.z < head_center.z - radius*0.18 and world.z > head_center.z-radius*0.9 and abs(world.x-head_center.x)<radius*0.8:
                jaw.data[i].co.y -= 0.025
                jaw.data[i].co.z -= 0.018
        jaw.slider_min=0.0; jaw.slider_max=1.0
        # Starter facial deformation keys. These are stylized controls, not a
        # production facial topology or anatomically accurate blendshape set.
        facial_specs = {
            "Mouth_Wide": lambda w: (w.x-head_center.x)*0.10,
            "Mouth_Round": lambda w: -(w.x-head_center.x)*0.10,
            "Mouth_Closed": lambda w: 0.0,
            "Teeth_Show": lambda w: max(0.0, abs(w.x-head_center.x)-radius*0.12)*0.08,
            "Smile": lambda w: max(0.0,abs(w.x-head_center.x)-radius*0.20)*0.12,
            "Frown": lambda w: max(0.0,abs(w.x-head_center.x)-radius*0.20)*0.10,
            "Brow_Raise": lambda w: max(0.0,w.z-(head_center.z+radius*0.20))*0.10,
            "Brow_Furrow": lambda w: -(w.x-head_center.x)*0.055,
            "Cheek_Raise": lambda w: max(0.0,abs(w.x-head_center.x)-radius*0.18)*0.08,
            "Eye_Squint": lambda w: -0.012,
            "Eye_Wide": lambda w: 0.012,
            "Nose_Wrinkle": lambda w: -(w.x-head_center.x)*0.045,
            "Upper_Lip_Raise": lambda w: 0.012,
            "Jaw_Tension": lambda w: -0.008,
            "Smirk": lambda w: max(0.0,w.x-head_center.x)*0.09,
        }
        for key_name, x_delta in facial_specs.items():
            key = body.shape_key_add(name=key_name)
            for i, vertex in enumerate(body.data.vertices):
                world = body.matrix_world @ vertex.co
                face_region = (
                    world.z > head_center.z-radius*0.48 and
                    world.z < head_center.z+radius*0.48 and
                    abs(world.x-head_center.x) < radius*0.72 and
                    world.y < head_center.y-radius*0.30
                )
                if not face_region:
                    continue
                if key_name.startswith("Brow_") and world.z < head_center.z+radius*0.22:
                    continue
                if key_name in ("Eye_Squint","Eye_Wide") and abs(world.z-(head_center.z+radius*0.12)) > radius*0.13:
                    continue
                if key_name == "Nose_Wrinkle" and abs(world.x-head_center.x) > radius*0.18:
                    continue
                if key_name == "Upper_Lip_Raise" and not (head_center.z-radius*0.20 < world.z < head_center.z+radius*0.02):
                    continue
                if key_name == "Jaw_Tension" and world.z > head_center.z-radius*0.16:
                    continue
                if key_name == "Smirk" and world.x < head_center.x:
                    continue
                delta = x_delta(world)
                key.data[i].co.x += delta
                if key_name == "Mouth_Wide": key.data[i].co.z += 0.006
                elif key_name == "Mouth_Round": key.data[i].co.y -= 0.012
                elif key_name in ("Smile","Frown"): key.data[i].co.z += delta if key_name == "Smile" else -delta
                elif key_name == "Brow_Raise": key.data[i].co.z += 0.018
                elif key_name == "Brow_Furrow": key.data[i].co.z -= 0.01
                elif key_name == "Cheek_Raise": key.data[i].co.z += 0.008
                elif key_name == "Eye_Squint": key.data[i].co.z -= 0.006
                elif key_name == "Eye_Wide": key.data[i].co.z += 0.006
                elif key_name == "Nose_Wrinkle": key.data[i].co.z += 0.004
                elif key_name == "Upper_Lip_Raise": key.data[i].co.z += 0.01
                elif key_name == "Jaw_Tension": key.data[i].co.y -= 0.008
                elif key_name == "Smirk": key.data[i].co.z += 0.01
                elif key_name == "Teeth_Show": key.data[i].co.y -= 0.006
            key.slider_min=0.0; key.slider_max=1.0

        # Eyes, irises and hair are separate head-bone weighted objects.
        for side, sign in (("L",-1),("R",1)):
            eye_pos = head_center + Vector((sign*radius*0.34, -radius*0.80, radius*0.12))
            eyeball = add_ellipsoid("Hifield_Eye_"+side, eye_pos, (radius*.19,radius*.085,radius*.12), eye)
            bind_rigid(eyeball, arm, "head")
            eyeball.shape_key_add(name="Basis")
            blink = eyeball.shape_key_add(name="Blink")
            for vertex in blink.data: vertex.co.z *= 0.12
            blink.slider_min=0.0; blink.slider_max=1.0
            iris_obj = add_ellipsoid("Hifield_Iris_"+side, eye_pos+Vector((0,-radius*.083,0)), (radius*.075,radius*.025,radius*.078), iris, 16, 12)
            bind_rigid(iris_obj, arm, "head")
        hair_obj = add_ellipsoid("Hifield_Hair_Cap", head_center+Vector((0,0,radius*.42)),
                                 (radius*1.02,radius*.94,radius*.62), hair)
        bind_rigid(hair_obj, arm, "head")
        # Nose bridge and ears are intentionally simple blockout forms.
        nose = add_ellipsoid("Hifield_Nose", head_center+Vector((0,-radius*.88,-radius*.04)),
                             (radius*.105,radius*.15,radius*.22), skin, 16, 12)
        bind_rigid(nose, arm, "head")
        for side, sign in (("L",-1),("R",1)):
            ear = add_ellipsoid("Hifield_Ear_"+side, head_center+Vector((sign*radius*.94,0,0)),
                                (radius*.16,radius*.13,radius*.27), skin, 16, 12)
            bind_rigid(ear, arm, "head")

    # Simple costume shell over torso, independently weighted to spine.
    torso_spec = bones.get("spine")
    if torso_spec:
        a,b=to_blender(torso_spec["head"]),to_blender(torso_spec["tail"])
        axis=b-a
        jacket=add_ellipsoid("Hifield_Costume_Torso",(a+b)*.5,(0.17,0.105,max(.12,axis.length*.7)),cloth)
        jacket.rotation_mode="QUATERNION"; jacket.rotation_quaternion=Vector((0,0,1)).rotation_difference(axis.normalized())
        bind_rigid(jacket,arm,"spine")

    arm.select_set(True); bpy.context.view_layer.objects.active=arm
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    glb_path = output_path.with_suffix(".glb")
    try:
        bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB")
        print("GLB exported:", glb_path)
    except Exception as exc:
        print("GLB export unavailable in this Blender build:", exc)
    print("Hifield character blockout created: unified body, auto weights, face starter, costume shell.")
    print("Blend project saved:", output_path)
    print("Note: stylized base mesh only; refine topology, skinning, facial shapes and materials before production.")

if __name__ == "__main__":
    main()
