"""Character performance analysis: sampled body pose, gestures and visible expression cues.

Pose estimation uses optional Ultralytics YOLO pose weights. Expression labels are
descriptive visual cues only; the engine does not infer emotions or intentions.
"""
import base64
import io
import json
import math
import re
import uuid
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from .config import settings
from .video_continuity import _video_path, _duration


class PerformanceEngineUnavailable(RuntimeError):
    pass


def _angle(a, b, c):
    ba = (a[0]-b[0], a[1]-b[1])
    bc = (c[0]-b[0], c[1]-b[1])
    denom = math.hypot(*ba) * math.hypot(*bc)
    if denom < 1e-8:
        return None
    cosine = max(-1.0, min(1.0, (ba[0]*bc[0]+ba[1]*bc[1])/denom))
    return round(math.degrees(math.acos(cosine)), 1)


def _visible(point, threshold=0.25):
    return point is not None and point[2] >= threshold


def _pose_metrics(points):
    # COCO-17 indices: shoulders 5/6, elbows 7/8, wrists 9/10,
    # hips 11/12, knees 13/14, ankles 15/16.
    def xy(i):
        p = points[i] if i < len(points) else None
        return (p[0], p[1]) if _visible(p) else None
    left_sh, right_sh, left_el, right_el = xy(5),xy(6),xy(7),xy(8)
    left_wr, right_wr, left_hip, right_hip = xy(9),xy(10),xy(11),xy(12)
    left_knee, right_knee, left_ankle, right_ankle = xy(13),xy(14),xy(15),xy(16)
    gestures=[]
    if left_wr and left_sh and left_wr[1] < left_sh[1]-0.035: gestures.append("left_hand_raised")
    if right_wr and right_sh and right_wr[1] < right_sh[1]-0.035: gestures.append("right_hand_raised")
    if left_wr and right_wr and left_sh and right_sh:
        shoulder_width=abs(left_sh[0]-right_sh[0])
        if shoulder_width and abs(left_wr[0]-right_wr[0]) > shoulder_width*1.45:
            gestures.append("arms_wide_or_extended")
    if left_wr and left_hip and right_wr and right_hip:
        if abs(left_wr[1]-left_hip[1]) < 0.08 and abs(right_wr[1]-right_hip[1]) < 0.08:
            gestures.append("hands_near_hips")
    angles={
        "left_elbow":_angle(left_sh,left_el,left_wr) if left_sh and left_el and left_wr else None,
        "right_elbow":_angle(right_sh,right_el,right_wr) if right_sh and right_el and right_wr else None,
        "left_knee":_angle(left_hip,left_knee,left_ankle) if left_hip and left_knee and left_ankle else None,
        "right_knee":_angle(right_hip,right_knee,right_ankle) if right_hip and right_knee and right_ankle else None,
    }
    shoulder_mid=((left_sh[0]+right_sh[0])/2,(left_sh[1]+right_sh[1])/2) if left_sh and right_sh else None
    hip_mid=((left_hip[0]+right_hip[0])/2,(left_hip[1]+right_hip[1])/2) if left_hip and right_hip else None
    torso_lean=None
    if shoulder_mid and hip_mid:
        torso_lean=round(math.degrees(math.atan2(shoulder_mid[0]-hip_mid[0], hip_mid[1]-shoulder_mid[1])),1)
    return {"gestures":gestures,"joint_angles_degrees":angles,"torso_lean_degrees":torso_lean}


