"""2D skeletal motion retargeting for reusable character animation data.

Preserves observed 2D joint directions while scaling selected bone lengths to
target proportions. This is not 3D motion capture or a production rig exporter.
"""
import json
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import settings


JOINT_NAMES = ["nose","left_eye","right_eye","left_ear","right_ear","left_shoulder","right_shoulder",
               "left_elbow","right_elbow","left_wrist","right_wrist","left_hip","right_hip",
               "left_knee","right_knee","left_ankle","right_ankle"]
PARENTS = {0:5,1:0,2:0,3:1,4:2,5:11,6:12,7:5,8:6,9:7,10:8,11:None,12:None,13:11,14:12,15:13,16:14}
DEFAULT_LENGTH_SCALE = {
    "head":0.95,"upper_arm":1.0,"forearm":1.0,"torso":1.0,
    "hip_offset":1.0,"thigh":1.0,"shin":1.0,"face":1.0
}
BONE_GROUP = {0:"head",1:"face",2:"face",3:"face",4:"face",5:"torso",6:"torso",
              7:"upper_arm",8:"upper_arm",9:"forearm",10:"forearm",
              11:"hip_offset",12:"hip_offset",13:"thigh",14:"thigh",15:"shin",16:"shin"}


class MotionRetargetError(ValueError):
    pass


