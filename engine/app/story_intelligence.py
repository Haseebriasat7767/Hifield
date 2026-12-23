"""Film-level story flow audit combining planned beats and sampled visual evidence.

Beat labels are lexical/advisory signals, not objective narrative interpretation.
"""
from __future__ import annotations
import re

BEAT_RULES = (
    ("orientation", ("establish", "arrives", "introduces", "location", "landscape", "enters")),
    ("goal_or_disruption", ("discovers", "decides", "searches", "must", "threat", "problem", "reveals", "finds")),
    ("escalation", ("chases", "struggles", "argues", "runs", "fights", "pursues", "rises", "approaches")),
    ("payoff_or_confrontation", ("confronts", "defeats", "wins", "loses", "escapes", "crashes", "impact", "opens")),
    ("resolution", ("returns", "leaves", "settles", "rests", "reunites", "ends", "walks away", "goodbye")),
)

def _norm(*values):
    return re.sub(r"\s+", " ", " ".join(str(v or "") for v in values).lower())

def _beat(shot, visual):
    text = _norm(shot.get("action"), shot.get("dialogue_sync"), visual.get("visible_action"),
                 visual.get("movement_progression"), visual.get("possible_story_function"))
    for label, words in BEAT_RULES:
        if any(word in text for word in words):
            return label
    if any(word in text for word in ("reaction", "listens", "looks")):
        return "reaction"
    if shot.get("dialogue_sync"):
        return "dialogue"
    return "unclassified"