def _describe_expression(frame, timestamp):
    if not settings.api_key or not settings.vision_model:
        return {"status":"not_configured","visible_cues":[]}
    from PIL import Image
    image=Image.fromarray(frame[:,:,::-1])
    image.thumbnail((768,768),Image.Resampling.LANCZOS)
    buf=io.BytesIO(); image.save(buf,format="JPEG",quality=76)
    data="data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode("ascii")
    prompt=("Describe only directly visible facial configuration in this frame: for example mouth open/closed, "
            "visible smile, brows raised/furrowed, eyes narrowed/wide, or face not visible. Do not infer emotion, "
            "personality, intent, mental state, or identity. Return JSON with keys face_visible (boolean), "
            "visible_cues (array of short strings), confidence (0-100), and note (short string).")
    payload={"model":settings.vision_model,"messages":[
        {"role":"system","content":"You are a conservative visual performance annotator. Describe visible cues only. JSON only."},
        {"role":"user","content":[{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":data,"detail":"high"}}]}],
        "temperature":0.1,"max_tokens":250,"response_format":{"type":"json_object"}}
    req=urllib.request.Request(f"{settings.api_base}/chat/completions",data=json.dumps(payload).encode(),
        headers={"Authorization":"Bearer "+settings.api_key,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=settings.request_timeout) as response:
            parsed=json.loads(json.loads(response.read().decode())["choices"][0]["message"]["content"])
        return {"status":"analyzed","face_visible":bool(parsed.get("face_visible")),
            "visible_cues":parsed.get("visible_cues",[])[:8],
            "confidence":max(0,min(100,float(parsed.get("confidence",0)))),
            "note":str(parsed.get("note",""))[:300]}
    except (urllib.error.HTTPError,urllib.error.URLError,TimeoutError,KeyError,IndexError,TypeError,ValueError,json.JSONDecodeError) as exc:
        return {"status":"unavailable","visible_cues":[],"note":str(exc)[:240]}


def analyze_character_performance(project_id: str, video_url: str, sample_fps: float=2.0,
                                  max_frames: int=120, analyze_expressions: bool=True) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",str(project_id)):
        raise ValueError("Invalid project identifier.")
    if not 0.25 <= sample_fps <= 5:
        raise ValueError("sample_fps must be between 0.25 and 5.")
    try:
        import cv2
        from ultralytics import YOLO
    except ImportError as exc:
        raise PerformanceEngineUnavailable("Install optional tracking dependencies: pip install -r engine/requirements-tracking.txt") from exc
    path=_video_path(video_url); duration=_duration(path)
    capture=cv2.VideoCapture(str(path))
    if not capture.isOpened(): raise ValueError("OpenCV could not open the supplied local video.")
    fps=capture.get(cv2.CAP_PROP_FPS) or 24.0
    frame_count=int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    stride=max(1,int(round(fps/sample_fps)))
    try:
        model=YOLO(settings.pose_model)
    except Exception as exc:
        capture.release()
        raise PerformanceEngineUnavailable(f"Could not load pose model '{settings.pose_model}': {exc}") from exc
    run_id=uuid.uuid4().hex; frames=[]; previous_centers={}; sampled=0; frame_index=0
    expression_budget= min(5, max_frames)
    try:
        while sampled < max_frames:
            ok,frame=capture.read()
            if not ok: break
            if frame_index % stride == 0:
                timestamp=frame_index/fps
                try: result=model.predict(frame,conf=0.3,verbose=False)
                except Exception as exc: raise PerformanceEngineUnavailable(f"Pose inference failed at {timestamp:.2f}s: {exc}") from exc
                people=[]
                if result and result[0].keypoints is not None and result[0].keypoints.xy is not None:
                    xy=result[0].keypoints.xy.cpu().tolist()
                    confs=result[0].keypoints.conf.cpu().tolist() if result[0].keypoints.conf is not None else [[0.0]*len(row) for row in xy]
                    boxes=result[0].boxes.xyxy.cpu().tolist() if result[0].boxes is not None else []
                    for person_index,coords in enumerate(xy):
                        points=[]
                        for j,point in enumerate(coords):
                            score=confs[person_index][j] if person_index<len(confs) and j<len(confs[person_index]) else 0
                            points.append([round(point[0]/frame.shape[1],4),round(point[1]/frame.shape[0],4),round(float(score),3)])
                        metrics=_pose_metrics(points)
                        box=boxes[person_index] if person_index<len(boxes) else None
                        center=[round((box[0]+box[2])/(2*frame.shape[1]),4),round((box[1]+box[3])/(2*frame.shape[0]),4)] if box else None
                        people.append({"person_index":person_index,"bbox_normalized":[round(box[0]/frame.shape[1],4),round(box[1]/frame.shape[0],4),round(box[2]/frame.shape[1],4),round(box[3]/frame.shape[0],4)] if box else None,"keypoints_normalized":points,**metrics})
                        if center:
                            prev=previous_centers.get(person_index)
                            people[-1]["screen_displacement_since_previous_sample"]=[round(center[0]-prev[0],4),round(center[1]-prev[1],4)] if prev else None
                            previous_centers[person_index]=center
                expression=None
                if analyze_expressions and sampled < expression_budget:
                    expression=_describe_expression(frame,timestamp)
                frames.append({"time_seconds":round(timestamp,3),"people_detected":len(people),"people":people,"visible_facial_cues":expression})
                sampled+=1
            frame_index+=1
    finally:
        capture.release()
    performance_beats=[]
    for frame in frames:
        for person in frame["people"]:
            cues=list(person["gestures"])
            if person["torso_lean_degrees"] is not None:
                cues.append("torso lean approximately "+str(person["torso_lean_degrees"])+" degrees")
            if person["screen_displacement_since_previous"] is not None:
                dx,dy=person["screen_displacement_since_previous"]
                if abs(dx)+abs(dy)>0.025:
                    cues.append(("moves right" if dx>0 else "moves left") if abs(dx)>=abs(dy) else ("moves down" if dy>0 else "moves up"))
            performance_beats.append({"time_seconds":frame["time_seconds"],"subject_index":person["person_index"],"performance_cues":cues})
    guidance = "Use these sampled performance beats as visual direction, not as identity proof. Preserve the action order, gesture side, approximate posture and screen direction; adapt framing and camera movement as needed. " + "; ".join(
        str(beat["time_seconds"])+"s subject "+str(beat["subject_index"]+1)+": "+(", ".join(beat["performance_cues"]) or "pose observed; no clear gesture cue")
        for beat in performance_beats[:80]
    )
    report={"performance_id":run_id,"project_id":project_id,"video_url":video_url,
        "created_at":datetime.now(timezone.utc).isoformat(),"pose_model":settings.pose_model,
        "duration_seconds":round(duration,2),"sampling_fps":sample_fps,"frames_analyzed":sampled,
        "performance_beats":performance_beats,"shot_continuity_guidance":guidance,
        "frame_limit_reached":sampled>=max_frames and frame_index<frame_count,"frames":frames,
        "summary":{"frames_with_people":sum(1 for f in frames if f["people_detected"]),"total_person_detections":sum(f["people_detected"] for f in frames),
                   "visible_gesture_labels":sorted({g for f in frames for p in f["people"] for g in p["gestures"]})},
        "limitations":["Pose detections are frame-local; person indices are not persistent character IDs across frames or cuts.","Gesture labels are simple geometric heuristics, not semantic action recognition.","Facial annotations describe visible features only and do not infer emotions or mental states.","Fast motion, occlusion, unusual poses and low resolution can reduce accuracy.","Screen-space displacement is affected by camera movement and perspective."]}
    root=(Path(__file__).resolve().parent.parent/settings.media_dir/"performance_reports"/project_id).resolve()
    root.mkdir(parents=True,exist_ok=True)
    report["report_url"]=f"/media/performance_reports/{project_id}/{run_id}.json"
    (root/(run_id+".json")).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return report
