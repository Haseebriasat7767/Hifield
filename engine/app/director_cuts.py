"""Create non-destructive alternative editorial cuts from an approved Hifield EDL."""
from __future__ import annotations

from copy import deepcopy
from typing import Any


def _reflow(edl: dict, removed_by_shot: dict[str, float] | None = None) -> dict:
    result = deepcopy(edl)
    video = sorted((x for x in result["clips"] if x.get("track", "V1") == "V1"),
                   key=lambda x: (x.get("start", 0), x.get("order", 0)))
    cursor = 0.0
    timeline = []
    for clip in video:
        old_start = float(clip.get("start", 0))
        new_duration = max(0.1, float(clip.get("duration", 5)) -
                           float(clip.get("trimIn", 0)) - float(clip.get("trimOut", 0)))
        old_duration = new_duration + float((removed_by_shot or {}).get(str(clip.get("id")), 0))
        new_start = cursor
        clip["start"] = round(new_start, 3)
        cursor += new_duration
        timeline.append((old_start, old_start + old_duration, new_start, new_duration, old_duration))
    # Shift audio that occurs after a shortened shot by the removed time. If an
    # audio cue starts in the removed tail, pin it to the new shot end.
    for clip in result["clips"]:
        if clip.get("track", "V1") != "A1":
            continue
        original_start = max(0.0, float(clip.get("start", 0)))
        removed_before = 0.0
        mapped_start = original_start
        for old_start, old_end, new_start, new_duration, old_duration in timeline:
            new_end = new_start + new_duration
            if original_start >= old_end:
                removed_before += old_duration - new_duration
            elif old_start <= original_start < old_end and original_start > old_start + new_duration:
                mapped_start = new_end
                break
        else:
            mapped_start = max(0.0, original_start - removed_before)
        clip["start"] = round(mapped_start, 3)
    result["duration_seconds"] = round(cursor, 3)
    return result


def build_director_cut_versions(base_edl: dict, director_report: dict) -> list[dict[str, Any]]:
    """Return a master and two alternatives. Original EDL is never mutated."""
    master = deepcopy(base_edl)
    master["title"] = str(master.get("title") or "Hifield Film") + " — Original Cut"
    master["director_cut"] = {"variant": "original", "description": "Unchanged approved assembly."}

    shot_by_id = {str(x.get("shot_id")): x for x in director_report.get("shot_sequence", [])}
    long_shots = {
        str(shot_id)
        for finding in director_report.get("findings", [])
        if finding.get("category") == "pacing" and "overlong" in str(finding.get("title", "")).lower()
        for shot_id in finding.get("shot_ids", [])
    }
    tight = deepcopy(base_edl)
    shortened = []
    for clip in tight.get("clips", []):
        if clip.get("track", "V1") != "V1" or str(clip.get("id")) not in long_shots:
            continue
        original = float(clip.get("duration", 5))
        target = max(1.5, original * 0.8)
        if target < original:
            clip["trimOut"] = float(clip.get("trimOut", 0)) + (original - target)
            shortened.append({"shot_id": str(clip.get("id")), "from_seconds": round(original, 3), "to_seconds": round(target, 3)})
    tight = _reflow(tight, {x['shot_id']: x['from_seconds'] - x['to_seconds'] for x in shortened})
    tight["title"] = str(base_edl.get("title") or "Hifield Film") + " — Tight Pacing Cut"
    tight["director_cut"] = {
        "variant": "tight_pacing",
        "description": "Shortens only shots flagged as potentially overlong by 20%, with a 1.5-second minimum.",
        "changes": shortened,
    }

    cinematic = deepcopy(base_edl)
    previous_scene = None
    transition_changes = []
    for clip in sorted((x for x in cinematic.get("clips", []) if x.get("track", "V1") == "V1"), key=lambda x: (x.get("start", 0), x.get("order", 0))):
        shot = shot_by_id.get(str(clip.get("id")), {})
        scene = shot.get("scene_id")
        if previous_scene is not None and scene and scene != previous_scene:
            if clip.get("transition") == "cut":
                clip["transition"] = "cross-dissolve"
                transition_changes.append({"shot_id": str(clip.get("id")), "from_scene": previous_scene, "to_scene": scene, "transition": "cross-dissolve"})
        if scene:
            previous_scene = scene
    cinematic["title"] = str(base_edl.get("title") or "Hifield Film") + " — Cinematic Transition Cut"
    cinematic["director_cut"] = {
        "variant": "cinematic_transitions",
        "description": "Adds restrained cross-dissolves only at scene boundaries currently marked as hard cuts.",
        "changes": transition_changes,
    }

    return [
        {"version_id": "original", "name": "Original Cut", "variant": "original",
         "description": master["director_cut"]["description"], "edl": master,
         "duration_seconds": master.get("duration_seconds", 0), "changes": []},
        {"version_id": "tight_pacing", "name": "Tight Pacing Cut", "variant": "tight_pacing",
         "description": tight["director_cut"]["description"], "edl": tight,
         "duration_seconds": tight.get("duration_seconds", 0), "changes": shortened},
        {"version_id": "cinematic_transitions", "name": "Cinematic Transition Cut", "variant": "cinematic_transitions",
         "description": cinematic["director_cut"]["description"], "edl": cinematic,
         "duration_seconds": cinematic.get("duration_seconds", 0), "changes": transition_changes},
    ]
