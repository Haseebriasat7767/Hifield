"""Apply Hifield facial animation JSON to a reconstructed Blender character.

Run:
  blender character.blend --background --python hifield_blender_facial_animation.py -- facial_animation.json

The script keys existing shape keys by name. Missing controls are skipped and reported.
"""
import bpy, json, sys
from pathlib import Path

CHANNEL_TO_KEY = {
    "jaw_open": ("Hifield_Unified_Body", "Jaw_Open"),
    "mouth_wide": ("Hifield_Unified_Body", "Mouth_Wide"),
    "mouth_round": ("Hifield_Unified_Body", "Mouth_Round"),
    "mouth_closed": ("Hifield_Unified_Body", "Mouth_Closed"),
    "smile": ("Hifield_Unified_Body", "Smile"),
    "frown": ("Hifield_Unified_Body", "Frown"),
    "brow_raise": ("Hifield_Unified_Body", "Brow_Raise"),
    "blink.L": ("Hifield_Eye_L", "Blink"),
    "blink.R": ("Hifield_Eye_R", "Blink"),
}

def main():
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not args: raise SystemExit("Pass a Hifield facial animation JSON after --")
    data=json.loads(Path(args[0]).expanduser().resolve().read_text(encoding="utf-8"))
    if data.get("format")!="hifield_facial_animation_v1":
        raise SystemExit("Unsupported Hifield facial animation format.")
    scene=bpy.context.scene
    fps=int(data.get("fps",12)); scene.render.fps=fps
    scene.frame_start=0
    scene.frame_end=max(1,int(data.get("keyframe_count",1))-1)
    found=set(); missing=set()
    for frame in data.get("keyframes",[]):
        frame_number=int(frame["frame"])
        for channel,value in frame.get("channels",{}).items():
            target=CHANNEL_TO_KEY.get(channel)
            if not target: continue
            obj=bpy.data.objects.get(target[0])
            key_data=obj.data.shape_keys if obj and obj.type=="MESH" else None
            block=key_data.key_blocks.get(target[1]) if key_data else None
            if block is None:
                missing.add(channel); continue
            block.value=max(0.0,min(1.0,float(value)))
            block.keyframe_insert(data_path="value",frame=frame_number)
            found.add(channel)
    scene.frame_set(0)
    print("Hifield facial animation applied.")
    print("Animated channels:",", ".join(sorted(found)) or "none")
    if missing: print("Missing mesh controls:",", ".join(sorted(missing)))
    print("Frames:",scene.frame_end+1,"FPS:",fps,"Duration:",data.get("duration_seconds"))
    print("Lip timing source:",data.get("timing_method","unknown"))

if __name__=="__main__": main()