def build_story_intelligence_report(director_report, semantic_report, dialogue_assets=None):
    shots = director_report.get("shot_sequence") or []
    if not shots:
        raise ValueError("A completed director shot sequence is required.")
    if semantic_report.get("status") == "stale":
        raise ValueError("The semantic film review is stale. Rerun cinematic analysis.")
    visual_by_id = {str(x.get("shot_id")): x for x in semantic_report.get("shot_analyses", [])
                    if x.get("status") != "error"}
    dialogue = [x for x in (dialogue_assets or []) if x.get("kind") in (None, "dialogue") or x.get("role") == "dialogue"]
    scene_order, scenes, shot_rows = [], {}, []
    cursor = 0.0
    for index, shot in enumerate(shots):
        sid = str(shot.get("shot_id") or f"shot-{index+1}")
        scene_id = str(shot.get("scene_id") or "unassigned")
        if scene_id not in scenes:
            scene_order.append(scene_id); scenes[scene_id] = []
        visual = visual_by_id.get(sid, {})
        duration = max(0.1, float(shot.get("duration_seconds") or 5))
        start = float(shot.get("timeline_start_seconds", cursor)); end = start + duration
        overlaps = []
        for asset in dialogue:
            try:
                a_start = max(0.0, float(asset.get("start", 0) or 0))
                a_duration = max(0.0, float(asset.get("duration", asset.get("duration_seconds", 0)) or 0))
            except (TypeError, ValueError):
                continue
            if a_duration and a_start < end and a_start + a_duration > start:
                overlaps.append(asset.get("id") or asset.get("character") or "dialogue")
        row = {"shot_id":sid,"scene_id":scene_id,"order":index,"start_seconds":round(start,3),
               "end_seconds":round(end,3),"duration_seconds":round(duration,3),
               "beat":_beat(shot,visual),"action_summary":str(visual.get("visible_action") or shot.get("action") or "")[:300],
               "movement_summary":str(visual.get("movement_progression") or "")[:300],
               "visual_tone":str(visual.get("visual_tone") or ""),
               "dialogue_overlap_count":len(overlaps),"visual_evidence_available":bool(visual)}
        shot_rows.append(row); scenes[scene_id].append(row); cursor=max(cursor,end)
    scene_rows=[]
    for scene_index, scene_id in enumerate(scene_order):
        items=scenes[scene_id]; beats=[x["beat"] for x in items]
        scene_rows.append({"scene_id":scene_id,"order":scene_index,"shot_ids":[x["shot_id"] for x in items],
            "duration_seconds":round(sum(x["duration_seconds"] for x in items),3),"beat_sequence":beats,
            "distinct_beat_count":len(set(beats)),"visual_tone_sequence":[x["visual_tone"] for x in items if x["visual_tone"]],
            "dialogue_covered_shots":sum(x["dialogue_overlap_count"]>0 for x in items),
            "editorial_question":"Does this scene change the character's situation, reveal information, or deliberately establish mood?"})
    counts={label:sum(x["beat"]==label for x in shot_rows) for label,_ in BEAT_RULES}
    findings=[]
    def add(severity,code,title,detail,recommendation,scene_ids=None,shot_ids=None):
        findings.append({"severity":severity,"code":code,"title":title,"detail":detail,
            "recommendation":recommendation,"scene_ids":scene_ids or [],"shot_ids":shot_ids or [],
            "confidence":"low_to_moderate","human_review_required":True})
    if len(scene_rows)>1:
        for prev,cur in zip(scene_rows,scene_rows[1:]):
            if prev["distinct_beat_count"]==cur["distinct_beat_count"]==1 and prev["beat_sequence"][0]==cur["beat_sequence"][0]:
                add("info","repeated_scene_function","Adjacent scenes may repeat the same story function",
                    f"{prev['scene_id']} and {cur['scene_id']} are both dominated by {prev['beat_sequence'][0]}.",
                    "Check whether the second scene escalates, complicates or intentionally echoes the first.",
                    [prev["scene_id"],cur["scene_id"]])
    if len(scene_rows)>=3 and counts["escalation"]==0:
        add("warning","escalation_not_detected","Escalation was not detected in shot descriptions",
            "The lexical pass found no clear escalation cues; action may still be present in the footage.",
            "Review the middle of the film for rising stakes, obstacles or meaningful change.")
    if len(scene_rows)>=2 and counts["resolution"]==0:
        add("info","resolution_not_detected","A resolution beat was not detected",
            "No resolution cue was found in sampled shot descriptions.",
            "Confirm the ending intentionally resolves, reframes or leaves the central dramatic question open.")
    if counts["orientation"]==0:
        add("info","orientation_not_detected","Opening orientation was not detected",
            "No clear establishing or arrival cue was found.",
            "Check whether viewers can understand the initial place, situation and point of view.",
            [scene_order[0]],[shot_rows[0]["shot_id"]])
    for scene in scene_rows:
        if scene["distinct_beat_count"]==1 and len(scene["shot_ids"])>=3:
            add("info","scene_beat_variety","Scene may have limited beat variety",
                f"{scene['scene_id']} contains {len(scene['shot_ids'])} shots but only one detected beat label.",
                "Check whether setup, action, reaction or a reveal changes the scene's meaning.",
                [scene["scene_id"]],scene["shot_ids"])
    no_visual=[x["shot_id"] for x in shot_rows if not x["visual_evidence_available"]]
    if no_visual:
        add("warning","visual_evidence_incomplete","Some shots lack semantic visual evidence",
            f"{len(no_visual)} shots could not be matched to a successful visual analysis.",
            "Rerun cinematic analysis or inspect these shots manually.",shot_ids=no_visual)
    sequence=[x["beat"] for x in shot_rows]
    transitions=sum(a!=b for a,b in zip(sequence,sequence[1:]))
    runtime=sum(x["duration_seconds"] for x in shot_rows)
    return {"status":"awaiting_human_story_review","review_type":"film_level_story_flow_audit",
        "shots_reviewed":len(shot_rows),"scenes_reviewed":len(scene_rows),"film_runtime_seconds":round(runtime,3),
        "beat_counts":counts,"beat_sequence":sequence,"beat_transitions":transitions,
        "scene_flow":scene_rows,"shot_evidence":shot_rows,"findings":findings,
        "summary":f"Mapped {len(shot_rows)} shots across {len(scene_rows)} scenes. Detected {transitions} beat-label transitions and {len(findings)} story-flow questions. These are prompts for editorial review, not proof of missing story content.",
        "limitations":["Beat detection uses keywords from shot plans and model descriptions; it is not screenplay-level causal reasoning.",
        "The engine does not infer objective emotion, character motivation, audience response or story quality.",
        "Absence of a detected beat does not prove that the beat is missing from the film.",
        "No footage, shot order, EDL or approved cut is modified."]}