def _safe_project_id(project_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",str(project_id)):
        raise MotionRetargetError("Invalid project identifier.")


def retarget_performance_report(project_id: str, performance_id: str,
                                target_proportions: dict | None = None,
                                subject_index: int = 0, smoothing_window: int = 1) -> dict:
    _safe_project_id(project_id)
    if not re.fullmatch(r"[a-f0-9]{32}",str(performance_id)):
        raise MotionRetargetError("Invalid performance report identifier.")
    if not 0 <= subject_index <= 30:
        raise MotionRetargetError("subject_index must be between 0 and 30.")
    if smoothing_window not in (1, 3, 5):
        raise MotionRetargetError("smoothing_window must be 1, 3, or 5.")
    base=(Path(__file__).resolve().parent.parent/settings.media_dir/"performance_reports"/project_id).resolve()
    source=(base/(performance_id+".json")).resolve()
    if base not in source.parents or not source.is_file():
        raise FileNotFoundError("Performance report not found. Analyze a source clip first.")
    report=json.loads(source.read_text(encoding="utf-8"))
    scales=dict(DEFAULT_LENGTH_SCALE)
    for key,value in (target_proportions or {}).items():
        if key not in scales:
            raise MotionRetargetError("Unsupported target proportion: "+str(key))
        number=float(value)
        if not 0.5 <= number <= 1.8:
            raise MotionRetargetError("Target proportion scales must be between 0.5 and 1.8.")
        scales[key]=number

    frames=[]; missing=0
    for frame in report.get("frames",[]):
        people=frame.get("people",[])
        person=next((p for p in people if p.get("person_index")==subject_index),None)
        if not person:
            missing+=1
            continue
        points=person.get("keypoints_normalized",[])
        if len(points)<17:
            missing+=1
            continue
        valid={i:(float(p[0]),float(p[1]),float(p[2])) for i,p in enumerate(points[:17]) if len(p)>=3 and float(p[2])>=0.2}
        if len(valid)<8:
            missing+=1
            continue
        # Root is the midpoint of detected hips when available; otherwise use the
        # center of the source bounding box. Coordinates remain image-normalized.
        if 11 in valid and 12 in valid:
            root=((valid[11][0]+valid[12][0])/2,(valid[11][1]+valid[12][1])/2)
        else:
            box=person.get("bbox_normalized") or [0,0,1,1]
            root=((box[0]+box[2])/2,(box[1]+box[3])/2)
        output={}
        order=[11,12,5,6,0,1,2,3,4,7,8,9,10,13,14,15,16]
        for i in order:
            if i not in valid:
                output[JOINT_NAMES[i]]=None
                continue
            x,y,confidence=valid[i]
            if i in (11,12):
                x=root[0]+(x-root[0])*scales["hip_offset"]
                y=root[1]+(y-root[1])*scales["hip_offset"]
            parent=PARENTS.get(i)
            parent_xy=None
            if i==0 and output.get("left_shoulder") and output.get("right_shoulder"):
                ls=output["left_shoulder"]; rs=output["right_shoulder"]
                parent_xy=((ls["x"]+rs["x"])/2,(ls["y"]+rs["y"])/2)
            elif parent is not None and output.get(JOINT_NAMES[parent]):
                pp=output[JOINT_NAMES[parent]]
                parent_xy=(pp["x"],pp["y"])
            if parent_xy:
                source_parent=(valid[parent][0],valid[parent][1]) if parent is not None and parent in valid else parent_xy
                if i==0 and 5 in valid and 6 in valid:
                    source_parent=((valid[5][0]+valid[6][0])/2,(valid[5][1]+valid[6][1])/2)
                dx,dy=x-source_parent[0],y-source_parent[1]
                group=BONE_GROUP.get(i,"torso")
                factor=scales[group]
                x=parent_xy[0]+dx*factor
                y=parent_xy[1]+dy*factor
            output[JOINT_NAMES[i]]={"x":round(x,5),"y":round(y,5),"confidence":round(confidence,3)}
        frames.append({"time_seconds":frame["time_seconds"],"root_normalized":[round(root[0],5),round(root[1],5)],
                       "joints":output,"source_gestures":person.get("gestures",[]),
                       "source_joint_angles_degrees":person.get("joint_angles_degrees",{})})
    if not frames:
        raise MotionRetargetError("No usable poses found for this subject. Choose a detected subject index or analyze a clearer clip.")
    # Moving-average smoothing across sampled keyframes. Keep window=1 for
    # montage footage because source reports do not yet include a cut map.
    if smoothing_window > 1 and len(frames) > 2:
        radius=smoothing_window//2
        smoothed=[]
        for index, frame in enumerate(frames):
            updated={name:(dict(point) if point else None) for name,point in frame["joints"].items()}
            for name, point in frame["joints"].items():
                if point is None:
                    continue
                neighbors=[frames[j]["joints"].get(name) for j in range(max(0,index-radius),min(len(frames),index+radius+1))]
                neighbors=[item for item in neighbors if item is not None]
                if neighbors:
                    updated[name]["x"]=round(sum(item["x"] for item in neighbors)/len(neighbors),5)
                    updated[name]["y"]=round(sum(item["y"] for item in neighbors)/len(neighbors),5)
            smoothed.append({**frame,"joints":updated})
        frames=smoothed
    animation_id=uuid.uuid4().hex
    result={"animation_id":animation_id,"project_id":project_id,"source_performance_id":performance_id,
        "created_at":datetime.now(timezone.utc).isoformat(),"format":"hifield_2d_skeletal_animation_v1",
        "coordinate_space":"normalized 2D image coordinates; origin at top-left",
        "subject_index":subject_index,"joint_names":JOINT_NAMES,"target_proportion_scales":scales,"smoothing_window":smoothing_window,
        "frames":frames,"keyframe_count":len(frames),"source_frames_skipped":missing,
        "interpolation":"linear interpolation between sampled keyframes; do not interpolate across shot cuts",
        "rig_binding":{"status":"unbound","note":"Bind these named 2D joints to a compatible 2D puppet/rig. A target rig adapter is required for a specific animation package."},
        "limitations":["Retains 2D screen-space motion only; depth, camera-relative motion and 3D joint rotation are unavailable.",
          "Bone scaling is a simple 2D direction-preserving approximation and can create overlaps or unnatural proportions.",
          "The source subject index is frame-local and may refer to a different person after occlusion or a cut.",
          "Linear interpolation is not motion smoothing and should be reviewed before production use."]}
    outdir=(Path(__file__).resolve().parent.parent/settings.media_dir/"retargeted_animations"/project_id).resolve()
    outdir.mkdir(parents=True,exist_ok=True)
    result["animation_url"]=f"/media/retargeted_animations/{project_id}/{animation_id}.json"
    (outdir/(animation_id+".json")).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result
